def conversation_id_of(client, name: str) -> str:
    for conversation in client.get("/conversations").json():
        if conversation["customer_name"] == name:
            return conversation["id"]
    raise AssertionError(f"No conversation with {name}")


def assign_to_staff(client, conversation_id: str) -> None:
    """Only the owner can send, and conversations start owned by the AI."""
    response = client.put(f"/conversations/{conversation_id}/owner", json={"owner": "staff"})
    assert response.status_code == 200


def message_texts(client, url: str) -> list[str]:
    texts = []
    for message in client.get(url).json():
        texts.append(message["text"])
    return texts


def last_message(client, conversation_id: str) -> dict:
    return client.get(f"/conversations/{conversation_id}/messages").json()[-1]


def test_staff_reply_is_delivered_to_rahulcoolgram(client, rahulcoolgram):
    conversation_id = conversation_id_of(client, "Sujan Maharjan")
    assign_to_staff(client, conversation_id)

    response = client.post(f"/conversations/{conversation_id}/messages", json={"text": "Yes!"})

    assert response.status_code == 201
    assert response.json()["delivery_status"] == "queued"
    assert last_message(client, conversation_id)["delivery_status"] == "sent"
    assert rahulcoolgram.sent == [("sujan", "Yes!")]


def test_refused_reply_is_marked_failed(client, rahulcoolgram):
    rahulcoolgram.down = True
    conversation_id = conversation_id_of(client, "Sujan Maharjan")
    assign_to_staff(client, conversation_id)

    response = client.post(f"/conversations/{conversation_id}/messages", json={"text": "Yes!"})

    assert response.status_code == 201
    message = last_message(client, conversation_id)
    assert message["delivery_status"] == "failed"
    assert message["error"] == "RahulCoolGram refused the message (400)"


def test_same_idempotency_key_creates_one_message(client, rahulcoolgram):
    conversation_id = conversation_id_of(client, "Sujan Maharjan")
    assign_to_staff(client, conversation_id)
    url = f"/conversations/{conversation_id}/messages"
    headers = {"Idempotency-Key": "reply-1"}

    first = client.post(url, json={"text": "Rs 5,900"}, headers=headers)
    second = client.post(url, json={"text": "Rs 5,900"}, headers=headers)

    assert first.json()["id"] == second.json()["id"]
    texts = message_texts(client, url)
    assert texts.count("Rs 5,900") == 1
    assert len(rahulcoolgram.sent) == 1


def test_different_idempotency_keys_create_two_messages(client):
    conversation_id = conversation_id_of(client, "Sujan Maharjan")
    assign_to_staff(client, conversation_id)
    url = f"/conversations/{conversation_id}/messages"

    client.post(url, json={"text": "Ok"}, headers={"Idempotency-Key": "reply-1"})
    client.post(url, json={"text": "Ok"}, headers={"Idempotency-Key": "reply-2"})

    texts = message_texts(client, url)
    assert texts.count("Ok") == 2
