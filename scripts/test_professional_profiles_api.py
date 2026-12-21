from fastapi.testclient import TestClient
from unittest.mock import patch

from backend.app.main import app
from backend.app.api.dependencies import (
    get_current_user,
    get_current_tenant_membership,
)
from backend.app.models.user import UserPublic
from datetime import datetime, timezone


TEST_USER = UserPublic(
    id="test-user-001",
    email="test@example.com",
    full_name="Test User",
    is_active=True,
    created_at=datetime.now(timezone.utc),
)

TEST_TENANT_ID = "test-tenant-001"

PROFILE_DATA = {
    "job_title": "Data Scientist",
    "domain": "Artificial Intelligence",
    "experience_years": 2,
    "skills": ["Python", "Machine Learning", "SQL"],
    "bio": "Professional profile for API testing.",
    "goals": ["Improve AI skills"],
}


def test_professional_profiles_api():
    print("=" * 60)
    print("PERSONARAG - PROFESSIONAL PROFILE API TEST")
    print("=" * 60)

    app.dependency_overrides[get_current_user] = lambda: TEST_USER
    app.dependency_overrides[get_current_tenant_membership] = (
        lambda tenant_id: {
            "user_id": TEST_USER.id,
            "tenant_id": tenant_id,
            "role": "owner",
            "status": "active",
        }
    )

    try:
        with patch(
            "backend.app.api.professional_profiles.profile_service"
        ) as service:
            with TestClient(app) as client:

                base_url = (
                    f"/tenants/{TEST_TENANT_ID}/professional-profile"
                )

                # 1. CREATE
                service.create_profile.return_value = {
                    "id": "profile-001",
                    "user_id": TEST_USER.id,
                    "tenant_id": TEST_TENANT_ID,
                    **PROFILE_DATA,
                    "created_at": datetime.now(timezone.utc),
                    "updated_at": datetime.now(timezone.utc),
                }

                response = client.post(
                    base_url,
                    json={"profile_data": PROFILE_DATA},
                )

                assert response.status_code == 201, response.text
                assert response.json()["job_title"] == "Data Scientist"
                print("[PASS] Create professional profile")

                # 2. GET
                service.get_profile.return_value = (
                    service.create_profile.return_value
                )

                response = client.get(base_url)

                assert response.status_code == 200, response.text
                assert response.json()["domain"] == "Artificial Intelligence"
                print("[PASS] Get professional profile")

                # 3. UPDATE
                updated_profile = {
                    **service.create_profile.return_value,
                    "job_title": "Senior Data Scientist",
                }
                service.update_profile.return_value = updated_profile

                response = client.patch(
                    base_url,
                    json={"profile_data": {"job_title": "Senior Data Scientist"}},
                )

                assert response.status_code == 200, response.text
                assert response.json()["job_title"] == "Senior Data Scientist"
                print("[PASS] Update professional profile")

                # 4. PROFILE NOT FOUND
                service.get_profile.return_value = None

                response = client.get(base_url)

                assert response.status_code == 404
                print("[PASS] Profile not found")

                # 5. UPDATE NONEXISTENT PROFILE
                service.update_profile.return_value = None

                response = client.patch(
                    base_url,
                    json={"profile_data": {"job_title": "Developer"}},
                )

                assert response.status_code == 404
                print("[PASS] Update nonexistent profile")

                # 6. DUPLICATE PROFILE
                service.create_profile.side_effect = ValueError(
                    "A professional profile already exists."
                )

                response = client.post(
                    base_url,
                    json={"profile_data": PROFILE_DATA},
                )

                assert response.status_code == 409
                print("[PASS] Duplicate profile rejected")

                # 7. INVALID EXPERIENCE
                response = client.post(
                    base_url,
                    json={
                        **PROFILE_DATA,
                        "experience_years": 100,
                    },
                )

                assert response.status_code == 422
                print("[PASS] Invalid experience rejected")

        print("\\nALL PROFESSIONAL PROFILE API TESTS PASSED!")

    finally:
        app.dependency_overrides.pop(get_current_user, None)
        app.dependency_overrides.pop(
            get_current_tenant_membership, None
        )


if __name__ == "__main__":
    test_professional_profiles_api()
