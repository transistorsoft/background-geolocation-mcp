"""WO-227 protocol check: exactly four read-only tools, each callable over stdio."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

from bggeo_mcp import server

FIXTURE = Path(__file__).parent / "fixtures" / "slc.log.gz"
TOOLS = {"search_docs", "get_api", "analyze_log", "check_setup"}


def test_wo_227_server_offers_exactly_four_read_only_tools(served):
    async def listed():
        async with Client(server.mcp) as client:
            return (await client.list_tools()).tools
    tools = asyncio.run(listed())
    assert {tool.name for tool in tools} == TOOLS
    for tool in tools:
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.open_world_hint is False
        assert tool.description and "Background Geolocation" in tool.description


def test_wo_227_every_tool_answers_over_stdio(served, tmp_path):
    """A real subprocess on a real pipe: what an assistant launches."""
    project = tmp_path / "app"
    project.mkdir()
    (project / "package.json").write_text(json.dumps(
        {"dependencies": {"react-native-background-geolocation": "5.10.0"}}))
    calls = [
        ("search_docs", {"query": "speed", "platform": "android"}, "- Widget.speed (property)"),
        ("get_api", {"id": "Widget.speed", "platform": "flutter"}, "```dart\ndouble? speed\n```"),
        ("analyze_log", {"path": str(FIXTURE)}, "# Log triage digest"),
        ("check_setup", {"project_dir": str(project)}, "Project: react-native"),
    ]
    params = StdioServerParameters(command=sys.executable, args=["-m", "bggeo_mcp.server"],
                                   env={"BGGEO_MCP_SNAPSHOT": str(served)})

    async def call_all():
        async with Client(params) as client:
            assert {tool.name for tool in (await client.list_tools()).tools} == TOOLS
            return [await client.call_tool(name, args) for name, args, _ in calls]
    for (name, _, expected), result in zip(calls, asyncio.run(call_all())):
        assert result.is_error is False, (name, result.content)
        assert expected in result.content[0].text, name


def test_wo_227_an_unknown_id_is_an_error_the_model_can_read(served):
    async def call():
        async with Client(server.mcp) as client:
            return await client.call_tool("get_api", {"id": "spee", "platform": "ios"})
    result = asyncio.run(call())
    assert result.is_error is True
    assert "No API entry named 'spee'" in result.content[0].text
