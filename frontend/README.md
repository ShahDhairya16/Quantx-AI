# QUANTX AI frontend

React + TypeScript demo UI for QUANTX AI. Current market, strategy, paper terminal, and arena figures are illustrative sample data; they are not live market data and do not submit orders.

## Run locally (Windows PowerShell)

Prerequisites: Node.js 20.19+ or 22.12+.

```powershell
cd D:\QUANTX_AI\frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api` to the local FastAPI backend at `http://127.0.0.1:8001` by default. Leave `VITE_API_BASE_URL` blank for local development. If the API is hosted separately, set `VITE_API_BASE_URL` to its HTTPS base URL and rebuild/redeploy the frontend.

Do not put database passwords or server-only Supabase keys in frontend environment variables. Only values prefixed with `VITE_` are intended for the browser bundle.
