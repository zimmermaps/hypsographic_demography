"""Compare China 2020 age shares by elevation in ASPECT and WorldPop.

ASPECT is based on the same 2020 census content used by WorldPop in China,
but uses finer township inputs and a separately produced 100-m allocation.
This is therefore a cross-product allocation comparison, not independent
census validation. ASPECT rasters are assumed to be persons per hectare and
are converted to counts with spherical target-cell areas using the WGS84
authalic radius.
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


def read(path: Path) -> tuple[np.ndarray, tuple, rasterio.Affine]:
    with rasterio.open(path) as src:
        grid = (src.crs, src.transform, src.width, src.height)
        arr = src.read(1, masked=True).astype("float64").filled(np.nan)
        transform = src.transform
    return arr, grid, transform


def same_grid(a: tuple, b: tuple) -> bool:
    return (a[0] == b[0] and a[2:] == b[2:]
            and np.allclose(tuple(a[1]), tuple(b[1]), rtol=0, atol=1e-10))


def cell_areas_ha(transform: rasterio.Affine, height: int) -> np.ndarray:
    dx, dy = transform.a, transform.e
    x0, y0 = transform.c, transform.f
    areas = np.empty(height, dtype=np.float64)
    radius_m = 6_371_007.1809  # WGS84 authalic radius; preserves ellipsoid surface area
    dlon = np.deg2rad(abs(dx))
    for row in range(height):
        north = y0 + row * dy
        south = north + dy
        areas[row] = (radius_m ** 2 * dlon
                      * abs(np.sin(np.deg2rad(north)) - np.sin(np.deg2rad(south))) / 10000)
    return areas[:, None]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--worldpop-total", type=Path, required=True)
    p.add_argument("--worldpop-youth", type=Path, required=True)
    p.add_argument("--worldpop-older", type=Path, required=True)
    p.add_argument("--aspect-total-density", type=Path, required=True)
    p.add_argument("--aspect-youth-density", type=Path, required=True)
    p.add_argument("--aspect-older-density", type=Path, required=True)
    p.add_argument("--dem", type=Path, required=True, help="GMTED2010 mean aligned to the WorldPop grid")
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    paths = {"worldpop_total": a.worldpop_total, "worldpop_youth": a.worldpop_youth,
             "worldpop_older": a.worldpop_older, "aspect_total_density": a.aspect_total_density,
             "aspect_youth_density": a.aspect_youth_density,
             "aspect_older_density": a.aspect_older_density, "dem": a.dem}
    arrays, grid, transform = {}, None, None
    for key, path in paths.items():
        arr, current, affine = read(path)
        if grid is None:
            grid, transform = current, affine
        elif not same_grid(current, grid):
            raise ValueError(f"Input grid mismatch for {key}: {path}")
        arrays[key] = arr
    height = arrays["dem"].shape[0]
    area = cell_areas_ha(transform, height)
    aspect_total = arrays["aspect_total_density"] * area
    aspect_youth = arrays["aspect_youth_density"] * area
    aspect_older = arrays["aspect_older_density"] * area
    valid = (np.isfinite(arrays["dem"]) & np.isfinite(arrays["worldpop_total"])
             & np.isfinite(arrays["worldpop_youth"]) & np.isfinite(arrays["worldpop_older"])
             & np.isfinite(aspect_total) & np.isfinite(aspect_youth) & np.isfinite(aspect_older)
             & (arrays["worldpop_total"] > 0) & (aspect_total > 0))
    products = {
        "WorldPop Global 2 R2025A (2020)": (arrays["worldpop_total"], arrays["worldpop_youth"], arrays["worldpop_older"]),
        "China ASPECT 2020": (aspect_total, aspect_youth, aspect_older),
    }
    total_common = {name: float(np.sum(total[valid])) for name, (total, _, _) in products.items()}
    rows = []
    for name, (total, youth, older) in products.items():
        for band, low, high in BANDS:
            mask = valid.copy()
            if low is not None:
                mask &= arrays["dem"] >= low
            if high is not None:
                mask &= arrays["dem"] < high
            pop = float(np.sum(total[mask]))
            rows.append({"product": name, "elevation_band": band,
                         "valid_cells": int(np.count_nonzero(mask)), "population": pop,
                         "population_share_percent": 100 * pop / total_common[name] if total_common[name] else np.nan,
                         "youth_share_percent": 100 * float(np.sum(youth[mask])) / pop if pop else np.nan,
                         "older_share_percent": 100 * float(np.sum(older[mask])) / pop if pop else np.nan,
                         "common_support_cells": int(np.count_nonzero(valid)),
                         "common_support_population": total_common[name]})
        for band, low, high in (("below_500_m", None, 500), ("1,500--3,499_m", 1500, 3500)):
            mask = valid.copy()
            if low is not None:
                mask &= arrays["dem"] >= low
            if high is not None:
                mask &= arrays["dem"] < high
            pop = float(np.sum(total[mask]))
            rows.append({"product": name, "elevation_band": band,
                         "valid_cells": int(np.count_nonzero(mask)), "population": pop,
                         "population_share_percent": 100 * pop / total_common[name] if total_common[name] else np.nan,
                         "youth_share_percent": 100 * float(np.sum(youth[mask])) / pop if pop else np.nan,
                         "older_share_percent": 100 * float(np.sum(older[mask])) / pop if pop else np.nan,
                         "common_support_cells": int(np.count_nonzero(valid)),
                         "common_support_population": total_common[name]})

    table = pd.DataFrame(rows)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(a.output, index=False)
    common_wp = total_common["WorldPop Global 2 R2025A (2020)"]
    common_aspect = total_common["China ASPECT 2020"]
    full_wp = float(np.nansum(np.where(arrays["worldpop_total"] > 0, arrays["worldpop_total"], np.nan)))
    summary = {
        "comparison": "China WorldPop Global 2 R2025A 2020 vs China ASPECT 2020, on shared WorldPop 1-km grid and common valid cells",
        "valid_cells": int(np.count_nonzero(valid)),
        "worldpop_population_on_common_support": common_wp,
        "worldpop_share_of_entire_china_raster_on_common_support_percent": 100 * common_wp / full_wp if full_wp else np.nan,
        "aspect_population_on_common_support": common_aspect,
        "note": "ASPECT and WorldPop use 2020 census content; this is an allocation/product comparison, not independent census validation.",
        "rows": rows,
    }
    summary_path = a.output.with_name(a.output.stem + "_summary.json")
    import json
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {a.output} and {summary_path}; common cells: {int(np.count_nonzero(valid))}")


if __name__ == "__main__":
    main()
