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
the local Next.js app through `pnpm`.

## Documentation

- [`TESTING.md`](./TESTING.md) explains the current test suite, what each layer covers, and what is intentionally out of scope.
- [`apps/web/README.md`](./apps/web/README.md) covers the Next.js web client setup and local run instructions.
- [`docs/chatbot_setup.md`](./docs/chatbot_setup.md) shows the chatbot CLI setup flow.
