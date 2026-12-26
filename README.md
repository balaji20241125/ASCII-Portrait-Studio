# ASCII Portrait Studio

A modern full-stack web application that transforms portrait photos into detailed monospace ASCII art and crisp high-resolution PNG exports, with optional privacy-first public sharing via Supabase.

## Features

- **High-Quality ASCII Engine (FastAPI + Pillow + NumPy):** EXIF orientation correction, alpha compositing, luminance grayscale conversion, Lanczos resizing, portrait-tuned unsharp masking & midtone S-curve, customizable density ramps (`detailed`, `standard`, `blocks`, `minimal`, or custom), and monospace PNG rendering with exact aspect-ratio preservation.
- **Studio Editor (React + Vite):** Apple-inspired dark frosted workspace with drag-and-drop upload, separate Original & Generated previews, **Side-by-Side** view, interactive **Before/After Compare Slider**, **PNG** & **Text** tabs, preview zoom (`50%–250%` + Fit), 6 one-click visual presets, full tone/typography/color controls, and race-safe deliberate regeneration.
- **Export System:** Instant `1×` Standard PNG, server-rendered `2×` High Resolution & `3×` Ultra Resolution PNG (`POST /api/export/png`), and UTF-8 plain-text `.txt` downloads preserving Unicode block characters and exact alignment.
- **Secure Public Sharing (Optional, Supabase):** Uploads **only** the generated PNG artwork (original photos are never stored), creates unpredictable `share_id` links at `/share/{share_id}`, hashes one-time creator deletion tokens with SHA-256 (`hmac.compare_digest`), and cleans up storage on delete or DB failure.
- **Production Hardening:** Per-IP rate limiting with bounded stale-key eviction, proxy-header trust guard, defensive HTTP security headers, fail-closed CORS allowlist in production, disabled production OpenAPI docs, decompression-bomb protection, and font caching.

## Architecture

```text
ASCI/
├── .gitignore
├── render.yaml                      # Render Blueprint (backend web service)
├── docs/
│   ├── DEPLOYMENT_GUIDE.md          # Step-by-step GitHub, Supabase, Render & Vercel guide
│   ├── PRODUCTION_CHECKLIST.md      # Pre-launch security & ops checklist
│   └── SUPABASE_SETUP.md            # PostgreSQL schema, RLS policies & Storage setup
├── backend/
│   ├── .env.example
│   ├── .env.production.example
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                  # FastAPI factory, CORS, security headers, routers
│   │   ├── core/                    # config.py, rate_limit.py
│   │   ├── models/                  # schemas.py
│   │   ├── routes/                  # health.py, convert.py, export.py, shares.py
│   │   └── services/                # image_processor.py, share_service.py
│   └── tests/                       # 45 unit, integration, security & perf tests
└── frontend/
    ├── .env.example
    ├── .env.production.example
    ├── vercel.json                  # Vercel Vite config, SPA rewrites & headers
    ├── package.json
    ├── vite.config.js
    └── src/
        ├── App.jsx                  # Editor studio & /share/{share_id} routing
        ├── constants/presets.js     # 6 visual presets & option helpers
        ├── components/              # layout/, ui/, studio/, share/
        ├── hooks/                   # useBackendStatus.js
        ├── services/api.js          # Configured Axios client
        └── utils/                   # fileValidation.js, exportHelpers.js, shareHelpers.js
```

## Local Development

### 1. Backend (FastAPI)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Run backend tests:

```powershell
pytest -v
```

### 2. Frontend (React + Vite)

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Open `http://localhost:5173`. Local API docs are available at `http://127.0.0.1:8000/docs` (automatically disabled when `ENVIRONMENT=production`).

## API Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/` | Service metadata |
| `GET` | `/health` | Readiness / health check |
| `POST` | `/api/convert` | Convert uploaded portrait (`multipart/form-data`) to ASCII text + PNG |
| `POST` | `/api/export/png` | Re-render generated ASCII grid at `1×`, `2×`, or `3×` PNG scale |
| `GET` | `/api/shares/status` | Check whether Supabase sharing is configured |
| `POST` | `/api/shares` | Upload generated PNG artwork & create public `/share/{share_id}` |
| `GET` | `/api/shares/{share_id}` | Fetch public shared portrait (no deletion secrets exposed) |
| `DELETE` | `/api/shares/{share_id}` | Delete shared portrait using `X-Delete-Token` header |

## Deployment Documentation

- [Deployment Guide (GitHub, Supabase, Render, Vercel & Custom Domains)](./docs/DEPLOYMENT_GUIDE.md)
- [Supabase Setup Guide (SQL Schema, RLS & Storage Bucket)](./docs/SUPABASE_SETUP.md)
- [Production Deployment-Readiness Checklist](./docs/PRODUCTION_CHECKLIST.md)
