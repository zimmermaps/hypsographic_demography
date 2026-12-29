#!/usr/bin/env python3
"""Summarize matched WorldPop Global 2 unit areas and within-unit age shares.

Uses the official G2 boundary GeoPackage and country-level R2025A age-band
rasters. Polygon IDs are rasterized to the exact population grid using GDAL;
unit areas are measured in the WGS84 / NSIDC EASE-Grid 2.0 Global equal-area
CRS (EPSG:6933). The raster diagnostic describes the released estimates only;
it does not establish their accuracy or undocumented allocation method.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

AGE_CODES = {
    "youth": ["00", "01", "05", "10"],
    "working": [f"{n:02d}" for n in range(15, 65, 5)],
    "older": [f"{n:02d}" for n in range(65, 95, 5)],
}


def run(args: list[str], env: dict[str, str]) -> None:
    result = subprocess.run(args, check=False, env=env, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"Command failed: {' '.join(args)}\n{result.stderr}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--iso3", required=True)
    p.add_argument("--year", type=int, required=True)
    p.add_argument("--boundary", type=Path, required=True)
    p.add_argument("--layer", required=True)
    p.add_argument("--id-field", default="IDX")
    p.add_argument("--raster-root", type=Path, required=True)
    p.add_argument("--output-dir", type=Path, required=True)
    p.add_argument("--proj-data", type=Path, default=Path("/opt/homebrew/opt/proj/share/proj"))
    a = p.parse_args()
    iso = a.iso3.upper()
    output = a.output_dir
    output.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PROJ_DATA"] = str(a.proj_data)
    age_paths = {
        group: [a.raster_root / f"{iso.lower()}_t_{code}_{a.year}_CN_1km_R2025A_UA_v1.tif"
                for code in codes]
        for group, codes in AGE_CODES.items()
    }
    missing = [str(q) for group in age_paths.values() for q in group if not q.is_file()]
    if missing:
        p.error("Missing WorldPop age rasters: " + ", ".join(missing))

    with rasterio.open(age_paths["youth"][0]) as src:
        crs, transform, width, height = src.crs, src.transform, src.width, src.height
        bounds = src.bounds
        profile = src.profile.copy()
    if crs is None or crs.to_epsg() != 4326:
        p.error(f"Expected EPSG:4326 source raster; found {crs}")

    id_raster = output / f"{iso}_{a.year}_unit_ids.tif"
    id_raster.unlink(missing_ok=True)
    rasterize = [
        "gdal_rasterize", "-q", "-a", a.id_field, "-ot", "Int64",
        "-init", "0", "-a_nodata", "0", "-te", *(f"{v:.12f}" for v in bounds),
        "-ts", str(width), str(height), "-l", a.layer, str(a.boundary), str(id_raster),
    ]
    run(rasterize, env)
    with rasterio.open(id_raster) as src:
        if (src.crs != crs or (src.width, src.height) != (width, height)
                or not np.allclose(tuple(src.transform), tuple(transform), rtol=0, atol=1e-10)):
            raise ValueError("Rasterized unit IDs do not match the WorldPop grid")
        unit_ids = src.read(1)

    groups = {label: np.zeros((height, width), dtype=np.float64) for label in AGE_CODES}
    valid = np.zeros((height, width), dtype=bool)
    for label, paths in age_paths.items():
        for path in paths:
            with rasterio.open(path) as src:
                if (src.crs, src.transform, src.width, src.height) != (crs, transform, width, height):
                    raise ValueError(f"Age raster does not match the template grid: {path}")
                band = src.read(1, masked=True)
                groups[label] += band.filled(0).astype(np.float64)
                valid |= ~np.ma.getmaskarray(band)
    total = groups["youth"] + groups["working"] + groups["older"]
    wp_valid = valid & np.isfinite(total) & (total > 0)
    valid = wp_valid & (unit_ids != 0)
    id_values = unit_ids[valid].astype(np.int64, copy=False)
    unique_ids, inverse = np.unique(id_values, return_inverse=True)
    n = unique_ids.size
    pop = total[valid]
    cell_rows = []
    unit_totals = np.bincount(inverse, weights=pop, minlength=n)
    cell_counts = np.bincount(inverse, minlength=n)
    for group in ("youth", "older"):
        shares = groups[group][valid] / pop
        sum_share = np.bincount(inverse, weights=shares, minlength=n)
        sum_sq = np.bincount(inverse, weights=shares * shares, minlength=n)
        means = sum_share / cell_counts
        variances = np.maximum(0, sum_sq / cell_counts - means * means)
        mins = np.full(n, np.inf)
        maxs = np.full(n, -np.inf)
        np.minimum.at(mins, inverse, shares)
        np.maximum.at(maxs, inverse, shares)
        weighted_mean = np.bincount(inverse, weights=shares * pop, minlength=n) / unit_totals
        for i, uid in enumerate(unique_ids):
            row = cell_rows[i] if i < len(cell_rows) else {"admin_id": int(uid)}
            row.update({
                f"{group}_share_population_weighted_percent": 100 * weighted_mean[i],
                f"{group}_within_unit_cell_sd_pp": 100 * np.sqrt(variances[i]),
                f"{group}_within_unit_cell_range_pp": 100 * (maxs[i] - mins[i]),
            })
            if i == len(cell_rows):
                row["valid_cells"] = int(cell_counts[i])
                row["population"] = float(unit_totals[i])
                cell_rows.append(row)
            else:
                cell_rows[i] = row
    diagnostic = pd.DataFrame(cell_rows)
    unit_file = output / f"{iso}_{a.year}_admin_unit_age_share_diagnostic.csv"
    diagnostic.to_csv(unit_file, index=False)

    area_csv = output / f"{iso}_unit_areas_km2.csv"
    area_csv.unlink(missing_ok=True)
    sql = (f"SELECT {a.id_field} AS admin_id, "
           f"ST_Area(ST_Transform(geom, 6933))/1000000.0 AS area_km2 FROM {a.layer}")
    run(["ogr2ogr", "-f", "CSV", "-overwrite", str(area_csv), str(a.boundary),
         "-dialect", "SQLite", "-sql", sql], env)
    areas = pd.read_csv(area_csv)
    summary = {"iso3": iso, "year": a.year, "boundary_feature_count": int(len(areas)),
               "units_with_positive_population": int(len(diagnostic)),
               "units_without_positive_population_or_raster_cells": int(len(areas) - len(diagnostic)),
               "cells": int(diagnostic.valid_cells.sum()),
               "population": float(diagnostic.population.sum()),
               "worldpop_valid_cells": int(np.count_nonzero(wp_valid)),
               "worldpop_population_on_valid_cells": float(np.sum(total[wp_valid])),
               "worldpop_cells_unassigned_to_boundary": int(np.count_nonzero(wp_valid & (unit_ids == 0))),
               "worldpop_population_unassigned_to_boundary": float(np.sum(total[wp_valid & (unit_ids == 0)])),
               "worldpop_population_coverage_percent": float(
                   100 * np.sum(total[valid]) / np.sum(total[wp_valid])),
               "unit_area_km2_median": float(areas.area_km2.median()),
               "unit_area_km2_q25": float(areas.area_km2.quantile(.25)),
               "unit_area_km2_q75": float(areas.area_km2.quantile(.75)),
               "unit_area_km2_min": float(areas.area_km2.min()),
               "unit_area_km2_max": float(areas.area_km2.max()),
               "boundary_area_file": str(area_csv), "unit_diagnostic_file": str(unit_file),
               "allocation_interpretation": "Released-raster within-unit variation only; not accuracy or model-method validation."}
    for group in ("youth", "older"):
        summary[f"{group}_within_unit_cell_sd_pp_population_weighted_mean"] = float(
            np.average(diagnostic[f"{group}_within_unit_cell_sd_pp"], weights=diagnostic.population))
        summary[f"{group}_within_unit_range_pp_population_weighted_median"] = float(
            diagnostic.sort_values(f"{group}_within_unit_cell_range_pp").iloc[
                np.searchsorted(np.cumsum(diagnostic.sort_values(f"{group}_within_unit_cell_range_pp").population),
                                diagnostic.population.sum() / 2)
            ][f"{group}_within_unit_cell_range_pp"])
    (output / f"{iso}_{a.year}_within_unit_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
