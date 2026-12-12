"""Shared fixtures (WO-227, WO-229): the server pointed at a small committed snapshot.

These tests run from a bare clone. They cannot build a snapshot, real or synthetic: the
builder reads the private docs database. The two under fixtures/ were built by it from
synthetic entries, and its own tests fail when they fall out of date.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from bggeo_mcp import server

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load(name: str = "snapshot.json") -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


VERSIONS = load()["meta"]["versions"]


@pytest.fixture
def snapshot() -> dict:
    return load()


@pytest.fixture
def served(snapshot: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The server pointed at the fixture snapshot; returns the snapshot's path."""
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps(snapshot))
    monkeypatch.setenv("BGGEO_MCP_SNAPSHOT", str(path))
    server._docs.cache_clear()
    yield path
    server._docs.cache_clear()
