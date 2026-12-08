"""Локальная установка и запуск: python run.py [--no-browser]."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import venv
import webbrowser

from app.network import get_lan_ipv4_addresses

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def prepare_environment():
    if sys.version_info < (3, 12):
        raise SystemExit("Нужен Python 3.12 или новее. Рекомендуется Python 3.12.")
    if Path(sys.prefix).resolve() != VENV.resolve():
        if not PYTHON.is_file():
            print("Создаю локальное окружение .venv…", flush=True)
            venv.EnvBuilder(with_pip=True).create(VENV)
        return subprocess.call([str(PYTHON), str(ROOT / "run.py"), *sys.argv[1:]], cwd=ROOT)
    try:
        import fastapi
        import uvicorn
        import websockets
    except ImportError:
        print("Устанавливаю зависимости проекта…", flush=True)
        subprocess.run(
            [str(PYTHON), "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")],
            check=True, cwd=ROOT,
        )
    return None


def open_when_ready(url):
    for _ in range(80):
        try:
            with urllib.request.urlopen(url + "/api/health", timeout=0.5) as response:
                if response.status == 200:
                    webbrowser.open(url)
                    return
        except (urllib.error.URLError, OSError):
            time.sleep(0.15)


def port_number(value):
    try:
        port = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Порт должен быть целым числом от 1 до 65535")
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("Порт должен быть в диапазоне от 1 до 65535")
    return port


def parse_arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=port_number, default=8000)
    parser.add_argument("--no-browser", action="store_true")
    return parser.parse_args(argv)


def main():
    args = parse_arguments()
    os.chdir(ROOT)
    result = prepare_environment()
    if result is not None:
        return result
    import uvicorn

    url = f"http://{'127.0.0.1' if args.host == '0.0.0.0' else args.host}:{args.port}"
    print(f"\nТихо — чат с фильтрацией сообщений\nНа этом компьютере: {url}", flush=True)
    if args.host == "0.0.0.0":
        addresses = get_lan_ipv4_addresses()
        print("Для друзей в той же локальной сети:", flush=True)
        if addresses:
            for address in addresses:
                print(f"  http://{address}:{args.port}", flush=True)
        else:
            print(
                "  IPv4-адрес не найден автоматически. Выполните ipconfig и найдите IPv4 "
                "активного адаптера, затем откройте http://IPv4:" + str(args.port),
                flush=True,
            )
    print("Остановка: Ctrl+C\n", flush=True)
    if not args.no_browser:
        threading.Thread(target=open_when_ready, args=(url,), daemon=True).start()
    uvicorn.run("app.main:app", host=args.host, port=args.port, workers=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
