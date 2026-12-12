# @transistorsoft/background-geolocation-mcp

An MCP server for developers using the [Background Geolocation SDK](https://docs.transistorsoft.com).
It gives an AI coding assistant four read-only tools: the SDK's API docs in your project's
language, a redacted digest of an SDK log, and a check of your project's native setup.

```bash
npx -y @transistorsoft/background-geolocation-mcp
```

That command is the server. It speaks MCP over stdio, so it is your assistant that runs it:
give the command to your assistant's MCP configuration. The line to use for Claude Code, Claude
Desktop, Codex, Cursor, Gemini CLI and VS Code is in the
[guide](https://docs.transistorsoft.com/help/mcp/).

No Python to install. The server is a Python package; this launcher fetches a pinned
[uv](https://docs.astral.sh/uv/), checks it against the SHA-256 written in the launcher, and
runs the pinned release with it. The first start downloads about 35 MB and can take a minute;
later starts use the cache. If you already have `uv`, the launcher uses yours.

It runs on your machine, makes no network calls of its own once installed, and writes nothing
to your project. What a tool returns goes to the model provider behind your assistant, so the
tools return only what may leave the machine: see the
[README](https://github.com/transistorsoft/background-geolocation-mcp#what-may-leave-the-machine).

Python users can skip the launcher: `uvx transistorsoft-background-geolocation-mcp`.

## Environment variables

Two, for people working on the server itself. Neither is needed to use it.

- `BGGEO_MCP_FROM` replaces what the launcher runs: a wheel, a folder, any spec `uv` accepts.
  The server's own release checks use it to test a build before it is published. Whatever it
  names is run as code, so treat an MCP configuration that sets it as you would one that
  changes the command.
- `BGGEO_MCP_CACHE` moves the folder the launcher keeps its copy of `uv` in.

<!-- mcp-name: io.github.transistorsoft/background-geolocation-mcp -->
