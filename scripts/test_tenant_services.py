
from datetime import datetime, timezone
from uuid import uuid4

from backend.app.models.user import UserRegister
from backend.app.models.tenant import TenantCreate
from backend.app.services.auth_service import AuthService
from backend.app.services.tenant_service import TenantService
from backend.app.services.membership_service import MembershipService
from backend.app.repositories.membership_repository import MembershipRepository
from backend.app.repositories.tenant_repository import TenantRepository
from backend.app.repositories.user_repository import UserRepository


def main():
    print("=" * 55)
    print("       PERSONARAG - TENANT SERVICES TEST")
    print("=" * 55)

    auth_service = AuthService()
    tenant_service = TenantService()
    membership_service = MembershipService()

    user_repository = UserRepository()
    tenant_repository = TenantRepository()
    membership_repository = MembershipRepository()

    test_email = f"tenant-test-{uuid4().hex[:8]}@example.com"

    user_id = None
    tenant_id = None

    try:
        # 1. Create a temporary user
        print("\n[1/5] Creating temporary user...")

        user = auth_service.register_user(
            UserRegister(
                email=test_email,
                password="Tenant-Test-Password-2026",
                full_name="Tenant Test User"
            )
        )

        user_id = user.id
        print("SUCCESS: Temporary user created!")

        # 2. Create a workspace
        print("\n[2/5] Creating workspace...")

        tenant = tenant_service.create_tenant(
            TenantCreate(
                name="Test Workspace",
                description="Temporary workspace for testing"
            ),
            user_id=user_id
        )

        tenant_id = tenant.id
        print("SUCCESS: Workspace created!")
        print("Workspace:", tenant.name)
        print("Slug:", tenant.slug)

        # 3. Verify owner membership
        print("\n[3/5] Checking owner membership...")

        membership = membership_repository.get_by_user_and_tenant(
            user_id,
            tenant_id
        )

        assert membership is not None
        assert membership["role"] == "owner"
        assert membership["status"] == "active"

        print("SUCCESS: User is the workspace owner!")

        # 4. Check user's workspaces
        print("\n[4/5] Retrieving user workspaces...")

        workspaces = membership_service.get_user_workspaces(user_id)

        assert len(workspaces) == 1
        assert workspaces[0]["tenant_id"] == tenant_id
        assert workspaces[0]["role"] == "owner"

        print("SUCCESS: Workspace retrieved!")
        print("Number of workspaces:", len(workspaces))

        print("\nALL TENANT SERVICE TESTS PASSED!")

    finally:
        # 5. Clean up temporary data
        print("\n[5/5] Cleaning temporary test data...")

        if tenant_id:
            membership = membership_repository.get_by_user_and_tenant(
                user_id,
                tenant_id
            ) if user_id else None

            if membership:
                membership_repository.delete_membership(
                    str(membership["_id"])
                )

            tenant_repository.delete_tenant(tenant_id)

        if user_id:
            user_repository.collection.delete_one({
                "_id": __import__("bson").ObjectId(user_id)
            })

        print("Temporary test data cleaned up.")


if __name__ == "__main__":
    main()
