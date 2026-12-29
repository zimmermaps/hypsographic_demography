"""Aggregate China ASPECT population-density GeoTIFFs to a template grid."""
from __future__ import annotations

import argparse
import json
import re
import shlex
import subprocess
from pathlib import Path


def run(args: list[str]) -> str:
    return subprocess.run(args, check=True, text=True, capture_output=True).stdout


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--template", type=Path, required=True, help="WorldPop raster defining exact target grid")
    p.add_argument("--source", action="append", required=True, metavar="LABEL=PATH_OR_ZIP!MEMBER")
    p.add_argument("--output-dir", type=Path, required=True)
    a = p.parse_args()
    info = json.loads(run(["gdalinfo", "-json", str(a.template)]))
    x0, dx, _, y0, _, dy = info["geoTransform"]
    width, height = info["size"]
    bounds = (x0, y0 + height * dy, x0 + width * dx, y0)
    srs = info["coordinateSystem"]["wkt"]
    a.output_dir.mkdir(parents=True, exist_ok=True)
    outputs, commands = {}, {}
    for item in a.source:
        label, sep, source_spec = item.partition("=")
        if not sep or not label or not source_spec:
            p.error("Each --source must be LABEL=PATH or LABEL=ZIP!MEMBER")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", label):
            p.error(f"Invalid source label: {label}")
        if "!" in source_spec:
            archive, member = source_spec.split("!", 1)
            source_path = f"/vsizip/{Path(archive).resolve()}/{member}"
        else:
            source_path = str(Path(source_spec).resolve())
        output = a.output_dir / f"aspect_{label}_density_on_worldpop_grid.tif"
        cmd = ["gdalwarp", "-overwrite", "-of", "GTiff", "-t_srs", srs,
               "-te", *(f"{v:.12f}" for v in bounds), "-ts", str(width), str(height),
               "-r", "average", "-dstnodata", "-99999", "-ot", "Float32",
               "-co", "TILED=YES", "-co", "COMPRESS=DEFLATE", source_path, str(output)]
        run(cmd)
        check = json.loads(run(["gdalinfo", "-json", str(output)]))
        same_transform = len(check.get("geoTransform", [])) == 6 and all(
            abs(float(x) - float(y)) <= 1e-11
            for x, y in zip(check["geoTransform"], info["geoTransform"]))
        if check["size"] != [width, height] or not same_transform:
            raise RuntimeError(f"Output grid mismatch for {label}")
        outputs[label] = str(output)
        commands[label] = shlex.join(cmd)
    manifest = {
        "source_product": "China ASPECT 2020, Ju et al. (2025), Figshare DOI 10.6084/m9.figshare.27323106.v1",
        "source_variable_units": "Population density (persons per hectare), as described in the data paper",
        "target_template": str(a.template), "target_crs": srs,
        "target_geotransform": info["geoTransform"], "target_size": [width, height],
        "resampling": "area-average density to WorldPop 1-km cells; later convert to counts using target cell area",
        "outputs": outputs, "commands": commands,
    }
    manifest_path = a.output_dir / "aspect_aggregation_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Aligned {len(outputs)} ASPECT density rasters to {width} x {height}; manifest: {manifest_path}")


if __name__ == "__main__":
    main()
