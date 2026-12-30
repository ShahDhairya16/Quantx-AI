# QUANTX AI

College project monorepo: React + Vite frontend and Python + FastAPI backend. The local starter runs without Docker or a database.

## Requirements

- Windows PowerShell
- Python 3.11+
- Node.js 20.19+ or 22.12+

## Run the project locally

Open two PowerShell terminals.

### Terminal 1: start FastAPI

```powershell
cd D:\QUANTX_AI\backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

API docs: `http://127.0.0.1:8001/docs`.

### Terminal 2: start React

```powershell
cd D:\QUANTX_AI\frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Open `http://127.0.0.1:5173`. Vite forwards `/api` requests to FastAPI on port 8001. Keep both terminals running while using the app.

## Current project scope

The screens are a team demo prototype and use synthetic sample values. Health endpoints are implemented; live India/US market feeds, strategies/backtests, Supabase persistence, login, and paper-order execution still need implementation. No real trades are sent.

The SQL files in `database/` preserve the earlier MySQL schema as references. Supabase uses PostgreSQL, so these files are not ready to import there. Create and review a PostgreSQL migration before adding the database URL to the backend.

## Folder layout

- `frontend/` — React + TypeScript + Vite
- `backend/` — Python + FastAPI
- `database/` — legacy MySQL schema references; future PostgreSQL migrations
- `docs/` — project notes

See each folder's README for its own commands. Do not commit `.env` files or credentials.

