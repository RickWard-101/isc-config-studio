"""Template model for ISC Config Studio.

The BIND 9 and Kea DHCP blueprints in ``network-configs`` hardcode one
example network (example.com, 10.0.0.0/24, enp2s0).  Every value they use in
the generated config files is a field here, so the generators can render the
same files for any home network.  Values that can be derived from other
fields (LAN CIDR, reverse zone, zone file names) stay derived properties.

Host records are A/PTR only, which is what the blueprints use.
``wan_interface``/``wan_ip`` are carried for the future routing/NAT output.
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import asdict, dataclass, field, fields
from typing import Any, Mapping

_HOST_LABEL_RE = re.compile(r"^(?!-)[A-Za-z0-9-]{1,63}(?<!-)$")
_SAFE_BIND_PATH_RE = re.compile(r"^/[A-Za-z0-9._/-]+$")


class ConfigError(ValueError):
    """Raised when a settings document cannot be turned into a config."""


def _is_ipv4(value: Any) -> bool:
    try:
        ipaddress.IPv4Address(value)
    except ValueError:
        return False
    return True


def _is_network(value: Any) -> bool:
    try:
        ipaddress.IPv4Network(value, strict=False)
    except ValueError:
        return False
    return True


def _is_host_label(label: Any) -> bool:
    return isinstance(label, str) and bool(_HOST_LABEL_RE.match(label))


def _is_domain(domain: Any) -> bool:
    if not domain:
        return False
    return all(_is_host_label(label) for label in domain.split("."))


def _is_safe_bind_path(value: Any) -> bool:
    """True for an absolute path that is safe inside a quoted BIND string."""
    if not isinstance(value, str) or not _SAFE_BIND_PATH_RE.match(value):
        return False
    return ".." not in value.split("/")


def _is_positive_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


@dataclass(frozen=True)
class HostRecord:
    """One static A record in the forward zone (and its reverse PTR)."""

    name: str
    ip: str

    def validate(self) -> list[str]:
        errors = []
        if not _is_host_label(self.name):
            errors.append(f"host name {self.name!r} is not a valid DNS label")
        if not _is_ipv4(self.ip):
            errors.append(f"host {self.name!r} has an invalid IPv4 address {self.ip!r}")
        return errors

    def fqdn(self, domain: str) -> str:
        return f"{self.name}.{domain}."


@dataclass
class SoaSettings:
    """TTL and SOA timers for one zone; forward and reverse are separate."""

    ttl: int = 604800
    serial: int = 1
    refresh: int = 86400
    retry: int = 7200
    expire: int = 604800
    minimum: int = 86400

    def validate(self, label: str) -> list[str]:
        errors = []
        for name in ("ttl", "serial", "refresh", "retry", "expire", "minimum"):
            value = getattr(self, name)
            if not _is_positive_int(value):
                errors.append(f"{label}.{name} must be a positive integer")
            elif value > 2**32 - 1:
                errors.append(f"{label}.{name} must fit in 32 bits")
        if errors:
            return errors
        if self.retry >= self.refresh:
            errors.append(f"{label}.retry must be less than {label}.refresh")
        if self.refresh + self.retry >= self.expire:
            errors.append(f"{label}.expire must be greater than refresh + retry")
        return errors


_NESTED_SETTINGS: dict[str, type] = {
    "forward_soa": SoaSettings,
    "reverse_soa": SoaSettings,
}

_STR_FIELDS = (
    "domain",
    "lan_ip",
    "lan_interface",
    "wan_interface",
    "bind_dir",
    "bind_cache_dir",
    "dns_mode",
    "soa_admin",
    "dhcp_pool_start",
    "dhcp_pool_end",
    "lease_type",
    "lease_database",
)
_OPTIONAL_STR_FIELDS = ("wan_ip", "apex_ip", "gateway_ip", "dns_server_ip")
_INT_FIELDS = ("lan_prefix", "subnet_id", "valid_lifetime", "renew_timer", "rebind_timer")
_STR_LIST_FIELDS = ("forwarders", "nameservers")
_OPTIONAL_STR_LIST_FIELDS = (
    "listen_on",
    "trusted_networks",
    "allow_transfer",
    "nameserver_ips",
)


@dataclass
class StudioConfig:
    """All placeholders shared by the BIND and Kea templates."""

    # -- network ---------------------------------------------------------
    domain: str = "example.com"
    lan_ip: str = "10.0.0.1"
    lan_prefix: int = 24
    lan_interface: str = "enp2s0"
    wan_interface: str = "enp1s0"
    wan_ip: str | None = None  # optional; reserved for the NAT/routing output

    # -- BIND 9 ----------------------------------------------------------
    bind_dir: str = "/etc/bind"
    bind_cache_dir: str = "/var/cache/bind"
    dns_mode: str = "forwarder"
    forwarders: list[str] = field(default_factory=lambda: ["1.1.1.1", "8.8.8.8"])
    listen_on: list[str] | None = None
    trusted_networks: list[str] | None = None
    allow_transfer: list[str] | None = None
    nameservers: list[str] = field(default_factory=lambda: ["ns1", "ns2"])
    nameserver_ips: list[str] | None = None
    apex_ip: str | None = None
    soa_admin: str = "admin"
    hosts: list[HostRecord] = field(default_factory=lambda: [HostRecord("www", "10.0.0.2")])
    forward_soa: SoaSettings = field(default_factory=lambda: SoaSettings(ttl=604800))
    reverse_soa: SoaSettings = field(default_factory=lambda: SoaSettings(ttl=86400))

    # -- Kea DHCP --------------------------------------------------------
    subnet_id: int = 1
    gateway_ip: str | None = None
    dns_server_ip: str | None = None
    dhcp_pool_start: str = "10.0.0.10"
    dhcp_pool_end: str = "10.0.0.100"
    lease_type: str = "memfile"
    lease_database: str = "/var/lib/kea/kea-leases4.csv"
    valid_lifetime: int = 4000
    renew_timer: int = 1000
    rebind_timer: int = 2000

    def __post_init__(self) -> None:
        if isinstance(self.domain, str):
            self.domain = self.domain.strip().rstrip(".")

    # -- derived values --------------------------------------------------
    @property
    def lan_network(self) -> ipaddress.IPv4Network:
        return ipaddress.IPv4Network(f"{self.lan_ip}/{self.lan_prefix}", strict=False)

    @property
    def lan_network_cidr(self) -> str:
        return str(self.lan_network)

    @property
    def effective_listen_on(self) -> list[str]:
        return list(self.listen_on) if self.listen_on else [self.lan_ip]

    @property
    def effective_trusted_networks(self) -> list[str]:
        if self.trusted_networks:
            return list(self.trusted_networks)
        return ["127.0.0.1", self.lan_network_cidr]

    @property
    def effective_apex_ip(self) -> str:
        return self.apex_ip or self.lan_ip

    @property
    def effective_nameserver_ips(self) -> list[str]:
        if self.nameserver_ips:
            return list(self.nameserver_ips)
        return [self.lan_ip] * len(self.nameservers)

    @property
    def effective_gateway_ip(self) -> str:
        return self.gateway_ip or self.lan_ip

    @property
    def effective_dns_server_ip(self) -> str:
        return self.dns_server_ip or self.lan_ip

    @property
    def reverse_octets(self) -> list[str]:
        octets = str(self.lan_network.network_address).split(".")
        return list(reversed(octets[: self.lan_prefix // 8]))

    @property
    def reverse_zone(self) -> str:
        return ".".join(self.reverse_octets) + ".in-addr.arpa"

    @property
    def reverse_file_stem(self) -> str:
        octets = str(self.lan_network.network_address).split(".")
        return "db." + ".".join(octets[: self.lan_prefix // 8])

    @property
    def forward_zone_file(self) -> str:
        return f"{self.bind_dir}/db.{self.domain}"

    @property
    def reverse_zone_file(self) -> str:
        return f"{self.bind_dir}/{self.reverse_file_stem}"

    def fqdn(self, name: str) -> str:
        if name in ("", "@"):
            return f"{self.domain}."
        if name.endswith("."):
            return name
        return f"{name}.{self.domain}."

    def reverse_records(self) -> list[tuple[str, str]]:
        """(PTR owner, target) pairs, one per address, apex first.

        The owner drops the network octets and reverses what is left, so a
        /16 zone gets ``2.1`` for 192.168.1.2 instead of a bare ``2``.
        """
        network = self.lan_network
        prefix_octets = self.lan_prefix // 8
        seen: dict[str, str] = {}

        def add(ip: str, target: str) -> None:
            address = ipaddress.IPv4Address(ip)
            if address not in network:
                return
            host_octets = str(address).split(".")[prefix_octets:]
            owner = ".".join(reversed(host_octets)) or "@"
            seen.setdefault(owner, target)

        add(self.effective_apex_ip, self.fqdn("@"))
        for nameserver, ip in zip(self.nameservers, self.effective_nameserver_ips):
            add(ip, self.fqdn(nameserver))
        for host in self.hosts:
            add(host.ip, self.fqdn(host.name))

        return list(seen.items())

    # -- validation ------------------------------------------------------
    def validate(self) -> list[str]:
        errors: list[str] = []

        if not _is_domain(self.domain):
            errors.append(f"domain {self.domain!r} is not a valid DNS name")

        if not _is_ipv4(self.lan_ip):
            errors.append(f"lan_ip {self.lan_ip!r} is not a valid IPv4 address")
        for name, value in (
            ("apex_ip", self.apex_ip),
            ("wan_ip", self.wan_ip),
            ("gateway_ip", self.gateway_ip),
            ("dns_server_ip", self.dns_server_ip),
        ):
            if value is not None and not _is_ipv4(value):
                errors.append(f"{name} {value!r} is not a valid IPv4 address")

        if not 8 <= self.lan_prefix <= 32:
            errors.append("lan_prefix must be between 8 and 32")
        elif self.lan_prefix % 8 != 0:
            errors.append(
                "lan_prefix must be a multiple of 8 (8, 16, 24 or 32) so the reverse zone can be derived"
            )

        for name, value in (("bind_dir", self.bind_dir), ("bind_cache_dir", self.bind_cache_dir)):
            if not _is_safe_bind_path(value):
                errors.append(
                    f"{name} must be an absolute path using only letters, digits, dot, "
                    "underscore, dash and slash (no quotes, semicolons or '..')"
                )

        if self.dns_mode not in ("forwarder", "recursive"):
            errors.append(f"dns_mode {self.dns_mode!r} must be 'forwarder' or 'recursive'")
        elif self.dns_mode == "forwarder":
            if not self.forwarders:
                errors.append("forwarder mode needs at least one forwarder")
            for forwarder in self.forwarders:
                if not _is_ipv4(forwarder):
                    errors.append(f"forwarder {forwarder!r} is not a valid IPv4 address")

        if self.listen_on is not None:
            for address in self.listen_on:
                if not _is_ipv4(address):
                    errors.append(f"listen_on address {address!r} is not a valid IPv4 address")

        if self.trusted_networks is not None:
            if not self.trusted_networks:
                errors.append(
                    "trusted_networks must not be empty (omit it to trust 127.0.0.1 and the LAN)"
                )
            for network in self.trusted_networks:
                if not _is_network(network):
                    errors.append(f"trusted network {network!r} is not a valid IPv4 network")

        if self.allow_transfer is not None:
            for address in self.allow_transfer:
                if not (_is_ipv4(address) or _is_network(address)):
                    errors.append(
                        f"allow_transfer entry {address!r} is not an IPv4 address or network"
                    )

        if not self.nameservers:
            errors.append("at least one nameserver is required")
        for nameserver in self.nameservers:
            if not _is_host_label(nameserver):
                errors.append(f"nameserver {nameserver!r} is not a valid DNS label")
        if self.nameserver_ips is not None:
            if len(self.nameserver_ips) != len(self.nameservers):
                errors.append("nameserver_ips must have one address per nameserver")
            for address in self.nameserver_ips:
                if not _is_ipv4(address):
                    errors.append(f"nameserver address {address!r} is not a valid IPv4 address")

        if not _is_host_label(self.soa_admin):
            errors.append(f"soa_admin {self.soa_admin!r} is not a valid DNS label")

        for host in self.hosts:
            errors.extend(host.validate())

        if not isinstance(self.lan_interface, str) or not self.lan_interface.strip():
            errors.append("lan_interface is required")

        errors.extend(self.forward_soa.validate("forward_soa"))
        errors.extend(self.reverse_soa.validate("reverse_soa"))

        for name in ("valid_lifetime", "renew_timer", "rebind_timer"):
            if not _is_positive_int(getattr(self, name)):
                errors.append(f"{name} must be a positive integer")
        if all(
            _is_positive_int(getattr(self, name))
            for name in ("valid_lifetime", "renew_timer", "rebind_timer")
        ):
            if self.renew_timer >= self.rebind_timer:
                errors.append("renew_timer must be less than rebind_timer")
            if self.rebind_timer > self.valid_lifetime:
                errors.append("rebind_timer must not be greater than valid_lifetime")

        if self.lease_type != "memfile":
            errors.append(
                f"lease_type {self.lease_type!r} is not supported yet (only memfile)"
            )

        if not isinstance(self.subnet_id, int) or isinstance(self.subnet_id, bool) or self.subnet_id <= 0:
            errors.append("subnet_id must be a positive integer")

        try:
            network = self.lan_network
        except ValueError:
            network = None

        if network is not None:
            if self.apex_ip is not None and _is_ipv4(self.apex_ip):
                if ipaddress.IPv4Address(self.apex_ip) not in network:
                    errors.append(f"apex_ip {self.apex_ip} is outside {network}")

            for host in self.hosts:
                try:
                    if ipaddress.IPv4Address(host.ip) not in network:
                        errors.append(f"host {host.name!r} address {host.ip} is outside {network}")
                except ValueError:
                    pass  # already reported by HostRecord.validate

            try:
                start = ipaddress.IPv4Address(self.dhcp_pool_start)
                end = ipaddress.IPv4Address(self.dhcp_pool_end)
            except ValueError:
                errors.append("DHCP pool bounds must be valid IPv4 addresses")
            else:
                if start > end:
                    errors.append("dhcp_pool_start must not be greater than dhcp_pool_end")
                for label, address in (("start", start), ("end", end)):
                    if address not in network:
                        errors.append(f"DHCP pool {label} {address} is outside {network}")

        return errors

    # -- (de)serialisation -----------------------------------------------
    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "StudioConfig":
        if not isinstance(data, Mapping):
            raise ConfigError("settings must be a JSON object")
        known = {item.name for item in fields(cls)}
        unknown = sorted(set(data) - known)
        if unknown:
            raise ConfigError(f"unknown setting(s): {', '.join(unknown)}")

        values: dict[str, Any] = dict(data)
        for key, value in list(values.items()):
            if key == "hosts":
                if not isinstance(value, (list, tuple)):
                    raise ConfigError("hosts must be a list of {name, ip} records")
                values[key] = [_host_from_json(item) for item in value]
            elif key in _STR_FIELDS:
                if not isinstance(value, str):
                    raise ConfigError(f"{key} must be a string")
            elif key in _OPTIONAL_STR_FIELDS:
                if value is not None and not isinstance(value, str):
                    raise ConfigError(f"{key} must be a string or null")
            elif key in _INT_FIELDS:
                if isinstance(value, bool) or not isinstance(value, int):
                    raise ConfigError(f"{key} must be an integer")
            elif key in _STR_LIST_FIELDS:
                values[key] = _str_list(value, key)
            elif key in _OPTIONAL_STR_LIST_FIELDS:
                if value is not None:
                    values[key] = _str_list(value, key)
            elif key in _NESTED_SETTINGS:
                values[key] = _nested_from_json(key, value, _NESTED_SETTINGS[key])
        return cls(**values)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _str_list(value: Any, name: str) -> list[str]:
    if not isinstance(value, (list, tuple)) or not all(
        isinstance(item, str) for item in value
    ):
        raise ConfigError(f"{name} must be a list of strings")
    return list(value)


def _nested_from_json(name: str, value: Any, nested_type: type) -> Any:
    if not isinstance(value, Mapping):
        raise ConfigError(f"{name} must be an object")
    for key, item in value.items():
        if isinstance(item, bool) or not isinstance(item, int):
            raise ConfigError(f"{name}.{key} must be an integer")
    try:
        return nested_type(**value)
    except TypeError as exc:
        raise ConfigError(f"cannot read {name}: {exc}") from exc


def _host_from_json(item: Any) -> HostRecord:
    if isinstance(item, HostRecord):
        return item
    if isinstance(item, Mapping):
        try:
            name, ip = item["name"], item["ip"]
        except KeyError as exc:
            raise ConfigError(f"host record {dict(item)!r} is missing {exc.args[0]!r}") from exc
        if not isinstance(name, str) or not isinstance(ip, str):
            raise ConfigError(f"host record {dict(item)!r} needs a string name and ip")
        return HostRecord(name=name, ip=ip)
    if isinstance(item, (list, tuple)) and len(item) == 2:
        name, ip = item
        if not isinstance(name, str) or not isinstance(ip, str):
            raise ConfigError(f"host record {item!r} needs a string name and ip")
        return HostRecord(name=name, ip=ip)
    raise ConfigError(f"cannot read host record {item!r}")
