"""Delete the GeoCatalog resources created by this demo (listed in created_resources.json, prefix wa-energy-).

Usage:  python cleanup.py            (dry run: lists what would be deleted)
        python cleanup.py --confirm  (deletes)
"""
import json
import sys

sys.path.insert(0, "processing")
import geocatalog as g  # noqa: E402
from config import AI_API  # noqa: E402


def main():
    confirm = "--confirm" in sys.argv
    data = json.loads(g.CREATED.read_text(encoding="utf-8")) if g.CREATED.exists() else []
    for kind in ("ai-workflow", "collection"):
        for d in data:
            if d["kind"] != kind or not d["id"].startswith(g.PREFIX) or d.get("catalog") != g.CATALOG:
                continue
            path = f"/ai/workflows/{d['id']}" if kind == "ai-workflow" else f"/stac/collections/{d['id']}"
            api = AI_API if kind == "ai-workflow" else g.STAC_API
            if confirm:
                r = g.request("DELETE", path, params={"api-version": api}, ok=(200, 202, 204, 404))
                print("deleted", kind, d["id"], r.status_code)
            else:
                print("would delete", kind, d["id"])
    if not confirm:
        print("Dry run. Add --confirm to delete.")


if __name__ == "__main__":
    main()
