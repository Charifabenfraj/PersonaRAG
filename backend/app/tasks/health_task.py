from backend.app.core.celery_app import celery_app


@celery_app.task(name="personarag.health_check")
def health_check():
    return {
        "status": "success",
        "message": "PersonaRAG Celery worker is running",
    }
