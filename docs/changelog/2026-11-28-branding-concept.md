# 2026-11-28 — Foodie identity concept 01

Created a standalone logo concept inspired by the existing culinary-wizard
illustration: a golden spoon-wand and bowl, mint steam/sparkles, and a rounded
Foodie wordmark on a midnight/cream palette. The original `img/foodie.png` is
unchanged; no raster imagery or Mealie branding assets were copied into the logo.

The [asset kit](../../branding/README.md) contains light/dark SVG lockups, square
and monochrome icon SVGs, PNG exports, and a presentation board. The logo SVGs
use self-contained vector geometry, not external fonts or scripts. Explanatory
captions on the presentation board use a system font.

All 40 root tests passed, including SVG structure/accessibility metadata, local
preview references, PNG dimensions, light/dark geometry, and intended wordmark
contrast. The SVGs were rendered using the already installed `rsvg-convert`, and
the presentation PNG was visually inspected. No dependency installation or full
application build was needed. Owned temporary render/test directories were cleaned.
SVG/PNG deliverables are intentionally retained as project assets.

A follow-up self-contained HTML image gallery was added at `branding/index.html`.
It embeds seven downloadable SVG/PNG assets as data URLs and can be copied alone
to another computer for offline viewing. The layout template and standard-library
generator are versionable source; no web server, JavaScript, analytics, font downloads, or
external network requests are required. All 44 root tests passed after this
addition, including embedded-byte equality, anchor/download coverage, regeneration,
and temporary-file cleanup. No automated browser rendering was performed.

This is a first concept awaiting user feedback, not a completed application
rebrand. No fork-source, running application, deployment, or DNS changes were
made; nothing was committed or pushed.

## Requested revision: drumstick and sparkles

Replaced the spoon-and-bowl symbol with a golden chicken drumstick, a cream bone,
and three four-point mint sparkles matching the wordmark's i-dot. The custom
wordmark geometry and palette values were retained. Light/dark and monochrome
SVGs, accessible descriptions, PNG exports, presentation board, and portable HTML
gallery were regenerated together under the same asset filenames.

All 45 root tests passed, including a new cross-variant drumstick/sparkle check.
The updated presentation PNG was visually inspected. Temporary render/test data
was cleaned; no application source, deployment, DNS, commit, or push changed.

## Identity selected

The user approved the drumstick-and-sparkles revision as Foodie's visual identity.
Branding notes, the product plan, and the gallery's status now record that choice.
The approved artwork and palette were not altered. Applying the identity to the
fork's header, login, favicon/PWA icons, and themes remains the next application
step; no build, runtime change, commit, push, or deployment is implied by approval.
