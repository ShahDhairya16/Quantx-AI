# QUANTX AI Python backend

FastAPI backend starter for the QUANTX AI educational trading research demo. It provides health endpoints and Swagger documentation. The interface still displays synthetic sample data; database access, real market data, strategy calculations, and paper-order persistence are not implemented yet.

## Run locally (Windows PowerShell)

Prerequisites: Python 3.11 or newer.

```powershell
cd D:\QUANTX_AI\backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

If PowerShell blocks activation, run the server without activation:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

Useful URLs:

- API health: `http://127.0.0.1:8001/api/v1/health`
- Analysis engine health: `http://127.0.0.1:8001/api/v1/engine/health`
- Swagger UI: `http://127.0.0.1:8001/docs`
- ReDoc: `http://127.0.0.1:8001/redoc`

`SUPABASE_DATABASE_URL` is reserved in the example configuration but is not used yet. The SQL files under `../database/` are MySQL references and must be migrated to PostgreSQL before they can be applied to Supabase.
