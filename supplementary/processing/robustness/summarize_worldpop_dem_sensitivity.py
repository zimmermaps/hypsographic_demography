"""Compare WorldPop age and elevation-band summaries across aligned DEMs.

Use after cropping WorldPop 2025 age-group rasters and aggregating a finer DEM
to the identical grid. The script reports sensitivity, not DEM accuracy.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

BANDS = [("<500 m", None, 500), ("500--1,499 m", 500, 1500),
         ("1,500--2,499 m", 1500, 2500), ("2,500--3,499 m", 2500, 3500),
         ("≥3,500 m", 3500, None)]


def read(path: Path) -> tuple[np.ndarray, tuple]:
    with rasterio.open(path) as src:
        grid = (src.crs, src.transform, src.width, src.height)
        arr = src.read(1, masked=True).astype("float64").filled(np.nan)
    return arr, grid


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--population", type=Path, required=True, help="Total population, one selected year")
    p.add_argument("--youth", type=Path, required=True, help="Age 0--14 population")
    p.add_argument("--older", type=Path, required=True, help="Age 65+ population")
    p.add_argument("--dem", nargs=2, action="append", metavar=("LABEL", "RASTER"), required=True,
                   help="Repeat for baseline and alternative aligned DEMs")
    p.add_argument("--mask", type=Path, help="Optional aligned nonzero raster for the analysis subset")
    p.add_argument("--subset-label", default="all_cells")
    p.add_argument("--year", type=int, default=2025)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()

    pop, grid = read(a.population)
    youth, grid_y = read(a.youth)
    older, grid_o = read(a.older)
    if grid_y != grid or grid_o != grid:
        raise ValueError("Population and age rasters must share the exact grid")
    common = np.isfinite(pop) & np.isfinite(youth) & np.isfinite(older) & (pop > 0)
    if a.mask:
        mask, mask_grid = read(a.mask)
        if mask_grid != grid:
            raise ValueError("Mask does not share the population grid")
        common &= np.isfinite(mask) & (mask != 0)

    dems = {}
    for label, filename in a.dem:
        if label in dems:
            p.error(f"Duplicate DEM label: {label}")
        arr, dem_grid = read(Path(filename))
        if dem_grid != grid:
            raise ValueError(f"DEM {filename} does not share the population grid")
        dems[label] = arr
        common &= np.isfinite(arr)
    if len(dems) < 2:
        p.error("Provide a baseline DEM and at least one alternative")

    rows = []
    class_ids = np.zeros(pop.shape, dtype=np.int8)
    for i, (_, lower, upper) in enumerate(BANDS, start=1):
        if lower is None:
            class_ids[common & (dems[next(iter(dems))] < upper)] = i
        elif upper is None:
            class_ids[common & (dems[next(iter(dems))] >= lower)] = i
        else:
            class_ids[common & (dems[next(iter(dems))] >= lower) & (dems[next(iter(dems))] < upper)] = i
    base_label = next(iter(dems))
    base_classes = class_ids.copy()

    for label, dem in dems.items():
        zone_rows = {}
        for name, lower, upper in BANDS:
            cells = common.copy()
            if lower is not None:
                cells &= dem >= lower
            if upper is not None:
                cells &= dem < upper
            total = float(np.sum(pop[cells]))
            youth_count = float(np.sum(youth[cells]))
            older_count = float(np.sum(older[cells]))
            rows.append({"analysis_subset": a.subset_label, "year": a.year,
                         "dem_statistic": label, "elevation_band": name,
                         "valid_cells": int(np.count_nonzero(cells)),
                         "population": total, "population_share_percent": 100 * total / float(np.sum(pop[common])),
                         "youth_share_percent": 100 * youth_count / total if total else np.nan,
                         "older_share_percent": 100 * older_count / total if total else np.nan})
        for name, lower, upper in (("below_500_m", None, 500), ("1,500--3,499_m", 1500, 3500)):
            cells = common.copy()
            if lower is not None:
                cells &= dem >= lower
            if upper is not None:
                cells &= dem < upper
            total = float(np.sum(pop[cells]))
            youth_count = float(np.sum(youth[cells]))
            older_count = float(np.sum(older[cells]))
            zone_rows[name] = {"population": total,
                               "population_share_percent": 100 * total / float(np.sum(pop[common])),
                               "youth_share_percent": 100 * youth_count / total if total else np.nan,
                               "older_share_percent": 100 * older_count / total if total else np.nan}
            rows.append({"analysis_subset": a.subset_label, "year": a.year,
                         "dem_statistic": label, "elevation_band": name,
                         "valid_cells": int(np.count_nonzero(cells)), **zone_rows[name]})
        rows.append({"analysis_subset": a.subset_label, "year": a.year,
                     "dem_statistic": label, "elevation_band": "highland_minus_lowland",
                     "valid_cells": np.nan,
                     **{k: zone_rows["1,500--3,499_m"][k] - zone_rows["below_500_m"][k]
                        for k in ("population_share_percent", "youth_share_percent", "older_share_percent")}})
        if label != base_label:
            alt_classes = np.zeros(pop.shape, dtype=np.int8)
            for i, (_, lower, upper) in enumerate(BANDS, start=1):
                cells = common.copy()
                if lower is not None:
                    cells &= dem >= lower
                if upper is not None:
                    cells &= dem < upper
                alt_classes[cells] = i
            moved = common & (alt_classes != base_classes)
            rows.append({"analysis_subset": a.subset_label, "year": a.year,
                         "dem_statistic": f"{label}_vs_{base_label}",
                         "elevation_band": "cells_reclassified_vs_baseline",
                         "valid_cells": int(np.count_nonzero(moved)),
                         "population": float(np.sum(pop[moved])),
                         "population_share_percent": 100 * float(np.sum(pop[moved])) / float(np.sum(pop[common])),
                         "youth_share_percent": 100 * float(np.sum(youth[moved])) / float(np.sum(pop[moved])) if np.any(moved) else np.nan,
                         "older_share_percent": 100 * float(np.sum(older[moved])) / float(np.sum(pop[moved])) if np.any(moved) else np.nan})
    a.output.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(a.output, index=False)
    print(f"Wrote {len(rows)} summaries for {int(np.count_nonzero(common))} common valid cells to {a.output}")


if __name__ == "__main__":
    main()
