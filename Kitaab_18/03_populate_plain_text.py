#!/usr/bin/env python3
"""
03_populate_plain_text.py
Populates the duplicated plain-text columns (`text_ar` and `text_en`) in a CSV
by stripping HTML tags from `text_ar_inline` and `text_en_inline`.
Lets you leave `text_ar` and `text_en` blank during LLM generation to cut output tokens by ~35-40%.
"""
import html
import re
import sys
from pathlib import Path
import pandas as pd


TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def strip_tags(val: str) -> str:
    if not isinstance(val, str) or not val.strip():
        return ""
    text = TAG_RE.sub(" ", val)
    text = html.unescape(text)
    return WS_RE.sub(" ", text).strip()


def populate_plain_columns(csv_path: str, out_path: str | None = None):
    inp = Path(csv_path)
    out = Path(out_path) if out_path else inp.with_name(f"{inp.stem}_filled.csv")

    df = pd.read_csv(inp, dtype=str, keep_default_na=False)
    if "text_ar_inline" in df.columns:
        df["text_ar"] = df["text_ar_inline"].apply(strip_tags)
    if "text_en_inline" in df.columns:
        df["text_en"] = df["text_en_inline"].apply(strip_tags)

    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"Populated text_ar & text_en for {len(df)} rows -> {out}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python 03_populate_plain_text.py <ahaadeeth.csv> [output.csv]")
        sys.exit(1)
    populate_plain_columns(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
