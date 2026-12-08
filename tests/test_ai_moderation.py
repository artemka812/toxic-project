from contextlib import contextmanager
from io import BytesIO
import json
import urllib.error

import pytest

from app.errors import AIModerationUnavailable
from app.filter import check_message
from app.models import FilterResult, Rule
from app.services import ai_moderation as ai, message_service


@pytest.fixture
def ai_enabled(monkeypatch, tmp_path):
    monkeypatch.setattr(ai, "SETTINGS_FILE", tmp_path / ".env")
    monkeypatch.setenv("TOXIC_CHAT_AI_ENABLED", "1")
    monkeypatch.setenv("OPENAI_API_KEY", "fake-test-key")
    ai._requests.clear()


def test_local_configuration_reads_key_without_modifying_environment(tmp_path, monkeypatch):
    settings = tmp_path / ".env"
    settings.write_text('OPENAI_API_KEY="fake-test-key"\nOPENAI_MODEL=test-model\nTOXIC_CHAT_AI_ENABLED=1', encoding="utf-8")
    monkeypatch.setattr(ai, "SETTINGS_FILE", settings)
    for name in ("OPENAI_API_KEY", "OPENAI_MODEL", "TOXIC_CHAT_AI_ENABLED"):
        monkeypatch.delenv(name, raising=False)
    assert ai.settings() == (True, "fake-test-key", "test-model")
    monkeypatch.setenv("TOXIC_CHAT_AI_ENABLED", "0")
    assert ai.settings()[0] is False


def test_disabled_mode_never_calls_api(monkeypatch):
    monkeypatch.setattr(ai, "_request", lambda *args: pytest.fail("Network must stay disabled"))
    local = FilterResult("ALLOW", "Привет")
    assert ai.review("Привет", local, []) is local


def test_masks_exact_unicode_fragments_and_keeps_local_masks(ai_enabled, monkeypatch):
    text = "🙂 bad, пИдАррр! good"
    rules = [Rule(1, "bad", "test", "MASK")]
    monkeypatch.setattr(ai, "_request", lambda *args: {"decision": "MASK", "fragments": ["пИдАррр"], "category": "insult"})
    result = ai.review(text, check_message(text, rules), rules)
    assert result.text == "🙂 ***, ***! good"
    assert result.decision == "MASK"
    assert [item.rule_id for item in result.triggered] == [1, None]


@pytest.mark.parametrize("decision", ["MASK", "BLOCK"])
def test_ai_cannot_weaken_local_block(ai_enabled, monkeypatch, decision):
    monkeypatch.setattr(ai, "_request", lambda *args: {"decision": decision, "fragments": ["bad"], "category": "insult" if decision == "MASK" else "threat"})
    assert ai.review("bad", FilterResult("BLOCK", None), []).decision == "BLOCK"


@pytest.mark.parametrize("response", [
    {}, {"decision": "ALLOW", "fragments": ["text"], "category": "none"},
    {"decision": "MASK", "fragments": [], "category": "insult"},
    {"decision": "MASK", "fragments": ["hallucination"], "category": "insult"},
    {"decision": "BLOCK", "fragments": [], "category": "insult"},
    {"decision": [], "fragments": [], "category": "none"},
])
def test_invalid_model_output_cannot_be_published(ai_enabled, monkeypatch, response):
    monkeypatch.setattr(ai, "_request", lambda *args: response)
    with pytest.raises(AIModerationUnavailable):
        ai.review("text", FilterResult("ALLOW", "text"), [])


def test_response_request_is_stateless_and_does_not_send_accounts(ai_enabled, monkeypatch):
    payload = {"decision": "ALLOW", "fragments": [], "category": "none"}

    @contextmanager
    def transport(request, timeout):
        body = json.loads(request.data)
        assert request.full_url == "https://api.openai.com/v1/responses"
        assert body["store"] is False
        assert body["input"] == [{"role": "user", "content": "Привет"}]
        assert body["text"]["format"]["strict"] is True
        assert timeout == 25
        yield BytesIO(json.dumps({"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(payload)}]}]}).encode())

    monkeypatch.setattr(ai.urllib.request, "urlopen", transport)
    assert ai._request("Привет", "fake-test-key", "test-model") == payload


@pytest.mark.parametrize("status,code", [(401, "invalid_api_key"), (429, "credit_balance_exhausted"), (500, "server_error")])
def test_api_errors_are_sanitized(ai_enabled, monkeypatch, status, code):
    def fail(*args, **kwargs):
        raise urllib.error.HTTPError("https://api.openai.com", status, "error", {}, BytesIO(json.dumps({"error": {"code": code, "message": "fake-test-key must not appear"}}).encode()))
    monkeypatch.setattr(ai.urllib.request, "urlopen", fail)
    with pytest.raises(AIModerationUnavailable) as caught:
        ai._request("private-text", "fake-test-key", "test-model")
    assert "fake-test-key" not in str(caught.value)
    assert "private-text" not in str(caught.value)
    assert caught.value.__suppress_context__ is True


def test_ai_failure_does_not_save_messages_or_events(ai_enabled, conn, user_id, monkeypatch):
    def fail(*args):
        raise AIModerationUnavailable("credit_balance_exhausted")
    monkeypatch.setattr(ai, "_request", fail)
    with pytest.raises(AIModerationUnavailable):
        message_service.send_message(conn, user_id, "Привет")
    assert conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM moderation_events").fetchone()[0] == 0


def test_ai_events_are_atomic_and_have_no_fake_rule_id(ai_enabled, conn, user_id, monkeypatch):
    monkeypatch.setattr(ai, "_request", lambda *args: {"decision": "MASK", "fragments": ["test"], "category": "insult"})
    result = message_service.send_message(conn, user_id, "test")
    assert result.message["text"] == "***"
    row = conn.execute("SELECT rule_id, category, result FROM moderation_events").fetchone()
    assert tuple(row) == (None, "ИИ: Оскорбление", "MASK")


def test_request_limit_does_not_bypass_filter(ai_enabled, monkeypatch):
    ai._requests.extend([ai.time.monotonic()] * 30)
    monkeypatch.setattr(ai, "_request", lambda *args: pytest.fail("Quota guard did not stop the request"))
    with pytest.raises(AIModerationUnavailable, match="OpenAI"):
        ai.review("hello", FilterResult("ALLOW", "hello"), [])


def test_filter_status_does_not_expose_key(client):
    assert client.get("/api/filter-status").json() == {"ai_enabled": False}


def test_unavailable_ai_returns_safe_503(member, monkeypatch):
    def fail(*args):
        raise AIModerationUnavailable("invalid_api_key")
    monkeypatch.setattr(message_service, "review", fail)
    response = member.post("/api/messages", json={"text": "Привет"})
    assert response.status_code == 503
    assert "invalid_api_key" not in response.text


@pytest.mark.parametrize("reply", [
    {"status": "incomplete", "output": []},
    {"status": "completed", "output": [{"type": "message", "content": [{"type": "refusal", "refusal": "refused"}]}]},
])
def test_incomplete_or_refused_response_is_not_allow(ai_enabled, monkeypatch, reply):
    @contextmanager
    def transport(*args, **kwargs):
        yield BytesIO(json.dumps(reply).encode())
    monkeypatch.setattr(ai.urllib.request, "urlopen", transport)
    with pytest.raises(AIModerationUnavailable):
        ai._request("test", "fake-test-key", "test-model")


def test_ai_block_only_writes_moderation_event(ai_enabled, conn, user_id, monkeypatch):
    monkeypatch.setattr(ai, "_request", lambda *args: {"decision": "BLOCK", "fragments": [], "category": "threat"})
    result = message_service.send_message(conn, user_id, "test threat")
    assert result.decision == "BLOCK" and result.message is None
    assert conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 0
    event = conn.execute("SELECT rule_id, category, result FROM moderation_events").fetchone()
    assert tuple(event) == (None, "ИИ: Угроза", "BLOCK")
