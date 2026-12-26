# Supabase Setup Guide — Public Sharing & Cloud Storage

ASCII Portrait Studio stores **only generated ASCII PNG artwork** (and optional ASCII plain-text grids for `.txt` downloads) when a user explicitly clicks **Share Portrait**. Original uploaded photographs are **never** uploaded or stored.

All Supabase secret API keys (`sb_secret_...` or legacy `service_role` JWT) live **strictly on the FastAPI backend**. Never place Supabase keys in `frontend/.env`, client bundles, logs, or Git.

---

## 1. Create a Supabase Project

1. Sign in to [Supabase](https://supabase.com) and create a new project.
2. Open **Project Settings → API Keys** and copy:
   - **Project URL** (`https://<project-ref>.supabase.co`)
   - **Secret key** (`sb_secret_...`) — preferred format. *(Legacy JWT `service_role` keys remain supported as a fallback via `SUPABASE_SERVICE_ROLE_KEY`.)*

> **How authentication differs between key formats:**  
> - **New `sb_secret_...` keys** are **not** JWTs. The backend sends them **only** in the `apikey` HTTP header and omits `Authorization: Bearer`.  
> - **Legacy JWT `service_role` keys** send both `apikey` and `Authorization: Bearer`.  
> - Supabase blocks `sb_secret_...` keys if sent with browser-like `User-Agent` headers — keep them strictly server-side.

---

## 2. Create the Database Table & RLS Policies

Open **SQL Editor** in Supabase and run:

```sql
create table if not exists public.shared_portraits (
  id                bigint generated always as identity primary key,
  share_id          text not null unique,
  storage_path      text not null unique,
  original_filename text,
  title             text,
  ascii_art         text,
  png_width         integer not null check (png_width > 0),
  png_height        integer not null check (png_height > 0),
  file_size_bytes   integer not null check (file_size_bytes > 0),
  metadata          jsonb not null default '{}'::jsonb,
  delete_token_hash text not null,
  created_at        timestamptz not null default timezone('utc', now())
);

create index if not exists idx_shared_portraits_share_id
  on public.shared_portraits (share_id);

create index if not exists idx_shared_portraits_created_at
  on public.shared_portraits (created_at desc);

-- Lock down direct client access: all reads, writes, and deletes flow through FastAPI
-- using the backend-only secret key (which acts as service_role and bypasses RLS).
alter table public.shared_portraits enable row level security;

revoke all on public.shared_portraits from anon, authenticated;

-- Explicitly grant backend service_role privileges required by PostgREST (prevents 403 / 42501).
grant usage on schema public to service_role;
grant select, insert, update, delete on table public.shared_portraits to service_role;
grant usage, select on sequence public.shared_portraits_id_seq to service_role;
```

> **Why lock down `anon`/`authenticated`?**  
> This ensures `delete_token_hash` is never exposed to browsers, rate limiting and PNG validation always execute on the backend, and deletion requires constant-time token verification (`X-Delete-Token`).

---

## 3. Configure the Storage Bucket

1. Open **Storage → New bucket**.
2. Name the bucket: **`ascii-portraits`** (or match `SUPABASE_STORAGE_BUCKET`).
3. Set **Public bucket**: **ON** (so generated PNG artwork loads cleanly via public CDN URLs on `/share/{share_id}`).
4. Set **File size limit**: `10 MB` (`10485760` bytes).
5. Set **Allowed MIME types**: `image/png`.
6. Under **Storage → Policies**, verify anonymous/public users have **NO** `INSERT`, `UPDATE`, or `DELETE` policies on `storage.objects` for `ascii-portraits`. Only the backend secret key writes and deletes objects under `shares/{share_id}.png`.

Optional explicit read-only SQL policy (if needed for public viewing):

```sql
create policy "Public read access for shared ASCII PNGs"
  on storage.objects for select
  using (bucket_id = 'ascii-portraits' and name like 'shares/%.png');
```

---

## 4. Configure Backend Environment Variables

Copy `backend/.env.example` to `backend/.env` and fill in:

```env
SUPABASE_URL=https://<project-ref>.supabase.co
# Preferred: new Supabase Secret API Key (`sb_secret_...`)
SUPABASE_SECRET_KEY=sb_secret_<your-secret-key>
# Optional legacy fallback (only if still using a legacy JWT service_role key)
# SUPABASE_SERVICE_ROLE_KEY=
SUPABASE_STORAGE_BUCKET=ascii-portraits
SUPABASE_SHARES_TABLE=shared_portraits
PUBLIC_APP_URL=http://localhost:5173
MAX_SHARE_SIZE_MB=10
SHARE_RATE_LIMIT_PER_MINUTE=10
DELETE_RATE_LIMIT_PER_MINUTE=20
```

> **Important:** `backend/.env` is already excluded by `.gitignore`. Never commit it and never add `SUPABASE_*` variables to `frontend/.env`.

---

## 5. Verify Locally

1. Start the FastAPI backend:
   ```powershell
   cd backend
   .\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
   ```
2. Check sharing status:
   - `GET http://127.0.0.1:8000/api/shares/status` → `{"configured": true, "max_share_size_mb": 10}`
3. Start the React frontend:
   ```powershell
   cd frontend
   npm run dev
   ```
4. Upload a portrait, click **Generate ASCII**, click **Share**, and open the generated `/share/{share_id}` link.

---

## 6. Deployment Notes

- **HTTPS & Origins:** Set `PUBLIC_APP_URL` and `CORS_ORIGINS` to your production frontend origin (e.g., `https://ascii.example.com`) and set `VITE_API_BASE_URL` on the frontend build to your FastAPI origin.
- **SPA Fallback Routing:** Ensure your static host rewrites `/share/*` to `/index.html`:
  - **Netlify (`_redirects`):** `/*  /index.html  200`
  - **Vercel (`vercel.json`):** `{"rewrites": [{"source": "/(.*)", "destination": "/index.html"}]}`
  - **Nginx:** `location / { try_files $uri /index.html; }`
- **Rate Limiting at Scale:** The built-in `SlidingWindowRateLimiter` protects single-instance deployments. For multi-replica production clusters, also configure rate limits at your API gateway / Cloudflare / reverse proxy (or replace with Redis).
- **Orphan & Retention Cleanup:** If the database insert fails after upload, FastAPI automatically deletes the uploaded PNG object. For long-term retention hygiene, you can optionally schedule a Supabase cron job / Edge Function to purge shares older than N days and delete matching storage objects.
