"""Builds the hub's Material Symbols fonts (`platform/assets/shell/fonts/material-symbols-*.woff2`).

Run when updating the upstream font (google/material-design-icons, `variablefont/*.woff2`, Apache-2.0):

    uv run --no-project --with fonttools --with brotli python platform-py/scripts/build_icon_fonts.py <dir with the 3 woff2>

Each style is pinned at weight 400, grade 0, optical size 24 (the `FILL` axis stays: apps fill icons with
`font-variation-settings`), so a style weighs ~0.5 MB instead of 4-5 MB. Two changes make a name the font does not
know never show as text: every ASCII glyph draws nothing and takes no width, and a last lookup turns the first
letter left over from the icon ligatures into the `MARKER` icon. The CLI's `hub check` reads the names list.
"""

import sys
from pathlib import Path

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[2]
FONTS = ROOT / "platform" / "assets" / "shell" / "fonts"
NAMES = ROOT / "platform-py" / "cli" / "hub_cli" / "material_symbols.txt"
STYLES = ("Outlined", "Rounded", "Sharp")
PIN = {"wght": 400, "GRAD": 0, "opsz": 24}
MARKER = "indeterminate_question_box"  # the font's own icon: same box and centre as every other icon


def ligatures(font: TTFont) -> dict[str, str]:
    """Icon name -> glyph, read back from the font's ligature rules."""
    letter = {glyph: chr(code) for code, glyph in font.getBestCmap().items()}
    subs = (getattr(s, "ExtSubTable", s) for lk in font["GSUB"].table.LookupList.Lookup for s in lk.SubTable)
    rules = (
        (first, lig) for sub in subs for first, ligs in getattr(sub, "ligatures", {}).items() for lig in ligs
    )
    return {
        "".join(letter.get(g, "?") for g in [first, *lig.Component]): lig.LigGlyph for first, lig in rules
    }


def ascii_glyphs(font: TTFont) -> list[str]:
    cmap = font.getBestCmap()
    return sorted({cmap[c] for c in range(0x20, 0x7F) if c in cmap})


def blank_letters(font: TTFont, glyphs: list[str]) -> None:
    empty = TTGlyphPen(None).glyph()
    for name in glyphs:
        font["glyf"][name] = empty
        font["hmtx"][name] = (0, 0)
        if "gvar" in font:
            font["gvar"].variations[name] = []


def add_marker_lookup(font: TTFont, letters: list[str], marker: str) -> None:
    """Appends (after the icon ligatures) a lookup that marks the first letter of any run left over."""
    scratch = TTFont()
    scratch.setGlyphOrder(font.getGlyphOrder())
    fea = (
        f"@L = [{' '.join(letters)}];\n"
        f"lookup leftover {{ ignore sub [@L {marker}] @L'; sub @L' by {marker}; }} leftover;\n"
        "feature rlig { lookup leftover; } rlig;\n"
    )
    addOpenTypeFeaturesFromString(scratch, fea, tables=["GSUB"])
    graft_lookups(font["GSUB"].table, scratch["GSUB"].table)


def graft_lookups(gsub, extra) -> None:
    """Copies `extra`'s lookups to the end of `gsub` and adds them to its `rlig` feature (always on)."""
    offset = len(gsub.LookupList.Lookup)
    for lookup in extra.LookupList.Lookup:
        for sub in lookup.SubTable:
            for rule in getattr(sub, "SubstLookupRecord", None) or []:
                rule.LookupListIndex += offset
        gsub.LookupList.Lookup.append(lookup)
    gsub.LookupList.LookupCount = len(gsub.LookupList.Lookup)
    added = [offset + i for i, lk in enumerate(extra.LookupList.Lookup) if lk.LookupType != 1]
    for rec in gsub.FeatureList.FeatureRecord:
        if rec.FeatureTag == "rlig":
            rec.Feature.LookupListIndex += added
            rec.Feature.LookupCount = len(rec.Feature.LookupListIndex)


def build(src: Path, style: str) -> list[str]:
    font = instantiateVariableFont(TTFont(src), PIN)
    names = ligatures(font)
    if MARKER not in names:
        raise SystemExit(
            f"{src}: icon {MARKER!r} missing; expected it among the font's {len(names)} ligatures"
        )
    letters = ascii_glyphs(font)
    blank_letters(font, letters)
    add_marker_lookup(font, [g for g in letters if g != font.getBestCmap().get(0x20)], names[MARKER])
    font.flavor = "woff2"
    out = FONTS / f"material-symbols-{style.lower()}.woff2"
    font.save(out)
    print(f"{out.name}: {out.stat().st_size // 1024} KB, {len(names)} icons")
    return sorted(names)


def main(src_dir: str) -> None:
    names: set[str] = set()
    for style in STYLES:
        names |= set(build(next(Path(src_dir).glob(f"*{style}*.woff2")), style))
    NAMES.write_text("\n".join(sorted(names)) + "\n", encoding="utf-8")
    print(f"{NAMES.name}: {len(names)} names")


if __name__ == "__main__":
    main(sys.argv[1])
