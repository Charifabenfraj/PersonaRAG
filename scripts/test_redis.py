
import os
import sys
import uuid
from pathlib import Path

import redis
from dotenv import load_dotenv
from redis.exceptions import RedisError

# ==========================================
# PERSONARAG - REDIS CONNECTION TEST
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD")
BROKER_DB = int(os.getenv("REDIS_DB_BROKER", "0"))
BACKEND_DB = int(os.getenv("REDIS_DB_BACKEND", "1"))

client = None

try:
    print("=" * 55)
    print("          PERSONARAG - REDIS TEST")
    print("=" * 55)

    # 1. Verify configuration
    print("\n[1/5] Checking configuration...")

    if not REDIS_PASSWORD or REDIS_PASSWORD == "YOUR_REDIS_PASSWORD":
        raise ValueError("REDIS_PASSWORD is missing or not configured.")

    print("Host:", REDIS_HOST)
    print("Port:", REDIS_PORT)
    print("Broker DB:", BROKER_DB)
    print("Backend DB:", BACKEND_DB)
    print("Password configured: YES")

    # 2. Connect to Redis
    print("\n[2/5] Connecting to Redis...")

    client = redis.Redis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        password=REDIS_PASSWORD,
        db=BROKER_DB,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5,
    )

    # 3. Check server
    print("\n[3/5] Checking Redis server...")

    response = client.ping()
    print("SUCCESS:", response)

    # 4. Test write and read
    print("\n[4/5] Testing write and read...")

    test_key = f"personarag:test:{uuid.uuid4()}"
    test_value = "PersonaRAG Redis connection successful!"

    client.set(test_key, test_value, ex=60)

    retrieved_value = client.get(test_key)

    if retrieved_value != test_value:
        raise RuntimeError("Redis read/write test failed.")

    print("SUCCESS: Test value stored and retrieved!")
    print("Retrieved:", retrieved_value)

    # 5. Check both Redis databases
    print("\n[5/5] Checking Redis databases...")

    broker_client = client
    backend_client = redis.Redis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        password=REDIS_PASSWORD,
        db=BACKEND_DB,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5,
    )

    try:
        print("Broker DB:", broker_client.ping())
        print("Backend DB:", backend_client.ping())
    finally:
        backend_client.close()

    # Clean up test key
    client.delete(test_key)

    print("\n" + "=" * 55)
    print("       ALL REDIS TESTS PASSED!")
    print("=" * 55)

except (RedisError, ValueError, RuntimeError, OSError) as error:
    print("\nREDIS ERROR:", error)
    sys.exit(1)

finally:
    if client:
        client.close()
        print("\nRedis connection closed.")
