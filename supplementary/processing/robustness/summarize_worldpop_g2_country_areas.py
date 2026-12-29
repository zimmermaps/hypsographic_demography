#!/usr/bin/env python3
"""Summarize polygon area distributions from per-country G2 area CSVs."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--area-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = []
    for path in sorted(args.area_dir.glob("*_unit_areas_km2.csv")):
        areas = pd.read_csv(path)["area_km2"].dropna()
        if areas.empty:
            continue
        rows.append({
            "iso3": path.name.split("_", 1)[0],
            "boundary_feature_count": len(areas),
            "median_area_km2": areas.median(),
            "q25_area_km2": areas.quantile(.25),
            "q75_area_km2": areas.quantile(.75),
            "min_area_km2": areas.min(),
            "max_area_km2": areas.max(),
        })
    if not rows:
        parser.error(f"No *_unit_areas_km2.csv files found in {args.area_dir}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(args.output, index=False)
    print(f"Wrote {len(rows)} boundary-area summaries to {args.output}")


if __name__ == "__main__":
    main()
