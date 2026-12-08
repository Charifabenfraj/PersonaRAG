
import uuid

from bson import ObjectId

from backend.app.models.user import UserRegister
from backend.app.models.tenant import TenantCreate
from backend.app.services.auth_service import AuthService
from backend.app.services.tenant_service import TenantService
from backend.app.services.membership_service import MembershipService


def main():
    print("=" * 65)
    print("       PERSONARAG - TENANT ISOLATION TEST")
    print("=" * 65)

    auth_service = AuthService()
    tenant_service = TenantService()
    membership_service = MembershipService()

    user_ids = []
    tenant_ids = []

    suffix = uuid.uuid4().hex[:8]

    try:
        # --------------------------------------------------
        # 1. CREATE TEST USERS
        # --------------------------------------------------
        print("\n[1/6] Creating test users...")

        users = {}

        for role_name in ["alice", "bob", "charlie"]:
            user = auth_service.register_user(
                UserRegister(
                    email=f"{role_name}_{suffix}@personarag-test.com",
                    password="TestPassword-2026!",
                    full_name=f"PersonaRAG {role_name.capitalize()}"
                )
            )

            users[role_name] = user
            user_ids.append(user.id)

        alice = users["alice"]
        bob = users["bob"]
        charlie = users["charlie"]

        print("SUCCESS: Alice, Bob and Charlie created!")

        # --------------------------------------------------
        # 2. CREATE TWO WORKSPACES
        # --------------------------------------------------
        print("\n[2/6] Creating two isolated workspaces...")

        tenant_a = tenant_service.create_tenant(
            TenantCreate(
                name=f"Isolation Workspace A {suffix}",
                description="Temporary tenant isolation test"
            ),
            alice.id
        )

        tenant_ids.append(tenant_a.id)

        tenant_b = tenant_service.create_tenant(
            TenantCreate(
                name=f"Isolation Workspace B {suffix}",
                description="Temporary tenant isolation test"
            ),
            bob.id
        )

        tenant_ids.append(tenant_b.id)

        print("SUCCESS: Workspace A and Workspace B created!")
        print("Alice owns Workspace A.")
        print("Bob owns Workspace B.")

        # --------------------------------------------------
        # 3. ADD CHARLIE TO BOTH WORKSPACES
        # --------------------------------------------------
        print("\n[3/6] Adding Charlie to both workspaces...")

        membership_service.add_member(
            actor_user_id=alice.id,
            user_id=charlie.id,
            tenant_id=tenant_a.id,
            role="member"
        )

        membership_service.add_member(
            actor_user_id=bob.id,
            user_id=charlie.id,
            tenant_id=tenant_b.id,
            role="member"
        )

        print("SUCCESS: Charlie is a member of both workspaces!")

        # --------------------------------------------------
        # 4. TEST NORMAL ACCESS
        # --------------------------------------------------
        print("\n[4/6] Testing authorized workspace access...")

        membership_service.verify_tenant_access(
            alice.id, tenant_a.id
        )
        print("SUCCESS: Alice can access Workspace A!")

        membership_service.verify_tenant_access(
            bob.id, tenant_b.id
        )
        print("SUCCESS: Bob can access Workspace B!")

        membership_service.verify_tenant_access(
            charlie.id, tenant_a.id
        )

        membership_service.verify_tenant_access(
            charlie.id, tenant_b.id
        )

        print("SUCCESS: Charlie can access both workspaces!")

        # --------------------------------------------------
        # 5. TEST TENANT ISOLATION AND ROLE RESTRICTIONS
        # --------------------------------------------------
        print("\n[5/6] Testing tenant isolation...")

        def expect_denied(label, callback):
            try:
                callback()
            except PermissionError:
                print(f"SUCCESS: {label} correctly denied!")
            else:
                raise AssertionError(
                    f"SECURITY FAILURE: {label} was unexpectedly allowed!"
                )

        # Alice must not access Workspace B.
        expect_denied(
            "Alice accessing Workspace B",
            lambda: membership_service.verify_tenant_access(
                alice.id, tenant_b.id
            )
        )

        # Bob must not access Workspace A.
        expect_denied(
            "Bob accessing Workspace A",
            lambda: membership_service.verify_tenant_access(
                bob.id, tenant_a.id
            )
        )

        # Charlie is a member, not an owner or admin.
        expect_denied(
            "Charlie requesting owner permissions",
            lambda: membership_service.verify_tenant_access(
                charlie.id,
                tenant_a.id,
                required_roles=["owner", "admin"]
            )
        )

        # Alice must retain owner access.
        membership_service.verify_tenant_access(
            alice.id,
            tenant_a.id,
            required_roles=["owner"]
        )

        print("SUCCESS: Owner role restriction correctly enforced!")

        # Test suspended membership.
        charlie_membership = (
            membership_service.membership_repository
            .get_by_user_and_tenant(charlie.id, tenant_a.id)
        )

        if charlie_membership is None:
            raise AssertionError("Charlie's membership was not found.")

        membership_service.membership_repository.update_membership(
            str(charlie_membership["_id"]),
            {"status": "suspended"}
        )

        expect_denied(
            "Charlie accessing Workspace A with suspended membership",
            lambda: membership_service.verify_tenant_access(
                charlie.id, tenant_a.id
            )
        )

        print("\nALL TENANT ISOLATION TESTS PASSED!")

    finally:
        # --------------------------------------------------
        # 6. CLEAN TEMPORARY DATA
        # --------------------------------------------------
        print("\n[6/6] Cleaning temporary test data...")

        for tenant_id in tenant_ids:
            membership_service.membership_repository.collection.delete_many(
                {"tenant_id": ObjectId(tenant_id)}
            )

            tenant_service.tenant_repository.delete_tenant(tenant_id)

        for user_id in user_ids:
            auth_service.user_repository.collection.delete_one(
                {"_id": ObjectId(user_id)}
            )

        print("SUCCESS: Temporary test data cleaned up!")


if __name__ == "__main__":
    main()
