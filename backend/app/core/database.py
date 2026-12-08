
from pymongo import MongoClient
from pymongo.database import Database

from backend.app.core.config import settings


# MongoDB client configuration
client = MongoClient(
    settings.MONGODB_URI,
    serverSelectionTimeoutMS=5000,
    tz_aware=True,
)

# Select PersonaRAG database
database: Database = client[settings.MONGODB_DATABASE]


def get_database() -> Database:
    """Return the PersonaRAG MongoDB database."""
    return database


def check_database_connection() -> bool:
    """Check whether MongoDB is reachable."""
    try:
        client.admin.command("ping")
        return True
    except Exception:
        return False


def close_database_connection() -> None:
    """Close the MongoDB client."""
    client.close()
