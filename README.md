# SureSalez ConCreate — AI Poster Studio v2

Complete 10-Sprint Python/FastAPI platform for local Indian retail creative production, cross-client visual uniqueness protection, multi-language WhatsApp marketing, automated vendor directory pages, 45-second store videos, and RBAC-secured CRM operations.

## Architecture (Sprints 1–10)

- **Sprint 1 — Safe Folder Sync & Brand Vault** (`config.py`, `watcher.py`, `brand_vault.py`, `schemas.py`): 4-stage non-destructive workspace (`01_Incoming/`, `02_Processing/`, `03_Staging/`, `04_Exports/`), 3-cycle byte-stability + SHA-256 verification, strict Pydantic v2 contracts, K-Means color extraction, and Auto-Monogram PNG vault.
- **Sprint 2 — Pre-Flight Studio** (`preflight_engine.py`, `templates/preflight.html`): OpenCV quality analyzer (blur, exposure, noise, `<1080px`), 6-item universal cleanup chain, `rembg` safeguard + deterministic cutout fallback, edge refinement, and manual Photoshop/Lightroom override.
- **Sprint 3 — Multi-City Calendar & 5-Step Wizard** (`markets.json`, `calendar_engine.py`, `prompt_synthesizer.py`): Mumbai, Pune, Hyderabad, Bengaluru markets, auto-rigged 30-day & 12-month festival calendars, 8 retail categories with mini sub-wizards, strict 1–3 shot rule, Seniors 55+ readability mode, and hardcoded Indian Cultural Guardrail.
- **Sprint 4 — Automated Photography Studio** (`photography_catalog.py`, `photography_engine.py`): 16 frozen lighting styles (8 Indoor + 8 Outdoor), 6 camera angles, Unbreakable Camera Rules, 10×10×10 scene kits (Frozen Kits A & B + auto-kit generator), Strict Never-Mix validator, and anti-repeat rotation.
- **Sprint 5 — Live Camera Studio & Hybrid Shadows** (`scene_presets_catalog.py`, `camera_studio_engine.py`): 28 visual scene presets, 6 Color Mood LUTs, 6 virtual camera sliders (`-100..+100`), side-by-side candidate picker, node-level dice refresh (`🎲`), two-tier programmatic AO shadows + AI shadow upgrade, and cost-safe `[ Apply & Re-Render ]` gate.
- **Sprint 6 — Design Studio** (`design_catalog.py`, `design_engine.py`, `poster_renderer.py`): 10 universal layouts across `4:5`, `9:16`, and `1:1`, locked `110×110` px logo sizing, 5-mood font system with 3 safety rules, and 80-palette color engine with 7 micro-color layers, WCAG contrast guard, and 1-year anti-repeat memory.
- **Sprint 7 — 30-Style Badge Engine & Branching History** (`badge_catalog.py`, `badge_studio_engine.py`): 30 badge styles across 6 families, Smart Family Lock, No Double-Badge & zero-overlap checks, Canva-grade micro-controls, z-order layer stack, and Click-to-Restore Branching History Timeline.
- **Sprint 8 — 144-Post Annual Library & Global Uniqueness Gate** (`annual_library.py`, `uniqueness_gate.py`): 144 unique blueprints (`8 × 18`), expandable Admin Asset Bank (`3,840,000+` combinations), text-agnostic 5-layer CV similarity vectors, traffic-light gate (`GREEN`/`YELLOW`/`RED`), max-5 auto-rebuild cap, and designer layer-swap intervention.
- **Sprint 9 — Multi-Language Copywriter, UTF-8 ZIP Export & Routing** (`copywriter_engine.py`, `exporter_engine.py`): English/Hinglish/Marathi-English captions, zero city-leakage resolver, emoji toggle, Smart Offer Fallback, hidden-headline preservation, UTF-8 verified multi-aspect ZIP packs, white-labeled mobile approval portal (`/review/{token}`), and Meta Graph auto-publish router.
- **Sprint 10 — Security/RBAC, Offline Sync, Bilingual CRM & Growth** (`security.py`, `sync_manager.py`, `crm_engine.py`, `growth_engine.py`, `cloudflare_waf_rules.json`): PBKDF2-HMAC-SHA256 + HS256 JWT HttpOnly cookie auth, Admin vs. sandboxed Designer RBAC, security headers, 120 req/min sliding-window rate limiter, SHA-256 offline designer sync manifests, client ledger CRM with 5 bilingual English/Hindi WhatsApp alerts & 48-hour grace period auto-expiry, automated vendor directory pages (`/shops/{slug}`), 45-second store video manifest + EN/MR `.srt`, and printable 1-page field pitch card (`/pitch-card`).

## Quick Start

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\uvicorn.exe main:app --reload
```

Default seeded development accounts (replace via `SURESALEZ_ADMIN_PASS` / `SURESALEZ_DESIGNER_PASS` env vars before production):
- Admin: `admin` / `admin12345`
- Designer: `designer` / `designer12345`

## Run All Tests (Sprints 1–10)

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
