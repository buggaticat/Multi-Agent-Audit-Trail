# AuditAgent web

The browser client for AuditAgent. It is a Next.js App Router application with
the Logs investigation workspace and Dashboard analytics shell described in
`PLAN.md`.

## Run locally

From the repository root:

```bash
pnpm install
pnpm --filter @audit-trail/web dev
```

The UI reads logs and dashboard aggregates from the FastAPI backend and sends
assistant questions to its LangGraph endpoint. Configure these server-side
environment variables before starting Next.js:

```bash
AUDITAGENT_API_URL=http://localhost:8000
AUDITAGENT_PROJECT_ID=default
CHATBOT_API_KEY=replace-with-the-backend-shared-key
```

If your environment manager uses a different server-only name, `AUDITAGENT_CHATBOT_API_KEY`
and `BACKEND_CHATBOT_API_KEY` are also accepted by the Next.js proxy. The key
must still match the backend's `CHATBOT_API_KEY` exactly. The FastAPI process
must receive the database, OpenAI, chatbot, and ingestion variables documented
in the repository `.env.example`.
