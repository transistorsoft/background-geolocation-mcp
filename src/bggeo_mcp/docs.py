"""Docs lookup over the built snapshot (WO-227). No network: one JSON file, cut from the SDK's docs."""
from __future__ import annotations

import json
import re
from pathlib import Path

# Which language an SDK's developer writes. Three plugins share TypeScript.
LANG = {"react-native": "ts", "capacitor": "ts", "cordova": "ts",
        "flutter": "dart", "android": "kotlin", "ios": "swift"}
LANG_NAME = {"ts": "TypeScript", "dart": "Dart", "kotlin": "Kotlin", "swift": "Swift"}
PACKAGE = {"react-native": "react-native-background-geolocation",
           "capacitor": "@transistorsoft/capacitor-background-geolocation",
           "cordova": "cordova-background-geolocation-lt",
           "flutter": "flutter_background_geolocation",
           "android": "tslocationmanager (Android)",
           "ios": "TSLocationManager (iOS)"}

_STOP = frozenset("a an the to of in on is do i how my for and or with what when why".split())
_LINK = re.compile(r"\{@link\s+([^}|\s]+)\s*(\|?)\s*([^}]*)\}")
_EXAMPLE = re.compile(r"^[ \t]*@example[ \t]+(\S+)[ \t]*$", re.MULTILINE)
_FENCE = re.compile(r"^([ \t]*)```(\w+)[ \t]*$", re.MULTILINE)
# Fence tags that mean one of the SDK languages. Others (xml, bash, java) are left alone.
_FENCE_LANG = {"ts": "ts", "typescript": "ts", "tsx": "ts", "js": "ts", "javascript": "ts",
               "jsx": "ts", "dart": "dart", "kotlin": "kotlin", "kt": "kotlin", "swift": "swift"}
_GENERIC_TITLE = re.compile(r"Example \d+")
_TYPES = ("class", "interface", "enum")
# The name a signature gives its type: `class BGGeo`, `enum class TriggerActivity`,
# `public struct Coords: Sendable`.
_TYPE_NAME = re.compile(r"\b(?:enum\s+class|class|enum|struct|object|interface|protocol)\s+(\w+)")
# The name a signature gives an enum member: `val HIGH: DesiredAccuracy`, `case high = 2`,
# `DesiredAccuracy.high`, `static const BOOT = "boot"`. TypeScript's is the docs id.
_MEMBER_NAME = {"kotlin": re.compile(r"\bval\s+(\w+)"),
                "swift": re.compile(r"\bcase\s+`?(\w+)"),
                "dart": re.compile(r"(?:\bconst\s+|\.)(\w+)\s*(?:=|$)")}
_INLINE_ID = re.compile(r"`([A-Za-z_]\w*(?:\.\w+)+)`")
# Where the setup guide's worked example is shown: the two entries every first
# lookup passes through. The entries take its imports and one-time setup for granted.
START_ON = ("BackgroundGeolocation", "BackgroundGeolocation.ready")


def _words(text: str) -> list[str]:
    """Lower-case words, splitting camelCase: stopOnStationary -> stop on stationary."""
    return [w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", text)]


class Docs:
    def __init__(self, snapshot: dict):
        self.meta = snapshot["meta"]
        self.entries = snapshot["entries"]
        self.start = snapshot.get("getting_started", {})    # platform -> the setup guide's example
        self._by_member: dict[str, list[str]] = {}       # last segment, exact case -> ids
        for api_id in self.entries:
            self._by_member.setdefault(api_id.rsplit(".", 1)[-1], []).append(api_id)
        # The docs ids are the TypeScript names. What the other languages call a type
        # or an enum member is in its signature: BackgroundGeolocation is BGGeo in
        # Kotlin, LogLevel.Verbose is LogLevel.VERBOSE. An assistant that copies the id
        # into Kotlin writes code that does not compile (the 2026-12-11 comparison).
        self._own: dict[str, dict[str, str]] = {lang: {} for lang in LANG_NAME if lang != "ts"}
        # Every name that should find an entry: those, a member under its type's own
        # name (BGGeo.ready), and both again without the enclosing type.
        self._also: dict[str, dict[str, set[str]]] = {lang: {} for lang in self._own}
        for lang, own in self._own.items():
            short: dict[str, str] = {}      # the name as the signature gives it
            for api_id, entry in self.entries.items():
                if entry["kind"] in _TYPES:
                    found = _TYPE_NAME.search(entry.get("signatures", {}).get(lang, "").split("\n", 1)[0])
                    if found:
                        short[api_id] = found.group(1)
                        # (WO-230) A signature never shows what its type is declared inside:
                        # Swift's LogLevel is BGGeo.LogLevel, and a bare `LogLevel` does not
                        # compile. The snapshot says where each type is.
                        inside = entry.get("enclosing", {}).get(lang)
                        own[api_id] = f"{inside}.{short[api_id]}" if inside else short[api_id]
            for api_id, entry in self.entries.items():
                parent, _, member = api_id.rpartition(".")
                if entry["kind"] == "enum_member":
                    found = _MEMBER_NAME[lang].search(entry.get("signatures", {}).get(lang, ""))
                    if found:
                        short[api_id] = f"{short.get(parent, parent)}.{found.group(1)}"
                        own[api_id] = f"{own.get(parent, parent)}.{found.group(1)}"
                names = {name for table in (own, short) for name in
                         (table.get(api_id, api_id), f"{table.get(parent, parent)}.{member}" if parent else api_id)}
                if names - {api_id}:
                    self._also[lang][api_id] = names - {api_id}

    @classmethod
    def load(cls, path: Path) -> "Docs":
        return cls(json.loads(path.read_text(encoding="utf-8")))

    # ── lookup ───────────────────────────────────────────────────────────────

    def name_in(self, api_id: str, lang: str | None) -> str | None:
        """What `lang` calls this type or enum member, where that is not the docs id:
        the whole name, with the types it is declared inside."""
        own = self._own.get(lang, {}).get(api_id)
        return own if own != api_id else None

    def _names(self, api_id: str, lang: str | None) -> set[str]:
        """The docs id and what the caller's language calls it; every language's
        names when the caller's is not known."""
        langs = [lang] if lang in self._also else list(self._also)
        return {api_id}.union(*(self._also[each].get(api_id, ()) for each in langs))

    def resolve(self, api_id: str, lang: str | None = None) -> str | None:
        """The canonical id for what the caller typed, if it names one entry: a docs
        id, or the name a language gives it (`BGGeo`, `LogLevel.VERBOSE`). The caller's
        own language is asked first, and a name spelled as typed before one that
        differs in case: `LocationEvent.Coords` is a type and `LocationEvent.coords` a
        property (WO-230)."""
        if api_id in self.entries:
            return api_id
        typed = api_id.strip()
        wanted = typed.lower()
        own = [lang] if lang in self._also else []

        def named(scope: str | None, as_typed: bool) -> list[str]:
            return [i for i in self.entries
                    if any(name == typed if as_typed else name.lower() == wanted for name in self._names(i, scope))]
        for match in (*(named(each, True) for each in own),
                      [i for i in self.entries if i.lower() == wanted],
                      [i for i in self.entries if i.lower().rsplit(".", 1)[-1] == wanted],
                      *(named(each, False) for each in own),
                      named(None, True), named(None, False)):
            if len(match) == 1:
                return match[0]
        return None

    def search(self, query: str, limit: int = 8, lang: str | None = None) -> list[str]:
        """Entry ids, best match first. Names outrank prose, and an entry answers to
        its name in the caller's language as well as to its docs id."""
        # A pasted call, `stop()` or `onLocation(cb)`, is a search for the name.
        query = re.sub(r"\(.*?\)", " ", query).strip(" ;")
        q = query.lower()
        terms = set(_words(query)) - _STOP
        scored = []
        for api_id, entry in self.entries.items():
            best = 0
            for name in self._names(api_id, lang):
                name_l, name_words = name.lower(), set(_words(name))
                # 110: as typed. `LocationEvent.Coords` and `LocationEvent.coords` are two entries.
                score = (110 if query == name else 100 if q == name_l else
                         80 if q == name_l.rsplit(".", 1)[-1] else 40 if len(q) >= 3 and q in name_l else 0)
                for term in terms:
                    score += 10 if term in name_words else 5 if len(term) >= 4 and term in name_l else 0
                best = max(best, score)
            description = entry.get("description", "").lower()
            score = best + sum(term in description for term in terms)
            if score:
                scored.append((-score, api_id))
        return [api_id for _, api_id in sorted(scored)[:limit]]

    # ── rendering ────────────────────────────────────────────────────────────

    def _links(self, text: str, api_id: str) -> str:
        """{@link X} -> `X`, widened to a full id so the reader can pass it straight
        back to get_api. A link that names no API entry (`{@link HTTP Guide}`) becomes
        plain words: in backticks it would read as an id."""
        parent = api_id.rsplit(".", 1)[0]

        def render(match: re.Match) -> str:
            target, piped, rest = match.group(1).strip("`"), match.group(2), match.group(3).strip()
            unique = self._by_member.get(target, [])
            full = (f"{parent}.{target}" if f"{parent}.{target}" in self.entries else
                    target if target in self.entries else
                    unique[0] if len(unique) == 1 else None)
            if full:
                return f"{rest} (`{full}`)" if rest else f"`{full}`"
            if piped:
                return rest
            return f"{target} {rest}" if rest else f"`{target}`"
        return _LINK.sub(render, text)

    def _own_names(self, text: str, lang: str | None) -> str:
        """An enum member named in running text, as the reader's language writes it.
        Only an exact id in backticks is changed, and only outside code blocks, which
        are in one language already. get_api takes either form back."""
        own = self._own.get(lang)
        if not own:
            return text

        def swap(match: re.Match) -> str:
            api_id = match.group(1)
            if api_id in own and self.entries[api_id]["kind"] == "enum_member":
                return f"`{own[api_id]}`"
            return match.group(0)
        out, fenced = [], False
        for line in text.split("\n"):
            if line.lstrip().startswith("```"):
                fenced = not fenced
                out.append(line)
            else:
                out.append(line if fenced else _INLINE_ID.sub(swap, line))
        return "\n".join(out)

    def summary(self, api_id: str, lang: str | None = None) -> str:
        description = self.entries[api_id].get("description", "")
        first = _EXAMPLE.sub("", description).strip().split("\n\n", 1)[0]
        line = " ".join(self._own_names(self._links(first, api_id), lang).split())
        return line if len(line) <= 160 else line[:157].rstrip() + "..."

    def has_signature(self, api_id: str, platform: str) -> bool:
        return LANG[platform] in self.entries[api_id].get("signatures", {})

    def _code(self, by_lang: dict, lang: str, what: str) -> str:
        """A fenced block in `lang`, or in another language, labelled as such.
        The label matters: an unlabelled TypeScript block handed to a Kotlin
        developer is the wrong-language answer this server exists to prevent."""
        if lang in by_lang:
            return f"```{lang}\n{by_lang[lang].rstrip()}\n```"
        other = next((code for code in LANG_NAME if code in by_lang), None)
        if other is None:
            return ""
        return (f"No {LANG_NAME[lang]} {what} is documented. {LANG_NAME[other]}, for reference:\n"
                f"```{other}\n{by_lang[other].rstrip()}\n```")

    def _example(self, example: dict, lang: str, api_id: str) -> str:
        """An example's code under its title. The title is the only thing that tells
        a `Legacy flat Config` example apart from the current ones."""
        code = self._code(example.get("code") or {}, lang, "example")
        title = self._links((example.get("title") or "").strip(), api_id)   # titles carry links too
        return f"**{title}**\n{code}" if code and title and not _GENERIC_TITLE.fullmatch(title) else code

    @staticmethod
    def _label_fences(text: str, lang: str) -> str:
        """Code written straight into a description is in one language for every
        reader. Say so where it is not the reader's."""
        def label(match: re.Match) -> str:
            written = _FENCE_LANG.get(match.group(2).lower())
            if written is None or written == lang:
                return match.group(0)
            return (f"{match.group(1)}{LANG_NAME[written]}, for reference (this passage has no "
                    f"{LANG_NAME[lang]} version):\n{match.group(0)}")
        return _FENCE.sub(label, text)

    def render(self, api_id: str, platform: str) -> str:
        entry, lang = self.entries[api_id], LANG[platform]
        out = [f"# {api_id} ({entry['kind']})",
               f"{LANG_NAME[lang]} · {PACKAGE[platform]} {self.meta['versions'][platform]}"]
        own = self.name_in(api_id, lang)
        if own:
            out.append(f"{LANG_NAME[lang]} name: `{own}`")
        out.append("")
        signature = self._code(entry.get("signatures", {}), lang, "signature")
        if signature:
            out += [signature, ""]
        if lang == "ts" and "ts_type" in entry:
            optional = ", optional" if entry.get("optional") else ""
            out += [f"Type: `{entry['ts_type']}`{optional}", ""]

        examples = dict(entry.get("examples", {}))

        def example(match: re.Match) -> str:
            found = examples.pop(match.group(1), None)
            return self._example(found, lang, api_id) if found else ""
        description = self._label_fences(
            self._own_names(self._links(entry.get("description", ""), api_id), lang), lang)
        out.append(_EXAMPLE.sub(example, description).strip())
        for extra in examples.values():     # examples the description never placed
            block = self._example(extra, lang, api_id)
            if block:
                out += ["", block]

        if api_id in START_ON and platform in self.start:
            out += ["", "## Setup guide example", "",
                    "From this SDK's setup guide. It shows the imports and the one-time setup "
                    "that the API entries take for granted.", "", self.start[platform]]

        if entry["kind"] in _TYPES:
            prefix = api_id + "."
            members = [i for i in self.entries
                       if i.startswith(prefix) and "." not in i[len(prefix):]]
            if members:
                out += ["", "## Members", ""]
                for member in sorted(members):
                    kind, shown = self.entries[member]["kind"], member
                    if kind == "enum_member" and lang != "ts":
                        if member in self._own[lang]:
                            shown = self._own[lang][member]
                        else:       # the id is TypeScript's spelling: say that it is all there is
                            kind += f", no {LANG_NAME[lang]} name documented"
                    out.append(f"- `{shown}` ({kind})")
        # (WO-229) A TypeScript example is written once for three plugins and says
        # {{pluginName}} where it imports one. A TypeScript developer gets their own
        # package. Anyone else is reading it "for reference", and a TypeScript import has
        # to name some package: the React Native one.
        package = PACKAGE[platform if lang == "ts" else "react-native"]
        return ("\n".join(out).rstrip() + "\n").replace("{{pluginName}}", package)
