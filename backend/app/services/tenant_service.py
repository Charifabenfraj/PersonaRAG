
import re
from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from backend.app.repositories.tenant_repository import TenantRepository
from backend.app.repositories.membership_repository import MembershipRepository
from backend.app.models.tenant import TenantCreate, TenantPublic


class TenantService:

    def __init__(self):
        self.tenant_repository = TenantRepository()
        self.membership_repository = MembershipRepository()

    @staticmethod
    def generate_slug(name: str) -> str:
        slug = name.strip().lower()
        slug = re.sub(r"[^a-z0-9]+", "-", slug)
        slug = slug.strip("-")

        if not slug:
            raise ValueError("Invalid workspace name.")

        return slug

    def create_tenant(
        self,
        tenant_data: TenantCreate,
        user_id: str
    ) -> TenantPublic:

        if not user_id or len(user_id) != 24:
            raise ValueError("Invalid user ID.")

        now = datetime.now(timezone.utc)
        slug = self.generate_slug(tenant_data.name)

        tenant_document = {
            "name": tenant_data.name.strip(),
            "slug": slug,
            "description": tenant_data.description,
            "created_by": user_id,
            "is_active": True,
            "created_at": now,
            "updated_at": now
        }

        try:
            tenant = self.tenant_repository.create_tenant(
                tenant_document
            )

            self.membership_repository.create_membership({
                "user_id": __import__("bson").ObjectId(user_id),
                "tenant_id": tenant["_id"],
                "role": "owner",
                "status": "active",
                "joined_at": now,
                "created_at": now
            })

        except DuplicateKeyError:
            raise ValueError(
                "A workspace with this slug already exists."
            )

        if tenant is None:
            raise RuntimeError("Workspace creation failed.")

        return TenantPublic(
            id=str(tenant["_id"]),
            name=tenant["name"],
            slug=tenant["slug"],
            description=tenant.get("description"),
            created_by=tenant["created_by"],
            is_active=tenant["is_active"],
            created_at=tenant["created_at"],
            updated_at=tenant["updated_at"]
        )

    def get_tenant(self, tenant_id: str) -> TenantPublic | None:
        tenant = self.tenant_repository.get_by_id(tenant_id)

        if tenant is None:
            return None

        return TenantPublic(
            id=str(tenant["_id"]),
            name=tenant["name"],
            slug=tenant["slug"],
            description=tenant.get("description"),
            created_by=tenant["created_by"],
            is_active=tenant["is_active"],
            created_at=tenant["created_at"],
            updated_at=tenant["updated_at"]
        )
