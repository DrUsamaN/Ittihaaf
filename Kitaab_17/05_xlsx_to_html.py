#!/usr/bin/env python3
"""
Convert an Ahaadeeth + Commentary .xlsx workbook into a Sunnah.com-styled HTML page
with underlined noted spans and hover tooltips showing the Arabic note when hovering
over Arabic text and the English note when hovering over English text.
"""

import argparse
import html as html_lib
import json
import os
import re
import sys
from pathlib import Path
from lxml import html as lxml_html
import pandas as pd


def load_template_title(template_html_path: str | None) -> str:
    """Extract page title if a reference Sunnah.com HTML file is supplied."""
    if template_html_path and os.path.exists(template_html_path):
        raw = Path(template_html_path).read_text(encoding="utf-8")
        doc = lxml_html.fromstring(raw)
        title_els = doc.xpath("//title")
        if title_els and title_els[0].text_content().strip():
            return title_els[0].text_content().strip()
    return "Revelation - Sunnah.com - Sayings and Teachings of Prophet Muhammad (صلى الله عليه و سلم)"


def build_notes_lookup(df_cm: pd.DataFrame) -> dict[str, dict[str, str]]:
    """Map comment_id (e.g. N01_03) -> commentary fields."""
    notes = {}
    for _, row in df_cm.iterrows():
        cid = str(row.get("comment_id", "")).strip()
        if not cid or cid == "nan":
            continue
        notes[cid] = {
            "comment_id": cid,
            "hadith_id": "" if pd.isna(row.get("hadith_id")) else str(row.get("hadith_id")).strip(),
            "lemma_ar": "" if pd.isna(row.get("lemma_ar")) else str(row.get("lemma_ar")).strip(),
            "lemma_en": "" if pd.isna(row.get("lemma_en")) else str(row.get("lemma_en")).strip(),
            "commentary_ar": "" if pd.isna(row.get("commentary_ar")) else str(row.get("commentary_ar")).strip(),
            "commentary_en": "" if pd.isna(row.get("commentary_en")) else str(row.get("commentary_en")).strip(),
            "page_num": "" if pd.isna(row.get("page_num")) else str(row.get("page_num")).strip(),
        }
    return notes


def convert_inline_to_html(inline_str: str, lang: str, notes_map: dict[str, dict[str, str]]) -> str:
    """
    Convert inline markup (<span class="sanad">, <span class="matn">, <span class="extra">,
    <span class="note" data-note="...">, <a href="/narrator/...">) into interactive HTML
    where <span class="note"> becomes underlined and carries `data-note` and `data-lang`
    so hovering over Arabic displays the Arabic note and hovering over English displays the English note.
    """
    if not inline_str or pd.isna(inline_str):
        return ""
    s = str(inline_str).strip()

    wrapped = f"<div id='root'>{s}</div>"
    try:
        root = lxml_html.fromstring(wrapped)
    except Exception:
        return html_lib.escape(s)

    def render_node(node) -> str:
        tag = node.tag
        cls = node.get("class", "")
        out = []

        if tag == "span" and "note" in cls.split():
            note_id = node.get("data-note", "")
            inner = "".join(
                ([html_lib.escape(node.text)] if node.text else [])
                + [render_node(ch) for ch in node]
            )
            out.append(
                f'<span class="noted-span" data-note="{html_lib.escape(note_id)}" data-lang="{lang}">{inner}</span>'
            )
        elif tag == "a":
            href = node.get("href", "#")
            title = node.get("title", "")
            inner = "".join(
                ([html_lib.escape(node.text)] if node.text else [])
                + [render_node(ch) for ch in node]
            )
            title_attr = f' title="{html_lib.escape(title)}"' if title else ""
            out.append(f'<a href="{html_lib.escape(href)}"{title_attr} class="narrator-link">{inner}</a>')
        else:
            cls_attr = f' class="{html_lib.escape(cls)}"' if cls else ""
            inner = "".join(
                ([html_lib.escape(node.text)] if node.text else [])
                + [render_node(ch) for ch in node]
            )
            if tag in ("div", "span"):
                out.append(f"<{tag}{cls_attr}>{inner}</{tag}>")
            else:
                out.append(inner)

        if node.tail:
            out.append(html_lib.escape(node.tail))
        return "".join(out)

    return "".join(render_node(child) for child in root) + (html_lib.escape(root.text) if root.text else "")


def count_inline_notes(rendered_html: str) -> list[str]:
    """Return ordered list of data-note IDs found inside rendered inline HTML."""
    if not rendered_html:
        return []
    try:
        doc = lxml_html.fromstring(f"<div id='note-scan'>{rendered_html}</div>")
        return [
            el.get("data-note", "").strip()
            for el in doc.xpath(".//*[contains(concat(' ', normalize-space(@class), ' '), ' noted-span ')]")
        ]
    except Exception:
        return re.findall(r'class="noted-span"[^>]*data-note="([^"]*)"', rendered_html)


def render_sunnah_html(
    df_ah: pd.DataFrame,
    df_cm: pd.DataFrame,
    output_html_path: str,
    template_html_path: str | None = None,
) -> None:
    notes_map = build_notes_lookup(df_cm)
    page_title = load_template_title(template_html_path)

    book_title_ar = "كتاب بدء الوحى"
    book_title_en = "Revelation"
    book_num = 1

    book_rows = df_ah[df_ah["entry_type"] == "kitaab_heading"]
    if not book_rows.empty:
        first_book = book_rows.iloc[0]
        if not pd.isna(first_book.get("book_num")):
            book_num = int(first_book["book_num"])
        ar_k = str(first_book.get("text_ar", ""))
        m_ar = re.search(r"كِتَابُ\s+([^.]+)", ar_k)
        if m_ar:
            book_title_ar = f"كتاب {m_ar.group(1).strip()}"
        en_k = str(first_book.get("text_en", ""))
        m_en = re.search(r"Book\s+\d+:\s+The\s+Book\s+of\s+([^\.]+)", en_k)
        if m_en:
            book_title_en = m_en.group(1).strip()

    sections_html = []
    mismatches = []
    current_ch = None
    hadith_counter = 0

    for _, row in df_ah.iterrows():
        etype = str(row.get("entry_type", "")).strip()
        ch_val = row.get("ch_num")
        ch_num = int(ch_val) if not pd.isna(ch_val) else None

        if etype == "kitaab_heading":
            k_en_html = convert_inline_to_html(row.get("text_en_inline") or row.get("text_en"), "en", notes_map)
            k_ar_html = convert_inline_to_html(row.get("text_ar_inline") or row.get("text_ar"), "ar", notes_map)
            sections_html.append(f"""
            <div class="book-intro-card">
                <div class="arabic book-intro-ar" dir="rtl">{k_ar_html}</div>
                <div class="book-intro-en">{k_en_html}</div>
            </div>
            """)

        elif etype == "baab_heading":
            if ch_num != current_ch:
                current_ch = ch_num
            ch_label_num = ch_num if ch_num is not None else ""
            en_text = str(row.get("text_en_inline", "")).strip()
            ar_text = str(row.get("text_ar_inline", "")).strip()

            en_parts = en_text.split(" And the Statement of Allah", 1)
            en_chap_title = convert_inline_to_html(
                re.sub(r"^Chapter\s+\d+:\s*", "", en_parts[0]).strip(), "en", notes_map
            )
            en_chap_intro = (
                f'<div class="echapintro">And the Statement of Allah{html_lib.escape(en_parts[1])}</div>'
                if len(en_parts) > 1 else ""
            )

            ar_parts = ar_text.split("وَقَوْلُ اللَّهِ", 1)
            ar_chap_title = convert_inline_to_html(ar_parts[0].strip(), "ar", notes_map)
            ar_chap_intro = (
                f'<div class="arabic achapintro" dir="rtl">وَقَوْلُ اللَّهِ{html_lib.escape(ar_parts[1])}</div>'
                if len(ar_parts) > 1 else ""
            )

            sections_html.append(f"""
            <a name="C{ch_label_num}.00"></a>
            <div class="chapter">
                <div class="echapno">({ch_label_num})</div>
                <div class="englishchapter">{en_chap_title}</div>
                <div class="achapno">({ch_label_num})</div>
                <div class="arabicchapter arabic" dir="rtl">{ar_chap_title}</div>
                <div class="clear"></div>
            </div>
            {en_chap_intro}
            {ar_chap_intro}
            <div class="clear"></div>
            """)

        elif etype == "hadith":
            hadith_counter += 1
            h_num = int(row["hadith_num"]) if not pd.isna(row.get("hadith_num")) else hadith_counter
            rec_id = str(row.get("record_id", f"H{h_num}")).strip()
            atraf = "" if pd.isna(row.get("atraf_refs")) else str(row.get("atraf_refs")).strip()
            page_num = "" if pd.isna(row.get("page_num")) else str(row.get("page_num")).strip()

            en_inline_html = convert_inline_to_html(row.get("text_en_inline") or row.get("text_en"), "en", notes_map)
            ar_inline_html = convert_inline_to_html(row.get("text_ar_inline") or row.get("text_ar"), "ar", notes_map)

            en_sanad_part = ""
            en_body_part = en_inline_html
            m_sanad = re.match(r'^<span class="sanad">(.*?)</span>\s*(.*)$', en_inline_html, flags=re.DOTALL)
            if m_sanad:
                en_sanad_part = f'<div class="hadith_narrated">{m_sanad.group(1)}</div>'
                en_body_part = m_sanad.group(2)

            atraf_row = (
                f'<tr><td><b>Aṭrāf (parallel refs)</b></td><td>&nbsp;:&nbsp;{html_lib.escape(atraf)}</td></tr>'
                if atraf else ""
            )
            page_row = (
                f'<tr><td><b>Itḥāf al-Qārī page</b></td><td>&nbsp;:&nbsp;{html_lib.escape(page_num)}</td></tr>'
                if page_num else ""
            )

            ar_notes = count_inline_notes(ar_inline_html)
            en_notes = count_inline_notes(en_inline_html)
            ar_cnt = len(ar_notes)
            en_cnt = len(en_notes)
            is_balanced = ar_cnt == en_cnt

            if not is_balanced:
                mismatches.append((rec_id, h_num, ar_cnt, en_cnt, ar_notes, en_notes))
                badge_html = (
                    f'<span class="note_count_badge note_count_warn" '
                    f'title="Note count mismatch: Arabic has {ar_cnt}, English has {en_cnt}">'
                    f'⚠ AR: {ar_cnt} · EN: {en_cnt}</span>'
                )
            else:
                badge_html = (
                    f'<span class="note_count_badge" title="Balanced notes: {ar_cnt} Arabic, {en_cnt} English">'
                    f'AR: {ar_cnt} · EN: {en_cnt}</span>'
                )

            sections_html.append(f"""
            <div class="actualHadithContainer hadith_container_bukhari" id="h{100000 + h_num*10}" data-record-id="{html_lib.escape(rec_id)}">
                <a name="{h_num}"></a>
                <div class="hadith_reference_sticky">Sahih al-Bukhari {h_num}</div>
                <div class="hadithTextContainers" id="htc{100000 + h_num*10}">
                    <div class="englishcontainer" id="t{100000 + h_num*10}">
                        <div class="english_hadith_full">
                            {en_sanad_part}
                            <div class="text_details"><p>{en_body_part}</p></div>
                            <div class="clear"></div>
                        </div>
                    </div>
                    <div class="arabic_hadith_full arabic" dir="rtl">{ar_inline_html}</div>
                </div>
                <div class="clear"></div>
                <div class="bottomItems">
                    <table class="hadith_reference" cellspacing="0" cellpadding="0">
                        <tr><td><b>Reference</b></td><td>&nbsp;:&nbsp;<a href="/bukhari:{h_num}">Sahih al-Bukhari {h_num}</a></td></tr>
                        <tr><td>In-book reference</td><td>&nbsp;:&nbsp;Book {book_num}, Hadith {h_num}</td></tr>
                        {atraf_row}
                        {page_row}
                    </table>
                    <div class="hadith_permalink">
                        {badge_html}
                    </div>
                </div>
                <div class="clear"></div>
            </div>
            <div class="clear"></div>
            """)

        elif etype == "discussion":
            en_disc = convert_inline_to_html(row.get("text_en_inline") or row.get("text_en"), "en", notes_map)
            ar_disc = convert_inline_to_html(row.get("text_ar_inline") or row.get("text_ar"), "ar", notes_map)
            sections_html.append(f"""
            <div class="discussion-row">
                <div class="arabic discussion-ar" dir="rtl">{ar_disc}</div>
                <div class="discussion-en">{en_disc}</div>
            </div>
            """)

    if mismatches:
        print(f"WARNING: Found {len(mismatches)} hadith(s) with uneven Arabic vs. English inline note counts:", file=sys.stderr)
        for rec_id, h_num, ar_cnt, en_cnt, ar_notes, en_notes in mismatches:
            print(
                f"  - Hadith {h_num} ({rec_id}): AR={ar_cnt} {ar_notes} vs EN={en_cnt} {en_notes}",
                file=sys.stderr,
            )

    notes_json = json.dumps(notes_map, ensure_ascii=False)
    body_content = "\n".join(sections_html)

    full_html = f"""<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Strict//EN" "http://www.w3.org/TR/xhtml1/DTD/xhtml1-strict.dtd">
<html xmlns="http://www.w3.org/1999/xhtml" translate="no">
<head>
  <meta http-equiv="Content-Type" content="text/html; charset=utf-8" />
  <meta http-equiv="Content-Language" content="EN"/>
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html_lib.escape(page_title)}</title>
  <style>
    :root {{
      --sunnah-green: #2e7d5b;
      --sunnah-green-dark: #1f5c43;
      --sunnah-accent: #38b287;
      --bg-page: #f4f6f5;
      --bg-card: #ffffff;
      --text-main: #1f2933;
      --text-muted: #52606d;
      --border-soft: #d9e2ec;
      --note-underline-en: #2563eb;
      --note-underline-ar: #059669;
      --note-hover-bg-en: rgba(37, 99, 235, 0.09);
      --note-hover-bg-ar: rgba(5, 150, 105, 0.11);
      --warn-bg: rgba(217, 119, 6, 0.14);
      --warn-text: #b45309;
      --warn-border: rgba(217, 119, 6, 0.45);
    }}
    [data-theme="dark"] {{
      --sunnah-green: #38b287;
      --sunnah-green-dark: #52d69a;
      --bg-page: #121619;
      --bg-card: #1b2126;
      --text-main: #e6eaee;
      --text-muted: #9aa5b1;
      --border-soft: #2f3842;
      --note-underline-en: #60a5fa;
      --note-underline-ar: #34d399;
      --note-hover-bg-en: rgba(96, 165, 250, 0.16);
      --note-hover-bg-ar: rgba(52, 211, 153, 0.16);
      --warn-bg: rgba(251, 191, 36, 0.16);
      --warn-text: #fcd34d;
      --warn-border: rgba(251, 191, 36, 0.45);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 0;
      font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
      background-color: var(--bg-page);
      color: var(--text-main);
      line-height: 1.65;
    }}
    .clear {{ clear: both; }}
    a {{ color: var(--sunnah-green); text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}

    #header {{
      background: linear-gradient(135deg, #21684b, #38a179);
      color: #ffffff;
      padding: 14px 24px;
      box-shadow: 0 2px 6px rgba(0,0,0,0.18);
    }}
    .header-inner {{
      max-width: 1160px;
      margin: 0 auto;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
    }}
    .brand-title {{
      font-size: 22px;
      font-weight: 700;
      letter-spacing: 0.3px;
      color: #ffffff;
    }}
    .top-links {{
      display: flex;
      align-items: center;
    }}
    .top-links a {{
      color: #f0fdf7;
      margin-left: 16px;
      font-size: 14px;
      font-weight: 500;
    }}
    .crumbs {{
      max-width: 1160px;
      margin: 12px auto 0;
      padding: 0 24px;
      font-size: 13px;
      color: var(--text-muted);
    }}

    .page-shell {{
      max-width: 1160px;
      margin: 16px auto 48px;
      padding: 0 24px;
    }}
    .book_info {{
      background: var(--bg-card);
      border: 1px solid var(--border-soft);
      border-radius: 8px;
      padding: 18px 24px;
      margin-bottom: 20px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
    }}
    .book_page_arabic_name {{
      font-size: 28px;
      font-weight: 700;
      font-family: "Traditional Arabic", "Noto Naskh Arabic", "Scheherazade New", serif;
      color: var(--sunnah-green-dark);
    }}
    .book_page_english_name {{
      font-size: 22px;
      font-weight: 700;
    }}
    .legend-bar {{
      display: flex;
      align-items: center;
      gap: 18px;
      font-size: 13px;
      color: var(--text-muted);
      flex-wrap: wrap;
    }}
    .legend-item {{ display: inline-flex; align-items: center; gap: 6px; }}
    .sample-en {{
      border-bottom: 2px solid var(--note-underline-en);
      padding-bottom: 1px;
      font-weight: 600;
    }}
    .sample-ar {{
      border-bottom: 2px solid var(--note-underline-ar);
      padding-bottom: 1px;
      font-family: "Noto Naskh Arabic", "Scheherazade New", serif;
      font-size: 16px;
    }}
    .theme-btn {{
      background: var(--bg-page);
      color: var(--text-main);
      border: 1px solid var(--border-soft);
      border-radius: 6px;
      padding: 6px 12px;
      margin-left: 16px;
      cursor: pointer;
      font-size: 13px;
    }}

    .book-intro-card, .discussion-row {{
      background: var(--bg-card);
      border: 1px solid var(--border-soft);
      border-radius: 8px;
      padding: 16px 22px;
      margin-bottom: 18px;
    }}
    .book-intro-ar, .discussion-ar {{
      font-family: "Noto Naskh Arabic", "Scheherazade New", serif;
      font-size: 20px;
      line-height: 2.1;
      margin-bottom: 10px;
    }}
    .chapter {{
      background: #e6f3ed;
      border-left: 5px solid var(--sunnah-green);
      padding: 12px 18px;
      margin: 24px 0 12px;
      border-radius: 0 8px 8px 0;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 16px;
      flex-wrap: wrap;
    }}
    [data-theme="dark"] .chapter {{
      background: #22382f;
      border-left-color: #52d69a;
    }}
    .echapno, .achapno {{ font-weight: 700; color: var(--sunnah-green-dark); }}
    .englishchapter {{ font-weight: 700; font-size: 16px; flex: 1; }}
    .arabicchapter {{
      font-family: "Noto Naskh Arabic", "Scheherazade New", serif;
      font-size: 21px;
      font-weight: 700;
      flex: 1;
      text-align: right;
    }}
    .echapintro, .achapintro {{
      background: var(--bg-card);
      border: 1px dashed var(--border-soft);
      border-radius: 6px;
      padding: 10px 16px;
      margin-bottom: 14px;
      font-size: 14px;
    }}
    .achapintro {{
      font-family: "Noto Naskh Arabic", "Scheherazade New", serif;
      font-size: 19px;
      line-height: 2;
    }}

    .actualHadithContainer {{
      background: var(--bg-card);
      border: 1px solid var(--border-soft);
      border-radius: 8px;
      margin-bottom: 18px;
      overflow: hidden;
      box-shadow: 0 1px 3px rgba(0,0,0,0.08);
    }}
    .hadith_reference_sticky {{
      background: rgba(56, 178, 135, 0.12);
      border-bottom: 1px solid var(--border-soft);
      padding: 6px 18px;
      font-size: 12px;
      font-weight: 700;
      color: var(--sunnah-green-dark);
    }}
    .hadithTextContainers {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 0;
    }}
    @media (max-width: 860px) {{
      .hadithTextContainers {{ grid-template-columns: 1fr; }}
    }}
    .englishcontainer {{
      padding: 18px 22px;
      border-right: 1px solid var(--border-soft);
      font-size: 15px;
    }}
    @media (max-width: 860px) {{
      .englishcontainer {{
        border-right: none;
        border-bottom: 1px solid var(--border-soft);
      }}
    }}
    .hadith_narrated {{
      font-weight: 700;
      color: var(--sunnah-green-dark);
      margin-bottom: 8px;
    }}
    .arabic_hadith_full {{
      padding: 18px 22px;
      font-family: "Noto Naskh Arabic", "Scheherazade New", "Traditional Arabic", serif;
      font-size: 22px;
      line-height: 2.15;
      text-align: right;
    }}

    .noted-span {{
      cursor: help;
      border-radius: 3px;
      padding: 0 2px;
      transition: background-color 0.15s ease;
    }}
    .noted-span[data-lang="en"] {{
      border-bottom: 2px solid var(--note-underline-en);
    }}
    .noted-span[data-lang="en"]:hover {{
      background-color: var(--note-hover-bg-en);
    }}
    .noted-span[data-lang="ar"] {{
      border-bottom: 2px solid var(--note-underline-ar);
    }}
    .noted-span[data-lang="ar"]:hover {{
      background-color: var(--note-hover-bg-ar);
    }}

    .bottomItems {{
      background: rgba(255, 255, 255, 0.02);
      border-top: 1px solid var(--border-soft);
      padding: 10px 18px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 10px;
      font-size: 12.5px;
      color: var(--text-muted);
    }}
    .hadith_reference td {{ padding: 2px 6px 2px 0; }}
    .note_count_badge {{
      background: rgba(56, 178, 135, 0.18);
      color: var(--sunnah-green-dark);
      padding: 3px 10px;
      border-radius: 12px;
      font-weight: 600;
      border: 1px solid rgba(56, 178, 135, 0.35);
    }}
    .note_count_badge.note_count_warn {{
      background: var(--warn-bg);
      color: var(--warn-text);
      border-color: var(--warn-border);
    }}

    #noteTooltip {{
      position: fixed;
      z-index: 9999;
      width: min(860px, calc(100vw - 32px));
      max-width: calc(100vw - 32px);
      max-height: calc(100vh - 32px);
      overflow-y: auto;
      background: #102a43;
      color: #f0f4f8;
      border: 1px solid #486581;
      border-radius: 8px;
      padding: 14px 18px;
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.35);
      font-size: 14px;
      line-height: 1.55;
      pointer-events: none;
      opacity: 0;
      transform: translateY(4px);
      transition: opacity 0.14s ease, transform 0.14s ease;
      display: none;
    }}
    #noteTooltip.visible {{
      display: block;
      opacity: 1;
      transform: translateY(0);
    }}
    #noteTooltip.tooltip-ar {{
      direction: rtl;
      text-align: right;
      font-family: "Noto Naskh Arabic", "Scheherazade New", serif;
      font-size: 18px;
      line-height: 1.85;
      background: #0f3d30;
      border-color: #34d399;
    }}
    .tooltip-meta {{
      font-size: 11.5px;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      opacity: 0.85;
      margin-bottom: 6px;
      font-family: "Segoe UI", Arial, sans-serif;
      direction: ltr;
      text-align: left;
    }}
  </style>
</head>
<body data-theme="dark">
  <div id="header">
    <div class="header-inner">
      <div class="brand-title">Sunnah.com — Ṣaḥīḥ al-Bukhārī (Annotated with Itḥāf al-Qārī)</div>
      <div class="top-links">
        <a href="https://quran.com">Qur'an</a>
        <a href="https://sunnah.com">Sunnah.com</a>
        <button type="button" class="theme-btn" id="themeToggle">Toggle Light/Dark</button>
      </div>
    </div>
  </div>

  <div class="crumbs">
    <a href="#top">Home</a> &raquo; Ṣaḥīḥ al-Bukhārī &raquo; Book {book_num}: {html_lib.escape(book_title_en)}
  </div>

  <div class="page-shell" id="top">
    <div class="book_info">
      <div>
        <div class="book_page_english_name">Book {book_num}: {html_lib.escape(book_title_en)}</div>
        <div style="font-size: 13px; color: var(--text-muted);">Hover over underlined phrases to read commentary from <em>Itḥāf al-Qārī</em></div>
      </div>
      <div class="legend-bar">
        <span class="legend-item"><span class="sample-en">English note</span> (hover English)</span>
        <span class="legend-item"><span class="sample-ar">تعليق عربي</span> (hover Arabic)</span>
      </div>
      <div class="book_page_arabic_name arabic" dir="rtl">{html_lib.escape(book_title_ar)}</div>
    </div>

    <div class="AllHadith">
      {body_content}
    </div>
  </div>

  <div id="noteTooltip" role="tooltip"></div>

  <script>
    const NOTES_DATA = {notes_json};

    (function() {{
      const tooltip = document.getElementById("noteTooltip");
      const themeBtn = document.getElementById("themeToggle");

      themeBtn.addEventListener("click", () => {{
        const cur = document.body.getAttribute("data-theme");
        document.body.setAttribute("data-theme", cur === "dark" ? "light" : "dark");
      }});

      function positionTooltip(e) {{
        const pad = 16;
        const margin = 16;
        const rect = tooltip.getBoundingClientRect();
        const availW = window.innerWidth - margin * 2;
        const availH = window.innerHeight - margin * 2;

        let x = e.clientX + pad;
        if (x + rect.width > window.innerWidth - margin) {{
          x = e.clientX - rect.width - pad;
        }}
        if (x < margin) {{
          x = Math.max(margin, (window.innerWidth - Math.min(rect.width, availW)) / 2);
        }}

        let y = e.clientY + pad;
        if (y + rect.height > window.innerHeight - margin) {{
          y = e.clientY - rect.height - pad;
        }}
        if (y < margin) {{
          y = margin;
        }}
        if (rect.height >= availH) {{
          y = margin;
        }}

        tooltip.style.left = Math.round(x) + "px";
        tooltip.style.top = Math.round(y) + "px";
      }}

      document.addEventListener("mouseover", (e) => {{
        const target = e.target.closest(".noted-span");
        if (!target) return;

        const noteId = target.getAttribute("data-note");
        const lang = target.getAttribute("data-lang") || "en";
        const info = NOTES_DATA[noteId];
        if (!info) return;

        const isAr = lang === "ar";
        const text = isAr
          ? (info.commentary_ar || info.commentary_en)
          : (info.commentary_en || info.commentary_ar);
        const lemma = isAr ? info.lemma_ar : info.lemma_en;
        const pg = info.page_num ? ` • p. ${{info.page_num}}` : "";

        tooltip.className = isAr ? "visible tooltip-ar" : "visible";
        tooltip.innerHTML = `
          <div class="tooltip-meta">${{isAr ? "Arabic Commentary" : "English Commentary"}} [${{noteId}}${{pg}}]${{lemma ? " — " + lemma : ""}}</div>
          <div>${{text}}</div>
        `;
        positionTooltip(e);
      }});

      document.addEventListener("mousemove", (e) => {{
        if (tooltip.classList.contains("visible")) {{
          positionTooltip(e);
        }}
      }});

      document.addEventListener("mouseout", (e) => {{
        const target = e.target.closest(".noted-span");
        if (!target) return;
        const related = e.relatedTarget && e.relatedTarget.closest ? e.relatedTarget.closest(".noted-span") : null;
        if (!related) {{
          tooltip.className = "";
          tooltip.innerHTML = "";
        }}
      }});
    }})();
  </script>
</body>
</html>
"""
    Path(output_html_path).write_text(full_html, encoding="utf-8")
    print(f"Generated HTML: {output_html_path} ({len(notes_map)} notes indexed)")


def main():
    parser = argparse.ArgumentParser(description="Convert Ahaadeeth/Commentary XLSX to Sunnah.com-styled interactive HTML.")
    parser.add_argument("xlsx_file", help="Path to input .xlsx workbook")
    parser.add_argument("-o", "--output", default="bukhari_book01_annotated.html", help="Output .html path")
    parser.add_argument("-t", "--template-html", default=None, help="Optional reference Sunnah.com HTML file")
    args = parser.parse_args()

    xls = pd.ExcelFile(args.xlsx_file)
    if "Ahaadeeth" not in xls.sheet_names or "Commentary" not in xls.sheet_names:
        print(f"Error: Expected 'Ahaadeeth' and 'Commentary' sheets, found {xls.sheet_names}", file=sys.stderr)
        sys.exit(1)

    df_ah = pd.read_excel(args.xlsx_file, sheet_name="Ahaadeeth")
    df_cm = pd.read_excel(args.xlsx_file, sheet_name="Commentary")
    render_sunnah_html(df_ah, df_cm, args.output, args.template_html)


if __name__ == "__main__":
    main()
