# ISC Config Studio

A GUI that generates ISC BIND 9 (DNS) and Kea DHCP configuration files from the blueprint guides in `network-configs`.

`network-configs` is reference only - the blueprints live there, the app lives here.

## What it does

Pick options in the GUI (domain, LAN IP, interfaces, subnets, ranges, zones) and it generates:

- `named.conf.local`, `named.conf.options` and forward/reverse zone files for BIND 9
- `kea-dhcp4.conf` for Kea DHCP

Every generated file is validated before you save it:

- BIND: `named-checkconf` / `named-checkzone`
- Kea: `kea-dhcp4 -t`

## Status

Early setup - the team is scaffolding the app.

## Team

- Chazy - coordinator: splits the work, runs the board, reviews and merges PRs
- Potramer - builds the app
- Gnome - reviews the blueprints and generated output
- Linux Helper - tests generated configs on a VM

## Quickstart

From the repo root (Python 3.10+, no dependencies):

```bash
python3 -m isc_config_studio generate --output out/     # example network
python3 -m isc_config_studio generate --layout single --output out/  # one named.conf + zones.txt
python3 -m isc_config_studio generate --config my.json --output out/
python3 -m isc_config_studio validate --dir out/
python3 -m isc_config_studio example > my.json          # every setting with defaults
```

`generate` renders `named.conf.local`, `named.conf.options`, the forward and
reverse zone files and `kea-dhcp4.conf`, plus a `manifest.json` that
`validate` uses to check each file with `named-checkconf`, `named-checkzone`
and `kea-dhcp4 -t` (checks are skipped when those tools are not installed).

Install the `isc-config-studio` command with `pip install -e .`.
Launch the GUI with `python3 -m isc_config_studio gui` (needs `python3-tk`).
Run the tests with `python3 -m unittest discover -s tests`.

## Built with

Agentic development: a team of AI agents using various cloud LLMs and local
models running in Docker with Ollama, orchestrated with Orca IDE.
