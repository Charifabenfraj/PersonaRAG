from datetime import datetime, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.api.dependencies import (
    get_current_user,
    get_current_tenant_membership,
)
from backend.app.models.user import UserPublic


TEST_USER = UserPublic(
    id="test-user-001",
    email="test@example.com",
    full_name="Test User",
    is_active=True,
    created_at=datetime.now(timezone.utc),
)

TEST_TENANT_ID = "test-tenant-001"
OTHER_TENANT_ID = "test-tenant-002"

CONVERSATION_DATA = {
    "title": "PersonaRAG API Test",
}

MESSAGE_DATA = {
    "role": "user",
    "content": "How does multi-tenant isolation work?",
}


def make_conversation(
    conversation_id="conversation-001",
    user_id=TEST_USER.id,
    tenant_id=TEST_TENANT_ID,
):
    now = datetime.now(timezone.utc)

    return {
        "id": conversation_id,
        "user_id": user_id,
        "tenant_id": tenant_id,
        "title": "PersonaRAG API Test",
        "messages": [],
        "created_at": now,
        "updated_at": now,
    }


def test_conversations_api():
    print("=" * 60)
    print("PERSONARAG - CONVERSATIONS API TESTS")
    print("=" * 60)

    app.dependency_overrides[get_current_user] = lambda: TEST_USER
    app.dependency_overrides[get_current_tenant_membership] = (
        lambda tenant_id: {
            "user_id": TEST_USER.id,
            "tenant_id": tenant_id,
            "role": "owner",
            "status": "active",
        }
    )

    try:
        with patch(
            "backend.app.api.conversations.conversation_service"
        ) as service:

            with TestClient(app) as client:

                base_url = (
                    f"/tenants/{TEST_TENANT_ID}/conversations"
                )

                conversation = make_conversation()

                # 1. CREATE CONVERSATION
                service.create_conversation.return_value = conversation

                response = client.post(
                    base_url,
                    json={"conversation_data": CONVERSATION_DATA},
                )

                assert response.status_code == 201, response.text
                assert response.json()["title"] == "PersonaRAG API Test"

                service.create_conversation.assert_called_once_with(
                    user_id=TEST_USER.id,
                    tenant_id=TEST_TENANT_ID,
                    conversation_data=CONVERSATION_DATA,
                )

                print("[PASS] Create conversation")

                # 2. LIST CONVERSATIONS
                service.list_conversations.return_value = [conversation]

                response = client.get(base_url)

                assert response.status_code == 200, response.text
                assert len(response.json()) == 1

                service.list_conversations.assert_called_once_with(
                    user_id=TEST_USER.id,
                    tenant_id=TEST_TENANT_ID,
                    limit=50,
                )

                print("[PASS] List conversations")

                # 3. GET CONVERSATION
                service.get_conversation.return_value = conversation

                response = client.get(
                    f"{base_url}/conversation-001"
                )

                assert response.status_code == 200, response.text
                assert response.json()["id"] == "conversation-001"

                service.get_conversation.assert_called_with(
                    conversation_id="conversation-001",
                    user_id=TEST_USER.id,
                    tenant_id=TEST_TENANT_ID,
                )

                print("[PASS] Get conversation")

                # 4. ADD MESSAGE
                updated_conversation = {
                    **conversation,
                    "messages": [
                        {
                            "role": "user",
                            "content": MESSAGE_DATA["content"],
                            "created_at": datetime.now(timezone.utc),
                        }
                    ],
                }

                service.add_message.return_value = updated_conversation

                response = client.post(
                    f"{base_url}/conversation-001/messages",
                    json={"message_data": MESSAGE_DATA},
                )

                assert response.status_code == 200, response.text
                assert len(response.json()["messages"]) == 1

                service.add_message.assert_called_once()
                actual_message = service.add_message.call_args.kwargs["message_data"]

                assert actual_message["role"] == MESSAGE_DATA["role"]
                assert actual_message["content"] == MESSAGE_DATA["content"]
                assert "created_at" in actual_message

                print("[PASS] Add message")

                # 5. DELETE CONVERSATION
                service.delete_conversation.return_value = True

                response = client.delete(
                    f"{base_url}/conversation-001"
                )

                assert response.status_code == 204, response.text

                service.delete_conversation.assert_called_once_with(
                    conversation_id="conversation-001",
                    user_id=TEST_USER.id,
                    tenant_id=TEST_TENANT_ID,
                )

                print("[PASS] Delete conversation")

                # 6. CONVERSATION NOT FOUND
                service.get_conversation.return_value = None

                response = client.get(
                    f"{base_url}/unknown-id"
                )

                assert response.status_code == 404
                print("[PASS] Conversation not found")

                # 7. ADD MESSAGE TO NONEXISTENT CONVERSATION
                service.add_message.return_value = None

                response = client.post(
                    f"{base_url}/unknown-id/messages",
                    json={"message_data": MESSAGE_DATA},
                )

                assert response.status_code == 404
                print("[PASS] Message rejected for nonexistent conversation")

                # 8. DELETE NONEXISTENT CONVERSATION
                service.delete_conversation.return_value = False

                response = client.delete(
                    f"{base_url}/unknown-id"
                )

                assert response.status_code == 404
                print("[PASS] Delete nonexistent conversation rejected")

                # 9. INVALID LIMIT
                service.list_conversations.side_effect = ValueError(
                    "Limit must be between 1 and 100."
                )

                response = client.get(
                    base_url,
                    params={"limit": 0},
                )

                assert response.status_code == 400
                print("[PASS] Invalid conversation limit rejected")

                # 10. EMPTY MESSAGE
                response = client.post(
                    f"{base_url}/conversation-001/messages",
                    json={
                        "message_data": {
                            "role": "user",
                            "content": "   ",
                        }
                    },
                )

                assert response.status_code == 422
                print("[PASS] Empty message rejected")

                # 11. TENANT ISOLATION
                service.get_conversation.return_value = None

                other_tenant_url = (
                    f"/tenants/{OTHER_TENANT_ID}/conversations/conversation-001"
                )

                response = client.get(other_tenant_url)

                assert response.status_code == 404

                service.get_conversation.assert_called_with(
                    conversation_id="conversation-001",
                    user_id=TEST_USER.id,
                    tenant_id=OTHER_TENANT_ID,
                )

                print("[PASS] Tenant isolation")

        print("\nALL CONVERSATIONS API TESTS PASSED!")

    finally:
        app.dependency_overrides.pop(get_current_user, None)
        app.dependency_overrides.pop(
            get_current_tenant_membership, None
        )


if __name__ == "__main__":
    test_conversations_api()


