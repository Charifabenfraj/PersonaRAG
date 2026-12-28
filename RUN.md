# Run PersonaRAG

Exact commands to start the whole project (Windows PowerShell, repo root).

## Quick start (everything in one command)

```powershell
.\start.ps1
```

Starts Docker infra + backend (Celery worker auto-starts with it) + frontend.
Stop app processes (Docker stays up):

```powershell
.\stop.ps1
```

If scripts are blocked: `powershell -ExecutionPolicy Bypass -File .\start.ps1`

## 0. One-time setup

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
cd frontend
npm install
cd ..
```

Configuration lives in `.env` at the repo root (MongoDB Atlas URI, Redis, Qdrant,
MinIO, API keys). The frontend reads `frontend/.env` if needed
(`BACKEND_API_URL=http://localhost:8000` by default).

## 1. Infrastructure (Redis + Qdrant + MinIO)

```powershell
docker compose up -d
```

Redis is required for document indexing (Celery), Qdrant for vectors, MinIO for files.

## 2. Backend API — http://localhost:8000

```powershell
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

## 3. Celery worker — automatique

No manual step needed: the worker starts automatically with the backend
(see `backend/app/main.py` lifespan), using `--pool=solo` on Windows to
avoid the billiard WinError 6/5 crash. Logs appear in the backend terminal.

To disable: set `CELERY_AUTOSTART=0` in `.env`.

Manual start (only if the API isn't running) — new terminal:

```powershell
.venv\Scripts\python.exe -m celery -A backend.app.core.celery_app:celery_app worker --pool=solo --loglevel=info
```

## 4. Frontend — http://localhost:3000

```powershell
cd frontend
npm run dev
```

Production build instead:

```powershell
cd frontend
npm run build
npm start
```

## 5. Open the app

- http://localhost:3000/register — create the first account
- http://localhost:3000/login
- API docs: http://localhost:8000/docs
