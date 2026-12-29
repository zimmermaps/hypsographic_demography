"""Summarize global elevation contrasts after shifting focal boundaries by 100 m.

Input is the Global 2 R2025A population-by-integer-elevation age-sex table
produced by the companion GRUDD pipeline. Only its Global rows for 2015 and
2025 are used. Each threshold is shifted separately; all other boundaries
remain at their baseline values.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


SCENARIOS = [
    ("Baseline", 500, 1500, 3500),
    ("500 m -100", 400, 1500, 3500),
    ("500 m +100", 600, 1500, 3500),
    ("1,500 m -100", 500, 1400, 3500),
    ("1,500 m +100", 500, 1600, 3500),
    ("3,500 m -100", 500, 1500, 3400),
    ("3,500 m +100", 500, 1500, 3600),
]


def summarize_zone(
    values: pd.DataFrame, year: int, lower: int | None, upper: int | None
) -> tuple[float, float, float]:
    mask = values["year"].eq(year)
    if lower is not None:
        mask &= values["elevation_m"].ge(lower)
    if upper is not None:
        mask &= values["elevation_m"].lt(upper)
    zone = values.loc[mask]

    population = zone["population_count"].sum()
    youth = zone.loc[
        zone["broad_age_group"].eq("young_0_14"), "population_count"
    ].sum()
    older = zone.loc[
        zone["broad_age_group"].eq("old_age_65_plus"), "population_count"
    ].sum()
    return population, youth / population * 100, older / population * 100


def build_table(input_path: Path) -> pd.DataFrame:
    if input_path.suffix.lower() == ".csv":
        values = pd.read_csv(
            input_path,
            usecols=["year", "elevation_m", "broad_age_group", "population_count"],
        )
        values = values.loc[values["year"].isin([2015, 2025])].copy()
    else:
        values = pd.read_parquet(
            input_path,
            filters=[("year", "in", [2015, 2025]), ("continent", "=", "Global")],
            columns=[
                "year",
                "continent",
                "elevation_m",
                "broad_age_group",
                "population_count",
            ],
        )
    values = values.loc[values["broad_age_group"].ne("unknown")].copy()
    if set(values["year"].unique()) != {2015, 2025}:
        raise ValueError("Input must contain Global rows for both 2015 and 2025.")

    rows: list[dict[str, float | str]] = []
    for label, lowland_ceiling, highland_floor, highland_ceiling in SCENARIOS:
        low15, low_youth15, low_older15 = summarize_zone(
            values, 2015, None, lowland_ceiling
        )
        low25, low_youth25, low_older25 = summarize_zone(
            values, 2025, None, lowland_ceiling
        )
        high15, high_youth15, high_older15 = summarize_zone(
            values, 2015, highland_floor, highland_ceiling
        )
        high25, high_youth25, high_older25 = summarize_zone(
            values, 2025, highland_floor, highland_ceiling
        )

        low_growth = (low25 / low15 - 1) * 100
        high_growth = (high25 / high15 - 1) * 100
        rows.append(
            {
                "scenario": label,
                "lowland_ceiling_m": lowland_ceiling,
                "highland_floor_m": highland_floor,
                "highland_ceiling_m": highland_ceiling,
                "lowland_population_2025_millions": low25 / 1e6,
                "highland_population_2025_millions": high25 / 1e6,
                "lowland_youth_share_2025_percent": low_youth25,
                "highland_youth_share_2025_percent": high_youth25,
                "youth_contrast_pp": high_youth25 - low_youth25,
                "lowland_older_share_2025_percent": low_older25,
                "highland_older_share_2025_percent": high_older25,
                "older_share_contrast_pp": high_older25 - low_older25,
                "lowland_growth_2015_2025_percent": low_growth,
                "highland_growth_2015_2025_percent": high_growth,
                "growth_contrast_pp": high_growth - low_growth,
                "lowland_growth_2015_population": low15,
                "highland_growth_2015_population": high15,
            }
        )

    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Global integer-elevation CSV or source parquet")
    parser.add_argument("--output", required=True, type=Path, help="Output CSV path")
    args = parser.parse_args()

    result = build_table(args.input)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.output, index=False, float_format="%.6f")

    shifted = result.loc[result["scenario"].ne("Baseline")]
    print(f"Wrote {len(result)} rows to {args.output}")
    for column in ["youth_contrast_pp", "older_share_contrast_pp", "growth_contrast_pp"]:
        print(f"{column}: {shifted[column].min():.2f} to {shifted[column].max():.2f} pp")


if __name__ == "__main__":
    main()
