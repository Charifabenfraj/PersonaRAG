from datetime import datetime, timezone
from copy import deepcopy

from backend.app.services.professional_profile_service import (
    ProfessionalProfileService,
)


class FakeProfessionalProfileRepository:
    """In-memory repository used for isolated service tests."""

    def __init__(self):
        self.profiles = {}

    def create_profile(self, user_id, tenant_id, profile_data):
        key = (user_id, tenant_id)

        if key in self.profiles:
            raise ValueError("Profile already exists.")

        now = datetime.now(timezone.utc)

        profile = {
            "id": f"profile-{len(self.profiles) + 1}",
            "user_id": user_id,
            "tenant_id": tenant_id,
            **deepcopy(profile_data),
            "created_at": now,
            "updated_at": now,
        }

        self.profiles[key] = profile
        return deepcopy(profile)

    def get_profile(self, user_id, tenant_id):
        profile = self.profiles.get((user_id, tenant_id))
        return deepcopy(profile) if profile else None

    def update_profile(self, user_id, tenant_id, update_data):
        key = (user_id, tenant_id)
        profile = self.profiles.get(key)

        if profile is None:
            return None

        profile.update(deepcopy(update_data))
        profile["updated_at"] = datetime.now(timezone.utc)

        return deepcopy(profile)


def run_test(name, callback):
    try:
        callback()
        print(f"[PASS] {name}")
        return True
    except Exception as error:
        print(f"[FAIL] {name}: {error}")
        return False


def test_create_profile():
    repository = FakeProfessionalProfileRepository()
    service = ProfessionalProfileService(repository)

    profile = service.create_profile(
        user_id="user-1",
        tenant_id="tenant-1",
        profile_data={
            "job_title": "Data Analyst",
            "domain": "Business Intelligence",
            "experience_years": 2,
            "skills": ["Python", "SQL"],
            "bio": "Data analysis professional.",
            "goals": ["Improve data analysis"],
        },
    )

    assert profile["job_title"] == "Data Analyst"
    assert profile["tenant_id"] == "tenant-1"
    assert profile["user_id"] == "user-1"


def test_get_profile():
    repository = FakeProfessionalProfileRepository()
    service = ProfessionalProfileService(repository)

    service.create_profile(
        "user-1",
        "tenant-1",
        {"job_title": "Developer"},
    )

    profile = service.get_profile("user-1", "tenant-1")

    assert profile is not None
    assert profile["job_title"] == "Developer"


def test_update_profile():
    repository = FakeProfessionalProfileRepository()
    service = ProfessionalProfileService(repository)

    service.create_profile(
        "user-1",
        "tenant-1",
        {"job_title": "Junior Developer"},
    )

    updated = service.update_profile(
        "user-1",
        "tenant-1",
        {"job_title": "Senior Developer"},
    )

    assert updated["job_title"] == "Senior Developer"


def test_profile_not_found():
    repository = FakeProfessionalProfileRepository()
    service = ProfessionalProfileService(repository)

    profile = service.get_profile("user-1", "tenant-1")

    assert profile is None


def test_update_nonexistent_profile():
    repository = FakeProfessionalProfileRepository()
    service = ProfessionalProfileService(repository)

    profile = service.update_profile(
        "user-1",
        "tenant-1",
        {"job_title": "Developer"},
    )

    assert profile is None


def test_tenant_isolation():
    repository = FakeProfessionalProfileRepository()
    service = ProfessionalProfileService(repository)

    service.create_profile(
        "user-1",
        "tenant-1",
        {"job_title": "Data Analyst"},
    )

    other_tenant_profile = service.get_profile(
        "user-1",
        "tenant-2",
    )

    assert other_tenant_profile is None


def test_update_cannot_cross_tenants():
    repository = FakeProfessionalProfileRepository()
    service = ProfessionalProfileService(repository)

    service.create_profile(
        "user-1",
        "tenant-1",
        {"job_title": "Data Analyst"},
    )

    result = service.update_profile(
        "user-1",
        "tenant-2",
        {"job_title": "Administrator"},
    )

    original = service.get_profile("user-1", "tenant-1")

    assert result is None
    assert original["job_title"] == "Data Analyst"


def test_invalid_experience_years():
    repository = FakeProfessionalProfileRepository()
    service = ProfessionalProfileService(repository)

    try:
        service.create_profile(
            "user-1",
            "tenant-1",
            {
                "job_title": "Developer",
                "experience_years": 100,
            },
        )
    except Exception as error:
        from pydantic import ValidationError
        assert isinstance(error, ValidationError)
        return

    raise AssertionError("Invalid experience years were accepted.")


def main():
    tests = [
        ("Create professional profile", test_create_profile),
        ("Get professional profile", test_get_profile),
        ("Update professional profile", test_update_profile),
        ("Profile not found", test_profile_not_found),
        ("Update nonexistent profile", test_update_nonexistent_profile),
        ("Tenant isolation", test_tenant_isolation),
        ("Prevent cross-tenant update", test_update_cannot_cross_tenants),
        ("Validate experience years", test_invalid_experience_years),
    ]

    print("\n========== PROFESSIONAL PROFILE SERVICE TESTS ==========\n")

    results = [
        run_test(name, callback)
        for name, callback in tests
    ]

    passed = sum(results)
    failed = len(results) - passed

    print("\n========================================================")
    print(f"Results: {passed}/{len(results)} tests passed")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print("========================================================")

    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
