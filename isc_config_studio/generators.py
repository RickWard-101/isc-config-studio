"""Render the BIND 9 and Kea DHCP configuration files."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from . import templates
from .models import ConfigError, SoaSettings, StudioConfig
from .paths import safe_child

MANIFEST_NAME = "manifest.json"


@dataclass(frozen=True)
class GeneratedFile:
    """One rendered config file."""

    name: str
    role: str  # "bind-main" | "bind-conf" | "bind-zone" | "kea-conf" | "meta"
    content: str
    zone: str | None = None


def _forward_records(config: StudioConfig) -> str:
    lines = [f"@       IN      NS      {nameserver}.{config.domain}." for nameserver in config.nameservers]
    lines.append(";")
    for nameserver, address in zip(config.nameservers, config.effective_nameserver_ips):
        lines.append(f"{nameserver:<7} IN      A       {address}")
    lines.append(f"@       IN      A       {config.effective_apex_ip}")
    for host in config.hosts:
        lines.append(f"{host.name:<7} IN      A       {host.ip}")
    return "\n".join(lines) + "\n"


def _reverse_records(config: StudioConfig) -> str:
    lines = [f"@       IN      NS      {nameserver}.{config.domain}." for nameserver in config.nameservers]
    lines.append(";")
    for owner, target in config.reverse_records():
        lines.append(f"{owner:<7} IN      PTR     {target}")
    return "\n".join(lines) + "\n"


def _dns_mode_block(config: StudioConfig) -> str:
    if config.dns_mode == "recursive":
        return "    // Full recursive resolution (no forwarders)\n    recursion yes;\n    forwarders {};"
    forwarders = "\n".join(f"        {address};" for address in config.forwarders)
    return (
        "    // Upstream forwarders (relay mode)\n"
        "    forwarders {\n"
        f"{forwarders}\n"
        "    };\n"
        "    forward only;"
    )


def _acl_lines(config: StudioConfig) -> str:
    return "\n".join(f"    {network};" for network in config.effective_trusted_networks)


def _listen_on(config: StudioConfig) -> str:
    return " ".join(f"{address};" for address in config.effective_listen_on)


def _allow_transfer(config: StudioConfig) -> str:
    if not config.allow_transfer:
        return ""
    addresses = "\n".join(f"        {address};" for address in config.allow_transfer)
    return f"    allow-transfer {{\n{addresses}\n    }};\n"


def _pad(value: int) -> str:
    """Left-align SOA numbers so their comments line up."""
    return f"{value:<10}"


def _zone_context(config: StudioConfig, soa: SoaSettings) -> dict[str, object]:
    if not config.nameservers:
        raise ConfigError("at least one nameserver is required to render the zone files")
    return {
        "domain": config.domain,
        "primary_ns": f"{config.nameservers[0]}.{config.domain}.",
        "soa_admin": f"{config.soa_admin}.{config.domain}.",
        "serial": _pad(soa.serial),
        "refresh": _pad(soa.refresh),
        "retry": _pad(soa.retry),
        "expire": _pad(soa.expire),
        "minimum": _pad(soa.minimum),
    }


def generate_named_conf_main(config: StudioConfig) -> str:
    """The main BIND config that includes the two fragments."""
    return templates.render(templates.NAMED_CONF_MAIN, {"bind_dir": config.bind_dir})


def generate_named_conf_local(config: StudioConfig) -> str:
    return templates.render(
        templates.NAMED_CONF_LOCAL,
        {
            "domain": config.domain,
            "forward_zone_file": config.forward_zone_file,
            "reverse_zone": config.reverse_zone,
            "reverse_zone_file": config.reverse_zone_file,
            "allow_transfer": _allow_transfer(config),
        },
    )


def generate_named_conf_options(config: StudioConfig) -> str:
    return templates.render(
        templates.NAMED_CONF_OPTIONS,
        {
            "bind_cache_dir": config.bind_cache_dir,
            "trusted_networks": _acl_lines(config),
            "listen_on": _listen_on(config),
            "dns_mode_block": _dns_mode_block(config),
        },
    )


def generate_named_conf(config: StudioConfig) -> str:
    """One-file BIND config: options plus the local zone declarations."""
    return generate_named_conf_options(config) + "\n" + generate_named_conf_local(config)


def generate_forward_zone(config: StudioConfig) -> str:
    context = _zone_context(config, config.forward_soa)
    context.update({"ttl": config.forward_soa.ttl, "records": _forward_records(config)})
    return templates.render(templates.FORWARD_ZONE, context)


def generate_reverse_zone(config: StudioConfig) -> str:
    context = _zone_context(config, config.reverse_soa)
    context.update(
        {
            "reverse_ttl": config.reverse_soa.ttl,
            "lan_network": config.lan_network_cidr,
            "records": _reverse_records(config),
        }
    )
    return templates.render(templates.REVERSE_ZONE, context)


def generate_kea_dhcp4(config: StudioConfig) -> str:
    """The Kea JSON block from the ISC Kea DHCP blueprint, with placeholders filled."""
    lease_database: dict[str, object] = {"type": config.lease_type}
    if config.lease_type == "memfile":
        lease_database.update({"persist": True, "name": config.lease_database})

    document = {
        "Dhcp4": {
            "interfaces-config": {"interfaces": [config.lan_interface]},
            "lease-database": lease_database,
            "valid-lifetime": config.valid_lifetime,
            "renew-timer": config.renew_timer,
            "rebind-timer": config.rebind_timer,
            "subnet4": [
                {
                    "id": config.subnet_id,
                    "subnet": config.lan_network_cidr,
                    "pools": [{"pool": f"{config.dhcp_pool_start} - {config.dhcp_pool_end}"}],
                    "option-data": [
                        {"name": "routers", "data": config.effective_gateway_ip},
                        {"name": "domain-name-servers", "data": config.effective_dns_server_ip},
                        {"name": "domain-name", "data": config.domain},
                    ],
                }
            ],
        }
    }
    return json.dumps(document, indent=2) + "\n"


def generate_zones_txt(config: StudioConfig) -> str:
    """Zone index used by the validation harness: <zone_name> <zone_file>."""
    return f"{config.domain} db.{config.domain}\n{config.reverse_zone} {config.reverse_file_stem}\n"


def generate_all(config: StudioConfig, layout: str = "split") -> list[GeneratedFile]:
    """Render every file the MVP emits, in install order.

    ``split`` is the production layout (named.conf + named.conf.local +
    named.conf.options); ``single`` emits one named.conf plus zones.txt, the
    layout the validation harness in ``isc-config-studio-validation`` expects.
    """
    if layout not in ("split", "single"):
        raise ValueError(f"unknown layout {layout!r}")

    zone_files = [
        GeneratedFile(
            f"db.{config.domain}",
            "bind-zone",
            generate_forward_zone(config),
            zone=config.domain,
        ),
        GeneratedFile(
            config.reverse_file_stem,
            "bind-zone",
            generate_reverse_zone(config),
            zone=config.reverse_zone,
        ),
    ]
    if layout == "single":
        return [
            GeneratedFile("named.conf", "bind-conf", generate_named_conf(config)),
            *zone_files,
            GeneratedFile("kea-dhcp4.conf", "kea-conf", generate_kea_dhcp4(config)),
            GeneratedFile("zones.txt", "meta", generate_zones_txt(config)),
        ]

    return [
        GeneratedFile("named.conf", "bind-main", generate_named_conf_main(config)),
        GeneratedFile("named.conf.local", "bind-conf", generate_named_conf_local(config)),
        GeneratedFile("named.conf.options", "bind-conf", generate_named_conf_options(config)),
        *zone_files,
        GeneratedFile("kea-dhcp4.conf", "kea-conf", generate_kea_dhcp4(config)),
    ]


def write_output(files: Iterable[GeneratedFile], output_dir: Path) -> list[Path]:
    """Write the rendered files plus a manifest the validator can read."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []
    manifest_entries: list[dict[str, str]] = []
    for generated in files:
        path = safe_child(output_dir, generated.name)
        path.write_text(generated.content, encoding="utf-8")
        written.append(path)
        entry = {"path": generated.name, "role": generated.role}
        if generated.zone is not None:
            entry["zone"] = generated.zone
        manifest_entries.append(entry)

    manifest_path = output_dir / MANIFEST_NAME
    manifest = {"generated_by": "ISC Config Studio", "files": manifest_entries}
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    written.append(manifest_path)
    return written
