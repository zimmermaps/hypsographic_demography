# Hypsographic Demography: Global Population Structure and Change Across Elevation Gradients

A. Zimmer, N. Brooks, A. E. Gaughan & C. Tuholske. Submitted to *Earth’s Future* (2026).

The Global Elevation–Settlement Demographic Dataset (GESD) reports population by age, sex, elevation and settlement class for 2015 and 2025.

- [Figures 1–3](figures/) and [underlying data](data/README.md)
- [Supporting Information, Tables S1–S18 and Figure S1](supplementary/README.md)
- [Processing scripts](processing/README.md)

![Population by elevation and age on six continents in 2025](assets/population_by_elevation_continents/population_by_elevation_pyramid_continents_6panel.gif)

## Reproduce Figures 1–3

Run [the figure notebook](notebooks/01_reproduce_figures.ipynb) from the repository root with Python 3.12.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m nbconvert --to notebook --execute notebooks/01_reproduce_figures.ipynb \
  --output /tmp/01_reproduce_figures.executed.ipynb --ExecutePreprocessor.timeout=1200
```

The notebook reads the included tables and map layers and writes PDFs to [figures/](figures/). Asterisks in Figure 3 mark cells where population changed by less than 100,000 (Table S5).

## Sources

[WorldPop Global 2 R2025A](https://doi.org/10.5258/SOTON/WP00846) provides modeled population estimates, [GMTED2010](https://doi.org/10.5066/F7J38R2N) provides elevation and [GHS-SMOD R2023A](https://doi.org/10.2905/A0DF7A6F-49DE-46EA-9BDE-563437A6E2BA) provides settlement classes. Figure 3 uses [Natural Earth](https://www.naturalearthdata.com/) boundaries.

## Citation

Zimmer, A. *Global Elevation–Settlement Demographic Dataset (GESD)* (Version 1.1.0) [Dataset]. [Zenodo](https://doi.org/10.5281/zenodo.22680983). Use the DOI listed for version 1.1.0.

Zimmer, A. *Hypsographic Demography: Data and Reproducible Analysis Code* (Version 1.1.0) [Software]. [GitHub](https://github.com/zimmermaps/hypsographic_demography/tree/v1.1.0).

The [license](LICENSE.md) covers derived data and figures under CC BY 4.0 and code under MIT.
