
import os
import platform
from pathlib import Path
from urllib.parse import quote

from dotenv import load_dotenv
from celery import Celery


# Charger le .env depuis la racine PersonaRAG
PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = os.getenv("REDIS_PORT", "6379")
REDIS_PASSWORD = quote(os.getenv("REDIS_PASSWORD", ""), safe="")

BROKER_DB = os.getenv("REDIS_DB_BROKER", "0")
BACKEND_DB = os.getenv("REDIS_DB_BACKEND", "1")

REDIS_URL = f"redis://:{REDIS_PASSWORD}@{REDIS_HOST}:{REDIS_PORT}"

celery_app = Celery(
    "personarag",
    broker=f"{REDIS_URL}/{BROKER_DB}",
    backend=f"{REDIS_URL}/{BACKEND_DB}",
    include=[
    "backend.app.tasks.health_task",
    "backend.app.tasks.document_task",
],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    result_expires=3600,
    broker_connection_retry_on_startup=True,
    # Windows: the prefork/spawn pool crashes with WinError 6/5 (invalid
    # handle / access denied on billiard semaphores). solo runs tasks in the
    # main process and is reliable for local development.
    worker_pool="solo" if platform.system() == "Windows" else "prefork",
)
celery_app.autodiscover_tasks(["backend.app"])