# Solar plant monitoring with AI – Lund Hill Solar, Washington

A Microsoft Planetary Computer Pro (MPC Pro) demo for the energy sector. It answers one question: *what did a new 150 MW
solar plant change on the ground, and how is the vegetation around the panels evolving?*

- **AI Workflow (preview)** runs two Microsoft Foundry models on USDA NAIP aerial imagery (0.6 m) of Lund Hill Solar,
  before (9 July 2021, farmland) and after construction (13 July 2023, plant in operation):
  - **MARS** (`microsoft/mars-map-autoregressive`) maps buildings and roads;
  - **EO-OS** (`microsoft/eo-os-object-detection`) detects objects. It has no solar class: the panel arrays come back as
    `trainstation` and `stadium`, which the app labels **"(= solar field)"**.
- **GeoStats (preview)** computes vegetation greenness (NDVI) inside the plant and in its surrounding area (300–1,000 m)
  for every Sentinel-2 L2A scene 2020–2026 → *Vegetation management* tab.
- A local web app (FastAPI + MapLibre + Chart.js) shows a before/after swipe map, the detections, the vegetation charts,
  the data sources and live evidence from the GeoCatalog.

This application is meant to be adapted by **GitHub Copilot** to another MPC Pro environment. Only the GeoCatalog and
the two model endpoints change; the area, dates, collections, parameters and expected results stay identical.
See [PROMPT.md](PROMPT.md) for the prompt to give Copilot and [.github/copilot-instructions.md](.github/copilot-instructions.md)
for the rules it must follow.

> **Open this folder, not the repository root, in VS Code** (`File > Open Folder… > applications/solar_plant_monitoring`).
> Copilot loads `.github/copilot-instructions.md` from the root of the workspace folder, so the rules above only apply
> when this application folder is the workspace. All commands below run from this folder.

```powershell
git clone https://github.com/Azure/microsoft-planetary-computer-pro.git
cd microsoft-planetary-computer-pro\applications\solar_plant_monitoring
code .
```

## Repository layout

| Path | What it is |
|---|---|
| `processing/config.py` | All settings. Environment values come from `.env` (see `.env.example`). |
| `processing/geocatalog.py` | Minimal GeoCatalog REST helper (Entra ID token, operations, `created_resources.json` log). |
| `processing/01_ingest_naip.py` | Creates `wa-energy-naip-lund-hill`, copies 8 NAIP tiles (2021 + 2023) from Planetary Computer. |
| `ai_workflow/run_workflows.py` | Creates and runs 4 AI workflows (MARS, EO-OS × 2021, 2023); outputs in `wa-energy-lund-hill-mars` / `-eo-os`. |
| `processing/02_build_app_data.py` | Reads the AI outputs + OpenStreetMap context and writes `app/data/*` (detections, `summary.json`). |
| `processing/03_ingest_sentinel2.py` | Creates `wa-energy-sentinel2`, copies 56 Sentinel-2 L2A scenes (tiles 10TGR, 10TGS, 2020–2026). |
| `processing/04_geostats.py` | GeoStats formulas, computations, runs; writes `geostats/result_construction.csv` and `app/data/geostats_*`. |
| `app/server.py`, `app/static/*` | The web app (backend-for-frontend on http://localhost:8001; the browser never gets a token). |
| `app/data/*` | **Sample results** from the reference run, so the app works before the pipeline is re-run. |
| `cleanup.py` | Deletes the GeoCatalog resources the demo created (dry run by default). |

## Prerequisites

1. An MPC Pro **GeoCatalog** with the **AI Workflow** and **GeoStats** private-preview features enabled, and the
   *GeoCatalog Administrator* role for the user running the scripts.
2. Two **managed online endpoints** deployed from the Microsoft Foundry model catalog: MARS
   (`mars-map-autoregressive`) and EO-OS (`eo-os-object-detection`), with Microsoft Entra ID (token) authentication.
3. Each endpoint **registered as an ingestion source** in the GeoCatalog using the GeoCatalog managed identity, and
   that identity granted the **AzureML Data Scientist** role on the endpoint (or its Azure ML workspace/project).
   AI Workflow can only call endpoints registered this way.
4. **Azure CLI** logged in (`az login`) to the tenant of the GeoCatalog.
5. **Python 3.12 x64** (the pinned wheels in `requirements.txt` are tested with it).

## Setup

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env      # then edit GEOCATALOG_URL, MARS_ENDPOINT, EOOS_ENDPOINT
```

## Run (in this order)

| # | Command | Writes | Duration / cost |
|---|---|---|---|
| 1 | `.venv\Scripts\python.exe processing\01_ingest_naip.py` | collection `wa-energy-naip-lund-hill` (8 items, ~3.1 GB) | a few minutes |
| 2 | `.venv\Scripts\python.exe ai_workflow\run_workflows.py` | 4 workflows + `wa-energy-lund-hill-mars` (~0.21 GB), `wa-energy-lund-hill-eo-os` (~0.17 GB) | ~6 min (EO-OS), ~11 min (MARS); GPU time on the endpoints |
| 3 | `.venv\Scripts\python.exe processing\02_build_app_data.py` | `app/data/*.geojson`, `app/data/summary.json` | ~1 min (Overpass API) |
| 4 | `.venv\Scripts\python.exe processing\03_ingest_sentinel2.py` | collection `wa-energy-sentinel2` (56 items, ~49 GB) | 30–60 min, storage cost |
| 5 | `.venv\Scripts\python.exe processing\04_geostats.py all` | formulas, 2 computations, `wa-energy-geostats-results`, `app/data/geostats_*` | estimate + run, ~10–30 min |
| 6 | `start_demo.cmd` (or `.venv\Scripts\python.exe app\server.py`) | – | opens http://localhost:8001 |

Steps 4–5 only feed the *Vegetation management* tab. `04_geostats.py` accepts `zones|setup|run|fetch|app|all`;
`geostats/zones.geojson` is already included, so `zones` can be skipped.

## Expected results (reference run – the re-run should match)

| Model / analysis | Class | 2021 | 2023 |
|---|---|---:|---:|
| MARS | Building | 149 | 249 |
| MARS | Road | 663 | 1,083 |
| EO-OS | trainstation (= solar field) | 1 | 56 |
| EO-OS | stadium (= solar field) | 0 | 7 |
| EO-OS | windmill | 16 | 8 |
| EO-OS | vehicle | 28 | 1 |

Spring-peak NDVI, plant / surrounding area: 2020 0.27 / 0.28 · 2021 0.27 / 0.32 · 2022 (construction) 0.31 / 0.42 ·
2023 0.34 / 0.32 · 2024 0.28 / 0.39 · 2025 0.33 / 0.33 · 2026 0.46 / 0.51.

Small differences can come from model versions or newer Sentinel-2 scenes; the story must stay the same.

## Service behaviours the code relies on (do not "fix")

- New collections must **not** declare the STAC `storage` extension, otherwise `storage:schemes` becomes mandatory.
- Ingested items need a `collection` link; the scripts rewrite `links` accordingly.
- The AI workflow `sortBy` array is rejected by the service, so it is omitted (one acquisition date per year anyway).
- The AI output asset named `geojson` is actually **GeoParquet**; `02_build_app_data.py` reads it with GeoPandas.
- Neighbouring 1,000 m output cells repeat detections on their borders; they are de-duplicated by exact geometry (WKB).
- `percentComplete` of AI runs only reports 0 or 100; poll `status` instead.
- Sentinel-2 processing baseline ≥ 04.00 (from 2022-01-25) adds a +1000 offset, so GeoStats uses separate `pre04` and
  `post04` formulas and computations split on that date.
- The GeoStats band mapping relies on `eo:bands` common names in the collection `item_assets`, copied from the public
  Planetary Computer `sentinel-2-l2a` collection.

## Cleanup

```powershell
.venv\Scripts\python.exe cleanup.py            # dry run
.venv\Scripts\python.exe cleanup.py --confirm  # deletes the wa-energy-* workflows and collections listed in created_resources.json
```

Then delete the model endpoints in Microsoft Foundry if they are no longer needed (they bill while deployed).

## Data and licences

NAIP: public domain (USDA). Sentinel-2: Copernicus Sentinel data terms. OpenStreetMap: © OpenStreetMap contributors,
ODbL. MARS and EO-OS: Microsoft Foundry model terms.
