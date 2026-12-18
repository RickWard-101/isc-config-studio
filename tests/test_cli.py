import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from isc_config_studio import validators
from isc_config_studio.cli import main


class CliTests(unittest.TestCase):
    def _run(self, argv):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_generate_and_validate_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out"
            code, stdout, _ = self._run(["generate", "--output", str(output)])
            self.assertEqual(code, 0)
            self.assertIn("Wrote 6 config files", stdout)
            self.assertTrue((output / "kea-dhcp4.conf").exists())

            with mock.patch.object(validators.shutil, "which", return_value=None):
                code, stdout, _ = self._run(["validate", "--dir", str(output)])
            self.assertEqual(code, 0)
            self.assertIn("6 checks, 0 failed, 6 skipped", stdout)

    def test_validate_require_tools_fails_when_tools_are_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out"
            self._run(["generate", "--output", str(output)])
            with mock.patch.object(validators.shutil, "which", return_value=None):
                code, _, stderr = self._run(
                    ["validate", "--dir", str(output), "--require-tools"]
                )
        self.assertEqual(code, 1)
        self.assertIn("--require-tools", stderr)

    def test_validate_require_tools_fails_on_empty_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out"
            output.mkdir()
            (output / "manifest.json").write_text(json.dumps({"files": []}), encoding="utf-8")
            code, _, stderr = self._run(
                ["validate", "--dir", str(output), "--require-tools"]
            )
        self.assertEqual(code, 1)
        self.assertIn("no files", stderr)

    def test_generate_single_layout_writes_zones_txt(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out"
            code, _, _ = self._run(
                ["generate", "--layout", "single", "--output", str(output)]
            )
            self.assertEqual(code, 0)
            self.assertTrue((output / "named.conf").exists())
            self.assertTrue((output / "zones.txt").exists())

    def test_generate_prints_to_stdout_without_output(self):
        code, stdout, _ = self._run(["generate"])
        self.assertEqual(code, 0)
        self.assertIn("===== named.conf.local =====", stdout)
        self.assertIn('zone "example.com" IN {', stdout)

    def test_generate_rejects_invalid_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            settings.write_text(json.dumps({"domain": "bad domain"}), encoding="utf-8")
            code, _, stderr = self._run(["generate", "--config", str(settings)])
        self.assertEqual(code, 2)
        self.assertIn("domain", stderr)

    def test_generate_rejects_unknown_setting(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            settings.write_text(json.dumps({"domian": "example.com"}), encoding="utf-8")
            code, _, stderr = self._run(["generate", "--config", str(settings)])
        self.assertEqual(code, 2)
        self.assertIn("unknown setting", stderr)

    def test_validate_without_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, stderr = self._run(["validate", "--dir", tmp])
        self.assertEqual(code, 2)
        self.assertIn("generate the configs first", stderr)

    def test_example_is_loadable(self):
        code, stdout, _ = self._run(["example"])
        self.assertEqual(code, 0)
        self.assertIn('"domain": "example.com"', stdout)


if __name__ == "__main__":
    unittest.main()
