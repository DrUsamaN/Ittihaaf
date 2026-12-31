#!/usr/bin/env python3
"""
Merge all CSV files in the same folder starting with 'ahaadeeth' into one CSV,
and all CSV files starting with 'commentary' into one CSV.
Files are merged in alphabetical order, keeping the header row only from the first file.
"""

from pathlib import Path
import sys


def merge_csv_group(folder: Path, prefix: str, output_name: str) -> None:
    output_path = folder / output_name
    # Find matching CSV files in alphabetical order, excluding the output file itself
    files = sorted(
        (
            f for f in folder.iterdir()
            if f.is_file()
            and f.suffix.lower() == ".csv"
            and f.name.lower().startswith(prefix.lower())
            and f.resolve() != output_path.resolve()
        ),
        key=lambda p: p.name.lower(),
    )

    if not files:
        print(f"[{prefix}] No matching CSV files found in {folder}.")
        return

    print(f"[{prefix}] Merging {len(files)} file(s) -> {output_name}:")
    total_data_rows = 0

    with output_path.open("w", encoding="utf-8", newline="") as out_f:
        for idx, csv_file in enumerate(files):
            print(f"  {idx + 1}. {csv_file.name}")
            with csv_file.open("r", encoding="utf-8-sig", newline="") as in_f:
                lines = in_f.readlines()

            if not lines:
                continue

            if idx == 0:
                # Keep header from the first file
                out_f.writelines(lines)
                total_data_rows += max(0, len(lines) - 1)
            else:
                # Skip the header line (first line) on subsequent files
                data_lines = lines[1:]
                out_f.writelines(data_lines)
                total_data_rows += len(data_lines)

            # Ensure newline separation if a file didn't end with a newline
            if not lines[-1].endswith(("\n", "\r")):
                out_f.write("\n")

    print(f"  Done! Wrote {total_data_rows} data rows to {output_path.name}\n")


def main() -> None:
    folder = Path(__file__).resolve().parent
    merge_csv_group(folder, "ahaadeeth", "ahaadeeth.csv")
    merge_csv_group(folder, "commentary", "commentary.csv")


if __name__ == "__main__":
    main()
