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


if __name__ == "__main__":
    unittest.main()
