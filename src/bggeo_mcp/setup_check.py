"""check_setup: curated setup rules over a developer's project (WO-227).

Read-only: it opens manifests and reports. It never edits, and it never inspects
or returns a licence key (an Info.plist that holds one is parsed, the key is not
looked at).

Every rule restates a requirement the published setup guides make. Each rule names
the section of the guide that says so, and a finding cites that guide by URL; a rule
with no such source does not belong here (WO-227, "Not an acceptable shortcut").

The report names what passed and what could not be checked as well as what
failed: a silent skip reads as a pass. When a rule cannot tell, it says "not
checked"; it does not guess.

A tool's result leaves the machine, so nothing read from the project is copied
into the report except version numbers, file names and the names of missing
keys. Parser error text and dependency specs are never echoed: both can quote
the file (a git URL with a token in it, for one).
"""
from __future__ import annotations

import json
import plistlib
import re
import xml.etree.ElementTree as ET
from pathlib import Path

PLUGINS = {"react-native": "react-native-background-geolocation",
           "capacitor": "@transistorsoft/capacitor-background-geolocation",
           "cordova": "cordova-background-geolocation-lt"}
DOCS = "https://docs.transistorsoft.com/{}/setup/"
IOS_MIN = (15, 0)
PLIST_RULES = ("ios-background-location", "ios-background-fetch",
               "ios-bgtask-identifier", "ios-usage-descriptions")
USAGE_KEYS = ("NSLocationAlwaysAndWhenInUseUsageDescription",
              "NSLocationWhenInUseUsageDescription", "NSMotionUsageDescription")

# A dependency spec that is only a version or a range. Anything else (a URL, a git
# remote, a path, an alias) may carry a credential or a private host name. (WO-229) A
# grammar, not a set of characters: letters and spaces alone make a sentence, and a
# sentence in a manifest would be printed to the assistant as if this tool had said it.
_ONE_VERSION = (r"(?:[\^~]|[<>]=?|=)?v?(?:\d+|[xX*])(?:\.(?:\d+|[xX*]))*"
                r"(?:-[0-9A-Za-z.\-]{1,32})?(?:\+[0-9A-Za-z.\-]{1,32})?")
_SPEC_PART = rf"(?:{_ONE_VERSION}|\|\||-|[<>]=?|=|any|latest)"
_PLAIN_SPEC = re.compile(rf"{_SPEC_PART}(?:\s+{_SPEC_PART})*")
# Info.plist keys that mark a bundle other than the app: an app extension, an App
# Clip, a watch app. Their plists sit beside the app's and need none of its keys.
NOT_THE_APP = ("NSExtension", "NSAppClip", "WKWatchKitApp", "WKApplication")
DYNAMIC_CONFIGS = ("app.config.js", "app.config.ts", "app.config.mjs", "app.config.cjs")

# rule id -> (severity, the part of the published setup guide that says it, the guide if
# it is not the project's own). A finding cites the guide by URL (WO-229): what a tool
# returns is read by a developer who has the docs site and nothing else of ours.
RULES = {
    "sdk-version": ("warning", None, None),     # not a setup rule: these docs describe one version
    "expo-config-plugin": ("error", "Expo", None),
    "ios-background-location": ("error", "iOS, Background Modes", None),
    "ios-background-fetch": ("warning", "iOS, Background Modes", None),
    "ios-bgtask-identifier": ("warning", "iOS, Info.plist", None),
    "ios-usage-descriptions": ("error", "iOS, location usage descriptions", None),
    # Only the Cordova guide states the minimum in so many words; it holds for every SDK.
    "ios-deployment-target": ("error", "config.xml — iOS 15", "cordova"),
    "cordova-minify-keep-rules": ("error", "Minifying", "cordova"),
    "android-shrink-resources-false": ("info", "Android, resource shrinking", None),
}


def _cite(rule: str, platform: str) -> str:
    """Where a developer can read the requirement a finding rests on."""
    _, section, guide = RULES[rule]
    if section is None:
        return "the docs this server serves describe one SDK version"
    if guide and guide != platform:
        return f'stated in the {guide.capitalize()} setup guide, "{section}": {DOCS.format(guide)}'
    return f'setup guide, "{section}": {DOCS.format(platform)}'


def _version(text: str) -> tuple[int, ...] | None:
    match = re.search(r"\d+(?:\.\d+)*", text or "")
    return tuple(int(n) for n in match.group().split(".")) if match else None


def _ios15(text: str | None) -> bool:
    version = _version(text or "")
    return version is not None and version + (0,) >= IOS_MIN


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _spec(raw: object) -> tuple[str | None, tuple[int, ...] | None]:
    """(text that may be shown, version to compare) for a dependency spec.
    Both are None for anything but a plain version or range."""
    text = str(raw or "").strip().strip("\"'").strip()
    if text and _PLAIN_SPEC.fullmatch(text):
        return text, _version(text)
    return None, None


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _uncommented(text: str, marker: str) -> str:
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith(marker))


def _json(path: Path) -> dict:
    """A JSON object, or a ValueError that names the file and nothing else."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError(f"could not parse {path.name}") from None
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} is not a JSON object")
    return data


def _dict(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _xml(path: Path) -> ET.Element | None:
    try:
        return ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return None


class Report:
    def __init__(self, project: Path):
        self.project = project
        self.findings: list[tuple[str, str, str]] = []   # (rule, file, message)
        self.passed: list[str] = []
        self.unchecked: list[tuple[str, str]] = []       # (rule, why)

    def rel(self, path: Path) -> str:
        return str(path.relative_to(self.project)) if path.is_relative_to(self.project) else path.name

    def check(self, rule: str, ok: bool, path: Path, message: str) -> None:
        if ok:
            if rule not in self.passed:
                self.passed.append(rule)
        else:
            self.findings.append((rule, self.rel(path), message))

    def skip(self, rule: str, why: str) -> None:
        self.unchecked.append((rule, why))


def _expo(project: Path) -> tuple[dict | None, bool]:
    """(app.json's `expo` object if it has one, whether an app.config.* exists).
    app.config.* is code: it is never evaluated, so what it adds is unknown."""
    dynamic = any((project / name).is_file() for name in DYNAMIC_CONFIGS)
    app_json = project / "app.json"
    try:
        expo = _json(app_json).get("expo") if app_json.is_file() else None
    except ValueError:
        expo = None
    return (expo if isinstance(expo, dict) else None), dynamic


def _native(project: Path) -> bool:
    return (project / "ios").is_dir() or (project / "android").is_dir()


def _detect(project: Path) -> tuple[str, str, str | None, tuple[int, ...] | None] | None:
    """(layout, platform, version text that may be shown, version to compare).
    Layout is where the native files live; platform is which plugin's versions
    apply. They differ for the Cordova plugin inside a Capacitor app."""
    package_json = project / "package.json"
    if package_json.is_file():
        package = _json(package_json)
        deps = {**_dict(package.get("devDependencies")), **_dict(package.get("dependencies"))}
        for platform, name in PLUGINS.items():
            if name not in deps:
                continue
            raw = deps[name]
            installed = project / "node_modules" / name / "package.json"
            if installed.is_file():
                try:
                    raw = _json(installed).get("version") or raw
                except ValueError:
                    pass
            # `expo` among the dependencies is not enough: a bare React Native app
            # can use Expo modules. It is an Expo app if it has an Expo config, or
            # no native folders of its own.
            expo, dynamic = _expo(project)
            is_expo = "expo" in deps and (expo is not None or dynamic or not _native(project))
            layout = "capacitor" if "@capacitor/core" in deps else "expo" if is_expo else platform
            return (layout, platform, *_spec(raw))
    pubspec = project / "pubspec.yaml"
    if pubspec.is_file():
        declared = re.search(r"^\s+flutter_background_geolocation:[ \t]*(.*)$", _text(pubspec), re.MULTILINE)
        if declared:
            lock = project / "pubspec.lock"
            locked = re.search(r"^  flutter_background_geolocation:\n(?:    .*\n)*?    version: \"([^\"]+)\"",
                               _text(lock), re.MULTILINE) if lock.is_file() else None
            raw = locked.group(1) if locked else declared.group(1).split("#")[0]
            return ("flutter", "flutter", *_spec(raw))
    return None


# ── iOS ──────────────────────────────────────────────────────────────────────

def _check_plist(report: Report, info: dict, path: Path, *, background_modes: bool = True,
                 note: str = "") -> None:
    def listed(key: str) -> list:
        return info.get(key) if isinstance(info.get(key), list) else []
    if background_modes:
        modes = listed("UIBackgroundModes")
        report.check("ios-background-location", "location" in modes, path,
                     "UIBackgroundModes has no `location` (Background Modes → Location updates), "
                     "which background tracking requires. Leave it out only if you rely on "
                     "`useSignificantChangesOnly`." + note)
        report.check("ios-background-fetch", "fetch" in modes, path,
                     "UIBackgroundModes has no `fetch` (Background fetch)." + note)
        report.check("ios-bgtask-identifier",
                     "com.transistorsoft.fetch" in listed("BGTaskSchedulerPermittedIdentifiers"),
                     path, "BGTaskSchedulerPermittedIdentifiers has no `com.transistorsoft.fetch`." + note)
    missing = [key for key in USAGE_KEYS if not str(info.get(key) or "").strip()]
    report.check("ios-usage-descriptions", not missing, path,
                 "Missing usage description(s): " + ", ".join(missing) + ". iOS shows these on "
                 "the permission dialogs; without one it does not show the request." + note)


def _check_deployment_target(report: Report, ios_dir: Path) -> None:
    rule, seen = "ios-deployment-target", False
    podfile = ios_dir / "Podfile"
    if podfile.is_file():
        literal = re.search(r"^\s*platform\s+:ios\s*,\s*['\"]([\d.]+)['\"]", _text(podfile), re.MULTILINE)
        if literal:
            seen = True
            report.check(rule, _ios15(literal.group(1)), podfile,
                         f"`platform :ios, '{literal.group(1)}'` is below 15.0. The SDK requires "
                         "iOS 15, and CocoaPods refuses it (\"required a higher minimum "
                         "deployment target\").")
    for project_file in sorted(ios_dir.glob("*.xcodeproj/project.pbxproj")):
        values = sorted(set(re.findall(r"IPHONEOS_DEPLOYMENT_TARGET = ([\d.]+);", _text(project_file))),
                        key=_version)
        if not values:
            continue
        seen = True
        low = [value for value in values if not _ios15(value)]
        if low and len(low) < len(values):
            # A low value may be a project default the app target overrides, or a
            # target the build does not use. Which one owns it is not worked out here.
            report.skip(rule, f"{report.rel(project_file)} sets several deployment targets "
                              f"({', '.join(values)}): make sure the app target's is 15.0 or later")
        else:
            report.check(rule, not low, project_file,
                         f"IPHONEOS_DEPLOYMENT_TARGET is {', '.join(values)}. The SDK requires "
                         "iOS 15.0 or later.")
    if not seen:
        report.skip(rule, f"no literal deployment target found under {report.rel(ios_dir)}/")


def _check_ios(report: Report, layout: str) -> None:
    project = report.project
    if layout == "cordova":
        _check_cordova_ios(report)
        return
    ios_dir = project / ("ios/App" if layout == "capacitor" else "ios")
    if not ios_dir.is_dir():
        if layout == "expo":
            _check_expo_info_plist(report)
        else:
            for rule in (*PLIST_RULES, "ios-deployment-target"):
                report.skip(rule, "no ios/ directory in this project")
        return
    apps, set_aside = [], []
    for plist in sorted(ios_dir.glob("*/Info.plist")):
        folder = plist.parent
        if folder.name == "Pods" or folder.name.endswith("Tests") or folder.suffix:
            continue                        # App.xcarchive/Info.plist is a build product
        try:
            info = plistlib.loads(plist.read_bytes())
        except Exception:                   # plistlib raises several unrelated types,
            info = None                     # and their text can quote the file
        if not isinstance(info, dict):
            set_aside.append(f"{report.rel(plist)} (could not be parsed)")
        elif any(key in info for key in NOT_THE_APP):
            set_aside.append(f"{report.rel(plist)} (an extension, App Clip or watch target)")
        else:
            apps.append((plist, info))
    if not apps:
        why = f"no app Info.plist found under {report.rel(ios_dir)}/"
        for rule in PLIST_RULES:
            report.skip(rule, why + ("; set aside: " + ", ".join(set_aside) if set_aside else ""))
    for plist, info in apps:
        _check_plist(report, info, plist)
    _check_deployment_target(report, ios_dir)


def _check_expo_info_plist(report: Report) -> None:
    """A managed Expo app has no ios/ until prebuild: its Info.plist is app.json."""
    expo, dynamic = _expo(report.project)
    if dynamic or expo is None:
        why = ("app.config.* is code and is not evaluated" if dynamic else
               "no ios/ directory and no `expo` object in app.json")
        for rule in (*PLIST_RULES, "ios-deployment-target"):
            report.skip(rule, why)
        return
    _check_plist(report, _dict(_dict(expo.get("ios")).get("infoPlist")), report.project / "app.json",
                 note=" This reads app.json only: another config plugin may add it at prebuild.")
    report.skip("ios-deployment-target", "managed Expo app: set by Expo at prebuild")


def _check_cordova_ios(report: Report) -> None:
    """Cordova writes Info.plist from config.xml, so config.xml is the file to read."""
    config = report.project / "config.xml"
    report.skip("ios-background-location",
                "added by the Cordova plugin (its BACKGROUND_MODE_LOCATION variable)")
    for rule in ("ios-background-fetch", "ios-bgtask-identifier"):
        report.skip(rule, "not part of the Cordova setup guide")
    root = _xml(config) if config.is_file() else None
    if root is None:
        why = "could not parse config.xml" if config.is_file() else "no config.xml"
        report.skip("ios-usage-descriptions", why)
        report.skip("ios-deployment-target", why)
        return
    described = {el.get("parent") or el.get("target"): "".join(el.itertext()).strip()
                 for el in root.iter() if _local(el.tag) in ("config-file", "edit-config")}
    _check_plist(report, described, config, background_modes=False)
    target = next((el.get("value") for el in root.iter()
                   if _local(el.tag) == "preference" and el.get("name") == "deployment-target"), None)
    stated = ("No `deployment-target` preference: cordova-ios defaults to an older one." if target is None
              else f"`deployment-target` is {target}." if re.fullmatch(r"[\d.]+", target)
              else "`deployment-target` is not a version number.")
    report.check("ios-deployment-target", _ios15(target), config,
                 stated + " The SDK requires iOS 15, and CocoaPods refuses it otherwise. After "
                          "changing it, remove and re-add the ios platform.")


# ── Android ──────────────────────────────────────────────────────────────────

def _release_blocks(text: str) -> list[str]:
    """The body of every `release { ... }` block, Groovy or Kotlin DSL."""
    bodies = []
    for match in re.finditer(r'(?:\brelease|(?:getByName|named)\("release"\))\s*\{', text):
        depth, end = 1, match.end()
        while end < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[end], 0)
            end += 1
        bodies.append(text[match.end():end - 1])
    return bodies


def _check_android(report: Report, layout: str) -> None:
    project = report.project
    if layout == "cordova":
        _check_cordova_minify(report)
        report.skip("android-shrink-resources-false", "Cordova: covered by cordova-minify-keep-rules")
        return
    report.skip("cordova-minify-keep-rules", "not a Cordova project")
    gradle = next((p for p in (project / "android/app/build.gradle.kts",
                               project / "android/app/build.gradle") if p.is_file()), None)
    if gradle is None:
        report.skip("android-shrink-resources-false", "no android/app/build.gradle(.kts)")
        return
    # Release builds only: switching shrinking off for debug is ordinary.
    off = any(re.search(r"\b(?:isShrinkResources|shrinkResources)\b\s*=?\s*false", body)
              for body in _release_blocks(_uncommented(_text(gradle), "//")))
    report.check("android-shrink-resources-false", not off, gradle,
                 "Resource shrinking is switched off for release builds. The SDK does not need "
                 "that: the current version keeps every resource it uses. If you turn shrinking "
                 "on, the notification resources you name only in your config "
                 "(`app.notification.smallIcon`, `largeIcon`, `layout`) need a keep file of your "
                 "own, or the shrinker removes them.")


def _check_cordova_minify(report: Report) -> None:
    rule, project = "cordova-minify-keep-rules", report.project
    config = project / "config.xml"
    root = _xml(config) if config.is_file() else None
    if root is None:
        report.skip(rule, "could not parse config.xml" if config.is_file() else "no config.xml")
        return
    copied = {el.get("target"): el.get("src") for el in root.iter()
              if _local(el.tag) == "resource-file" and el.get("target") and el.get("src")}

    def files(targets: tuple[str, ...]) -> tuple[list[Path], bool]:
        """The project's files for these Gradle-side targets, and whether config.xml
        points one of them outside the project (such a file is not read)."""
        found, outside = [], False
        for target in targets:
            if target in copied:
                source = (project / copied[target]).resolve()
                if not source.is_relative_to(project):
                    outside = True
                elif source.is_file():
                    found.append(source)
            generated = project / "platforms/android" / target
            if generated.is_file():
                found.append(generated)
        return found, outside

    # Cordova applies both app/build-extras.gradle and build-extras.gradle.
    extras, outside = files(("app/build-extras.gradle", "build-extras.gradle"))
    minifying = [path for path in extras
                 if re.search(r"\bminifyEnabled\b\s*=?\s*true", _uncommented(_text(path), "//"))]
    if not minifying:
        if outside:
            report.skip(rule, "config.xml copies a build-extras.gradle from outside the project, "
                              "which is not read")
        elif not extras:
            report.skip(rule, "no build-extras.gradle found; a Cordova release build does not "
                              "minify unless one turns it on")
        else:
            report.check(rule, True, extras[0], "")     # read, and it does not minify
        return
    rule_files, outside = files(("app/proguard-rules.pro",))
    kept = "\n".join(_uncommented(_text(path), "#") for path in rule_files)
    ok = "org.apache.cordova.**" in kept and "extends org.apache.cordova.CordovaPlugin" in kept
    if not ok and outside:
        report.skip(rule, "config.xml copies its proguard rules from outside the project, "
                          "which are not read")
        return
    report.check(rule, ok, minifying[0],
                 "The release build minifies without Cordova's keep rules, so R8 removes every "
                 "plugin, this one included. Add `-keep class org.apache.cordova.** { *; }` and "
                 "`-keep public class * extends org.apache.cordova.CordovaPlugin` to the "
                 "proguard-rules.pro that config.xml copies to app/proguard-rules.pro.")


# ── entry point ──────────────────────────────────────────────────────────────

def _check_expo_plugin(report: Report) -> None:
    rule, project = "expo-config-plugin", report.project
    expo, dynamic = _expo(project)
    if dynamic:
        report.skip(rule, "app.config.* is code and is not evaluated")
    elif _native(project):
        report.skip(rule, "ios/ or android/ exists, so this matters only if `expo prebuild` "
                          "regenerates them; the native files are checked directly")
    elif expo is None:
        report.skip(rule, "no `expo` object in app.json")
    else:
        plugins = expo.get("plugins") if isinstance(expo.get("plugins"), list) else []
        names = [p if isinstance(p, str) else p[0] for p in plugins
                 if isinstance(p, str) or (isinstance(p, list) and p)]
        report.check(rule, PLUGINS["react-native"] in names, project / "app.json",
                     "`react-native-background-geolocation` is not in `expo.plugins`, so "
                     "`expo prebuild` applies none of the SDK's native configuration.")


def run(project_dir: str, docs_versions: dict[str, str]) -> str:
    project = Path(project_dir).expanduser().resolve()
    if not project.is_dir():
        raise ValueError(f"not a directory: {project_dir}")
    detected = _detect(project)
    if detected is None:
        return ("No Background Geolocation plugin found in package.json or pubspec.yaml under "
                f"{project}. Pass the app's root folder. Native Kotlin and Swift projects are "
                "not covered by this check yet.\n")
    layout, platform, shown, version = detected
    report = Report(project)

    documented = docs_versions[platform]
    if version is None:
        report.skip("sdk-version", f"no version number in `{shown}`" if shown else
                    "the dependency is not a plain version or range, so there is nothing to compare")
    else:
        report.check("sdk-version", version[0] == _version(documented)[0],
                     project / ("pubspec.yaml" if platform == "flutter" else "package.json"),
                     f"This project has {shown}; the docs this server serves describe "
                     f"{documented}. Across a major version, option names and config shape differ.")

    if layout == "expo":
        _check_expo_plugin(report)
    else:
        report.skip("expo-config-plugin", "not an Expo project")

    _check_ios(report, layout)
    _check_android(report, layout)

    package = PLUGINS.get(platform, "flutter_background_geolocation")
    out = [f"Project: {layout} · {package} {shown or '(version not shown: not a plain version or range)'}",
           f"Setup guide: {DOCS.format(platform)}", ""]
    if report.findings:
        out.append(f"## Findings ({len(report.findings)})")
        for rule, file, message in report.findings:
            out += ["", f"- [{RULES[rule][0]}] {rule} · {file}", f"  {message}", f"  ({_cite(rule, platform)})"]
    else:
        out.append("## No problems found by the rules below")
    # A rule that failed anywhere, or could not be checked somewhere, has not passed.
    not_passed = {rule for rule, _, _ in report.findings} | {rule for rule, _ in report.unchecked}
    out += ["", "## Passed", ", ".join(r for r in report.passed if r not in not_passed) or "none"]
    if report.unchecked:
        out += ["", "## Not checked"]
        out += [f"- {rule}: {why}" for rule, why in report.unchecked]
    out += ["", "This check covers only the rules listed. It does not look at licence keys, "
                "permissions requested at run time, or your tracking config."]
    return "\n".join(out) + "\n"
