#!/usr/bin/env python3
"""Fork: differentiates the app completely as KhanFliX at build time.

Run by the release workflow on the patched source tree, after the patches are applied:

    python3 ../fork/branding/rebrand.py ios|tvos <source root>

Doing this at build time instead of in a patch means no upstream file carries a rename, so the
rename never clashes with upstream changes, and new upstream text is renamed automatically.

What changes: the app name, artwork, splash/launch colors, accent colors, About/Licenses copy,
and all user-facing "Nuvio" / "NuvioTV" / "Nuvio Enhanced" references across string resources,
translation catalogs, Swift/Kotlin UI literals, and device/integration labels.
What stays: bundle IDs (for in-place sideload updates), internal storage keys, notification
names, log tags, and backend API URLs (api.nuvio.tv, nuvio.tv) so account/sync stay compatible.
"""
import json
import re
import shutil
import sys
from pathlib import Path

ASSETS = Path(__file__).resolve().parent / "assets"

NEW = "KhanFliX"

# Case-sensitive whole-word match on "Nuvio" and "NuvioTV", leaving lowercase URLs/domains
# (nuvio.tv, api.nuvio.tv, nuvioapp.space) and compound identifiers (NuvioMobile, NuvioTVOS) intact.
WORD = re.compile(r"\bNuvio\b(?![-\w])")
TV_WORD = re.compile(r"\bNuvioTV\b(?![-\w])")
AIO_PLUGINS_CARD = '"Nuvio plugins"'
AIO_PLUGINS_SENTINEL = "\x00AIO_NUVIO_PLUGINS\x00"

changed = {}


def rename(text: str, key: str = "") -> str:
    if key == "theme_white":
        return NEW
    if key == "library_source_nuvio":
        return "KHANFLIX"
    if key == "app_name":
        return NEW
    # Preserve the literal card name inside AIOStreams' own external web configuration UI.
    has_aio_card = AIO_PLUGINS_CARD in text
    if has_aio_card:
        text = text.replace(AIO_PLUGINS_CARD, AIO_PLUGINS_SENTINEL)
    text = text.replace("Nuvio Enhanced", NEW)
    text = text.replace("Nuvio Mobile", NEW)
    text = text.replace("Nuvio TV", NEW)
    text = WORD.sub(NEW, text)
    text = TV_WORD.sub(NEW, text)
    if has_aio_card:
        text = text.replace(AIO_PLUGINS_SENTINEL, AIO_PLUGINS_CARD)
    return text


def note(path: Path, count: int):
    if count:
        changed[str(path)] = changed.get(str(path), 0) + count


def must_replace(path: Path, old: str, new: str):
    s = path.read_text(encoding="utf-8")
    if old not in s:
        if new in s:
            return
        sys.exit(f"::error::rebrand: '{old}' not found in {path}; upstream moved the app name.")
    path.write_text(s.replace(old, new), encoding="utf-8")
    note(path, 1)


def replace_if_present(path: Path, old: str, new: str) -> bool:
    if not path.is_file():
        return False
    s = path.read_text(encoding="utf-8")
    if old not in s or new in s:
        return False
    path.write_text(s.replace(old, new, 1), encoding="utf-8")
    note(path, 1)
    return True


def replace_all_if_present(path: Path, replacements: list[tuple[str, str]]) -> bool:
    if not path.is_file():
        return False
    s = path.read_text(encoding="utf-8")
    s2 = s
    for old, new in replacements:
        if old in s2:
            s2 = s2.replace(old, new)
    if s2 == s:
        return False
    path.write_text(s2, encoding="utf-8")
    note(path, 1)
    return True


def write_colorset_if_changed(path: Path, red: str, green: str, blue: str):
    desired = json.dumps(
        {
            "colors": [
                {
                    "color": {
                        "color-space": "srgb",
                        "components": {
                            "alpha": "1.000",
                            "blue": blue,
                            "green": green,
                            "red": red,
                        },
                    },
                    "idiom": "universal",
                }
            ],
            "info": {"author": "xcode", "version": 1},
        },
        indent=2,
    ) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file() or path.read_text(encoding="utf-8") != desired:
        path.write_text(desired, encoding="utf-8")
        note(path, 1)


def rebrand_strings_xml(path: Path):
    s = path.read_text(encoding="utf-8")
    count = 0

    def repl(m):
        nonlocal count
        key, body = m.group(2), m.group(3)
        new_body = rename(body, key)
        if new_body != body:
            count += 1
        return m.group(1) + new_body + m.group(4)

    s2 = re.sub(r'(<(?:string|item)\b[^>]*?name="([^"]+)"[^>]*>)(.*?)(</(?:string|item)>)', repl, s, flags=re.S)
    if s2 != s:
        path.write_text(s2, encoding="utf-8")
    note(path, count)


def rebrand_plist_usage(path: Path):
    s = path.read_text(encoding="utf-8")
    count = 0

    def repl(m):
        nonlocal count
        new = rename(m.group(2))
        count += new != m.group(2)
        return m.group(1) + new + m.group(3)

    s2 = re.sub(r"(<key>NS\w+UsageDescription</key>\s*<string>)(.*?)(</string>)", repl, s, flags=re.S)
    if s2 != s:
        path.write_text(s2, encoding="utf-8")
    note(path, count)


def rebrand_catalog_json(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    count = 0
    for _, table in data.items():
        if not isinstance(table, dict):
            continue
        for key, value in table.items():
            if isinstance(value, str):
                new = rename(value, key)
                if new != value:
                    table[key] = new
                    count += 1
    if count:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    note(path, count)


# Visible Swift string literals (Text, alerts, labels, buttons, L10n fallbacks, descriptions, etc.).
SWIFT_VISIBLE = re.compile(
    r'((?:\bText\(\s*|\.alert\(\s*|\bLabel\(\s*|\bButton\(\s*|\.navigationTitle\(\s*|'
    r'\btitle:\s*|\bsubtitle:\s*|\bmessage:\s*|\bdetail:\s*|\bfooter:\s*|\bbody:\s*|'
    r'\bfallback:\s*|\bnotice\s*=\s*|\bupdateStatus\s*=\s*|\.unavailable\(\s*|'
    r'\bprofileName\s*=\s*|settingsProfileName\s*=\s*|case\s+\.?(?:nuvioSync|nuvioLibrary|local)\s*:\s*return\s+|'
    r'ServerDiscoveryError\.\w+\(\s*|Self\.note\(\s*)")((?:[^"\\\n]|\\.)*)(")'
)
SWIFT_MULTILINE_L10N = re.compile(
    r'(L10n\.(?:string|format)\(\s*"([^"]+)"\s*,\s*(?:[^)]*?\n\s*)?fallback:\s*")((?:[^"\\]|\\.)*)(")',
    re.S,
)


def rebrand_swift(path: Path):
    s = path.read_text(encoding="utf-8")
    if "Nuvio" not in s:
        return
    count = 0

    def ml_repl(m):
        nonlocal count
        key, body = m.group(2), m.group(3)
        new = rename(body, key)
        if new != body:
            count += 1
        return m.group(1) + new + m.group(4)

    s = SWIFT_MULTILINE_L10N.sub(ml_repl, s)
    out = []
    for line in s.split("\n"):
        stripped = line.lstrip()
        if stripped.startswith("//") or stripped.startswith("print(") or "Logger" in line or ".log(" in line:
            out.append(line)
            continue

        def repl(m):
            nonlocal count
            prefix = line[: m.start()]
            key = re.search(r'L10n\.(?:string|format)\(\s*"([^"]+)"', prefix)
            new = rename(m.group(2), key.group(1) if key else "")
            count += new != m.group(2)
            return m.group(1) + new + m.group(3)

        out.append(SWIFT_VISIBLE.sub(repl, line))
    if count:
        path.write_text("\n".join(out), encoding="utf-8")
    note(path, count)


def install_art(root: Path, mapping: dict, optional: set | None = None):
    """Copies the KhanFliX artwork from branding/assets over the upstream files."""
    optional = optional or set()
    for asset, targets in mapping.items():
        source = ASSETS / asset
        if not source.is_file():
            if asset in optional:
                continue
            sys.exit(f"::error::rebrand: missing artwork branding/assets/{asset}")
        for target in targets:
            path = root / target
            if not path.is_file():
                if asset in optional or target in optional:
                    continue
                sys.exit(f"::error::rebrand: {target} not found; upstream moved its artwork.")
            if path.read_bytes() != source.read_bytes():
                shutil.copyfile(source, path)
                note(path, 1)


def rebrand_mobile_theme(root: Path):
    """Applies KhanFliX's signature midnight-indigo, violet, and champagne-gold palette across Mobile."""
    replace_if_present(
        root / "composeApp/src/androidMain/res/values/colors.xml",
        '<color name="nuvio_background">#0D0D0D</color>',
        '<color name="nuvio_background">#0B0B1B</color>',
    )
    replace_all_if_present(
        root / "composeApp/src/commonMain/kotlin/com/nuvio/app/core/ui/CustomThemeColors.kt",
        [
            ("val first: Int = 0xB75AFF", "val first: Int = 0x6E56CF"),
            ("val second: Int = 0xEC70A9", "val second: Int = 0x7864C8"),
            ("val third: Int = 0xFFB37A", "val third: Int = 0xD6BA80"),
        ],
    )

    theme_colors = root / "composeApp/src/commonMain/kotlin/com/nuvio/app/core/ui/ThemeColors.kt"
    old_white = """    val White = ThemeColorPalette(
        secondary = Color(0xFFF5F5F5),
        secondaryVariant = Color(0xFFE0E0E0),
        nativeAccentHex = "#F5F5F5",
        onSecondary = Color(0xFF111111),
        onSecondaryVariant = Color(0xFF111111),
        focusRing = Color(0xFFFFFFFF),
        focusBackground = Color(0xFF303030),
        background = Color(0xFF0D0D0D),
        backgroundElevated = Color(0xFF1A1A1A),
        backgroundCard = Color(0xFF222222),
    )"""
    new_white = """    val White = ThemeColorPalette(
        secondary = Color(0xFFD6BA80),
        secondaryVariant = Color(0xFF7864C8),
        accentGradient = listOf(Color(0xFF6E56CF), Color(0xFF7864C8), Color(0xFFD6BA80)),
        nativeAccentHex = "#D6BA80",
        onSecondary = Color(0xFF0E0D1D),
        onSecondaryVariant = Color(0xFFF5F4FA),
        focusRing = Color(0xFFD6BA80),
        focusBackground = Color(0xFF231F48),
        background = Color(0xFF0B0B1B),
        backgroundElevated = Color(0xFF13132B),
        backgroundCard = Color(0xFF1C1B3D),
    )"""
    replace_if_present(theme_colors, old_white, new_white)

    replace_if_present(
        root / "composeApp/src/commonMain/kotlin/com/nuvio/app/core/ui/Theme.kt",
        "outline = Color(0xFF252A2A),",
        "outline = Color(0xFF26244A),",
    )

    replace_if_present(
        root / "composeApp/src/commonMain/kotlin/com/nuvio/app/core/ui/ProfileMeshBackground.kt",
        "val baseColor = Color.Black",
        "val baseColor = MaterialTheme.nuvio.colors.background",
    )

    replace_all_if_present(
        root / "composeApp/src/commonMain/kotlin/com/nuvio/app/features/auth/AuthScreen.kt",
        [
            ("private val AuthPrimaryButtonBackground = Color(0xFFF5F5F5)", "private val AuthPrimaryButtonBackground = Color(0xFFD6BA80)"),
            ("private val AuthPrimaryButtonText = Color(0xFF111111)", "private val AuthPrimaryButtonText = Color(0xFF0E0D1D)"),
            (".background(Color.Black)", ".background(Color(0xFF0B0B1B))"),
            ("Color(0xFF21113B)", "Color(0xFF241C54)"),
            ("Color(0xFF1A0E2F)", "Color(0xFF1A1642)"),
            ("Color(0xFF130A23)", "Color(0xFF121030)"),
            ("Color(0xFF0A060F)", "Color(0xFF0E0D24)"),
            ("Color(0xFF050408)", "Color(0xFF0C0B1E)"),
            ("Color.Black,", "Color(0xFF0B0B1B),"),
        ],
    )

    about_page = root / "composeApp/src/commonMain/kotlin/com/nuvio/app/features/settings/AboutSettingsPage.kt"
    if about_page.is_file():
        s = about_page.read_text(encoding="utf-8")
        old_made_with = """            Text(
                text = stringResource(Res.string.compose_about_made_with),
                modifier = Modifier.fillMaxWidth(),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
            )"""
        new_footer = """            Text(
                text = "KhanFliX · Private Cinema",
                modifier = Modifier.fillMaxWidth().padding(bottom = 4.dp),
                style = MaterialTheme.typography.labelMedium,
                color = androidx.compose.ui.graphics.Color(0xFFD6BA80),
                textAlign = TextAlign.Center,
            )
            Text(
                text = "Curated streaming experience for iOS & Android",
                modifier = Modifier.fillMaxWidth(),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
            )"""
        if "KhanFliX · Private Cinema" not in s and old_made_with in s:
            about_page.write_text(s.replace(old_made_with, new_footer, 1), encoding="utf-8")
            note(about_page, 1)

    replace_if_present(
        root / "composeApp/src/commonMain/kotlin/com/nuvio/app/features/settings/LicensesAttributionsPage.kt",
        'private const val NuvioRepositoryUrl = "https://github.com/NuvioMedia/NuvioMobile"',
        'private const val NuvioRepositoryUrl = "https://github.com/skhan85/NuvioMobile"',
    )

    # Native iOS host surface, launch screen, accent color, and Live Activity widget.
    write_colorset_if_changed(
        root / "iosApp/iosApp/Assets.xcassets/AccentColor.colorset/Contents.json",
        red="0.839",
        green="0.729",
        blue="0.502",
    )
    write_colorset_if_changed(
        root / "iosApp/iosApp/Assets.xcassets/LaunchBackground.colorset/Contents.json",
        red="0.0431372549019608",
        green="0.0431372549019608",
        blue="0.1058823529411765",
    )
    replace_all_if_present(
        root / "iosApp/iosApp/ContentView.swift",
        [
            ("red: 0.051,\n    green: 0.051,\n    blue: 0.051,", "red: 11.0 / 255.0,\n    green: 11.0 / 255.0,\n    blue: 27.0 / 255.0,"),
        ],
    )
    replace_all_if_present(
        root / "iosApp/DownloadsWidgetExtension/DownloadsLiveActivityWidget.swift",
        [
            (
                "Color(red: 30.0 / 255.0, green: 136.0 / 255.0, blue: 229.0 / 255.0)",
                "Color(red: 110.0 / 255.0, green: 86.0 / 255.0, blue: 207.0 / 255.0)",
            ),
            (
                "Color.black.opacity(0.97)",
                "Color(red: 11.0 / 255.0, green: 11.0 / 255.0, blue: 27.0 / 255.0).opacity(0.97)",
            ),
        ],
    )


def rebrand_mobile_kotlin_copy(root: Path):
    """Updates hardcoded UI/client labels in Kotlin sources to KhanFliX without breaking sync."""
    kt_root = root / "composeApp/src/commonMain/kotlin/com/nuvio/app"
    edits = {
        "core/auth/DeviceSessionRegistration.kt": [
            ('private const val CLIENT_NAME = "Nuvio Mobile"', f'private const val CLIENT_NAME = "{NEW} Mobile"'),
        ],
        "features/library/LibraryRepository.kt": [
            ('private const val DEFAULT_LOCAL_LIBRARY_TAB_TITLE = "Nuvio Library"', f'private const val DEFAULT_LOCAL_LIBRARY_TAB_TITLE = "{NEW} Library"'),
        ],
        "features/discord/DiscordRpcConfig.kt": [
            ('const val APP_NAME = "Nuvio"', f'const val APP_NAME = "{NEW}"'),
        ],
        "features/party/PartyRepository.kt": [
            ('private const val DEFAULT_NAME = "Nuvio"', f'private const val DEFAULT_NAME = "{NEW}"'),
        ],
        "features/servers/silo/SiloClient.kt": [
            ('get() = "Nuvio on ${if (isIos) "iOS" else "Android"}"', f'get() = "{NEW} on ${{if (isIos) "iOS" else "Android"}}"'),
            ('"X-Client-Name" to "Nuvio"', f'"X-Client-Name" to "{NEW}"'),
        ],
        "features/servers/plex/PlexClient.kt": [
            ('const val PRODUCT = "Nuvio"', f'const val PRODUCT = "{NEW}"'),
        ],
        "features/servers/mediabrowser/MediaBrowserClient.kt": [
            ('append("MediaBrowser Client=\\"Nuvio\\", Device=\\"")', f'append("MediaBrowser Client=\\"{NEW}\\", Device=\\"")'),
        ],
        "features/servers/mediabrowser/MediaBrowserProvider.kt": [
            ('name = "Nuvio",', f'name = "{NEW}",'),
        ],
        "features/settings/DebridSettingsPage.kt": [
            ('?.startDeviceAuthorization("Nuvio")', f'?.startDeviceAuthorization("{NEW}")'),
        ],
        "features/settings/TrackingProviderCards.kt": [
            ('NUVIO("Nuvio"),', f'NUVIO("{NEW}"),'),
        ],
        "features/updater/AppUpdater.kt": [
            ('title = "Nuvio 9.9.9",', f'title = "{NEW} 9.9.9",'),
        ],
    }
    for rel, replacements in edits.items():
        replace_all_if_present(kt_root / rel, replacements)


# Enhanced (f0e92afc, Dec 2026) plays Nuvio's Lottie launch animation on cold start: the Nuvio
# symbol forms and the letters N-U-V-I-O are drawn in, before KhanFliX's own start-up screen.
# Two layers keep it out, both at build time so upstream syncs can't bring it back:
# 1. AppGate's switch for the animation is turned off, so the start-up screen is the fork's own
#    KhanFliX intro (AppIntroContent), as before.
# 2. Should the animation still run (upstream reworks the switch), it shows no Nuvio art: the
#    animation files become stubs it can't play, and its fallback picture is the KhanFliX mark.
MOBILE_LAUNCH_INTRO_SWITCH = re.compile(r"val playLaunchIntro = remember \{ !introHoldElapsed \}")
MOBILE_LAUNCH_INTRO_OFF = (
    "val playLaunchIntro = remember { false } "
    "// Fork: KhanFliX keeps its own start-up screen, not Nuvio's animated splash"
)
MOBILE_SPLASH_STUB = '{"khanflix": "The Nuvio launch animation is removed at build time; KhanFliX shows its own start-up screen."}\n'


def rebrand_mobile_launch_animation(root: Path):
    app_kt = root / "composeApp/src/commonMain/kotlin/com/nuvio/app"
    gate = app_kt / "AppGate.kt"
    if gate.is_file():
        s = gate.read_text(encoding="utf-8")
        if MOBILE_LAUNCH_INTRO_OFF not in s:
            s2, n = MOBILE_LAUNCH_INTRO_SWITCH.subn(MOBILE_LAUNCH_INTRO_OFF, s, count=1)
            if n:
                gate.write_text(s2, encoding="utf-8")
                note(gate, 1)
            elif "LaunchAnimation" in s or "playLaunchIntro" in s:
                print("::warning::rebrand: AppGate's launch-animation switch moved; the animation is "
                      "only neutralised by its stub files now. Update rebrand_mobile_launch_animation.")
    files = root / "composeApp/src/commonMain/composeResources/files"
    for anim in sorted(files.glob("splash*.json")):
        if anim.read_text(encoding="utf-8") != MOBILE_SPLASH_STUB:
            anim.write_text(MOBILE_SPLASH_STUB, encoding="utf-8")
            note(anim, 1)
    install_art(
        root,
        {"ios-launch-symbol.png": ["composeApp/src/commonMain/composeResources/drawable/launch_symbol.png"]},
        optional={"composeApp/src/commonMain/composeResources/drawable/launch_symbol.png"},
    )


# Upstream (a44d11fc, Dec 2026) gave the iOS launch screen, which shows before the app's first
# frame, Nuvio's symbol (UILaunchScreen > UIImageName LaunchSymbol, an SVG in the asset catalog).
# The imageset is rewritten to hold the KhanFliX mark at the same 220 pt, on the KhanFliX
# launch background.
MOBILE_LAUNCH_SYMBOL_IMAGESET = "iosApp/iosApp/Assets.xcassets/LaunchSymbol.imageset"
MOBILE_LAUNCH_SYMBOL_CONTENTS = json.dumps(
    {
        "images": [
            {"idiom": "universal", "scale": "1x"},
            {"filename": "launch-symbol@2x.png", "idiom": "universal", "scale": "2x"},
            {"filename": "launch-symbol@3x.png", "idiom": "universal", "scale": "3x"},
        ],
        "info": {"author": "xcode", "version": 1},
    },
    indent=2,
) + "\n"


def rebrand_mobile_launch_screen(root: Path):
    imageset = root / MOBILE_LAUNCH_SYMBOL_IMAGESET
    if not imageset.is_dir():
        return
    for scale in (2, 3):
        source = ASSETS / f"ios-launch-screen-symbol@{scale}x.png"
        target = imageset / f"launch-symbol@{scale}x.png"
        if not target.is_file() or target.read_bytes() != source.read_bytes():
            shutil.copyfile(source, target)
            note(target, 1)
    for old in imageset.iterdir():
        if old.name not in ("Contents.json", "launch-symbol@2x.png", "launch-symbol@3x.png"):
            old.unlink()
            note(old, 1)
    contents = imageset / "Contents.json"
    if not contents.is_file() or contents.read_text(encoding="utf-8") != MOBILE_LAUNCH_SYMBOL_CONTENTS:
        contents.write_text(MOBILE_LAUNCH_SYMBOL_CONTENTS, encoding="utf-8")
        note(contents, 1)


def ios(root: Path):
    drawables = "composeApp/src/commonMain/composeResources/drawable"
    install_art(root, {
        "ios-icon-1024.png": ["iosApp/iosApp/Assets.xcassets/AppIcon.appiconset/app-icon-1024.png"],
    })
    alt_art = {
        "ios-icon-arctic-blue-1024.png": ["iosApp/iosApp/Assets.xcassets/AppIconArcticBlue.appiconset/app-icon-1024.png"],
        "ios-icon-copper-1024.png": ["iosApp/iosApp/Assets.xcassets/AppIconCopper.appiconset/app-icon-1024.png"],
        "ios-icon-emerald-1024.png": ["iosApp/iosApp/Assets.xcassets/AppIconEmerald.appiconset/app-icon-1024.png"],
        "ios-icon-graphite-1024.png": ["iosApp/iosApp/Assets.xcassets/AppIconGraphite.appiconset/app-icon-1024.png"],
        "ios-icon-rose-gold-1024.png": ["iosApp/iosApp/Assets.xcassets/AppIconRoseGold.appiconset/app-icon-1024.png"],
        "ios-icon-original-256.png": [f"{drawables}/app_icon_original.png"],
        "ios-icon-arctic-blue-256.png": [f"{drawables}/app_icon_arctic_blue.png"],
        "ios-icon-copper-256.png": [f"{drawables}/app_icon_copper.png"],
        "ios-icon-emerald-256.png": [f"{drawables}/app_icon_emerald.png"],
        "ios-icon-graphite-256.png": [f"{drawables}/app_icon_graphite.png"],
        "ios-icon-rose-gold-256.png": [f"{drawables}/app_icon_rose_gold.png"],
    }
    install_art(root, alt_art, optional=set(alt_art.keys()) | {t for ts in alt_art.values() for t in ts})
    wordmarks = sorted((root / drawables).glob("app_logo_wordmark*.png"))
    if not wordmarks:
        sys.exit(f"::error::rebrand: no {drawables}/app_logo_wordmark*.png found; upstream moved its logo.")
    install_art(root, {"ios-wordmark.png": [str(w.relative_to(root)) for w in wordmarks]})

    config = root / "iosApp/Configuration/Config.xcconfig"
    s = config.read_text(encoding="utf-8")
    s2 = s.replace("PRODUCT_NAME=Nuvio Enhanced", f"PRODUCT_NAME={NEW}")
    if "INFOPLIST_KEY_CFBundleDisplayName" not in s2:
        s2 = s2.rstrip("\n") + f"\n\n// Fork: app name under the icon\nINFOPLIST_KEY_CFBundleDisplayName={NEW}\n"
    if s2 != s:
        config.write_text(s2, encoding="utf-8")
        note(config, 1)

    plist = root / "iosApp/iosApp/Info.plist"
    p = plist.read_text(encoding="utf-8")
    p2 = p
    if "<key>CFBundleDisplayName</key>" not in p2:
        p2 = p2.replace("<dict>", f"<dict>\n\t<key>CFBundleDisplayName</key>\n\t<string>{NEW}</string>", 1)
    else:
        p2 = re.sub(r"(<key>CFBundleDisplayName</key>\s*<string>)[^<]*(</string>)", rf"\g<1>{NEW}\2", p2, count=1)
    p2 = p2.replace(
        "<key>UILaunchScreen</key>\n\t<dict/>",
        "<key>UILaunchScreen</key>\n\t<dict>\n\t\t<key>UIColorName</key>\n\t\t<string>LaunchBackground</string>\n\t</dict>",
    )
    if p2 != p:
        plist.write_text(p2, encoding="utf-8")
        note(plist, 1)
    rebrand_plist_usage(plist)

    for xml in sorted((root / "composeApp/src/commonMain/composeResources").glob("values*/strings*.xml")):
        rebrand_strings_xml(xml)
    for xml in sorted((root / "composeApp/src/androidMain/res").glob("values*/strings*.xml")):
        rebrand_strings_xml(xml)
    for xml in sorted((root / "androidApp/src").glob("*/res/values*/strings*.xml")):
        rebrand_strings_xml(xml)
    rebrand_mobile_theme(root)
    rebrand_mobile_kotlin_copy(root)
    rebrand_mobile_launch_animation(root)
    rebrand_mobile_launch_screen(root)


def tvos(root: Path):
    app = root / "tvosApp/NuvioTV"
    brand = "tvosApp/NuvioTV/Images.xcassets/AppIcon.brandassets"
    icon = f"{brand}/App Icon.imagestack"
    store = f"{brand}/App Icon - App Store.imagestack"
    layer = "imagestacklayer/Content.imageset"
    splash = "tvosApp/NuvioTV/Images.xcassets/SplashScreenLegacy.imageset"
    install_art(root, {
        "tv-icon-back.png": [f"{icon}/Back.{layer}/content.png"],
        "tv-icon@2x-back.png": [f"{icon}/Back.{layer}/content@2x.png"],
        "tv-icon-front.png": [f"{icon}/Front.{layer}/content.png"],
        "tv-icon@2x-front.png": [f"{icon}/Front.{layer}/content@2x.png"],
        "tv-store-back.png": [f"{store}/Back.{layer}/content.png"],
        "tv-store-front.png": [f"{store}/Front.{layer}/content.png"],
        "tv-topshelf.png": [f"{brand}/Top Shelf Image.imageset/content.png"],
        "tv-topshelf@2x.png": [f"{brand}/Top Shelf Image.imageset/content@2x.png"],
        "tv-topshelfwide.png": [f"{brand}/Top Shelf Image Wide.imageset/content.png"],
        "tv-topshelfwide@2x.png": [f"{brand}/Top Shelf Image Wide.imageset/content@2x.png"],
        "tv-splash-2048.png": [f"{splash}/image.png", f"{splash}/image@2x.png", f"{splash}/image@3x.png"],
        "icon-1024.png": ["tvosApp/NuvioTV/Resources/AppIcon.png"],
    })
    must_replace(app / "Info.plist", "<string>Nuvio TV</string>", f"<string>{NEW}</string>")
    must_replace(root / "tvosApp/TopShelf/Info.plist", "<string>NuvioTV Top Shelf</string>", f"<string>{NEW} Top Shelf</string>")
    rebrand_plist_usage(app / "Info.plist")
    rebrand_catalog_json(app / "Resources/AppLanguageCatalog.json")
    for swift in sorted((app / "Sources").rglob("*.swift")):
        rebrand_swift(swift)


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ("ios", "tvos"):
        sys.exit("usage: rebrand.py ios|tvos <source root>")
    root = Path(sys.argv[2]).resolve()
    (ios if sys.argv[1] == "ios" else tvos)(root)
    total = sum(changed.values())
    print(f"Renamed the app to {NEW}: {total} change(s) in {len(changed)} file(s).")
    for path, count in sorted(changed.items()):
        print(f"  {count:4d}  {Path(path).relative_to(root)}")


if __name__ == "__main__":
    main()
