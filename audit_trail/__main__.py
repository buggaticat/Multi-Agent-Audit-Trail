"""Allow ``python -m audit_trail`` to invoke the CLI."""

from __future__ import annotations

from .cli.main import main


if __name__ == "__main__":
    raise SystemExit(main())
