# MicroCraft web (landing, auth, dashboard)

React 19 + Vite + TypeScript + Tailwind v4, Arabic RTL first with an English switch.
It talks to the FastAPI server in this repo. Nothing here calls the LLM directly.

## Run it

1. Start the API (from the repo root): `python -m uvicorn src.api.main:app --port 8010`
2. Either use the prebuilt app: open http://127.0.0.1:8010/app
   or develop with hot reload: `cd web && npm install && npm run dev` then open http://localhost:5173/app/
3. Optional demo data (synthetic): `python scripts/seed_demo.py`

Rebuild the served app after changes: `cd web && npm run build` (output goes to `web/dist`, served at `/app`).

## API used

| Purpose | Endpoint |
|---|---|
| Sign up / log in / session | `POST /api/auth/signup`, `POST /api/auth/login`, `GET /api/auth/me` |
| KPIs and charts | `GET /api/dashboard/summary` |
| Inventory | `GET /api/dashboard/inventory` |
| Pending approvals, decide | `GET /api/approvals`, `POST /api/approvals/{id}/decision` |
| Orders, oven, invoices | `GET /api/orders`, `GET /api/oven`, `GET /api/invoices/{file}` |
| Try the agent | `POST /api/chat`, `POST /api/voice`, `POST /api/threads/{id}/reset` |
| Status | `GET /health` |

Hosting on Vercel + Supabase: see `docs/DEPLOY-VERCEL-SUPABASE.md` (the Vercel build serves this app at `/`).

Auth is email + password (scrypt) with a signed 7 day token. Set `DASHBOARD_JWT_SECRET` in `.env` to pin the signing secret; otherwise one is generated and stored in the SQLite file.
Only the `/api/auth/*`, `/api/dashboard/*` routes require the token. The older console endpoints stay open for local use and Telegram.
