
from contextlib import asynccontextmanager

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


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Starting PersonaRAG API...")
    yield
    print("Shutting down PersonaRAG API...")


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

