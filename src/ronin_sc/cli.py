import argparse
import asyncio
from .ble import DiagnosticSession


async def run(args):
    session = DiagnosticSession(lambda kind, value: print(kind, value))
    try:
        await session.scan()
        if args.address:
            await session.connect(args.address)
    finally:
        await session.disconnect()
        session.export(args.output)


def main():
    parser = argparse.ArgumentParser(description="BLE/GATT диагностика без команд моторам")
    parser.add_argument("--address", help="Адрес из сканирования; без него только сканирование")
    parser.add_argument("--output", default="ble-report.json")
    args = parser.parse_args()
    try:
        asyncio.run(run(args))
    except Exception as error:
        parser.exit(1, f"Ошибка BLE: {error}\n")


if __name__ == "__main__":
    main()
