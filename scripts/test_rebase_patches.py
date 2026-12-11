#!/usr/bin/env python3
"""Unit and git-integration tests for scripts/rebase_patches.py."""
from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import rebase_patches as rp


class RebasePatchesTests(unittest.TestCase):
    def test_resolves_dual_insertion_equatable_and_fork_overlay(self) -> None:
        sample = """\
            TvStreamCard(stream: stream)
<<<<<<< HEAD
            .equatable()
||||||| parent of 0003-detail-page.patch
=======
            // Fork: dead link overlay
            .overlay(alignment: .topTrailing) {
                EmptyView()
            }
            .opacity(0.5)
>>>>>>> 0003-detail-page.patch
            .id(rowFocusID)
"""
        resolved, rules, unresolved = rp.resolve_diff3_text(sample, "DetailsScreen.swift")
        self.assertEqual(unresolved, 0)
        self.assertEqual(rules, ["dual-insertion"])
        self.assertNotIn("<<<<<<<", resolved)
        self.assertLess(resolved.index(".equatable()"), resolved.index(".overlay(alignment: .topTrailing)"))

    def test_resolves_swift_else_if_chain(self) -> None:
        sample = """\
        Group {
<<<<<<< HEAD
            if usesFocusedHero {
                rowsHeroBrowser
            } else if usesCinematicPresentation {
||||||| parent of 0002-home.patch
            if usesCinematicPresentation {
=======
            if let expandedRow {
                expandedRowBrowser(expandedRow)
            } else if usesCinematicPresentation {
>>>>>>> 0002-home.patch
                cinematicRowsBrowser
            }
"""
        resolved, rules, unresolved = rp.resolve_diff3_text(sample, "CollectionFolderBrowseView.swift")
        self.assertEqual(unresolved, 0)
        self.assertEqual(rules, ["swift-else-if-chain"])
        self.assertIn("if let expandedRow {", resolved)
        self.assertIn("} else if usesFocusedHero {", resolved)
        self.assertIn("} else if usesCinematicPresentation {", resolved)

    def test_refuses_unsafe_semantic_conflict(self) -> None:
        sample = """\
<<<<<<< HEAD
            let report = PlaybackDiagnosticsSnapshotStore.shared.makeExportReport(timeline: nil)
            guard let data = report.encoded() else {
||||||| parent of 0001.patch
            guard let data = snapshot.timeline.encoded() else {
=======
            guard let timelineData = snapshot.timeline.encoded(),
                  let data = Self.withEngineLog(timelineData) else {
>>>>>>> 0001.patch
"""
        resolved, rules, unresolved = rp.resolve_diff3_text(sample, "PlaybackDiagnosticHistoryView.swift")
        self.assertEqual(unresolved, 1)
        self.assertIn("<<<<<<< HEAD", resolved)

    def test_resolves_prefix_insertion_next_to_modified_line(self) -> None:
        sample = """\
<<<<<<< HEAD
    var scrollProxy: ScrollViewProxy? = nil
    @AppStorage(SettingsKey.catalogAutoRefreshInterval) private var catalogAutoRefreshInterval = "30 Minutes"
||||||| parent of 0007.patch
    @AppStorage(SettingsKey.catalogAutoRefreshInterval) private var catalogAutoRefreshInterval = "30 Minutes"
=======
    @AppStorage(SettingsKey.catalogAutoRefreshInterval) private var catalogAutoRefreshInterval = "Disabled"
>>>>>>> 0007.patch
"""
        resolved, rules, unresolved = rp.resolve_diff3_text(sample, "SettingsView.swift")
        self.assertEqual(unresolved, 0)
        self.assertEqual(rules, ["prefix-insertion"])
        self.assertIn("var scrollProxy: ScrollViewProxy? = nil", resolved)
        self.assertIn('= "Disabled"', resolved)

    def test_resolves_disjoint_subhunk_background_modifiers(self) -> None:
        sample = """\
<<<<<<< HEAD
                                    .background(
                                        TVScrollViewFocusConfigurator(isActive: isActive, scrollBox: box)
                                    )
                                    .background(TVTopBarScrollLink(enabled: useTopNavigation && isActive))
||||||| parent of 0002.patch
                                    .background(TVScrollViewFocusConfigurator(isActive: isActive, isEnabled: isEnabled))
                                    .background(TVTopBarScrollLink(enabled: useTopNavigation && isActive))
=======
                                    .background(TVScrollViewFocusConfigurator(isActive: isActive, isEnabled: isEnabled))
                                    .background(TVTopBarScrollLink(enabled: useTopNavigation && isActive && !ForkStyle.current.isStreamLayout))
>>>>>>> 0002.patch
"""
        resolved, rules, unresolved = rp.resolve_diff3_text(sample, "NuvioTVApp.swift")
        self.assertEqual(unresolved, 0)
        self.assertEqual(rules, ["disjoint-subhunk"])
        self.assertIn("scrollBox: box", resolved)
        self.assertIn("!ForkStyle.current.isStreamLayout", resolved)

    def test_resolves_param_list_dual_append(self) -> None:
        sample = """\
<<<<<<< HEAD
        subtitleLanguages: [String],
        preferAV1Sources: Bool? = nil,
        capability: AppleTVCapability = .current
||||||| parent of 0003.patch
        subtitleLanguages: [String]
=======
        subtitleLanguages: [String],
        forkMeta: NuvioMeta? = nil
>>>>>>> 0003.patch
    ) -> [NuvioStream] {
"""
        resolved, rules, unresolved = rp.resolve_diff3_text(sample, "DetailsScreen.swift")
        self.assertEqual(unresolved, 0)
        self.assertEqual(rules, ["param-list-dual-append"])
        self.assertIn("capability: AppleTVCapability = .current,", resolved)
        self.assertIn("forkMeta: NuvioMeta? = nil", resolved)

    def test_end_to_end_git_rebase_with_auto_resolution_and_refresh(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "upstream"
            patches_dir = root / "patches"
            repo.mkdir()
            patches_dir.mkdir()

            def g(*args: str, strip: bool = True) -> str:
                out = subprocess.run(
                    ["git", "-C", str(repo), *args],
                    check=True,
                    text=True,
                    capture_output=True,
                ).stdout
                return out.strip() if strip else out

            g("init", "-b", "main")
            g("config", "user.name", "t")
            g("config", "user.email", "t@example.com")

            f = repo / "Card.swift"
            f.write_text("Card(\n    x: 1\n)\n.id(1)\n", encoding="utf-8")
            g("add", ".")
            g("commit", "-m", "base")
            base_sha = g("rev-parse", "HEAD")

            # Fork patch adds .overlay right after Card(...)
            g("checkout", "-b", "fork")
            f.write_text("Card(\n    x: 1\n)\n.overlay { EmptyView() }\n.id(1)\n", encoding="utf-8")
            g("add", ".")
            g("commit", "-m", "0001-card.patch")
            (patches_dir / "BASE").write_text(base_sha + "\n", encoding="utf-8")
            (patches_dir / "0001-card.patch").write_text(g("diff", base_sha, "HEAD", strip=False), encoding="utf-8")

            # Upstream moves forward with .equatable() at same boundary
            g("checkout", "main")
            f.write_text("Card(\n    x: 1\n)\n.equatable()\n.id(1)\n", encoding="utf-8")
            g("add", ".")
            g("commit", "-m", "upstream equatable")
            new_sha = g("rev-parse", "HEAD")

            notes_file = root / "notes.txt"
            os.environ["REBASE_NOTES_FILE"] = str(notes_file)
            try:
                rc = rp.apply_and_rebase(repo, patches_dir, write_patches_dir=patches_dir)
            finally:
                del os.environ["REBASE_NOTES_FILE"]
            self.assertEqual(rc, 0)
            self.assertIn("0001-card.patch:Card.swift", notes_file.read_text(encoding="utf-8"))
            self.assertEqual((patches_dir / "BASE").read_text(encoding="utf-8").strip(), new_sha)
            merged_text = f.read_text(encoding="utf-8")
            self.assertIn(".equatable()", merged_text)
            self.assertIn(".overlay { EmptyView() }", merged_text)


# Fork: rebase_patches.py and this test file are kept byte-identical in skhan85/NuvioMobile and
# skhan85/NuvioTV. This check compares the two copies and warns (it never fails a build) when they
# drift, so a fix made in one repo is not forgotten in the other. The GitHub Actions log shows the
# warning as an annotation on the run.
SIBLING_COPIES = {
    # this repo is recognised by its patch folder; the value is the other repo's copy
    "bob-patches": "https://raw.githubusercontent.com/skhan85/NuvioMobile/cmp-rewrite/scripts/",
    "patches": "https://raw.githubusercontent.com/skhan85/NuvioTV/main/scripts/",
}


class SiblingCopyTests(unittest.TestCase):
    def test_matches_other_fork_copy(self) -> None:
        import urllib.request

        if os.environ.get("REBASE_SKIP_SIBLING_CHECK") == "1":
            self.skipTest("sibling check turned off")
        root = Path(__file__).resolve().parent.parent
        key = "bob-patches" if (root / "bob-patches").is_dir() else "patches"
        drift = []
        for name in ("rebase_patches.py", "test_rebase_patches.py"):
            try:
                with urllib.request.urlopen(SIBLING_COPIES[key] + name, timeout=10) as r:
                    other = r.read()
            except Exception as exc:  # offline, rate-limited, renamed: never fail the build for it
                self.skipTest(f"could not read the other fork's {name}: {exc}")
            if other != (root / "scripts" / name).read_bytes():
                drift.append(name)
        if drift:
            print(f"::warning::Not the same as the other fork's copy ({SIBLING_COPIES[key]}): "
                  f"{', '.join(drift)}. Copy the newer version across so both forks get the fix.")


if __name__ == "__main__":
    unittest.main()
