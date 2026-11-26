import asyncio
from types import SimpleNamespace as NS
import pytest
from ronin_sc.probe import observe, uuid


class Client:
    def __init__(self):
        self.read = []
        self.on = []
        self.off = []
        self.services = [NS(characteristics=[
            NS(uuid=uuid("2a00"), handle=1, properties=["read"], descriptors=[]),
            NS(uuid=uuid("fff5"), handle=2, properties=["read", "write-without-response"], descriptors=[]),
            NS(uuid=uuid("fff3"), handle=3, properties=["notify"], descriptors=[]),
            NS(uuid=uuid("fff4"), handle=4, properties=["notify"], descriptors=[NS(uuid=uuid("2902"))])])]

    async def read_gatt_char(self, c):
        self.read.append(c.uuid)
        return b"RONIN_SC"

    async def start_notify(self, c, callback):
        self.on.append(c.uuid)
        callback(c, b"test")

    async def stop_notify(self, c):
        self.off.append(c.uuid)


def test_standard_reads_only():
    client = Client()
    report = asyncio.run(observe(client))
    assert client.read == [uuid("2a00")]
    assert not client.on
    assert report["reads"][0]["text"] == "RONIN_SC"


def test_notify_requires_cccd_and_cleans_up():
    client = Client()
    report = asyncio.run(observe(client, .001))
    assert client.on == client.off == [uuid("fff4")]
    assert report["notifications"][0]["hex"] == b"test".hex()
    assert report["payload_writes"] == 0


def test_observation_time_bounded():
    with pytest.raises(ValueError):
        asyncio.run(observe(Client(), 31))
