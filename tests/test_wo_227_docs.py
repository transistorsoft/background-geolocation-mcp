"""WO-227: docs come back in the project's language."""
from __future__ import annotations

import pytest

from bggeo_mcp import server
from bggeo_mcp.docs import LANG, Docs
from conftest import VERSIONS
from mcp.server.mcpserver.exceptions import ToolError


@pytest.mark.parametrize("platform", sorted(LANG))
def test_wo_227_get_api_answers_in_the_platforms_language(snapshot, platform):
    lang = LANG[platform]
    text = Docs(snapshot).render("Widget.speed", platform)
    assert f"// {lang}" in text                      # the example
    assert f"```{lang}\n" in text
    for other in set(LANG.values()) - {lang}:
        assert f"// {other}" not in text
    assert VERSIONS[platform] in text.splitlines()[1]  # stamped with that SDK's version
    assert "After the example." in text


def test_wo_227_missing_language_falls_back_to_labelled_typescript(snapshot):
    text = Docs(snapshot).render("Widget.iosOnly", "android")
    assert "No Kotlin signature is documented. TypeScript, for reference:" in text
    assert "No Kotlin example is documented. TypeScript, for reference:" in text
    assert "```kotlin" not in text


def test_wo_227_links_become_ids_get_api_accepts(snapshot):
    docs = Docs(snapshot)
    text = docs.render("Widget.speed", "react-native")
    assert "`Widget.start`" in text                  # sibling widened to its full id
    assert "fast mode (`Mode.Fast`)" in text
    assert "{@link" not in text and "@example" not in text
    assert docs.resolve("Widget.start") == "Widget.start"


def test_wo_227_containers_list_their_members(snapshot):
    text = Docs(snapshot).render("Widget", "flutter")
    assert "- `Widget.speed` (property)" in text and "- `Widget.start` (method)" in text
    assert "Mode.Fast" not in text


def test_wo_227_search_ranks_names_above_prose(snapshot):
    docs = Docs(snapshot)
    # the name itself, then a name that contains it, then a mention in prose
    assert docs.search("speed") == ["Widget.speed", "Gadget.speedLimit", "Widget.start"]
    assert docs.search("widget start")[0] == "Widget.start"
    assert docs.search("zzz") == []


def test_wo_227_resolve_accepts_unambiguous_short_names(snapshot):
    docs = Docs(snapshot)
    assert docs.resolve("speed") == "Widget.speed"
    assert docs.resolve("widget.SPEED") == "Widget.speed"
    assert docs.resolve("nope") is None


EXPECTED_STAMP = {
    "react-native": "TypeScript · react-native-background-geolocation 5.10.0",
    "capacitor": "TypeScript · @transistorsoft/capacitor-background-geolocation 9.10.0",
    "cordova": "TypeScript · cordova-background-geolocation-lt 5.7.0",
    "flutter": "Dart · flutter_background_geolocation 5.11.0",
    "android": "Kotlin · tslocationmanager (Android) 4.8.0",
    "ios": "Swift · TSLocationManager (iOS) 4.10.0",
}


@pytest.mark.parametrize("platform", sorted(LANG))
def test_wo_227_stamp_names_the_platforms_own_package(snapshot, platform):
    assert Docs(snapshot).render("Widget.speed", platform).splitlines()[1] == EXPECTED_STAMP[platform]


def test_wo_227_unplaced_example_is_shown_under_its_title(snapshot):
    docs = Docs(snapshot)
    # the title is shown, and a link inside it is rendered like any other
    assert "**Legacy flat config, before `Widget`**\n```ts\nwidget.start({ speed: 1 }); // old form\n```" \
        in docs.render("Widget.start", "capacitor")
    assert "**Legacy flat config, before `Widget`**\nNo Kotlin example is documented. TypeScript, for reference:" \
        in docs.render("Widget.start", "android")
    assert "**Example 1**" not in docs.render("Widget.speed", "ios")      # a generic title is noise


def test_wo_227_example_without_typescript_is_not_dropped(snapshot):
    text = Docs(snapshot).render("Mode", "react-native")
    assert "No TypeScript example is documented. Dart, for reference:\n```dart\nMode.fast;" in text


def test_wo_227_code_written_into_a_description_is_labelled_for_other_languages(snapshot):
    docs = Docs(snapshot)
    assert "TypeScript, for reference (this passage has no Dart version):\n```ts\nwidget.fenced();" \
        in docs.render("Widget", "flutter")
    own = docs.render("Widget", "cordova")
    assert "```ts\nwidget.fenced();" in own and "this passage has no" not in own


def test_wo_227_links_that_name_no_api_entry_become_plain_words(snapshot):
    text = Docs(snapshot).render("Mode.Fast", "react-native")
    assert "See the HTTP Guide," in text and "`HTTP`" not in text
    assert "`Widget.iosOnly`" in text        # one entry has that member: widened
    assert "`start`" in text                 # two do: left as written


def test_wo_227_search_takes_a_pasted_call(snapshot):
    docs = Docs(snapshot)
    # Without the call stripped, `speed()` is only the word "speed", and
    # Gadget.speedLimit matches that word better.
    assert docs.search("speed()")[0] == "Widget.speed"
    assert docs.search("Widget.speed();")[0] == "Widget.speed"
    assert docs.search("speed(1)") == docs.search("speed")


def test_wo_227_ambiguous_short_name_does_not_resolve(snapshot):
    docs = Docs(snapshot)
    assert docs.resolve("start") is None
    assert docs.resolve("Gadget.start") == "Gadget.start"


def test_wo_227_search_docs_marks_hits_the_platform_has_no_signature_for(served):
    assert "- Widget.iosOnly (property) [no Kotlin signature documented]:" in server.search_docs("iosOnly", "android")
    assert "- Widget.iosOnly (property): " in server.search_docs("iosOnly", "ios")    # it has a Swift one
    assert "[no" not in server.search_docs("iosOnly")                                # no platform, no marks


# ── what each language calls things, and the setup guide's example ─────────────
# The 2026-12-11 comparison: with this server, 0 of 9 native Android answers ran.
# They copied `LogLevel.Verbose` (Kotlin: VERBOSE), never called BGGeo.init(), had
# no import to copy, and `get_api("BGGeo")` found nothing.

def test_wo_227_enum_members_are_listed_as_the_language_writes_them(snapshot):
    docs = Docs(snapshot)
    assert "- `Grade.HIGH` (enum_member)" in docs.render("Level", "android")    # the type is renamed too
    assert "- `Level.high` (enum_member)" in docs.render("Level", "flutter")
    assert "- `Level.high` (enum_member)" in docs.render("Level", "ios")
    assert "- `Level.High` (enum_member)" in docs.render("Level", "capacitor")  # the id is TypeScript's
    # No Kotlin signature, so no Kotlin name: the id is shown and said to be only that.
    assert "- `Level.Low` (enum_member, no Kotlin name documented)" in docs.render("Level", "android")
    assert "- `Level.Low` (enum_member)" in docs.render("Level", "react-native")
    assert "- `Mode.FAST` (enum_member)" in docs.render("Mode", "android")      # its type has no Kotlin name


def test_wo_227_an_enum_member_named_in_text_is_written_in_the_readers_language(snapshot):
    docs = Docs(snapshot)
    kotlin = docs.render("BackgroundGeolocation.ready", "android")
    assert "Pass `Grade.HIGH` or `Level.Low`; see `Grade.HIGH`." in kotlin       # written by hand, and a link
    assert "ready({ level: `Level.High` }); // code is left as written" in kotlin
    assert "Pass `Level.high` or `Level.Low`; see `Level.high`." in docs.render("BackgroundGeolocation.ready", "flutter")
    assert "Pass `Level.High` or `Level.Low`; see `Level.High`." in docs.render("BackgroundGeolocation.ready", "cordova")
    assert "fast mode (`Mode.FAST`)" in docs.render("Widget.speed", "android")
    assert "`Widget.start`" in docs.render("Widget.speed", "android")           # only enum members change


def test_wo_227_a_page_says_what_the_language_calls_it(snapshot):
    docs = Docs(snapshot)
    assert docs.render("BackgroundGeolocation", "android").splitlines()[2] == "Kotlin name: `BGGeo`"
    assert docs.render("Level.High", "android").splitlines()[2] == "Kotlin name: `Grade.HIGH`"
    assert docs.render("Level.High", "ios").splitlines()[2] == "Swift name: `Level.high`"
    for same in (docs.render("BackgroundGeolocation", "flutter"), docs.render("Level.High", "react-native"),
                 docs.render("Level.Low", "android")):
        assert " name: " not in same and same.splitlines()[2] == ""


def test_wo_227_a_languages_own_name_finds_the_entry(snapshot):
    docs = Docs(snapshot)
    assert docs.resolve("BGGeo", "kotlin") == "BackgroundGeolocation"
    assert docs.resolve("bggeo.ready", "kotlin") == "BackgroundGeolocation.ready"   # a member under that name
    assert docs.resolve("Grade.HIGH", "kotlin") == "Level.High"
    assert docs.resolve("Grade.High", "kotlin") == "Level.High"
    assert docs.resolve("Level.HIGH", "kotlin") == "Level.High"
    assert docs.resolve("Grade", "kotlin") == "Level"
    assert docs.resolve("BGGeo") == "BackgroundGeolocation"          # no language given: any that is unique
    assert docs.resolve("BGGeo", "dart") == "BackgroundGeolocation"  # not Dart's name, still only one entry's
    assert docs.resolve("Kit", "kotlin") is None                     # Kotlin calls two types that
    assert docs.resolve("Kit") is None
    assert docs.resolve("Crate", "kotlin") == "Crate"
    assert docs.resolve("Bin", "swift") == "Crate" and docs.resolve("Bin", "dart") == "Pouch"
    assert docs.resolve("Bin") is None and docs.resolve("Bin", "kotlin") is None


def test_wo_227_search_answers_to_a_languages_own_name(snapshot):
    docs = Docs(snapshot)
    assert docs.search("BGGeo", lang="kotlin")[0] == "BackgroundGeolocation"
    assert docs.search("BGGeo.ready()", lang="kotlin")[0] == "BackgroundGeolocation.ready"
    assert docs.search("Grade", lang="kotlin")[:2] == ["Level", "Level.High"]
    assert docs.search("Grade", lang="dart") == []                   # not a Dart name, in no description
    assert docs.search("BGGeo")[0] == "BackgroundGeolocation"        # language not given: every language's names
    assert docs.search("speed", lang="kotlin") == docs.search("speed")


def test_wo_227_search_docs_shows_the_languages_own_name(served):
    assert "- BackgroundGeolocation (class) [Kotlin: BGGeo]: The entry point." in server.search_docs("BGGeo", "android")
    assert "- Level.High (enum_member) [Kotlin: Grade.HIGH]: Try hard." in server.search_docs("Level.High", "android")
    assert "- Level.High (enum_member) [Dart: Level.high]: " in server.search_docs("Level.High", "flutter")
    # another language's name for something is not this developer's word for it
    assert server.search_docs("Grade", "android").startswith("- Level (enum) [Kotlin: Grade]")
    assert server.search_docs("Grade", "flutter").startswith("No API entry matches 'Grade'")
    plain = server.search_docs("Level.High", "react-native") + server.search_docs("Level.High")
    assert "[" not in plain
    # a summary line gets the same treatment as a page
    assert "Pass `Grade.HIGH` or `Level.Low`" in server.search_docs("ready", "android")
    assert server.get_api("BGGeo", "android").startswith("# BackgroundGeolocation (class)\n")
    assert server.get_api("Grade.HIGH", "android").startswith("# Level.High (enum_member)\n")
    assert server.get_api("Bin", "ios").startswith("# Crate (class)\n")         # the platform's language decides
    assert server.get_api("Bin", "flutter").startswith("# Pouch (class)\n")


@pytest.mark.parametrize("platform", sorted(LANG))
def test_wo_227_the_setup_example_is_shown_where_a_first_lookup_lands(snapshot, platform):
    docs = Docs(snapshot)
    example = snapshot["getting_started"][platform]
    page = docs.render("BackgroundGeolocation", platform)
    assert "\n## Setup guide example\n" in page and example in page
    assert page.index(example) < page.index("## Members")
    assert docs.render("BackgroundGeolocation.ready", platform).rstrip().endswith(example)
    for other in set(LANG) - {platform}:
        if snapshot["getting_started"][other] != example:
            assert snapshot["getting_started"][other] not in page
    assert "Setup guide example" not in docs.render("Level", platform)
    assert "Setup guide example" not in docs.render("Widget.start", platform)


def test_wo_227_a_snapshot_built_before_the_examples_still_serves(snapshot):
    del snapshot["getting_started"]
    assert "Setup guide example" not in Docs(snapshot).render("BackgroundGeolocation.ready", "android")


@pytest.mark.parametrize("content", ["not json", "{}", '{"meta": {}}'])
def test_wo_227_unreadable_snapshot_is_an_error_the_model_can_read(served, content):
    served.write_text(content)
    server._docs.cache_clear()
    with pytest.raises(ToolError, match="not readable"):
        server.search_docs("speed")
