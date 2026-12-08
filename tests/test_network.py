import socket
from unittest.mock import Mock

import pytest
import uvicorn

from app.network import get_lan_ipv4_addresses
import run


def address_entry(address):
    return (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (address, 0))


def test_lan_addresses_exclude_non_lan_and_duplicates(monkeypatch):
    lookup = Mock(return_value=[
        address_entry("192.168.1.25"), address_entry("192.168.1.25"),
        address_entry("10.0.0.12"), address_entry("127.0.0.1"),
        address_entry("169.254.1.5"), address_entry("0.0.0.0"),
        address_entry("224.0.0.1"), address_entry("255.255.255.255"),
        address_entry("not-an-ip"),
    ])
    monkeypatch.setattr(socket, "gethostname", lambda: "test-computer")
    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    assert get_lan_ipv4_addresses() == ["10.0.0.12", "192.168.1.25"]
    lookup.assert_called_once_with(
        "test-computer", None, family=socket.AF_INET, type=socket.SOCK_STREAM
    )


def test_lan_lookup_failure_is_handled(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", Mock(side_effect=socket.gaierror("unavailable")))
    assert get_lan_ipv4_addresses() == []


@pytest.mark.parametrize("port", [1, 8000, 65535])
def test_valid_port_boundaries(port):
    assert run.parse_arguments(["--port", str(port)]).port == port


@pytest.mark.parametrize("port", ["0", "-1", "65536", "abc", "1.5"])
def test_invalid_port_rejected_before_environment_or_server(monkeypatch, capsys, port):
    prepare = Mock()
    start = Mock()
    monkeypatch.setattr(run, "prepare_environment", prepare)
    monkeypatch.setattr(uvicorn, "run", start)
    monkeypatch.setattr(run.sys, "argv", ["run.py", "--port", port, "--no-browser"])
    with pytest.raises(SystemExit) as error:
        run.main()
    assert error.value.code == 2
    assert "от 1 до 65535" in capsys.readouterr().err
    prepare.assert_not_called()
    start.assert_not_called()


def test_network_start_prints_lan_urls_and_opens_browser_on_loopback(monkeypatch, capsys):
    start = Mock()
    thread = Mock()
    monkeypatch.chdir(run.ROOT)
    monkeypatch.setattr(run, "prepare_environment", lambda: None)
    monkeypatch.setattr(run, "get_lan_ipv4_addresses", lambda: ["192.168.1.25", "10.0.0.12"])
    monkeypatch.setattr(run.sys, "argv", ["run.py", "--host", "0.0.0.0", "--port", "8088"])
    monkeypatch.setattr(uvicorn, "run", start)
    monkeypatch.setattr(run.threading, "Thread", thread)
    assert run.main() == 0
    output = capsys.readouterr().out
    assert "На этом компьютере: http://127.0.0.1:8088" in output
    assert "Для друзей в той же локальной сети:" in output
    assert "http://192.168.1.25:8088" in output
    assert "http://10.0.0.12:8088" in output
    friends_section = output.split("Для друзей в той же локальной сети:", 1)[1]
    assert "127.0.0.1" not in friends_section and "0.0.0.0" not in friends_section
    thread.assert_called_once_with(target=run.open_when_ready, args=("http://127.0.0.1:8088",), daemon=True)
    thread.return_value.start.assert_called_once_with()
    start.assert_called_once_with("app.main:app", host="0.0.0.0", port=8088, workers=1)


def test_network_start_falls_back_to_ipconfig(monkeypatch, capsys):
    monkeypatch.chdir(run.ROOT)
    monkeypatch.setattr(run, "prepare_environment", lambda: None)
    monkeypatch.setattr(run, "get_lan_ipv4_addresses", lambda: [])
    monkeypatch.setattr(run.sys, "argv", ["run.py", "--host", "0.0.0.0", "--no-browser"])
    monkeypatch.setattr(uvicorn, "run", Mock())
    assert run.main() == 0
    assert "ipconfig" in capsys.readouterr().out


def test_default_start_stays_local_without_lan_lookup(monkeypatch, capsys):
    start = Mock()
    lookup = Mock()
    monkeypatch.chdir(run.ROOT)
    monkeypatch.setattr(run, "prepare_environment", lambda: None)
    monkeypatch.setattr(run, "get_lan_ipv4_addresses", lookup)
    monkeypatch.setattr(run.sys, "argv", ["run.py", "--no-browser"])
    monkeypatch.setattr(uvicorn, "run", start)
    assert run.main() == 0
    assert "На этом компьютере: http://127.0.0.1:8000" in capsys.readouterr().out
    lookup.assert_not_called()
    start.assert_called_once_with("app.main:app", host="127.0.0.1", port=8000, workers=1)
