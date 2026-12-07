# Prompt

Use this prompt with GitHub Copilot (agent mode) with `applications/solar_plant_monitoring` open as the VS Code
workspace folder, to recreate the demo in your own environment.
Replace the values in angle brackets, or put them in `.env` (see `.env.example`).

---

Recreate the Microsoft Planetary Computer Pro demo "Solar plant monitoring with AI – Lund Hill Solar, Washington" in
my environment, with exactly the same inputs, parameters and expected outputs as in this repository.

My environment:
- GeoCatalog URL: `<https://<name>.<id>.<region>.geocatalog.spatio.azure.com>`
- MARS endpoint (Foundry, Entra ID auth, registered as ingestion source): `<https://.../score>`
- EO-OS endpoint (Foundry, Entra ID auth, registered as ingestion source): `<https://.../score>`

The demo:
1. **Story.** Lund Hill Solar (150 MW, Klickitat County, Washington, online October 2022). What did the plant change on
   the ground, and how does vegetation inside the plant compare with its surroundings over time (vegetation
   management)?
2. **Input imagery.** Copy the 8 NAIP 0.6 m tiles covering the plant from Planetary Computer into the GeoCatalog
   collection `wa-energy-naip-lund-hill`: 9 July 2021 (before) and 13 July 2023 (after).
3. **AI Workflow (preview).** Run 4 workflows on that collection, bbox
   `[-120.2624431, 45.8594252, -120.2157959, 45.8880787]`, `limit` 4, output `FixedSize` 1000 × 1000 m:
   - MARS (`microsoft/mars-map-autoregressive`), categories Building and Road, 2021 and 2023 →
     `wa-energy-lund-hill-mars`;
   - EO-OS (`microsoft/eo-os-object-detection`), threshold 0.5, 2021 and 2023 → `wa-energy-lund-hill-eo-os`.
   Expected: MARS Building 149 → 249, Road 663 → 1,083; EO-OS trainstation 1 → 56 and stadium 0 → 7, both labelled
   "(= solar field)" because the model has no solar class; windmill 16 → 8; vehicle 28 → 1.
4. **GeoStats (preview), Vegetation management tab, Lund Hill only.** Copy 56 Sentinel-2 L2A scenes (tiles 10TGR and
   10TGS, April–October 2020–2026, cloud < 10 %) into `wa-energy-sentinel2`. Compute mean NDVI (with the SCL cloud
   mask) for the plant footprint and the surrounding area 300–1,000 m around it, for every scene. Use separate formulas
   and computations before and after 2022-01-25 (Sentinel-2 baseline 04.00 adds +1000). Show the spring-peak NDVI per
   year, plant vs surrounding area, with 2022 highlighted as the construction year. Expected (plant / surrounding):
   2020 .27/.28, 2021 .27/.32, 2022 .31/.42, 2023 .34/.32, 2024 .28/.39, 2025 .33/.33, 2026 .46/.51.
5. **Web app** (localhost:8001): before/after swipe map of NAIP with the plant footprint, the detections and the
   GeoStats zones; a legend that always lists every layer; tabs *Key figures*, *AI detections*, *Vegetation
   management*, *Data sources* (NAIP, MARS, EO-OS, Sentinel-2, OpenStreetMap, basemaps, each with what it is used
   for), *MPC Pro features used* (with live evidence from the GeoCatalog) and *Why MPC Pro?*. Power lines, wind
   turbines and the plant outline come from OpenStreetMap as map context only.

Rules: follow `.github/copilot-instructions.md`. Change only the environment values. Ask me before every step that
creates resources, runs AI workflows or copies Sentinel-2 data. At the end, compare the results with README
"Expected results" and list any differences.
