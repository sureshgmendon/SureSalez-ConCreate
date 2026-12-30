# SureSalez ConCreate — AI Poster Studio v2

Standalone Python/FastAPI application for non-destructive client asset ingestion, strict client profile onboarding, and automated brand vault generation.

## Sprint 1 Features

- **4-Stage Non-Destructive Workspace (`config.py`)**: Automatically manages `./SureSalez_Studio_V2/` with isolated `01_Incoming/` (read-only master backup), `02_Processing/` (SHA-256 verified copies + `enhanced_shots/` + `brand_vault/`), `03_Staging/`, and `04_Exports/`.
- **Strict Folder & Asset Naming**: Validates `YYYYMMDD_[client_id]_[slug]_[locality]` with real calendar dates, optional `Batch_XX/` staggered subfolders, and client-ID bound filenames (`meta.json`, `logo`, `brand_source`, `shot_XX`).
- **Strict Pydantic v2 Contracts (`schemas.py`)**: Uses `ConfigDict(extra="forbid", strict=True)` for `ClientProfileMeta`, including business details, product catalog, audience profile, seasonal discounts, and all 4 offer types (`percentage_off`, `flat_off`, `bogo`, `free_gift_combo`).
- **Brand Color Extraction & Auto-Monogram Vault (`brand_vault.py`)**: Extracts primary, secondary, and accent hex colors via Pillow/NumPy K-Means quantization from visiting card/signboard photos (or fallback product shots), and builds transparent PNG `dark`, `light`, and `icon` variants — automatically generating crisp monogram badges when no digital logo is supplied.
- **File Watcher & SQLite State Store (`watcher.py`, `state_store.py`)**: `watchdog` daemon on `01_Incoming/` with 3-cycle byte-stability checks, file-lock release verification, read-only source SHA-256 hashing, verified copy into `02_Processing/`, and WAL-mode SQLite persistence.
- **FastAPI Endpoints & Tailwind Dashboard (`main.py`, `templates/`)**:
  - `GET /` — Designer Start Gate Dashboard with readiness badges, color swatches, batch/photo counts, and confirmation gate button.
  - `GET /clients/new` & `POST /api/clients` — One-Time Client Profile Setup UI and multipart onboarding endpoint.
  - `POST /api/webhook/intake` — Mobile Form / AppSheet webhook writing validated `[client_id]_meta.json`.
  - `POST /api/pipeline/start/{client_id}` — Confirmation Gate transitioning verified clients to `READY_FOR_PREFLIGHT`.

## Local Setup & Run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\uvicorn.exe main:app --reload
```

Open `http://127.0.0.1:8000` for the Designer Start Gate Dashboard and `http://127.0.0.1:8000/clients/new` to onboard a client.

## Run Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
