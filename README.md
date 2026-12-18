# Dubai Property Intelligence

An independent end-to-end business intelligence and geospatial analytics portfolio project by Abdullah Al Mokdad, based on **1,833,751 real Dubai Land Department transaction records** (snapshot through December 15, 2026).

## What the platform does

| Module | Purpose |
|---|---|
| Project home | Dataset scope, methodology, transaction mix and limitations |
| Market overview | Comparative KPIs, annual comparisons, price distribution and market composition |
| Market trends | Monthly and annual activity, heatmaps, unit-value trends and registration composition |
| Community explorer | Geographic concentration, community benchmarks and comparisons |
| 3D market map | Offline OpenStreetMap building atlas; optional live Google imagery via Cesium ion and simulated architectural façades; linked transaction drill-down |
| Transactions | Search, filter, sort, paginated detail and CSV export |
| Forecasts | Monthly citywide sales-count forecasts, baseline evaluation and empirical error bands |
| Price estimator | CatBoost price estimation and chronological validation |
| Data analyst | Deterministic natural-language intent router for supported analytical questions |
| Data quality | Ingestion audit, source lineage, coverage and limitations |

## Architecture

```text
Official DLD CSVs -> Python ETL -> DuckDB fact/dimensions -> FastAPI -> HTML/CSS/JS dashboards
                                      |-> chronological ML and forecast artifacts
OSM + community boundaries -> spatial crosswalk and vector/model tiles -> interactive 3D atlas
```

Python + DuckDB handle local data engineering and parameterized SQL, FastAPI serves the browser and REST endpoints, CatBoost estimates recorded sale values, and MapLibre/Cesium render the independent offline and optional online map views.

## Reproduce locally (source repository)

This repository deliberately excludes credentials, raw datasets, generated databases/model binaries, geographic data and third-party vendor bundles. It is **not** the private portable Windows distribution. Rebuilding needs authorised source datasets, Python 3.12, Node.js/npm, internet for dependency installation, and sufficient disk space.

1. Install dependencies and official frontend libraries:

   ```bash
   python -m venv .venv
   # Activate .venv for your operating system.
   python -m pip install -r requirements-geo.txt
   npm install
   npm run setup-assets
   ```

2. Obtain the original two DLD CSV parts or an authorised equivalent export from [Data Dubai](https://data.dubai/en/l/470061) or [DLD open data](https://dubailand.gov.ae/en/open-data/real-estate-data/). Place the two CSVs or a ZIP containing them in `data/raw/`. Do not double-count copies.

   ```bash
   python -m app.ingest data/raw/dld.zip
   python -m app.modeling
   ```

3. For the spatial atlas, obtain the [community GeoJSON](https://github.com/martaferreirahuspy/dubai-realestate-gis) under its applicable terms and place it at `static/dubai_communities.geojson`. Obtain the GCC OSM PBF from [Geofabrik](https://download.geofabrik.de/asia/gcc-states.html); put it in `data/osm/gcc-states.osm.pbf`. Extract the two CSVs individually for the building-name crosswalk.

   ```bash
   python -m scripts.build_building_keys data/raw/first.csv data/raw/second.csv
   python -m scripts.extract_osm_city data/osm/gcc-states.osm.pbf data/osm/extract
   python -m scripts.extract_osm_parts data/osm/gcc-states.osm.pbf data/osm/extract/parts.jsonl
   python -m scripts.build_city_map data/osm/extract
   python -m scripts.build_photo_models
   ```

   Replace the sample filenames with your own exports. A newer dataset or OSM extract may produce different counts and matches.

4. Run `python run.py` and open the local app at http://127.0.0.1:8000. API docs appear at `/docs`. Windows and Linux/macOS launch scripts are supplied for installed Python environments. The application binds to loopback; do not expose it publicly.

5. **Optional imagery**: copy `.env.example` to `cesium.local.env` and set your own appropriately scoped Cesium ion token. Never commit it. Offline analytical map mode does not need a token or an imagery service. Live imagery requires internet and provider access/quota; building façades are simulated, not photographs.

## Evaluation and limitations

- Across all transaction classes and dates, 327,429 transactions were conservatively linked to 808 OSM buildings (17.9% of all records, 24.8% of named records). This is not an official cadastral crosswalk.
- CatBoost holdout MAE: AED 1.071M versus AED 1.460M for a training-only median-price-per-m² baseline. Median absolute percentage error: 18.45%. Errors remain large; not a property appraisal.
- Forecast model selection was performed on an earlier validation interval. Seasonal-naive holdout MAE was 5,059.5 transactions, worse than the trend-seasonality comparator (3,913.6). No investment return or profit is inferred.
- No rental contracts, verified unit coordinates, unrestricted AI agent, or production authentication. The app is a local analytical prototype.
- See [data lineage](docs/DATA_SOURCES.md), [geographic matching](docs/BUILDING_MAP.md), [dashboard methods](docs/DASHBOARD_VISUALS.md), [map visuals](docs/PHOTO_MAP.md), and [verification](docs/TEST_RESULTS.md).

## Tests

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -p test_api.py -v
```

The integration tests expect the original fully built data snapshot and atlas. Browser smoke tests additionally require Playwright/Chromium (configure CHROMIUM where applicable). Original snapshot tests passed before public source packaging; a fresh-clone rebuild with independent source downloads has not been validated.

## Attribution

Independent portfolio project; not affiliated with DLD or Dubai Municipality. DLD records and community geometry remain subject to their respective source terms. OSM geometry is attributed to OpenStreetMap contributors and Geofabrik (ODbL). Live Google imagery is streamed through Cesium ion under provider terms and is not included. Third-party rendering libraries are retrieved from their official npm packages, retaining their licensing notices.
