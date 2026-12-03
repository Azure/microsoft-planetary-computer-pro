"""Create wa-energy-naip-lund-hill and ingest NAIP 0.6 m tiles (2021 = before, 2023 = after) from Planetary Computer."""
import time

import planetary_computer as pc
import requests

import geocatalog as g

COLLECTION = f"{g.PREFIX}naip-lund-hill"
MPC = "https://planetarycomputer.microsoft.com/api/stac/v1"
# Lund Hill Solar footprint (OpenStreetMap way 1164292196).
BBOX = [-120.2624431, 45.8594252, -120.2157959, 45.8880787]
YEARS = ["2021", "2023"]
KEEP_ASSETS = ("image", "thumbnail")


def collection_json():
    src = requests.get(f"{MPC}/collections/naip", timeout=60).json()
    return {
        "type": "Collection", "stac_version": "1.0.0", "id": COLLECTION,
        "title": "Lund Hill Solar \u2013 NAIP 0.6 m (2021 before, 2023 after)",
        "description": (
            "USDA NAIP aerial imagery (red, green, blue, near-infrared; 0.6 m) over Lund Hill Solar, Klickitat County, "
            "Washington. 2021 shows the site before construction; 2023 shows the 150 MW plant (online October 2022). "
            "Copied from the Microsoft Planetary Computer `naip` collection. Input for AI Workflow (MARS, EO-OS)."
        ),
        "license": "proprietary",
        "keywords": ["NAIP", "solar", "Lund Hill", "Washington", "energy", "AI Workflow"],
        "providers": src.get("providers", []),
        "links": [{"rel": "license", "href": "https://www.fsa.usda.gov/help/policies-and-links", "title": "Public Domain"},
                  {"rel": "via", "href": f"{MPC}/collections/naip", "title": "Planetary Computer NAIP"}],
        "extent": {"spatial": {"bbox": [BBOX]}, "temporal": {"interval": [["2021-01-01T00:00:00Z", "2023-12-31T23:59:59Z"]]}},
        "item_assets": {k: v for k, v in src.get("item_assets", {}).items() if k in KEEP_ASSETS},
        "summaries": {"gsd": [0.6], "eo:bands": src.get("summaries", {}).get("eo:bands", [])},
        "stac_extensions": ["https://stac-extensions.github.io/item-assets/v1.0.0/schema.json"],
    }


def mpc_items():
    out = []
    for year in YEARS:
        r = requests.post(f"{MPC}/search", json={"collections": ["naip"], "bbox": BBOX,
                                                 "datetime": f"{year}-01-01/{year}-12-31", "limit": 20}, timeout=60)
        out += r.json()["features"]
    return out


def prepare(item):
    item = pc.sign(item)
    item["collection"] = COLLECTION
    item["assets"] = {k: v for k, v in item["assets"].items() if k in KEEP_ASSETS}
    item["links"] = [{"rel": "collection", "href": f"{g.CATALOG}/stac/collections/{COLLECTION}", "type": "application/json"}]
    item["properties"].setdefault("gsd", 0.6)
    return item


def main():
    if g.request("GET", f"/stac/collections/{COLLECTION}", ok=(200, 404)).status_code == 404:
        r = g.request("POST", "/stac/collections", params={"api-version": g.STAC_API}, body=collection_json())
        print("create collection", r.status_code)
        g.log_created("collection", COLLECTION, note="NAIP before/after for Lund Hill Solar")
        time.sleep(15)
    existing = {f["id"] for f in g.get_json(f"/stac/collections/{COLLECTION}/items", {"limit": 100})["features"]}
    ops = {}
    for item in mpc_items():
        if item["id"] in existing:
            print("skip", item["id"])
            continue
        r = g.request("POST", f"/stac/collections/{COLLECTION}/items", params={"api-version": g.STAC_API}, body=prepare(item))
        loc = r.headers.get("location") or r.headers.get("operation-location") or ""
        ops[item["id"]] = loc.rstrip("/").split("/")[-1].split("?")[0]
        print("ingest", item["id"], r.status_code, ops[item["id"]])
    for item_id, op_id in ops.items():
        res = g.wait_operation(op_id, timeout=1800)
        print(" ->", item_id, res.get("status"), (res.get("error") or {}).get("message", "")[:300])
        if res.get("status") == "Succeeded":
            g.log_created("item", item_id, collection=COLLECTION)


if __name__ == "__main__":
    main()
