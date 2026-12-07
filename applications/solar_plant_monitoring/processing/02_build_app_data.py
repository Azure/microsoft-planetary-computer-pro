"""Build the static data used by the web app (app/data).

- AI Workflow outputs (GeoCatalog): MARS and EO-OS detections for 2021 and 2023, run history, NAIP items.
- Map context (OpenStreetMap): power lines, wind turbines and the solar plant footprint.
"""
import io
import json
import time

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import LineString, Point, Polygon, mapping

import geocatalog as g
from config import AI_API, AI_IMAGE_MODELS, CONTEXT_BBOX, EXPLORER_URL, GEOCATALOG

APP = g.ROOT / "app"
DATA = APP / "data"
NAIP = f"{g.PREFIX}naip-lund-hill"
OUTPUTS = {"mars": f"{g.PREFIX}lund-hill-mars", "eo-os": f"{g.PREFIX}lund-hill-eo-os"}
MIN_LINE_KV = 69


def write_geojson(name, features):
    fc = {"type": "FeatureCollection", "features": features}
    (DATA / name).write_text(json.dumps(fc, separators=(",", ":")), encoding="utf-8")
    print("wrote", name, len(features), "features")


def feat(geom, **props):
    return {"type": "Feature", "geometry": mapping(geom), "properties": props}


def overpass():
    w, s, e, n = CONTEXT_BBOX
    b = f"{s},{w},{n},{e}"
    q = (f'[out:json][timeout:180];(way["power"="line"]({b});node["generator:source"="wind"]({b});'
         f'way["power"="plant"]["plant:source"~"solar|wind"]({b});relation["power"="plant"]["plant:source"~"solar|wind"]({b}););out geom;')
    for attempt in range(5):
        r = requests.post("https://overpass-api.de/api/interpreter", data={"data": q}, timeout=240,
                          headers={"User-Agent": "mpcpro-wa-energy-demo"})
        if r.status_code == 200:
            return r.json()["elements"]
        time.sleep(20 * (attempt + 1))
    r.raise_for_status()


def kv(tags):
    volts = [int(v) for v in tags.get("voltage", "").split(";") if v.isdigit()]
    return max(volts) // 1000 if volts else 0


def polygons(e):
    if e["type"] == "way" and e.get("geometry"):
        return [Polygon([(p["lon"], p["lat"]) for p in e["geometry"]])]
    return [Polygon([(p["lon"], p["lat"]) for p in m["geometry"]])
            for m in e.get("members", []) if m.get("role") == "outer" and m.get("geometry") and len(m["geometry"]) >= 4]


def osm_layers():
    osm = overpass()
    tags = lambda e: e.get("tags", {})
    lines = [feat(LineString([(p["lon"], p["lat"]) for p in e["geometry"]]), kv=kv(tags(e)), name=tags(e).get("name", ""),
                  operator=tags(e).get("operator", ""))
             for e in osm if e["type"] == "way" and tags(e).get("power") == "line" and e.get("geometry") and kv(tags(e)) >= MIN_LINE_KV]
    turbines = [feat(Point(e["lon"], e["lat"])) for e in osm if e["type"] == "node"]
    plants = [feat(poly, name=tags(e).get("name", ""), source=tags(e).get("plant:source", ""),
                   output=tags(e).get("plant:output:electricity", ""), start_date=tags(e).get("start_date", ""))
              for e in osm if tags(e).get("power") == "plant" for poly in polygons(e)]
    write_geojson("power_lines.geojson", lines)
    write_geojson("wind_turbines.geojson", turbines)
    write_geojson("plants.geojson", plants)
    return {"power_lines": len(lines), "wind_turbines": len(turbines), "plants": len(plants)}


def detections():
    counts, items_meta = {}, {}
    for model, cid in OUTPUTS.items():
        items = g.get_json(f"/stac/collections/{cid}/items", {"limit": 500})["features"]
        tok = g.sas_token(cid)
        frames = []
        for it in items:
            year = it["properties"]["workflow_id"][-4:]
            b = requests.get(f"{it['assets']['geojson']['href']}?{tok}", timeout=120).content
            df = pd.read_parquet(io.BytesIO(b), columns=["label", "score", "geometry"])
            df["year"] = year
            frames.append(df)
        df = pd.concat(frames, ignore_index=True)
        gdf = gpd.GeoDataFrame(df, geometry=gpd.GeoSeries.from_wkb(df["geometry"]), crs="EPSG:4326")
        # Neighbouring grid cells can report the same object twice; drop exact duplicates.
        gdf = gdf.loc[~gdf.assign(wkb=gdf.geometry.to_wkb()).duplicated(["year", "label", "wkb"])]
        write_geojson(f"detections_{model}.geojson",
                      [feat(geom, label=lab, score=round(float(sc), 3), year=yr)
                       for geom, lab, sc, yr in zip(gdf.geometry, gdf["label"], gdf["score"], gdf["year"])])
        counts[model] = {lab: {y: int(((gdf["label"] == lab) & (gdf["year"] == y)).sum()) for y in ("2021", "2023")}
                         for lab in sorted(gdf["label"].unique())}
        items_meta[model] = {y: sum(1 for it in items if it["properties"]["workflow_id"].endswith(y)) for y in ("2021", "2023")}
    return counts, items_meta


def runs():
    out = []
    for model in AI_IMAGE_MODELS:
        for year in ("2021", "2023"):
            wid = f"{g.PREFIX}lund-hill-{model}-{year}"
            wf = g.get_json(f"/ai/workflows/{wid}", {"api-version": AI_API})
            rs = g.get_json(f"/ai/workflows/{wid}/runs", {"api-version": AI_API, "top": 20}).get("value", [])
            ok = [x for x in rs if x["status"] == "Succeeded"]
            last = max(ok or rs, key=lambda x: x.get("createdAt", "")) if rs else {}
            start, end = last.get("createdAt"), last.get("lastModifiedAt")
            minutes = None
            if start and end:
                minutes = round((pd.Timestamp(end) - pd.Timestamp(start)).total_seconds() / 60, 1)
            out.append({"workflow": wid, "model": wf["modelId"], "year": year, "run_id": last.get("id"), "status": last.get("status"),
                        "started": start, "finished": end, "minutes": minutes,
                        "endpoint": wf.get("modelEndpoint", "").split("//")[-1].split(".")[0],
                        "hyperparameters": wf.get("modelHyperparameters"), "output_collection": wf.get("outputCollectionId")})
    return out


def naip_items():
    feats = g.get_json(f"/stac/collections/{NAIP}/items", {"limit": 50})["features"]
    return sorted(({"id": f["id"], "date": f["properties"]["datetime"][:10], "gsd": f["properties"].get("gsd"), "bbox": f["bbox"]}
                   for f in feats), key=lambda i: (i["date"], i["id"]))


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    context = osm_layers()
    counts, cells = detections()
    summary = {
        "built_at": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
        "geocatalog": GEOCATALOG, "catalog_url": g.CATALOG, "explorer_url": EXPLORER_URL,
        "context": context,
        "detections": counts, "detection_cells": cells,
        "runs": runs(), "naip": naip_items(),
    }
    (DATA / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wrote summary.json")


if __name__ == "__main__":
    main()
