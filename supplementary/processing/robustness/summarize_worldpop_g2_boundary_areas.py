#!/usr/bin/env python3
"""Summarize areas of official WorldPop Global 2 boundary polygons.

Polygon areas are calculated after transformation to EPSG:6933. This script
does not require population rasters and does not substitute external or
contemporary boundaries for the matched Global 2 source geometries.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path

import pandas as pd


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--iso3", required=True)
    p.add_argument("--boundary", type=Path, required=True)
    p.add_argument("--layer", required=True)
    p.add_argument("--id-field", default="IDX")
    p.add_argument("--output-dir", type=Path, required=True)
    p.add_argument("--proj-data", type=Path, default=Path("/opt/homebrew/opt/proj/share/proj"))
    a = p.parse_args()
    iso = a.iso3.upper()
    a.output_dir.mkdir(parents=True, exist_ok=True)
    csv = a.output_dir / f"{iso}_unit_areas_km2.csv"
    csv.unlink(missing_ok=True)
    env = os.environ.copy()
    env["PROJ_DATA"] = str(a.proj_data)
    sql = (f"SELECT {a.id_field} AS admin_id, "
           f"ST_Area(ST_Transform(geom, 6933))/1000000.0 AS area_km2 FROM {a.layer}")
    result = subprocess.run(
        ["ogr2ogr", "-f", "CSV", str(csv), str(a.boundary), "-dialect", "SQLite", "-sql", sql],
        env=env, capture_output=True, text=True,
    )
    if result.returncode:
        raise RuntimeError(result.stderr)
    areas = pd.read_csv(csv)
    summary = {"iso3": iso, "boundary_layer": a.layer, "polygon_count": int(len(areas)),
               "area_crs": "EPSG:6933", "area_unit": "km2",
               "median": float(areas.area_km2.median()),
               "q25": float(areas.area_km2.quantile(.25)),
               "q75": float(areas.area_km2.quantile(.75)),
               "minimum": float(areas.area_km2.min()), "maximum": float(areas.area_km2.max()),
               "csv": str(csv)}
    (a.output_dir / f"{iso}_boundary_area_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
