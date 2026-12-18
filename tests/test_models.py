import unittest

from isc_config_studio.models import ConfigError, HostRecord, SoaSettings, StudioConfig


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

    def test_forward_and_reverse_soa_are_separate(self):
        config = StudioConfig()
        config.reverse_soa.serial = 42
        self.assertEqual(config.forward_soa.serial, 1)
        self.assertEqual(config.reverse_soa.serial, 42)

    def test_soa_settings_from_dict(self):
        config = StudioConfig.from_dict(
            {"forward_soa": {"ttl": 300}, "reverse_soa": {"serial": 7}}
        )
        self.assertEqual(config.forward_soa.ttl, 300)
        self.assertEqual(config.forward_soa.refresh, 86400)
        self.assertEqual(config.reverse_soa.serial, 7)

    def test_from_dict_rejects_unknown_soa_key(self):
        with self.assertRaises(ConfigError):
            StudioConfig.from_dict({"forward_soa": {"tttl": 300}})

    def test_effective_values_default(self):
        config = StudioConfig()
        self.assertEqual(config.effective_listen_on, ["10.0.0.1"])
        self.assertEqual(config.effective_trusted_networks, ["127.0.0.1", "10.0.0.0/24"])
        self.assertEqual(config.effective_apex_ip, "10.0.0.1")
        self.assertEqual(config.effective_nameserver_ips, ["10.0.0.1", "10.0.0.1"])

    def test_effective_values_override(self):
        config = StudioConfig(
            listen_on=["10.0.0.1", "127.0.0.1"],
            trusted_networks=["192.168.0.0/16"],
            apex_ip="10.0.0.5",
            nameserver_ips=["10.0.0.1", "10.0.0.53"],
        )
        self.assertEqual(config.effective_listen_on, ["10.0.0.1", "127.0.0.1"])
        self.assertEqual(config.effective_trusted_networks, ["192.168.0.0/16"])
        self.assertEqual(config.effective_apex_ip, "10.0.0.5")
        self.assertEqual(config.effective_nameserver_ips, ["10.0.0.1", "10.0.0.53"])

    def test_reverse_records_include_nameserver_ips(self):
        config = StudioConfig(nameserver_ips=["10.0.0.1", "10.0.0.53"])
        self.assertEqual(
            config.reverse_records(),
            [("1", "example.com."), ("53", "ns2.example.com."), ("2", "www.example.com.")],
        )

    def test_reverse_records_keep_host_octets_for_short_prefixes(self):
        config = StudioConfig(
            lan_ip="192.168.1.1",
            lan_prefix=16,
            hosts=[HostRecord("one", "192.168.1.2"), HostRecord("two", "192.168.2.2")],
        )
        self.assertEqual(
            config.reverse_records(),
            [("1.1", "example.com."), ("2.1", "one.example.com."), ("2.2", "two.example.com.")],
        )

    def test_validate_reports_new_field_errors(self):
        config = StudioConfig(
            trusted_networks=["10.0.0.0/33"],
            listen_on=["not-an-ip"],
            soa_admin="bad admin!",
            nameserver_ips=["10.0.0.1"],
            subnet_id=0,
        )
        problems = config.validate()
        self.assertTrue(any("trusted network" in problem for problem in problems))
        self.assertTrue(any("listen_on" in problem for problem in problems))
        self.assertTrue(any("soa_admin" in problem for problem in problems))
        self.assertTrue(any("one address per nameserver" in problem for problem in problems))
        self.assertTrue(any("subnet_id" in problem for problem in problems))

    def test_from_dict_rejects_wrong_types(self):
        payloads = [
            {"forward_soa": {"ttl": "604800"}},
            {"nameservers": "ns1"},
            {"hosts": [{"name": "www"}]},
            {"lan_prefix": "24"},
            {"wan_ip": 42},
            {"trusted_networks": [10]},
        ]
        for payload in payloads:
            with self.subTest(payload=payload):
                with self.assertRaises(ConfigError):
                    StudioConfig.from_dict(payload)

    def test_bind_paths_must_be_safe(self):
        unsafe = [
            '/etc/bind"; }; zone "evil',
            "/etc/bind\nzone evil",
            "/etc/../bind",
            "relative/path",
        ]
        for value in unsafe:
            with self.subTest(value=value):
                problems = StudioConfig(bind_dir=value).validate()
                self.assertTrue(any("bind_dir" in problem for problem in problems))
        problems = StudioConfig(bind_cache_dir="/tmp/../etc").validate()
        self.assertTrue(any("bind_cache_dir" in problem for problem in problems))

    def test_timer_relationships(self):
        problems = StudioConfig(renew_timer=3000, rebind_timer=2000).validate()
        self.assertTrue(any("renew_timer" in problem for problem in problems))
        problems = StudioConfig(rebind_timer=5000).validate()
        self.assertTrue(any("rebind_timer" in problem for problem in problems))

    def test_soa_timer_sanity(self):
        problems = StudioConfig(forward_soa=SoaSettings(refresh=1, retry=999999)).validate()
        self.assertTrue(any("retry" in problem for problem in problems))
        problems = StudioConfig(reverse_soa=SoaSettings(expire=1000)).validate()
        self.assertTrue(any("expire" in problem for problem in problems))
        problems = StudioConfig(forward_soa=SoaSettings(serial=2**32)).validate()
        self.assertTrue(any("32 bits" in problem for problem in problems))

    def test_lease_type_is_restricted_to_memfile(self):
        self.assertEqual(StudioConfig().validate(), [])
        problems = StudioConfig(lease_type="mysql").validate()
        self.assertTrue(any("lease_type" in problem for problem in problems))

    def test_gateway_and_dns_default_to_lan_ip(self):
        config = StudioConfig()
        self.assertEqual(config.effective_gateway_ip, "10.0.0.1")
        self.assertEqual(config.effective_dns_server_ip, "10.0.0.1")
        config = StudioConfig(gateway_ip="10.0.0.254", dns_server_ip="10.0.0.53")
        self.assertEqual(config.effective_gateway_ip, "10.0.0.254")
        self.assertEqual(config.effective_dns_server_ip, "10.0.0.53")

    def test_allow_transfer_entries_are_checked(self):
        self.assertEqual(StudioConfig(allow_transfer=["192.168.122.122"]).validate(), [])
        problems = StudioConfig(allow_transfer=["not-an-ip"]).validate()
        self.assertTrue(any("allow_transfer" in problem for problem in problems))


if __name__ == "__main__":
    unittest.main()
