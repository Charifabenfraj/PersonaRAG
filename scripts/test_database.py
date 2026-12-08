
from backend.app.core.database import (
    get_database,
    check_database_connection,
    close_database_connection,
)


def main():
    print("=" * 55)
    print("       PERSONARAG - DATABASE TEST")
    print("=" * 55)

    try:
        print("\n[1/3] Testing MongoDB connection...")

        if not check_database_connection():
            raise RuntimeError("MongoDB connection failed")

        print("SUCCESS: MongoDB connection established!")

        print("\n[2/3] Selecting database...")

        db = get_database()
        print(f"SUCCESS: Database selected: {db.name}")

        print("\n[3/3] Checking collections...")

        collections = db.list_collection_names()

        for collection in collections:
            print(f"- {collection}")

        print("\nSUCCESS: Database is accessible!")
        print("\nALL DATABASE TESTS PASSED!")

    finally:
        close_database_connection()


if __name__ == "__main__":
    main()
