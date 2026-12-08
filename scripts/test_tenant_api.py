
import uuid

from bson import ObjectId
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.repositories.user_repository import UserRepository
from backend.app.repositories.tenant_repository import TenantRepository
from backend.app.repositories.membership_repository import MembershipRepository


def test_tenant_api():

    print("=" * 60)
    print("       PERSONARAG - MULTI-TENANT API TEST")
    print("=" * 60)

    unique_id = uuid.uuid4().hex[:12]

    alice_email = f"alice_{unique_id}@example.com"
    bob_email = f"bob_{unique_id}@example.com"

    password = "PersonaRAG-Test-2026"

    user_repository = UserRepository()
    tenant_repository = TenantRepository()
    membership_repository = MembershipRepository()

    try:
        with TestClient(app) as client:

            # ==============================================
            # 1. REGISTER ALICE AND BOB
            # ==============================================

            print("\n[1/6] Registering Alice and Bob...")

            alice_response = client.post(
                "/auth/register",
                json={
                    "email": alice_email,
                    "password": password,
                    "full_name": "Alice Test"
                }
            )

            bob_response = client.post(
                "/auth/register",
                json={
                    "email": bob_email,
                    "password": password,
                    "full_name": "Bob Test"
                }
            )

            assert alice_response.status_code == 201
            assert bob_response.status_code == 201

            print("SUCCESS: Alice registered!")
            print("SUCCESS: Bob registered!")

            # ==============================================
            # 2. LOGIN BOTH USERS
            # ==============================================

            print("\n[2/6] Authenticating Alice and Bob...")

            alice_login = client.post(
                "/auth/login",
                json={
                    "email": alice_email,
                    "password": password
                }
            )

            bob_login = client.post(
                "/auth/login",
                json={
                    "email": bob_email,
                    "password": password
                }
            )

            assert alice_login.status_code == 200
            assert bob_login.status_code == 200

            alice_token = alice_login.json()["access_token"]
            bob_token = bob_login.json()["access_token"]

            alice_headers = {
                "Authorization": f"Bearer {alice_token}"
            }

            bob_headers = {
                "Authorization": f"Bearer {bob_token}"
            }

            print("SUCCESS: Alice authenticated!")
            print("SUCCESS: Bob authenticated!")

            # ==============================================
            # 3. CREATE TWO WORKSPACES
            # ==============================================

            print("\n[3/6] Creating isolated workspaces...")

            alice_workspace = client.post(
                "/tenants",
                headers=alice_headers,
                json={
                    "name": f"Alice Workspace {unique_id}",
                    "description": "Alice private workspace"
                }
            )

            bob_workspace = client.post(
                "/tenants",
                headers=bob_headers,
                json={
                    "name": f"Bob Workspace {unique_id}",
                    "description": "Bob private workspace"
                }
            )

            assert alice_workspace.status_code == 201, (
                f"Alice workspace failed: {alice_workspace.text}"
            )

            assert bob_workspace.status_code == 201, (
                f"Bob workspace failed: {bob_workspace.text}"
            )

            alice_tenant_id = alice_workspace.json()["id"]
            bob_tenant_id = bob_workspace.json()["id"]

            assert alice_tenant_id != bob_tenant_id

            print("SUCCESS: Alice created her workspace!")
            print("SUCCESS: Bob created his workspace!")

            # ==============================================
            # 4. VERIFY AUTHORIZED ACCESS
            # ==============================================

            print("\n[4/6] Testing authorized workspace access...")

            alice_access = client.get(
                f"/tenants/{alice_tenant_id}",
                headers=alice_headers
            )

            bob_access = client.get(
                f"/tenants/{bob_tenant_id}",
                headers=bob_headers
            )

            assert alice_access.status_code == 200
            assert bob_access.status_code == 200

            assert alice_access.json()["id"] == alice_tenant_id
            assert bob_access.json()["id"] == bob_tenant_id

            print("SUCCESS: Alice can access her workspace!")
            print("SUCCESS: Bob can access his workspace!")

            # ==============================================
            # 5. VERIFY TENANT ISOLATION
            # ==============================================

            print("\n[5/6] Testing cross-tenant isolation...")

            bob_access_alice = client.get(
                f"/tenants/{alice_tenant_id}",
                headers=bob_headers
            )

            alice_access_bob = client.get(
                f"/tenants/{bob_tenant_id}",
                headers=alice_headers
            )

            assert bob_access_alice.status_code == 403, (
                f"Expected 403, got {bob_access_alice.status_code}"
            )

            assert alice_access_bob.status_code == 403, (
                f"Expected 403, got {alice_access_bob.status_code}"
            )

            print("SUCCESS: Bob cannot access Alice's workspace!")
            print("SUCCESS: Alice cannot access Bob's workspace!")

            # ==============================================
            # 6. VERIFY WORKSPACE LISTS
            # ==============================================

            print("\n[6/6] Testing workspace listing...")

            alice_list = client.get(
                "/tenants",
                headers=alice_headers
            )

            bob_list = client.get(
                "/tenants",
                headers=bob_headers
            )

            assert alice_list.status_code == 200
            assert bob_list.status_code == 200

            alice_ids = {
                workspace["tenant_id"]
                for workspace in alice_list.json()
            }

            bob_ids = {
                workspace["tenant_id"]
                for workspace in bob_list.json()
            }

            assert alice_tenant_id in alice_ids
            assert bob_tenant_id not in alice_ids

            assert bob_tenant_id in bob_ids
            assert alice_tenant_id not in bob_ids

            print("SUCCESS: Alice sees only her workspace!")
            print("SUCCESS: Bob sees only his workspace!")

        print("\n" + "=" * 60)
        print("ALL MULTI-TENANT API TESTS PASSED!")
        print("=" * 60)

    finally:

        # ==============================================
        # CLEANUP TEMPORARY DATA
        # ==============================================

        print("\nCleaning temporary test data...")

        test_users = list(
            user_repository.collection.find({
                "email": {
                    "$in": [alice_email, bob_email]
                }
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
    test_tenant_api()
