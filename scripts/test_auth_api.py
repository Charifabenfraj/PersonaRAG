
import uuid

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.repositories.user_repository import UserRepository


def test_auth_api():
    print("=" * 55)
    print("       PERSONARAG - AUTHENTICATION API TEST")
    print("=" * 55)

    # Generate a unique temporary account
    test_email = f"api_test_{uuid.uuid4().hex[:12]}@example.com"
    test_password = "PersonaRAG-Test-2026"

    user_repository = UserRepository()

    try:
        with TestClient(app) as client:

            # 1. Access without authentication
            print("\n[1/5] Testing access without JWT...")

            response = client.get("/auth/me")

            assert response.status_code == 401, (
                f"Expected 401, received {response.status_code}"
            )

            print("SUCCESS: Unauthenticated access rejected!")

            # 2. Register a temporary user
            print("\n[2/5] Registering temporary test user...")

            response = client.post(
                "/auth/register",
                json={
                    "email": test_email,
                    "password": test_password,
                    "full_name": "PersonaRAG API Test"
                }
            )

            assert response.status_code == 201, (
                f"Registration failed: {response.status_code} "
                f"- {response.text}"
            )

            registered_user = response.json()
            print("SUCCESS: Temporary user registered!")

            # 3. Login and obtain JWT
            print("\n[3/5] Testing login and JWT generation...")

            response = client.post(
                "/auth/login",
                json={
                    "email": test_email,
                    "password": test_password
                }
            )

            assert response.status_code == 200, (
                f"Login failed: {response.status_code} "
                f"- {response.text}"
            )

            token = response.json()["access_token"]

            assert token, "Access token is empty!"

            print("SUCCESS: Login accepted!")
            print("SUCCESS: JWT access token generated!")

            # 4. Reject an invalid JWT
            print("\n[4/5] Testing invalid JWT...")

            response = client.get(
                "/auth/me",
                headers={
                    "Authorization": "Bearer invalid.token.value"
                }
            )

            assert response.status_code == 401, (
                f"Expected 401, received {response.status_code}"
            )

            print("SUCCESS: Invalid JWT rejected!")

            # 5. Access with a valid JWT
            print("\n[5/5] Testing authenticated user endpoint...")

            response = client.get(
                "/auth/me",
                headers={
                    "Authorization": f"Bearer {token}"
                }
            )

            assert response.status_code == 200, (
                f"Expected 200, received {response.status_code} "
                f"- {response.text}"
            )

            current_user = response.json()

            assert current_user["email"] == test_email
            assert current_user["id"] == registered_user["id"]
            assert current_user["is_active"] is True

            print("SUCCESS: Authenticated access granted!")
            print("SUCCESS: Correct user returned!")
            print("SUCCESS: User identity verified!")

        print("\n" + "=" * 55)
        print("ALL AUTHENTICATION API TESTS PASSED!")
        print("=" * 55)

    finally:
        # Remove only the temporary test account
        user_repository.collection.delete_one(
            {"email": test_email}
        )

        print("\nTemporary test account cleaned up!")


if __name__ == "__main__":
    test_auth_api()
