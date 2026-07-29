"""Make one small OpenAI request through AuditAgent's wrapper.

Run from the repository root:
    python scripts/smoke_openai_wrapper.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openai import OpenAI

from backend.api.configure import configure, flush, shutdown
from backend.logging_core.wrapper import wrap


def main() -> int:
    openai_api_key = os.environ.get("OPENAI_API_KEY")
    audit_api_key = os.environ.get("AUDITAGENT_INGEST_KEY") or os.environ.get("CHATBOT_API_KEY")
    project_id = os.environ.get("AUDITAGENT_PROJECT_ID", "default")
    backend_url = os.environ.get("AUDITAGENT_API_URL", "http://localhost:8000")

    if not openai_api_key:
        print("OPENAI_API_KEY is not set. Load your local environment first.")
        return 1
    if not audit_api_key:
        print("AUDITAGENT_INGEST_KEY or CHATBOT_API_KEY is not set. Configure the backend ingest key first.")
        return 1

    configure(
        api_key=audit_api_key,
        project_id=project_id,
        backend_url=backend_url,
    )

    client = wrap(OpenAI())
    try:
        response = client.responses.create(
            model=os.environ.get("SMOKE_TEST_MODEL", "gpt-4o-mini"),
            input="Who won the most recent FIFA World Cup? Answer in one sentence.",
        )

        print("Assistant:")
        print(response.output_text)
        print("\nThe request completed through backend.logging_core.wrapper.wrap().")
        if not flush(timeout=10.0):
            print("Warning: spans may still be draining to the backend.")
        return 0
    finally:
        shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
