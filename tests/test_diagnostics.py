import asyncio
import ast
import json
from pathlib import Path
from types import SimpleNamespace as NS
import pytest
from ronin_sc.ble import DiagnosticSession
from ronin_sc.control import motor_command, UnverifiedProtocolError, preview_axes


class Scanner:
    @staticmethod
    async def discover(**kwargs):
        assert kwargs == {"timeout": 8, "return_adv": True}
        return {"id": (NS(address="AA", name="Unknown"), NS(local_name="Ronin?", rssi=-60,
                     service_uuids=[], manufacturer_data={1: b'\x01'}, service_data={}))}


class Client:
    instances = []
    fail = False

    def __init__(self, device, disconnected_callback, **kwargs):
        self.callback = disconnected_callback
        self.is_connected = False
        self.disconnected = False
        self.services = [NS(uuid="service", handle=1, description="Test", characteristics=[
            NS(uuid="char", handle=2, properties=["write"], descriptors=[NS(uuid="desc", handle=3)])])]
        self.instances.append(self)

    async def connect(self):
        self.is_connected = True
        if self.fail:
            raise ConnectionError("test failure")

    async def disconnect(self):
        self.is_connected = False
        self.disconnected = True
        self.callback(self)


def test_discovery_export_and_disconnect(tmp_path):
    async def scenario():
        events = []
        session = DiagnosticSession(lambda *e: events.append(e), Scanner, Client)
        await session.scan()
        await session.connect("AA")
        assert session.report["services"][0]["characteristics"][0]["descriptors"][0]["handle"] == 3
        assert session.report["model_verified"] is False
        session.export(tmp_path / "report.json")
        assert json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))["mode"] == "gatt-enumeration-only"
        await session.disconnect()
        assert session.client is None
        assert Client.instances[-1].disconnected
    asyncio.run(scenario())


def test_loss_disarms_and_stale_callback_ignored():
    async def scenario():
        events = []
        session = DiagnosticSession(lambda *e: events.append(e), Scanner, Client)
        await session.scan()
        await session.connect("AA")
        old = session.client
        old.callback(old)
        assert session.client is None
        assert ("connected", False) in events
        await session.connect("AA")
        old.callback(old)
        assert session.client is not None
        await session.disconnect()
    asyncio.run(scenario())


def test_failed_connect_cleans_up():
    class Broken(Client):
        fail = True
    async def scenario():
        session = DiagnosticSession(scanner=Scanner, client_factory=Broken)
        await session.scan()
        with pytest.raises(ConnectionError):
            await session.connect("AA")
        assert session.client is None
        assert Client.instances[-1].disconnected
    asyncio.run(scenario())


def test_unknown_device_rejected():
    async def scenario():
        session = DiagnosticSession(scanner=Scanner, client_factory=Client)
        with pytest.raises(ValueError):
            await session.connect("not-scanned")
    asyncio.run(scenario())


def test_saved_device_lookup_works_without_discovery_list():
    class LookupOnly:
        @staticmethod
        async def find_device_by_address(address, *, timeout):
            assert address == 'AA' and timeout == 8
            return NS(address='AA')

    async def scenario():
        session = DiagnosticSession(scanner=LookupOnly, client_factory=Client)
        await session.connect_saved('AA')
        assert session.report['selected_address'] == 'AA'
        assert session.report['advertisements'] == []
        await session.disconnect()

    asyncio.run(scenario())


def test_no_vendor_payload_writes_or_pairing_in_application():
    forbidden = {"write_gatt_char", "write_gatt_descriptor", "read_gatt_descriptor", "pair"}
    for path in Path("src/ronin_sc").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        allowed = {"write_gatt_char"} if path.name in {"stand.py", "atti.py", "settings.py", "position.py", "route.py"} else set()
        assert not [n for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr in forbidden - allowed]


def test_commands_always_rejected_and_preview_limited():
    with pytest.raises(UnverifiedProtocolError):
        motor_command(1, 1)
    x, y = preview_axes(100, 100, 10)
    assert (x*x + y*y)**.5 == pytest.approx(.1)
    assert preview_axes(float('nan'), 1, 10) == (0, 0)
    assert preview_axes(1, 0, -1) == (0, 0)
