# KhanFliX (Saad's iPhone fork of Nuvio)

This repo builds KhanFliX for iPhone: luqmanfadlli/NuvioMobile-Enhanced (branch `enhanced`) plus
Saad's patches, renamed to KhanFliX at build time. The source tree in this repo is an older copy;
the build always starts from Enhanced's current code.

## How a build is made

- `patches/*.patch` holds the fork's changes, grouped by FILE: every upstream file the fork edits
  belongs to exactly one patch, so no file may appear in two patches. `patches/README.md` maps
  features to patches and says which areas each patch owns. Patch names change sometimes; list
  the directory instead of assuming names.
- `patches/BASE` is the full upstream SHA the patches were made against.
- `scripts/rebase_patches.py` applies the patches on BASE and rebases them onto the upstream
  commit being built. It settles simple clashes on its own; a real conflict exits with code 2.
  Settled spots are written to the commit message and the release notes.
  Tests: `python3 scripts/test_rebase_patches.py`.
- `scripts/rebase_patches.py` and `scripts/test_rebase_patches.py` are kept byte-identical with
  skhan85/NuvioTV: change both repos together. The test warns (never fails) when the copies drift.
- `branding/rebrand.py ios <source>` renames the app to KhanFliX and installs the artwork.
  Bundle ID, storage keys and backend URLs stay as upstream has them.
  Tests: `python3 branding/test_rebrand.py`.

## Workflows (`.github/workflows/`)

- `infuse-fork-release.yml` (19:23 UTC, on push, and from Saad's Raspberry Pi): the Linux job
  "Verify patches and compile Kotlin" catches clashes and Kotlin errors in about 30 minutes, then
  the macOS job builds the IPA (about 2.5 hours) and publishes
  `v<version>-infuse.<upstream sha7>.<fork hash>`.
- A patch conflict gets a 36-hour grace period: inside it the run is cancelled quietly with a
  warning; after it the run fails so GitHub emails Saad.
- The iOS build runs Kotlin/Native with `NUVIO_KOTLIN_NATIVE_JVMARGS` at 9216M and skips the
  devirtualization and static-initializer phases (`ios_disable_phases`, default `skip-both`) to
  stay inside the runner's memory. Don't raise the memory to fix an out-of-memory failure; ask
  Saad.
- `auto-rebase-patches.yml`: switched off in GitHub (Dec 2026) to cut Mac builds after GitHub
  disabled Actions on the forks for heavy use. Its job is done by Saad's VPS script
  (`/home/ubuntu/nuvio-fork-patches/auto_patch_agent.py`, cron :10 and :40), which rebases the
  patches, pushes them with `[skip ci]` so the scheduled release build picks them up, and repairs
  failed builds. Keep build triggers few.
- `runner-retry.yml`: re-runs a build when GitHub never assigned a runner. Leave it alone.

## Rules

- Saad edits the workflows himself; don't undo his changes to them.
- Never force-push, and never delete releases, tags or branches.
- Fork code goes in separate Fork files where possible, so patches touch busy upstream files as
  little as possible. Comments on fork changes start with `Fork:`.
- Never put keys or secrets in commits or messages.
- iOS code can't be compiled outside macOS; Kotlin `commonMain` can be checked on Linux, the iOS
  build only in CI.
