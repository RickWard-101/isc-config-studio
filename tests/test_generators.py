import json
import tempfile
import unittest
from pathlib import Path

from isc_config_studio.generators import (
    MANIFEST_NAME,
    GeneratedFile,
    generate_all,
    generate_forward_zone,
    generate_kea_dhcp4,
    generate_named_conf_local,
    generate_named_conf_options,
    generate_reverse_zone,
    write_output,
)
from isc_config_studio.models import ConfigError, StudioConfig


class GeneratorTests(unittest.TestCase):
    def setUp(self):
        self.config = StudioConfig()

    def test_generate_all_names(self):
        names = [generated.name for generated in generate_all(self.config)]
        self.assertEqual(
            names,
            [
                "named.conf",
                "named.conf.local",
                "named.conf.options",
                "db.example.com",
                "db.10.0.0",
                "kea-dhcp4.conf",
            ],
        )

    def test_main_named_conf_includes_fragments(self):
        files = {generated.name: generated for generated in generate_all(self.config)}
        main = files["named.conf"].content
        self.assertIn('include "/etc/bind/named.conf.options";', main)
        self.assertIn('include "/etc/bind/named.conf.local";', main)

    def test_generate_all_single_layout(self):
        files = generate_all(self.config, layout="single")
        self.assertEqual(
            [generated.name for generated in files],
            ["named.conf", "db.example.com", "db.10.0.0", "kea-dhcp4.conf", "zones.txt"],
        )
        named_conf = files[0].content
        self.assertIn("options {", named_conf)
        self.assertIn('zone "example.com" IN {', named_conf)
        self.assertEqual(
            files[-1].content,
            "example.com db.example.com\n0.0.10.in-addr.arpa db.10.0.0\n",
        )

    def test_generate_all_rejects_unknown_layout(self):
        with self.assertRaises(ValueError):
            generate_all(self.config, layout="fancy")

    def test_named_conf_local(self):
        text = generate_named_conf_local(self.config)
        self.assertIn('zone "example.com" IN {', text)
        self.assertIn('zone "0.0.10.in-addr.arpa" IN {', text)
        self.assertIn('file "/etc/bind/db.example.com";', text)
        self.assertIn('file "/etc/bind/db.10.0.0";', text)

    def test_named_conf_options_forwarder_mode(self):
        text = generate_named_conf_options(self.config)
        self.assertIn('directory "/var/cache/bind";', text)
        self.assertIn("listen-on { 10.0.0.1; };", text)
        self.assertIn("allow-query { trusted; };", text)
        self.assertIn("10.0.0.0/24;", text)
        self.assertIn("forwarders {", text)
        self.assertIn("1.1.1.1;", text)
        self.assertIn("forward only;", text)
        self.assertNotIn("recursion yes;", text)

    def test_named_conf_options_recursive_mode(self):
        text = generate_named_conf_options(StudioConfig(dns_mode="recursive"))
        self.assertIn("recursion yes;", text)
        self.assertIn("forwarders {};", text)
        self.assertNotIn("forward only;", text)

    def test_forward_zone(self):
        text = generate_forward_zone(self.config)
        self.assertIn("$TTL    604800", text)
        self.assertIn("@       IN      SOA     ns1.example.com. admin.example.com. (", text)
        self.assertIn("@       IN      NS      ns1.example.com.", text)
        self.assertIn("@       IN      NS      ns2.example.com.", text)
        self.assertIn("ns1     IN      A       10.0.0.1", text)
        self.assertIn("ns2     IN      A       10.0.0.1", text)
        self.assertIn("@       IN      A       10.0.0.1", text)
        self.assertIn("www     IN      A       10.0.0.2", text)

    def test_reverse_zone(self):
        text = generate_reverse_zone(self.config)
        self.assertIn("$TTL    86400", text)
        self.assertIn("@       IN      NS      ns1.example.com.", text)
        self.assertIn("1       IN      PTR     example.com.", text)
        self.assertIn("2       IN      PTR     www.example.com.", text)

    def test_kea_conf_is_valid_json_with_example_values(self):
        document = json.loads(generate_kea_dhcp4(self.config))
        dhcp4 = document["Dhcp4"]
        self.assertEqual(dhcp4["interfaces-config"]["interfaces"], ["enp2s0"])
        self.assertEqual(dhcp4["lease-database"]["name"], "/var/lib/kea/kea-leases4.csv")
        subnet = dhcp4["subnet4"][0]
        self.assertEqual(subnet["subnet"], "10.0.0.0/24")
        self.assertEqual(subnet["pools"], [{"pool": "10.0.0.10 - 10.0.0.100"}])
        options = {item["name"]: item["data"] for item in subnet["option-data"]}
        self.assertEqual(options["routers"], "10.0.0.1")
        self.assertEqual(options["domain-name-servers"], "10.0.0.1")
        self.assertEqual(options["domain-name"], "example.com")

    def test_custom_values_flow_through(self):
        config = StudioConfig(
            domain="home.lan",
            lan_ip="192.168.50.1",
            lan_prefix=24,
            hosts=[],
        )
        self.assertIn('zone "50.168.192.in-addr.arpa" IN {', generate_named_conf_local(config))
        self.assertIn("listen-on { 192.168.50.1; };", generate_named_conf_options(config))
        self.assertIn("192.168.50.0/24", generate_kea_dhcp4(config))

    def test_options_use_trusted_and_listen_overrides(self):
        config = StudioConfig(
            listen_on=["10.0.0.1", "127.0.0.1"],
            trusted_networks=["127.0.0.1", "10.0.0.0/24", "192.168.0.0/16"],
        )
        text = generate_named_conf_options(config)
        self.assertIn("    listen-on { 10.0.0.1; 127.0.0.1; };", text)
        self.assertIn("    192.168.0.0/16;", text)

    def test_forward_and_reverse_zones_use_their_own_soa(self):
        config = StudioConfig()
        config.forward_soa.serial = 11
        config.reverse_soa.serial = 22
        config.reverse_soa.ttl = 300
        forward = generate_forward_zone(config)
        reverse = generate_reverse_zone(config)
        self.assertIn("$TTL    604800", forward)
        self.assertIn("$TTL    300", reverse)
        self.assertIn("11        ; Serial number", forward)
        self.assertIn("22        ; Serial number", reverse)

    def test_apex_and_nameserver_ip_overrides(self):
        config = StudioConfig(apex_ip="10.0.0.5", nameserver_ips=["10.0.0.1", "10.0.0.2"])
        text = generate_forward_zone(config)
        self.assertIn("@       IN      A       10.0.0.5", text)
        self.assertIn("ns2     IN      A       10.0.0.2", text)

    def test_kea_subnet_id(self):
        document = json.loads(generate_kea_dhcp4(StudioConfig(subnet_id=7)))
        self.assertEqual(document["Dhcp4"]["subnet4"][0]["id"], 7)

    def test_kea_gateway_and_dns_options(self):
        document = json.loads(
            generate_kea_dhcp4(StudioConfig(gateway_ip="10.0.0.254", dns_server_ip="10.0.0.53"))
        )
        options = {
            item["name"]: item["data"]
            for item in document["Dhcp4"]["subnet4"][0]["option-data"]
        }
        self.assertEqual(options["routers"], "10.0.0.254")
        self.assertEqual(options["domain-name-servers"], "10.0.0.53")

    def test_kea_lease_database_is_memfile(self):
        document = json.loads(generate_kea_dhcp4(StudioConfig()))
        self.assertEqual(
            document["Dhcp4"]["lease-database"],
            {"type": "memfile", "persist": True, "name": "/var/lib/kea/kea-leases4.csv"},
        )

    def test_soa_admin_is_used_in_both_zones(self):
        config = StudioConfig(soa_admin="hostmaster")
        self.assertIn(
            "ns1.example.com. hostmaster.example.com. (", generate_forward_zone(config)
        )
        self.assertIn(
            "ns1.example.com. hostmaster.example.com. (", generate_reverse_zone(config)
        )

    def test_allow_transfer_block(self):
        text = generate_named_conf_local(StudioConfig(allow_transfer=["192.168.122.122"]))
        self.assertEqual(text.count("allow-transfer"), 2)
        self.assertIn("        192.168.122.122;", text)
        self.assertNotIn("allow-transfer", generate_named_conf_local(self.config))

    def test_empty_nameservers_raise_clear_error(self):
        with self.assertRaises(ConfigError):
            generate_all(StudioConfig(nameservers=[]))

    def test_write_output_rejects_escaping_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out"
            with self.assertRaises(ValueError):
                write_output(
                    [GeneratedFile("../evil.conf", "bind-conf", "zone evil {}")], output
                )
            self.assertFalse((Path(tmp) / "evil.conf").exists())

    def test_write_output_writes_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out"
            written = write_output(generate_all(self.config), output)

            self.assertTrue((output / "named.conf.local").exists())
            manifest = json.loads((output / MANIFEST_NAME).read_text(encoding="utf-8"))
            roles = {entry["path"]: entry["role"] for entry in manifest["files"]}
            self.assertEqual(roles["db.example.com"], "bind-zone")
            self.assertEqual(roles["kea-dhcp4.conf"], "kea-conf")
            zones = {
                entry["path"]: entry["zone"]
                for entry in manifest["files"]
                if "zone" in entry
            }
            self.assertEqual(zones["db.example.com"], "example.com")
            self.assertEqual(zones["db.10.0.0"], "0.0.10.in-addr.arpa")
            self.assertIn(output / MANIFEST_NAME, written)


if __name__ == "__main__":
    unittest.main()
