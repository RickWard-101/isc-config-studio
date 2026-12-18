"""Path helpers shared by the writer and the validator."""

from __future__ import annotations

from pathlib import Path


def safe_child(directory: Path, name: str) -> Path:
    """Join *name* under *directory*, refusing anything that escapes it."""
    if not isinstance(name, str) or not name:
        raise ValueError("empty file name")
    relative = Path(name)
    if relative.is_absolute():
        raise ValueError(f"{name!r} must be relative to {directory}")
    base = Path(directory).resolve()
    target = (base / relative).resolve()
    if target == base or not target.is_relative_to(base):
        raise ValueError(f"{name!r} escapes {directory}")
    return target
