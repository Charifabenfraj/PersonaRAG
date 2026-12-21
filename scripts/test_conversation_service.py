from datetime import datetime, timezone

from backend.app.services.conversation_service import ConversationService


class FakeConversationRepository:

    def __init__(self):
        self.conversations = {}
        self.counter = 0

    def create_conversation(self, user_id, tenant_id, title):
        self.counter += 1
        conversation = {
            "id": str(self.counter),
            "user_id": user_id,
            "tenant_id": tenant_id,
            "title": title,
            "messages": [],
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
        }
        self.conversations[str(self.counter)] = conversation
        return conversation

    def get_conversation(self, conversation_id, user_id, tenant_id):
        conversation = self.conversations.get(conversation_id)
        if (
            conversation is None
            or conversation["user_id"] != user_id
            or conversation["tenant_id"] != tenant_id
        ):
            return None
        return conversation

    def list_conversations(self, user_id, tenant_id, limit=50):
        results = [
            c for c in self.conversations.values()
            if c["user_id"] == user_id
            and c["tenant_id"] == tenant_id
        ]
        return results[:limit]

    def add_message(self, conversation_id, user_id, tenant_id, message):
        conversation = self.get_conversation(
            conversation_id, user_id, tenant_id
        )
        if conversation is None:
            return None
        conversation["messages"].append(message)
        return conversation

    def delete_conversation(self, conversation_id, user_id, tenant_id):
        conversation = self.get_conversation(
            conversation_id, user_id, tenant_id
        )
        if conversation is None:
            return False
        del self.conversations[conversation_id]
        return True


def run_test(name, callback):
    try:
        callback()
        print(f"[PASS] {name}")
    except Exception as error:
        print(f"[FAIL] {name}: {error}")
        raise


def test_create_conversation():
    repository = FakeConversationRepository()
    service = ConversationService(repository)
    result = service.create_conversation(
        "user-1", "tenant-1", {"title": "My conversation"}
    )
    assert result["title"] == "My conversation"
    assert result["messages"] == []


def test_get_conversation():
    repository = FakeConversationRepository()
    service = ConversationService(repository)
    created = service.create_conversation(
        "user-1", "tenant-1", {"title": "Test"}
    )
    result = service.get_conversation(
        created["id"], "user-1", "tenant-1"
    )
    assert result is not None


def test_add_message():
    repository = FakeConversationRepository()
    service = ConversationService(repository)
    created = service.create_conversation(
        "user-1", "tenant-1", {"title": "Test"}
    )
    result = service.add_message(
        created["id"],
        "user-1",
        "tenant-1",
        {"role": "user", "content": "Hello PersonaRAG"},
    )
    assert len(result["messages"]) == 1
    assert result["messages"][0]["content"] == "Hello PersonaRAG"


def test_list_conversations():
    repository = FakeConversationRepository()
    service = ConversationService(repository)
    service.create_conversation("user-1", "tenant-1", {"title": "A"})
    service.create_conversation("user-1", "tenant-1", {"title": "B"})
    service.create_conversation("user-2", "tenant-1", {"title": "C"})
    result = service.list_conversations("user-1", "tenant-1")
    assert len(result) == 2


def test_delete_conversation():
    repository = FakeConversationRepository()
    service = ConversationService(repository)
    created = service.create_conversation(
        "user-1", "tenant-1", {"title": "Test"}
    )
    assert service.delete_conversation(
        created["id"], "user-1", "tenant-1"
    ) is True


def test_tenant_isolation():
    repository = FakeConversationRepository()
    service = ConversationService(repository)
    created = service.create_conversation(
        "user-1", "tenant-1", {"title": "Private"}
    )
    result = service.get_conversation(
        created["id"], "user-1", "tenant-2"
    )
    assert result is None


def test_user_isolation():
    repository = FakeConversationRepository()
    service = ConversationService(repository)
    created = service.create_conversation(
        "user-1", "tenant-1", {"title": "Private"}
    )
    result = service.get_conversation(
        created["id"], "user-2", "tenant-1"
    )
    assert result is None


def test_invalid_limit():
    service = ConversationService(FakeConversationRepository())
    try:
        service.list_conversations("user-1", "tenant-1", limit=0)
    except ValueError:
        return
    raise AssertionError("Invalid limit was accepted")


def test_empty_message():
    service = ConversationService(FakeConversationRepository())
    created = service.create_conversation(
        "user-1", "tenant-1", {"title": "Test"}
    )
    try:
        service.add_message(
            created["id"],
            "user-1",
            "tenant-1",
            {"role": "user", "content": "   "},
        )
    except ValueError:
        return
    raise AssertionError("Empty message was accepted")


if __name__ == "__main__":
    print("=" * 60)
    print("PERSONARAG - CONVERSATION SERVICE TESTS")
    print("=" * 60)

    tests = [
        ("Create conversation", test_create_conversation),
        ("Get conversation", test_get_conversation),
        ("Add message", test_add_message),
        ("List conversations", test_list_conversations),
        ("Delete conversation", test_delete_conversation),
        ("Tenant isolation", test_tenant_isolation),
        ("User isolation", test_user_isolation),
        ("Invalid limit", test_invalid_limit),
        ("Reject empty message", test_empty_message),
    ]

    for name, callback in tests:
        run_test(name, callback)

    print("\\nResults: 9/9 tests passed")
