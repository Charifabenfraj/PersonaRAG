
import os
import sys

from pathlib import Path
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import (
    ServerSelectionTimeoutError,
    OperationFailure,
    PyMongoError,
)

# Charger le .env depuis la racine du projet
PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

MONGODB_URI = os.getenv("MONGODB_URI")
MONGODB_DATABASE = os.getenv("MONGODB_DATABASE", "personarag")

if not MONGODB_URI:
    print("ERREUR : MONGODB_URI est absente du fichier .env")
    sys.exit(1)

client = None

try:
    print("=" * 50)
    print("       PERSONARAG - MONGODB CONNECTION TEST")
    print("=" * 50)

    # 1. Connexion
    print("\n[1/4] Connexion à MongoDB...")
    client = MongoClient(
        MONGODB_URI,
        serverSelectionTimeoutMS=5000
    )

    # 2. Vérifier le serveur
    print("[2/4] Vérification du serveur...")
    result = client.admin.command("ping")
    print("SUCCESS :", result)

    # 3. Accéder à la base de données
    print("\n[3/4] Accès à la base de données...")
    db = client[MONGODB_DATABASE]
    print("SUCCESS : Database =", MONGODB_DATABASE)

    # 4. Tester écriture et lecture
    print("\n[4/4] Test d'écriture et de lecture...")

    collection = db["connection_tests"]

    test_document = {
        "project": "PersonaRAG",
        "test": "MongoDB connection",
        "status": "success"
    }

    inserted = collection.insert_one(test_document)
    print("Document inserted :", inserted.inserted_id)

    retrieved = collection.find_one(
        {"_id": inserted.inserted_id}
    )

    if retrieved and retrieved["status"] == "success":
        print("SUCCESS : Document retrieved correctly!")
    else:
        raise RuntimeError("Document retrieval failed")

    print("\n" + "=" * 50)
    print("ALL MONGODB TESTS PASSED!")
    print("=" * 50)

except ServerSelectionTimeoutError:
    print("\nERROR : MongoDB server is unreachable.")
    print("Check that the Docker container is running.")

except OperationFailure as error:
    print("\nERROR : MongoDB authentication failed.")
    print("Check your username and password.")
    print("Details:", error)

except PyMongoError as error:
    print("\nMONGODB ERROR:", error)

except Exception as error:
    print("\nERROR:", error)

finally:
    if client:
        client.close()
        print("\nMongoDB connection closed.")
