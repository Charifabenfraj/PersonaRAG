
import os
import platform
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from backend.app.api.auth import router as auth_router
from backend.app.api.tenants import router as tenants_router
from backend.app.api.members import router as members_router
from backend.app.api.documents import router as documents_router
from backend.app.api.professional_profiles import (
    router as professional_profiles_router,
)
from backend.app.api.conversations import router as conversations_router
from backend.app.api.questions import router as questions_router

PROJECT_ROOT = Path(__file__).resolve().parents[2]
WINDOWS = platform.system() == "Windows"


def _start_celery_worker() -> subprocess.Popen | None:
    """Start the Celery worker alongside the API (set CELERY_AUTOSTART=0 to skip)."""
    if os.getenv("CELERY_AUTOSTART", "1").lower() in {"0", "false", "no"}:
        print("Celery autostart disabled (CELERY_AUTOSTART=0).")
        return None

    cmd = [
        sys.executable,
        "-m",
        "celery",
        "-A",
        "backend.app.core.celery_app:celery_app",
        "worker",
        "--pool=solo",
        "--loglevel=info",
    ]
    kwargs: dict = {"cwd": str(PROJECT_ROOT)}
    if WINDOWS:
        # Own process group so Ctrl+C on uvicorn doesn't kill the worker
        # directly; we terminate it explicitly on shutdown instead.
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True

    try:
        proc = subprocess.Popen(cmd, **kwargs)
    except OSError as exc:
        print(f"Failed to start Celery worker: {exc}")
        return None

    print(f"Celery worker started (pid={proc.pid}, pool=solo).")
    return proc


def _stop_celery_worker(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    if WINDOWS:
        # Kill the whole tree: the worker may have leftover billiard children.
        subprocess.run(
            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
            capture_output=True,
        )
    else:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
    print("Celery worker stopped.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Starting PersonaRAG API...")
    celery_proc = _start_celery_worker()
    yield
    print("Shutting down PersonaRAG API...")
    _stop_celery_worker(celery_proc)


app = FastAPI(
    title="PersonaRAG API",
    description="Personalized Advanced RAG Platform",
    version="0.1.0",
    lifespan=lifespan,
)


# Authentication routes
app.include_router(auth_router)

# Workspace routes
app.include_router(tenants_router)
app.include_router(members_router)

# Document routes
app.include_router(documents_router)

# Professional profile routes
app.include_router(professional_profiles_router)
app.include_router(conversations_router)

# Question routes
app.include_router(questions_router)


@app.get("/")
async def root():
    return {
        "message": "Welcome to PersonaRAG API",
        "status": "running",
        "version": "0.1.0",
    }


@app.get("/health/live")
async def health_live():
    return {"status": "alive"}


@app.get("/health/ready")
async def health_ready():
    return {"status": "ready"}

