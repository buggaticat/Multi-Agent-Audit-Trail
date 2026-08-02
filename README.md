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


The `run logs` subcommand expects the repository workspace because it starts
the local Next.js app through `pnpm`. If the web workspace dependencies are
missing, the CLI bootstraps them automatically with Corepack/Pnpm.

## LLM Provider Setup

Audit Trail currently logs OpenAI and Anthropic clients only. Before wrapping
one of those clients, set the API key for the provider you want to log:

```bash
# OpenAI
export OPENAI_API_KEY="..."

# Anthropic
export ANTHROPIC_API_KEY="..."
```

If you are using PowerShell, set the matching `$env:` variable in the same
shell before running your app.

## Chatbot Setup

The chatbot is separate from the provider key above. If you want to use the
chatbot, configure its API key before starting the API or the web app:

```bash
audit_trail config chatbot-key
```

Use `--value` if you want to provide the key non-interactively. This writes
`CHATBOT_API_KEY` into the backend-facing `.env.local` files, and the backend
reads that value from disk.

If you want bearer-token protection on the chatbot routes, also configure the
optional auth key:

```bash
audit_trail config chatbot-auth-key
```

This writes `CHATBOT_AUTH_KEY` into the workspace `.env.local` files. If you
skip it, the chatbot routes stay open.

## Local SDK quickstart

Create the local database:

```bash
audit_trail init-db --database-path ./audit_trail.db
```

Use the SDK wrapper with an OpenAI or Anthropic client. Completed spans are
written to the configured local database automatically. The SDK reads `DATABASE_URL` and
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

## Verification

The current repository state passes the backend and web test suites:

```bash
python -m pytest -q
corepack pnpm --filter @audit-trail/web test
corepack pnpm --filter @audit-trail/web typecheck
corepack pnpm --filter @audit-trail/web build
```

## Submission Bundle

The submission write-up in this repo is `audit_trail_writeup.docx`.

- `audit_trail_writeup.docx` is the document to submit.
- The other screenshots and videos in the repository root are supporting
  reference assets, not the write-up itself.

## Documentation

- [`docs/plan.md`](./docs/plan.md) lays out the webapp roadmap and architecture decisions.
- [`docs/testing.md`](./docs/testing.md) explains the current test suite, what each layer covers, and what is intentionally out of scope.
- [`apps/web/README.md`](./apps/web/README.md) covers the Next.js web client setup and local run instructions.
- [`docs/cli_help.md`](./docs/cli_help.md) mirrors `audit_trail help cli`.
- [`docs/sdk_help.md`](./docs/sdk_help.md) mirrors `audit_trail help sdk`.
- [`docs/chatbot_setup.md`](./docs/chatbot_setup.md) shows the chatbot CLI setup flow.
