"""Read attitude using the telemetry request observed on firmware 1.6.0.50."""
import asyncio
import secrets
import struct

from .analyze import Decoder, attitude, crc
from .notifications import notifications
from .stand import NOTIFY, stand_channel


def request_frame(sequence):
    header = bytes.fromhex('552104')
    packet = (header + bytes([crc(header, 0x77, 0x8c)]) + b'\x02\xe5'
              + struct.pack('<H', sequence) + bytes.fromhex('0004126624c01d00001c1051010000000c00005000f103'))
    return packet + struct.pack('<H', crc(packet, 0x3692, 0x8408))


async def read_attitude(session, address):
    return await read_telemetry(session, address, attitude)


async def read_telemetry(session, address, decode):
    client, service, char = stand_channel(session, address)
    notify = service.get_characteristic(NOTIFY)
    if notify is None or 'notify' not in notify.properties:
        raise RuntimeError('Уведомления FFF4 недоступны')
    reply = asyncio.get_running_loop().create_future()
    decoder = Decoder()

    def receive(_, value):
        for frame in decoder.feed(value):
            result = decode(frame)
            if result is not None and not reply.done():
                if decode is attitude and client is session.client:
                    now = asyncio.get_running_loop().time()
                    session.tilt_sample = (client, now, result['tilt'])
                    session.roll_sample = (client, now, result['roll'])
                reply.set_result(result)

    async with notifications(session, client, notify, receive):
        if session.client is not client or not client.is_connected:
            raise ConnectionError('Связь потеряна до запроса ATTI')
        await asyncio.wait_for(client.write_gatt_char(char, request_frame(secrets.randbelow(65536)), response=False), .5)
        return await asyncio.wait_for(reply, 3)


async def watch_attitude(session, address, emit):
    client, service, _ = stand_channel(session, address)
    notify = service.get_characteristic(NOTIFY)
    if notify is None or 'notify' not in notify.properties:
        raise RuntimeError('Уведомления FFF4 недоступны')

    def keep_subscription(*_):
        pass

    async with notifications(session, client, notify, keep_subscription):
        while session.client is client and client.is_connected:
            try:
                angles = await read_attitude(session, address)
            except (TimeoutError, ConnectionError):
                if session.client is not client or not client.is_connected:
                    break
                emit('atti_stale', None)
            else:
                emit('atti', angles)
            await asyncio.sleep(.2)
