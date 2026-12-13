"""WO-229: the names and pins that hold the three packages together.

One release is a PyPI package, an npm launcher that runs it, and a registry entry that
points at both. They live in four files that nothing but a check keeps in step, and a
mismatch shows only after a version number has been used up.
"""
from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
PROJECT = PYPROJECT["project"]
WORKFLOW = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
NPM = json.loads((ROOT / "npm" / "package.json").read_text(encoding="utf-8"))
CLI = (ROOT / "npm" / "bin" / "cli.js").read_text(encoding="utf-8")
SERVER = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))


def test_wo_229_uvx_can_find_the_server():
    """`uvx <package>` runs the executable named after the package and no other."""
    scripts = PROJECT["scripts"]
    assert scripts[PROJECT["name"]] == scripts["bggeo-mcp"] == "bggeo_mcp.server:main"


def test_wo_229_the_npm_launcher_runs_this_version_of_this_package():
    """`npx <launcher>@X` must run X. A pin that drifts makes the npm version a lie."""
    version = PROJECT["version"]
    assert NPM["version"] == version
    assert re.search(r'PY_VERSION = "([^"]+)"', CLI).group(1) == version
    assert re.search(r'PY_PACKAGE = "([^"]+)"', CLI).group(1) == PROJECT["name"]
    name = re.search(r'const NAME = "([^"]+)"', CLI).group(1)
    assert name in PROJECT["scripts"] and list(NPM["bin"]) == [name]


def test_wo_229_the_npm_launcher_verifies_what_it_downloads():
    """It fetches and executes a binary, so the checksum check is not optional."""
    assert "createHash" in CLI and "sha256" in CLI and "checksum mismatch" in CLI
    assert re.search(r'UV_VERSION = "\d+\.\d+\.\d+"', CLI)        # pinned, not "latest"


def test_wo_229_the_npm_launcher_leaves_stdout_to_the_protocol():
    """An assistant reads JSON-RPC from the server's stdout. One line of the launcher's
    own there, a progress message say, and the assistant fails to connect."""
    assert "console.log" not in CLI and "process.stdout" not in CLI
    assert 'stdio: "inherit"' in CLI


def test_wo_229_the_launcher_checks_uv_against_digests_it_carries():
    """A checksum fetched beside the archive proves only that the download arrived whole."""
    table = CLI.split("const TARGETS = {", 1)[1].split("\n};", 1)[0]
    targets = re.findall(r'^  "([a-z0-9]+-[a-z0-9]+)": \{', table, re.MULTILINE)
    digests = re.findall(r'sha256: "([0-9a-f]{64})"', table)
    assert sorted(targets) == ["darwin-arm64", "darwin-x64", "linux-arm64", "linux-x64", "win32-arm64", "win32-x64"]
    assert len(digests) == len(set(digests)) == len(targets)
    assert "const expected = target.sha256;" in CLI
    assert "}.sha256" not in CLI and CLI.count("fetchBuffer(`") == 1      # one download: the archive
    assert CLI.index("actual !== expected") < CLI.index("fs.writeFileSync(archivePath")


def test_wo_229_the_launchers_overrides_are_documented():
    """An undocumented variable that runs any code is one a reader cannot weigh."""
    readme = (ROOT / "npm" / "README.md").read_text(encoding="utf-8")
    for variable in sorted(set(re.findall(r"process\.env\.(BGGEO_MCP_[A-Z_]+)", CLI))):
        assert f"`{variable}`" in readme, variable


def test_wo_229_the_registry_entry_points_at_both_packages_at_this_version():
    version = PROJECT["version"]
    assert SERVER["version"] == version
    packages = {package["registryType"]: package for package in SERVER["packages"]}
    assert packages["pypi"]["identifier"] == PROJECT["name"] and packages["npm"]["identifier"] == NPM["name"]
    assert {package["version"] for package in SERVER["packages"]} == {version}
    assert all(package["transport"] == {"type": "stdio"} for package in SERVER["packages"])


def test_wo_229_the_registry_can_verify_who_owns_the_packages():
    """It looks for `mcpName` in the npm package and `mcp-name:` in the README that becomes
    the PyPI description, and both must be the server's name. The name's token must end at
    a boundary: glued to a full stop it does not match."""
    name = SERVER["name"]
    assert NPM["mcpName"] == name
    for readme in (ROOT / "README.md", ROOT / "npm" / "README.md"):
        assert re.search(rf"mcp-name: {re.escape(name)}(?:\s|-->|<)", readme.read_text(encoding="utf-8")), readme
    assert PROJECT["readme"] == "README.md"


def test_wo_229_the_registry_entry_fits_the_registrys_limits():
    """From the registry's schema (2025-12-11): it refuses what does not fit."""
    assert re.fullmatch(r"[a-zA-Z0-9.-]+/[a-zA-Z0-9._-]+", SERVER["name"]) and 3 <= len(SERVER["name"]) <= 200
    assert 1 <= len(SERVER["title"]) <= 100 and 1 <= len(SERVER["description"]) <= 100
    assert not re.match(r"[\^~<>=]", SERVER["version"])            # a range is prohibited


def test_wo_229_the_licence_and_the_docs_notice_ship():
    """MIT covers the code. The docs snapshot is not code, and NOTICE says whose it is.
    The licence expression is what PyPI and every scanner show, and a published version's
    metadata cannot be changed: it must not say MIT for the whole wheel."""
    assert PROJECT["license"] == "MIT AND LicenseRef-Transistor-Docs"
    assert PROJECT["license-files"] == ["LICENSE", "NOTICE"]
    licence = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert licence.startswith("MIT License")
    notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
    assert "snapshot.json" in notice and "not covered by the MIT License" in notice
    assert "info@transistorsoft.com" in notice
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "[NOTICE](NOTICE)" in readme and "not under the MIT licence" in readme
    # The launcher is code and nothing else, so MIT is the whole of it; npm packs a
    # LICENSE that sits beside package.json whatever `files` says.
    assert NPM["license"] == "MIT"
    assert (ROOT / "npm" / "LICENSE").read_text(encoding="utf-8") == licence


def test_wo_229_the_release_workflow_keeps_the_name_the_registrations_use():
    """PyPI's and npm's Trusted Publishing registrations name the workflow file."""
    workflow = WORKFLOW
    assert "pypa/gh-action-pypi-publish" in workflow and "npm stage publish --provenance" in workflow
    assert workflow.index("pypa/gh-action-pypi-publish") < workflow.index("npm stage publish --provenance") \
        < workflow.index("mcp-publisher publish")       # the launcher pins a PyPI version; the registry checks both
    assert "continue-on-error: true" in workflow        # a registry failure does not fail the release


def _jobs() -> dict[str, str]:
    """Each job's text, by name, without its comment lines. Read as text: the tests
    need nothing a clone lacks."""
    body = "\n".join(line for line in WORKFLOW.split("\njobs:\n", 1)[1].splitlines()
                     if not line.lstrip().startswith("#"))
    names = re.findall(r"^  ([a-z][a-z0-9_-]*):[ \t]*$", body, re.MULTILINE)
    parts = re.split(r"^  [a-z][a-z0-9_-]*:[ \t]*$", body, flags=re.MULTILINE)[1:]
    return dict(zip(names, parts, strict=True))


def test_wo_229_every_action_is_pinned_to_a_commit():
    """A tag or a branch can be moved to other code after the workflow was reviewed, and
    three of these jobs can mint a token that publishes. Each pin names its version."""
    uses = re.findall(r"^\s*(?:- )?uses: (\S+)(.*)$", WORKFLOW, re.MULTILINE)
    assert len(uses) >= 9
    for action, comment in uses:
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", action), action
        assert re.fullmatch(r" # v\d+\.\d+\.\d+", comment), (action, comment)


def test_wo_229_no_build_code_runs_where_a_pypi_token_can_be_minted():
    jobs = _jobs()
    assert list(jobs) == ["test", "build", "publish", "npm", "registry"]
    holders = {name for name, text in jobs.items() if "id-token: write" in text}
    assert holders == {"publish", "npm", "registry"}
    assert "uv build" in jobs["build"] and "upload-artifact" in jobs["build"]
    # The PyPI job downloads what `build` made and uploads it. Nothing of the project's runs.
    assert "needs: build" in jobs["publish"] and "download-artifact" in jobs["publish"]
    assert "run:" not in jobs["publish"] and "checkout" not in jobs["publish"]
    for name in holders:
        assert not re.search(r"\buv (?:build|sync|run|pip)\b|pip install", jobs[name]), name


def test_wo_229_a_release_runs_from_a_tag_on_the_default_branch():
    """Before anything is built. A version number can be used once, so a tag on a branch
    nobody merged, or a manual run on a branch, must stop here and not at a registry. No
    check is left that a run on another ref would skip. The org has no GitHub environments,
    so this is what can be done: it stops the accident, not someone who can push."""
    build = _jobs()["build"]
    guard = build.index("A release runs from a v* tag on the default branch")
    assert guard < build.index("Tag must match the packaged version") < build.index("uv build")
    assert "refs/tags/v*) ;;" in build and "exit 1" in build
    assert 'git merge-base --is-ancestor "$GITHUB_SHA" "origin/$DEFAULT_BRANCH"' in build
    assert "fetch-depth: 0" in build                 # the ancestry question needs the history
    assert not re.search(r"^\s*if:", WORKFLOW, re.MULTILINE)


def test_wo_229_the_registry_job_waits_until_both_packages_show_the_version():
    """npm answered 404 for about four minutes after 0.1.0 was published, and the registry
    refuses an entry whose package it cannot fetch at that version. The wait asks the
    addresses the registry asks, for every package server.json names, and it is over
    before the login: that token lasts five minutes. Since WO-234 the launcher is staged,
    so the wait is also the time a maintainer has to approve it: an hour."""
    registry = _jobs()["registry"]
    wait = registry.index("- name: Wait until npm and PyPI show this version")
    login = registry.index("- name: Authenticate to MCP Registry")
    assert wait < login < registry.index("./mcp-publisher login") < registry.index("./mcp-publisher publish")
    step = registry[wait:login]
    assert "server.json" in step                     # the versions the registry is about to be told
    waits_for = set(re.findall(r'\.registryType == "([a-z]+)"', step))
    assert waits_for == {package["registryType"] for package in SERVER["packages"]}
    assert "error(" in step                          # a package type with no wait stops the job
    # As the registry spells them: the scope's slash escaped, the "@" left alone.
    assert '"https://registry.npmjs.org/\\(.identifier | sub("/"; "%2F"))/\\(.version)"' in step
    assert '"https://pypi.org/pypi/\\(.identifier)/\\(.version)/json"' in step
    assert "--header 'Accept: application/json'" in step and '[ "$code" = 200 ]' in step
    assert "deadline=$((SECONDS + 3600))" in step and "sleep 15" in step and "exit 1" in step
    assert "approve it on npmjs.com" in step         # what to do when the hour runs out


def test_wo_234_the_launcher_is_staged_for_approval_and_never_published_from_here():
    """`npm stage publish` puts the launcher in npm's staging area; a maintainer's approval
    with 2FA publishes it. A direct `npm publish` anywhere in this file would skip that,
    and so would an approval run from here. The npm that runs must have the command."""
    jobs = _jobs()
    commands = re.findall(r"\bnpm (?:stage )?publish\b", "\n".join(jobs.values()))
    assert commands == ["npm stage publish"]
    assert "npm stage publish --provenance --access public" in jobs["npm"]
    assert not re.search(r"npm stage (?:approve|reject)|--otp", WORKFLOW)
    # `npm stage` arrived in npm 11.15.0 (npm's staged publishing page, read 2026-12-13).
    floor = tuple(map(int, re.search(r"need=(\d+\.\d+\.\d+)", jobs["npm"]).group(1).split(".")))
    pinned = tuple(map(int, re.search(r"npm install -g npm@(\d+\.\d+\.\d+)", jobs["npm"]).group(1).split(".")))
    assert (11, 15, 0) <= floor <= pinned
    assert "continue-on-error: true" in jobs["registry"] and "needs: npm" in jobs["registry"]


def test_wo_229_what_runs_at_release_time_is_an_exact_version():
    """The build backend, uv and npm are fetched when the release runs. No lockfile
    covers them, so the workflow and pyproject.toml say exactly which."""
    assert all(re.fullmatch(r"[A-Za-z0-9_.-]+==\d[\w.]*", r) for r in PYPROJECT["build-system"]["requires"])
    installs = re.findall(r"npm install -g (\S+)", WORKFLOW)
    assert installs and all(re.fullmatch(r"npm@\d+\.\d+\.\d+", spec) for spec in installs)
    launcher_uv = re.search(r'UV_VERSION = "([^"]+)"', CLI).group(1)
    for name in ("test", "build"):
        assert f'version: "{launcher_uv}"' in _jobs()[name], name
