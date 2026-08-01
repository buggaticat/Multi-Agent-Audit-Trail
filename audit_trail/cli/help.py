"""Human-readable help text for the Audit Trail CLI."""

from __future__ import annotations

from textwrap import dedent

from ..sdk.help import help_text as sdk_help_text


CLI_HELP_TEXT = dedent(
    """
    Audit Trail CLI

    Global flags:
      --database-url URL
          Override the database URL for this command.
      --database-path PATH
          Shortcut for a local SQLite database path.
      --project-id ID
          Override the project id used by the command.
      These flags may be placed before the subcommand or on supported
      subcommands such as `init-db`, `doctor`, and `run logs`.

    Commands:
      audit_trail run logs [--host HOST] [--port PORT] [--database-path PATH] [--project-id ID]
          Start the backend and local web app together.
          Takes:
            --host HOST  Host for the backend process. Defaults to the CLI config.
            --port PORT  Port for the backend process. Defaults to the CLI config.
            --database-url URL  Optional database URL override.
            --database-path PATH  Optional local SQLite database path.
            --project-id ID  Optional project id override.
          Returns:
            Exit code from the web app process.
          Notes:
            This command sets the runtime env needed by the web app and waits for
            the backend /health endpoint before starting the web app. It starts
            the web app through Corepack/Pnpm when available and bootstraps the
            workspace dependencies automatically if they are missing.

      audit_trail init-db [--quiet] [--database-path PATH]
          Create or migrate the local database schema.
          Takes:
            --quiet  Suppress the success message.
            --database-url URL  Optional database URL override.
            --database-path PATH  Optional local SQLite database path.
          Returns:
            0 on success, 1 on failure.

      audit_trail doctor [--quiet] [--database-path PATH] [--project-id ID]
          Check the local database wiring and resolved URLs.
          Takes:
            --quiet  Suppress the status summary.
            --database-url URL  Optional database URL override.
            --database-path PATH  Optional local SQLite database path.
            --project-id ID  Optional project id override.
          Returns:
            0 on success, 1 on failure.

      audit_trail config chatbot-key [--value VALUE]
          Store the shared chatbot API key in the workspace-local env files.
          Takes:
            --value VALUE  Write the key without prompting.
          Returns:
            0 on success, 1 on failure.
          Notes:
            This updates the root, backend, and web .env.local files so the CLI,
            backend, and Next.js proxy all read the same key.

      audit_trail help [cli|sdk]
          Show this CLI help or the SDK help text.
          Takes:
            cli  Show CLI usage, commands, and flags.
            sdk  Show the public SDK surface, inputs, and return values.
          Returns:
            0 after printing the requested help text.
    """
).strip()


def help_text(topic: str = "cli") -> str:
    """Return help text for the CLI or SDK."""

    if topic == "sdk":
        return sdk_help_text()
    return CLI_HELP_TEXT
