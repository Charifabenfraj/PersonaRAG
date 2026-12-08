
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import PyMongoError

# Project configuration
PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

MONGODB_URI = os.getenv("MONGODB_URI")
DATABASE_NAME = os.getenv("MONGODB_DATABASE", "personarag")

client = None

try:
    print("=" * 55)
    print("       PERSONARAG - MONGODB INSPECTION")
    print("=" * 55)

    if not MONGODB_URI:
        raise ValueError("MONGODB_URI is missing from .env")

    print("\n[1/4] Connecting to MongoDB Atlas...")

    client = MongoClient(
        MONGODB_URI,
        serverSelectionTimeoutMS=10000
    )

    client.admin.command("ping")
    print("SUCCESS: MongoDB connection established!")

    print("\n[2/4] Selecting database...")

    db = client[DATABASE_NAME]
    print("Database:", DATABASE_NAME)

    print("\n[3/4] Listing collections...")

    collections = db.list_collection_names()

    if collections:
        for name in sorted(collections):
            print("-", name)
    else:
        print("No collections found.")

    print("\n[4/4] Inspecting existing indexes...")

    for name in sorted(collections):
        print(f"\nCollection: {name}")

        for index in db[name].list_indexes():
            print(
                f"  - {index['name']}: "
                f"{dict(index['key'])}"
            )

    print("\n" + "=" * 55)
    print("MONGODB INSPECTION COMPLETED!")
    print("=" * 55)

except (PyMongoError, ValueError, OSError) as error:
    print("\nMONGODB ERROR:", error)
    sys.exit(1)

finally:
    if client:
        client.close()
        print("\nMongoDB connection closed.")
