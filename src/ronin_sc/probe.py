"""Opt-in diagnostic probe. No vendor payload writes or authentication attempts."""
import argparse
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
import time

from .ble import DiagnosticSession


def uuid(short):
    return f"0000{short}-0000-1000-8000-00805f9b34fb"


READ_ALLOWLIST = {uuid(v) for v in ("2a00", "2a24", "2a26", "2a27", "2a29")}
NOTIFY_ALLOWLIST = {uuid("fff3"), uuid("fff4")}


async def observe(client, seconds=0):
    if not 0 <= seconds <= 30:
        raise ValueError("Длительность должна быть от 0 до 30 секунд")
    result = {"started_at": datetime.now(timezone.utc).isoformat(), "reads": [],
              "subscriptions": [], "notifications": [], "payload_writes": 0,
              "notification_bytes": 0, "dropped_notifications": 0}
    chars = [c for s in client.services for c in s.characteristics]
    for char in chars:
        if char.uuid.lower() not in READ_ALLOWLIST or "read" not in char.properties:
            continue
        row = {"uuid": char.uuid, "handle": char.handle}
        try:
            value = bytes(await asyncio.wait_for(client.read_gatt_char(char), 5))
            row.update(hex=value.hex(), text=value.decode("utf-8", errors="replace"))
        except Exception as error:
            row["error"] = f"{type(error).__name__}: {error}"
        result["reads"].append(row)
    if not seconds:
        return result
    started = time.monotonic()
    subscribed = []

    def receive(char, value):
        if len(result["notifications"]) >= 512 or result["notification_bytes"] + len(value) > 65536:
            result["dropped_notifications"] += 1
            return
        result["notification_bytes"] += len(value)
        result["notifications"].append({"elapsed": round(time.monotonic()-started, 4),
            "uuid": char.uuid, "handle": char.handle, "hex": bytes(value).hex()})

    try:
        for char in chars:
            if (char.uuid.lower() not in NOTIFY_ALLOWLIST or "notify" not in char.properties
                    or not any(d.uuid.lower() == uuid("2902") for d in char.descriptors)):
                continue
            row = {"uuid": char.uuid, "handle": char.handle}
            try:
                await asyncio.wait_for(client.start_notify(char, receive), 5)
                subscribed.append(char)
                row["enabled"] = True
            except Exception as error:
                row["error"] = f"{type(error).__name__}: {error}"
            result["subscriptions"].append(row)
        await asyncio.sleep(seconds)
    finally:
        for char in reversed(subscribed):
            try:
                await asyncio.wait_for(client.stop_notify(char), 5)
            except Exception as error:
                result.setdefault("cleanup_errors", []).append(str(error))
    return result


async def run(args):
    session = DiagnosticSession(lambda kind, value: print(value, flush=True) if kind == "status" else None)
    session.report["mode"] = "standard-reads-and-notifications" if args.listen else "standard-reads"
    try:
        await session.scan()
        await session.connect(args.address)
        result = await observe(session.client, args.listen)
        session.report["probe"] = result
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    finally:
        try:
            await session.disconnect()
        finally:
            session.export(args.output)


def main():
    parser = argparse.ArgumentParser(description="Стандартные чтения и ограниченное наблюдение BLE")
    parser.add_argument("--address", required=True)
    parser.add_argument("--output", default="probe-report.json", type=Path)
    parser.add_argument("--listen", type=int, default=0, choices=range(0, 31), metavar="0..30",
                        help="Включить notify через стандартную запись CCCD, без vendor payload")
    args = parser.parse_args()
    try:
        asyncio.run(run(args))
    except Exception as error:
        parser.exit(1, f"Ошибка: {error}\n")


if __name__ == "__main__":
    main()
