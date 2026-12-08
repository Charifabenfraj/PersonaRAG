
from uuid import uuid4

from backend.app.services.auth_service import AuthService
from backend.app.repositories.user_repository import UserRepository
from backend.app.models.user import UserRegister, UserLogin
from backend.app.core.security import decode_access_token


def main():
    print("=" * 55)
    print("       PERSONARAG - LOGIN TEST")
    print("=" * 55)

    service = AuthService()
    repository = UserRepository()

    test_email = f"login-{uuid4().hex}@example.com"
    test_password = "PersonaRAG-Test-2026!"

    try:
        print("\n[1/4] Creating temporary test user...")

        service.register_user(
            UserRegister(
                email=test_email,
                password=test_password,
                full_name="Login Test User"
            )
        )

        print("SUCCESS: Test user created!")

        print("\n[2/4] Testing successful login...")

        result = service.login_user(
            UserLogin(
                email=test_email,
                password=test_password
            )
        )

        assert result["token_type"] == "bearer"
        assert result["access_token"]

        print("SUCCESS: Login accepted!")
        print("SUCCESS: JWT access token generated!")

        print("\n[3/4] Testing JWT token...")

        payload = decode_access_token(result["access_token"])

        assert payload["sub"] == result["user"]["id"]
        assert payload["type"] == "access"

        print("SUCCESS: JWT subject matches user ID!")

        print("\n[4/4] Testing incorrect password...")

        try:
            service.login_user(
                UserLogin(
                    email=test_email,
                    password="Wrong-Password-123!"
                )
            )
            raise AssertionError("Incorrect password was accepted.")

        except ValueError as error:
            assert str(error) == "Incorrect email or password."

        print("SUCCESS: Incorrect password rejected!")

        stored_user = repository.get_by_email(test_email)
        assert stored_user["last_login_at"] is not None

        print("SUCCESS: Last login timestamp updated!")

        print("\nALL LOGIN TESTS PASSED!")

    finally:
        repository.collection.delete_one({"email": test_email})
        print("\nTemporary test account cleaned up.")


if __name__ == "__main__":
    main()
