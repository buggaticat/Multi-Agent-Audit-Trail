"""Compatibility shim for the dashboard client.

The canonical public names now live in :mod:`audit_trail.sdk.dashboard`.
"""

from __future__ import annotations

from .dashboard import AuditTrailClient, AuditTrailDashboardClient, LogsMetrics

__all__ = ["AuditTrailClient", "AuditTrailDashboardClient"]
