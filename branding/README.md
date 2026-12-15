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

## Artwork

`assets/` holds the KhanFliX icon and logo files; `rebrand.py` copies them over the upstream
artwork at build time (the app icon; on iPhone also the in-app logo, every
`app_logo_wordmark*.png`, from `assets/ios-wordmark.png`; and on Apple TV also the layered icon, the Top Shelf
banners and the launch-screen logo). `assets/icon-source-1024.png` is the original icon;
`make_assets.py` is the script that made the other sizes from it (run it in a folder holding
that file as `khanflix-icon-1024.png`, with the path to Inter in it adjusted).

`assets/ios-wordmark.png` is the Apple TV launch-screen logo (triangle-K and "KHANFLIX") cropped
and fitted to the size of upstream's 1085×344 wordmark images.

## Launch animation

Since Dec 2026 Enhanced plays Nuvio's Lottie launch animation (the Nuvio symbol, then the
letters N-U-V-I-O) on cold start, before KhanFliX's own start-up screen. `rebrand.py` turns that
animation's switch in `AppGate.kt` off, so the app opens on the KhanFliX intro as before. As a
second guard it swaps the animation files (`files/splash*.json`) for stubs the app can't play and
replaces its fallback picture (`drawable/launch_symbol.png`) with the KhanFliX mark
(`assets/ios-launch-symbol.png`, the same triangle-K as the Apple TV `logo-mark.png`).

The iOS launch screen itself (shown before the app's first frame) has used Nuvio's symbol since
Dec 2026 (`Assets.xcassets/LaunchSymbol.imageset`). `rebrand.py` replaces that imageset's SVG with
the KhanFliX mark at the same 220 pt (`assets/ios-launch-screen-symbol@2x.png` and `@3x.png`).
