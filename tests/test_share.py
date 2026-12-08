import json
from contextlib import nullcontext
from unittest.mock import Mock

from scripts import share_chat


def test_check_does_not_start_processes_or_touch_data(tmp_path, monkeypatch):
    monkeypatch.setattr(share_chat, "ROOT", tmp_path)
    monkeypatch.setattr(share_chat, "PUBLIC_DB", tmp_path / "data/public/chat.db")
    monkeypatch.setattr(share_chat, "preflight", lambda: "cloudflared")

    def forbidden(*args, **kwargs):
        raise AssertionError("Readiness check must not start processes or use the network")

    monkeypatch.setattr(share_chat.subprocess, "Popen", forbidden)
    monkeypatch.setattr(share_chat, "healthy", forbidden)
    monkeypatch.setattr(share_chat.socket, "socket", forbidden)

    assert share_chat.main(["--check"]) == 0
    assert list(tmp_path.iterdir()) == []


def test_tunnel_start_failure_stops_own_server_and_keeps_private_data(tmp_path, monkeypatch):
    private_db = tmp_path / "data/chat.db"
    private_db.parent.mkdir()
    private_db.write_bytes(b"private database must remain untouched")
    public_db = tmp_path / "data/public/chat.db"
    monkeypatch.setattr(share_chat, "ROOT", tmp_path)
    monkeypatch.setattr(share_chat, "PUBLIC_DB", public_db)
    monkeypatch.setattr(share_chat, "preflight", lambda: "cloudflared")
    monkeypatch.setenv("TOXIC_CHAT_DB", str(private_db))
    monkeypatch.setattr(share_chat.socket, "socket", lambda: nullcontext(Mock()))
    monkeypatch.setattr(share_chat, "healthy", lambda url: True)

    server = Mock(pid=123456)
    server.poll.return_value = None
    starts = []

    def start_child(command, **kwargs):
        starts.append((command, kwargs))
        if len(starts) == 1:
            return server
        raise OSError("Simulated tunnel startup failure")

    monkeypatch.setattr(share_chat.subprocess, "Popen", start_child)

    assert share_chat.main([]) == 1
    assert len(starts) == 2
    assert starts[0][1]["env"]["TOXIC_CHAT_DB"] == str(public_db)
    assert private_db.read_bytes() == b"private database must remain untouched"
    server.terminate.assert_called_once_with()
    server.wait.assert_called_once_with(timeout=10)
    server.kill.assert_not_called()
    metadata = json.loads((tmp_path / "work/public-share.json").read_text(encoding="utf-8"))
    assert metadata["status"] == "error"
    assert metadata["verified_ready"] is False
    assert metadata["allocated_url"] is None
