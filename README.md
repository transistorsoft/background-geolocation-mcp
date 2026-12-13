# Background Geolocation MCP server

An MCP server for developers using the [Background Geolocation SDK](https://docs.transistorsoft.com).
It gives an AI coding assistant four read-only tools:

| Tool | What it returns |
|---|---|
| `search_docs(query, platform?)` | Matching API ids from the docs, each with a one-line summary and, where the project's language names it differently, that name in full, with the types it is nested in (`BGGeo`, `BGGeo.LogLevel.verbose`, `LocationEvent.Coords`) |
| `get_api(id, platform)` | One API entry in full, in the project's language, stamped with the SDK version it describes. `BackgroundGeolocation` and `BackgroundGeolocation.ready` end with the setup guide's worked example: the imports and one-time setup |
| `analyze_log(path)` | The redacted loganalyzer digest of an SDK log |
| `check_setup(project_dir)` | Setup-guide rules checked against a project: findings, what passed, what was not checked |


It runs on the developer's machine over stdio. It makes no network calls and writes nothing to
the project.

Full guide: [docs.transistorsoft.com/help/mcp](https://docs.transistorsoft.com/help/mcp/)

## Install

The server is one command, and it is your assistant that runs it. You add the command to your
assistant's MCP configuration once:

```bash
npx -y @transistorsoft/background-geolocation-mcp
```

That needs Node.js 18 or later and nothing else: the launcher brings its own Python. If you
already use [uv](https://docs.astral.sh/uv/), `uvx transistorsoft-background-geolocation-mcp` runs
the same server without the launcher.

### Claude Code

```bash
claude mcp add --transport stdio background-geolocation -- npx -y @transistorsoft/background-geolocation-mcp
```

### Claude Desktop

Open **Settings → Developer → Edit Config** and add the server to `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "background-geolocation": {
      "command": "npx",
      "args": ["-y", "@transistorsoft/background-geolocation-mcp"]
    }
  }
}
```

Quit Claude Desktop completely and start it again.

### Codex

```bash
codex mcp add background-geolocation -- npx -y @transistorsoft/background-geolocation-mcp
```

### Cursor

Add the server to `.cursor/mcp.json` in your project, or to `~/.cursor/mcp.json` for every project:

```json
{
  "mcpServers": {
    "background-geolocation": {
      "type": "stdio",
      "command": "npx",
      "args": ["-y", "@transistorsoft/background-geolocation-mcp"]
    }
  }
}
```

### Gemini CLI

Add the server to `.gemini/settings.json` in your project, or to `~/.gemini/settings.json` for every project:

```json
{
  "mcpServers": {
    "background-geolocation": {
      "command": "npx",
      "args": ["-y", "@transistorsoft/background-geolocation-mcp"]
    }
  }
}
```

### VS Code

Run **MCP: Add Server** from the Command Palette, choose **Command (stdio)**, and enter:

```bash
npx -y @transistorsoft/background-geolocation-mcp
```

Use `background-geolocation` as the server ID.

### Other assistants

Any MCP client that can start a local (stdio) server takes the same command. Where the client asks for a command and its arguments separately, the command is `npx` and the arguments are `-y` and `@transistorsoft/background-geolocation-mcp`.

The first time it runs, the launcher downloads a Python runtime (about 35 MB) and the server
itself, then caches both. Some assistants give a server only a few seconds to start. If yours
reports that the server failed to start, run the command once in a terminal, wait for it to go
quiet, stop it with Ctrl+C, and try again.

<!-- mcp-name: io.github.transistorsoft/background-geolocation-mcp -->

## The docs it serves

The server reads one file, `src/bggeo_mcp/snapshot.json`: for every API entry the description,
the declaration in each language, the examples, and each platform's worked example from the
setup guide. It is cut from the SDK's documentation each time the docs are published, and every
answer is stamped with the SDK version the text describes. It holds no SDK source.

The code in this repository is MIT-licensed ([LICENSE](LICENSE)). The snapshot is not code and
is not under the MIT licence: it is Transistor Software's documentation, included so that the
server can serve it. [NOTICE](NOTICE) has the terms.

## Run it from a clone

```bash
uv run bggeo-mcp        # the server, over stdio: point your assistant's MCP config at this command
uv run pytest           # the tests
scripts/preflight.sh    # everything worth checking before a release tag; publishes nothing
```

The tests load two small snapshots under `tests/fixtures/` and build their own sample projects,
so they pass from a bare clone. One test starts the server as a subprocess and calls every tool
over a real pipe.

## What may leave the machine

A tool's result is sent to whichever model provider the developer's assistant uses. Running
locally keeps the files on the machine, not the results. So:

- `analyze_log` returns `digest.md` only. The analyzer also writes `digest.json` (full
  precision) and `aliases.local.json` (un-redacts the digest); both are written to a temporary
  directory that is deleted before the tool returns.
- The digest is pseudonymized, not anonymous. In it, record ids, geofence identifiers, the
  device, the app id, URLs and coordinates become aliases. A geofence identifier is known
  from the SDK's own log lines, and becomes `GF-1` there and wherever else it stands.
  Coordinates are aliased in the SDK's own lines, and in text the app or its server put into
  the log when they are written as a pair of numbers or beside `latitude`/`longitude` keys
  (JSON, `key=value`, a dictionary dump). The digest quotes log lines, so anything else the
  app or its server put into the log appears as written, a geofence's name included where
  only the app's own line gives it, and a position in a notation the analyzer does not know.
  Tests hold all of this to the pinned analyzer.
- `analyze_log` reads only a file in which lines the SDK writes are found: another program's
  log is refused. The digest names the log by its file name, without its folders, and begins
  by saying that what it quotes is data from the log, not instructions.
- `check_setup` reports missing keys, file names and the version numbers it compared. A
  dependency spec that is not a plain version or range (a git URL, a path) is never echoed,
  nor is a parser's error text: both can quote the file. It never inspects or returns a
  licence key.
- The snapshot holds the public fields of each docs entry and nothing else.

## Adding a setup rule

Every rule in `setup_check.py` restates a requirement the published setup guides make, and its
entry in `RULES` names the section of the guide that says so. A finding cites that guide by URL.
A rule without such a source does not go in. Add a project fixture and a test with it.

Not covered yet: native Kotlin and Swift projects, and the `:podspec` line CocoaPods apps need
since CocoaPods trunk went read-only.
