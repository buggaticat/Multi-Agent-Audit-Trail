"""Public wrapper entrypoint for supported model SDKs.

This module re-exports the existing wrapper logic from ``backend`` so users
get the current OpenAI/Anthropic interception behavior through the package
namespace.
"""

from __future__ import annotations

from backend.logging_core.wrapper import AuditAgentClientContext, wrap

__all__ = ["AuditAgentClientContext", "wrap"]

