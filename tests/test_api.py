import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.database import connect
from app.repositories.rules import add_rule


PROTECTED = [
    ("get", "/api/moderation/events", None),
    ("get", "/api/rules", None),
    ("post", "/api/rules", {"phrase": "bad", "category": "test", "action": "MASK", "is_active": True}),
    ("put", "/api/rules/1", {"phrase": "bad", "category": "test", "action": "MASK", "is_active": False}),
]


def request(client, method, url, body):
    return getattr(client, method)(url, **({"json": body} if body is not None else {}))


def test_registration_does_not_login_and_session_logout(client, db_path):
    body = {"username": "alice", "password": "testpassword", "confirm": "testpassword"}
    assert client.post("/api/auth/register", json=body).status_code in (200, 201)
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/register", json=body).status_code == 400
    wrong = client.post("/api/auth/login", json={"username": "alice", "password": "wrong"})
    unknown = client.post("/api/auth/login", json={"username": "nobody", "password": "wrong"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    response = client.post("/api/auth/login", json={"username": "alice", "password": "testpassword"})
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "member"
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    token = client.cookies.get("session")
    assert token
    assert client.get("/api/auth/me").json()["user"]["username"] == "alice"
    assert client.post("/api/auth/logout").status_code in (200, 204)
    client.cookies.set("session", token)
    assert client.get("/api/auth/me").status_code == 401
    with connect(db_path) as conn:
        stored = conn.execute("SELECT password_hash FROM users WHERE username='alice'").fetchone()[0]
        assert stored.startswith("scrypt$") and "testpassword" not in stored


@pytest.mark.parametrize("method,url,body", PROTECTED)
def test_member_cannot_use_any_moderator_endpoint(member, method, url, body):
    assert request(member, method, url, body).status_code == 403


@pytest.mark.parametrize("method,url,body", PROTECTED + [
    ("get", "/api/messages", None),
    ("post", "/api/messages", {"text": "hello"}),
])
def test_anonymous_cannot_access_protected_endpoint(client, method, url, body):
    assert request(client, method, url, body).status_code == 401


def test_public_registration_cannot_choose_moderator(client):
    body = {"username": "evil", "password": "testpassword", "confirm": "testpassword", "role": "moderator"}
    response = client.post("/api/auth/register", json=body)
    if response.status_code in (400, 422):
        return
    assert response.status_code in (200, 201)
    response = client.post("/api/auth/login", json={"username": "evil", "password": "testpassword"})
    assert response.json()["user"]["role"] == "member"
    assert client.get("/api/rules").status_code == 403


def test_history_keeps_text_literal_and_sender_cannot_be_forged(member):
    text = '<script>alert("x")</script><img src=x onerror=alert(1)>'
    response = member.post("/api/messages", json={"text": text, "user_id": 999, "author": "moderator"})
    if response.status_code in (400, 422):
        assert member.get("/api/messages").json()["items"] == []
        response = member.post("/api/messages", json={"text": text})
    assert response.status_code == 201
    message = response.json()["message"]
    assert message["text"] == text
    assert message["author"] == "alice"
    assert member.get("/api/messages").json()["items"][-1]["text"] == text


@pytest.mark.parametrize("text", ["", " \n\t", "a" * 501])
def test_message_boundaries_return_input_error(member, text):
    assert member.post("/api/messages", json={"text": text}).status_code == 400
    assert member.get("/api/messages").json()["items"] == []


@pytest.mark.parametrize("text", ["a", "a" * 500, "  " + "a" * 500 + "  "])
def test_message_valid_boundaries_publish_original(member, text):
    response = member.post("/api/messages", json={"text": text})
    assert response.status_code == 201
    assert response.json()["message"]["text"] == text


def test_rules_apply_immediately_and_disabled_rules_stay_visible(moderator):
    rule = {"phrase": "дурацкий", "category": "оскорбление", "action": "MASK", "is_active": True}
    response = moderator.post("/api/rules", json=rule)
    assert response.status_code in (200, 201)
    rule_id = response.json()["rule"]["id"]
    result = moderator.post("/api/messages", json={"text": "Это дурацкий вариант"})
    assert result.json()["status"] == "MASK"
    assert result.json()["message"]["text"] == "Это *** вариант"
    rule["action"] = "BLOCK"
    assert moderator.put(f"/api/rules/{rule_id}", json=rule).status_code == 200
    response = moderator.post("/api/messages", json={"text": "дурацкий"})
    assert response.status_code == 422 and response.json()["status"] == "BLOCK"
    assert response.json()["warning"]
    assert len(moderator.get("/api/messages").json()["items"]) == 1
    rule["is_active"] = False
    assert moderator.put(f"/api/rules/{rule_id}", json=rule).status_code == 200
    assert moderator.post("/api/messages", json={"text": "дурацкий"}).json()["status"] == "ALLOW"
    found = next(r for r in moderator.get("/api/rules").json()["items"] if r["id"] == rule_id)
    assert found["is_active"] is False


def test_journal_filters_paginates_and_counts_rules_not_occurrences(moderator, db_path):
    with connect(db_path) as conn:
        add_rule(conn, "bad", "insult", "MASK")
        add_rule(conn, "leave", "threat", "BLOCK")
    assert moderator.post("/api/messages", json={"text": "bad bad"}).status_code == 201
    assert moderator.post("/api/messages", json={"text": "bad leave bad"}).status_code == 422
    journal = moderator.get("/api/moderation/events").json()
    assert journal["total"] == 3
    assert [x["result"] for x in journal["items"]] == ["BLOCK", "BLOCK", "MASK"]
    assert all(x["sender"] == "moderator" and x["created_at"] and x["category"] for x in journal["items"])
    page = moderator.get("/api/moderation/events?status=BLOCK&limit=1&offset=1").json()
    assert page["total"] == 2 and len(page["items"]) == 1
    assert page["items"][0]["id"] == journal["items"][1]["id"]
    assert moderator.get("/api/moderation/events?status=DELETE").status_code == 400
    bounded = moderator.get("/api/moderation/events?limit=9999&offset=-1").json()
    assert bounded["limit"] == 200 and bounded["offset"] == 0


def test_persistence_after_recreating_application(moderator, db_path):
    from app.main import create_app

    body = {"phrase": "bad", "category": "test", "action": "MASK", "is_active": True}
    assert moderator.post("/api/rules", json=body).status_code in (200, 201)
    assert moderator.post("/api/messages", json={"text": "bad"}).status_code == 201
    with TestClient(create_app(database_path=db_path)) as restarted:
        assert restarted.post("/api/auth/login", json={"username": "moderator", "password": "testpassword"}).status_code == 200
        assert restarted.get("/api/messages").json()["items"][0]["text"] == "***"
        active = [rule for rule in restarted.get("/api/rules").json()["items"] if rule["is_active"]]
        assert len(active) == 1 and active[0]["phrase"] == "bad"
        assert restarted.get("/api/moderation/events").json()["total"] == 1


@pytest.mark.parametrize("failure", ["filter", "rules"])
def test_api_filter_failure_returns_error_without_publishing(member, monkeypatch, failure):
    from app.services import message_service

    def fail(*args, **kwargs):
        raise RuntimeError("simulated failure")

    if failure == "filter":
        monkeypatch.setattr(message_service, "check_message", fail)
    else:
        monkeypatch.setattr(message_service.rules_repo, "get_active_rules", fail)
    assert member.post("/api/messages", json={"text": "hello"}).status_code == 500
    assert member.get("/api/messages").json()["items"] == []


def test_unauthenticated_websocket_rejected(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws"):
            pass


def test_websocket_receives_only_published_safe_messages(member, db_path):
    with connect(db_path) as conn:
        add_rule(conn, "bad", "test", "MASK")
        add_rule(conn, "leave", "test", "BLOCK")
    with member.websocket_connect("/ws") as socket:
        event = socket.receive_json()
        assert event["type"] in ("ready", "presence")
        assert member.post("/api/messages", json={"text": "leave"}).status_code == 422
        published = member.post("/api/messages", json={"text": "bad"})
        assert published.status_code == 201
        for _ in range(5):
            event = socket.receive_json()
            if event["type"] == "message":
                break
        assert event["type"] == "message"
        assert event["message"]["text"] == "***"
        assert event["message"]["id"] == published.json()["message"]["id"]
