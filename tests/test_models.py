import unittest

from isc_config_studio.models import ConfigError, HostRecord, StudioConfig


class StudioConfigTests(unittest.TestCase):
    def test_reverse_zone_from_lan(self):
        config = StudioConfig()
        self.assertEqual(config.lan_network_cidr, "10.0.0.0/24")
        self.assertEqual(config.reverse_zone, "0.0.10.in-addr.arpa")
        self.assertEqual(config.reverse_file_stem, "db.10.0.0")

    def test_reverse_zone_for_slash_16(self):
        config = StudioConfig(lan_ip="192.168.1.1", lan_prefix=16)
        self.assertEqual(config.lan_network_cidr, "192.168.0.0/16")
        self.assertEqual(config.reverse_zone, "168.192.in-addr.arpa")
        self.assertEqual(config.reverse_file_stem, "db.192.168")

    def test_fqdn(self):
        config = StudioConfig()
        self.assertEqual(config.fqdn("@"), "example.com.")
        self.assertEqual(config.fqdn("www"), "www.example.com.")
        self.assertEqual(config.fqdn("www.already.example."), "www.already.example.")

    def test_domain_trailing_dot_is_normalised(self):
        self.assertEqual(StudioConfig(domain="example.com.").domain, "example.com")

    def test_reverse_records_apex_first_and_deduplicated(self):
        config = StudioConfig(
            hosts=[HostRecord("www", "10.0.0.2"), HostRecord("alias", "10.0.0.1")]
        )
        self.assertEqual(
            config.reverse_records(),
            [("1", "example.com."), ("2", "www.example.com.")],
        )

    def test_example_config_is_valid(self):
        self.assertEqual(StudioConfig().validate(), [])

    def test_validate_reports_bad_values(self):
        config = StudioConfig(domain="bad domain!", lan_ip="999.1.1.1", dns_mode="magic")
        problems = config.validate()
        self.assertTrue(any("domain" in problem for problem in problems))
        self.assertTrue(any("lan_ip" in problem for problem in problems))
        self.assertTrue(any("dns_mode" in problem for problem in problems))

    def test_prefix_must_align_to_octet(self):
        problems = StudioConfig(lan_prefix=25).validate()
        self.assertTrue(any("multiple of 8" in problem for problem in problems))

    def test_dhcp_pool_must_be_inside_subnet(self):
        problems = StudioConfig(dhcp_pool_start="10.0.1.10").validate()
        self.assertTrue(any("outside" in problem for problem in problems))

    def test_dhcp_pool_bounds(self):
        problems = StudioConfig(dhcp_pool_start="10.0.0.100", dhcp_pool_end="10.0.0.10").validate()
        self.assertTrue(any("greater" in problem for problem in problems))

    def test_host_outside_subnet(self):
        config = StudioConfig(hosts=[HostRecord("printer", "10.0.1.5")])
        self.assertTrue(any("outside" in problem for problem in config.validate()))

    def test_from_dict_round_trip(self):
        config = StudioConfig()
        self.assertEqual(StudioConfig.from_dict(config.to_dict()), config)

    def test_from_dict_accepts_pair_hosts(self):
        config = StudioConfig.from_dict({"hosts": [["www", "10.0.0.2"]]})
        self.assertEqual(config.hosts, [HostRecord("www", "10.0.0.2")])

    def test_from_dict_rejects_unknown_keys(self):
        with self.assertRaises(ConfigError):
            StudioConfig.from_dict({"domian": "example.com"})


if __name__ == "__main__":
    unittest.main()
