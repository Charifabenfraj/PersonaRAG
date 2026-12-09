
import uuid

from bson import ObjectId
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.repositories.user_repository import UserRepository
from backend.app.repositories.tenant_repository import TenantRepository
from backend.app.repositories.membership_repository import MembershipRepository


def test_inactive_access():

    print("=" * 60)
    print("   PERSONARAG - INACTIVE ACCESS TEST")
    print("=" * 60)

    unique_id = uuid.uuid4().hex[:12]
    password = "PersonaRAG-Test-2026"

    user_repository = UserRepository()
    tenant_repository = TenantRepository()
    membership_repository = MembershipRepository()

    emails = {
        name: f"{name}_{unique_id}@example.com"
        for name in ["alice", "bob"]
    }

    user_ids = []
    tenant_ids = []

    try:
        with TestClient(app) as client:

            # ==========================================
            # 1. REGISTER AND AUTHENTICATE USERS
            # ==========================================

            print("\n[1/5] Registering test users...")

            headers = {}
            users = {}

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
                user_ids.append(users[name]["id"])

                login = client.post(
                    "/auth/login",
                    json={
                        "email": email,
                        "password": password
                    }
                )

                assert login.status_code == 200, login.text

                headers[name] = {
                    "Authorization": (
                        f"Bearer {login.json()['access_token']}"
                    )
                }

            print("SUCCESS: Users registered and authenticated!")

            # ==========================================
            # 2. CREATE WORKSPACE
            # ==========================================

            print("\n[2/5] Creating test workspace...")

            response = client.post(
                "/tenants",
                headers=headers["alice"],
                json={
                    "name": f"Inactive Test {unique_id}"
                }
            )

            assert response.status_code == 201, response.text

            tenant_id = response.json()["id"]
            tenant_ids.append(tenant_id)

            print("SUCCESS: Workspace created!")

            # ==========================================
            # 3. TEST INACTIVE USER
            # ==========================================

            print("\n[3/5] Testing inactive user...")

            updated_user = user_repository.update_user(
                users["bob"]["id"],
                {"is_active": False}
            )

            assert updated_user is not None
            assert updated_user["is_active"] is False

            inactive_user_response = client.get(
                "/tenants",
                headers=headers["bob"]
            )

            assert inactive_user_response.status_code == 403, (
                inactive_user_response.text
            )

            print("SUCCESS: Inactive user access rejected!")

            # ==========================================
            # 4. TEST INACTIVE WORKSPACE
            # ==========================================

            print("\n[4/5] Testing inactive workspace...")

            updated_tenant = tenant_repository.update_tenant(
                tenant_id,
                {"is_active": False}
            )

            assert updated_tenant is not None
            assert updated_tenant["is_active"] is False

            inactive_tenant_response = client.get(
                f"/tenants/{tenant_id}",
                headers=headers["alice"]
            )

            assert inactive_tenant_response.status_code == 404, (
                inactive_tenant_response.text
            )

            print("SUCCESS: Inactive workspace access rejected!")

            # ==========================================
            # 5. TEST SUSPENDED MEMBERSHIP
            # ==========================================

            print("\n[5/5] Testing suspended membership...")

            # Reactivate workspace so membership access
            # can be tested independently.
            reactivated_tenant = tenant_repository.update_tenant(
                tenant_id,
                {"is_active": True}
            )

            assert reactivated_tenant is not None
            assert reactivated_tenant["is_active"] is True

            # Reactivate Bob for this independent test.
            reactivated_user = user_repository.update_user(
                users["bob"]["id"],
                {"is_active": True}
            )

            assert reactivated_user is not None
            assert reactivated_user["is_active"] is True

            # Add Bob as a member.
            add_member_response = client.post(
                f"/tenants/{tenant_id}/members",
                headers=headers["alice"],
                json={
                    "user_id": users["bob"]["id"],
                    "role": "member"
                }
            )

            assert add_member_response.status_code == 201, (
                add_member_response.text
            )

            # Retrieve Bob's membership.
            bob_membership = (
                membership_repository.get_by_user_and_tenant(
                    users["bob"]["id"],
                    tenant_id
                )
            )

            assert bob_membership is not None, (
                "Bob's membership was not found!"
            )

            # Suspend Bob's membership.
            updated_membership = (
                membership_repository.update_membership(
                    str(bob_membership["_id"]),
                    {"status": "suspended"}
                )
            )

            assert updated_membership is not None
            assert updated_membership["status"] == "suspended"

            print("SUCCESS: Bob's membership suspended!")

            # Verify that Bob cannot access the workspace.
            suspended_member_response = client.get(
                f"/tenants/{tenant_id}/members",
                headers=headers["bob"]
            )

            assert suspended_member_response.status_code == 403, (
                suspended_member_response.text
            )

            print("SUCCESS: Suspended membership access rejected!")

        print("\n" + "=" * 60)
        print("ALL INACTIVE ACCESS TESTS PASSED!")
        print("=" * 60)

    finally:

        # ==============================================
        # CLEANUP TEMPORARY DATA
        # ==============================================

        print("\nCleaning temporary test data...")

        user_object_ids = [
            ObjectId(uid) for uid in user_ids
        ]

        tenant_object_ids = [
            ObjectId(tid) for tid in tenant_ids
        ]

        if user_object_ids or tenant_object_ids:

            membership_repository.collection.delete_many({
                "$or": [
                    {"user_id": {"$in": user_object_ids}},
                    {"tenant_id": {"$in": tenant_object_ids}}
                ]
            })

        if tenant_object_ids:
            tenant_repository.collection.delete_many({
                "_id": {"$in": tenant_object_ids}
            })

        if user_object_ids:
            user_repository.collection.delete_many({
                "_id": {"$in": user_object_ids}
            })

        print("SUCCESS: Temporary users cleaned up!")
        print("SUCCESS: Temporary workspaces cleaned up!")
        print("SUCCESS: Temporary memberships cleaned up!")


if __name__ == "__main__":
    test_inactive_access()


