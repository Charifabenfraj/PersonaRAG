
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):

    # MongoDB
    MONGODB_URI: str
    MONGODB_DATABASE: str = "personarag"

    # JWT Security
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # Document storage
    DOCUMENT_STORAGE_ROOT: Path = Path("D:/PersonaRAG_Storage")

    MAX_DOCUMENT_SIZE_MB: int = 20

    ALLOWED_DOCUMENT_EXTENSIONS: list[str] = [
        ".pdf",
        ".docx",
        ".pptx",
        ".txt"
    ]

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )


settings = Settings()
