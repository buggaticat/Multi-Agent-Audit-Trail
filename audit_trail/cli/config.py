"""Runtime settings for the CLI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class Settings:
    """User-facing configuration for local CLI runs.

    Keep this object small and explicit so the CLI can load settings before the
    server or database layer is initialized.
    """

    database_url: str
    backend_url: str
    project_id: str
    host: str
    port: int
    web_url: str

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        """Build settings from environment variables.

        This is the first place the package should look for configuration when
        a user runs the CLI.
        """

        source = env or os.environ

        def _int(name: str, default: int) -> int:
            try:
                return int(source.get(name, str(default)))
            except ValueError:
                return default

        return cls(
            database_url=source.get("DATABASE_URL", "sqlite:///./audit_trail.db"),
            backend_url=source.get("AUDIT_TRAIL_BACKEND_URL", "http://127.0.0.1:8000"),
            project_id=source.get("AUDIT_TRAIL_PROJECT_ID", "default"),
            host=source.get("AUDIT_TRAIL_HOST", "127.0.0.1"),
            port=_int("AUDIT_TRAIL_PORT", 8000),
            web_url=source.get("AUDIT_TRAIL_WEB_URL", "http://127.0.0.1:3000"),
        )


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    """Return a normalized settings object for the current process."""

    return Settings.from_env(env)


__all__ = [
    "Settings",
    "load_settings",
]
