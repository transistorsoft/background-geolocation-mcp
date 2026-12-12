"""WO-230: a type's name includes the types it is declared inside.

Every public Swift type but BGGeo is nested (BGGeo.LogLevel, BGGeo.LocationEvent.Coords),
and four Kotlin ones are (LocationEvent.Coords). No signature shows it, and the bare name
does not compile.
"""
from __future__ import annotations

import json

import pytest

from bggeo_mcp import server
from bggeo_mcp.docs import Docs
from conftest import load

@pytest.fixture
def snapshot() -> dict:
    """ENTRIES and the nested types: built by the private tooling, as the real one is."""
    return load("snapshot-nested.json")


def test_wo_230_a_name_is_the_whole_path(snapshot):
    docs = Docs(snapshot)
    assert docs.name_in("Grip", "swift") == "Hub.Hold"
    assert docs.name_in("Grip.Firm", "swift") == "Hub.Hold.firm"        # a member follows its type
    assert docs.name_in("Trip", "swift") == "Hub.Route.Journey"
    assert docs.name_in("Trip", "kotlin") == "Route.Journey"
    # Where a language does not nest the type, nothing is added.
    assert docs.name_in("Grip", "kotlin") is None and docs.name_in("Grip.Firm", "kotlin") == "Grip.FIRM"
    assert docs.name_in("Trip", "dart") is None and docs.name_in("Hub", "swift") is None


def test_wo_230_a_page_gives_the_whole_name(snapshot):
    docs = Docs(snapshot)
    page = docs.render("Grip", "ios")
    assert "Swift name: `Hub.Hold`" in page
    assert "- `Hub.Hold.firm` (enum_member)" in page
    assert "Pass `Hub.Hold.firm`." in page
    assert "Kotlin name: `Route.Journey`" in docs.render("Trip", "android")
    assert "name:" not in docs.render("Trip", "flutter")


def test_wo_230_the_short_and_the_whole_name_both_find_the_entry(snapshot):
    docs = Docs(snapshot)
    for name, lang, api_id in (
            ("Hub.Hold", "swift", "Grip"), ("Hold", "swift", "Grip"),
            ("Hub.Hold.firm", "swift", "Grip.Firm"), ("Hold.firm", "swift", "Grip.Firm"),
            ("Hub.Hold.strength", "swift", "Grip.strength"), ("Hold.strength", "swift", "Grip.strength"),
            ("Hub.Route.Journey", "swift", "Trip"), ("Journey", "swift", "Trip"),
            ("Route.Journey", "kotlin", "Trip"), ("Journey", "kotlin", "Trip"),
            ("Route.Journey.metres", "kotlin", "Trip.metres"), ("Hub.Route.Journey", None, "Trip"),
            # the spelling as typed, before a name that differs from it in case alone
            ("Hub.Route.journey", "swift", "Route.journey"), ("Route.journey", "kotlin", "Route.journey"),
            ("hub.route.JOURNEY", "swift", None),
            # the caller's own language, in any case, before another language's spelling
            ("Yard.Bolt", "swift", "Latch"), ("Yard.Bolt", "kotlin", "Base.bolt"), ("Yard.Bolt", None, "Latch")):
        assert docs.resolve(name, lang) == api_id, (name, lang)
    assert docs.search("Hold", lang="swift")[0] == "Grip"
    assert docs.search("Hub.Hold", lang="swift")[0] == "Grip"
    assert docs.search("Route.Journey", lang="kotlin")[0] == "Trip"


def test_wo_230_the_tools_give_and_take_the_whole_name(snapshot, tmp_path, monkeypatch):
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps(snapshot))
    monkeypatch.setenv("BGGEO_MCP_SNAPSHOT", str(path))
    server._docs.cache_clear()
    try:
        assert "- Grip (enum) [Swift: Hub.Hold]: How to hold it. Pass `Hub.Hold.firm`." in server.search_docs("Hold", "ios")
        assert "- Trip (interface) [Kotlin: Route.Journey]: A trip." in server.search_docs("Journey", "android")
        assert server.get_api("Hub.Route.Journey", "ios").startswith("# Trip (interface)\n")
        assert server.get_api("Route.Journey", "android").startswith("# Trip (interface)\n")
    finally:
        server._docs.cache_clear()


def test_wo_230_a_snapshot_built_before_this_serves_the_names_it_served(snapshot):
    for entry in snapshot["entries"].values():
        entry.pop("enclosing", None)
    docs = Docs(snapshot)
    assert docs.name_in("Grip", "swift") == "Hold" and docs.name_in("Trip", "kotlin") == "Journey"
    assert docs.resolve("Hold.firm", "swift") == "Grip.Firm"
    assert "Swift name: `Hold`" in docs.render("Grip", "ios")
