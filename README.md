# ISC Config Studio

ISC Config Studio is a small app that writes the configuration files for two
common network services:

- **BIND 9** - the DNS server that turns names like `www.example.com` into IP
  addresses.
- **Kea DHCP** - the DHCP server that gives the devices on your network an IP
  address automatically.

Those files are normally written by hand, and one typo can stop your network
from working. With this app you fill in a simple form - your domain name, your
network address, your network card - and it writes correct files for you and
checks them.

It is made for a home or small-office network, for example a server at
`10.0.0.1` with devices on `10.0.0.0/24`.

## Quick start

Follow the steps in order. You do not need to know how the app works inside.

### 1. Install Python

You need Python 3.10 or newer.

- **Debian or Ubuntu:** `sudo apt install python3 python3-tk`
  (`python3-tk` is only needed for the window; the command line works without it)
- **Windows or macOS:** install it from <https://www.python.org/downloads/>
  (on Windows, tick "Add Python to PATH" during the installation)

### 2. Get the app

Ask the repository owner for access, then download it with Git:

```bash
git clone https://github.com/RickWard-101/isc-config-studio.git
cd isc-config-studio
```

### 3. Open the window

```bash
python3 -m isc_config_studio gui
```

Fill in the form, then use the buttons:

- **Generate** - writes the files and shows them in the preview tabs.
- **Validate** - checks the files with the official ISC tools (when installed).
- **Save to directory...** - saves the files into a folder you choose.

### 4. Or try the command line

The same thing without a window. This writes the files for the example network
into a folder called `out`:

```bash
python3 -m isc_config_studio generate --output out/
```

Then check them:

```bash
python3 -m isc_config_studio validate --dir out/
```

## Common tasks

### Generate the files for your own network

In the window: change the values in the form and press **Generate**.

On the command line: first write a settings file with every option and its
default value, then edit it and pass it to `generate`:

```bash
python3 -m isc_config_studio example > my.json
python3 -m isc_config_studio generate --config my.json --output out/
```

All settings are explained in [docs/settings.md](docs/settings.md).

### Check the files before installing them

```bash
python3 -m isc_config_studio validate --dir out/
```

The files are checked with `named-checkconf`, `named-checkzone` and
`kea-dhcp4 -t` when those tools are installed; otherwise the check is reported
as skipped.

### Save the files

In the window, press **Save to directory...**. On the command line, `generate`
already writes into the folder given with `--output` (without it, the files are
printed on screen instead).

### Install the `isc-config-studio` command

If you prefer a short command over `python3 -m isc_config_studio`:

```bash
pip install -e .
isc-config-studio gui
```

## Advanced reference

Everything below the basics lives in two documents:

- [docs/settings.md](docs/settings.md) - every setting: name, default, meaning.
- [docs/advanced.md](docs/advanced.md) - output layouts, the manifest, the
  validators, continuous integration, the code architecture, development and
  tests.

# Built with Agentic development AI

A team of AI agents (cloud and local LLMs) running in a Docker with Ollama while being orchestrated with Orca IDE. 
Networking planning and configurations made by me | Python code and everything else written by AI's | 
