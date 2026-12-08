
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from qdrant_client import QdrantClient, models

# Load environment variables
PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

QDRANT_URL = os.getenv("QDRANT_URL")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
COLLECTION = os.getenv("QDRANT_COLLECTION", "personarag_chunks")

client = None

try:
    print("=" * 50)
    print("       PERSONARAG - QDRANT CLOUD TEST")
    print("=" * 50)

    if not QDRANT_URL or not QDRANT_API_KEY:
        raise ValueError("QDRANT_URL or QDRANT_API_KEY is missing")

    # 1. Connect to Qdrant Cloud
    print("\n[1/4] Connecting to Qdrant Cloud...")

    client = QdrantClient(
        url=QDRANT_URL,
        api_key=QDRANT_API_KEY,
        timeout=15
    )

    # 2. Check connection
    print("[2/4] Checking server...")
    collections = client.get_collections()
    print("SUCCESS: Qdrant Cloud connection established!")

    # 3. Check or create collection
    print("\n[3/4] Checking collection...")

    if client.collection_exists(COLLECTION):
        print(f"SUCCESS: Collection '{COLLECTION}' already exists.")
    else:
        print(f"Creating collection '{COLLECTION}'...")

        client.create_collection(
            collection_name=COLLECTION,
            vectors_config=models.VectorParams(
                size=384,
                distance=models.Distance.COSINE
            )
        )

        print("SUCCESS: Collection created!")

    # 4. Verify collection configuration
    print("\n[4/4] Checking collection configuration...")

    info = client.get_collection(COLLECTION)

    print("Collection:", COLLECTION)
    print("Vector size:", info.config.params.vectors.size)
    print("Distance:", info.config.params.vectors.distance)
    print("Points count:", info.points_count)

    print("\n" + "=" * 50)
    print("ALL QDRANT CLOUD TESTS PASSED!")
    print("=" * 50)

except Exception as error:
    print("\nQDRANT ERROR:", error)
    sys.exit(1)

finally:
    if client:
        client.close()
        print("\nQdrant connection closed.")
