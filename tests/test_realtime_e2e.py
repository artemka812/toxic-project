"""System-level checks use real TCP and their own temporary database/server."""

import json
from contextlib import closing
import sqlite3
import time

import httpx
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from scripts.verify_chat import authenticate, local_server, verify_chat


def test_two_users_real_http_websocket_and_restart(tmp_path):
    evidence_path = tmp_path / "evidence.json"
    result = verify_chat(evidence_path)
    assert result["status"] == "passed"
    assert len(result["checks"]) == 7
    assert all(check["status"] == "passed" for check in result["checks"])
    assert json.loads(evidence_path.read_text(encoding="utf-8")) == result


def test_expired_session_cannot_receive_broadcast_over_tcp(tmp_path):
    """Expiry is enforced on publication, without waiting for a client ping."""
    database_path = tmp_path / "expiry.db"
    with local_server(database_path, tmp_path / "expiry-server.log") as url:
        with httpx.Client(base_url=url, timeout=10, trust_env=False) as alice, \
                httpx.Client(base_url=url, timeout=10, trust_env=False) as bob:
            token = authenticate(alice, "expiry_alice")
            authenticate(bob, "expiry_bob")
            with connect(url.replace("http://", "ws://") + "/ws", origin=url,
                         additional_headers={"Cookie": f"session={token}"},
                         open_timeout=10, close_timeout=2, proxy=None) as websocket:
                assert json.loads(websocket.recv(timeout=5))["type"] == "ready"
                with closing(sqlite3.connect(database_path)) as connection:
                    with connection:
                        connection.execute(
                            "UPDATE sessions SET expires_at=? WHERE token=?",
                            ("2000-01-01T00:00:00+00:00", token),
                        )
                assert alice.get("/api/auth/me").status_code == 401
                response = bob.post("/api/messages", json={"text": "Message after expiration"})
                assert response.status_code == 201
                deadline = time.monotonic() + 3
                try:
                    while time.monotonic() < deadline:
                        event = json.loads(websocket.recv(timeout=max(0.01, deadline - time.monotonic())))
                        assert event.get("type") != "message", "Expired session received a private chat publication"
                except ConnectionClosed as closed:
                    assert closed.rcvd is not None and closed.rcvd.code == 1008
                else:
                    raise AssertionError("Expired connection was not closed before the publication")
