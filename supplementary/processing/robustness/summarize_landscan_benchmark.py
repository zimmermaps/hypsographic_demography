#!/usr/bin/env python3
"""Compare published LandScan 2019 elevation totals with WorldPop 2025.

The LandScan observations are transcribed from Tremblay and Ainslie (2021),
who used LandScan Global 2019 and GMTED2010 mean elevation at 30 arc-seconds.
The script aggregates source 500-m bands to the WorldPop study zones and
reports within-product shares as well as differences. This is a benchmark,
not an independent census validation or a date-matched repeat of the growth
analysis.
"""

import argparse
import csv
from pathlib import Path


def read_landscan(path):
    with Path(path).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def read_worldpop(path):
    with Path(path).open(newline="", encoding="utf-8") as handle:
        rows = {row["elevation_group"]: row for row in csv.DictReader(handle)}
    return {
        "<500 m": float(rows["<100 m"]["population_total_2025"])
        + float(rows["100-499 m"]["population_total_2025"]),
        "500-1,499 m": float(rows["500-1,499 m"]["population_total_2025"]),
        "1,500-2,499 m": float(rows["1,500-2,499 m"]["population_total_2025"]),
        "2,500-3,499 m": float(rows["2,500-3,499 m"]["population_total_2025"]),
        "≥3,500 m": float(rows["≥3,500 m"]["population_total_2025"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--landscan", default=Path(__file__).resolve().parents[2] / "tables/landscan2019_global_elevation_bands_source.csv")
    parser.add_argument("--worldpop", default=Path(__file__).resolve().parents[2] / "tables/elevation_demography_2015_2025.csv")
    parser.add_argument("--output", default=Path(__file__).resolve().parents[3] / "outputs/landscan_worldpop_elevation_benchmark.csv")
    args = parser.parse_args()

    landscan = {"<500 m": 0.0, "500-1,499 m": 0.0, "1,500-2,499 m": 0.0,
                "2,500-3,499 m": 0.0, "≥3,500 m": 0.0}
    for row in read_landscan(args.landscan):
        label, value = row["source_band"], float(row["population_millions"])
        if label == "<500":
            landscan["<500 m"] += value
        elif label in {"500-999", "1000-1499"}:
            landscan["500-1,499 m"] += value
        elif label in {"1500-1999", "2000-2499"}:
            landscan["1,500-2,499 m"] += value
        elif label in {"2500-2999", "3000-3499"}:
            landscan["2,500-3,499 m"] += value
        else:
            landscan["≥3,500 m"] += value
    worldpop_people = read_worldpop(args.worldpop)
    worldpop = {key: value / 1_000_000 for key, value in worldpop_people.items()}
    totals = {"LandScan Global 2019": sum(landscan.values()),
              "WorldPop Global 2 R2025A (2025)": sum(worldpop.values())}

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    fields = ["elevation_group", "landscan_2019_population_millions", "landscan_share_percent",
              "worldpop_2025_population_millions", "worldpop_share_percent",
              "population_difference_millions_worldpop_minus_landscan",
              "share_difference_percentage_points_worldpop_minus_landscan"]
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for key in landscan:
            ls, wp = landscan[key], worldpop[key]
            writer.writerow({
                "elevation_group": key,
                "landscan_2019_population_millions": f"{ls:.3f}",
                "landscan_share_percent": f"{100 * ls / totals['LandScan Global 2019']:.3f}",
                "worldpop_2025_population_millions": f"{wp:.3f}",
                "worldpop_share_percent": f"{100 * wp / totals['WorldPop Global 2 R2025A (2025)']:.3f}",
                "population_difference_millions_worldpop_minus_landscan": f"{wp - ls:.3f}",
                "share_difference_percentage_points_worldpop_minus_landscan":
                    f"{100 * (wp / totals['WorldPop Global 2 R2025A (2025)'] - ls / totals['LandScan Global 2019']):.3f}",
            })
    print(f"LandScan total: {totals['LandScan Global 2019']:.3f} million")
    print(f"WorldPop total: {totals['WorldPop Global 2 R2025A (2025)']:.3f} million")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
