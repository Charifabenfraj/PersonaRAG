
from uuid import uuid4

from backend.app.services.auth_service import AuthService
from backend.app.repositories.user_repository import UserRepository
from backend.app.models.user import UserRegister


def main():
    print("=" * 55)
    print("       PERSONARAG - AUTH SERVICE TEST")
    print("=" * 55)

    service = AuthService()
    repository = UserRepository()

    # Generate a unique test email
    test_email = f"test-{uuid4().hex}@example.com"

    try:
        print("\n[1/3] Testing user registration...")

        registration_data = UserRegister(
            email=test_email,
            password="PersonaRAG-Test-2026!",
            full_name="PersonaRAG Test"
        )

        user = service.register_user(registration_data)

        assert user.email == test_email
        assert user.is_active is True

        print("SUCCESS: User registered!")
        print("SUCCESS: Public user information returned!")

        print("\n[2/3] Verifying MongoDB document...")

        stored_user = repository.get_by_email(test_email)

        assert stored_user is not None
        assert stored_user["hashed_password"].startswith("$argon2")
        assert stored_user["hashed_password"] != "PersonaRAG-Test-2026!"
        assert "password" not in stored_user

        print("SUCCESS: User stored in MongoDB!")
        print("SUCCESS: Password stored as Argon2 hash!")

        print("\n[3/3] Testing duplicate email protection...")

        try:
            service.register_user(registration_data)
            raise AssertionError("Duplicate registration was accepted.")
        except ValueError as error:
            assert "already exists" in str(error)

        print("SUCCESS: Duplicate email rejected!")

        print("\nALL AUTH SERVICE TESTS PASSED!")

    finally:
        # Remove only the temporary test account
        repository.collection.delete_one({"email": test_email})
        print("\nTemporary test account cleaned up.")


if __name__ == "__main__":
    main()
