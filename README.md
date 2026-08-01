# Multi-Agent Audit Trail

Multi-Agent Audit Trail is a traceable chatbot and observability webapp for
OpenAI and Anthropic workflows.

## Install the CLI

The repository is packaged with a terminal command named `audit_trail`.

From a checkout:

```bash
python -m pip install -e .
audit_trail help
# or
python -m audit_trail help
```

If you publish the package to PyPI, users can install it with:

```bash
python -m pip install audit-trail-agent
```

The `run logs` subcommand expects the repository workspace because it starts
the local Next.js app through `pnpm`. If the web workspace dependencies are
missing, the CLI bootstraps them automatically with Corepack/Pnpm.

## Local SDK quickstart

Create the local database:

```bash
audit_trail init-db --database-path ./audit_trail.db
```

Use the SDK wrapper. Completed spans are written to the configured local
database automatically. The SDK reads `DATABASE_URL` and
`AUDIT_TRAIL_PROJECT_ID` when present, otherwise it uses
`sqlite:///./audit_trail.db` and project `default`.

```python
from audit_trail import sdk
from openai import OpenAI

client = sdk.wrap(OpenAI())

client.responses.create(
    model="gpt-4.1-mini",
    input="Say hello in one sentence.",
)

logs = sdk.list_logs(period="all")
print(logs["total"], "span(s) recorded")
```

The same wrapper supports Anthropic clients:

```python
from anthropic import Anthropic
from audit_trail import sdk

client = sdk.wrap(Anthropic())

client.messages.create(
    model="claude-3-5-haiku-20241022",
    max_tokens=64,
    messages=[{"role": "user", "content": "Say hello in one sentence."}],
)
```

Run the local dashboard:

```bash
audit_trail run logs --database-path ./audit_trail.db --project-id default
```

## Documentation

- [`TESTING.md`](./TESTING.md) explains the current test suite, what each layer covers, and what is intentionally out of scope.
- [`apps/web/README.md`](./apps/web/README.md) covers the Next.js web client setup and local run instructions.
- [`docs/chatbot_setup.md`](./docs/chatbot_setup.md) shows the chatbot CLI setup flow.
