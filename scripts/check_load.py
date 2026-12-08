"""Воспроизводимая нагрузка на отдельный сервер и временную базу.

python scripts/check_load.py --output work/load-results.json
"""
import argparse
import asyncio
from contextlib import AsyncExitStack, closing
import json
import math
from pathlib import Path
import platform
import sys
import tempfile
import time

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx
from websockets.asyncio.client import connect as websocket_connect

from app.database import connect, init_db
from app.repositories.messages import add_message
from app.services.auth_service import register_user
from scripts.seed_rules import seed_rules
from scripts.verify_chat import local_server


def percentile95(values):
    return sorted(values)[max(0, math.ceil(0.95 * len(values)) - 1)]


async def measure(base, participants, count, rate):
    async with AsyncExitStack() as stack:
        clients, sockets = [], []
        for number in range(participants):
            client = await stack.enter_async_context(httpx.AsyncClient(
                base_url=base, timeout=10, trust_env=False,
            ))
            response = await client.post("/api/auth/login", json={
                "username": f"load_user_{number:02}", "password": "fictitious-load-password",
            })
            response.raise_for_status()
            clients.append(client)
            socket = await stack.enter_async_context(websocket_connect(
                base.replace("http://", "ws://") + "/ws", origin=base, proxy=None,
                additional_headers={"Cookie": f"session={client.cookies.get('session')}"},
            ))
            assert json.loads(await socket.recv())["type"] == "ready"
            sockets.append(socket)

        received = [set() for _ in sockets]
        sent_at, delivery = {}, []

        async def receive(index, socket):
            async for raw in socket:
                event = json.loads(raw)
                if event.get("type") == "message":
                    message = event["message"]
                    received[index].add(message["id"])
                    if index == participants - 1 and message["text"] in sent_at:
                        delivery.append(1000 * (time.perf_counter() - sent_at[message["text"]]))

        readers = [asyncio.create_task(receive(i, ws)) for i, ws in enumerate(sockets)]
        try:
            async def history(client):
                before = time.perf_counter()
                response = await client.get("/api/messages?limit=50")
                response.raise_for_status()
                assert len(response.json()["items"]) == 50
                return 1000 * (time.perf_counter() - before)

            history_ms = await asyncio.gather(*(history(client) for client in clients))
            samples, expected = [0.0] * count, set()
            sent_times = [0.0] * count
            started = time.perf_counter()

            async def publish(index):
                text = f"Нагрузочная проверка: сообщение {index + 1}"
                before = time.perf_counter()
                sent_times[index] = before - started
                sent_at[text] = before
                response = await clients[index % participants].post("/api/messages", json={"text": text})
                elapsed = 1000 * (time.perf_counter() - before)
                assert response.status_code == 201, response.text
                expected.add(response.json()["message"]["id"])
                samples[index] = round(elapsed, 3)

            publications = []
            try:
                for index in range(count):
                    await asyncio.sleep(max(0, started + index / rate - time.perf_counter()))
                    publications.append(asyncio.create_task(publish(index)))
                await asyncio.gather(*publications)
            finally:
                for task in publications:
                    if not task.done():
                        task.cancel()
                await asyncio.gather(*publications, return_exceptions=True)
            deadline = time.perf_counter() + 5
            while not all(expected <= items for items in received) and time.perf_counter() < deadline:
                await asyncio.sleep(0.05)
            assert all(expected <= items for items in received), "Не все клиенты получили все публикации"
            assert len(delivery) == count
            result = {
                "status": "passed", "python": platform.python_version(),
                "participants": participants, "rate_per_second": rate, "messages": count,
                "actual_rate_per_second": round((count - 1) / (sent_times[-1] - sent_times[0]), 3) if count > 1 else 0,
                "history_size": 50, "all_receivers_received_all": True,
                "send_p95_ms": round(percentile95(samples), 3),
                "send_max_ms": round(max(samples), 3),
                "history_p95_ms": round(percentile95(history_ms), 3),
                "delivery_p95_ms": round(percentile95(delivery), 3),
                "send_samples_ms": samples,
                "history_samples_ms": [round(value, 3) for value in history_ms],
                "delivery_samples_ms": [round(value, 3) for value in delivery],
            }
            assert result["send_p95_ms"] <= 2000 and result["history_p95_ms"] <= 2000
            return result
        finally:
            for reader in readers:
                reader.cancel()
            await asyncio.gather(*readers, return_exceptions=True)


def check_load(participants=20, messages=60, rate=5):
    with tempfile.TemporaryDirectory(prefix="tiho-load-") as folder:
        database = Path(folder) / "load.db"
        with closing(connect(database)) as conn:
            init_db(conn)
            rule_count = seed_rules(conn)
            for number in range(participants):
                register_user(conn, f"load_user_{number:02}", "fictitious-load-password", "fictitious-load-password")
            with conn:
                for number in range(50):
                    add_message(conn, 1, f"История для проверки: сообщение {number + 1}", False)
        with local_server(database, Path(folder) / "server.log") as base:
            result = asyncio.run(measure(base, participants, messages, rate))
        result["active_rules"] = rule_count
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("work/load-results.json"))
    args = parser.parse_args()
    result = check_load()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {key: value for key, value in result.items() if not key.endswith("samples_ms")}
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
