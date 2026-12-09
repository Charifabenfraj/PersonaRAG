
from datetime import datetime, timezone

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from backend.app.repositories.membership_repository import MembershipRepository
from backend.app.repositories.tenant_repository import TenantRepository
from backend.app.repositories.user_repository import UserRepository
from backend.app.models.membership import MembershipPublic


class MembershipService:

    def __init__(self):
        self.membership_repository = MembershipRepository()
        self.tenant_repository = TenantRepository()
        self.user_repository = UserRepository()

    # ======================================================
    # 1. VERIFY TENANT ACCESS
    # ======================================================

    def verify_tenant_access(
        self,
        user_id: str,
        tenant_id: str,
        required_roles: list[str] | None = None
    ) -> dict:
        """
        Verify that a user has active access to a workspace.

        Optionally enforce specific workspace roles.
        """

        # 1. Verify that the workspace exists and is active
        tenant = self.tenant_repository.get_by_id(tenant_id)

        if tenant is None or not tenant.get("is_active", False):
            raise ValueError(
                "Workspace does not exist or is inactive."
            )

        # 2. Find the user's membership
        membership = (
            self.membership_repository.get_by_user_and_tenant(
                user_id,
                tenant_id
            )
        )

        # 3. Verify active membership
        if (
            membership is None
            or membership.get("status") != "active"
        ):
            raise PermissionError(
                "You do not have active access to this workspace."
            )

        # 4. Verify required roles if specified
        if (
            required_roles is not None
            and membership.get("role") not in required_roles
        ):
            raise PermissionError(
                "You do not have the required workspace permissions."
            )

        return membership

    # ======================================================
    # 2. ADD MEMBER
    # ======================================================

    def add_member(
        self,
        actor_user_id: str,
        user_id: str,
        tenant_id: str,
        role: str = "member"
    ) -> MembershipPublic:

        # 1. Validate the requested role
        if role not in ["admin", "member"]:
            raise ValueError("Invalid role assignment.")

        # 2. Verify the workspace
        tenant = self.tenant_repository.get_by_id(tenant_id)

        if tenant is None or not tenant.get("is_active", False):
            raise ValueError("Workspace does not exist or is inactive.")

        # 3. Verify the actor's membership
        actor_membership = (
            self.membership_repository.get_by_user_and_tenant(
                actor_user_id,
                tenant_id
            )
        )

        if (
            actor_membership is None
            or actor_membership.get("status") != "active"
        ):
            raise PermissionError(
                "You are not an active member of this workspace."
            )

        actor_role = actor_membership["role"]

        # 4. Verify role-based permissions
        if actor_role not in ["owner", "admin"]:
            raise PermissionError(
                "You do not have permission to add members."
            )

        if actor_role == "admin" and role != "member":
            raise PermissionError(
                "Admins can only add members."
            )

        # 5. Verify the target user
        user = self.user_repository.get_by_id(user_id)

        if user is None or not user.get("is_active", False):
            raise ValueError("User does not exist or is inactive.")

        # 6. Prevent duplicate memberships
        existing = (
            self.membership_repository.get_by_user_and_tenant(
                user_id,
                tenant_id
            )
        )

        if existing is not None:
            raise ValueError(
                "User is already a member of this workspace."
            )

        # 7. Create membership
        now = datetime.now(timezone.utc)

        membership_data = {
            "user_id": ObjectId(user_id),
            "tenant_id": ObjectId(tenant_id),
            "role": role,
            "status": "active",
            "joined_at": now,
            "created_at": now
        }

        try:
            membership = (
                self.membership_repository.create_membership(
                    membership_data
                )
            )
        except DuplicateKeyError:
            raise ValueError("Membership already exists.")

        if membership is None:
            raise RuntimeError("Membership creation failed.")

        return MembershipPublic(
            id=str(membership["_id"]),
            user_id=str(membership["user_id"]),
            tenant_id=str(membership["tenant_id"]),
            role=membership["role"],
            status=membership["status"],
            joined_at=membership.get("joined_at"),
            created_at=membership["created_at"]
        )




    # ======================================================
    # 3. GET TENANT MEMBERS
    # ======================================================

    def get_tenant_members(
        self,
        actor_user_id: str,
        tenant_id: str
    ) -> list[MembershipPublic]:
        """
        Return workspace members to an active workspace member.
        """

        # Verify that the actor has active access
        self.verify_tenant_access(
            user_id=actor_user_id,
            tenant_id=tenant_id
        )

        memberships = self.membership_repository.get_tenant_members(
            tenant_id
        )

        results = []

        for membership in memberships:
            results.append(
                MembershipPublic(
                    id=str(membership["_id"]),
                    user_id=str(membership["user_id"]),
                    tenant_id=str(membership["tenant_id"]),
                    role=membership["role"],
                    status=membership["status"],
                    joined_at=membership.get("joined_at"),
                    created_at=membership["created_at"]
                )
            )

        return results

  


    # ======================================================
    # 4. REMOVE MEMBER
    # ======================================================

    def remove_member(
        self,
        actor_user_id: str,
        user_id: str,
        tenant_id: str
    ) -> bool:
        """
        Remove a member from a workspace with RBAC checks.
        """

        # 1. Verify workspace
        tenant = self.tenant_repository.get_by_id(tenant_id)

        if tenant is None or not tenant.get("is_active", False):
            raise ValueError("Workspace does not exist or is inactive.")

        # 2. Verify actor membership
        actor_membership = (
            self.membership_repository.get_by_user_and_tenant(
                actor_user_id,
                tenant_id
            )
        )

        if (
            actor_membership is None
            or actor_membership.get("status") != "active"
        ):
            raise PermissionError(
                "You do not have active access to this workspace."
            )

        actor_role = actor_membership["role"]

        # 3. Only owners and admins can remove members
        if actor_role not in ["owner", "admin"]:
            raise PermissionError(
                "You do not have permission to remove members."
            )

        # 4. Find target membership
        target_membership = (
            self.membership_repository.get_by_user_and_tenant(
                user_id,
                tenant_id
            )
        )

        if target_membership is None:
            raise ValueError("Target user is not a workspace member.")

        target_role = target_membership["role"]

        # 5. Protect owner and role hierarchy
        if target_role == "owner":
            raise PermissionError("The workspace owner cannot be removed.")

        if actor_role == "admin" and target_role != "member":
            raise PermissionError(
                "Admins can only remove regular members."
            )

        # 6. Delete membership
        deleted = self.membership_repository.delete_membership(
            str(target_membership["_id"])
        )

        if not deleted:
            raise RuntimeError("Membership deletion failed.")

        return True


    # ======================================================
    # 5. UPDATE MEMBERSHIP STATUS
    # ======================================================

    def update_membership_status(
        self,
        actor_user_id: str,
        user_id: str,
        tenant_id: str,
        new_status: str
    ) -> MembershipPublic:
        """
        Suspend or reactivate a workspace membership.
        """

        # 1. Validate requested status
        if new_status not in ["active", "suspended"]:
            raise ValueError("Invalid membership status.")

        # 2. Verify workspace
        tenant = self.tenant_repository.get_by_id(tenant_id)

        if tenant is None or not tenant.get("is_active", False):
            raise ValueError("Workspace does not exist or is inactive.")

        # 3. Verify actor membership
        actor_membership = (
            self.membership_repository.get_by_user_and_tenant(
                actor_user_id,
                tenant_id
            )
        )

        if (
            actor_membership is None
            or actor_membership.get("status") != "active"
        ):
            raise PermissionError(
                "You do not have active access to this workspace."
            )

        actor_role = actor_membership["role"]

        # 4. Verify actor permissions
        if actor_role not in ["owner", "admin"]:
            raise PermissionError(
                "You do not have permission to modify membership status."
            )

        # 5. Find target membership
        target_membership = (
            self.membership_repository.get_by_user_and_tenant(
                user_id,
                tenant_id
            )
        )

        if target_membership is None:
            raise ValueError("Target user is not a workspace member.")

        target_role = target_membership["role"]

        # 6. Protect owner and role hierarchy
        if target_role == "owner":
            raise PermissionError(
                "The workspace owner cannot be suspended."
            )

        if actor_user_id == user_id:
            raise PermissionError(
                "You cannot modify your own membership status."
            )

        if actor_role == "admin" and target_role != "member":
            raise PermissionError(
                "Admins can only modify regular members."
            )

        # 7. Update membership
        updated_membership = (
            self.membership_repository.update_membership(
                str(target_membership["_id"]),
                {
                    "status": new_status,
                  
                }
            )
        )

        if updated_membership is None:
            raise RuntimeError("Membership status update failed.")

        return MembershipPublic(
            id=str(updated_membership["_id"]),
            user_id=str(updated_membership["user_id"]),
            tenant_id=str(updated_membership["tenant_id"]),
            role=updated_membership["role"],
            status=updated_membership["status"],
            joined_at=updated_membership.get("joined_at"),
            created_at=updated_membership["created_at"]
        )


    # ======================================================
    # 3. GET USER WORKSPACES
    # ======================================================

    def get_user_workspaces(self, user_id: str):

        memberships = self.membership_repository.get_user_memberships(
            user_id
        )

        results = []

        for membership in memberships:

            if membership.get("status") != "active":
                continue

            tenant = self.tenant_repository.get_by_id(
                str(membership["tenant_id"])
            )

            if tenant is None or not tenant.get("is_active", False):
                continue

            results.append({
                "tenant_id": str(tenant["_id"]),
                "tenant_name": tenant["name"],
                "slug": tenant["slug"],
                "role": membership["role"]
            })

        return results
