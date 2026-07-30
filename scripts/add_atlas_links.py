"""Add "interactive map" links beside the report's figure links.

The NH2020 atlas (in the `ywi-nextjs` repo) can now show some of this report's figures as live,
queryable layers. This adds a link to it next to each figure that HAS a live equivalent, so a
reader in Chapter 3 can go from the static PDF to the interactive layer.

WHAT THIS DOES NOT DO: replace the PDF links. This is an archival document; the PDFs are the
published artifacts and stay exactly as they are. The atlas link is an addition beside them.

ENCODING — the trap in this file
    tables_figures.html is NOT valid UTF-8. It contains bytes 0x93 and 0x94, which are Windows-1252
    curly quotes, and vercel.json serves the file as `text/html; charset=iso-8859-1` (browsers treat
    that as cp1252, so it renders correctly). Reading or writing it as UTF-8 mangles those bytes into
    mojibake. Everything here is explicitly cp1252, and the script verifies afterwards that the
    non-ASCII bytes are byte-identical.

CASE — the other trap
    `Fig3-26_rf.pdf` is the only figure filename with a capital F. The existing HTML references it
    correctly, so there is no 404, but a case-SENSITIVE match while generating links silently skips
    it — which is exactly what happened on the first attempt here. Matching is case-insensitive.

Run:  python scripts/add_atlas_links.py          # report what would change
      python scripts/add_atlas_links.py --write  # apply
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HTML = Path(__file__).resolve().parents[1] / "tables_figures.html"
ENCODING = "cp1252"
ATLAS = "https://www.yubawatershedinstitute.org/tools/nh2020-atlas"

# The 28 CWHR class codes in the atlas's ncwhr layer. Figure filenames encode these one-to-one
# (`fig3-25_mc` -> MC), which is why the atlas takes `?class=` rather than a figure number.
NCWHR_CODES = set(
    "MC PP UR OP FH RF AG EP MH MO BA ES LA RI FC FR LP FW MR MM SC DS ER VI HI AS CR OR".split()
)

# Figures backed by a dedicated atlas layer rather than an ncwhr class. Keys are lowercase stems.
THEME_FIGURES = {
    "fig3-46_rdls": ("nh2020rdls", "interactive map"),
    "fig3-17b": ("valleyoak", "interactive map"),
    "fig3-38": ("serp", "interactive map"),
    "fig3-39": ("gabbro", "interactive map"),
    "fig3-47_unimp": ("cont_own", "interactive map"),
}

# Figure 3-9 is "Barren Areas, Cliffs, and Hydraulic Diggings" — two atlas layers cover it, and
# `?class=` isolates only one class at a time, so this figure gets two links rather than a single
# one that would silently show half the subject.
SPLIT_FIGURES = {
    "fig3-9_ba": [
        (f"{ATLAS}?layer=ncwhr&amp;class=BA", "interactive: barren"),
        (f"{ATLAS}?layer=hydraulic", "interactive: hydraulic diggings"),
    ]
}

# Figures deliberately left PDF-only, with the reason. Recorded so the absence reads as a decision
# rather than an oversight — these are the ones a future contributor will wonder about.
NO_LIVE_LAYER = {
    "fig3-33_lsog": "source theme `lsogf` is not archived; `lsog_size56` was rejected by the report",
    "fig3-35": "whitebark pine geometry exists only under restricted_sp/",
    "fig3-37_leatheroak": "leather oak geometry exists only under restricted_sp/",
    "fig3-32": "`fens` is restricted",
    "fig3-34": "`macnab` is restricted",
    "fig3-36": "`knobcone` is restricted",
    "fig3-40": "`lavacaps` is restricted",
}


def target_for(stem: str) -> list[tuple[str, str]]:
    """Atlas links for a figure stem, or [] when it should stay PDF-only."""
    key = stem.lower()
    if key in SPLIT_FIGURES:
        return SPLIT_FIGURES[key]
    if key in THEME_FIGURES:
        layer, text = THEME_FIGURES[key]
        return [(f"{ATLAS}?layer={layer}", text)]
    m = re.match(r"^fig[0-9]+[-_a-z0-9]*_([a-z]{2})$", key)
    if m:
        code = m.group(1).upper()
        if code in NCWHR_CODES:
            return [(f"{ATLAS}?layer=ncwhr&amp;class={code}", "interactive map")]
    return []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="apply changes")
    args = ap.parse_args()

    original_bytes = HTML.read_bytes()
    text = original_bytes.decode(ENCODING)

    added = 0
    skipped_existing = 0
    pdf_only: list[str] = []

    def replace(match: re.Match[str]) -> str:
        nonlocal added, skipped_existing
        whole, href, label = match.group(0), match.group(1), match.group(2)
        stem = href.split("/")[-1].rsplit(".", 1)[0]
        targets = target_for(stem)
        if not targets:
            pdf_only.append(stem)
            return whole
        # Idempotent: never add a second copy if the atlas link is already there.
        if ATLAS in match.group(0):
            skipped_existing += 1
            return whole
        extra = "".join(
            f' <a href="{url}" target="_blank">[{txt}]</a>' for url, txt in targets
        )
        added += len(targets)
        return whole + extra

    # Match the anchor plus anything already following it, so the idempotency check can see an
    # atlas link that was added on a previous run.
    pattern = re.compile(
        r'<a href="(images/[Ff]ig[^"]+)"[^>]*>([^<]*)</a>(?:\s*<a href="' + re.escape(ATLAS) + r'[^"]*"[^>]*>\[[^\]]*\]</a>)*'
    )
    updated = pattern.sub(replace, text)

    print(f"figures with a live atlas layer : {added} links added")
    print(f"already linked (no change)      : {skipped_existing}")
    print(f"left as PDF-only               : {len(pdf_only)}")
    documented = [s for s in pdf_only if s.lower() in NO_LIVE_LAYER]
    print(f"  of which documented reasons   : {len(documented)}")

    if not args.write:
        print("\n(dry run — pass --write to apply)")
        return

    out = updated.encode(ENCODING)
    HTML.write_bytes(out)

    # Verify the encoding survived: the non-ASCII bytes must be byte-identical, not re-encoded.
    before = [b for b in original_bytes if b > 127]
    after = [b for b in HTML.read_bytes() if b > 127]
    assert before == after, f"non-ASCII bytes changed! before={before} after={after}"
    print(f"\nwrote {HTML.name} ({len(out)} bytes); {len(after)} non-ASCII bytes preserved")


if __name__ == "__main__":
    sys.exit(main())
