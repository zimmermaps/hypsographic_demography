"""Sum WorldPop R2025A age bands in a geographic subset.

Global age-sex mosaics are large, so this script reads only the requested
window from each GeoTIFF. Outputs are population counts on the source grid for
the 0--14, 15--64, 65+ groups and their sum. It does not resample the data.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import from_bounds

AGE_CODES = {
    "youth": ["00", "01", "05", "10"],
    "working": [str(n) for n in range(15, 65, 5)],
    "older": [str(n) for n in range(65, 95, 5)],
}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raster-root", type=Path, required=True)
    p.add_argument("--iso3", help="Optional country code for country-level 1km_ua files; omit for global mosaics")
    p.add_argument("--year", type=int, required=True)
    p.add_argument("--bbox", type=float, nargs=4, metavar=("WEST", "SOUTH", "EAST", "NORTH"), required=True)
    p.add_argument("--output-dir", type=Path, required=True)
    a = p.parse_args()
    west, south, east, north = a.bbox
    if not (west < east and south < north):
        p.error("bbox must satisfy WEST < EAST and SOUTH < NORTH")
    if a.iso3:
        prefix = a.iso3.lower()
        suffix = "UA_v1"
        source_description = f"WorldPop {a.iso3.upper()} Global 2 R2025A v1 1km_ua age-sex rasters (both sexes combined)"
    else:
        prefix = "global"
        suffix = "v1"
        source_description = "WorldPop Global 2 R2025A v1 1km age-sex mosaics (both sexes combined)"
    def age_path(code: str) -> Path:
        name = f"{prefix}_t_{code}_{a.year}_CN_1km_R2025A_{suffix}.tif" if a.iso3 else \
            f"{prefix}_t_{code}_{a.year}_CN_1km_R2025A_v1.tif"
        return a.raster_root / name
    anchor = age_path("00")
    if not anchor.is_file():
        raise FileNotFoundError(anchor)

    with rasterio.open(anchor) as src:
        grid = (src.crs, src.transform, src.width, src.height)
        win = from_bounds(west, south, east, north, src.transform).round_offsets().round_lengths()
        win = win.intersection(rasterio.windows.Window(0, 0, src.width, src.height))
        win = win.round_offsets().round_lengths()
        profile = src.profile.copy()
        profile.update(width=int(win.width), height=int(win.height),
                       transform=src.window_transform(win), tiled=True,
                       compress="deflate", predictor=2)
        arrays = {name: np.zeros((int(win.height), int(win.width)), dtype=np.float64)
                  for name in AGE_CODES}
        valid = np.zeros((int(win.height), int(win.width)), dtype=bool)

    files = []
    for group, codes in AGE_CODES.items():
        for code in codes:
            path = age_path(code)
            if not path.is_file():
                raise FileNotFoundError(path)
            with rasterio.open(path) as src:
                if (src.crs, src.transform, src.width, src.height) != grid:
                    raise ValueError(f"Raster grid differs from anchor: {path}")
                band = src.read(1, window=win, masked=True)
                values = np.asarray(band.filled(0), dtype=np.float64)
                arrays[group] += values
                valid |= ~np.ma.getmaskarray(band)
            files.append(str(path))

    arrays["total"] = arrays["youth"] + arrays["working"] + arrays["older"]
    a.output_dir.mkdir(parents=True, exist_ok=True)
    for name, values in arrays.items():
        out = a.output_dir / f"worldpop_{a.year}_{name}.tif"
        with rasterio.open(out, "w", **profile) as dst:
            dst.write(values.astype(profile["dtype"]), 1)
            dst.write_mask(valid.astype(np.uint8) * 255)
    manifest = {
        "source": source_description,
        "year": a.year,
        "source_age_files": files,
        "requested_bbox_wsen": [west, south, east, north],
        "snapped_bbox_wsen": list(rasterio.windows.bounds(win, grid[1])),
        "window_col_row_width_height": [int(win.col_off), int(win.row_off), int(win.width), int(win.height)],
        "crs": str(grid[0]), "geotransform": list(profile["transform"]),
        "aggregation": {"youth": "0--14", "working": "15--64", "older": "65+", "total": "sum of the three groups"},
        "outputs": {name: str(a.output_dir / f"worldpop_{a.year}_{name}.tif") for name in arrays},
    }
    (a.output_dir / "worldpop_age_subset_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote four rasters on {int(win.width)} x {int(win.height)} source-grid cells to {a.output_dir}")


if __name__ == "__main__":
    main()
