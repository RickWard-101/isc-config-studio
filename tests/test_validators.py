import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from isc_config_studio import validators
from isc_config_studio.generators import generate_all, write_output
from isc_config_studio.models import ConfigError, StudioConfig
from isc_config_studio.validators import (
    ERROR,
    OK,
    SKIPPED,
    check_bind_conf,
    check_kea,
    check_zone,
    validate_directory,
)


def _completed(returncode, stdout="", stderr=""):
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr=stderr)


class ValidatorTests(unittest.TestCase):
    def test_missing_tool_is_skipped(self):
        with mock.patch.object(validators.shutil, "which", return_value=None):
            result = check_bind_conf(Path("named.conf.local"))
        self.assertEqual(result.status, SKIPPED)
        self.assertIn("not installed", result.detail)

    def test_check_ok(self):
        with mock.patch.object(validators.shutil, "which", return_value="/usr/bin/named-checkconf"), \
                mock.patch.object(validators.subprocess, "run", return_value=_completed(0)):
            result = check_bind_conf(Path("named.conf.local"))
        self.assertEqual(result.status, OK)
        self.assertFalse(result.failed)

    def test_check_error_keeps_tool_output(self):
        with mock.patch.object(validators.shutil, "which", return_value="/usr/sbin/named-checkzone"), \
                mock.patch.object(
                    validators.subprocess,
                    "run",
                    return_value=_completed(1, stdout="zone example.com/IN: has no NS records"),
                ):
            result = check_zone("example.com", Path("db.example.com"))
        self.assertEqual(result.status, ERROR)
        self.assertTrue(result.failed)
        self.assertIn("no NS records", result.detail)

    def test_kea_check_invokes_test_flag(self):
        with mock.patch.object(validators.shutil, "which", return_value="/usr/sbin/kea-dhcp4"), \
                mock.patch.object(
                    validators.subprocess, "run", return_value=_completed(0)
                ) as run:
            result = check_kea(Path("kea-dhcp4.conf"))
        self.assertEqual(result.status, OK)
        run.assert_called_once_with(
            ["kea-dhcp4", "-t", "kea-dhcp4.conf"],
            capture_output=True,
            text=True,
            check=False,
            timeout=validators.CHECK_TIMEOUT,
        )

    def test_timeout_is_reported_as_error(self):
        with mock.patch.object(validators.shutil, "which", return_value="/usr/bin/named-checkconf"), \
                mock.patch.object(
                    validators.subprocess,
                    "run",
                    side_effect=subprocess.TimeoutExpired(cmd="named-checkconf", timeout=1),
                ):
            result = check_bind_conf(Path("named.conf"))
        self.assertEqual(result.status, ERROR)
        self.assertIn("timed out", result.detail)

    def test_validate_directory_reads_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out"
            write_output(generate_all(StudioConfig()), output)
            with mock.patch.object(validators.shutil, "which", return_value=None):
                results = validate_directory(output)

        self.assertEqual(len(results), 6)
        self.assertTrue(all(result.status == SKIPPED for result in results))
        zone_targets = [result.target for result in results if result.tool == "named-checkzone"]
        self.assertTrue(any("example.com" in target for target in zone_targets))
        self.assertTrue(any("in-addr.arpa" in target for target in zone_targets))

    def test_validate_directory_rejects_escaping_manifest_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out"
            output.mkdir()
            manifest = {"files": [{"path": "../outside.conf", "role": "bind-conf"}]}
            (output / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaises(ValueError):
                validate_directory(output)

    def test_validate_directory_rejects_bad_manifest_structure(self):
        payloads = [
            "[]",
            json.dumps({"files": "nope"}),
            json.dumps({"files": ["nope"]}),
            json.dumps({"files": [{"path": "x.conf", "role": "mystery"}]}),
            json.dumps({"files": [{"role": "bind-conf"}]}),
            json.dumps({"files": [{"path": "db.example.com", "role": "bind-zone"}]}),
        ]
        for payload in payloads:
            with self.subTest(payload=payload), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / "out"
                output.mkdir()
                (output / "manifest.json").write_text(payload, encoding="utf-8")
                with self.assertRaises(ConfigError):
                    validate_directory(output)

    def test_validate_directory_without_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                validate_directory(Path(tmp))


if __name__ == "__main__":
    unittest.main()
