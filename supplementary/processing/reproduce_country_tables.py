"""Reproduce Tables S2, S6, S7 and the leave-one-out results from archived inputs."""

from pathlib import Path

import numpy as np
import pandas as pd

SUPPLEMENT = Path(__file__).resolve().parents[1]
DATA = SUPPLEMENT.parent / "data" / "country_comparisons"
OUT = SUPPLEMENT.parent / "outputs" / "country_tables"
ZONES = ("highland", "lowland")


def country_totals():
    """Sum counts for split geographic records before computing country rates."""
    source = pd.read_csv(DATA / "country_zone_counts_2015_2025.csv")
    counts = pd.DataFrame({"iso3": source.iso3})
    for zone in ZONES:
        for year in (2015, 2025):
            counts[f"{zone}_{year}"] = source[f"{zone}_population_total_{year}"]
        counts[f"{zone}_young"] = (
            source[f"{zone}_youth_share_2025_percent"] * counts[f"{zone}_2025"] / 100
        )
    totals = counts.groupby("iso3", dropna=False).sum()
    totals["region"] = source.groupby("iso3", dropna=False).region.first()
    for zone in ZONES:
        start, end = totals[f"{zone}_2015"], totals[f"{zone}_2025"]
        totals[f"{zone}_youth"] = 100 * totals[f"{zone}_young"] / end
        totals[f"{zone}_growth"] = 100 * (end - start) / start
    return totals.reset_index()


def contrasts(frame, year, outcome):
    """Use 2025 denominator weights for shares and 2015 weights for growth."""
    data = frame[["iso3", "region"]].copy()
    for zone in ZONES:
        data[zone] = frame[f"{zone}_{year}"]
        data[f"{zone}_rate"] = frame[f"{zone}_{outcome}"]
    return data[(data.highland > 0) & (data.lowland > 0)].dropna(
        subset=["highland_rate", "lowland_rate"]
    )


def kitagawa(data, metric):
    """Decompose the highland minus lowland contrast symmetrically."""
    wh = data.highland / data.highland.sum()
    wl = data.lowland / data.lowland.sum()
    rh, rl = data.highland_rate, data.lowland_rate
    high, low = np.average(rh, weights=data.highland), np.average(rl, weights=data.lowland)
    within = ((wh + wl) / 2 * (rh - rl)).sum()
    composition = ((rh + rl) / 2 * (wh - wl)).sum()
    diff = rh - rl
    return {
        "metric": metric,
        "eligible_countries": len(data),
        "highland_aggregate_percent": high,
        "lowland_aggregate_percent": low,
        "aggregate_contrast_pp": high - low,
        "within_country_component_pp": within,
        "between_country_composition_component_pp": composition,
        "reconstruction_error_pp": within + composition - (high - low),
        "unweighted_mean_country_difference_pp": diff.mean(),
        "median_country_difference_pp": diff.median(),
        "minimum_country_difference_pp": diff.min(),
        "maximum_country_difference_pp": diff.max(),
        "countries_highland_greater_percent": 100 * (diff > 0).mean(),
        "population_weighted_mean_difference_pp": np.average(
            diff, weights=(data.highland + data.lowland) / 2
        ),
    }


def distribution(core, metric, column, year):
    diff = core[f"highland_minus_lowland_{column}_difference_pp"]
    weights = (core[f"highland_population_{year}"] + core[f"lowland_population_{year}"]) / 2
    return {
        "metric": metric,
        "countries": len(core),
        "unweighted_mean_difference_pp": diff.mean(),
        "median_difference_pp": diff.median(),
        "minimum_difference_pp": diff.min(),
        "maximum_difference_pp": diff.max(),
        "countries_highland_greater_percent": 100 * (diff > 0).mean(),
        "population_weighted_mean_difference_pp": np.average(diff, weights=weights),
    }


def compare_and_save(name, data):
    expected = pd.read_csv(SUPPLEMENT / "tables" / name)
    pd.testing.assert_frame_equal(
        data, expected, check_dtype=False, check_exact=False, rtol=1e-10, atol=1e-8
    )
    OUT.mkdir(exist_ok=True, parents=True)
    data.to_csv(OUT / name, index=False)
    print(f"Matched {name} ({len(data)} rows)")


def main():
    ages = pd.read_csv(DATA / "within_country_age_structure_2025.csv")
    growth = pd.read_csv(DATA / "within_country_growth.csv")
    core = ages.merge(
        growth.drop(columns=[f"{z}_population_2025" for z in ZONES]),
        on=["iso3", "country_name"], validate="one_to_one",
    )
    # Table S2 uses Myanmar for the MMR record labeled Burma in the original inputs.
    core.loc[core.iso3 == "MMR", "country_name"] = "Myanmar"
    compare_and_save("country_comparison_48.csv", core)
    sample = [
        distribution(core, "2025 youth share", "youth_share", 2025),
        distribution(core, "2025 older-adult share", "older_age_share", 2025),
        distribution(core, "2015–2025 modeled growth", "growth", 2015),
    ]
    compare_and_save("country_48_distribution_summary.csv", pd.DataFrame(sample))

    totals = country_totals()
    older = ages.merge(totals[["iso3", "region"]], on="iso3", validate="one_to_one")
    for zone in ZONES:
        older[f"{zone}_2025"] = older[f"{zone}_population_2025"]
        older[f"{zone}_older"] = older[f"{zone}_older_age_share_2025_percent"]
    groups = {
        "youth_share": contrasts(totals, 2025, "youth"),
        "older_share_48": contrasts(older, 2025, "older"),
        "growth": contrasts(totals, 2015, "growth"),
    }
    labels = {
        "youth_share": "2025 youth share",
        "older_share_48": "2025 older-adult share (48-country retained sample)",
        "growth": "2015–2025 modeled growth",
    }
    summary = [kitagawa(group, labels[key]) for key, group in groups.items()]
    compare_and_save("geographic_decomposition_summary.csv", pd.DataFrame(summary))

    sensitivity = []
    for cutoff in (0, 50_000, 100_000, 250_000, 500_000, 1_000_000):
        for key in ("youth_share", "growth", "older_share_48"):
            group = groups[key]
            selected = group[(group.highland >= cutoff) & (group.lowland >= cutoff)]
            result = kitagawa(selected, key)
            result["minimum_population_each_zone"] = cutoff
            sensitivity.append(result)
    compare_and_save("country_threshold_sensitivity.csv", pd.DataFrame(sensitivity))

    omissions = []
    for key, group in groups.items():
        base = kitagawa(group, key)["aggregate_contrast_pp"]
        for level, column in (("country", "iso3"), ("region", "region")):
            for omitted in group[column].dropna().unique():
                result = kitagawa(group[group[column].ne(omitted)], key)
                result["omitted_level"] = level
                result["omitted"] = omitted
                result["change_in_contrast_pp"] = result["aggregate_contrast_pp"] - base
                omissions.append(result)
    compare_and_save("leave_one_out_sensitivity.csv", pd.DataFrame(omissions))


if __name__ == "__main__":
    main()
