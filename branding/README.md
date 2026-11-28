# KhanFliX branding

The app is renamed to **KhanFliX** at build time by `rebrand.py`, which the release workflow
runs right after applying the patches. No patch edits an upstream file for the rename, so it
never clashes with upstream changes, and new upstream text gets the new name automatically.

It changes the name under the icon and the word "Nuvio" in on-screen text. It leaves alone
anything that is data or that names the Nuvio service itself: the bundle ID (the app updates
in place and keeps its settings), keys, URLs, stored defaults such as "Nuvio User", headers,
logs, licences and credits, sign-in to the Nuvio account, and phrases such as "Nuvio account"
or "Nuvio Sync". The protected phrases and keys are listed at the top of `rebrand.py`.

Test it locally on a patched source tree: `python3 branding/rebrand.py ios|tvos <source root>`.
