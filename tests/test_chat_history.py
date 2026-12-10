"""Saved conversations: a user's chats survive, and nobody reaches someone else's."""
import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

import pytest
from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models.user import User

PASSWORD = "Passw0rd!x"
OWNER = "owner@chat.example.com"
OTHER = "other@chat.example.com"


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        db.add(User(full_name="Owner", email=OWNER, password=hash_password(PASSWORD),
                    role="customer", is_active=True))
        db.add(User(full_name="Other", email=OTHER, password=hash_password(PASSWORD),
                    role="customer", is_active=True))
        db.commit()
    finally:
        db.close()
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


def login(client, email):
    r = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_thread_survives_and_is_private(client):
    mine = login(client, OWNER)
    theirs = login(client, OTHER)

    created = client.post("/api/chat/threads", json={"channel": "doctor"}, headers=mine)
    assert created.status_code == 201, created.text
    thread_id = created.json()["id"]

    sent = client.post(
        f"/api/chat/threads/{thread_id}/messages",
        json={"role": "user", "content": "اصفرار في أوراق الطماطم", "lang": "ar"},
        headers=mine,
    )
    assert sent.status_code == 201, sent.text

    # A fresh read is what a refresh or a new login does.
    listed = client.get("/api/chat/threads", headers=mine)
    assert listed.status_code == 200
    assert [t["id"] for t in listed.json()["threads"]] == [thread_id]
    assert listed.json()["threads"][0]["title"].startswith("اصفرار")

    messages = client.get(f"/api/chat/threads/{thread_id}/messages", headers=mine)
    assert messages.status_code == 200
    assert len(messages.json()["messages"]) == 1

    # Another user asking for the same id gets "not found", never "forbidden",
    # so the API does not confirm that the conversation exists.
    assert client.get(f"/api/chat/threads/{thread_id}/messages", headers=theirs).status_code == 404
    assert client.patch(f"/api/chat/threads/{thread_id}", json={"title": "x"}, headers=theirs).status_code == 404
    assert client.delete(f"/api/chat/threads/{thread_id}", headers=theirs).status_code == 404
    assert client.get("/api/chat/threads", headers=theirs).json()["threads"] == []


def test_rename_delete_and_paging(client):
    mine = login(client, OWNER)
    ids = []
    for i in range(3):
        r = client.post("/api/chat/threads", json={"channel": "assistant"}, headers=mine)
        ids.append(r.json()["id"])

    renamed = client.patch(f"/api/chat/threads/{ids[0]}", json={"title": "التسميد"}, headers=mine)
    assert renamed.status_code == 200 and renamed.json()["title"] == "التسميد"

    page = client.get("/api/chat/threads?limit=2", headers=mine).json()
    assert len(page["threads"]) == 2 and page["next_cursor"]

    deleted = client.delete(f"/api/chat/threads/{ids[1]}", headers=mine)
    assert deleted.status_code == 204
    remaining = [t["id"] for t in client.get("/api/chat/threads?limit=50", headers=mine).json()["threads"]]
    assert ids[1] not in remaining


def test_message_limit_and_validation(client):
    mine = login(client, OWNER)
    thread_id = client.post("/api/chat/threads", json={}, headers=mine).json()["id"]
    too_long = client.post(
        f"/api/chat/threads/{thread_id}/messages",
        json={"content": "x" * 2001},
        headers=mine,
    )
    assert too_long.status_code == 422
    empty = client.post(f"/api/chat/threads/{thread_id}/messages", json={"content": ""}, headers=mine)
    assert empty.status_code == 422
    assert client.get("/api/chat/threads").status_code == 401


def test_thread_list_says_how_many_messages_it_holds(client):
    mine = login(client, OWNER)
    thread = client.post("/api/chat/threads", json={"channel": "assistant"}, headers=mine).json()
    client.post(
        f"/api/chat/threads/{thread['id']}/messages",
        json={"role": "user", "content": "the leaves are yellow"},
        headers=mine,
    )
    client.post(
        f"/api/chat/threads/{thread['id']}/messages",
        json={"role": "assistant", "content": "Too much water."},
        headers=mine,
    )
    listed = client.get("/api/chat/threads?channel=assistant", headers=mine).json()["threads"]
    row = next(t for t in listed if t["id"] == thread["id"])
    assert row["message_count"] == 2
