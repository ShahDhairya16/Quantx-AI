# QUANTX AI frontend

React + TypeScript app with a login screen, an India EOD Market Explorer, a Strategies section (dashboard, seven strategy pages, charts, settings and report downloads), the AI vs AI Arena, and an NIFTY RSI/Bollinger strategy scanner/backtest. Other screens remain prototype views with synthetic sample data.

## Run locally (Windows PowerShell)

~~~powershell
cd D:\QUANTX_AI\frontend
npm install
Copy-Item .env.example .env
npm run dev
~~~

Keep FastAPI running on port 8001 in another terminal. Open http://127.0.0.1:5173 and sign in with the demo email/password configured in backend/.env.

The browser keeps the signed 12-hour bearer token in local storage and sends it to authenticated market/strategy routes. Sign out in the sidebar to clear it. The TejHQ API key stays server-side in backend/.env and never goes into frontend/.env or browser code.
