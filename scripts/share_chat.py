"""Ручной временный публичный чат; --check проверяет только готовность файлов."""

import argparse
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parent.parent
PUBLIC_DB = ROOT / "data" / "public" / "chat.db"
URL_PATTERN = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com\b")


def now():
    return datetime.now(timezone.utc).isoformat()


def port_number(value):
    try:
        port = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Порт должен быть целым числом") from None
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("Порт должен быть от 1 до 65535")
    return port


def preflight():
    if any(importlib.util.find_spec(name) is None for name in ("uvicorn", "fastapi", "websockets")):
        raise RuntimeError("Не найдены зависимости. Сначала запустите start.cmd.")
    executable = shutil.which("cloudflared")
    if not executable:
        fallback = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        fallback = fallback / "cloudflared" / "cloudflared.exe"
        if fallback.is_file():
            executable = str(fallback)
    if not executable:
        raise RuntimeError("cloudflared не найден. Нужна его отдельная ручная установка.")
    return executable


def healthy(url):
    try:
        with urllib.request.urlopen(url + "/api/health", timeout=3) as response:
            payload = json.loads(response.read(8192))
            return response.status == 200 and isinstance(payload, dict) and payload.get("status") == "ok"
    except (OSError, urllib.error.URLError, ValueError):
        return False


def wait_for(check, children, seconds, description):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if any(child.poll() is not None for child in children):
            raise RuntimeError("Сервер или туннель завершился. Подробности в журналах сеанса.")
        value = check()
        if value and all(child.poll() is None for child in children):
            return value
        time.sleep(0.5)
    raise RuntimeError("Истекло время ожидания: " + description)


def save_metadata(session, metadata):
    metadata["updated_at"] = now()
    text = json.dumps(metadata, ensure_ascii=False, indent=2) + "\n"
    (session / "session.json").write_text(text, encoding="utf-8")
    (ROOT / "work" / "public-share.json").write_text(text, encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Без запуска, сети и изменения данных")
    parser.add_argument("--port", type=port_number, default=8010)
    args = parser.parse_args(argv)
    try:
        cloudflared = preflight()
    except (OSError, RuntimeError) as error:
        print("Ошибка: " + str(error), flush=True)
        return 1
    if args.check:
        print(f"Проверка пройдена. Python: {sys.executable}\ncloudflared: {cloudflared}")
        print(f"Порт: {args.port}. Отдельная база при ручном запуске: {PUBLIC_DB}")
        print("Процессы не запускались, сетевых запросов и обращения к БД не было.")
        return 0

    session = ROOT / "work" / ("public-share-" + uuid.uuid4().hex)
    local_url = f"http://127.0.0.1:{args.port}"
    children, logs = [], []
    metadata = {"session": session.name, "started_at": now(), "status": "starting",
                "database": str(PUBLIC_DB), "port": args.port, "pids": {},
                "log_directory": str(session), "allocated_url": None, "verified_ready": False}
    result = 0

    def start(name, command, env=None):
        log = (session / (name + ".log")).open("w", encoding="utf-8")
        logs.append(log)
        child = subprocess.Popen(command, cwd=ROOT, env=env, shell=False, stdout=log,
                                 stderr=subprocess.STDOUT,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        children.append(child)
        metadata["pids"][name] = child.pid
        save_metadata(session, metadata)

    try:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", args.port))
        session.mkdir(parents=True)
        PUBLIC_DB.parent.mkdir(parents=True, exist_ok=True)
        print(f"Журналы: {session}\nБаза публичного чата: {PUBLIC_DB}", flush=True)
        environment = os.environ.copy()
        environment["TOXIC_CHAT_DB"] = str(PUBLIC_DB)
        start("server", [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                         "--port", str(args.port), "--workers", "1", "--proxy-headers",
                         "--forwarded-allow-ips", "127.0.0.1", "--no-server-header"], environment)
        wait_for(lambda: healthy(local_url), children, 90, "запуск локального сервера")
        start("tunnel", [cloudflared, "tunnel", "--url", local_url,
                         "--protocol", "http2", "--no-autoupdate"])

        def allocated_url():
            match = URL_PATTERN.search((session / "tunnel.log").read_text(encoding="utf-8", errors="replace"))
            return match.group() if match else None

        url = wait_for(allocated_url, children, 90, "выделение адреса Cloudflare")
        metadata.update(status="allocated", allocated_url=url)
        save_metadata(session, metadata)
        print(f"Адрес выделен, доступность ещё проверяется: {url}", flush=True)
        wait_for(lambda: healthy(url), children, 90, "проверка публичного HTTPS-адреса")
        metadata.update(status="ready", verified_ready=True, ready_verified_at=now())
        save_metadata(session, metadata)
        print(f"Чат доступен: {url}\nОставьте окно открытым. Остановка: Ctrl+C.", flush=True)
        while True:
            if any(child.poll() is not None for child in children):
                raise RuntimeError("Сервер или туннель остановился. Смотрите журналы сеанса.")
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nОстанавливаю свой сервер и туннель…", flush=True)
    except Exception as error:
        result = 1
        metadata["error"] = str(error)
        print("Ошибка: " + str(error), flush=True)
    finally:
        for child in reversed(children):
            try:
                if child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired) as error:
                print(f"Не удалось завершить свой процесс {child.pid}: {error}", flush=True)
                result = 1
        for log in logs:
            log.close()
        metadata.update(status="error" if result else "stopped", verified_ready=False, stopped_at=now())
        if session.is_dir():
            try:
                save_metadata(session, metadata)
            except OSError as error:
                print("Не удалось сохранить итог сеанса: " + str(error), flush=True)
                result = 1
    return result


if __name__ == "__main__":
    raise SystemExit(main())
