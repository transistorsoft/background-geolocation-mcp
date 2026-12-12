"""WO-229: a TypeScript example names the package its reader imports from.

The docs write one TypeScript example for three plugins. Where it imports the plugin it
says {{pluginName}}, and the snapshot keeps that: only an answer knows the platform.
"""
from __future__ import annotations

import pytest

from bggeo_mcp.docs import LANG, PACKAGE, Docs

PLACEHOLDER = "{{pluginName}}"


def _importing(snapshot: dict, api_id: str) -> Docs:
    code = snapshot["entries"][api_id]["examples"]["example-1"]["code"]
    code["ts"] = f'import Widget from "{PLACEHOLDER}";\n' + code["ts"]
    return Docs(snapshot)


@pytest.mark.parametrize("platform", sorted(LANG))
def test_wo_229_a_typescript_developer_gets_their_own_package(snapshot, platform):
    text = _importing(snapshot, "Widget.speed").render("Widget.speed", platform)
    assert PLACEHOLDER not in text
    if LANG[platform] == "ts":
        assert f'import Widget from "{PACKAGE[platform]}";' in text
    else:                               # their own language's example, which imports nothing
        assert "import Widget" not in text


def test_wo_229_typescript_shown_for_reference_names_a_real_package(snapshot):
    """An example with no Kotlin version is shown in TypeScript, labelled. Its import
    cannot name the Android SDK, and must not be left as a placeholder."""
    text = _importing(snapshot, "Widget.iosOnly").render("Widget.iosOnly", "android")
    assert "No Kotlin example is documented. TypeScript, for reference:" in text
    assert f'import Widget from "{PACKAGE["react-native"]}";' in text and PLACEHOLDER not in text
