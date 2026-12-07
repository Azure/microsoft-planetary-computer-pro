"""Local backend for the Washington energy demo app (Backend-for-Frontend).

Serves the static front end and proxies an allow-list of GeoCatalog requests, adding a Microsoft Entra ID
token server-side so that no token or SAS key ever reaches the browser.

Run:  .venv\\Scripts\\python app\\server.py   ->  http://localhost:8001
"""
import logging
import sys
import time
from pathlib import Path

import requests
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR.parent / "processing"))
import geocatalog as g  # noqa: E402
from config import AI_API, GEOCATALOG  # noqa: E402

PORT = 8001
NAIP = f"{g.PREFIX}naip-lund-hill"
MARS = f"{g.PREFIX}lund-hill-mars"
EOOS = f"{g.PREFIX}lund-hill-eo-os"
ALLOWED_COLLECTIONS = {NAIP, MARS, EOOS}
WORKFLOWS = [f"{g.PREFIX}lund-hill-{m}-{y}" for m in ("mars", "eo-os") for y in ("2021", "2023")]

# NAIP band order: 1 red, 2 green, 3 blue, 4 near-infrared.
RENDERS = {
    "true-color": {"assets": "image", "asset_bidx": "image|1,2,3"},
    "color-infrared": {"assets": "image", "asset_bidx": "image|4,1,2"},
}

app = FastAPI(title="Washington energy demo \u2013 MPC Pro", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")
app.mount("/data", StaticFiles(directory=APP_DIR / "data"), name="data")

_session = requests.Session()
_cache: dict = {}


@app.middleware("http")
async def revalidate_app_files(request: Request, call_next):
    # The page, scripts and data change when the demo is rebuilt: make browsers revalidate them
    # (cheap 304 via ETag) instead of showing a stale copy. Map tiles keep their long cache.
    response = await call_next(request)
    if not request.url.path.startswith("/api/tiles/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


def cached(key, ttl, fn):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    value = fn()
    _cache[key] = (time.time(), value)
    return value


def naip_items():
    def load():
        feats = g.get_json(f"/stac/collections/{NAIP}/items", {"limit": 50})["features"]
        return sorted(({"id": f["id"], "date": f["properties"]["datetime"][:10], "year": f["properties"]["datetime"][:4],
                        "bbox": f["bbox"]} for f in feats), key=lambda i: (i["date"], i["id"]))
    return cached("naip", 600, load)


@app.get("/")
def index():
    return FileResponse(APP_DIR / "static" / "index.html")


@app.get("/api/naip/items")
def api_naip_items():
    return naip_items()


@app.get("/api/tiles/naip/{item_id}/{render}/{z}/{x}/{y}.png")
def api_naip_tile(item_id: str, render: str, z: int, x: int, y: int):
    if render not in RENDERS or item_id not in {i["id"] for i in naip_items()} or not (0 <= z <= 20):
        raise HTTPException(404)
    r = _session.get(f"{g.CATALOG}/data/collections/{NAIP}/items/{item_id}/tiles/WebMercatorQuad/{z}/{x}/{y}@1x.png",
                     params={"api-version": g.STAC_API, **RENDERS[render]}, headers=g.headers(), timeout=60)
    if r.status_code != 200:
        return Response(status_code=204)
    return Response(r.content, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@app.post("/api/stac/search")
async def api_stac_search(request: Request):
    body = await request.json()
    cols = set(body.get("collections") or [])
    if not cols or not cols <= ALLOWED_COLLECTIONS:
        raise HTTPException(400, "collections must be a subset of the demo collections")
    body = {k: v for k, v in body.items() if k in ("collections", "bbox", "datetime", "limit", "ids")}
    body["limit"] = min(int(body.get("limit", 20)), 250)
    r = _session.post(f"{g.CATALOG}/stac/search", json=body, headers=g.headers(), timeout=60)
    data = r.json()
    for f in data.get("features", []):  # metadata only; asset hrefs are not usable without a SAS token
        f["assets"] = {k: {"type": a.get("type"), "title": a.get("title")} for k, a in f.get("assets", {}).items()}
    return JSONResponse({"request": body, "matched": len(data.get("features", [])), "features": data.get("features", [])})


@app.get("/api/evidence")
def api_evidence():
    def load():
        out = {"checked_at": time.strftime("%Y-%m-%d %H:%M:%S"), "geocatalog": GEOCATALOG, "catalog": g.CATALOG,
               "collections": {}, "ai_models": [], "workflows": {}}
        for c in sorted(ALLOWED_COLLECTIONS):
            col = g.get_json(f"/stac/collections/{c}")
            n = len(g.get_json(f"/stac/collections/{c}/items", {"limit": 200})["features"])
            out["collections"][c] = {"title": col.get("title"), "items": n}
        out["ai_models"] = [m["id"] for m in g.get_json("/ai/models", {"api-version": AI_API}).get("value", [])]
        for wid in WORKFLOWS:
            wf = g.get_json(f"/ai/workflows/{wid}", {"api-version": AI_API})
            runs = g.get_json(f"/ai/workflows/{wid}/runs", {"api-version": AI_API, "top": 10}).get("value", [])
            last = max(runs, key=lambda r: r.get("createdAt", ""), default={})
            out["workflows"][wid] = {"model": wf["modelId"], "endpoint": wf.get("modelEndpoint", "").split("//")[-1].split(".")[0],
                                     "runs": len(runs), "last_status": last.get("status"), "last_run": last.get("createdAt")}
        return out
    try:
        return cached("evidence", 300, load)
    except Exception:  # keep the app usable if the catalog is unreachable; details stay in the server log
        logging.getLogger("uvicorn.error").exception("GeoCatalog evidence check failed")
        return JSONResponse({"error": "GeoCatalog unavailable. Check 'az login' and the server log."}, status_code=503)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=PORT)
