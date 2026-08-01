# Log chatbot setup

The chatbot is a LangGraph tool-calling agent. It can run several SQL investigations, build Plotly charts,
extract export-ready records, and retain thread history through a SQLite LangGraph checkpointer.
The API, graph nodes, model calls, database access, and checkpointing use native async interfaces. Independent
tool calls in one graph round run concurrently; Plotly rendering is moved off the event loop.

## Local setup

1. Install dependencies: `python -m pip install -r requirements.txt`
2. Configure the chatbot LLM key from the terminal:

   ```powershell
   audit_trail config chatbot-key
   ```

   Use `--value` if you want to supply the key non-interactively. This writes
   `CHATBOT_API_KEY`, which the backend uses for the LLM client.
3. Optionally set a chatbot auth key if you want bearer-token protection on
   the chatbot routes:

   ```powershell
   audit_trail config chatbot-auth-key
   ```

   This writes `CHATBOT_AUTH_KEY`. If you skip this step, the chatbot routes
   are open and do not require auth.
4. Start (or restart) the API after changing environment variables:
   `uvicorn backend.main:app --reload`
5. Install web dependencies from the repository root: `pnpm install`
6. Start the UI in another terminal: `pnpm --filter @audit-trail/web dev`

The CLI writes `CHATBOT_API_KEY` into the backend-facing `.env.local` files, so
the backend can load the model key from disk.

If you set `CHATBOT_AUTH_KEY`, the Next.js proxy also accepts
`AUDITAGENT_CHATBOT_AUTH_KEY` and `BACKEND_CHATBOT_AUTH_KEY`. Set
`AUDITAGENT_API_URL` on the Next.js server to the FastAPI origin.

## Security model

- The API authenticates the requested project before invoking the graph.
- The client thread ID is hashed together with the project ID before it reaches the checkpointer.
- Model SQL can only reference three logical relations. The backend implements them as server-owned CTEs
  that apply `project_id` before the model query runs, including for aggregate queries.
- SQL is parsed as one read-only statement, bounded, timed out, and run in a read-only transaction/mode.
- Raw prompt and output columns are not exposed. Secret-bearing keys and common credential patterns are
  redacted recursively before tool results reach the model.

Use a dedicated database account with `SELECT` access only in production. SQLite checkpointing is suitable
for a local or single-process deployment; use a PostgreSQL LangGraph checkpointer for multiple API workers.
The chatbot database layer uses `aiosqlite` for SQLite and `asyncpg` for PostgreSQL.
