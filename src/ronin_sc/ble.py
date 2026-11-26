"""GATT enumeration only: no characteristic reads/writes or subscriptions.

Service discovery itself involves ATT requests performed by the OS.
An advertised name or UUID does not prove device identity.
"""
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path


class DiagnosticSession:
    def __init__(self, emit=lambda kind, payload: None, scanner=None, client_factory=None):
        if scanner is None or client_factory is None:
            from bleak import BleakClient, BleakScanner
            scanner = scanner or BleakScanner
            client_factory = client_factory or BleakClient
        self.scanner = scanner
        self.client_factory = client_factory
        self.emit = emit
        self.devices = {}
        self.client = None
        self.tilt_sample = None
        self.lock = asyncio.Lock()
        self.report = {"schema": 1, "model_verified": False, "motor_protocol_verified": False,
                       "mode": "gatt-enumeration-only", "advertisements": [], "services": []}

    async def scan(self):
        async with self.lock:
            if self.client is not None:
                raise RuntimeError("Сначала отключите устройство")
            self.emit("status", "Сканирование BLE (8 секунд)…")
            found = await self.scanner.discover(timeout=8, return_adv=True)
            self.devices = {d.address: d for d, a in found.values()}
            rows = [{"address": d.address, "name": a.local_name or d.name or "Без имени",
                     "rssi": a.rssi, "service_uuids": list(a.service_uuids),
                     "manufacturer_data": {str(k): bytes(v).hex() for k, v in a.manufacturer_data.items()},
                     "service_data": {k: bytes(v).hex() for k, v in a.service_data.items()}}
                    for d, a in found.values()]
            self.report["advertisements"] = rows
            self.emit("devices", rows)
            self.emit("status", f"Найдено BLE-устройств: {len(rows)}. Модель не проверена.")
            return rows

    def _lost(self, client):
        if client is self.client:
            self.client = None
            self.emit("connected", False)
            self.emit("status", "Связь потеряна. Автоподключение выключено.")

    async def connect(self, address):
        async with self.lock:
            if self.client is not None:
                raise RuntimeError("Уже подключено")
            if address not in self.devices:
                raise ValueError("Выберите устройство из последнего сканирования")
            self.report["services"] = []
            self.report["selected_address"] = address
            client = self.client_factory(self.devices[address], disconnected_callback=self._lost,
                                         timeout=15, winrt={"use_cached_services": False})
            self.client = client
            self.emit("status", "Подключение и обнаружение GATT…")
            try:
                async with asyncio.timeout(25):
                    await client.connect()
                    services = [{"uuid": s.uuid, "handle": s.handle,
                                 "description": s.description,
                                 "characteristics": [{"uuid": c.uuid, "handle": c.handle,
                                     "properties": list(c.properties),
                                     "descriptors": [{"uuid": d.uuid, "handle": d.handle}
                                                     for d in c.descriptors]}
                                     for c in s.characteristics]} for s in client.services]
                if self.client is not client or not client.is_connected:
                    raise ConnectionError("Соединение потеряно при обнаружении GATT")
                self.report["services"] = services
                self.emit("gatt", services)
                self.emit("connected", True)
                self.emit("status", "GATT обнаружен. Авторизация Ronin и моторы не проверены.")
            except BaseException:
                try:
                    await asyncio.wait_for(client.disconnect(), 5)
                except Exception as cleanup_error:
                    self.emit("status", f"Ошибка очистки соединения: {cleanup_error}")
                finally:
                    if self.client is client:
                        self.client = None
                    self.emit("connected", False)
                raise

    async def connect_saved(self, address):
        if self.client is not None:
            raise RuntimeError("Уже подключено")
        self.emit("status", "Ищу сохранённый Ronin…")
        device = await self.scanner.find_device_by_address(address, timeout=8)
        if device is None:
            raise ConnectionError("Сохранённый Ronin не найден. Проверьте питание и отключите планшет.")
        self.devices[address] = device
        await self.connect(address)

    async def disconnect(self):
        async with self.lock:
            client, self.client = self.client, None
            try:
                if client is not None:
                    await asyncio.wait_for(client.disconnect(), 5)
            finally:
                self.emit("connected", False)
                self.emit("status", "Диагностическое соединение закрыто.")

    def export(self, path):
        data = dict(self.report, exported_at=datetime.now(timezone.utc).isoformat())
        Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
