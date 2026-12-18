"""Allow ``python -m isc_config_studio``."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
