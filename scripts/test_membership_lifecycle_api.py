
import uuid

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.repositories.user_repository import UserRepository
from backend.app.repositories.tenant_repository import TenantRepository
from backend.app.repositories.membership_repository import MembershipRepository


def test_membership_lifecycle_api():

    print("=" * 60)
    print("   PERSONARAG - MEMBERSHIP LIFECYCLE API TEST")
    print("=" * 60)

    unique_id = uuid.uuid4().hex[:12]
    password = "PersonaRAG-Test-2026"

    emails = {
        name: f"{name}_{unique_id}@example.com"
        for name in ["alice", "bob", "charlie", "david"]
    }

    user_repository = UserRepository()
    tenant_repository = TenantRepository()
    membership_repository = MembershipRepository()

    try:
        with TestClient(app) as client:

            # ==============================================
            # 1. REGISTER USERS
            # ==============================================

            print("\n[1/7] Registering users...")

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

            print("SUCCESS: Four users registered!")

            # ==============================================
            # 2. AUTHENTICATE USERS
            # ==============================================

            print("\n[2/7] Authenticating users...")

            headers = {}

            for name, email in emails.items():

                response = client.post(
                    "/auth/login",
                    json={
                        "email": email,
                        "password": password
                    }
                )

                assert response.status_code == 200, response.text

                headers[name] = {
                    "Authorization": (
                        f"Bearer {response.json()['access_token']}"
                    )
                }

            print("SUCCESS: All users authenticated!")

            # ==============================================
            # 3. CREATE WORKSPACE AND MEMBERS
            # ==============================================

            print("\n[3/7] Creating workspace and memberships...")

            workspace = client.post(
                "/tenants",
                headers=headers["alice"],
                json={
                    "name": f"Lifecycle Workspace {unique_id}"
                }
            )

            assert workspace.status_code == 201, workspace.text

            tenant_id = workspace.json()["id"]

            # Alice adds Bob as admin
            response = client.post(
                f"/tenants/{tenant_id}/members",
                headers=headers["alice"],
                json={
                    "user_id": users["bob"]["id"],
                    "role": "admin"
                }
            )

            assert response.status_code == 201, response.text

            # Alice adds Charlie as member
            response = client.post(
                f"/tenants/{tenant_id}/members",
                headers=headers["alice"],
                json={
                    "user_id": users["charlie"]["id"],
                    "role": "member"
                }
            )

            assert response.status_code == 201, response.text

            # Save Charlie's original membership date
            charlie_joined_at = response.json()["joined_at"]

            assert charlie_joined_at is not None

            print("SUCCESS: Charlie's original joined_at date recorded!")

            # Alice adds David as another admin
            response = client.post(
                f"/tenants/{tenant_id}/members",
                headers=headers["alice"],
                json={
                    "user_id": users["david"]["id"],
                    "role": "admin"
                }
            )

            assert response.status_code == 201, response.text

            print("SUCCESS: Workspace and memberships created!")

            # ==============================================
            # 4. OWNER SUSPENDS MEMBER
            # ==============================================

            print("\n[4/7] Testing member suspension...")

            suspend_response = client.patch(
                f"/tenants/{tenant_id}/members/{users['charlie']['id']}/status",
                headers=headers["alice"],
                json={"status": "suspended"}
            )

            assert suspend_response.status_code == 200, (
                suspend_response.text
            )

            assert suspend_response.json()["status"] == "suspended"

            # Verify joined_at remains unchanged after suspension
            assert (
                suspend_response.json()["joined_at"]
                == charlie_joined_at
            )

            print("SUCCESS: Owner suspended Charlie!")
            print("SUCCESS: joined_at preserved after suspension!")

            # ==============================================
            # 5. VERIFY SUSPENDED ACCESS
            # ==============================================

            print("\n[5/7] Testing suspended member access...")

            workspace_access = client.get(
                f"/tenants/{tenant_id}",
                headers=headers["charlie"]
            )

            assert workspace_access.status_code == 403

            members_access = client.get(
                f"/tenants/{tenant_id}/members",
                headers=headers["charlie"]
            )

            assert members_access.status_code == 403

            print("SUCCESS: Suspended member cannot access workspace!")
            print("SUCCESS: Suspended member cannot list members!")

            # ==============================================
            # 6. OWNER REACTIVATES MEMBER
            # ==============================================

            print("\n[6/7] Testing member reactivation...")

            reactivate_response = client.patch(
                f"/tenants/{tenant_id}/members/{users['charlie']['id']}/status",
                headers=headers["alice"],
                json={"status": "active"}
            )

            assert reactivate_response.status_code == 200, (
                reactivate_response.text
            )

            assert reactivate_response.json()["status"] == "active"

            # Verify joined_at remains unchanged after reactivation
            assert (
                reactivate_response.json()["joined_at"]
                == charlie_joined_at
            )

            print("SUCCESS: Owner reactivated Charlie!")
            print("SUCCESS: Original joined_at date preserved!")
            
            workspace_access = client.get(
                f"/tenants/{tenant_id}",
                headers=headers["charlie"]
            )

            assert workspace_access.status_code == 200

            print("SUCCESS: Charlie regained workspace access!")

            # ==============================================
            # 7. VERIFY RBAC RESTRICTIONS
            # ==============================================

            print("\n[7/7] Testing lifecycle RBAC restrictions...")

            # Admin cannot suspend another admin
            admin_suspend_admin = client.patch(
                f"/tenants/{tenant_id}/members/{users['david']['id']}/status",
                headers=headers["bob"],
                json={"status": "suspended"}
            )

            assert admin_suspend_admin.status_code == 403

            print("SUCCESS: Admin cannot suspend another admin!")

            # Regular member cannot suspend anyone
            member_suspend_admin = client.patch(
                f"/tenants/{tenant_id}/members/{users['bob']['id']}/status",
                headers=headers["charlie"],
                json={"status": "suspended"}
            )

            assert member_suspend_admin.status_code == 403

            print("SUCCESS: Member cannot modify membership status!")

            # Owner cannot suspend themselves
            owner_suspend_self = client.patch(
                f"/tenants/{tenant_id}/members/{users['alice']['id']}/status",
                headers=headers["alice"],
                json={"status": "suspended"}
            )

            assert owner_suspend_self.status_code == 403

            print("SUCCESS: Owner cannot suspend themselves!")

        print("\n" + "=" * 60)
        print("ALL MEMBERSHIP LIFECYCLE API TESTS PASSED!")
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
    test_membership_lifecycle_api()
