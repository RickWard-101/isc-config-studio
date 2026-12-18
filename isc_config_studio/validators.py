"""Run the generated files through the real ISC tools when they exist.

``named-checkconf``, ``named-checkzone`` and ``kea-dhcp4`` are not Python
dependencies, so a missing tool is reported as ``skipped`` instead of an
error.  Install ``bind9utils`` and ``kea-dhcp4-server`` to run them for real.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

OK = "ok"
ERROR = "error"
SKIPPED = "skipped"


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


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, text=True, check=False)


def _missing(tool: str) -> str | None:
    if shutil.which(tool):
        return None
    return f"{tool} is not installed"


def check_bind_conf(path: Path) -> CheckResult:
    tool = "named-checkconf"
    missing = _missing(tool)
    if missing:
        return CheckResult(tool, str(path), SKIPPED, missing)
    result = _run([tool, str(path)])
    detail = (result.stderr or result.stdout).strip()
    if result.returncode == 0:
        return CheckResult(tool, str(path), OK, detail)
    return CheckResult(tool, str(path), ERROR, detail)


def check_zone(zone: str, path: Path) -> CheckResult:
    tool = "named-checkzone"
    target = f"{zone} {path}"
    missing = _missing(tool)
    if missing:
        return CheckResult(tool, target, SKIPPED, missing)
    result = _run([tool, zone, str(path)])
    detail = (result.stdout or result.stderr).strip()
    if result.returncode == 0:
        return CheckResult(tool, target, OK, detail)
    return CheckResult(tool, target, ERROR, detail)


def check_kea(path: Path) -> CheckResult:
    tool = "kea-dhcp4"
    missing = _missing(tool)
    if missing:
        return CheckResult(tool, str(path), SKIPPED, missing)
    result = _run([tool, "-t", str(path)])
    detail = (result.stderr or result.stdout).strip()
    if result.returncode == 0:
        return CheckResult(tool, str(path), OK, detail)
    return CheckResult(tool, str(path), ERROR, detail)


def validate_directory(directory: Path) -> list[CheckResult]:
    """Validate every file listed in a ``generate`` output manifest."""
    directory = Path(directory)
    manifest_path = directory / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"{manifest_path} not found - generate the configs first")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    results: list[CheckResult] = []
    for entry in manifest.get("files", []):
        path = directory / entry["path"]
        role = entry.get("role")
        if role == "bind-conf":
            results.append(check_bind_conf(path))
        elif role == "bind-zone":
            results.append(check_zone(entry["zone"], path))
        elif role == "kea-conf":
            results.append(check_kea(path))
    return results
