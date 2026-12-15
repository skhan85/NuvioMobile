#!/usr/bin/env python3
"""Unit tests and asset sanity checks for KhanFliX branding/rebrand.py."""
import json
import struct
import tempfile
import unittest
from pathlib import Path

import rebrand


def png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"{path} is not PNG"
    w, h = struct.unpack(">II", data[16:24])
    return w, h


class RebrandTests(unittest.TestCase):
    def test_rename_scrubs_all_visible_nuvio_and_preserves_urls(self):
        self.assertEqual(rebrand.rename("Welcome to Nuvio"), "Welcome to KhanFliX")
        self.assertEqual(rebrand.rename("Nuvio Enhanced"), "KhanFliX")
        self.assertEqual(rebrand.rename("Nuvio Mobile"), "KhanFliX")
        self.assertEqual(rebrand.rename("Sign in to your Nuvio account"), "Sign in to your KhanFliX account")
        self.assertEqual(rebrand.rename("Sync via Nuvio Sync"), "Sync via KhanFliX Sync")
        self.assertEqual(rebrand.rename("Nuvio Library"), "KhanFliX Library")
        self.assertEqual(rebrand.rename("Nuvio Supporter Membership"), "KhanFliX Supporter Membership")
        self.assertEqual(rebrand.rename("Support Nuvio"), "Support KhanFliX")
        self.assertEqual(rebrand.rename("Open nuvio.tv/link"), "Open nuvio.tv/link")
        self.assertEqual(
            rebrand.rename("api.nuvio.tv is the official server.", "server_error_official_active"),
            "api.nuvio.tv is the official server.",
        )
        self.assertEqual(rebrand.rename("White", "theme_white"), "KhanFliX")
        self.assertEqual(rebrand.rename("NUVIO", "library_source_nuvio"), "KHANFLIX")
        self.assertEqual(
            rebrand.rename('Add the "Nuvio plugins" card in Nuvio.'),
            'Add the "Nuvio plugins" card in KhanFliX.',
        )
        self.assertEqual(
            rebrand.rename("Open the link and enter this code to approve Nuvio.", "settings_debrid_device_auth_instructions"),
            "Open the link and enter this code to approve KhanFliX.",
        )

    def test_multiline_l10n_and_status_strings_are_rebranded_in_swift(self):
        sample = """
struct Demo {
    var msg = L10n.string(
        "tvos_settings_topshelf_group_subtitle",
        fallback: "What the Apple TV home screen shows when Nuvio is in the top row of the Dock"
    )
    var auth = L10n.string(
        "auth_sign_in_nuvio",
        fallback: "Sign in to Nuvio"
    )
    var atv = L10n.string(
        "atvloadly_notice_countdown",
        fallback: "Installing with atvloadly in %d s. NuvioTV will close; reopen it in about a minute."
    )
    func f() {
        notice = "Not started automatically: tvOS closed Nuvio soon after AIOStreams started"
        phase = .unavailable("error — restart Nuvio to try again")
        updateStatus = "1.0 is installed — restart Nuvio to use it"
        Logger.info("Nuvio debug log stays")
    }
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "Sample.swift"
            p.write_text(sample, encoding="utf-8")
            rebrand.changed.clear()
            rebrand.rebrand_swift(p)
            out = p.read_text(encoding="utf-8")
        self.assertIn("shows when KhanFliX is in the top row", out)
        self.assertIn("Sign in to KhanFliX", out)
        self.assertIn("KhanFliX will close; reopen it", out)
        self.assertIn("tvOS closed KhanFliX soon", out)
        self.assertIn("restart KhanFliX to try again", out)
        self.assertIn("restart KhanFliX to use it", out)
        self.assertIn('Logger.info("Nuvio debug log stays")', out)

    def test_required_assets_present_with_expected_dimensions(self):
        assets = Path(__file__).resolve().parent / "assets"
        expected = {
            "ios-icon-1024.png": (1024, 1024),
            "ios-icon-original-256.png": (256, 256),
            "ios-icon-arctic-blue-1024.png": (1024, 1024),
            "ios-icon-arctic-blue-256.png": (256, 256),
            "ios-wordmark.png": (1085, 344),
        }
        for name, dims in expected.items():
            p = assets / name
            self.assertTrue(p.is_file(), f"missing asset {name}")
            self.assertEqual(png_size(p), dims, name)

    def test_mobile_theme_about_auth_widget_and_kotlin_copy_are_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            colors_xml = root / "composeApp/src/androidMain/res/values/colors.xml"
            colors_xml.parent.mkdir(parents=True)
            colors_xml.write_text('<resources>\n    <color name="nuvio_background">#0D0D0D</color>\n</resources>\n', encoding="utf-8")

            custom_kt = root / "composeApp/src/commonMain/kotlin/com/nuvio/app/core/ui/CustomThemeColors.kt"
            custom_kt.parent.mkdir(parents=True)
            custom_kt.write_text("data class CustomThemeColors(\n    val first: Int = 0xB75AFF,\n    val second: Int = 0xEC70A9,\n    val third: Int = 0xFFB37A,\n)\n", encoding="utf-8")

            theme_kt = root / "composeApp/src/commonMain/kotlin/com/nuvio/app/core/ui/Theme.kt"
            theme_kt.write_text("    outline = Color(0xFF252A2A),\n", encoding="utf-8")

            mesh_kt = root / "composeApp/src/commonMain/kotlin/com/nuvio/app/core/ui/ProfileMeshBackground.kt"
            mesh_kt.write_text("    val baseColor = Color.Black\n", encoding="utf-8")

            auth_kt = root / "composeApp/src/commonMain/kotlin/com/nuvio/app/features/auth/AuthScreen.kt"
            auth_kt.parent.mkdir(parents=True)
            auth_kt.write_text(
                "private val AuthPrimaryButtonBackground = Color(0xFFF5F5F5)\n"
                "private val AuthPrimaryButtonText = Color(0xFF111111)\n"
                ".background(Color.Black)\n"
                "0f to Color(0xFF21113B),\n",
                encoding="utf-8",
            )

            about_kt = root / "composeApp/src/commonMain/kotlin/com/nuvio/app/features/settings/AboutSettingsPage.kt"
            about_kt.parent.mkdir(parents=True)
            about_kt.write_text(
                "            Text(\n"
                "                text = stringResource(Res.string.compose_about_made_with),\n"
                "                modifier = Modifier.fillMaxWidth(),\n"
                "                style = MaterialTheme.typography.bodySmall,\n"
                "                color = MaterialTheme.colorScheme.onSurfaceVariant,\n"
                "                textAlign = TextAlign.Center,\n"
                "            )\n",
                encoding="utf-8",
            )

            licenses_kt = root / "composeApp/src/commonMain/kotlin/com/nuvio/app/features/settings/LicensesAttributionsPage.kt"
            licenses_kt.write_text(
                'private const val NuvioRepositoryUrl = "https://github.com/NuvioMedia/NuvioMobile"\n',
                encoding="utf-8",
            )

            content_swift = root / "iosApp/iosApp/ContentView.swift"
            content_swift.parent.mkdir(parents=True)
            content_swift.write_text(
                "private let nuvioBackgroundColor = UIColor(\n"
                "    red: 0.051,\n"
                "    green: 0.051,\n"
                "    blue: 0.051,\n"
                "    alpha: 1.0\n"
                ")\n",
                encoding="utf-8",
            )

            widget_swift = root / "iosApp/DownloadsWidgetExtension/DownloadsLiveActivityWidget.swift"
            widget_swift.parent.mkdir(parents=True)
            widget_swift.write_text(
                "private let appBlue = Color(red: 30.0 / 255.0, green: 136.0 / 255.0, blue: 229.0 / 255.0)\n"
                "Color.black.opacity(0.97)\n",
                encoding="utf-8",
            )

            lib_kt = root / "composeApp/src/commonMain/kotlin/com/nuvio/app/features/library/LibraryRepository.kt"
            lib_kt.parent.mkdir(parents=True)
            lib_kt.write_text('private const val DEFAULT_LOCAL_LIBRARY_TAB_TITLE = "Nuvio Library"\n', encoding="utf-8")

            rebrand.changed.clear()
            rebrand.rebrand_mobile_theme(root)
            rebrand.rebrand_mobile_kotlin_copy(root)
            rebrand.rebrand_mobile_theme(root)
            rebrand.rebrand_mobile_kotlin_copy(root)

            self.assertIn("#0B0B1B", colors_xml.read_text(encoding="utf-8"))
            self.assertIn("0x6E56CF", custom_kt.read_text(encoding="utf-8"))
            self.assertIn("0xD6BA80", custom_kt.read_text(encoding="utf-8"))
            self.assertIn("0xFF26244A", theme_kt.read_text(encoding="utf-8"))
            self.assertIn("MaterialTheme.nuvio.colors.background", mesh_kt.read_text(encoding="utf-8"))
            self.assertIn("0xFFD6BA80", auth_kt.read_text(encoding="utf-8"))
            self.assertIn("0xFF0B0B1B", auth_kt.read_text(encoding="utf-8"))
            about_out = about_kt.read_text(encoding="utf-8")
            self.assertEqual(about_out.count("KhanFliX · Private Cinema"), 1)
            self.assertNotIn("compose_about_made_with", about_out)
            self.assertIn("skhan85/NuvioMobile", licenses_kt.read_text(encoding="utf-8"))
            self.assertIn("11.0 / 255.0", content_swift.read_text(encoding="utf-8"))
            self.assertIn("110.0 / 255.0", widget_swift.read_text(encoding="utf-8"))
            self.assertIn('"KhanFliX Library"', lib_kt.read_text(encoding="utf-8"))

            accent = json.loads((root / "iosApp/iosApp/Assets.xcassets/AccentColor.colorset/Contents.json").read_text(encoding="utf-8"))
            self.assertEqual(accent["colors"][0]["color"]["components"]["red"], "0.839")
            launch = json.loads((root / "iosApp/iosApp/Assets.xcassets/LaunchBackground.colorset/Contents.json").read_text(encoding="utf-8"))
            self.assertEqual(launch["colors"][0]["color"]["components"]["blue"], "0.1058823529411765")


    def test_mobile_nuvio_launch_animation_is_switched_off_and_stubbed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            kt = root / "composeApp/src/commonMain/kotlin/com/nuvio/app"
            kt.mkdir(parents=True)
            gate = kt / "AppGate.kt"
            gate.write_text(
                "    var introHoldElapsed by rememberSaveable { mutableStateOf(false) }\n"
                "    val playLaunchIntro = remember { !introHoldElapsed }\n",
                encoding="utf-8",
            )
            files = root / "composeApp/src/commonMain/composeResources/files"
            files.mkdir(parents=True)
            for name in ("splash.json", "splash_copper.json"):
                (files / name).write_text('{"v":"5.7.4","layers":[{"nm":"N"}]}', encoding="utf-8")
            drawable = root / "composeApp/src/commonMain/composeResources/drawable"
            drawable.mkdir(parents=True)
            (drawable / "launch_symbol.png").write_bytes(b"nuvio")

            rebrand.changed.clear()
            rebrand.rebrand_mobile_launch_animation(root)
            rebrand.rebrand_mobile_launch_animation(root)

            out = gate.read_text(encoding="utf-8")
            self.assertIn("val playLaunchIntro = remember { false }", out)
            self.assertNotIn("!introHoldElapsed }", out)
            self.assertEqual(out.count("Fork: KhanFliX keeps its own start-up screen"), 1)
            for name in ("splash.json", "splash_copper.json"):
                data = json.loads((files / name).read_text(encoding="utf-8"))
                self.assertNotIn("layers", data)
                self.assertNotIn("v", data)
            self.assertEqual(
                (drawable / "launch_symbol.png").read_bytes(),
                (rebrand.ASSETS / "ios-launch-symbol.png").read_bytes(),
            )
            self.assertEqual(rebrand.changed[str(gate)], 1)
            # An older upstream without the animation is left alone.
            rebrand.rebrand_mobile_launch_animation(root / "missing")

    def test_mobile_ios_launch_screen_symbol_is_the_khanflix_mark(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            imageset = root / rebrand.MOBILE_LAUNCH_SYMBOL_IMAGESET
            imageset.mkdir(parents=True)
            (imageset / "LaunchSymbol.svg").write_text("<svg/>", encoding="utf-8")
            (imageset / "Contents.json").write_text(
                '{"images":[{"filename":"LaunchSymbol.svg","idiom":"universal"}]}', encoding="utf-8"
            )
            rebrand.changed.clear()
            rebrand.rebrand_mobile_launch_screen(root)
            rebrand.rebrand_mobile_launch_screen(root)
            self.assertEqual(
                sorted(f.name for f in imageset.iterdir()),
                ["Contents.json", "launch-symbol@2x.png", "launch-symbol@3x.png"],
            )
            self.assertEqual(png_size(imageset / "launch-symbol@2x.png"), (440, 440))
            self.assertEqual(png_size(imageset / "launch-symbol@3x.png"), (660, 660))
            names = [i.get("filename") for i in json.loads((imageset / "Contents.json").read_text())["images"]]
            self.assertNotIn("LaunchSymbol.svg", names)
            self.assertEqual(rebrand.changed[str(imageset / "Contents.json")], 1)
            # An upstream without the imageset is left alone.
            rebrand.rebrand_mobile_launch_screen(root / "missing")

if __name__ == "__main__":
    unittest.main()
