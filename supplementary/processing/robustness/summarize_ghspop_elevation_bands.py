#!/usr/bin/env python3
"""Summarize GHSL GHS-POP totals on the GMTED2010 mean 30-arcsec grid.

The two population rasters are sampled onto the GMTED grid with nearest-neighbor
resampling, then summed over identical elevation bands and common valid support.
This is a population-product sensitivity analysis, not independent validation.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.windows import Window, transform as window_transform
from rasterio.warp import reproject


BANDS = [
    ("<500 m", -np.inf, 500),
    ("500-1,499 m", 500, 1500),
    ("1,500-2,499 m", 1500, 2500),
    ("2,500-3,499 m", 2500, 3500),
    ("≥3,500 m", 3500, np.inf),
]


def aligned_band(src, dst_transform, dst_crs, window, width):
    height = int(window.height)
    out = np.full((height, width), np.nan, dtype=np.float32)
    reproject(
        source=rasterio.band(src, 1),
        destination=out,
        src_transform=src.transform,
        src_crs=src.crs,
        src_nodata=src.nodata,
        dst_transform=window_transform(window, dst_transform),
        dst_crs=dst_crs,
        dst_nodata=np.nan,
        resampling=Resampling.nearest,
        num_threads=2,
        init_dest_nodata=True,
    )
    return out


def summarize(pop_paths, dem_path, output_path, block_rows):
    accum = {p: {band[0]: 0.0 for band in BANDS} for p in pop_paths}
    valid_counts = {p: {band[0]: 0 for band in BANDS} for p in pop_paths}
    all_totals = {p: 0.0 for p in pop_paths}
    common_counts = {band[0]: 0 for band in BANDS}
    common_totals = {p: {band[0]: 0.0 for band in BANDS} for p in pop_paths}
    common_global = {p: 0.0 for p in pop_paths}
    common_global_cells = 0

    with rasterio.open(dem_path) as dem, ExitStack(pop_paths) as pops:
        w, h = dem.width, dem.height
        for row_off in range(0, h, block_rows):
            nrows = min(block_rows, h - row_off)
            win = Window(0, row_off, w, nrows)
            elev = dem.read(1, window=win, masked=True).astype(np.float32).filled(np.nan)
            grids = {p: aligned_band(ds, dem.transform, dem.crs, win, w) for p, ds in pops.items()}
            valid = {p: np.isfinite(a) & (a >= 0) for p, a in grids.items()}
            common = np.isfinite(elev)
            for p in pop_paths:
                common &= valid[p]
            if common.any():
                common_global_cells += int(common.sum())
                for p in pop_paths:
                    common_global[p] += float(np.sum(grids[p][common], dtype=np.float64))
            for label, lo, hi in BANDS:
                emask = np.isfinite(elev) & (elev >= lo) & (elev < hi)
                common_band = emask & common
                common_counts[label] += int(common_band.sum())
                for p in pop_paths:
                    m = emask & valid[p]
                    accum[p][label] += float(np.sum(grids[p][m], dtype=np.float64))
                    valid_counts[p][label] += int(m.sum())
                    common_totals[p][label] += float(np.sum(grids[p][common_band], dtype=np.float64))
                    all_totals[p] += float(np.sum(grids[p][m], dtype=np.float64))

    rows = []
    for p in pop_paths:
        grand = all_totals[p]
        for label, _, _ in BANDS:
            value = accum[p][label]
            rows.append({
                "population_product": Path(p).name,
                "support": "product_valid_on_GMTED_grid",
                "elevation_band": label,
                "population": value,
                "share_of_product_total_percent": 100 * value / grand if grand else np.nan,
                "valid_cells": valid_counts[p][label],
                "product_total_on_GMTED_grid": grand,
                "common_support_population": common_totals[p][label],
                "common_support_global_total": common_global[p],
                "common_support_share_percent": 100 * common_totals[p][label] / common_global[p] if common_global[p] else np.nan,
                "common_support_cells": common_counts[label],
            })
    with open(output_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {output_path}")
    print(f"Common valid support: {common_global_cells:,} cells")
    for p in pop_paths:
        print(f"{Path(p).name}: total={all_totals[p]/1e6:.3f} million; common={common_global[p]/1e6:.3f} million")
        for label, _, _ in BANDS:
            print(f"  {label}: {accum[p][label]/1e6:.3f} million ({100*accum[p][label]/all_totals[p]:.3f}%)")


class ExitStack:
    """Open and close several rasterio datasets without another dependency."""
    def __init__(self, paths):
        self.paths = paths
        self.items = {}

    def __enter__(self):
        self.items = {p: rasterio.open(p) for p in self.paths}
        return self.items

    def __exit__(self, *_):
        for ds in self.items.values():
            ds.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pop", nargs="+", required=True, help="GHS-POP GeoTIFFs (e.g., 2015 and 2025)")
    ap.add_argument("--dem", required=True, help="GMTED2010 mean 30-arcsec elevation grid")
    ap.add_argument("--output", required=True, help="Output CSV")
    ap.add_argument("--block-rows", type=int, default=256)
    args = ap.parse_args()
    summarize(args.pop, args.dem, args.output, args.block_rows)


if __name__ == "__main__":
    main()
