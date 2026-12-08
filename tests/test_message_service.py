import sqlite3

import pytest

from app.errors import SendError
from app.repositories import rules
from app.services import message_service


def test_mask_and_block_events_have_final_decision_once_per_rule(conn, user_id):
    rules.add_rule(conn, "дурацкий", "оскорбление", "MASK")
    rules.add_rule(conn, "уходи", "угроза", "BLOCK")
    outcome = message_service.send_message(conn, user_id, "дурацкий дурацкий")
    assert outcome.decision == "MASK"
    assert outcome.message["text"] == "*** ***"
    outcome = message_service.send_message(conn, user_id, "дурацкий уходи дурацкий")
    assert outcome.decision == "BLOCK"
    assert outcome.message is None
    assert conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 1
    events = conn.execute("SELECT result FROM moderation_events ORDER BY id").fetchall()
    assert [row[0] for row in events] == ["MASK", "BLOCK", "BLOCK"]


@pytest.mark.parametrize("failure", ["filter", "rules"])
def test_filter_failure_is_closed_without_writes(conn, user_id, monkeypatch, failure):
    def fail(*args, **kwargs):
        raise RuntimeError("simulated unavailable filter")

    if failure == "filter":
        monkeypatch.setattr(message_service, "check_message", fail)
    else:
        monkeypatch.setattr(message_service.rules_repo, "get_active_rules", fail)
    with pytest.raises(SendError):
        message_service.send_message(conn, user_id, "hello")
    assert conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM moderation_events").fetchone()[0] == 0


def test_event_insert_failure_rolls_back_both_message_and_partial_events(conn, user_id, monkeypatch):
    rule_id = rules.add_rule(conn, "bad", "test", "MASK")

    def partially_write_then_fail(connection, sender, result):
        connection.execute(
            "INSERT INTO moderation_events(created_at,user_id,rule_id,category,result) VALUES(?,?,?,?,?)",
            ("2026-01-01", sender, rule_id, "test", "MASK"),
        )
        raise sqlite3.OperationalError("simulated disk error")

    monkeypatch.setattr(message_service.events_repo, "add_events", partially_write_then_fail)
    with pytest.raises(SendError):
        message_service.send_message(conn, user_id, "bad")
    assert conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM moderation_events").fetchone()[0] == 0
