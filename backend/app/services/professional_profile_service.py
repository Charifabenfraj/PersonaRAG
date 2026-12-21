from pymongo.errors import DuplicateKeyError

from backend.app.models.professional_profile import (
    ProfessionalProfileCreate,
    ProfessionalProfileUpdate,
)
from backend.app.repositories.professional_profile_repository import (
    ProfessionalProfileRepository,
)


class ProfessionalProfileService:
    """Business logic for tenant-scoped professional profiles."""

    def __init__(self, repository=None):
        self.repository = (
            repository or ProfessionalProfileRepository()
        )

    def create_profile(
        self,
        user_id: str,
        tenant_id: str,
        profile_data: dict,
    ):
        """Validate and create a professional profile."""

        validated_data = ProfessionalProfileCreate.model_validate(
            profile_data
        )

        try:
            return self.repository.create_profile(
                user_id=user_id,
                tenant_id=tenant_id,
                profile_data=validated_data.model_dump(),
            )
        except DuplicateKeyError as exc:
            raise ValueError(
                "A professional profile already exists "
                "for this user in this workspace."
            ) from exc

    def get_profile(self, user_id: str, tenant_id: str):
        """Retrieve the user's profile in a tenant."""

        return self.repository.get_profile(
            user_id=user_id,
            tenant_id=tenant_id,
        )

    def update_profile(
        self,
        user_id: str,
        tenant_id: str,
        update_data: dict,
    ):
        """Validate and update an existing professional profile."""

        existing_profile = self.get_profile(user_id, tenant_id)

        if existing_profile is None:
            return None

        validated_data = ProfessionalProfileUpdate.model_validate(
            update_data
        )

        safe_updates = validated_data.model_dump(
            exclude_unset=True
        )

        if not safe_updates:
            return existing_profile

        return self.repository.update_profile(
            user_id=user_id,
            tenant_id=tenant_id,
            update_data=safe_updates,
        )
