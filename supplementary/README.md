# Supporting Information

| Table | Data |
|---|---|
| S1 | [Population and age structure by elevation, 2015 and 2025](tables/elevation_demography_2015_2025.csv) |
| S2 | [Highland–lowland comparisons for 48 countries](tables/country_comparison_48.csv) and [summary statistics](tables/country_48_distribution_summary.csv) |
| S3 | [Age shares by elevation and settlement class](../data/figure_data/fig2_elevation_settlement_age_shares.csv) |
| S4 | [Fixed and epoch-specific settlement classes](../data/sensitivity/settlement_class_sensitivity.csv) |
| S5 | [Cells marked with asterisks in Figure 3](tables/small_population_change_flags.csv) |
| S6 and [Figure S1](FigureS1.pdf) | [Geographic decomposition](tables/geographic_decomposition_summary.csv) and [leave-one-out estimates](tables/leave_one_out_sensitivity.csv) |
| S7 | [Minimum population thresholds](tables/country_threshold_sensitivity.csv) |
| S8 | [Cumulative population above each threshold](tables/previous_estimate_benchmark.csv) and [city populations by band](tables/city_elevation_benchmark.csv) |
| S9 | [GHS-SMOD crosswalk](tables/ghs_smod_r2023a_crosswalk.csv) and pixel counts in [WGS 84](tables/ghs_smod_audit_2025_4326.csv) and [Mollweide](tables/ghs_smod_audit_2025_54009.csv) |
| S10 | [LandScan source bands](tables/landscan2019_global_elevation_bands_source.csv) and [WorldPop comparison](tables/landscan_worldpop_elevation_benchmark.csv) |
| S11 | [WorldPop census sources by country](tables/worldpop_source_target_countries.csv) |
| S12 | [GHS-POP](tables/ghspop_gmted2010_elevation_bands.csv) and [WorldPop](tables/elevation_demography_2015_2025.csv) by elevation |
| S13 | [ASPECT and WorldPop age shares in China, 2020](tables/china_aspect_worldpop_2020_elevation_age_shares.csv) |
| S14 | [GMTED2010 and FABDEM comparison in Ethiopia](tables/ethiopia_fabdem_worldpop_dem_sensitivity.csv) |
| S15 | [China, 2020](per_unit_diagnostics/CHN_2020_admin_unit_age_share_diagnostic.csv) and the China rows in S16 and S17 |
| S16 | [Administrative unit areas](tables/worldpop_g2_boundary_area_summary.csv) |
| S17 | [Within-unit age variation](tables/worldpop_within_unit_age_share_summary.csv) and [eight country-year files](per_unit_diagnostics/) |
| S18 | [Elevation boundary shifts](tables/elevation_boundary_shift_sensitivity.csv) and [counts by integer elevation](tables/global_integer_elevation_age_groups_2015_2025.csv) |

Contrasts are highland (1,500–3,499 m) minus lowland (below 500 m). Age groups are 0–14, 15–64 and 65+. Fields ending in `_pp` are percentage points. Table S6 uses 121 countries for youth share and growth and 48 for older adults. Weights use 2025 populations for age shares and 2015 populations for growth.

## Reproduction

With the [main environment](../README.md) installed, run these commands from the repository root for S2, S6, S7, Figure S1, S10 and S18. Results go to `outputs/`.

```bash
.venv/bin/python supplementary/processing/reproduce_country_tables.py
.venv/bin/python supplementary/processing/create_figure_s1.py
.venv/bin/python supplementary/processing/robustness/summarize_landscan_benchmark.py
.venv/bin/python supplementary/processing/robustness/summarize_boundary_shift_sensitivity.py \
  --input supplementary/tables/global_integer_elevation_age_groups_2015_2025.csv \
  --output outputs/elevation_boundary_shift_sensitivity.csv
```

The other [scripts](processing/robustness/) use [additional packages](processing/robustness/requirements.txt) and external inputs. Raster and boundary processing also requires GDAL.

## Additional sources

- WorldPop Global 2 R2025A [country grids](https://doi.org/10.5258/SOTON/WP00842), [boundaries](https://doi.org/10.5258/SOTON/WP00886), [census workbook](https://data.worldpop.org/repo/prj/Global_2015_2030/R2025A/doc/census/global2_census_data_sources_R2025A_v1.xlsx) and [release statement](https://data.worldpop.org/repo/prj/Global_2015_2030/R2025A/doc/Global2_Release_Statement_R2025A_v1.pdf).
- [Tremblay and Ainslie (2021)](https://doi.org/10.1073/pnas.2102463118) report LandScan 2019 estimates. [Ortiz-Prado et al. (2026)](https://doi.org/10.3389/fhumd.2026.1749774) report city and town totals for separate elevation bands.
- [GHS-POP R2023A](https://doi.org/10.2905/2FF68A52-5B5B-4A22-8F40-C41DA8332CFE) (S12), [ASPECT China 2020](https://doi.org/10.6084/m9.figshare.27323106.v1) (S13) and [FABDEM V1-2](https://doi.org/10.5523/bris.s5hqmjcdj8yo2ibzi9b4ew3sn) for 39–42° E, 12–15° N (S14).
