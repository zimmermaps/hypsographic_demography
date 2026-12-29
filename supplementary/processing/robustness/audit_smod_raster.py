#!/usr/bin/env python3
"""Audit observed GHS-SMOD values and optionally verify a recoded raster.

The official source-to-analysis crosswalk is read from the archived CSV. The
script reports observed pixel counts by source code and flags any unexpected
values. If a recoded raster is supplied, provide its numeric values for each
analysis group with repeated --group-value LABEL=VALUE arguments; the script
checks the mapping pixel-by-pixel on the exact same grid.
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path

import numpy as np
import rasterio


def parse_group_value(value: str) -> tuple[str, int]:
    label, sep, code = value.partition("=")
    if not sep or not label:
        raise argparse.ArgumentTypeError("Use ANALYSIS_GROUP=INTEGER_CODE")
    try:
        return label, int(code)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Group output code must be an integer") from exc


def grid_signature(src):
    return src.crs, src.transform, src.width, src.height


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-raster", type=Path, required=True,
                   help="Original GHS-SMOD R2023A Level-2 code raster")
    p.add_argument("--crosswalk", type=Path,
                   default=Path(__file__).resolve().parents[2] / "tables/ghs_smod_r2023a_crosswalk.csv")
    p.add_argument("--recoded-raster", type=Path,
                   help="Optional raster produced by the analysis recoding step")
    p.add_argument("--group-value", action="append", type=parse_group_value, default=[],
                   help="Recoded-raster value as ANALYSIS_GROUP=INTEGER; repeat for each group")
    p.add_argument("--summary", type=Path, required=True)
    a = p.parse_args()

    with a.crosswalk.open(newline="", encoding="utf-8") as handle:
        crosswalk = {int(row["source_code"]): row for row in csv.DictReader(handle)}
    counts: Counter[int] = Counter()
    unknown: Counter[int] = Counter()
    nodata_count = 0
    water_count = 0
    excluded_output_cells = 0
    mismatch = 0
    compared = 0
    group_codes = dict(a.group_value)
    if len(group_codes) != len(a.group_value):
        p.error("Do not repeat analysis group labels")
    if a.recoded_raster:
        needed = {row["analysis_group"] for row in crosswalk.values()
                  if row["action"] != "exclude"}
        if set(group_codes) != needed:
            p.error(f"Supply --group-value for each retained group: {sorted(needed)}")
        if len(set(group_codes.values())) != len(group_codes):
            p.error("Each analysis group must map to a unique output code")

    with rasterio.open(a.source_raster) as source:
        recoded = rasterio.open(a.recoded_raster) if a.recoded_raster else None
        try:
            if recoded and grid_signature(source) != grid_signature(recoded):
                raise ValueError("Source and recoded rasters must have identical grids")
            for _, window in source.block_windows(1):
                raw_ma = source.read(1, window=window, masked=True)
                # Convert before filling so integer source rasters can use NaN
                # for masked pixels without a dtype error.
                raw = raw_ma.astype("float64").filled(np.nan)
                nodata_count += int(np.count_nonzero(np.ma.getmaskarray(raw_ma) | (raw == -200)))
                water_count += int(np.count_nonzero(raw == 10))
                valid = np.isfinite(raw) & (raw != -200)
                values, frequencies = np.unique(raw[valid].astype("int64"), return_counts=True)
                for value, count in zip(values, frequencies):
                    counts[int(value)] += int(count)
                    if int(value) not in crosswalk:
                        unknown[int(value)] += int(count)
                if recoded:
                    mapped_source = np.zeros(raw.shape, dtype=bool)
                    expected = np.zeros(raw.shape, dtype=np.int32)
                    for source_code, row in crosswalk.items():
                        if row["action"] == "exclude":
                            continue
                        hit = valid & (raw == source_code)
                        mapped_source |= hit
                        expected[hit] = group_codes[row["analysis_group"]]
                    observed = recoded.read(1, window=window, masked=True)
                    recoded_valid = ~np.ma.getmaskarray(observed)
                    check = mapped_source & recoded_valid
                    mismatch += int(np.count_nonzero(check & (observed.data != expected)))
                    compared += int(np.count_nonzero(check))
                    mismatch += int(np.count_nonzero(mapped_source & ~recoded_valid))
                    excluded_source = valid & np.isin(raw, [code for code, row in crosswalk.items()
                                                            if row["action"] == "exclude"])
                    excluded_output_cells += int(np.count_nonzero(excluded_source & recoded_valid))
        finally:
            if recoded:
                recoded.close()

    total_land = sum(count for code, count in counts.items()
                     if code in crosswalk and crosswalk[code]["action"] != "exclude")
    a.summary.parent.mkdir(parents=True, exist_ok=True)
    with a.summary.open("w", newline="", encoding="utf-8") as handle:
        fields = ["source_code", "source_class", "analysis_group", "action",
                  "pixel_count", "share_of_retained_pixels_percent"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        all_codes = sorted(set(crosswalk) | set(unknown))
        for code in all_codes:
            row = crosswalk.get(code, {
                "source_class": "UNEXPECTED / not in official legend",
                "analysis_group": "Unmapped", "action": "unmapped",
            })
            count = counts.get(code, 0)
            writer.writerow({
                "source_code": code, "source_class": row["source_class"],
                "analysis_group": row["analysis_group"], "action": row["action"],
                "pixel_count": count,
                "share_of_retained_pixels_percent":
                    f"{100 * count / total_land:.6f}"
                    if total_land and row["action"] not in {"exclude", "unmapped"} else "",
            })
    print(f"Observed source codes: {sorted(counts)}")
    print(f"Retained cells: {total_land:,}")
    print(f"NoData cells omitted: {nodata_count:,}")
    print(f"Water cells omitted: {water_count:,}")
    print(f"Summary: {a.summary}")
    if unknown:
        raise ValueError(f"Unexpected source codes observed and recorded in the summary: {dict(unknown)}")
    if a.recoded_raster:
        print(f"Recoded pixels compared: {compared:,}; mismatches: {mismatch:,}")
        print(f"Excluded source cells retained as data: {excluded_output_cells:,}")
        if mismatch or excluded_output_cells:
            raise ValueError("Recoded raster does not match the supplied official crosswalk")


if __name__ == "__main__":
    main()
