# QUANTX AI frontend

React + TypeScript demo app with the first live research workflow: NIFTY 50/200 RSI and Bollinger daily signal scan plus a selected-stock historical backtest. Other screens remain prototype views with synthetic sample data.

## Run locally (Windows PowerShell)

Prerequisites: Node.js 20.19+ or 22.12+.

~~~powershell
cd D:\QUANTX_AI\frontend
npm install
Copy-Item .env.example .env
npm run dev
~~~

Open http://127.0.0.1:5173. Keep the FastAPI backend running on port 8001 in another terminal. Vite proxies /api requests to the backend in local development.

Only set VITE_API_BASE_URL when the API is hosted at a separate URL. The TejHQ key is server-only: place it in backend/.env, never in frontend/.env or browser code.
