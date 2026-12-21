from datetime import datetime, timezone

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING

from backend.app.core.database import get_database


class ConversationRepository:

    def __init__(self):
        self.collection = get_database()["conversations"]
        self.ensure_indexes()

    def ensure_indexes(self):
        self.collection.create_index(
            [
                ("user_id", ASCENDING),
                ("tenant_id", ASCENDING),
                ("updated_at", DESCENDING),
            ],
            name="user_tenant_conversations",
        )

    @staticmethod
    def _serialize(conversation):
        if conversation is None:
            return None

        conversation = conversation.copy()
        conversation["id"] = str(conversation.pop("_id"))
        return conversation

    def create_conversation(self, user_id, tenant_id, title):
        now = datetime.now(timezone.utc)

        document = {
            "user_id": user_id,
            "tenant_id": tenant_id,
            "title": title,
            "messages": [],
            "created_at": now,
            "updated_at": now,
        }

        result = self.collection.insert_one(document)

        conversation = self.collection.find_one({
            "_id": result.inserted_id,
            "user_id": user_id,
            "tenant_id": tenant_id,
        })

        return self._serialize(conversation)

    def get_conversation(self, conversation_id, user_id, tenant_id):
        if not ObjectId.is_valid(conversation_id):
            return None

        conversation = self.collection.find_one({
            "_id": ObjectId(conversation_id),
            "user_id": user_id,
            "tenant_id": tenant_id,
        })

        return self._serialize(conversation)

    def list_conversations(self, user_id, tenant_id, limit=50):
        conversations = self.collection.find({
            "user_id": user_id,
            "tenant_id": tenant_id,
        }).sort("updated_at", DESCENDING).limit(limit)

        return [
            self._serialize(conversation)
            for conversation in conversations
        ]

    def add_message(
        self,
        conversation_id,
        user_id,
        tenant_id,
        message,
    ):
        if not ObjectId.is_valid(conversation_id):
            return None

        now = datetime.now(timezone.utc)

        self.collection.update_one(
            {
                "_id": ObjectId(conversation_id),
                "user_id": user_id,
                "tenant_id": tenant_id,
            },
            {
                "$push": {"messages": message},
                "$set": {"updated_at": now},
            },
        )

        return self.get_conversation(
            conversation_id,
            user_id,
            tenant_id,
        )

    def delete_conversation(self, conversation_id, user_id, tenant_id):
        if not ObjectId.is_valid(conversation_id):
            return False

        result = self.collection.delete_one({
            "_id": ObjectId(conversation_id),
            "user_id": user_id,
            "tenant_id": tenant_id,
        })

        return result.deleted_count == 1
