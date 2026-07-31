"""Allow ``python -m audit_trail.cli`` to invoke the CLI."""

from __future__ import annotations

from .main import main


if __name__ == "__main__":
    raise SystemExit(main())
