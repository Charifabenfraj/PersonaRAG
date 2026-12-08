
import uuid

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.repositories.user_repository import UserRepository
from backend.app.repositories.tenant_repository import TenantRepository
from backend.app.repositories.membership_repository import MembershipRepository


def test_members_api():

    print("=" * 60)
    print("       PERSONARAG - MEMBERSHIP API RBAC TEST")
    print("=" * 60)

    unique_id = uuid.uuid4().hex[:12]
    password = "PersonaRAG-Test-2026"

    emails = {
        name: f"{name}_{unique_id}@example.com"
        for name in ["alice", "bob", "charlie", "david", "eve"]
    }

    user_repository = UserRepository()
    tenant_repository = TenantRepository()
    membership_repository = MembershipRepository()

    try:
        with TestClient(app) as client:

            # ==============================================
            # 1. REGISTER USERS
            # ==============================================

            print("\n[1/8] Registering test users...")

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

                assert response.status_code == 201, (
                    f"{name} registration failed: {response.text}"
                )

                users[name] = response.json()

            print("SUCCESS: Five users registered!")

            # ==============================================
            # 2. AUTHENTICATE USERS
            # ==============================================

            print("\n[2/8] Authenticating users...")

            headers = {}

            for name, email in emails.items():
                response = client.post(
                    "/auth/login",
                    json={
                        "email": email,
                        "password": password
                    }
                )

                assert response.status_code == 200

                token = response.json()["access_token"]

                headers[name] = {
                    "Authorization": f"Bearer {token}"
                }

            print("SUCCESS: All users authenticated!")

            # ==============================================
            # 3. CREATE WORKSPACE
            # ==============================================

            print("\n[3/8] Creating Alice's workspace...")

            workspace_response = client.post(
                "/tenants",
                headers=headers["alice"],
                json={
                    "name": f"RBAC Workspace {unique_id}",
                    "description": "Membership API test workspace"
                }
            )

            assert workspace_response.status_code == 201, (
                workspace_response.text
            )

            tenant_id = workspace_response.json()["id"]

            print("SUCCESS: Alice is the workspace owner!")

            # ==============================================
            # 4. OWNER ADDS ADMIN AND MEMBER
            # ==============================================

            print("\n[4/8] Testing owner permissions...")

            add_admin = client.post(
                f"/tenants/{tenant_id}/members",
                headers=headers["alice"],
                json={
                    "user_id": users["bob"]["id"],
                    "role": "admin"
                }
            )

            assert add_admin.status_code == 201, add_admin.text
            assert add_admin.json()["role"] == "admin"

            print("SUCCESS: Owner added an admin!")

            add_member = client.post(
                f"/tenants/{tenant_id}/members",
                headers=headers["alice"],
                json={
                    "user_id": users["charlie"]["id"],
                    "role": "member"
                }
            )

            assert add_member.status_code == 201, add_member.text
            assert add_member.json()["role"] == "member"

            print("SUCCESS: Owner added a regular member!")

            # ==============================================
            # 5. ADMIN ADDS MEMBER
            # ==============================================

            print("\n[5/8] Testing admin permissions...")

            admin_add_member = client.post(
                f"/tenants/{tenant_id}/members",
                headers=headers["bob"],
                json={
                    "user_id": users["eve"]["id"],
                    "role": "member"
                }
            )

            assert admin_add_member.status_code == 201, (
                admin_add_member.text
            )

            print("SUCCESS: Admin added a regular member!")

            # Admin cannot create another admin
            admin_add_admin = client.post(
                f"/tenants/{tenant_id}/members",
                headers=headers["bob"],
                json={
                    "user_id": users["david"]["id"],
                    "role": "admin"
                }
            )

            assert admin_add_admin.status_code == 403

            print("SUCCESS: Admin cannot add another admin!")

            # ==============================================
            # 6. MEMBER AND OUTSIDER PERMISSIONS
            # ==============================================

            print("\n[6/8] Testing member and outsider restrictions...")

            member_add = client.post(
                f"/tenants/{tenant_id}/members",
                headers=headers["charlie"],
                json={
                    "user_id": users["david"]["id"],
                    "role": "member"
                }
            )

            assert member_add.status_code == 403

            print("SUCCESS: Regular member cannot add users!")

            outsider_list = client.get(
                f"/tenants/{tenant_id}/members",
                headers=headers["david"]
            )

            assert outsider_list.status_code == 403

            print("SUCCESS: Outsider cannot list workspace members!")

            # ==============================================
            # 7. LIST MEMBERS
            # ==============================================

            print("\n[7/8] Testing member listing...")

            members_response = client.get(
                f"/tenants/{tenant_id}/members",
                headers=headers["alice"]
            )

            assert members_response.status_code == 200, (
                members_response.text
            )

            members = members_response.json()

            assert len(members) == 4

            roles = {
                member["user_id"]: member["role"]
                for member in members
            }

            assert roles[users["alice"]["id"]] == "owner"
            assert roles[users["bob"]["id"]] == "admin"
            assert roles[users["charlie"]["id"]] == "member"
            assert roles[users["eve"]["id"]] == "member"

            print("SUCCESS: Owner can list all workspace members!")
            print("SUCCESS: Membership roles are correct!")

            # ==============================================
            # 8. REMOVE MEMBERS
            # ==============================================

            print("\n[8/8] Testing member removal permissions...")

            # Admin cannot remove another admin
            admin_remove_admin = client.delete(
                f"/tenants/{tenant_id}/members/{users['bob']['id']}",
                headers=headers["bob"]
            )

            assert admin_remove_admin.status_code == 403

            print("SUCCESS: Admin cannot remove another admin!")

            # Admin cannot remove owner
            admin_remove_owner = client.delete(
                f"/tenants/{tenant_id}/members/{users['alice']['id']}",
                headers=headers["bob"]
            )

            assert admin_remove_owner.status_code == 403

            print("SUCCESS: Admin cannot remove the owner!")

            # Owner cannot remove themselves
            owner_remove_self = client.delete(
                f"/tenants/{tenant_id}/members/{users['alice']['id']}",
                headers=headers["alice"]
            )

            assert owner_remove_self.status_code == 403

            print("SUCCESS: Owner cannot remove themselves!")

            # Admin can remove regular member
            admin_remove_member = client.delete(
                f"/tenants/{tenant_id}/members/{users['charlie']['id']}",
                headers=headers["bob"]
            )

            assert admin_remove_member.status_code == 204

            print("SUCCESS: Admin removed a regular member!")

            # Owner can remove another regular member
            owner_remove_member = client.delete(
                f"/tenants/{tenant_id}/members/{users['eve']['id']}",
                headers=headers["alice"]
            )

            assert owner_remove_member.status_code == 204

            print("SUCCESS: Owner removed a regular member!")

            # Verify removal
            final_members = client.get(
                f"/tenants/{tenant_id}/members",
                headers=headers["alice"]
            )

            assert final_members.status_code == 200
            assert len(final_members.json()) == 2

            remaining_ids = {
                member["user_id"]
                for member in final_members.json()
            }

            assert users["alice"]["id"] in remaining_ids
            assert users["bob"]["id"] in remaining_ids

            print("SUCCESS: Removed memberships are no longer listed!")

        print("\n" + "=" * 60)
        print("ALL MEMBERSHIP API RBAC TESTS PASSED!")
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
    test_members_api()
