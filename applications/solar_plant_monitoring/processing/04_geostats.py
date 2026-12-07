"""Construction monitoring with GeoStats (MPC Pro private preview): NDVI and BSI inside each solar plant, 2020-2026.

Zones: the OpenStreetMap footprint of each plant, plus a control ring (300-1,000 m outside the footprint) of
land that didn't change. One mean per zone and Sentinel-2 scene, computed in the GeoCatalog.
Usage: python 04_geostats.py [zones|setup|run|fetch|all]
"""
import io
import json
import sys
import time

import numpy as np
import pandas as pd
import requests
import shapely
from pyproj import Transformer
from shapely.geometry import Polygon, mapping, shape

import geocatalog as g

RASTER = f"{g.PREFIX}sentinel2"
RESULTS = f"{g.PREFIX}geostats-results"
API = {"api-version": g.GEOSTATS_API}
OUT = g.ROOT / "geostats"
ZONES = OUT / "zones.geojson"
PLANTS = {  # OpenStreetMap way IDs
    "lund-hill": {"osm": 1164292196, "name": "Lund Hill Solar", "mw": 150, "online": "2022-10"},
    "goose-prairie": {"osm": 1412271649, "name": "Goose Prairie Solar", "mw": 80, "online": "2024-12"},
    "ostrea": {"osm": 1557683323, "name": "Ostrea Solar", "mw": 80, "online": "2026-09"},
}
RING_M = (300, 1000)
SPLIT = "2022-01-25"  # first Sentinel-2 processing baseline 04.00 (+1000 offset)


def nd(a, b, off):
    a, b = (f"({a} - 1000)", f"({b} - 1000)") if off else (a, b)
    return f"({a} - {b}) / ({a} + {b})"


def bsi(off):
    s, r, n, b = [f"({x} - 1000)" if off else x for x in ("swir16", "red", "nir", "blue")]
    return f"(({s} + {r}) - ({n} + {b})) / (({s} + {r}) + ({n} + {b}))"


BANDS = {"nir": {"assetKey": "B08"}, "red": {"assetKey": "B04"}, "blue": {"assetKey": "B02"}, "swir16": {"assetKey": "B11"}}
FORMULAS = {}
for suffix, off, label in (("pre04", False, "processing baseline < 04.00, no offset"), ("post04", True, "baseline >= 04.00, -1000 offset removed")):
    FORMULAS[f"wa-ndvi-{suffix}"] = {"description": f"NDVI Sentinel-2 L2A ({label})", "expression": nd("nir", "red", off),
                                     "bandMapping": {k: BANDS[k] for k in ("nir", "red")}}
    FORMULAS[f"wa-bsi-{suffix}"] = {"description": f"Bare Soil Index Sentinel-2 L2A ({label})", "expression": bsi(off),
                                    "bandMapping": BANDS}

SCL_MASK = {
    "asset": "SCL",
    "classes": {"nodata": 0, "saturated": 1, "darkArea": 2, "cloudShadow": 3, "vegetation": 4, "bare": 5,
                "water": 6, "unclassified": 7, "cloud": 8, "cloudHigh": 9, "cirrus": 10, "snow": 11},
    "exclude": ["nodata", "saturated", "cloudShadow", "water", "cloud", "cloudHigh", "cirrus", "snow"],
}
COMPUTATIONS = {
    f"wa-gs-construction-pre04": {"window": f"2020-01-01T00:00:00Z/{SPLIT}T00:00:00Z", "suffix": "pre04"},
    f"wa-gs-construction-post04": {"window": f"{SPLIT}T00:00:00Z/2026-11-30T23:59:59Z", "suffix": "post04"},
}


def computation(c):
    return {"dataSource": {"source": "self", "datetime": c["window"]}, "mask": SCL_MASK,
            "calculations": [{"formulaId": f"wa-ndvi-{c['suffix']}"}, {"formulaId": f"wa-bsi-{c['suffix']}"}],
            "statistics": ["mean", "median", "count"], "observationStrategy": {"mode": "item"}}


def save(name, obj):
    (OUT / f"{name}.json").write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")


def poll(url, every=10, timeout=3600):
    deadline = time.time() + timeout
    while time.time() < deadline:
        op = requests.get(url, headers=g.headers(), timeout=60).json()
        if op.get("status") in ("Succeeded", "Failed", "Canceled"):
            return op
        time.sleep(every)
    raise TimeoutError(url)


def zones():
    ids = ",".join(str(p["osm"]) for p in PLANTS.values())
    for attempt in range(5):
        r = requests.post("https://overpass-api.de/api/interpreter", data={"data": f"[out:json][timeout:90];way(id:{ids});out geom;"},
                          timeout=180, headers={"User-Agent": "mpcpro-wa-energy-demo"})
        if r.status_code == 200:
            break
        time.sleep(20 * (attempt + 1))
    geoms = {e["id"]: Polygon([(p["lon"], p["lat"]) for p in e["geometry"]]) for e in r.json()["elements"]}
    to_utm = Transformer.from_crs(4326, 32610, always_xy=True).transform
    to_ll = Transformer.from_crs(32610, 4326, always_xy=True).transform
    conv = lambda geom, f: shapely.transform(geom, lambda c: np.column_stack(f(c[:, 0], c[:, 1])))
    utm = {k: conv(geoms[p["osm"]], to_utm) for k, p in PLANTS.items()}
    others = shapely.union_all([gm.buffer(RING_M[0]) for gm in utm.values()])
    feats = []
    for k, p in PLANTS.items():
        ring = utm[k].buffer(RING_M[1]).difference(others)
        for zone, geom in (("plant", utm[k]), ("control", ring)):
            ll = conv(geom, to_ll)
            feats.append({"type": "Feature", "geometry": json.loads(json.dumps(mapping(shapely.set_precision(ll, 1e-6)))),
                          "properties": {"zone_id": f"{k}-{zone}", "plant": k, "zone": zone, "name": p["name"], "mw": p["mw"],
                                         "online": p["online"], "area_ha": round(geom.area / 10000, 1)}})
    ZONES.write_text(json.dumps({"type": "FeatureCollection", "features": feats}), encoding="utf-8")
    print("zones:", [(f["properties"]["zone_id"], f["properties"]["area_ha"]) for f in feats], ZONES.stat().st_size, "bytes")


def setup():
    if g.request("GET", f"/stac/collections/{RESULTS}", ok=(200, 404)).status_code == 404:
        col = {"type": "Collection", "stac_version": "1.0.0", "id": RESULTS,
               "title": "Washington solar plants \u2013 GeoStats construction monitoring",
               "description": "Zonal statistics computed by GeoStats (MPC Pro, preview): mean NDVI and Bare Soil Index inside "
                              "three solar plant footprints and their control rings, for each Sentinel-2 scene 2020-2026.",
               "license": "proprietary", "keywords": ["GeoStats", "zonal statistics", "solar", "Washington"],
               "providers": [{"name": "Washington energy demo \u2013 Microsoft Planetary Computer Pro", "roles": ["processor"]}],
               "links": [],
               "extent": {"spatial": {"bbox": [[-120.27, 45.85, -119.93, 46.55]]},
                          "temporal": {"interval": [["2020-04-01T00:00:00Z", "2026-10-31T23:59:59Z"]]}}}
        print("create results collection", g.request("POST", "/stac/collections", params={"api-version": g.STAC_API}, body=col).status_code)
        g.log_created("collection", RESULTS, note="GeoStats result tables")
        time.sleep(15)
    for fid, f in FORMULAS.items():
        body = {"id": fid, "name": fid, **f}
        r = g.request("PUT", f"/stac/collections/{RASTER}/formulas/{fid}", params=API, body=body)
        print("formula", fid, r.status_code)
        save(f"formula_{fid}", {"request": body, "status": r.status_code})
        g.log_created("geostats-formula", fid, collection=RASTER)
    for cid, c in COMPUTATIONS.items():
        body = computation(c)
        r = g.request("PUT", f"/stac/collections/{RASTER}/computations/zonal-statistics/{cid}", params=API, body=body)
        print("computation", cid, r.status_code)
        save(f"computation_{cid}", {"request": body, "status": r.status_code})
        g.log_created("geostats-computation", cid, collection=RASTER)


def run():
    features = {"geoJson": json.loads(ZONES.read_text(encoding="utf-8")), "geometryIdColumn": "zone_id"}
    runs_path = OUT / "runs.json"
    runs = json.loads(runs_path.read_text(encoding="utf-8")) if runs_path.exists() else {}
    for cid, c in COMPUTATIONS.items():
        if runs.get(cid, {}).get("status") == "Succeeded":
            print("skip", cid, "(already succeeded)")
            continue
        est_body = {"dataSource": computation(c)["dataSource"], "input": {"features": features, "mode": "zonal"},
                    "observationStrategy": {"mode": "item"}}
        r = g.request("POST", f"/stac/collections/{RASTER}/computations/zonal-statistics:estimate", params=API, body=est_body)
        est = poll(r.headers["operation-location"])
        print("estimate", cid, est.get("status"), est.get("additionalInformation"))
        save(f"estimate_{cid}", est)
        if est.get("status") != "Succeeded":
            raise SystemExit(f"estimate failed for {cid}")
        run_body = {"input": {"features": features, "mode": "zonal"},
                    "output": {"stacCollectionId": RESULTS, "writeMode": "overwrite", "format": "geoparquet"}}
        r = g.request("POST", f"/stac/collections/{RASTER}/computations/zonal-statistics/{cid}:run", params=API, body=run_body)
        runs[cid] = {"operation": r.headers["operation-location"], "submitted": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        runs_path.write_text(json.dumps(runs, indent=1), encoding="utf-8")
        op = poll(runs[cid]["operation"])
        runs[cid].update(status=op.get("status"), finished=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), operation_result=op)
        runs_path.write_text(json.dumps(runs, indent=1, ensure_ascii=False), encoding="utf-8")
        print("run", cid, op.get("status"), json.dumps(op.get("error") or op.get("additionalInformation"))[:600])


def fetch():
    runs = json.loads((OUT / "runs.json").read_text(encoding="utf-8"))
    items = {it["id"]: it for it in g.get_json(f"/stac/collections/{RESULTS}/items", {"limit": 100})["features"]}
    tok = g.sas_token(RESULTS)
    frames = []
    for cid, info in runs.items():
        if info.get("status") != "Succeeded":
            continue
        op_id = info["operation"].rstrip("/").split("/")[-1].split("?")[0]
        it = items.get(f"geostats-{op_id}")
        if not it:
            print("no result item for", cid)
            continue
        info["result_item_id"] = it["id"]
        g.log_created("item", it["id"], collection=RESULTS, note=f"GeoStats result of {cid}")
        asset = next(a for a in it["assets"].values() if "parquet" in a.get("type", ""))
        df = pd.read_parquet(io.BytesIO(requests.get(f"{asset['href']}?{tok}", timeout=300).content))
        suffix = COMPUTATIONS[cid]["suffix"]
        df = df.rename(columns=lambda c: c.replace(f"wa-ndvi-{suffix}", "ndvi").replace(f"wa-bsi-{suffix}", "bsi"))
        df["computation"], df["geostats_result_item"] = cid, it["id"]
        frames.append(df.drop(columns=[c for c in df.columns if c == "geometry"]))
        print(cid, it["id"], len(df), "rows")
    df = pd.concat(frames, ignore_index=True)
    df.to_csv(OUT / "result_construction.csv", index=False)
    print("columns:", list(df.columns))
    (OUT / "runs.json").write_text(json.dumps(runs, indent=1, ensure_ascii=False), encoding="utf-8")


def app_data():
    """Export the GeoStats series and zones for the web app (app/data/geostats_construction.json, geostats_zones.geojson)."""
    df = pd.read_csv(OUT / "result_construction.csv")
    df["date"] = df["timestamp"].str[:10]
    runs = json.loads((OUT / "runs.json").read_text(encoding="utf-8"))
    series = {}
    for k, p in PLANTS.items():
        rows = []
        for date, gp in df[df["geometry_id"].str.startswith(k + "-")].groupby("date"):
            z = {r["geometry_id"].rsplit("-", 1)[1]: r for _, r in gp.iterrows()}
            if {"plant", "control"} <= z.keys():
                rows.append({"date": date, "item": z["plant"]["item_id"],
                             **{f"{m}_{zone}": round(float(z[zone][f"{m}_mean"]), 4) for m in ("ndvi", "bsi") for zone in ("plant", "control")}})
        series[k] = {**{x: p[x] for x in ("name", "mw", "online")}, "points": rows}
    out = {"series": series,
           "runs": [{"computation": cid, "status": r.get("status"), "result_item": r.get("result_item_id"),
                     "items": (r.get("operation_result") or {}).get("additionalInformation", {}).get("TotalSuccessfulItems")}
                    for cid, r in runs.items()]}
    app = g.ROOT / "app" / "data"
    (app / "geostats_construction.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    (app / "geostats_zones.geojson").write_text(ZONES.read_text(encoding="utf-8"), encoding="utf-8")
    print("wrote app data:", {k: len(v["points"]) for k, v in series.items()})


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    step = sys.argv[1] if len(sys.argv) > 1 else "all"
    if step in ("zones", "all"):
        zones()
    if step in ("setup", "all"):
        setup()
    if step in ("run", "all"):
        run()
    if step in ("fetch", "all"):
        fetch()
    if step in ("app", "fetch", "all"):
        app_data()
