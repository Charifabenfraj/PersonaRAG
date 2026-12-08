
from uuid import uuid4

from bson import ObjectId

from backend.app.models.user import UserRegister
from backend.app.models.tenant import TenantCreate

from backend.app.services.auth_service import AuthService
from backend.app.services.tenant_service import TenantService
from backend.app.services.membership_service import MembershipService

from backend.app.repositories.user_repository import UserRepository
from backend.app.repositories.tenant_repository import TenantRepository
from backend.app.repositories.membership_repository import MembershipRepository


def expect_permission_error(description, action):
    try:
        action()
    except PermissionError:
        print(f"SUCCESS: {description} correctly rejected!")
        return

    raise AssertionError(
        f"SECURITY FAILURE: {description} was allowed!"
    )


def main():
    print("=" * 60)
    print("     PERSONARAG - RBAC PERMISSION TEST")
    print("=" * 60)

    auth = AuthService()
    tenant_service = TenantService()
    membership_service = MembershipService()

    users = UserRepository()
    tenants = TenantRepository()
    memberships = MembershipRepository()

    created_user_ids = []
    tenant_id = None

    try:
        # 1. Create test users
        print("\n[1/6] Creating test users...")

        user_ids = {}

        for role in ["owner", "admin", "member", "outsider", "target"]:
            user = auth.register_user(
                UserRegister(
                    email=f"rbac-{role}-{uuid4().hex[:8]}@example.com",
                    password="RBAC-Test-Password-2026",
                    full_name=f"RBAC {role}"
                )
            )

            user_ids[role] = user.id
            created_user_ids.append(user.id)

        print("SUCCESS: Five test users created!")

        # 2. Create workspace
        print("\n[2/6] Creating workspace...")

        tenant = tenant_service.create_tenant(
            TenantCreate(
                name="RBAC Test Workspace",
                description="Temporary RBAC test"
            ),
            user_id=user_ids["owner"]
        )

        tenant_id = tenant.id

        print("SUCCESS: Workspace created!")
        print("Owner membership created automatically!")

        # 3. Owner adds admin and member
        print("\n[3/6] Testing owner permissions...")

        membership_service.add_member(
            actor_user_id=user_ids["owner"],
            user_id=user_ids["admin"],
            tenant_id=tenant_id,
            role="admin"
        )

        membership_service.add_member(
            actor_user_id=user_ids["owner"],
            user_id=user_ids["member"],
            tenant_id=tenant_id,
            role="member"
        )

        print("SUCCESS: Owner added admin and member!")

        # 4. Admin can add a regular member
        print("\n[4/6] Testing admin permissions...")

        membership_service.add_member(
            actor_user_id=user_ids["admin"],
            user_id=user_ids["target"],
            tenant_id=tenant_id,
            role="member"
        )

        print("SUCCESS: Admin added a member!")

        # 5. Verify forbidden actions
        print("\n[5/6] Testing forbidden actions...")

        expect_permission_error(
            "Admin assigning admin role",
            lambda: membership_service.add_member(
                actor_user_id=user_ids["admin"],
                user_id=user_ids["outsider"],
                tenant_id=tenant_id,
                role="admin"
            )
        )

        expect_permission_error(
            "Member adding another user",
            lambda: membership_service.add_member(
                actor_user_id=user_ids["member"],
                user_id=user_ids["outsider"],
                tenant_id=tenant_id,
                role="member"
            )
        )

        expect_permission_error(
            "Outsider adding another user",
            lambda: membership_service.add_member(
                actor_user_id=user_ids["outsider"],
                user_id=user_ids["outsider"],
                tenant_id=tenant_id,
                role="member"
            )
        )

        print("\nALL RBAC TESTS PASSED!")

    finally:
        # 6. Clean up temporary data
        print("\n[6/6] Cleaning temporary data...")

        if tenant_id:
            for membership in memberships.get_tenant_members(tenant_id):
                memberships.delete_membership(str(membership["_id"]))

            tenants.delete_tenant(tenant_id)

        for user_id in created_user_ids:
            users.collection.delete_one({
                "_id": ObjectId(user_id)
            })

        print("SUCCESS: Temporary test data cleaned up!")


if __name__ == "__main__":
    main()
