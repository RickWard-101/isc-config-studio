import tempfile
import unittest
from pathlib import Path
from unittest import mock

from isc_config_studio import gui
from isc_config_studio.models import ConfigError, StudioConfig
from isc_config_studio.validators import CheckResult

FORM = {
    "domain": "example.com",
    "lan_ip": "10.0.0.1",
    "lan_prefix": "24",
    "lan_interface": "enp2s0",
    "wan_interface": "enp1s0",
    "dhcp_pool_start": "10.0.0.10",
    "dhcp_pool_end": "10.0.0.100",
    "gateway_ip": "",
    "dns_server_ip": "",
    "valid_lifetime": "4000",
    "renew_timer": "1000",
    "rebind_timer": "2000",
    "forwarders": "1.1.1.1, 8.8.8.8",
    "dns_mode": "forwarder",
}


class ConfigFromFormTests(unittest.TestCase):
    def test_builds_the_example_config(self):
        self.assertEqual(gui.config_from_form(FORM), StudioConfig())

    def test_blank_optional_ips_stay_none(self):
        config = gui.config_from_form(FORM)
        self.assertIsNone(config.gateway_ip)
        self.assertIsNone(config.dns_server_ip)

    def test_filled_optional_ips(self):
        config = gui.config_from_form(
            dict(FORM, gateway_ip="10.0.0.254", dns_server_ip="10.0.0.53")
        )
        self.assertEqual(config.gateway_ip, "10.0.0.254")
        self.assertEqual(config.dns_server_ip, "10.0.0.53")

    def test_forwarders_are_split(self):
        config = gui.config_from_form(dict(FORM, forwarders="9.9.9.9, 1.0.0.1"))
        self.assertEqual(config.forwarders, ["9.9.9.9", "1.0.0.1"])

    def test_bad_number_raises_config_error(self):
        with self.assertRaises(ConfigError):
            gui.config_from_form(dict(FORM, lan_prefix="twenty-four"))

    def test_missing_keys_fall_back_to_defaults(self):
        self.assertEqual(gui.config_from_form({}), StudioConfig())


class HeadlessHelperTests(unittest.TestCase):
    def test_format_results(self):
        results = [
            CheckResult("named-checkconf", "named.conf", "ok"),
            CheckResult("kea-dhcp4", "kea-dhcp4.conf", "error", "boom"),
            CheckResult("named-checkzone", "example.com db", "skipped", "not installed"),
        ]
        text = gui.format_results(results)
        self.assertIn("OK   named-checkconf", text)
        self.assertIn("FAIL kea-dhcp4", text)
        self.assertIn("boom", text)
        self.assertIn("SKIP named-checkzone", text)
        self.assertIn("3 checks, 1 failed, 1 skipped", text)

    def test_run_validation_renders_into_a_temp_directory(self):
        with mock.patch.object(gui, "validate_directory", return_value=[]) as validate:
            results = gui.run_validation(StudioConfig())
        self.assertEqual(results, [])
        directory = validate.call_args.args[0]
        self.assertIsInstance(directory, Path)
        self.assertIn("isc-config-studio-", directory.name)

    def test_save_configs(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "saved"
            written = gui.save_configs(StudioConfig(), output)
            self.assertTrue((output / "named.conf.local").exists())
            self.assertTrue((output / "kea-dhcp4.conf").exists())
            self.assertEqual(written[-1].name, "manifest.json")


def _tk_available() -> bool:
    if gui.tk is None:
        return False
    try:
        root = gui.tk.Tk()
    except Exception:
        return False
    root.destroy()
    return True


@unittest.skipUnless(_tk_available(), "Tkinter or a display is not available")
class WindowSmokeTests(unittest.TestCase):
    def test_window_builds_and_previews_every_file(self):
        root = gui.tk.Tk()
        try:
            app = gui.App(root)
            root.update_idletasks()
            self.assertEqual(len(app.files), 6)
            self.assertEqual(len(app.notebook.tabs()), 6)
            self.assertIn("Generated 6 files", app.status.get("1.0", "end"))

            app.vars["domain"].set("home.lan")
            app.generate()
            self.assertIn("db.home.lan", [generated.name for generated in app.files])

            app.vars["lan_prefix"].set("abc")
            app.generate()
            self.assertIn("error:", app.status.get("1.0", "end"))
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
