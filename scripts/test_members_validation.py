
import uuid

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.repositories.user_repository import UserRepository
from backend.app.repositories.tenant_repository import TenantRepository
from backend.app.repositories.membership_repository import MembershipRepository


def test_members_validation():

    print("=" * 60)
    print("   PERSONARAG - MEMBERSHIP VALIDATION TEST")
    print("=" * 60)

    unique_id = uuid.uuid4().hex[:12]
    password = "PersonaRAG-Test-2026"

    emails = {
        name: f"{name}_{unique_id}@example.com"
        for name in ["alice", "bob"]
    }

    user_repository = UserRepository()
    tenant_repository = TenantRepository()
    membership_repository = MembershipRepository()

    try:
        with TestClient(app) as client:

            # ==============================================
            # 1. REGISTER AND AUTHENTICATE USERS
            # ==============================================

            print("\n[1/6] Registering and authenticating users...")

            users = {}
            headers = {}

            for name, email in emails.items():

                response = client.post(
                    "/auth/register",
                    json={
                        "email": email,
                        "password": password,
                        "full_name": name.capitalize()
                    }
                )

                assert response.status_code == 201, response.text
                users[name] = response.json()

                login_response = client.post(
                    "/auth/login",
                    json={
                        "email": email,
                        "password": password
                    }
                )

                assert login_response.status_code == 200

                headers[name] = {
                    "Authorization": (
                        f"Bearer {login_response.json()['access_token']}"
                    )
                }

            print("SUCCESS: Users registered and authenticated!")

            # ==============================================
            # 2. CREATE WORKSPACE
            # ==============================================

            print("\n[2/6] Creating test workspace...")

            workspace_response = client.post(
                "/tenants",
                headers=headers["alice"],
                json={
                    "name": f"Validation Workspace {unique_id}"
                }
            )

            assert workspace_response.status_code == 201, (
                workspace_response.text
            )

            tenant_id = workspace_response.json()["id"]

            print("SUCCESS: Workspace created!")

            # ==============================================
            # 3. INVALID TENANT ID
            # ==============================================

            print("\n[3/6] Testing invalid workspace ID...")

            invalid_tenant_response = client.get(
                "/tenants/invalid-tenant-id/members",
                headers=headers["alice"]
            )

            assert invalid_tenant_response.status_code == 404, (
                invalid_tenant_response.text
            )

            print("SUCCESS: Invalid workspace ID rejected!")

            # ==============================================
            # 4. INVALID USER ID FORMAT
            # ==============================================

            print("\n[4/6] Testing invalid user ID format...")

            invalid_user_response = client.post(
                f"/tenants/{tenant_id}/members",
                headers=headers["alice"],
                json={
                    "user_id": "invalid-user-id",
                    "role": "member"
                }
            )

            assert invalid_user_response.status_code == 422, (
                invalid_user_response.text
            )

            print("SUCCESS: Invalid user ID format rejected!")

            # ==============================================
            # 5. NONEXISTENT USER AND MEMBERSHIP
            # ==============================================

            print("\n[5/6] Testing nonexistent user and membership...")

            nonexistent_user_id = "000000000000000000000001"

            nonexistent_user_response = client.post(
                f"/tenants/{tenant_id}/members",
                headers=headers["alice"],
                json={
                    "user_id": nonexistent_user_id,
                    "role": "member"
                }
            )

            assert nonexistent_user_response.status_code == 400, (
                nonexistent_user_response.text
            )

            print("SUCCESS: Nonexistent user rejected!")

            nonexistent_membership_response = client.delete(
                f"/tenants/{tenant_id}/members/{users['bob']['id']}",
                headers=headers["alice"]
            )

            assert nonexistent_membership_response.status_code == 404, (
                nonexistent_membership_response.text
            )

            print("SUCCESS: Nonexistent membership rejected!")

            # ==============================================
            # 6. INVALID MEMBERSHIP STATUS
            # ==============================================

            print("\n[6/6] Testing invalid membership status...")

            invalid_status_response = client.patch(
                f"/tenants/{tenant_id}/members/{users['bob']['id']}/status",
                headers=headers["alice"],
                json={"status": "deleted"}
            )

            assert invalid_status_response.status_code == 422, (
                invalid_status_response.text
            )

            print("SUCCESS: Invalid membership status rejected!")

        print("\n" + "=" * 60)
        print("ALL MEMBERSHIP VALIDATION TESTS PASSED!")
        print("=" * 60)

    finally:

        # ==============================================
        # CLEANUP TEMPORARY DATA
        # ==============================================

        print("\nCleaning temporary test data...")

        test_users = list(
            user_repository.collection.find({
                "email": {"$in": list(emails.values())}
            })
        )

        user_ids = [
            user["_id"] for user in test_users
        ]

        test_tenants = list(
            tenant_repository.collection.find({
                "created_by": {
                    "$in": [str(user_id) for user_id in user_ids]
                }
            })
        )

        tenant_ids = [
            tenant["_id"] for tenant in test_tenants
        ]

        if user_ids or tenant_ids:
            membership_repository.collection.delete_many({
                "$or": [
                    {"user_id": {"$in": user_ids}},
                    {"tenant_id": {"$in": tenant_ids}}
                ]
            })

        if tenant_ids:
            tenant_repository.collection.delete_many({
                "_id": {"$in": tenant_ids}
            })

        if user_ids:
            user_repository.collection.delete_many({
                "_id": {"$in": user_ids}
            })

        print("SUCCESS: Temporary users cleaned up!")
        print("SUCCESS: Temporary workspaces cleaned up!")
        print("SUCCESS: Temporary memberships cleaned up!")


if __name__ == "__main__":
    test_members_validation()
