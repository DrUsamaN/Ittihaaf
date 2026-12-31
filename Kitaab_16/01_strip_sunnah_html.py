#!/usr/bin/env python3
"""
01_strip_sunnah_html.py
Strips scripts, styles, headers, footers, modals, and bloat from a saved
Sunnah.com HTML file, leaving only the clean <div class="AllHadith"> content.
"""
import re
import sys
from pathlib import Path
from lxml import html as lxml_html


def strip_sunnah_html(input_path: str, output_path: str | None = None) -> str:
    inp = Path(input_path)
    out = Path(output_path) if output_path else inp.with_name(f"{inp.stem}_stripped.html")

    raw_html = inp.read_text(encoding="utf-8")
    tree = lxml_html.fromstring(raw_html)

    all_hadith_nodes = tree.xpath('//div[@class="AllHadith"]')
    if not all_hadith_nodes:
        raise ValueError("Could not find <div class='AllHadith'> in the HTML file.")

    container = all_hadith_nodes[0]

    # Remove unneeded UI noise inside AllHadith (share buttons, report links, empty spacers)
    for bad in container.xpath(
        './/script | .//style | .//div[contains(@class,"bottomItems")] | '
        './/div[contains(@class,"hadith_icon")] | .//div[@class="clear"]'
    ):
        parent = bad.getparent()
        if parent is not None:
            parent.remove(bad)

    cleaned = lxml_html.tostring(container, encoding="unicode", pretty_print=True)
    # Strip rel="nofollow" and excessive blank lines
    cleaned = re.sub(r'\s+rel="nofollow"', '', cleaned)
    cleaned = re.sub(r'\n{3,}', '\n\n', cleaned)

    out.write_text(cleaned, encoding="utf-8")
    orig_kb = len(raw_html.encode("utf-8")) / 1024
    new_kb = len(cleaned.encode("utf-8")) / 1024
    pct = (1 - new_kb / orig_kb) * 100 if orig_kb else 0
    print(f"Saved: {out} ({orig_kb:.1f} KB -> {new_kb:.1f} KB, -{pct:.1f}%)")
    return str(out)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python 01_strip_sunnah_html.py <input.html> [output.html]")
        sys.exit(1)
    strip_sunnah_html(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
