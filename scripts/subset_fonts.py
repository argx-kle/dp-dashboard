"""Subset the accent font to the characters the app sets in it (ADR-001, revision of 2026-11-20).

  python scripts/subset_fonts.py

Inria Serif italic is the single accent face and is used only inside `font-accent` elements (today the word "Delivery"
in the header). The full font stays in app/src/assets/fonts/source/; the app embeds the subset. If a new `font-accent`
text needs other characters, add them to ACCENT_TEXT and run this again; tests/acceptance/test_fonts.py fails until then.
"""

from __future__ import annotations

from pathlib import Path

from fontTools import subset

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "app" / "src" / "assets" / "fonts"
SOURCE = FONTS / "source" / "InriaSerif-Italic.woff2"
TARGET = FONTS / "InriaSerif-Italic.woff2"
ACCENT_TEXT = "Delivery"


def main() -> None:
    options = subset.Options()
    options.flavor = "woff2"
    options.layout_features = ["kern", "liga"]
    options.name_IDs = ["*"]  # keep the copyright and licence records
    font = subset.load_font(str(SOURCE), options)
    sub = subset.Subsetter(options)
    sub.populate(text=ACCENT_TEXT)
    sub.subset(font)
    subset.save_font(font, str(TARGET), options)
    print(f"{TARGET.relative_to(ROOT)}: {SOURCE.stat().st_size} -> {TARGET.stat().st_size} bytes ({ACCENT_TEXT!r})")


if __name__ == "__main__":
    main()
