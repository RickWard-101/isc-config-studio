"""Tkinter GUI for ISC Config Studio.

The GUI is a thin layer over the model and the generators: it collects the
settings, renders the same files as the CLI, and can validate or save them.
Everything that does not need a display lives in module-level functions so
it can be tested headless.
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from .generators import GeneratedFile, generate_all, write_output
from .models import ConfigError, StudioConfig
from .validators import ERROR, SKIPPED, CheckResult, validate_directory

try:  # depends on the host (python3-tk)
    import tkinter as tk
    from tkinter import filedialog, ttk
except ImportError:  # no tkinter: the headless helpers still work
    tk = None
    filedialog = None
    ttk = None


@dataclass(frozen=True)
class FormField:
    """One entry in the settings form."""

    key: str
    label: str
    default: str


FORM_FIELDS = (
    FormField("domain", "Domain", "example.com"),
    FormField("lan_ip", "LAN IP", "10.0.0.1"),
    FormField("lan_prefix", "LAN prefix", "24"),
    FormField("lan_interface", "LAN interface", "enp2s0"),
    FormField("wan_interface", "WAN interface", "enp1s0"),
    FormField("dhcp_pool_start", "DHCP pool start", "10.0.0.10"),
    FormField("dhcp_pool_end", "DHCP pool end", "10.0.0.100"),
    FormField("gateway_ip", "Gateway (blank = LAN IP)", ""),
    FormField("dns_server_ip", "DNS server (blank = LAN IP)", ""),
    FormField("valid_lifetime", "Lease lifetime (s)", "4000"),
    FormField("renew_timer", "Renew timer (s)", "1000"),
    FormField("rebind_timer", "Rebind timer (s)", "2000"),
    FormField("forwarders", "Forwarders (comma separated)", "1.1.1.1, 8.8.8.8"),
)

DNS_MODES = ("forwarder", "recursive")

_DEFAULTS = {item.key: item.default for item in FORM_FIELDS}
_DEFAULTS["dns_mode"] = DNS_MODES[0]


def _raw(values: Mapping[str, str], key: str) -> str:
    return values.get(key, _DEFAULTS[key]).strip()


def _int_value(values: Mapping[str, str], key: str) -> int:
    raw = _raw(values, key)
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"{key} must be a whole number, got {raw!r}") from exc


def config_from_form(values: Mapping[str, str]) -> StudioConfig:
    """Build a StudioConfig from the form strings.

    Raises ConfigError with a readable message when a number is not a number.
    The result still needs ``StudioConfig.validate()``.
    """
    forwarders = [part.strip() for part in _raw(values, "forwarders").split(",") if part.strip()]
    return StudioConfig(
        domain=_raw(values, "domain"),
        lan_ip=_raw(values, "lan_ip"),
        lan_prefix=_int_value(values, "lan_prefix"),
        lan_interface=_raw(values, "lan_interface"),
        wan_interface=_raw(values, "wan_interface"),
        dhcp_pool_start=_raw(values, "dhcp_pool_start"),
        dhcp_pool_end=_raw(values, "dhcp_pool_end"),
        gateway_ip=_raw(values, "gateway_ip") or None,
        dns_server_ip=_raw(values, "dns_server_ip") or None,
        forwarders=forwarders,
        dns_mode=_raw(values, "dns_mode"),
        valid_lifetime=_int_value(values, "valid_lifetime"),
        renew_timer=_int_value(values, "renew_timer"),
        rebind_timer=_int_value(values, "rebind_timer"),
    )


def format_results(results: list[CheckResult]) -> str:
    """One readable line (plus tool output) per validation result."""
    lines: list[str] = []
    for result in results:
        if result.status == ERROR:
            lines.append(f"FAIL {result.tool}: {result.target}")
            if result.detail:
                lines.append(f"     {result.detail}")
        elif result.status == SKIPPED:
            lines.append(f"SKIP {result.tool}: {result.target} ({result.detail})")
        else:
            lines.append(f"OK   {result.tool}: {result.target}")
    failed = sum(1 for result in results if result.status == ERROR)
    skipped = sum(1 for result in results if result.status == SKIPPED)
    lines.append(f"{len(results)} checks, {failed} failed, {skipped} skipped")
    return "\n".join(lines)


def run_validation(config: StudioConfig) -> list[CheckResult]:
    """Render into a throwaway directory and run the external validators."""
    with tempfile.TemporaryDirectory(prefix="isc-config-studio-") as tmp:
        output = Path(tmp)
        write_output(generate_all(config, layout="single"), output)
        return validate_directory(output)


def save_configs(config: StudioConfig, directory: Path) -> list[Path]:
    """Write the generated files (and the manifest) into *directory*."""
    return write_output(generate_all(config), Path(directory))


class App:
    """The main window: settings form, actions and a preview of every file."""

    def __init__(self, root: "tk.Tk") -> None:
        if tk is None:
            raise RuntimeError("Tkinter is not available")
        self.root = root
        self.vars: dict[str, tk.StringVar] = {}
        self.dns_mode = tk.StringVar(value=DNS_MODES[0])
        self.files: list[GeneratedFile] = []
        self._build()
        self.generate()

    # -- widget construction ---------------------------------------------
    def _build(self) -> None:
        self.root.title("ISC Config Studio")
        main = ttk.Frame(self.root, padding=8)
        main.pack(fill="both", expand=True)
        main.columnconfigure(1, weight=1)
        main.rowconfigure(0, weight=1)

        form = ttk.LabelFrame(main, text="Settings", padding=8)
        form.grid(row=0, column=0, sticky="nsew")
        form.columnconfigure(1, weight=1)

        for row, item in enumerate(FORM_FIELDS):
            ttk.Label(form, text=item.label).grid(
                row=row, column=0, sticky="w", padx=(0, 8), pady=2
            )
            variable = tk.StringVar(value=item.default)
            ttk.Entry(form, textvariable=variable, width=30).grid(
                row=row, column=1, sticky="ew", pady=2
            )
            self.vars[item.key] = variable

        row = len(FORM_FIELDS)
        ttk.Label(form, text="DNS mode").grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
        ttk.Combobox(
            form, textvariable=self.dns_mode, values=DNS_MODES, state="readonly"
        ).grid(row=row, column=1, sticky="ew", pady=2)

        buttons = ttk.Frame(form)
        buttons.grid(row=row + 1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        ttk.Button(buttons, text="Generate", command=self.generate).pack(side="left")
        ttk.Button(buttons, text="Validate", command=self.validate).pack(side="left", padx=4)
        ttk.Button(buttons, text="Save to directory...", command=self.save).pack(side="left")

        right = ttk.Frame(main)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        self.notebook = ttk.Notebook(right)
        self.notebook.pack(fill="both", expand=True)

        self.status = tk.Text(right, height=8, wrap="word")
        self.status.pack(fill="x", pady=(8, 0))
        self._set_status("Ready.")
        self.status.configure(state="disabled")

    # -- helpers ----------------------------------------------------------
    def _form_values(self) -> dict[str, str]:
        values = {key: variable.get() for key, variable in self.vars.items()}
        values["dns_mode"] = self.dns_mode.get()
        return values

    def _config_or_report(self) -> StudioConfig | None:
        try:
            config = config_from_form(self._form_values())
        except ConfigError as exc:
            self._set_status(f"error: {exc}")
            return None
        problems = config.validate()
        if problems:
            self._set_status("\n".join(f"error: {problem}" for problem in problems))
            return None
        return config

    def _set_status(self, message: str) -> None:
        self.status.configure(state="normal")
        self.status.delete("1.0", "end")
        self.status.insert("1.0", message)
        self.status.configure(state="disabled")

    def _fill_preview(self, files: list[GeneratedFile]) -> None:
        for tab in self.notebook.tabs():
            self.notebook.forget(tab)
        for generated in files:
            frame = ttk.Frame(self.notebook)
            text = tk.Text(frame, wrap="none", height=20, width=70)
            scrollbar = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
            text.configure(yscrollcommand=scrollbar.set)
            text.insert("1.0", generated.content)
            text.configure(state="disabled")
            text.pack(side="left", fill="both", expand=True)
            scrollbar.pack(side="right", fill="y")
            self.notebook.add(frame, text=generated.name)

    # -- actions ----------------------------------------------------------
    def generate(self) -> None:
        config = self._config_or_report()
        if config is None:
            return
        self.files = generate_all(config)
        self._fill_preview(self.files)
        self._set_status(f"Generated {len(self.files)} files - see the preview tabs.")

    def validate(self) -> None:
        config = self._config_or_report()
        if config is None:
            return
        self._set_status(format_results(run_validation(config)))

    def save(self) -> None:
        config = self._config_or_report()
        if config is None:
            return
        directory = filedialog.askdirectory(title="Save generated configs to")
        if not directory:
            return
        written = save_configs(config, Path(directory))
        self._set_status(f"Saved {len(written)} files to {directory}")


def launch() -> int:
    """Open the GUI; returns the process exit code."""
    if tk is None:
        print("Tkinter is not available. Install python3-tk to use the GUI.")
        return 1
    root = tk.Tk()
    root.geometry("1100x700")
    App(root)
    root.mainloop()
    return 0
