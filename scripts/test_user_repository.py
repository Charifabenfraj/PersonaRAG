
from backend.app.repositories.user_repository import UserRepository


def main():
    print("=" * 55)
    print("       PERSONARAG - USER REPOSITORY TEST")
    print("=" * 55)

    repository = UserRepository()

    print("\n[1/3] Testing email search...")

    user = repository.get_by_email(
        "nonexistent-personarag-test@example.com"
    )

    assert user is None
    print("SUCCESS: Non-existing user handled correctly!")

    print("\n[2/3] Testing email existence...")

    exists = repository.email_exists(
        "nonexistent-personarag-test@example.com"
    )

    assert exists is False
    print("SUCCESS: Email existence check works!")

    print("\n[3/3] Testing invalid MongoDB ID...")

    user = repository.get_by_id("invalid-id")

    assert user is None
    print("SUCCESS: Invalid ID handled correctly!")

    print("\n" + "=" * 55)
    print("ALL USER REPOSITORY TESTS PASSED!")
    print("=" * 55)


if __name__ == "__main__":
    main()
