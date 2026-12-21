# Synaptix Web Client

Next.js 15 (App Router) + React 19 + TypeScript frontend for Synaptix, designed with the **Royal Silver (Light default)** and **Charcoal & Graphite (Dark)** palette, theme-aware Apache ECharts visualizations, drag-and-drop streamed uploads (up to 50 MB), SSE-streaming AI Assistant citations, and prototype INR subscription views.

## Local Development

```bash
cd frontend
npm install
npm run dev
```

Set `NEXT_PUBLIC_API_BASE_URL` (defaults to `http://127.0.0.1:8000` in development) to point to the running FastAPI backend.

## Verification Commands

```bash
npm run lint
npm run typecheck
npm run build
```

## Vercel Deployment Notes

- Root Directory: `frontend`
- Environment Variable: `NEXT_PUBLIC_API_BASE_URL=https://<your-render-api-host>`
- `vercel.json` configures standard security response headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).
