#!/usr/bin/env python3
"""
04_csv_to_styled_xlsx.py
Converts raw UTF-8 `ahaadeeth.csv` and `commentary.csv` into your fully styled
two-sheet Excel workbook (.xlsx) locally—zero tokens spent on openpyxl styling!
"""
import argparse
import pandas as pd
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.formatting.rule import CellIsRule
from openpyxl.utils import get_column_letter

HEADER_FILL = PatternFill(start_color="2B3A42", end_color="2B3A42", fill_type="solid")
HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
ZEBRA_FILL = PatternFill(start_color="F9FAFB", end_color="F9FAFB", fill_type="solid")
WHITE_FILL = PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")
GREEN_FILL = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
GREEN_FONT = Font(name="Calibri", size=10, bold=True, color="166534")
AMBER_FILL = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")
AMBER_FONT = Font(name="Calibri", size=10, bold=True, color="92400E")
THIN_SIDE = Side(style="thin", color="D0D7DE")
CELL_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)

FONT_PROSE = Font(name="Calibri", size=10, color="1F2937")
FONT_MONO = Font(name="Consolas", size=9.5, color="1F2937")
ALIGN_LEFT = Alignment(horizontal="left", vertical="top", wrap_text=True)
ALIGN_RIGHT = Alignment(horizontal="right", vertical="top", wrap_text=True, readingOrder=2)
ALIGN_CENTER = Alignment(horizontal="center", vertical="top", wrap_text=True)


def style_sheet(ws, df, rtl_cols, center_cols, mono_cols, status_col, widths):
    headers = list(df.columns)
    ws.append(headers)

    for c_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=c_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = CELL_BORDER
    ws.row_dimensions[1].height = 28

    for r_idx, row in enumerate(df.itertuples(index=False), start=2):
        ws.append(list(row))
        fill = ZEBRA_FILL if r_idx % 2 == 0 else WHITE_FILL
        for c_idx, col_name in enumerate(headers, start=1):
            cell = ws.cell(row=r_idx, column=c_idx)
            cell.border = CELL_BORDER
            cell.fill = fill
            cell.font = FONT_MONO if col_name in mono_cols else FONT_PROSE
            if col_name in rtl_cols:
                cell.alignment = ALIGN_RIGHT
            elif col_name in center_cols:
                cell.alignment = ALIGN_CENTER
            else:
                cell.alignment = ALIGN_LEFT

            if col_name == status_col:
                if cell.value == "Clean":
                    cell.fill, cell.font = GREEN_FILL, GREEN_FONT
                elif cell.value == "Adjusted / Fixed":
                    cell.fill, cell.font = AMBER_FILL, AMBER_FONT

        ws.row_dimensions[r_idx].height = 55

    for idx, col_name in enumerate(headers, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = widths.get(col_name, 20)

    if status_col in headers:
        col_letter = get_column_letter(headers.index(status_col) + 1)
        rng = f"{col_letter}2:{col_letter}{len(df) + 1}"
        dv = DataValidation(type="list", formula1='"Clean,Adjusted / Fixed,Needs Review"', allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(rng)
        ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Clean"'], fill=GREEN_FILL, font=GREEN_FONT))
        ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Adjusted / Fixed"'], fill=AMBER_FILL, font=AMBER_FONT))

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(df) + 1}"


def build_workbook(ahaadeeth_csv: str, commentary_csv: str, out_xlsx: str):
    wb = openpyxl.Workbook()

    df1 = pd.read_csv(ahaadeeth_csv, dtype=str, keep_default_na=False)
    ws1 = wb.active
    ws1.title = "Ahaadeeth"
    style_sheet(
        ws1, df1,
        rtl_cols={"text_ar", "text_ar_inline"},
        center_cols={"entry_type", "book_num", "ch_num", "hadith_num", "page_num", "status"},
        mono_cols={"record_id", "text_ar_inline", "text_en_inline"},
        status_col="status",
        widths={
            "record_id": 18, "entry_type": 16, "book_num": 10, "ch_num": 9, "hadith_num": 11,
            "text_ar": 35, "text_ar_inline": 55, "text_en": 35, "text_en_inline": 55,
            "atraf_refs": 22, "page_num": 10, "status": 16, "issues_and_fixes": 30,
        },
    )

    df2 = pd.read_csv(commentary_csv, dtype=str, keep_default_na=False)
    ws2 = wb.create_sheet(title="Commentary")
    style_sheet(
        ws2, df2,
        rtl_cols={"lemma_ar", "commentary_ar"},
        center_cols={"comment_id", "hadith_id", "page_num", "status"},
        mono_cols={"comment_id", "hadith_id"},
        status_col="status",
        widths={
            "comment_id": 14, "hadith_id": 18, "lemma_ar": 32, "lemma_en": 32,
            "commentary_ar": 55, "commentary_en": 55, "page_num": 10, "status": 16,
        },
    )

    wb.save(out_xlsx)
    print(f"Saved styled workbook: {out_xlsx}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Convert CSV files to styled Sahih al-Bukhari XLSX.")
    parser.add_argument("--ahaadeeth", required=True, help="Path to ahaadeeth.csv")
    parser.add_argument("--commentary", required=True, help="Path to commentary.csv")
    parser.add_argument("--out", default="output_styled.xlsx", help="Output .xlsx filename")
    args = parser.parse_args()
    build_workbook(args.ahaadeeth, args.commentary, args.out)
