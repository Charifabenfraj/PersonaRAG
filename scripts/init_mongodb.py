
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient, ASCENDING
from pymongo.errors import PyMongoError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

MONGODB_URI = os.getenv("MONGODB_URI")
DATABASE_NAME = os.getenv("MONGODB_DATABASE", "personarag")

client = None

try:
    print("=" * 55)
    print("       PERSONARAG - DATABASE INITIALIZATION")
    print("=" * 55)

    if not MONGODB_URI:
        raise ValueError("MONGODB_URI is missing from .env")

    client = MongoClient(
        MONGODB_URI,
        serverSelectionTimeoutMS=10000
    )

    client.admin.command("ping")
    db = client[DATABASE_NAME]

    print("\nCreating collections and indexes...")

    collections = db.list_collection_names()

    required_collections = [
        "users",
        "tenants",
        "memberships"
    ]

    for name in required_collections:
        if name not in collections:
            db.create_collection(name)
            print(f"Created collection: {name}")
        else:
            print(f"Collection already exists: {name}")

    # USERS
    db.users.create_index(
        [("email", ASCENDING)],
        unique=True,
        name="unique_user_email"
    )

    # TENANTS
    db.tenants.create_index(
        [("slug", ASCENDING)],
        unique=True,
        name="unique_tenant_slug"
    )

    # MEMBERSHIPS
    db.memberships.create_index(
        [
            ("user_id", ASCENDING),
            ("tenant_id", ASCENDING)
        ],
        unique=True,
        name="unique_user_tenant_membership"
    )

    db.memberships.create_index(
        [
            ("tenant_id", ASCENDING),
            ("role", ASCENDING)
        ],
        name="tenant_role_index"
    )

    db.memberships.create_index(
        [
            ("user_id", ASCENDING),
            ("status", ASCENDING)
        ],
        name="user_status_index"
    )

    print("\nAll indexes created successfully!")

    print("\nFinal collections and indexes:")

    for name in sorted(db.list_collection_names()):
        print(f"\n{name}:")
        for index in db[name].list_indexes():
            print(f"  - {index['name']}: {dict(index['key'])}")

    print("\n" + "=" * 55)
    print("DATABASE INITIALIZATION COMPLETED!")
    print("=" * 55)

except (PyMongoError, ValueError, OSError) as error:
    print("\nDATABASE INITIALIZATION ERROR:", error)
    sys.exit(1)

finally:
    if client:
        client.close()
        print("\nMongoDB connection closed.")
