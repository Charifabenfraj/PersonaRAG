import mongomock

from pymongo.errors import DuplicateKeyError

import backend.app.repositories.professional_profile_repository as repository_module


# Create an isolated MongoDB database in memory.
mongo_client = mongomock.MongoClient()
test_database = mongo_client["personarag_test"]


# Replace the real database accessor with the simulated database.
repository_module.get_database = lambda: test_database


from backend.app.repositories.professional_profile_repository import (
    ProfessionalProfileRepository,
)


def run_test(name, callback):
    try:
        callback()
        print(f"[PASS] {name}")
        return True
    except Exception as error:
        print(f"[FAIL] {name}: {error}")
        return False


def reset_repository():
    test_database.drop_collection("professional_profiles")
    return ProfessionalProfileRepository()


def test_create_profile():
    repository = reset_repository()

    profile = repository.create_profile(
        user_id="user-1",
        tenant_id="tenant-1",
        profile_data={
            "job_title": "Data Analyst",
            "domain": "Business Intelligence",
            "skills": ["Python", "SQL"],
        },
    )

    assert profile is not None
    assert profile["job_title"] == "Data Analyst"
    assert profile["user_id"] == "user-1"
    assert profile["tenant_id"] == "tenant-1"
    assert "id" in profile
    assert "_id" not in profile


def test_get_profile():
    repository = reset_repository()

    repository.create_profile(
        "user-1",
        "tenant-1",
        {"job_title": "Developer"},
    )

    profile = repository.get_profile("user-1", "tenant-1")

    assert profile is not None
    assert profile["job_title"] == "Developer"


def test_profile_not_found():
    repository = reset_repository()

    profile = repository.get_profile("unknown-user", "tenant-1")

    assert profile is None


def test_update_profile():
    repository = reset_repository()

    repository.create_profile(
        "user-1",
        "tenant-1",
        {"job_title": "Junior Developer"},
    )

    updated = repository.update_profile(
        "user-1",
        "tenant-1",
        {"job_title": "Senior Developer"},
    )

    assert updated["job_title"] == "Senior Developer"


def test_update_nonexistent_profile():
    repository = reset_repository()

    result = repository.update_profile(
        "user-1",
        "tenant-1",
        {"job_title": "Developer"},
    )

    assert result is None


def test_unique_user_tenant_index():
    repository = reset_repository()

    repository.create_profile(
        "user-1",
        "tenant-1",
        {"job_title": "Developer"},
    )

    try:
        repository.collection.insert_one({
            "user_id": "user-1",
            "tenant_id": "tenant-1",
            "job_title": "Another profile",
        })
    except DuplicateKeyError:
        return

    raise AssertionError("Unique index did not prevent duplicate profile.")


def test_same_user_different_tenants():
    repository = reset_repository()

    repository.create_profile(
        "user-1",
        "tenant-1",
        {"job_title": "Data Analyst"},
    )

    repository.create_profile(
        "user-1",
        "tenant-2",
        {"job_title": "Developer"},
    )

    profile_one = repository.get_profile("user-1", "tenant-1")
    profile_two = repository.get_profile("user-1", "tenant-2")

    assert profile_one["job_title"] == "Data Analyst"
    assert profile_two["job_title"] == "Developer"


def test_tenant_isolation():
    repository = reset_repository()

    repository.create_profile(
        "user-1",
        "tenant-1",
        {"job_title": "Data Analyst"},
    )

    profile = repository.get_profile("user-1", "tenant-2")

    assert profile is None


def test_protected_fields_cannot_be_updated():
    repository = reset_repository()

    repository.create_profile(
        "user-1",
        "tenant-1",
        {"job_title": "Data Analyst"},
    )

    updated = repository.update_profile(
        "user-1",
        "tenant-1",
        {
            "job_title": "Senior Data Analyst",
            "user_id": "user-2",
            "tenant_id": "tenant-2",
        },
    )

    assert updated["job_title"] == "Senior Data Analyst"
    assert updated["user_id"] == "user-1"
    assert updated["tenant_id"] == "tenant-1"


def main():
    tests = [
        ("Create profile", test_create_profile),
        ("Get profile", test_get_profile),
        ("Profile not found", test_profile_not_found),
        ("Update profile", test_update_profile),
        ("Update nonexistent profile", test_update_nonexistent_profile),
        ("Unique user-tenant index", test_unique_user_tenant_index),
        ("Same user in different tenants", test_same_user_different_tenants),
        ("Tenant isolation", test_tenant_isolation),
        ("Protected fields cannot be updated", test_protected_fields_cannot_be_updated),
    ]

    print("\n========== PROFESSIONAL PROFILE REPOSITORY TESTS ==========\n")

    results = [
        run_test(name, callback)
        for name, callback in tests
    ]

    passed = sum(results)
    failed = len(results) - passed

    print("\n===========================================================")
    print(f"Results: {passed}/{len(results)} tests passed")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print("===========================================================")

    mongo_client.close()

    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
