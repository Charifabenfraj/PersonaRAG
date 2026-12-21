from backend.app.models.conversation import (
    ConversationCreate,
    ConversationMessage,
)
from backend.app.repositories.conversation_repository import (
    ConversationRepository,
)


class ConversationService:

    def __init__(self, repository=None):
        self.repository = repository or ConversationRepository()

    def create_conversation(self, user_id, tenant_id, conversation_data):
        validated = ConversationCreate.model_validate(conversation_data)

        return self.repository.create_conversation(
            user_id=user_id,
            tenant_id=tenant_id,
            title=validated.title,
        )

    def get_conversation(self, conversation_id, user_id, tenant_id):
        return self.repository.get_conversation(
            conversation_id=conversation_id,
            user_id=user_id,
            tenant_id=tenant_id,
        )

    def list_conversations(self, user_id, tenant_id, limit=50):
        if not 1 <= limit <= 100:
            raise ValueError("Limit must be between 1 and 100.")

        return self.repository.list_conversations(
            user_id=user_id,
            tenant_id=tenant_id,
            limit=limit,
        )

    def add_message(
        self,
        conversation_id,
        user_id,
        tenant_id,
        message_data,
    ):
        message = ConversationMessage.model_validate(message_data)

        return self.repository.add_message(
            conversation_id=conversation_id,
            user_id=user_id,
            tenant_id=tenant_id,
            message=message.model_dump(mode="python"),
        )

    def delete_conversation(self, conversation_id, user_id, tenant_id):
        return self.repository.delete_conversation(
            conversation_id=conversation_id,
            user_id=user_id,
            tenant_id=tenant_id,
        )
