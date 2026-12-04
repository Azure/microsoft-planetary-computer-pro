"""Run MARS and EO-OS with AI Workflow on Lund Hill Solar, NAIP 2021 (before) vs 2023 (after).

Usage:  python run_workflows.py [mars|eo-os ...]     (default: both models)
Each run uses GPU time on the endpoint owner's subscription.
"""
import sys
import time

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "processing"))
import geocatalog as g  # noqa: E402
from config import AI_API, AI_IMAGE_MODELS, model_endpoint  # noqa: E402

INPUT = f"{g.PREFIX}naip-lund-hill"
AOI = {"kind": "BoundingBox", "bbox": [-120.2624431, 45.8594252, -120.2157959, 45.8880787]}
PERIODS = {"2021": ("2021-01-01T00:00:00Z", "2022-01-01T00:00:00Z"),
           "2023": ("2023-01-01T00:00:00Z", "2024-01-01T00:00:00Z")}
HYPER = {"mars": {"categories": ["Building", "Road"]}, "eo-os": {"threshold": 0.5}}
P = {"api-version": AI_API}


def output_collection(model):
    cid = f"{g.PREFIX}lund-hill-{model}"
    if g.request("GET", f"/stac/collections/{cid}", ok=(200, 404)).status_code == 404:
        body = {
            "type": "Collection", "stac_version": "1.0.0", "id": cid,
            "title": f"Lund Hill Solar \u2013 {model.upper()} detections (NAIP 2021 vs 2023)",
            "description": f"AI Workflow output of {AI_IMAGE_MODELS[model]['model_id']} over Lund Hill Solar, Washington.",
            "license": "proprietary",
            "extent": {"spatial": {"bbox": [AOI["bbox"]]}, "temporal": {"interval": [["2021-01-01T00:00:00Z", None]]}},
            "links": [],
            "item_assets": {
                "image": {"type": "image/tiff; application=geotiff; profile=cloud-optimized", "roles": ["data"],
                          "title": "Imagery with detections"},
                "geojson": {"type": "application/geo+json", "roles": ["data"], "title": "Detections"},
            },
        }
        g.request("POST", "/stac/collections", params={"api-version": g.STAC_API}, body=body)
        g.log_created("collection", cid, note=f"AI Workflow output ({model})")
        time.sleep(15)
    return cid


def workflow(model, year, out):
    start, end = PERIODS[year]
    m = AI_IMAGE_MODELS[model]
    return {
        "displayName": f"Lund Hill Solar {model.upper()} {year}",
        "description": f"{model.upper()} on NAIP {year}, Lund Hill Solar (WA energy demo)",
        "modelId": m["model_id"],
        "modelEndpoint": model_endpoint(model),
        "areaOfInterest": AOI,
        "modelInput": {"image_data": {
            "collectionId": INPUT,
            "filter": {"op": "and", "args": [{"op": ">=", "args": [{"property": "datetime"}, start]},
                                             {"op": "<", "args": [{"property": "datetime"}, end]}]},
            # sortBy is omitted: the service rejects the documented array form (each year has one acquisition date anyway).
            "limit": 4,
        }},
        "modelHyperparameters": HYPER[model],
        "outputCollectionId": out,
        "outputSize": {"kind": "FixedSize", "width": 1000, "height": 1000},
    }


def main():
    models = sys.argv[1:] or list(AI_IMAGE_MODELS)
    runs = {}
    for model in models:
        out = output_collection(model)
        for year in PERIODS:
            wid = f"{g.PREFIX}lund-hill-{model}-{year}"
            g.request("PUT", f"/ai/workflows/{wid}", params=P, body=workflow(model, year, out))
            g.log_created("ai-workflow", wid, model=model)
            run = g.request("POST", f"/ai/workflows/{wid}:run", params=P).json()
            runs[wid] = run["id"]
            print("started", wid, run["id"], run["status"])
    pending = dict(runs)
    deadline = time.time() + 3600
    while pending and time.time() < deadline:
        time.sleep(20)
        for wid, rid in list(pending.items()):
            st = g.get_json(f"/ai/workflows/{wid}/runs/{rid}", P)
            if st["status"] in ("Succeeded", "Failed", "Canceled"):
                print(wid, st["status"], st.get("error") or "")
                pending.pop(wid)
    for wid in pending:
        print(wid, "still running; check later with GET /ai/workflows/{id}/runs/{runId}")


if __name__ == "__main__":
    main()
