"""Settings for the solar plant monitoring demo.

Environment-specific values (GeoCatalog, model endpoints) are read from the `.env` file at the repository root.
Copy `.env.example` to `.env` and fill it in. Everything else (area, dates, collection names) is fixed so that the
demo reproduces the same inputs and outputs.
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_env(path: Path) -> None:
    """Minimal .env reader (KEY=VALUE lines); real environment variables take precedence."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value or value.startswith("<"):
        raise SystemExit(f"Missing setting {name}: copy .env.example to .env and set it.")
    return value.rstrip("/")


_load_env(ROOT / ".env")

# GeoCatalog API endpoint, for example https://<name>.<id>.<region>.geocatalog.spatio.azure.com
CATALOG = _required("GEOCATALOG_URL")
# Short name shown in the app (first part of the GeoCatalog host name).
GEOCATALOG = CATALOG.split("//")[-1].split(".")[0]
# Link to this GeoCatalog in the MPC Pro Explorer (shown at the top right of the app).
EXPLORER_URL = os.environ.get("EXPLORER_URL", "").strip() or (
    "https://explorer.geocatalog.spatio.azure.com/?geocatalogname="
    + ".".join(CATALOG.split("//")[-1].split(".")[:3]))

# Every GeoCatalog resource created by the demo starts with this prefix (cleanup.py deletes only these).
PREFIX = os.environ.get("RESOURCE_PREFIX", "").strip() or "wa-energy-"
AI_API = "2026-08-01-preview"

# Model endpoints deployed from Microsoft Foundry and registered as ingestion sources in the GeoCatalog.
# Only needed by ai_workflow/run_workflows.py.
AI_IMAGE_MODELS: dict[str, dict[str, str]] = {
    "eo-os": {"model_id": "microsoft/eo-os-object-detection", "endpoint_env": "EOOS_ENDPOINT"},
    "mars": {"model_id": "microsoft/mars-map-autoregressive", "endpoint_env": "MARS_ENDPOINT"},
}


def model_endpoint(model: str) -> str:
    return _required(AI_IMAGE_MODELS[model]["endpoint_env"])


# Area for the OpenStreetMap context layers (power lines, wind turbines, plant footprint) around Lund Hill.
CONTEXT_BBOX = (-120.55, 45.75, -120.0, 46.0)
