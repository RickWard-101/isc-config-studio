import json
import tempfile
import unittest
from pathlib import Path

from isc_config_studio.generators import (
    MANIFEST_NAME,
    generate_all,
    generate_forward_zone,
    generate_kea_dhcp4,
    generate_named_conf_local,
    generate_named_conf_options,
    generate_reverse_zone,
    write_output,
)
from isc_config_studio.models import StudioConfig


class GeneratorTests(unittest.TestCase):
    def setUp(self):
        self.config = StudioConfig()

    def test_generate_all_names(self):
        names = [generated.name for generated in generate_all(self.config)]
        self.assertEqual(
            names,
            [
                "named.conf.local",
                "named.conf.options",
                "db.example.com",
                "db.10.0.0",
                "kea-dhcp4.conf",
            ],
        )

    def test_named_conf_local(self):
        text = generate_named_conf_local(self.config)
        self.assertIn('zone "example.com" IN {', text)
        self.assertIn('zone "0.0.10.in-addr.arpa" IN {', text)
        self.assertIn('file "/etc/bind/db.example.com";', text)
        self.assertIn('file "/etc/bind/db.10.0.0";', text)

    def test_named_conf_options_forwarder_mode(self):
        text = generate_named_conf_options(self.config)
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
