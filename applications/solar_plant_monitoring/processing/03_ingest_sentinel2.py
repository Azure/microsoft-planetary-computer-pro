"""Create wa-energy-sentinel2 and ingest a Sentinel-2 L2A time series over the three solar plants (GeoStats input).

Selection: for each MGRS tile (10TGR: Lund Hill; 10TGS: Goose Prairie and Ostrea) and each window of each
year 2020-2026 (Apr-May, Jun-Jul, Aug-Sep, Oct), the clearest scene with tile cloud cover < 10 %.
Scenes from processing baseline 04.00 onward carry a +1000 offset; the GeoStats formulas handle both cases.
"""
import time

import planetary_computer as pc
import requests

import geocatalog as g

COLLECTION = f"{g.PREFIX}sentinel2"
MPC = "https://planetarycomputer.microsoft.com/api/stac/v1"
TILES = {"10TGR": (-120.2391, 45.8738), "10TGS": (-120.10, 46.535)}
YEARS = range(2020, 2027)
WINDOWS = [("04-01", "05-31"), ("06-01", "07-31"), ("08-01", "09-30"), ("10-01", "10-31")]
KEEP = ("B02", "B04", "B08", "B11", "SCL", "visual")
BBOX = [-120.27, 45.85, -119.93, 46.55]


def collection_json():
    # Providers and band definitions come from the public Planetary Computer sentinel-2-l2a collection.
    src = requests.get(f"{MPC}/collections/sentinel-2-l2a", timeout=120).json()
    return {
        "type": "Collection", "stac_version": "1.0.0", "id": COLLECTION,
        "title": "Washington solar plants \u2013 Sentinel-2 L2A 2020-2026",
        "description": (
            "Sentinel-2 L2A time series (tiles 10TGR and 10TGS, April to October, 2020-2026) over three solar plants "
            "in Washington: Lund Hill (150 MW, 2022), Goose Prairie (80 MW, 2024) and Ostrea (80 MW, 2026). "
            "Copied from Microsoft Planetary Computer (sentinel-2-l2a). Input of the GeoStats construction-monitoring analysis."
        ),
        "license": "proprietary",
        "keywords": ["Sentinel-2", "Copernicus", "solar", "Washington", "energy", "GeoStats"],
        "providers": src["providers"],
        "links": [{"rel": "license", "href": "https://scihub.copernicus.eu/twiki/pub/SciHubWebPortal/TermsConditions/Sentinel_Data_Terms_and_Conditions.pdf",
                   "title": "Copernicus Sentinel data terms"}],
        "extent": {"spatial": {"bbox": [BBOX]}, "temporal": {"interval": [["2020-04-01T00:00:00Z", "2026-10-31T23:59:59Z"]]}},
        # EO common names on each band asset let GeoStats map red/nir/blue/swir16 to the right asset.
        "item_assets": {k: v for k, v in src["item_assets"].items() if k in KEEP},
        "stac_extensions": ["https://stac-extensions.github.io/item-assets/v1.0.0/schema.json",
                            "https://stac-extensions.github.io/eo/v1.1.0/schema.json"],
    }


def baseline(item):
    return float(item["properties"].get("s2:processing_baseline", "0"))


def select():
    chosen = []
    for tile, (x, y) in TILES.items():
        for year in YEARS:
            for start, end in WINDOWS:
                body = {"collections": ["sentinel-2-l2a"], "intersects": {"type": "Point", "coordinates": [x, y]},
                        "datetime": f"{year}-{start}/{year}-{end}", "limit": 100,
                        "query": {"eo:cloud_cover": {"lt": 10}, "s2:mgrs_tile": {"eq": tile}}}
                feats = requests.post(f"{MPC}/search", json=body, timeout=120).json()["features"]
                # Before 2022-01-25 Planetary Computer serves baselines < 04.00; keep periods homogeneous.
                feats = [f for f in feats if (baseline(f) >= 4.0) == (f["properties"]["datetime"] >= "2022-01-25")]
                if feats:
                    chosen.append(min(feats, key=lambda f: f["properties"]["eo:cloud_cover"]))
    return chosen


def prepare(item):
    item = pc.sign(item)
    item["collection"] = COLLECTION
    item["assets"] = {k: v for k, v in item["assets"].items() if k in KEEP}
    item["links"] = [{"rel": "collection", "href": f"{g.CATALOG}/stac/collections/{COLLECTION}", "type": "application/json"}]
    return item


def main():
    if g.request("GET", f"/stac/collections/{COLLECTION}", ok=(200, 404)).status_code == 404:
        r = g.request("POST", "/stac/collections", params={"api-version": g.STAC_API}, body=collection_json())
        print("create collection", r.status_code)
        g.log_created("collection", COLLECTION, note="Sentinel-2 time series for GeoStats")
        time.sleep(15)
    existing = {f["id"] for f in g.get_json(f"/stac/collections/{COLLECTION}/items", {"limit": 500})["features"]}
    items = select()
    print("selected", len(items), "scenes;", len(existing), "already in the catalog")
    ops = {}
    for item in items:
        if item["id"] in existing:
            continue
        r = g.request("POST", f"/stac/collections/{COLLECTION}/items", params={"api-version": g.STAC_API}, body=prepare(item))
        loc = r.headers.get("location") or r.headers.get("operation-location") or ""
        ops[item["id"]] = loc.rstrip("/").split("/")[-1].split("?")[0]
    print("submitted", len(ops))
    failed = []
    for item_id, op_id in ops.items():
        res = g.wait_operation(op_id, timeout=3600)
        if res.get("status") == "Succeeded":
            g.log_created("item", item_id, collection=COLLECTION)
        else:
            failed.append(item_id)
            print(" ->", item_id, res.get("status"), (res.get("error") or {}).get("message", "")[:300])
    print("done:", len(ops) - len(failed), "succeeded,", len(failed), "failed")


if __name__ == "__main__":
    main()
