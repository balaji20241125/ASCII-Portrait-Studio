# Production Deployment Guide — GitHub, Supabase, Render & Vercel

This guide covers exact step-by-step deployment for **ASCII Portrait Studio** using:

- **Source Control:** GitHub
- **Cloud Database & Object Storage:** Supabase (PostgreSQL + Storage)
- **Backend API (Python / FastAPI):** Render
- **Frontend SPA (React / Vite):** Vercel

> **Security invariant:** `SUPABASE_SECRET_KEY` (and legacy `SUPABASE_SERVICE_ROLE_KEY`) and all `SUPABASE_*` variables belong **exclusively in Render** (backend). The **only** frontend environment variable is `VITE_API_BASE_URL`.

---

## Step 1 — Push the Project to GitHub

1. Create a new empty repository on [GitHub](https://github.com/new) (e.g., `ascii-portrait-studio`). Do **not** add a README, `.gitignore`, or license during creation.
2. From the project root (`ASCI/`), initialize Git, verify no `.env` files are staged, and push:

```powershell
git init -b main
git status
git add .
git commit -m "Initial production-ready release of ASCII Portrait Studio"
git remote add origin https://github.com/<your-username>/<your-repo>.git
git push -u origin main
```

3. Confirm on GitHub that `.env`, `backend/.venv/`, `frontend/node_modules/`, and `frontend/dist/` are **not** present, while `render.yaml`, `frontend/vercel.json`, `backend/.env.production.example`, and `frontend/.env.production.example` **are** present.

---

## Step 2 — Configure Supabase (Database + Storage)

Follow [docs/SUPABASE_SETUP.md](./SUPABASE_SETUP.md) in full:

1. Create a Supabase project.
2. Run the SQL migration in **SQL Editor** to create `public.shared_portraits`, indexes, enable RLS, and `revoke all` from `anon` and `authenticated`.
3. Create Storage bucket **`ascii-portraits`**:
   - **Public bucket:** ON (read-only access for `shares/*.png`)
   - **File size limit:** `10 MB` (`10485760` bytes)
   - **Allowed MIME types:** `image/png`
   - Ensure **no** anonymous `INSERT`, `UPDATE`, or `DELETE` policies exist on `storage.objects`.
4. Copy your **Project URL** (`https://<project-ref>.supabase.co`) and **Secret key** (`sb_secret_...`) from **Project Settings → API Keys**. *(Legacy `service_role` JWT keys remain supported via `SUPABASE_SERVICE_ROLE_KEY`.)*

---

## Step 3 — Deploy the Backend on Render

This repository includes a ready-to-use Render Blueprint: [render.yaml](../render.yaml).

### Option A — Blueprint Deploy (Recommended)
1. Sign in to [Render](https://dashboard.render.com) → **New → Blueprint**.
2. Connect your GitHub repository. Render will detect `render.yaml` automatically.
3. Fill in the 4 prompted variables (`sync: false`):
   - `SUPABASE_URL` → `https://<project-ref>.supabase.co`
   - `SUPABASE_SECRET_KEY` → your Supabase secret key (`sb_secret_...`)
   - `CORS_ORIGINS` → your frontend HTTPS origin (set temporarily, then update to your exact Vercel URL in Step 5)
   - `PUBLIC_APP_URL` → your frontend HTTPS origin (same value as `CORS_ORIGINS`)
4. Click **Apply** to build and deploy.

### Option B — Manual Web Service Setup
If not using `render.yaml`:
- **Root Directory:** `backend`
- **Runtime:** `Python 3` (`PYTHON_VERSION=3.11.9`)
- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 2`
- **Health Check Path:** `/health`
- Set all variables listed in [backend/.env.production.example](../backend/.env.production.example).

> **Note on Linux monospace fonts:** On Render's Linux container, `backend/app/services/image_processor.py` automatically searches standard Linux paths (`DejaVuSansMono.ttf`, `LiberationMono-Regular.ttf`, `UbuntuMono-R.ttf`, `NotoSansMono-Regular.ttf`) and falls back safely to Pillow's built-in scalable font. Verify `X-Export-Font` after first deploy.

> **Important on `--workers 2` and rate limiting:** The built-in `SlidingWindowRateLimiter` tracks limits per worker process. Effective per-IP limits are approximately `limit × workers` until paired with Cloudflare / reverse-proxy / Redis rate limiting.

5. Once live, copy your assigned HTTPS backend URL (e.g., `https://<your-render-service>.onrender.com`) and verify:
   - `GET https://<your-render-service>.onrender.com/health` → `200 OK`
   - `GET https://<your-render-service>.onrender.com/docs` → `404 Not Found` (disabled in production)
   - `GET https://<your-render-service>.onrender.com/api/shares/status` → `{"configured": true, "max_share_size_mb": 10}`

---

## Step 4 — Deploy the Frontend on Vercel

This repository includes [frontend/vercel.json](../frontend/vercel.json) with Vite build settings, SPA rewrite rules for `/share/{share_id}`, immutable asset caching, and defensive HTTP headers.

1. Sign in to [Vercel](https://vercel.com/new) → **Add New → Project**.
2. Import your GitHub repository.
3. Configure project settings:
   - **Framework Preset:** `Vite`
   - **Root Directory:** `frontend` *(critical!)*
   - **Install Command:** `npm install`
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
4. Add **one** environment variable (Production & Preview as needed):
   - `VITE_API_BASE_URL` = `https://<your-render-service>.onrender.com` *(no trailing slash)*
5. Do **not** add any `SUPABASE_*` variables to Vercel.
6. Click **Deploy** and copy your assigned HTTPS Vercel URL (e.g., `https://<your-vercel-app>.vercel.app`).

---

## Step 5 — Finalize Exact CORS & Public Share Origin

Now that you have your exact Vercel HTTPS URL:

1. Return to **Render → `ascii-portrait-api` → Environment**.
2. Update both variables to match your exact frontend origin (no trailing slash, no `*`):
   - `CORS_ORIGINS=https://<your-vercel-app>.vercel.app`
   - `PUBLIC_APP_URL=https://<your-vercel-app>.vercel.app`
3. Save changes and wait for Render to redeploy.

*(If you have multiple allowed origins, comma-separate them in `CORS_ORIGINS` without spaces or wildcards.)*

---

## Step 6 — Connect Custom Domains (Optional)

### Frontend Custom Domain (Vercel)
1. In **Vercel → Project → Settings → Domains**, add `ascii.yourdomain.com` (or `yourdomain.com`).
2. Add the exact `CNAME` / `A` DNS record shown in the Vercel dashboard at your DNS registrar.
3. Wait for SSL certificate issuance (automatic HTTPS).

### Backend Custom Domain (Render)
1. In **Render → `ascii-portrait-api` → Settings → Custom Domains**, add `api.yourdomain.com`.
2. Add the exact `CNAME` record shown in Render at your DNS registrar.
3. Update:
   - **Vercel:** `VITE_API_BASE_URL=https://api.yourdomain.com` → redeploy frontend.
   - **Render:** `CORS_ORIGINS=https://ascii.yourdomain.com` and `PUBLIC_APP_URL=https://ascii.yourdomain.com` → redeploy backend.

---

## Step 7 — Post-Deploy Smoke-Test Checklist

Run every check against your **live** HTTPS URLs before announcing launch:

- [ ] **Health & Hardening**
  - `GET /health` returns `200 OK` with `"status": "ok"`, `"environment": "production"`.
  - `GET /docs`, `GET /redoc`, and `GET /openapi.json` return `404`.
  - Security headers present: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`.
  - Frontend header badge displays green **API Connected**.
- [ ] **Upload & ASCII Generation**
  - Upload a valid JPG, PNG, and WEBP portrait → original preview renders cleanly.
  - Reject an invalid file (e.g., `.gif` or `.txt`) and confirm friendly inline error.
  - Click **Generate ASCII** → both **Split** (side-by-side) and **Compare** (drag slider) views work cleanly.
  - Zoom (`−`, `+`, **Fit**) and **Text** tab display properly on desktop and mobile.
- [ ] **Presets & Customization**
  - Switch across all 6 presets (**Detailed Portrait**, **Classic ASCII**, **Minimal**, **Dark**, **Light**, **Block Art**).
  - Verify adjusting sliders does **not** trigger API requests until **Apply & Regenerate** is clicked.
  - Adjust brightness, contrast, sharpness, font size, line spacing, padding, background/foreground colors, and invert toggle; regenerate and confirm changes.
- [ ] **Exports**
  - Export **Standard (`1×`)** PNG, **High Resolution (`2×`)** PNG, and **Ultra Resolution (`3×`)** PNG — verify files open validly and match preview colors/proportions.
  - Export **TXT** (including Unicode **Block Art**) — verify UTF-8 encoding and line alignment.
- [ ] **Public Sharing & Deletion**
  - Confirm `GET /api/shares/status` returns `{"configured": true}`.
  - Click **Share → Share Portrait** → confirm unique `/share/{share_id}` link and one-time deletion token appear.
  - Open `/share/{share_id}` directly in an **incognito window** (tests Vercel SPA rewrite!) and verify PNG artwork, Text tab, **Copy Link**, **Download PNG**, and **Download TXT**.
  - Attempt `DELETE /api/shares/{share_id}` with no token (`401`) and wrong token (`403`).
  - Delete with the real creator deletion token → confirm `200`, UI shows deleted state, subsequent `GET /share/{share_id}` shows unavailable (`404`), and the PNG object is removed from Supabase Storage bucket `ascii-portraits`.
- [ ] **Browser & Security Spot-Check**
  - Open DevTools Console & Network: confirm **zero** CORS errors, **zero** mixed-content warnings, and **zero** `SUPABASE_*` strings in frontend JS bundles.
