# Advanced reference

Details for people who want to understand, install or extend the app. Start
with the [README](../README.md) if you just want to use it.

## Output layouts

`generate --layout <layout>` (default `split`):

### `split` - the production layout

```
out/
  named.conf           # main BIND config; includes the two fragments below
  named.conf.options   # global options, ACL, listen-on, forwarders
  named.conf.local     # zone declarations for the forward and reverse zones
  db.example.com       # forward zone
  db.10.0.0            # reverse zone (0.0.10.in-addr.arpa)
  kea-dhcp4.conf       # Kea DHCPv4 configuration
  manifest.json        # index of the generated files (see below)
```

Install by copying `named.conf`, `named.conf.options`, `named.conf.local` and
the `db.*` files into `bind_dir` (`/etc/bind` by default), and
`kea-dhcp4.conf` to `/etc/kea/kea-dhcp4.conf`.

### `single` - one named.conf plus zones.txt

```
out/
  named.conf           # options + zone declarations in one file
  db.example.com
  db.10.0.0
  kea-dhcp4.conf
  zones.txt            # "<zone_name> <zone_file>" per line
  manifest.json
```

This is the layout the external validation harness expects (it mounts the
folder at `/config` and validates each file). It is also handy for reviewing a
whole BIND configuration at once.

## The manifest

`manifest.json` lists what was written so the validator does not have to guess:

```json
{
  "generated_by": "ISC Config Studio",
  "files": [
    { "path": "named.conf.local", "role": "bind-conf" },
    { "path": "db.example.com", "role": "bind-zone", "zone": "example.com" },
    { "path": "kea-dhcp4.conf", "role": "kea-conf" }
  ]
}
```

Roles: `bind-main`, `bind-conf`, `bind-zone` (with its `zone` name),
`kea-conf`, and `meta` (files such as `zones.txt` that are not validated).
Paths must stay inside the output directory - the writer and the validator
both refuse `..` or absolute paths.

## Validators

`validate --dir out/` runs, per manifest entry:

- `named-checkconf <file>` for `named.conf` and the fragments;
- `named-checkzone <zone> <file>` for each zone;
- `kea-dhcp4 -t <file>` for the Kea configuration.

Each check has a 60 second timeout. If a tool is not installed the check is
reported as `SKIP`; add `--require-tools` to make any skip a failure (useful in
CI). The exit code is non-zero when a check fails.

## Continuous integration

[`.github/workflows/ci.yml`](../.github/workflows/ci.yml) has two jobs:

- **unit-tests** - installs `python3-tk` and `xvfb`, then runs the test suite
  under `xvfb-run` so the window smoke test can run too.
- **isc-validators** - installs `bind9-utils` and `kea-dhcp4-server`, generates a
  `single` layout with `bind_dir` pointed at the output folder, and runs
  `validate --require-tools`. It also unloads the Kea AppArmor profile, which
  otherwise only allows Kea to read `/etc/kea/**`.

## Development and tests

The project is plain Python with no dependencies outside the standard library
(Tkinter for the window, which some systems package separately).

```bash
python3 -m unittest discover -s tests
```

The tests cover the model and its validation, the generators, the validators
(with the external tools mocked) and the GUI's headless helpers. The window
smoke test runs only when Tkinter and a display are available.

## Architecture

```
isc_config_studio/
  models.py      # StudioConfig + SoaSettings + HostRecord: every setting,
                 # validation and JSON (de)serialisation
  templates.py   # BIND templates with @@placeholder@@ markers
  generators.py  # renders the files, builds the manifest, writes output
  validators.py  # runs named-checkconf / named-checkzone / kea-dhcp4 -t
  paths.py       # safe_child: keeps written/validated paths inside a folder
  cli.py         # argparse commands: generate, validate, example, gui
  gui.py         # Tkinter window; the headless helpers are plain functions
examples/
  example_settings.json  # every setting with its default
tests/           # unittest suite
docs/            # this file and settings.md
```

The flow is: `StudioConfig` (model) -> `generate_all()` (generators) ->
`write_output()` (files + manifest) -> `validate_directory()` (validators).
The CLI and the GUI both call the same functions; the GUI adds no logic of its
own.

The blueprints that the generated files follow live in the separate
`network-configs` repository - reference only, the app lives here.

## Project team

- Chazy - coordinator: splits the work, runs the board, reviews and merges PRs
- Potramer - builds the app
- Gnome - reviews the blueprints and generated output
- Linux Helper - tests generated configs on a VM
