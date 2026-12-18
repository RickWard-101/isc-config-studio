"""Run the generated files through the real ISC tools when they exist.

``named-checkconf``, ``named-checkzone`` and ``kea-dhcp4`` are not Python
dependencies, so a missing tool is reported as ``skipped`` instead of an
error.  Install ``bind9utils`` and ``kea-dhcp4-server`` to run them for real,
and use the CLI's ``--require-tools`` flag to turn a skip into a failure.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .models import ConfigError
from .paths import safe_child

OK = "ok"
ERROR = "error"
SKIPPED = "skipped"

CHECK_TIMEOUT = 60  # seconds

KNOWN_ROLES = frozenset({"bind-main", "bind-conf", "bind-zone", "kea-conf", "meta"})


@dataclass(frozen=True)
class CheckResult:
    """Outcome of one external check."""

    tool: str
    target: str
    status: str
    detail: str = ""

    @property
    def failed(self) -> bool:
        return self.status == ERROR

    @property
    def skipped(self) -> bool:
        return self.status == SKIPPED


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
        timeout=CHECK_TIMEOUT,
    )


def _execute(
    tool: str,
    target: str,
    command: list[str],
    *,
    prefer_stdout: bool = False,
) -> CheckResult:
    if not shutil.which(tool):
        return CheckResult(tool, target, SKIPPED, f"{tool} is not installed")
    try:
        result = _run(command)
    except subprocess.TimeoutExpired:
        return CheckResult(tool, target, ERROR, f"timed out after {CHECK_TIMEOUT}s")
    except OSError as exc:
        return CheckResult(tool, target, ERROR, str(exc))
    if prefer_stdout:
        detail = (result.stdout or result.stderr).strip()
    else:
        detail = (result.stderr or result.stdout).strip()
    status = OK if result.returncode == 0 else ERROR
    return CheckResult(tool, target, status, detail)


def check_bind_conf(path: Path) -> CheckResult:
    return _execute("named-checkconf", str(path), ["named-checkconf", str(path)])


def check_zone(zone: str, path: Path) -> CheckResult:
    return _execute(
        "named-checkzone",
        f"{zone} {path}",
        ["named-checkzone", zone, str(path)],
        prefer_stdout=True,
    )


def check_kea(path: Path) -> CheckResult:
    return _execute("kea-dhcp4", str(path), ["kea-dhcp4", "-t", str(path)])


def validate_directory(directory: Path) -> list[CheckResult]:
    """Validate every file listed in a ``generate`` output manifest."""
    directory = Path(directory)
    manifest_path = directory / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"{manifest_path} not found - generate the configs first")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, Mapping):
        raise ConfigError(f"{manifest_path} must contain a JSON object")
    entries = manifest.get("files", [])
    if not isinstance(entries, list):
        raise ConfigError(f"{manifest_path}: 'files' must be a list")

    results: list[CheckResult] = []
    for entry in entries:
        if not isinstance(entry, Mapping):
            raise ConfigError(f"{manifest_path}: every entry must be an object, got {entry!r}")
        name = entry.get("path")
        if not isinstance(name, str):
            raise ConfigError(f"{manifest_path}: entry {entry!r} has no string path")
        role = entry.get("role")
        if role not in KNOWN_ROLES:
            raise ConfigError(f"{manifest_path}: unknown role {role!r} for {name}")
        path = safe_child(directory, name)
        if role in ("bind-main", "bind-conf"):
            results.append(check_bind_conf(path))
        elif role == "bind-zone":
            zone = entry.get("zone")
            if not isinstance(zone, str):
                raise ConfigError(f"{manifest_path}: zone entry {name} has no zone name")
            results.append(check_zone(zone, path))
        elif role == "kea-conf":
            results.append(check_kea(path))
    return results
