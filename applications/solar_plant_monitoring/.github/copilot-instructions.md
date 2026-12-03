# Copilot instructions – solar plant monitoring demo (MPC Pro)

Goal: reproduce this demo **identically** in another Microsoft Planetary Computer Pro environment. Same inputs, same
parameters, same outputs. Read `README.md` first.

## What may change

- Only the values in `.env` (from `.env.example`): `GEOCATALOG_URL`, `MARS_ENDPOINT`, `EOOS_ENDPOINT`, optionally
  `RESOURCE_PREFIX` and `EXPLORER_URL`. Never hard-code them in code or HTML, and never commit `.env`.

## What must not change

- Area (Lund Hill Solar bbox `[-120.2624431, 45.8594252, -120.2157959, 45.8880787]`), NAIP years 2021/2023, `limit: 4`,
  output cells `FixedSize` 1000 × 1000, MARS categories `Building`, `Road`, EO-OS `threshold: 0.5`.
- Sentinel-2 selection (tiles 10TGR/10TGS, 2020–2026, 4 windows per year, cloud < 10 %), GeoStats zones
  (`geostats/zones.geojson`: plant and surrounding area 300–1,000 m), formulas and the 2022-01-25 pre04/post04 split.
- EO-OS `trainstation` and `stadium` are shown as "(= solar field)". Do not claim the models count panels.
- API versions in `processing/config.py` and `processing/geocatalog.py`.
- The service workarounds listed in README "Service behaviours the code relies on".

## Working rules

- Use the project venv (`.venv\Scripts\python.exe`, Python 3.12 x64). Authenticate with `az login`; no keys or secrets.
- Run the steps in README order. Steps that create resources, run AI workflows (GPU cost) or copy ~49 GB of
  Sentinel-2 must be confirmed by the user before running.
- Every created resource uses the prefix and is logged in `created_resources.json`; `cleanup.py` relies on it.
- After re-running the pipeline, compare `app/data/summary.json` and the Vegetation tab with README "Expected results".
- Keep the app's browser code free of tokens: all GeoCatalog calls go through `app/server.py`.
