"""Compare elevation contrasts across aligned population and elevation rasters.

All inputs must be aligned to the exact master grid before use. Age rasters are
optional; if supplied, provide youth and older counts at both selected years.
Alternative population rasters yield total-population comparisons only.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio


def read(path: Path) -> tuple[np.ndarray, tuple]:
    with rasterio.open(path) as src:
        grid = (src.crs, src.transform, src.width, src.height)
        arr = src.read(1, masked=True).astype("float64").filled(np.nan)
    return arr, grid


def same_grid(a: tuple, b: tuple) -> bool:
    return (a[0] == b[0] and a[2:] == b[2:]
            and np.allclose(tuple(a[1]), tuple(b[1]), rtol=0, atol=1e-10))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dem", action="append", nargs=2, metavar=("LABEL", "RASTER"), required=True,
                   help="Repeat for each aligned elevation surface/statistic")
    p.add_argument("--wp-start", type=Path, required=True)
    p.add_argument("--wp-end", type=Path, required=True)
    p.add_argument("--alternative-start", type=Path)
    p.add_argument("--alternative-end", type=Path)
    p.add_argument("--start-year", type=int, required=True)
    p.add_argument("--end-year", type=int, required=True)
    p.add_argument("--youth-start", type=Path)
    p.add_argument("--youth-end", type=Path)
    p.add_argument("--older-start", type=Path)
    p.add_argument("--older-end", type=Path)
    p.add_argument("--mask", type=Path, help="Optional aligned raster; nonzero valid cells define the analysis subset")
    p.add_argument("--subset-label", default="all_cells", help="Name recorded in output, e.g. Ethiopia")
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    if a.end_year <= a.start_year:
        p.error("end-year must be later than start-year")
    if bool(a.alternative_start) != bool(a.alternative_end):
        p.error("Supply both alternative population years or neither")
    age_args = [a.youth_start, a.youth_end, a.older_start, a.older_end]
    if any(age_args) and not all(age_args):
        p.error("Supply all four youth/older rasters or none")
    wp_start, grid = read(a.wp_start)
    wp_end, grid_end = read(a.wp_end)
    if not same_grid(grid, grid_end):
        raise ValueError("WorldPop rasters must have identical grids")
    subset_mask = None
    if a.mask:
        subset_mask, mask_grid = read(a.mask)
        if not same_grid(mask_grid, grid):
            raise ValueError("Analysis mask does not match the WorldPop grid")
        subset_mask = np.isfinite(subset_mask) & (subset_mask != 0)
    layers = {"youth_start": a.youth_start, "youth_end": a.youth_end,
              "older_start": a.older_start, "older_end": a.older_end,
              "alternative_start": a.alternative_start, "alternative_end": a.alternative_end}
    data = {}
    for name, path in layers.items():
        if path:
            data[name], grid0 = read(path)
            if not same_grid(grid0, grid):
                raise ValueError(f"{name} does not match the WorldPop grid")
    dem_arrays = {}
    for dem_label, dem_file in a.dem:
        if dem_label in dem_arrays:
            p.error(f"Duplicate DEM label: {dem_label}")
        dem_arrays[dem_label], dem_grid = read(Path(dem_file))
        if not same_grid(dem_grid, grid):
            raise ValueError(f"DEM {dem_file} does not match the WorldPop grid")
    # Use the same valid cells for every DEM and population product so differing
    # NoData footprints cannot silently change the analysis sample.
    common_support = np.isfinite(wp_start) & np.isfinite(wp_end)
    if subset_mask is not None:
        common_support &= subset_mask
    for arr in data.values():
        common_support &= np.isfinite(arr)
    for dem in dem_arrays.values():
        common_support &= np.isfinite(dem)
    rows = []
    for dem_label, dem in dem_arrays.items():
        for source, start, end in [("WorldPop", wp_start, wp_end)]:
            zone_rows = summarize(dem_label, source, dem, start, end, data, a.start_year, a.end_year,
                                  common_support, a.subset_label)
            rows.extend(zone_rows)
            rows.append(contrast_row(dem_label, source, zone_rows))
        if "alternative_start" in data:
            zone_rows = summarize(dem_label, "Alternative", dem, data["alternative_start"],
                                  data["alternative_end"], data, a.start_year, a.end_year,
                                  common_support, a.subset_label)
            rows.extend(zone_rows)
            rows.append(contrast_row(dem_label, "Alternative", zone_rows))
    a.output.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(a.output, index=False)


def summarize(dem_label: str, source: str, dem: np.ndarray, pop_start: np.ndarray,
              pop_end: np.ndarray, data: dict, start_year: int, end_year: int,
              subset_mask: np.ndarray | None, subset_label: str) -> list[dict]:
    result = []
    for zone, lo, hi in (("below_500m", None, 500), ("1500_3499m", 1500, 3500)):
        mask = np.isfinite(dem) & np.isfinite(pop_start) & np.isfinite(pop_end)
        if subset_mask is not None:
            mask &= subset_mask
        if lo is not None:
            mask &= dem >= lo
        mask &= dem < hi
        start_total = float(np.sum(pop_start[mask]))
        end_total = float(np.sum(pop_end[mask]))
        row = {"analysis_subset": subset_label, "dem_statistic": dem_label,
               "population_product": source, "zone": zone,
               "start_year": start_year, "end_year": end_year,
               "valid_cell_count": int(np.count_nonzero(mask)),
               "population_start": start_total, "population_end": end_total,
               "growth_percent": 100 * (end_total / start_total - 1) if start_total > 0 else np.nan}
        if source == "WorldPop" and "youth_end" in data:
            youth_end = float(np.sum(data["youth_end"][mask]))
            older_end = float(np.sum(data["older_end"][mask]))
            row["youth_share_end_percent"] = 100 * youth_end / end_total if end_total else np.nan
            row["older_share_end_percent"] = 100 * older_end / end_total if end_total else np.nan
            row["youth_population_start"] = float(np.sum(data["youth_start"][mask]))
            row["older_population_start"] = float(np.sum(data["older_start"][mask]))
        result.append(row)
    return result


def contrast_row(dem_label: str, source: str, rows: list[dict]) -> dict:
    low, high = rows
    result = {"analysis_subset": low["analysis_subset"], "dem_statistic": dem_label,
              "population_product": source,
              "zone": "highland_minus_lowland", "start_year": low["start_year"],
              "end_year": low["end_year"]}
    for key in ("population_start", "population_end", "growth_percent",
                "youth_share_end_percent", "older_share_end_percent",
                "youth_population_start", "older_population_start"):
        if key in low and key in high:
            result[key] = high[key] - low[key]
    result["growth_contrast_pp"] = high["growth_percent"] - low["growth_percent"]
    return result


if __name__ == "__main__":
    main()
