
from datetime import timedelta

import jwt

from backend.app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
)


def main():
    print("=" * 55)
    print("       PERSONARAG - SECURITY TEST")
    print("=" * 55)

    # 1. Test password hashing
    print("\n[1/4] Testing Argon2 password hashing...")

    password = "PersonaRAG-Test-2026!"
    hashed_password = hash_password(password)

    assert hashed_password.startswith("$argon2")
    print("SUCCESS: Password hashed with Argon2!")

    # 2. Test password verification
    print("\n[2/4] Testing password verification...")

    assert verify_password(password, hashed_password)
    assert not verify_password("Wrong-Password", hashed_password)

    print("SUCCESS: Correct password accepted!")
    print("SUCCESS: Incorrect password rejected!")

    # 3. Test JWT generation
    print("\n[3/4] Testing JWT generation...")

    token = create_access_token(subject="test-user-123")

    assert isinstance(token, str) and len(token) > 0
    print("SUCCESS: JWT access token generated!")

    # 4. Test JWT validation
    print("\n[4/4] Testing JWT validation...")

    payload = decode_access_token(token)

    assert payload["sub"] == "test-user-123"
    assert payload["type"] == "access"

    print("SUCCESS: JWT signature validated!")
    print("SUCCESS: JWT subject verified!")
    print("SUCCESS: JWT token type verified!")

    print("\n" + "=" * 55)
    print("ALL SECURITY TESTS PASSED!")
    print("=" * 55)


if __name__ == "__main__":
    main()
