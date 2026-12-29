#!/usr/bin/env python3
"""Combine per-country WorldPop Global 2 boundary diagnostic summaries."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = []
    for path in sorted(args.input_dir.glob("*_within_unit_summary.json")):
        item = json.loads(path.read_text())
        rows.append({
            "iso3": item["iso3"],
            "year": item["year"],
            "boundary_feature_count": item["boundary_feature_count"],
            "units_with_positive_population": item["units_with_positive_population"],
            "units_without_positive_population_or_raster_cells": item["units_without_positive_population_or_raster_cells"],
            "valid_cells_matched_to_boundary": item["cells"],
            "worldpop_valid_cells": item["worldpop_valid_cells"],
            "worldpop_population_coverage_percent": item["worldpop_population_coverage_percent"],
            "unit_area_km2_median": item["unit_area_km2_median"],
            "unit_area_km2_q25": item["unit_area_km2_q25"],
            "unit_area_km2_q75": item["unit_area_km2_q75"],
            "unit_area_km2_min": item["unit_area_km2_min"],
            "unit_area_km2_max": item["unit_area_km2_max"],
            "youth_within_unit_cell_sd_pp_population_weighted_mean": item["youth_within_unit_cell_sd_pp_population_weighted_mean"],
            "older_within_unit_cell_sd_pp_population_weighted_mean": item["older_within_unit_cell_sd_pp_population_weighted_mean"],
            "youth_within_unit_range_pp_population_weighted_median": item["youth_within_unit_range_pp_population_weighted_median"],
            "older_within_unit_range_pp_population_weighted_median": item["older_within_unit_range_pp_population_weighted_median"],
        })
    if not rows:
        parser.error(f"No *_within_unit_summary.json files found in {args.input_dir}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).sort_values(["iso3", "year"]).to_csv(args.output, index=False)
    print(f"Wrote {len(rows)} country-year summaries to {args.output}")


if __name__ == "__main__":
    main()
