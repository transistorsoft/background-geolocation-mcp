"""WO-229: what this package is allowed to contain, and to say.

Publishing assertions, not behaviour ones. This is the public half of a tool whose other
half reads a private docs database, and its snapshot is built there. These tests fail when
something from that side is about to ship: a private path in a file, in a tool's answer or
in the snapshot, a snapshot cut from a dirty tree, or a docs entry still waiting on a release.

They import nothing from the private tooling: the package polices itself from a bare clone.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

import test_wo_227_check_setup as projects
from bggeo_mcp import server, setup_check
from bggeo_mcp.docs import LANG
from conftest import FIXTURES, VERSIONS

ROOT = Path(__file__).resolve().parents[1]
SHIPPED_SNAPSHOT = ROOT / "src" / "bggeo_mcp" / "snapshot.json"

# Built at run time, so that this file does not hold what it forbids.
PRIVATE = {"a developer's home folder": "/" + "Users" + "/",
           "the private repo": "bg" + "-forge",
           "the private docs pipeline": "doc" + "forge",
           "the private half of this tool": "mcp" + "-forge"}
TEXT = {".py", ".md", ".toml", ".json", ".yml", ".yaml", ".txt", ".js", ".cfg", ".sh"}
UNSUFFIXED = {"LICENSE", "NOTICE"}
NOT_SHIPPED = {".venv", "__pycache__", ".pytest_cache", "node_modules", "dist", ".git"}
PUBLIC_FIELDS = {"kind", "description", "signatures", "examples", "ts_type", "optional", "categories", "enclosing"}


def private_names(text: str) -> list[str]:
    return [what for what, needle in PRIVATE.items() if needle in text]


def test_wo_229_no_shipped_file_names_a_private_place():
    offenders = []
    for path in sorted(ROOT.rglob("*")):
        if not (path.suffix in TEXT or path.name in UNSUFFIXED) or not path.is_file() \
                or NOT_SHIPPED & set(path.relative_to(ROOT).parts):
            continue
        if path == Path(__file__).resolve():
            continue
        offenders += [f"{path.relative_to(ROOT)} names {what}"
                      for what in private_names(path.read_text(encoding="utf-8", errors="replace"))]
    assert not offenders, "\n  ".join(["private names in shipped files:", *offenders])


def test_wo_229_no_docs_answer_names_a_private_place(served):
    snapshot = json.loads(served.read_text())
    for platform in LANG:
        answers = [server.get_api(api_id, platform) for api_id in snapshot["entries"]]
        answers += [server.search_docs(query, platform) for query in ("speed", "start", "Level.High", "ready")]
        for answer in answers:
            assert not private_names(answer), answer


def test_wo_229_no_setup_finding_names_a_private_place(tmp_path):
    """Every rule's citation, and whole reports on projects that break the rules."""
    for rule in setup_check.RULES:
        for platform in VERSIONS:
            cited = setup_check._cite(rule, platform)
            assert not private_names(cited) and ".md" not in cited and "WO-" not in cited, cited
            assert "https://docs.transistorsoft.com/" in cited or rule == "sdk-version", cited
    broken = [projects.react_native(tmp_path / "rn", plist={}, podfile="platform :ios, '13.0'\n", target="13.0",
                                    gradle="release { isShrinkResources = false }\n", version="4.19.4"),
              projects.cordova(tmp_path / "cordova", projects.MINIFY_XML,
                               {"res/android/build-extras.gradle": "minifyEnabled true\n",
                                "res/android/proguard-rules.pro": ""})]
    for project in broken:
        report = projects.run(project)
        assert len(projects.findings(report)) >= 3, report      # a report with nothing in it proves nothing
        assert "(rule source" not in report and not private_names(report.replace(str(tmp_path), "")), report


@pytest.mark.parametrize("path", [*sorted(FIXTURES.glob("snapshot*.json")), SHIPPED_SNAPSHOT], ids=lambda p: p.name)
def test_wo_229_a_snapshot_holds_the_public_fields_and_nothing_else(path):
    if not path.is_file():
        pytest.skip("no snapshot built here")
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    assert set(snapshot) <= {"meta", "entries", "getting_started"}
    assert set(snapshot["meta"]) == {"commit", "versions"}
    extra = {field for entry in snapshot["entries"].values() for field in entry} - PUBLIC_FIELDS
    assert not extra, f"fields that are not public: {sorted(extra)}"


def test_wo_229_the_shipped_snapshot_is_a_clean_cut_of_released_docs():
    """A snapshot that ships was cut from a clean tree, describes released versions, and
    has no entry still marked as waiting for one."""
    if not SHIPPED_SNAPSHOT.is_file():
        pytest.skip("no snapshot built here")
    try:
        ignored = subprocess.run(["git", "check-ignore", "-q", str(SHIPPED_SNAPSHOT)], cwd=ROOT).returncode == 0
    except OSError:
        ignored = False         # no git: this is an unpacked release, so the file is what ships
    if ignored:
        pytest.skip("git ignores the snapshot here: a local build, not a shipped file")
    text = SHIPPED_SNAPSHOT.read_text(encoding="utf-8")
    meta = json.loads(text)["meta"]
    assert "+dirty" not in meta["commit"], "the snapshot was cut from uncommitted docs"
    unreleased = {platform: version for platform, version in meta["versions"].items()
                  if not re.fullmatch(r"\d+\.\d+\.\d+", version)}
    assert not unreleased, f"not release versions: {unreleased}"
    assert "TODO(" not in text, "a docs entry is still marked TODO: it documents something not released"
