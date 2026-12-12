"""Start the server as an assistant would and call all four tools (WO-229).

    python scripts/stdio_check.py <command> [args...]

Run by preflight with the interpreter of a throwaway environment that has only the built
wheel in it, and again through the npm launcher. Exits 0 when the server lists exactly its
four tools and each answers. Prints nothing but a one-line verdict.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

from mcp import Client, StdioServerParameters

TOOLS = {"search_docs", "get_api", "analyze_log", "check_setup"}
LOG = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "slc.log.gz"


async def check(command: str, args: list[str]) -> str:
    with tempfile.TemporaryDirectory() as scratch:
        project = Path(scratch) / "app"
        project.mkdir()
        (project / "package.json").write_text(json.dumps(
            {"dependencies": {"react-native-background-geolocation": "5.10.0"}}))
        calls = [("search_docs", {"query": "ready", "platform": "android"}, "BackgroundGeolocation.ready"),
                 ("get_api", {"id": "BackgroundGeolocation.ready", "platform": "ios"}, "Swift"),
                 ("analyze_log", {"path": str(LOG)}, "# Log triage digest"),
                 ("check_setup", {"project_dir": str(project)}, "Project: react-native")]
        # An MCP client starts a server with a few safe variables, not its own environment.
        # What preflight sets for the launcher has to be handed on by name.
        passed = {name: os.environ[name] for name in ("BGGEO_MCP_FROM", "BGGEO_MCP_CACHE", "BGGEO_MCP_SNAPSHOT")
                  if name in os.environ}
        async with Client(StdioServerParameters(command=command, args=args, env=passed or None)) as client:
            listed = {tool.name for tool in (await client.list_tools()).tools}
            if listed != TOOLS:
                raise SystemExit(f"the server lists {sorted(listed)}, not {sorted(TOOLS)}")
            for name, arguments, expected in calls:
                result = await client.call_tool(name, arguments)
                text = result.content[0].text if result.content else ""
                if result.is_error or expected not in text:
                    raise SystemExit(f"{name} did not answer as expected: {text[:300]}")
    return f"4 tools listed, 4 answered ({' '.join([command, *args])[-60:]})"


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    print(asyncio.run(check(sys.argv[1], sys.argv[2:])))
