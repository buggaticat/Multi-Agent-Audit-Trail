"""Audit Trail package."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

_DIST_NAME = "audit-trail-agent"

try:
    __version__ = version(_DIST_NAME)
except PackageNotFoundError:  # pragma: no cover - editable checkout or local source tree
    __version__ = "0.0.0"

