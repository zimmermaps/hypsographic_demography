"""Extract country rows from the official WorldPop Global 2 source workbook."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("workbook", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--countries", nargs="+", default=["ETH", "MEX", "CHN", "KEN", "IRN", "COL", "YEM", "AFG"])
    a = p.parse_args()
    # R2025A v1 has two grouped heading rows followed by its field-name row.
    # Read from row 3 so pandas sees the actual column names (including
    # ISOAlpha) while preserving the original workbook's field labels.
    sheets = pd.read_excel(a.workbook, sheet_name=None, dtype=str, header=2)
    frames = []
    wanted = {x.upper() for x in a.countries}
    for sheet, frame in sheets.items():
        if frame.empty:
            continue
        frame = frame.copy()
        frame.insert(0, "source_sheet", sheet)
        # Search all text columns because workbook layouts can vary by release.
        iso_cols = [c for c in frame if "iso" in str(c).lower() or "alpha" in str(c).lower()]
        if iso_cols:
            mask = frame[iso_cols].fillna("").apply(lambda col: col.str.upper().isin(wanted)).any(axis=1)
            frames.append(frame.loc[mask])
        else:
            country_cols = [c for c in frame if "country" in str(c).lower() or "territory" in str(c).lower()]
            if country_cols:
                mask = frame[country_cols].fillna("").apply(
                    lambda col: col.str.upper().isin(wanted)).any(axis=1)
                frames.append(frame.loc[mask])
    if not frames or not any(len(frame) for frame in frames):
        raise ValueError("Could not identify target country rows. Inspect workbook sheets and columns manually.")
    out = pd.concat(frames, ignore_index=True, sort=False)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(a.output, index=False)
    print(f"Wrote {len(out)} matching rows from {len(sheets)} workbook sheets to {a.output}")


if __name__ == "__main__":
    main()
