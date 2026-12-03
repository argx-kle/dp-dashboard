"""AT-FONT: the subset accent font covers every character the app sets in it (ADR-001, 2026-11-20)."""

from __future__ import annotations

import re

import pytest

from pipeline import ROOT

TTFont = pytest.importorskip("fontTools.ttLib").TTFont

APP = ROOT / "app" / "src"
SUBSET = APP / "assets" / "fonts" / "InriaSerif-Italic.woff2"
ACCENT_SPAN = re.compile(r'className="[^"]*\bfont-accent\b[^"]*"[^>]*>([^<{]*)<')


def test_at_font_01_accent_subset_covers_every_font_accent_text():
    texts = [m.group(1) for f in APP.rglob("*.tsx") for m in ACCENT_SPAN.finditer(f.read_text(encoding="utf-8"))]
    assert texts, "no font-accent text found; update this test if the accent face moved"
    cmap = TTFont(str(SUBSET)).getBestCmap()
    missing = sorted({ch for t in texts for ch in t if not ch.isspace() and ord(ch) not in cmap})
    assert not missing, f"accent font subset lacks {missing}: add them to scripts/subset_fonts.py and run it"


def test_at_font_02_no_dynamic_text_in_the_accent_face():
    for f in APP.rglob("*.tsx"):
        for m in re.finditer(r'className="[^"]*\bfont-accent\b[^"]*"[^>]*>\s*\{', f.read_text(encoding="utf-8")):
            pytest.fail(f"{f.relative_to(ROOT)}: font-accent wraps an expression; the subset cannot cover unknown text")


def test_at_font_03_accent_face_is_only_set_in_forms_the_guard_reads():
    # AT-FONT-01 reads only `className="... font-accent ...">text<`. Any other way to reach the accent face
    # (className={...}, cn(...), var(--font-accent), "Inria Serif" in a style) would bypass the subset check.
    offenders = []
    for f in [*APP.rglob("*.tsx"), *APP.rglob("*.ts"), *APP.rglob("*.css")]:
        src = f.read_text(encoding="utf-8")
        if f.name == "tokens.css":  # defines the face and the --font-accent token
            continue
        uses = len(re.findall(r"(?<![-\w])font-accent\b", src))
        read = len(ACCENT_SPAN.findall(src)) + len(re.findall(r'className="[^"]*\bfont-accent\b[^"]*"[^>]*>\s*\{', src))
        if uses != read or re.search(r"--font-accent|Inria Serif", src):
            offenders.append(str(f.relative_to(ROOT)))
    assert not offenders, f"accent face set in a form AT-FONT-01 cannot check: {offenders}"
