# Foodie identity: drumstick and sparkles

**Selected by the user:** use the drumstick-and-sparkles design (concept 02) for
the Foodie rebrand. The current mark, wordmark, and palette are the approved
visual baseline; application integration and deployment are separate steps.

**Open [the HTML image gallery](index.html) in your browser.** It embeds the images
and download links, so you can copy just that one HTML file to another computer
and view it offline. No web server, build step, or adjacent image files are needed.

![Foodie identity preview](preview.png)

A golden chicken drumstick with a cream-colored bone replaces the original
spoon-and-bowl mark. Three mint four-point sparkles surround it, matching the
sparkle that dots the i. The rounded wordmark and existing colors are unchanged.
This is the selected identity, **not yet a deployed application rebrand**.
The original culinary-wizard illustration in `img/foodie.png` is unchanged.

## Assets

| File | Use |
| --- | --- |
| [foodie-logo.svg](foodie-logo.svg) | Horizontal lockup for light backgrounds; transparent, 560 × 160 viewBox |
| [foodie-logo-dark.svg](foodie-logo-dark.svg) | Cream wordmark for dark backgrounds; transparent, same geometry |
| [foodie-icon.svg](foodie-icon.svg) | Standalone square app/favicon mark; 128 × 128 viewBox |
| [foodie-icon-mono.svg](foodie-icon-mono.svg) | Single-color mark without a background tile, for print or inline theming |
| [foodie-logo.png](foodie-logo.png) | Transparent 1120 × 320 PNG export |
| [foodie-icon.png](foodie-icon.png) | 512 × 512 PNG app-icon export |
| [preview.svg](preview.svg) / [preview.png](preview.png) | Presentation board, including 16/24/40/72 px icon comparisons |

The four logo/icon SVGs are self-contained, use paths/shapes rather than font
glyphs, and have accessible titles/descriptions. They contain no scripts,
external images, font downloads, or embedded raster data. The presentation SVG
references the adjacent SVGs and uses system fonts for its explanatory captions;
keep it beside the assets. The PNG presentation is standalone.

## Palette

| Name | Hex | Role |
| --- | --- | --- |
| Midnight | `#142C38` | Main ink and icon tile |
| Crispy gold | `#F4C66A` | Chicken drumstick |
| Mint spark | `#6ED8C3` | Three sparkles and wordmark dot |
| Warm cream | `#FFF8EA` | Bone, light surface, and dark-mode wordmark |
| Tile outline | `#294A54` | Subtle edge against dark surfaces |

Use the primary lockup on cream/white surfaces and the dark variant on deep blue
surfaces. Keep at least 12% of the icon's width as surrounding clear space. Prefer
the standalone icon rather than shrinking the full wordmark below about 140 px
wide. At 16 px the smaller sparkles and breading detail soften; the drumstick/bone silhouette
is the recognition anchor. Review it in the actual browser/PWA before shipping.

The monochrome asset defaults to midnight. Edit its root color for an external
image, or override its SVG color when inlining it; an HTML image's surrounding
text color does not automatically recolor an external SVG document.

## Re-exporting

After changing the SVG artwork, first refresh the PNG exports. With an existing
`rsvg-convert` installation, from the repository root:

```sh
rsvg-convert -o branding/preview.png branding/preview.svg
rsvg-convert -w 1120 -h 320 -o branding/foodie-logo.png branding/foodie-logo.svg
rsvg-convert -w 512 -h 512 -o branding/foodie-icon.png branding/foodie-icon.svg
```

Then regenerate the portable gallery from the updated images:

```sh
python3 scripts/build_brand_gallery.py
```

It replaces only the derived `branding/index.html`; its layout source is
`branding/gallery.template.html`. The static gallery uses no JavaScript or
external services. For a layout-only change, edit the template and run the
gallery generator; no image re-export is needed.

These commands overwrite only the named derived PNG assets. No application
build, image push, deployment, DNS change, or change to upstream notices is part
of this asset work. Integrating the approved identity into the Mealie fork is a
separate step in the [rebranding plan](../docs/plans/rebranding.md).
