# Render & Vercel Deployment Guide

> **Deployment Status:** Configuration manifests (`render.yaml`, `frontend/vercel.json`) are clean baselines. Live cloud deployment to Render and Vercel requires provisioning external managed accounts first and has **not** been executed. Migrations now run `0001` through `0005_multi_role_collaboration`; run `alembic upgrade head` on the managed PostgreSQL instance before starting the API. No new environment variables are needed for Business Policy Centre or the four themes. See root `DEPLOYMENT.md` for the current release checklist.

## 1. Backend & Worker on Render (`render.yaml`)

1. Provision external **PostgreSQL 16 + pgvector** (`DATABASE_URL=postgresql+asyncpg://...`) and **Redis** (`REDIS_URL`).
2. Provision **S3 / Cloudflare R2** private bucket (`ENABLE_LOCAL_STORAGE_FALLBACK=false`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_BUCKET_NAME`).
3. Configure **Auth0 OIDC** (`AUTH0_DOMAIN`, `AUTH0_AUDIENCE`, `AUTH0_ISSUER`) and verified **AI keys** (`OPENAI_API_KEY`, `GEMINI_API_KEY`, `COHERE_API_KEY`).
4. Set `CORS_ALLOWED_ORIGINS` strictly to your Vercel frontend origin (`https://<app>.vercel.app`), **not** `*`.
5. `synaptix-api` runs `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT` and exposes `/health/live` for health checks.

### Reverse Proxy / 50 MB Upload Compatibility

Because uploads stream directly from the browser (`XMLHttpRequest`) to FastAPI (`NEXT_PUBLIC_API_BASE_URL`), Next.js on Vercel does **not** proxy file bodies (avoiding Vercel's 4.5 MB function limit). Verify Render service request body timeout settings when enabling 50 MB uploads under production load, or enable presigned S3 PUT staging (`OD-07` Phase 2 option) if concurrency requires it.

## 2. Frontend on Vercel (`frontend/vercel.json`)

1. Connect repository and set **Root Directory** to `frontend`.
2. Add environment variable `NEXT_PUBLIC_API_BASE_URL=https://<your-render-api>.onrender.com`.
3. Deploy cleanly (`npm run build`).
