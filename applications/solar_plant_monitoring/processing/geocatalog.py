"""Small helper for the Microsoft Planetary Computer Pro GeoCatalog REST API (Entra ID auth)."""
import json
import time
from pathlib import Path

import requests
from azure.identity import AzureCliCredential, ChainedTokenCredential, DefaultAzureCredential

from config import CATALOG, PREFIX  # noqa: F401  (re-exported for scripts)

SCOPE = "https://geocatalog.spatio.azure.com/.default"
GEOSTATS_API = "2026-10-01-preview"
STAC_API = "2025-04-30-preview"

ROOT = Path(__file__).resolve().parents[1]
CREATED = ROOT / "created_resources.json"

_cred = ChainedTokenCredential(AzureCliCredential(), DefaultAzureCredential(exclude_cli_credential=True))
_token = {"value": None, "exp": 0}


def token() -> str:
    if time.time() > _token["exp"] - 300:
        t = _cred.get_token(SCOPE)
        _token.update(value=t.token, exp=t.expires_on)
    return _token["value"]


def headers(extra=None):
    h = {"Authorization": f"Bearer {token()}"}
    if extra:
        h.update(extra)
    return h


def request(method, path, params=None, body=None, ok=(200, 201, 202, 204), **kw):
    url = path if path.startswith("http") else f"{CATALOG}{path}"
    r = requests.request(method, url, params=params, json=body, headers=headers(kw.pop("headers", None)), timeout=kw.pop("timeout", 120), **kw)
    if r.status_code not in ok:
        raise RuntimeError(f"{method} {url} -> {r.status_code}: {r.text[:2000]}")
    return r


def get_json(path, params=None):
    return request("GET", path, params=params).json()


def wait_operation(op_id, timeout=1800, every=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        op = get_json(f"/inma/operations/{op_id}", {"api-version": STAC_API})
        if op.get("status") in ("Succeeded", "Failed", "Canceled"):
            return op
        time.sleep(every)
    raise TimeoutError(op_id)


def log_created(kind, ident, **info):
    data = json.loads(CREATED.read_text(encoding="utf-8")) if CREATED.exists() else []
    if not any(d["kind"] == kind and d["id"] == ident for d in data):
        data.append({"kind": kind, "id": ident, "catalog": CATALOG,
                     "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **info})
        CREATED.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def sas_token(collection_id):
    return get_json(f"/sas/token/{collection_id}", {"api-version": STAC_API})["token"]
