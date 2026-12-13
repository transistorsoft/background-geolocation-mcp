#!/usr/bin/env bash
# Everything worth checking before tagging a release (WO-229). It is loganalyzer's
# preflight, for a server instead of a command.
#
# The test suite does not catch packaging or resolution failures: a wheel without its
# docs snapshot still installs and still starts; `uvx <pkg>` fails when no console script
# is named after the package; the npm bin has to resolve from a tarball and hand stdio
# through untouched. None of that is reachable from `pytest`, and all of it is from here.
#
#   scripts/preflight.sh
#
# Builds into throwaway directories, touches no registry, publishes nothing.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

PY_PKG="transistorsoft-background-geolocation-mcp"
NPM_PKG="@transistorsoft/background-geolocation-mcp"

GREEN=$'\033[0;32m'; RED=$'\033[0;31m'; DIM=$'\033[2m'; RESET=$'\033[0m'
ok()   { echo "  ${GREEN}✓${RESET} $1"; }
fail() { echo "  ${RED}✗${RESET} $1" >&2; exit 1; }
step() { echo; echo "${DIM}── $1${RESET}"; }

step "1. tests"
cd "$ROOT"
uv run pytest -q >/dev/null || fail "test suite"
ok "$(uv run pytest -q 2>&1 | tail -1)"

step "2. version pins agree"
PY_VER="$(grep -m1 '^version = ' pyproject.toml | cut -d'"' -f2)"
NPM_VER="$(node -p "require('$ROOT/npm/package.json').version" 2>/dev/null || echo "?")"
CLI_VER="$(grep -o 'PY_VERSION = "[^"]*"' npm/bin/cli.js | cut -d'"' -f2)"
REG_VERS="$(node -p "const s = require('$ROOT/server.json'); [s.version, ...s.packages.map(p => p.version)].join(' ')" 2>/dev/null || echo "?")"
[ "$PY_VER" = "$NPM_VER" ] || fail "npm/package.json is $NPM_VER, pyproject is $PY_VER"
[ "$PY_VER" = "$CLI_VER" ] || fail "cli.js pins $CLI_VER, pyproject is $PY_VER"
for v in $REG_VERS; do [ "$v" = "$PY_VER" ] || fail "server.json says $v, pyproject is $PY_VER"; done
ok "pyproject / npm / cli.js / server.json all $PY_VER"

step "3. wheel builds and carries the docs snapshot"
uv build --out-dir "$WORK/dist" >/dev/null 2>&1 || fail "uv build"
WHEEL="$(ls "$WORK"/dist/*.whl)"
# Listed to a file first. `unzip -l | grep -q` under pipefail fails when grep finds its
# match and leaves before unzip has finished writing: a wheel that is fine, reported broken.
unzip -l "$WHEEL" >"$WORK/wheel.txt"
grep -q "bggeo_mcp/snapshot.json" "$WORK/wheel.txt" || fail "the wheel has no snapshot.json: every docs tool would answer that it is missing"
for f in LICENSE NOTICE; do
  grep -q "licenses/$f" "$WORK/wheel.txt" || fail "the wheel does not carry $f"
done
ok "$(basename "$WHEEL") — snapshot.json, LICENSE, NOTICE"

step "4. wheel installs clean, BOTH console scripts exist, and the server answers"
cd "$WORK" && uv venv -q && uv pip install -q "$WHEEL"
for cmd in bggeo-mcp "$PY_PKG"; do
  [ -x ".venv/bin/$cmd" ] || fail "$cmd missing — \`uvx <package>\` needs a script named after the package"
  ./.venv/bin/python "$ROOT/scripts/stdio_check.py" "$WORK/.venv/bin/$cmd" >"$WORK/check.txt" 2>"$WORK/check.err" \
    || fail "$cmd over stdio: $(tail -1 "$WORK/check.err")"
done
ok "bggeo-mcp + $PY_PKG: $(cat "$WORK/check.txt")"

step "5. npm package resolves its bin and passes stdio through"
cd "$ROOT/npm"
TGZ="$WORK/$(npm pack --silent --pack-destination "$WORK")"
mkdir "$WORK/npm" && cd "$WORK/npm" && npm init -y --silent >/dev/null 2>&1
npm install --silent "$TGZ" >/dev/null 2>&1 || fail "npm install of the tarball"
[ -x node_modules/.bin/bggeo-mcp ] || fail "npm bin 'bggeo-mcp' not created"
# Against the wheel just built, not the pinned version: that version does not exist on
# PyPI until this release ships, so the pin would only ever test the PREVIOUS one.
BGGEO_MCP_FROM="$WHEEL" "$WORK/.venv/bin/python" "$ROOT/scripts/stdio_check.py" \
  "$WORK/npm/node_modules/.bin/bggeo-mcp" >"$WORK/check.txt" 2>"$WORK/check.err" \
  || fail "npm launcher over stdio: $(tail -1 "$WORK/check.err")"
ok "the npx bin runs the wheel under test: $(cat "$WORK/check.txt")"

step "6. this version is not already published"
# The only irreversible mistake here. A PyPI version can never be reused and an npm one
# only within 72 hours, so "already taken" must surface now. Skipped without network.
if curl -sfI --max-time 8 https://pypi.org >/dev/null 2>&1; then
  PY_CODE="$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 "https://pypi.org/pypi/$PY_PKG/$PY_VER/json")"
  [ "$PY_CODE" = "404" ] || fail "PyPI already has $PY_VER (HTTP $PY_CODE) — bump the version, it cannot be reused"
  NPM_CODE="$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 "https://registry.npmjs.org/${NPM_PKG/\//%2F}/$PY_VER")"
  [ "$NPM_CODE" = "404" ] || fail "npm already has $PY_VER (HTTP $NPM_CODE) — bump the version"
  ok "$PY_VER is unused on both registries"
else
  echo "  ${DIM}- skipped (offline)${RESET}"
fi

step "7. the snapshot in the wheel may ship"
# Last on purpose: everything above is worth knowing even while the docs are not ready.
# In a checkout where git ignores the snapshot the test suite skips this check, so it is
# made here on the wheel itself.
unzip -p "$WHEEL" "bggeo_mcp/snapshot.json" | "$WORK/.venv/bin/python" -c '
import json, re, sys
text = sys.stdin.read(); meta = json.loads(text)["meta"]
problems = []
if "+dirty" in meta["commit"]: problems.append("cut from uncommitted docs (" + meta["commit"] + ")")
odd = {p: v for p, v in meta["versions"].items() if not re.fullmatch(r"\d+\.\d+\.\d+", v)}
if odd: problems.append("not release versions: " + str(odd))
if "TODO(" in text: problems.append("a docs entry is still marked TODO: it documents something not released")
if problems: sys.exit("; ".join(problems))
print(meta["commit"], " ".join(p + " " + v for p, v in sorted(meta["versions"].items())))
' >"$WORK/snap.txt" 2>"$WORK/snap.err" || fail "the snapshot may not ship: $(tail -1 "$WORK/snap.err")"
ok "snapshot $(cat "$WORK/snap.txt")"

echo
echo "${GREEN}preflight passed${RESET} — $PY_VER is ready to tag"
echo "${DIM}  git tag v$PY_VER && git push origin v$PY_VER${RESET}"
echo "${DIM}  then approve the staged npm version on npmjs.com (Staged Packages): the release stages it, it does not publish it${RESET}"
