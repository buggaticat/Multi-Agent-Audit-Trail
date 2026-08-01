# AuditAgent web

The browser client for AuditAgent. It is a Next.js App Router application with
the Logs investigation workspace and Dashboard analytics shell described in
`PLAN.md`.

## Run locally

From the repository root:

```bash
corepack pnpm install
corepack pnpm --filter @audit-trail/web dev
```

The `audit_trail run logs` command will install the workspace dependencies on
first launch if they are missing, so this step is only needed when you want to
preinstall the web app yourself.

The UI reads logs and dashboard aggregates from the FastAPI backend and sends
assistant questions to its LangGraph endpoint. Configure these server-side
environment variables before starting Next.js:

```bash
AUDITAGENT_API_URL=http://localhost:8000
AUDITAGENT_PROJECT_ID=default
```

From the repository root, run `audit_trail config chatbot-key` to write the
shared chatbot key into the workspace-local `.env.local` files. The Next.js
proxy and backend already read that secret from disk, so it never needs to be
checked into the repo or exposed to the browser.

If your environment manager uses a different server-only name, `AUDITAGENT_CHATBOT_API_KEY`
and `BACKEND_CHATBOT_API_KEY` are also accepted by the Next.js proxy. The FastAPI
process still needs the database, OpenAI, chatbot, and ingestion variables
documented in the repository setup docs.
