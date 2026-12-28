
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):

    # MongoDB
    MONGODB_URI: str
    MONGODB_DATABASE: str = "personarag"

    # Qdrant
    QDRANT_URL: str
    QDRANT_API_KEY: str
    QDRANT_COLLECTION: str = "personarag_chunks"

    # JWT Security
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # Gemini Generation
    GEMINI_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-3.7-flash"
    GEMINI_FALLBACK_MODEL: str | None = "gemini-3.1-flash-lite"

    # Judge Evaluation
    JUDGE_API_KEY: str | None = None
    JUDGE_MODEL: str = "gemini-3.7-flash"
    JUDGE_PROVIDER: str = "google"

    # Document storage
    DOCUMENT_STORAGE_ROOT: Path = Path("D:/PersonaRAG_Storage")

    MAX_DOCUMENT_SIZE_MB: int = 20

    ALLOWED_DOCUMENT_EXTENSIONS: list[str] = [
        ".pdf",
        ".docx",
        ".pptx",
        ".txt",
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".gif",
    ]

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )


settings = Settings()
