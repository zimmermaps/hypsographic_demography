#!/usr/bin/env python3
"""Crop aligned population rasters and aggregate a finer DEM to their grid.

Uses GDAL command-line utilities, so rasterio/GeoPandas are not needed for
preparation. All requested inputs must already be on the WorldPop grid. The
subset bounding box is expressed in the template raster's CRS. If a polygon
mask is supplied, it must use that same CRS; the mask is rasterized to the
exact cropped grid for use with compare_population_dem_robustness.py.

The DEM should be a local GeoTIFF/VRT mosaic (for example, a FABDEM V1-2
tile mosaic). The selected resampling method is applied once from the fine DEM
to the exact target grid. Record and harmonize vertical datums before treating
elevation thresholds as directly comparable.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shlex
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def command(args: list[str]) -> str:
    return subprocess.run(args, check=True, text=True, capture_output=True).stdout


def gdal_info(path: Path) -> dict:
    return json.loads(command(["gdalinfo", "-json", str(path)]))


def parse_label_path(value: str) -> tuple[str, Path]:
    label, sep, path = value.partition("=")
    if not sep or not label or not path:
        raise argparse.ArgumentTypeError("Use LABEL=PATH")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", label):
        raise argparse.ArgumentTypeError("LABEL may contain only letters, numbers, dot, underscore, and hyphen")
    return label, Path(path)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--template", type=Path, required=True,
                   help="WorldPop raster defining the analysis grid")
    p.add_argument("--crop-raster", type=parse_label_path, action="append", required=True,
                   help="Aligned input raster as LABEL=PATH; repeat for years/age groups")
    p.add_argument("--dem", type=Path, required=True,
                   help="Local fine-resolution DEM GeoTIFF or VRT mosaic")
    p.add_argument("--dem-label", default="FABDEM_v1_2_mean")
    p.add_argument("--resampling", choices=("average", "min", "max", "near"), default="average")
    p.add_argument("--bbox", type=float, nargs=4, metavar=("WEST", "SOUTH", "EAST", "NORTH"),
                   required=True, help="Subset extent in the template raster's CRS")
    p.add_argument("--mask-vector", type=Path,
                   help="Optional polygon mask in the template CRS (e.g. country boundary)")
    p.add_argument("--layer", help="Layer name for a multi-layer vector mask")
    p.add_argument("--output-dir", type=Path, required=True)
    a = p.parse_args()

    template_info = gdal_info(a.template)
    transform = template_info.get("geoTransform")
    srs = template_info.get("coordinateSystem", {}).get("wkt")
    if not transform or not srs:
        p.error("Template must have an affine geotransform and a defined CRS")
    x0, dx, rx, y0, ry, dy = transform
    if rx != 0 or ry != 0 or dx <= 0 or dy >= 0:
        p.error("Template must be a north-up raster with no rotation")
    if a.template.resolve() not in [path.resolve() for _, path in a.crop_raster]:
        p.error("Include the template in --crop-raster so its exact subset is saved too")
    labels = [label for label, _ in a.crop_raster]
    if len(labels) != len(set(labels)):
        p.error("Crop raster labels must be unique")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", a.dem_label):
        p.error("dem-label may contain only letters, numbers, dot, underscore, and hyphen")
    west, south, east, north = a.bbox
    if not (west < east and south < north):
        p.error("bbox must satisfy WEST < EAST and SOUTH < NORTH")

    col0 = math.floor((west - x0) / dx)
    col1 = math.ceil((east - x0) / dx)
    row0 = math.floor((north - y0) / dy)
    row1 = math.ceil((south - y0) / dy)
    col0, row0 = max(0, col0), max(0, row0)
    col1, row1 = min(template_info["size"][0], col1), min(template_info["size"][1], row1)
    if col0 >= col1 or row0 >= row1:
        p.error("bbox does not overlap the template raster")
    width, height = col1 - col0, row1 - row0
    left, top = x0 + col0 * dx, y0 + row0 * dy
    right, bottom = left + width * dx, top + height * dy
    bounds = (left, bottom, right, top)

    a.output_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}
    for label, source in a.crop_raster:
        source_info = gdal_info(source)
        if source_info.get("size") != template_info.get("size") \
                or source_info.get("geoTransform") != transform \
                or source_info.get("coordinateSystem", {}).get("wkt") != srs:
            raise ValueError(f"{source} is not on the template grid")
        out = a.output_dir / f"{label}_subset.tif"
        command(["gdal_translate", "-q", "-of", "GTiff", "-co", "TILED=YES",
                 "-co", "COMPRESS=DEFLATE", "-srcwin", str(col0), str(row0),
                 str(width), str(height), str(source), str(out)])
        outputs[label] = str(out)

    dem_out = a.output_dir / f"{a.dem_label}_aligned.tif"
    warp = ["gdalwarp", "-q", "-overwrite", "-of", "GTiff", "-t_srs", srs,
            "-te", *(f"{v:.12f}" for v in bounds), "-ts", str(width), str(height),
            "-r", a.resampling, "-dstnodata", "-9999", "-co", "TILED=YES",
            "-co", "COMPRESS=DEFLATE", str(a.dem), str(dem_out)]
    command(warp)
    dem_info = gdal_info(dem_out)
    cropped_transform = [left, dx, 0, top, 0, dy]
    if dem_info.get("size") != [width, height] or any(
            abs(a0 - b0) > 1e-10 for a0, b0 in zip(dem_info.get("geoTransform", []), cropped_transform)):
        raise RuntimeError("GDAL output does not match the exact cropped WorldPop grid")

    mask_out = None
    if a.mask_vector:
        mask_out = a.output_dir / "analysis_mask.tif"
        rasterize = ["gdal_rasterize", "-q", "-burn", "1", "-init", "0", "-ot", "Byte",
                     "-a_nodata", "0", "-te", *(f"{v:.12f}" for v in bounds),
                     "-ts", str(width), str(height), "-a_srs", srs]
        if a.layer:
            rasterize.extend(["-l", a.layer])
        command(rasterize + [str(a.mask_vector), str(mask_out)])
        mask_info = gdal_info(mask_out)
        if mask_info.get("size") != [width, height] or any(
                abs(a0 - b0) > 1e-10 for a0, b0 in zip(mask_info.get("geoTransform", []), cropped_transform)):
            raise RuntimeError("Rasterized polygon mask does not match the cropped WorldPop grid")

    source_dem_info = gdal_info(a.dem)
    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "template": str(a.template), "template_crs": srs,
        "source_dem": str(a.dem),
        "source_dem_crs": source_dem_info.get("coordinateSystem", {}).get("wkt"),
        "source_dem_coordinate_system_name": source_dem_info.get("coordinateSystem", {}).get("name"),
        "source_dem_coordinate_system_axes": source_dem_info.get("coordinateSystem", {}).get("axis"),
        "source_dem_vertical_datum": "Not reliably identified from GeoTIFF metadata; verify product documentation",
        "dem_label": a.dem_label, "dem_resampling": a.resampling,
        "requested_bbox_template_crs": [west, south, east, north],
        "snapped_bbox": list(bounds), "pixel_window_col_row_width_height": [col0, row0, width, height],
        "output_geotransform": cropped_transform, "cropped_rasters": outputs,
        "aligned_dem": str(dem_out), "mask_vector": str(a.mask_vector) if a.mask_vector else None,
        "analysis_mask": str(mask_out) if mask_out else None,
        "command_dem_warp": shlex.join(warp),
        "vertical_datum_note": "Verify and harmonize source and GMTED2010 vertical datums before interpreting absolute elevation thresholds.",
    }
    manifest_path = a.output_dir / "dem_subset_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Aligned DEM: {dem_out}")
    print(f"Subset rasters: {len(outputs)}; size {width} x {height}")
    if mask_out:
        print(f"Analysis mask: {mask_out}")
    print(f"Manifest: {manifest_path}")


if __name__ == "__main__":
    main()
