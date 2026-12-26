# Production Deployment-Readiness Checklist

Complete every item below before deploying **ASCII Portrait Studio** to production.

## 1. Environment & Secrets

- [ ] Set `ENVIRONMENT=production` on the backend (automatically disables `/docs`, `/redoc`, and `/openapi.json`).
- [ ] Populate backend secrets from [backend/.env.production.example](../backend/.env.production.example) using your platform's encrypted secret manager (never commit `.env`).
- [ ] Verify `SUPABASE_URL` uses **`https://`** (enforced at runtime in production).
- [ ] Verify `frontend/.env.production.example` contains **only** `VITE_API_BASE_URL` — zero Supabase keys or secrets.
- [ ] Rotate `SUPABASE_SECRET_KEY` (or legacy `SUPABASE_SERVICE_ROLE_KEY`) if it has ever been pasted into logs, chat, or version control.

## 2. CORS, HTTPS & Headers

- [ ] Set `CORS_ORIGINS` to your exact HTTPS frontend domain(s) (e.g., `https://ascii-studio.example.com`). Wildcard `*` causes fail-closed startup rejection in production.
- [ ] Set `PUBLIC_APP_URL` to the exact same public frontend HTTPS origin.
- [ ] Enforce HTTPS / HSTS at the edge proxy / load balancer (Nginx, Cloudflare, Vercel, Render, Fly.io).
- [ ] Set `TRUST_PROXY_HEADERS=true` **only** when running strictly behind a trusted reverse proxy that overwrites `X-Forwarded-For` cleanly.
- [ ] Confirm responses include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, and `Permissions-Policy`.

## 3. Supabase Security & Storage

- [ ] Run the SQL schema and RLS lockdown statements in [docs/SUPABASE_SETUP.md](./SUPABASE_SETUP.md).
- [ ] Confirm `anon` and `authenticated` roles have **zero** permissions on `public.shared_portraits` (`revoke all`).
- [ ] Confirm bucket `ascii-portraits` enforces `10 MB` max size and `image/png` MIME allowlist.
- [ ] Confirm no anonymous `INSERT`, `UPDATE`, or `DELETE` policies exist on `storage.objects` for `ascii-portraits`.
- [ ] Optionally schedule periodic cleanup for expired shared portraits and matching storage objects.

## 4. Rate Limiting & Resource Limits

- [ ] Verify `MAX_UPLOAD_SIZE_MB`, `MAX_IMAGE_PIXELS`, `MAX_OUTPUT_PNG_PIXELS`, and `MAX_EXPORT_PNG_PIXELS` match your container RAM budget (recommended ≥ 512 MB–1 GB RAM per worker).
- [ ] For multi-replica / horizontally scaled deployments, add gateway/Cloudflare/Redis-backed rate limiting in front of `/api/convert`, `/api/export/png`, and `/api/shares`.
- [ ] Run Uvicorn with an explicit worker count matched to CPU cores (e.g., `--workers 2`).

## 5. Frontend Hosting & SPA Routing

- [ ] Build with `npm run build` inside `frontend/` and serve `frontend/dist/`.
- [ ] Configure SPA fallback routing so `/share/*` serves `/index.html` (HTTP 200).
- [ ] Set long-lived immutable cache headers on hashed `/assets/*` files and `no-cache` on `/index.html`.
- [ ] Verify Content Security Policy (CSP) at the static host allows `img-src 'self' data: blob: https://<project-ref>.supabase.co;` and `connect-src 'self' https://<api-domain> https://<project-ref>.supabase.co;`.

## 6. Observability & Smoke Checks

- [ ] Configure structured log aggregation and alerting on HTTP `5xx` and `429` spikes.
- [ ] Verify `GET /health` is wired to your platform's readiness/liveness probe.
- [ ] Run a manual end-to-end smoke test after deploying:
  1. Upload JPG/PNG/WEBP portrait
  2. Adjust presets and regenerate
  3. Export `1×`, `2×`, and `3×` PNG + UTF-8 `.txt`
  4. Share portrait → open `/share/{share_id}` in an incognito window → copy link → download → delete with deletion token → confirm 404.
