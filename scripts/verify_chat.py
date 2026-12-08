"""System check against a real local Uvicorn process and an isolated temporary DB.

Run: python scripts/verify_chat.py --output work/chat-evidence.json
No running server, existing account, or working database is used.
"""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

import httpx
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect


ROOT = Path(__file__).resolve().parent.parent
TEST_PASSWORD = "fictitious-test-password"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


@contextmanager
def local_server(database_path, log_path):
    """Start/stop only our child process; logs and DB stay in the temporary folder."""
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    env = os.environ.copy()
    env["TOXIC_CHAT_DB"] = str(database_path)
    env["PYTHONUNBUFFERED"] = "1"
    with open(log_path, "a", encoding="utf-8") as log:
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
             "--port", str(port), "--log-level", "warning"],
            cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        try:
            deadline = time.monotonic() + 60
            with httpx.Client(timeout=1, trust_env=False) as probe:
                while True:
                    if process.poll() is not None:
                        raise RuntimeError(f"Test server exited with code {process.returncode}")
                    try:
                        response = probe.get(url + "/api/health")
                        if response.status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Local test server did not start within 60 seconds")
                    time.sleep(0.1)
            yield url
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


def authenticate(client, username, register=True):
    credentials = {"username": username, "password": TEST_PASSWORD}
    if register:
        response = client.post("/api/auth/register", json={**credentials, "confirm": TEST_PASSWORD})
        require(response.status_code == 201, f"Registration failed for test user {username}")
    response = client.post("/api/auth/login", json=credentials)
    require(response.status_code == 200, f"Login failed for test user {username}")
    require(response.json()["user"]["username"] == username, "Wrong authenticated identity")
    return client.cookies.get("session")


def receive_message(ws, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        event = json.loads(ws.recv(timeout=max(0.01, deadline - time.monotonic())))
        if event.get("type") == "message":
            return event["message"]
    raise TimeoutError("Expected chat message was not delivered")


def no_message(ws, timeout=0.35):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            event = json.loads(ws.recv(timeout=max(0.01, deadline - time.monotonic())))
        except TimeoutError:
            return
        require(event.get("type") != "message", "A blocked or unexpected message was broadcast")


def send_and_check(sender, sockets, author, text, expected_text, status="ALLOW"):
    response = sender.post("/api/messages", json={"text": text})
    require(response.status_code == 201, f"Sending failed: HTTP {response.status_code}")
    outcome = response.json()
    require(outcome["status"] == status, f"Unexpected filter decision: {outcome['status']}")
    message = outcome["message"]
    require(message["text"] == expected_text, "HTTP response contains unexpected publication text")
    require(message["author"] == author, "Server did not derive the author from the session")
    for ws in sockets:
        delivered = receive_message(ws)
        require(delivered == message, "WebSocket publication differs from the committed HTTP message")
    return message


def verify_chat(output_path=None):
    started = time.monotonic()
    evidence = {
        "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "transport": "real TCP HTTP and WebSocket, Uvicorn child process",
        "database": "isolated temporary SQLite; removed after verification",
        "checks": [], "status": "running",
    }

    def passed(name, detail):
        evidence["checks"].append({"name": name, "status": "passed", "detail": detail})

    try:
        with tempfile.TemporaryDirectory(prefix="tiho-e2e-") as folder:
            database_path = Path(folder) / "chat.db"
            log_path = Path(folder) / "server.log"
            with local_server(database_path, log_path) as url:
                with httpx.Client(base_url=url, timeout=10, trust_env=False) as alice, \
                        httpx.Client(base_url=url, timeout=10, trust_env=False) as bob:
                    alice_token = authenticate(alice, "alice_e2e")
                    bob_token = authenticate(bob, "bob_e2e")
                    require(alice_token != bob_token, "Independent clients received the same session")
                    passed("independent_sessions", "Two registered users with separate HTTP cookie jars")
                    ws_url = url.replace("http://", "ws://") + "/ws"
                    with connect(ws_url, origin=url, additional_headers={"Cookie": f"session={alice_token}"},
                                 open_timeout=10, close_timeout=2, proxy=None) as ws_alice, \
                            connect(ws_url, origin=url, additional_headers={"Cookie": f"session={bob_token}"},
                                    open_timeout=10, close_timeout=2, proxy=None) as ws_bob:
                        sockets = (ws_alice, ws_bob)
                        first = send_and_check(alice, sockets, "alice_e2e", "Привет, команда!", "Привет, команда!")
                        second = send_and_check(bob, sockets, "bob_e2e", "Привет! Сообщение получено.", "Привет! Сообщение получено.")
                        passed("bidirectional_delivery", "Both users receive both publications with session-derived authors")
                        masked = send_and_check(alice, sockets, "alice_e2e", "Это с.у.к.а!", "Это ***!", "MASK")
                        require(bool(masked["is_filtered"]), "Masked publication lacks its filtered marker")
                        passed("masked_delivery", "HTTP and both sockets receive only 'Это ***!' with filtered marker")
                        response = alice.post("/api/messages", json={"text": "я тебя убью"})
                        require(response.status_code == 422 and response.json().get("status") == "BLOCK",
                                "Threat was not blocked")
                        for ws in sockets:
                            no_message(ws)
                        expected_history = [first, second, masked]
                        for client in (alice, bob):
                            history = client.get("/api/messages").json()["items"]
                            require(history == expected_history, "Blocked or unmasked content leaked into history")
                        passed("blocked_not_published", "422 BLOCK; no publication on either socket; history remains exactly three safe messages")
                        response = alice.post("/api/messages", json={"text": "Forged", "author": "bob_e2e", "user_id": 999})
                        require(response.status_code == 400, "Client-supplied author fields were accepted")
                        passed("author_spoof_rejected", "HTTP 400 rejects client-supplied author/user_id")
                        require(alice.post("/api/auth/logout").status_code == 200, "Logout failed")
                        deadline = time.monotonic() + 5
                        try:
                            while time.monotonic() < deadline:
                                ws_alice.recv(timeout=max(0.01, deadline - time.monotonic()))
                            raise AssertionError("Logged-out socket remained open")
                        except ConnectionClosed as closed:
                            require(closed.rcvd is not None and closed.rcvd.code == 1008,
                                    "Logged-out socket did not close with policy code 1008")
                        require(alice.post("/api/messages", json={"text": "After logout"}).status_code == 401,
                                "Logged-out client can still send")
                        last = send_and_check(bob, (ws_bob,), "bob_e2e", "Связь работает.", "Связь работает.")
                        expected_history.append(last)
                        passed("logout_isolation", "Logged-out socket closes with 1008 and HTTP returns 401; other user can still send")
            # A fresh OS process reads the same temporary DB, not a reused in-memory app.
            with local_server(database_path, log_path) as url:
                with httpx.Client(base_url=url, timeout=10, trust_env=False) as bob:
                    authenticate(bob, "bob_e2e", register=False)
                    history = bob.get("/api/messages").json()["items"]
                    require(history == expected_history, "History changed after process restart")
                    passed("restart_persistence", "Four safe messages and the user account survive an actual process restart")
        evidence["status"] = "passed"
    except Exception as exc:
        evidence["status"] = "failed"
        evidence["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        evidence["duration_seconds"] = round(time.monotonic() - started, 3)
        if output_path is not None:
            output_path = Path(output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write a JSON verification report to this path")
    args = parser.parse_args()
    try:
        result = verify_chat(args.output)
    except Exception as exc:
        print(f"System verification failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
