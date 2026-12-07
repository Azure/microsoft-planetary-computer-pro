/* Washington energy demo. All GeoCatalog calls go through the local backend (/api/...). */
// Lund Hill Solar footprint (OpenStreetMap way 1164292196); views are fitted to it so its outline is visible.
const SITE_BOUNDS = [[-120.2624, 45.8594], [-120.2158, 45.8881]];
const FMT = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
const FMT1 = new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 });
const EOOS_COLORS = { trainstation: "#ff2fd0", stadium: "#a54bff", windmill: "#00e5ff", vehicle: "#ffe100", storagetank: "#ff7a00" };
// EO-OS has no solar class: these two labels are the new panel arrays.
const SOLAR_LIKE = ["trainstation", "stadium"];
const label = (l) => (SOLAR_LIKE.includes(l) ? `${l} (= solar field)` : l);
const state = { naip: [], years: [], before: "2021", after: "2023", render: "true-color", summary: null };

const $ = (s) => document.querySelector(s);
// "no-cache" makes the browser revalidate data files, so a rebuilt app/data never shows stale content.
const getJSON = (u) => fetch(u, { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(`${u}: ${r.status}`); return r.json(); });
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

/* ---------- Maps ---------- */
function baseStyle() {
  return {
    version: 8,
    glyphs: "https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf",
    sources: {
      osm: { type: "raster", tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"], tileSize: 256, attribution: "© OpenStreetMap contributors" },
      sat: { type: "raster", tileSize: 256, attribution: "Esri, Maxar, Earthstar Geographics",
        tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"] },
    },
    layers: [
      { id: "osm", type: "raster", source: "osm" },
      { id: "sat", type: "raster", source: "sat", layout: { visibility: "none" } },
    ],
  };
}

function makeMap(id) {
  return new maplibregl.Map({ container: id, style: baseStyle(), bounds: SITE_BOUNDS, fitBoundsOptions: { padding: 40 }, minZoom: 8, maxZoom: 19,
    attributionControl: { compact: true } });
}

const mapBefore = makeMap("map-before");
const mapAfter = makeMap("map-after");
// Capture the load events immediately: waiting later can miss them.
const mapsReady = Promise.all([mapBefore, mapAfter].map((m) => new Promise((res) => m.once("load", res))));
mapAfter.addControl(new maplibregl.NavigationControl(), "top-right");
mapAfter.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-right");

let syncing = false;
function sync(src, dst) {
  src.on("move", () => {
    if (syncing) return;
    syncing = true;
    dst.jumpTo({ center: src.getCenter(), zoom: src.getZoom(), bearing: src.getBearing(), pitch: src.getPitch() });
    syncing = false;
  });
}
sync(mapBefore, mapAfter);
sync(mapAfter, mapBefore);

function eachMap(fn) { [mapBefore, mapAfter].forEach(fn); }
function yearOf(map) { return map === mapBefore ? state.before : state.after; }
function vis(layers, on) { eachMap((m) => [].concat(layers).forEach((l) => m.getLayer(l) && m.setLayoutProperty(l, "visibility", on ? "visible" : "none"))); }

function setNaip(map, year) {
  map.getStyle().layers.filter((l) => l.id.startsWith("naip-")).forEach((l) => { map.removeLayer(l.id); map.removeSource(l.id); });
  // Keep the imagery under every vector layer.
  const before = map.getLayer("plant") ? "plant" : undefined;
  for (const it of state.naip.filter((i) => i.year === year)) {
    const id = "naip-" + it.id;
    map.addSource(id, { type: "raster", tileSize: 256, bounds: it.bbox, minzoom: 11, maxzoom: 18, attribution: "NAIP (USDA) / MPC Pro",
      tiles: [`/api/tiles/naip/${encodeURIComponent(it.id)}/${state.render}/{z}/{x}/{y}.png`] });
    map.addLayer({ id, type: "raster", source: id, layout: { visibility: $("#chk-naip").checked ? "visible" : "none" } }, before);
  }
  const yf = ["==", ["get", "year"], year];
  if (map.getLayer("mars-b")) {
    map.setFilter("mars-b", ["all", yf, ["==", ["get", "label"], "Building"]]);
    map.setFilter("mars-b-line", ["all", yf, ["==", ["get", "label"], "Building"]]);
    map.setFilter("mars-r", ["all", yf, ["==", ["get", "label"], "Road"]]);
    map.setFilter("eoos", yf);
    map.setFilter("eoos-label", yf);
  }
}

function addLayers(map) {
  map.addSource("plant", { type: "geojson", data: "/data/plants.geojson" });
  map.addLayer({ id: "plant", type: "line", source: "plant", paint: { "line-color": "#ffd43b", "line-width": 4 } });

  map.addSource("gszones", { type: "geojson", data: "/data/geostats_zones.geojson" });
  map.addLayer({ id: "gszones", type: "line", source: "gszones", layout: { visibility: "none" },
    filter: ["all", ["==", ["get", "plant"], "lund-hill"], ["==", ["get", "zone"], "plant"]], paint: { "line-color": "#ffb000", "line-width": 2.5, "line-dasharray": [2, 1.5] } });
  map.addLayer({ id: "gszones-ring", type: "line", source: "gszones", layout: { visibility: "none" },
    filter: ["all", ["==", ["get", "plant"], "lund-hill"], ["==", ["get", "zone"], "control"]], paint: { "line-color": "#ffffff", "line-width": 1.5, "line-dasharray": [2, 2] } });

  map.addSource("lines", { type: "geojson", data: "/data/power_lines.geojson" });
  map.addLayer({ id: "lines", type: "line", source: "lines",
    paint: { "line-color": ["step", ["get", "kv"], "#9aa5b1", 115, "#e8590c", 230, "#c92a2a", 500, "#862e9c"],
      "line-width": ["step", ["get", "kv"], 1, 115, 1.8, 230, 2.4, 500, 3.2] } });

  map.addSource("turbines", { type: "geojson", data: "/data/wind_turbines.geojson" });
  map.addLayer({ id: "turbines", type: "circle", source: "turbines",
    paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 1.5, 14, 5], "circle-color": "#1c7ed6", "circle-stroke-color": "#fff", "circle-stroke-width": 1 } });

  map.addSource("mars", { type: "geojson", data: "/data/detections_mars.geojson" });
  map.addLayer({ id: "mars-b", type: "fill", source: "mars", paint: { "fill-color": "#ff1e1e", "fill-opacity": 0.35 } });
  map.addLayer({ id: "mars-b-line", type: "line", source: "mars", paint: { "line-color": "#ff1e1e", "line-width": 1.2 } });
  map.addLayer({ id: "mars-r", type: "line", source: "mars", paint: { "line-color": "#2f80ff", "line-width": ["interpolate", ["linear"], ["zoom"], 12, 1, 17, 3] } });

  map.addSource("eoos", { type: "geojson", data: "/data/detections_eo-os.geojson" });
  map.addLayer({ id: "eoos", type: "line", source: "eoos",
    paint: { "line-color": ["match", ["get", "label"], ...Object.entries(EOOS_COLORS).flat(), "#ffffff"], "line-width": 2.2 } });
  map.addLayer({ id: "eoos-label", type: "symbol", source: "eoos", minzoom: 14.5,
    layout: { "text-field": ["get", "label"], "text-size": 11, "text-font": ["Noto Sans Regular"], "text-offset": [0, -0.8] },
    paint: { "text-color": "#fff", "text-halo-color": "#000", "text-halo-width": 1.4 } });

  for (const id of ["mars-b", "mars-r", "eoos"]) {
    map.on("click", id, (e) => {
      const p = e.features[0].properties;
      new maplibregl.Popup().setLngLat(e.lngLat).setHTML(`<h4>${esc(label(p.label))}</h4>${id === "eoos" ? "EO-OS" : "MARS"} · NAIP ${esc(p.year)}<br>Confidence ${FMT1.format(p.score * 100)} %`).addTo(map);
    });
  }
  map.on("click", "lines", (e) => {
    const p = e.features[0].properties;
    new maplibregl.Popup().setLngLat(e.lngLat).setHTML(`<h4>Power line ${p.kv} kV</h4>${esc(p.name || "")}<br>${esc(p.operator || "")}`).addTo(map);
  });
  for (const id of ["mars-b", "mars-r", "eoos", "lines"]) {
    map.on("mouseenter", id, () => (map.getCanvas().style.cursor = "pointer"));
    map.on("mouseleave", id, () => (map.getCanvas().style.cursor = ""));
  }
}

/* ---------- Swipe ---------- */
(function swipe() {
  const wrap = $("#map-wrap"), bar = $("#swipe");
  let drag = false;
  const set = (x) => {
    const r = wrap.getBoundingClientRect();
    const pct = Math.min(98, Math.max(2, ((x - r.left) / r.width) * 100));
    bar.style.left = pct + "%";
    $("#map-after").style.clipPath = `inset(0 0 0 ${pct}%)`;
  };
  bar.addEventListener("pointerdown", (e) => { drag = true; bar.setPointerCapture(e.pointerId); });
  bar.addEventListener("pointermove", (e) => drag && set(e.clientX));
  bar.addEventListener("pointerup", () => (drag = false));
})();

/* ---------- Side panels ---------- */
document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => openTab(b.dataset.tab)));
document.querySelectorAll("[data-goto]").forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); openTab(a.dataset.goto); }));
function openTab(name) {
  document.querySelectorAll("#tabs button").forEach((x) => x.classList.toggle("active", x.dataset.tab === name));
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.id === "tab-" + name));
}

function legend() {
  // Every entry is always listed (unchecked layers are dimmed) so the Layers panel keeps the same size.
  const row = (sw, text, on) => `<div class="row${on ? "" : " off"}">${sw}<span>${text}</span></div>`;
  const box = (c, o = 1) => `<span class="sw" style="background:${c};opacity:${o}"></span>`;
  const ln = (c, style = "solid") => `<span class="ln" style="border-color:${c};border-top-style:${style}"></span>`;
  const on = (id) => $(id).checked;
  $("#legend").innerHTML = [
    row(box("#ff1e1e", 0.6), "MARS building", on("#chk-mars-b")),
    row(ln("#2f80ff"), "MARS road", on("#chk-mars-r")),
    ...Object.entries(EOOS_COLORS).map(([k, c]) => row(`<span class="sw" style="border:2px solid ${c};background:transparent"></span>`, "EO-OS " + label(k), on("#chk-eoos"))),
    row(ln("#e8590c"), "Power line 115–229 kV", on("#chk-lines")),
    row(ln("#c92a2a"), "Power line 230–499 kV", on("#chk-lines")),
    row(ln("#862e9c"), "Power line 500 kV", on("#chk-lines")),
    row(`<span class="dot" style="background:#1c7ed6"></span>`, "Wind turbine", on("#chk-turbines")),
    row(ln("#ffd43b"), "Lund Hill Solar footprint (OSM)", on("#chk-plant")),
    row(ln("#ffb000", "dashed"), "Vegetation zone: plant", on("#chk-gszones")),
    row(`<span class="ln" style="border-color:#fff;border-top-style:dashed;background:#555"></span>`, "Vegetation zone: surrounding area", on("#chk-gszones")),
  ].join("");
}

function wireControls() {
  const fill = (sel, val) => { sel.innerHTML = state.years.map((y) => `<option value="${y}">NAIP ${state.naip.find((i) => i.year === y).date}</option>`).join(""); sel.value = val; };
  fill($("#sel-before"), state.before);
  fill($("#sel-after"), state.after);
  const tags = () => {
    $("#tag-before").textContent = `◀ NAIP ${state.naip.find((i) => i.year === state.before).date}`;
    $("#tag-after").textContent = `NAIP ${state.naip.find((i) => i.year === state.after).date} ▶`;
  };
  tags();
  $("#sel-before").onchange = (e) => { state.before = e.target.value; setNaip(mapBefore, state.before); tags(); };
  $("#sel-after").onchange = (e) => { state.after = e.target.value; setNaip(mapAfter, state.after); tags(); };
  $("#sel-render").onchange = (e) => { state.render = e.target.value; eachMap((m) => setNaip(m, yearOf(m))); };
  const toggles = {
    "#chk-naip": () => state.naip.map((i) => "naip-" + i.id),
    "#chk-mars-b": () => ["mars-b", "mars-b-line"], "#chk-mars-r": () => ["mars-r"], "#chk-eoos": () => ["eoos", "eoos-label"],
    "#chk-lines": () => ["lines"], "#chk-turbines": () => ["turbines"], "#chk-plant": () => ["plant"], "#chk-gszones": () => ["gszones", "gszones-ring"],
  };
  for (const [sel, layers] of Object.entries(toggles)) {
    $(sel).onchange = (e) => { vis(layers(), e.target.checked); legend(); };
  }
  $("#sel-base").onchange = (e) => { vis("osm", e.target.value === "osm"); vis("sat", e.target.value === "sat"); };
  $("#btn-site").onclick = () => mapAfter.fitBounds(SITE_BOUNDS, { padding: 40 });
  legend();
}

/* ---------- Key figures and tables ---------- */
function kpis() {
  const s = state.summary, d = s.detections;
  const delta = (a, b) => (a ? `+${FMT.format(((b - a) / a) * 100)} %` : "new");
  const solarLike = (y) => (d["eo-os"].trainstation?.[y] || 0) + (d["eo-os"].stadium?.[y] || 0);
  const ok = s.runs.filter((r) => r.status === "Succeeded").length;
  const cells = Object.values(s.detection_cells).reduce((n, c) => n + c["2021"] + c["2023"], 0);
  const k = (v_, l, sub = "", cls = "") => `<div class="kpi ${cls}"><div class="v">${v_}</div><div class="l">${l}</div>${sub ? `<div class="s">${sub}</div>` : ""}</div>`;
  $("#kpis").innerHTML = [
    k("2021 → 2023", "NAIP 0.6 m, before and after", `${s.naip.length} images copied from Planetary Computer into the GeoCatalog`),
    k(`${solarLike("2021")} → ${solarLike("2023")}`, "EO-OS solar fields", "labelled trainstation / stadium (= solar field)", "amber"),
    k(`${d.mars.Building["2021"]} → ${d.mars.Building["2023"]}`, "MARS buildings", delta(d.mars.Building["2021"], d.mars.Building["2023"])),
    k(`${FMT.format(d.mars.Road["2021"])} → ${FMT.format(d.mars.Road["2023"])}`, "MARS road segments", delta(d.mars.Road["2021"], d.mars.Road["2023"])),
    k(`${ok} / ${s.runs.length}`, "AI Workflow runs succeeded", `${FMT1.format(Math.max(...s.runs.map((r) => r.minutes || 0)))} min longest`),
    k(cells, "Result items published as STAC", "one per 1 km grid cell, with overlay image and GeoParquet"),
  ].join("");
  $("#method-note").innerHTML = `Data built ${esc(s.built_at)} from GeoCatalog <b>${esc(s.geocatalog)}</b>. Power lines, wind turbines and the plant footprint come from OpenStreetMap and are shown for context only.`;

  const yr = ["2021", "2023"];
  const labels = ["MARS building", "MARS road", "EO-OS trainstation (= solar field)", "EO-OS stadium (= solar field)", "EO-OS windmill", "EO-OS vehicle"];
  const val = (lab, y) => ({ "MARS building": d.mars.Building, "MARS road": d.mars.Road, "EO-OS trainstation (= solar field)": d["eo-os"].trainstation,
    "EO-OS stadium (= solar field)": d["eo-os"].stadium, "EO-OS windmill": d["eo-os"].windmill, "EO-OS vehicle": d["eo-os"].vehicle }[lab]?.[y] || 0);
  new Chart($("#chart-ai"), { type: "bar",
    data: { labels, datasets: yr.map((y, i) => ({ label: `NAIP ${y}`, data: labels.map((l) => val(l, y)), backgroundColor: i ? "#e8590c" : "#9aa5b1" })) },
    options: { indexAxis: "y", plugins: { legend: { position: "bottom" } }, scales: { x: { type: "logarithmic", title: { display: true, text: "detections (log scale)" } } } } });
}

function tables() {
  const s = state.summary;

  const det = (model) => {
    const rows = Object.entries(s.detections[model]).sort((a, b) => (b[1]["2023"] + b[1]["2021"]) - (a[1]["2023"] + a[1]["2021"]));
    return `<tr><th>Class</th><th class="num">2021</th><th class="num">2023</th><th class="num">Change</th></tr>` +
      rows.map(([lab, c]) => `<tr><td>${esc(label(lab))}</td><td class="num">${FMT.format(c["2021"])}</td><td class="num">${FMT.format(c["2023"])}</td><td class="num">${c["2023"] - c["2021"] >= 0 ? "+" : ""}${FMT.format(c["2023"] - c["2021"])}</td></tr>`).join("") +
      `<tr><td class="note" colspan="4">Published grid cells: ${s.detection_cells[model]["2021"]} (2021), ${s.detection_cells[model]["2023"]} (2023). Duplicates across neighbouring cells removed.</td></tr>`;
  };
  $("#tbl-mars").innerHTML = det("mars");
  $("#tbl-eoos").innerHTML = det("eo-os");
  $("#tbl-runs").innerHTML = `<tr><th>Workflow</th><th>Status</th><th class="num">Duration</th><th>Endpoint</th></tr>` +
    s.runs.map((r) => `<tr><td>${esc(r.workflow)}</td><td>${esc(r.status)}</td><td class="num">${r.minutes ?? "–"} min</td><td>${esc(r.endpoint)}</td></tr>`).join("");
}

function features() {
  const s = state.summary;
  const rows = [
    ["GeoCatalog (private STAC catalog)", "GA", "Stores imagery and AI results", "3 collections wa-energy-*"],
    ["Ingestion from Planetary Computer", "GA", "Copying 8 NAIP 0.6 m tiles (2021, 2023)", "8 AddItem operations succeeded"],
    ["Data API / raster tiles", "GA", "NAIP true color and color infrared in the map", "/data/collections/wa-energy-naip-lund-hill/items/{id}/tiles"],
    ["STAC API", "GA", "Listing images and results, live search from this app", "Live STAC search below"],
    ["Microsoft Entra ID", "GA", "Authentication; no keys in the browser", "Token added by the local backend"],
    ["<b>AI Workflow</b>", "Preview", "MARS and EO-OS inference on NAIP 2021 and 2023", `${s.runs.filter((r) => r.status === "Succeeded").length} successful runs, outputs published as STAC`],
    ["Model endpoints (Microsoft Foundry)", "Preview", "Registered as ingestion sources with a managed identity", [...new Set(s.runs.map((r) => r.endpoint))].join(", ")],
    ["<b>GeoStats</b>", "Preview", "Vegetation management at Lund Hill: NDVI inside the plant vs its surrounding area, 56 Sentinel-2 scenes 2020–2026",
      state.gs ? `${state.gs.runs.filter((r) => r.status === "Succeeded").length} successful runs, results in wa-energy-geostats-results` : "–"],
  ];
  $("#tbl-features").innerHTML = `<tr><th>Feature</th><th>Status</th><th>Used for</th></tr>` +
    rows.map(([f, st, use, ev]) => `<tr><td>${f}</td><td><span class="pill ${st === "Preview" ? "preview" : ""}">${st}</span></td><td>${use}</td></tr><tr><td class="evidence" colspan="3">${esc(ev)}</td></tr>`).join("");
}

async function evidence() {
  $("#evidence").textContent = "Checking the GeoCatalog…";
  try { $("#evidence").textContent = JSON.stringify(await getJSON("/api/evidence"), null, 1); }
  catch (e) { $("#evidence").textContent = "Unavailable: " + e.message + "\nRun 'az login', restart the app, then Refresh."; }
}

async function search() {
  const b = mapAfter.getBounds();
  const body = { collections: ["wa-energy-naip-lund-hill", "wa-energy-lund-hill-mars", "wa-energy-lund-hill-eo-os"],
    bbox: [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map((x) => +x.toFixed(5)), limit: 250 };
  $("#search").textContent = "Searching…";
  try {
    const r = await fetch("/api/stac/search", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).then((x) => x.json());
    const by = {};
    r.features.forEach((f) => { by[f.collection] = (by[f.collection] || 0) + 1; });
    $("#search").textContent = `POST /stac/search\n${JSON.stringify(r.request)}\n\n${r.matched} items matched\n${JSON.stringify(by, null, 1)}`;
  } catch (e) { $("#search").textContent = "Unavailable: " + e.message; }
}

async function sources() {
  const list = await getJSON("/data/sources.json");
  const cls = (p = "") => (p.startsWith("Main") ? "" : p.startsWith("Context") ? "ctx" : "preview");
  $("#sources").innerHTML = list.map((s) => `<div class="src"><h4>${esc(s.name)}${s.part ? ` <span class="pill ${cls(s.part)}">${esc(s.part)}</span>` : ""}</h4><dl>
    ${s.role ? `<dt>Role</dt><dd>${esc(s.role)}</dd>` : ""}<dt>Used for</dt><dd><b>${esc(s.used_for)}</b></dd><dt>Provider</dt><dd>${esc(s.provider)}</dd><dt>Details</dt><dd>${esc(s.details)}</dd>
    <dt>License</dt><dd>${esc(s.license)}</dd><dt>Link</dt><dd><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.url)}</a></dd></dl></div>`).join("");
}

/* ---------- Vegetation management (GeoStats) ---------- */
const VEG_PLANT = "lund-hill";

function vegetation() {
  const gs = state.gs, p = gs.series[VEG_PLANT], pts = p.points;
  const years = [...new Set(pts.map((x) => x.date.slice(0, 4)))].sort();
  const spring = (y, key) => Math.max(...pts.filter((x) => x.date.startsWith(y) && ["04", "05", "06"].includes(x.date.slice(5, 7))).map((x) => x[key]));
  const peak = years.map((y) => ({ y, plant: spring(y, "ndvi_plant"), area: spring(y, "ndvi_control") }));
  const phase = (y) => (y < "2022" ? "Before" : y === "2022" ? "Construction" : "In operation");
  new Chart($("#chart-veg-peak"), { type: "bar",
    data: { labels: years, datasets: [
      { label: "Lund Hill Solar (inside the plant)", data: peak.map((x) => x.plant), backgroundColor: peak.map((x) => (x.y === "2022" ? "#f4a623" : "#e8590c")) },
      { label: "Surrounding area (300–1,000 m)", data: peak.map((x) => x.area), backgroundColor: "#1a9850" }] },
    options: { plugins: { legend: { position: "bottom" } }, scales: { y: { min: 0, title: { display: true, text: "spring peak NDVI" } } } } });
  $("#tbl-veg").innerHTML = `<tr><th>Year</th><th>Phase</th><th class="num">Plant</th><th class="num">Surrounding area</th><th class="num">Difference</th></tr>` +
    peak.map((x) => `<tr${x.y === "2022" ? ' class="sel"' : ""}><td>${x.y}</td><td>${phase(x.y)}</td><td class="num">${x.plant.toFixed(2)}</td><td class="num">${x.area.toFixed(2)}</td><td class="num">${(x.plant - x.area >= 0 ? "+" : "") + (x.plant - x.area).toFixed(2)}</td></tr>`).join("");
  new Chart($("#chart-veg-all"), { type: "line",
    data: { labels: pts.map((x) => x.date), datasets: [
      { label: "Inside the plant", data: pts.map((x) => x.ndvi_plant), borderColor: "#e8590c", backgroundColor: "#e8590c", tension: 0.2 },
      { label: "Surrounding area", data: pts.map((x) => x.ndvi_control), borderColor: "#1a9850", backgroundColor: "#1a9850", borderDash: [5, 3], tension: 0.2 }] },
    options: { plugins: { legend: { position: "bottom" } }, scales: { y: { title: { display: true, text: "mean NDVI" } }, x: { ticks: { maxRotation: 60, minRotation: 45 } } } } });
  $("#tbl-gs-runs").innerHTML = `<tr><th>Computation</th><th>Status</th><th class="num">Scenes × zones</th><th>Result item</th></tr>` +
    gs.runs.map((r) => `<tr><td>${esc(r.computation)}</td><td>${esc(r.status)}</td><td class="num">${esc(r.items)}</td><td>${esc(r.result_item)}</td></tr>`).join("");
  document.querySelector('#tabs button[data-tab="geostats"]').addEventListener("click", () => {
    if (!$("#chk-gszones").checked) { $("#chk-gszones").checked = true; $("#chk-gszones").onchange({ target: $("#chk-gszones") }); }
    mapAfter.fitBounds([[-120.277, 45.851], [-120.201, 45.897]], { padding: 30 });
  });
}

/* ---------- Start ---------- */
(async function init() {
  const [summary, naip, gs] = await Promise.all([getJSON("/data/summary.json"),
    getJSON("/api/naip/items").catch(() => null), getJSON("/data/geostats_construction.json").catch(() => null)]);
  state.summary = summary;
  if (summary.explorer_url) $("#catalog-badge").href = summary.explorer_url;
  if (summary.geocatalog) $("#catalog-badge").textContent = `GeoCatalog ${summary.geocatalog} ↗`;
  state.gs = gs;
  state.naip = (naip || summary.naip).map((i) => ({ ...i, year: i.date.slice(0, 4) }));
  state.years = [...new Set(state.naip.map((i) => i.year))].sort();
  kpis();
  tables();
  features();
  sources();
  await mapsReady;
  eachMap((m) => { addLayers(m); setNaip(m, yearOf(m)); });
  wireControls();
  if (state.gs) vegetation();
  $("#btn-evidence").onclick = evidence;
  $("#btn-search").onclick = search;
  evidence();
  // Deep links for presenting, e.g. #tab=ai&render=color-infrared
  const h = new URLSearchParams(location.hash.slice(1));
  if (h.get("render")) { $("#sel-render").value = h.get("render"); $("#sel-render").onchange({ target: $("#sel-render") }); }
  if (h.get("tab")) openTab(h.get("tab"));
})();
