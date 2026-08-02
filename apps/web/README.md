# Audit Trail web

The browser client for Audit Trail. It is a Next.js App Router application with
the Logs investigation workspace and Dashboard analytics shell described in
[`docs/plan.md`](../../docs/plan.md).

## Run locally

From the repository root:

```bash
corepack pnpm install
corepack pnpm --filter @audit-trail/web dev
corepack pnpm --filter @audit-trail/web test
corepack pnpm --filter @audit-trail/web typecheck
corepack pnpm --filter @audit-trail/web build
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
chatbot LLM key into the backend-facing `.env.local` files. The backend reads
`CHATBOT_API_KEY` from disk, so it never needs to be checked into the repo or
exposed to the browser.

If you want bearer-token protection on the chatbot routes, use
`audit_trail config chatbot-auth-key` and the Next.js proxy will accept
`AUDITAGENT_CHATBOT_AUTH_KEY` and `BACKEND_CHATBOT_AUTH_KEY`. The FastAPI
process still needs the database, chatbot, and ingestion variables
documented in the repository setup docs.

The web tests currently run cleanly, so this README keeps the commands close to
the setup steps for quick validation during submission review.
