"""Command line interface: generate and validate ISC config files."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .generators import MANIFEST_NAME, generate_all, write_output
from .models import ConfigError, StudioConfig
from .validators import ERROR, SKIPPED, validate_directory


def _load_config(path: Path | None) -> StudioConfig:
    if path is None:
        return StudioConfig()
    data = json.loads(path.read_text(encoding="utf-8"))
    return StudioConfig.from_dict(data)


def _cmd_generate(args: argparse.Namespace) -> int:
    try:
        config = _load_config(args.config)
    except (OSError, json.JSONDecodeError, ConfigError) as exc:
        print(f"error: could not read settings: {exc}", file=sys.stderr)
        return 2

    problems = config.validate()
    if problems:
        for problem in problems:
            print(f"error: {problem}", file=sys.stderr)
        return 2

    files = generate_all(config, layout=args.layout)
    if args.print_output or args.output is None:
        for generated in files:
            print(f"===== {generated.name} =====")
            print(generated.content, end="")
        return 0

    written = write_output(files, args.output)
    print(
        f"Wrote {len(files)} config files and {MANIFEST_NAME} to {args.output} "
        f"({len(written)} files)"
    )
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    try:
        results = validate_directory(args.directory)
    except (OSError, json.JSONDecodeError, KeyError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    failed = 0
    skipped = 0
    for result in results:
        if result.status == ERROR:
            failed += 1
            print(f"FAIL {result.tool}: {result.target}")
            if result.detail:
                print(f"     {result.detail}")
        elif result.status == SKIPPED:
            skipped += 1
            print(f"SKIP {result.tool}: {result.target} ({result.detail})")
        else:
            print(f"OK   {result.tool}: {result.target}")

    print(f"{len(results)} checks, {failed} failed, {skipped} skipped")
    if args.require_tools and not results:
        print("error: the manifest lists no files to validate", file=sys.stderr)
        return 1
    if args.require_tools and skipped:
        print(
            "error: --require-tools was given but some validators are missing",
            file=sys.stderr,
        )
        return 1
    if results and skipped == len(results):
        print("Install bind9utils and kea-dhcp4-server to run the real validators.")
    return 1 if failed else 0


def _cmd_example(_args: argparse.Namespace) -> int:
    print(json.dumps(StudioConfig().to_dict(), indent=2))
    return 0


def _cmd_gui(_args: argparse.Namespace) -> int:
    from .gui import launch

    return launch()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="isc-config-studio",
        description="Generate and validate ISC BIND 9 and Kea DHCP configuration files.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    generate = subparsers.add_parser(
        "generate", help="render BIND 9 and Kea DHCP config files"
    )
    generate.add_argument(
        "-o",
        "--output",
        type=Path,
        help="directory to write the files into (prints to stdout when omitted)",
    )
    generate.add_argument(
        "-c", "--config", type=Path, help="JSON settings file (see the 'example' command)"
    )
    generate.add_argument(
        "--print",
        dest="print_output",
        action="store_true",
        help="print the files even when --output is given",
    )
    generate.add_argument(
        "--layout",
        choices=("split", "single"),
        default="split",
        help="split: named.conf.local + named.conf.options (production); "
        "single: one named.conf + zones.txt (validation harness)",
    )
    generate.set_defaults(func=_cmd_generate)

    validate = subparsers.add_parser(
        "validate",
        help="run generated files through named-checkconf, named-checkzone and kea-dhcp4 -t",
    )
    validate.add_argument(
        "-d",
        "--dir",
        dest="directory",
        type=Path,
        required=True,
        help="output directory from 'generate'",
    )
    validate.add_argument(
        "--require-tools",
        dest="require_tools",
        action="store_true",
        help="exit non-zero when a validator tool is missing (for CI)",
    )
    validate.set_defaults(func=_cmd_validate)

    example = subparsers.add_parser("example", help="print the example settings JSON")
    example.set_defaults(func=_cmd_example)

    gui = subparsers.add_parser("gui", help="launch the GUI (not implemented in the MVP)")
    gui.set_defaults(func=_cmd_gui)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
