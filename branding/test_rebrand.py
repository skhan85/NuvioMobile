#!/usr/bin/env python3
"""Unit tests and asset sanity checks for KhanFliX branding/rebrand.py."""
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
    def test_rename_preserves_service_phrases_and_renames_app(self):
        self.assertEqual(rebrand.rename("Welcome to Nuvio"), "Welcome to KhanFliX")
        self.assertEqual(rebrand.rename("Nuvio Enhanced"), "KhanFliX")
        self.assertEqual(rebrand.rename("Sign in to your Nuvio account"), "Sign in to your Nuvio account")
        self.assertEqual(rebrand.rename("Sync via Nuvio Sync"), "Sync via Nuvio Sync")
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
    var kept = L10n.string(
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
        self.assertIn("Sign in to Nuvio", out)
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

    def test_mobile_theme_and_about_differentiation_are_idempotent(self):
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

            about_kt = root / "composeApp/src/commonMain/kotlin/com/nuvio/app/features/settings/AboutSettingsPage.kt"
            about_kt.parent.mkdir(parents=True)
            about_kt.write_text("            Text(\n                text = stringResource(Res.string.compose_about_made_with),\n            )\n", encoding="utf-8")

            rebrand.changed.clear()
            rebrand.rebrand_mobile_theme(root)
            rebrand.rebrand_mobile_theme(root)

            self.assertIn("#0B0B1B", colors_xml.read_text(encoding="utf-8"))
            self.assertIn("0x6E56CF", custom_kt.read_text(encoding="utf-8"))
            self.assertIn("0x7864C8", custom_kt.read_text(encoding="utf-8"))
            self.assertIn("0xD6BA80", custom_kt.read_text(encoding="utf-8"))
            self.assertIn("0xFF26244A", theme_kt.read_text(encoding="utf-8"))
            self.assertEqual(about_kt.read_text(encoding="utf-8").count("KhanFliX Signature"), 1)


if __name__ == "__main__":
    unittest.main()
