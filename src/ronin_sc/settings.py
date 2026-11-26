"""Read and encode Pan/Tilt settings for the observed Ronin-SC profile."""

import asyncio
import secrets
import struct

from .atti import read_telemetry
from .stand import command_frame, stand_channel


FIELDS = {
    0x4D: ('tilt_smoothing', 30),
    0x4E: ('pan_smoothing', 30),
    0x50: ('tilt_speed', 100),
    0x51: ('pan_speed', 100),
}


def decode_settings(frame):
    if (frame['command_set'], frame['command_id']) != (4, 0x10):
        return None
    payload = bytes.fromhex(frame['payload_hex'])
    if payload[:4] != b'\x01\x48\x01\x02' or (len(payload) - 4) % 4:
        return None
    result = {}
    for offset in range(4, len(payload), 4):
        key, size = payload[offset:offset + 2]
        if size != 2:
            return None
        if key in FIELDS:
            name, maximum = FIELDS[key]
            value = int.from_bytes(payload[offset + 2:offset + 4], 'little')
            if name in result or value > maximum:
                return None
            result[name] = value
    return result if len(result) == len(FIELDS) else None


async def read_settings(session, address):
    return await read_telemetry(session, address, decode_settings)


def settings_frame(sequence, name, value):
    for key, (field, maximum) in FIELDS.items():
        if field == name:
            if type(value) is not int or not 0 <= value <= maximum:
                raise ValueError(f'{name}: допустимы целые значения 0–{maximum}')
            payload = bytes([0x48, 1, 2, key, 2]) + struct.pack('<H', value)
            return command_frame(sequence, 0x0f, payload)
    raise ValueError(f'Неизвестный параметр: {name}')


async def apply_settings(session, address, baseline, requested):
    client, _, channel = stand_channel(session, address)
    current = await read_settings(session, address)
    if current != baseline:
        return current, 'Профиль изменился с момента чтения. Проверьте значения и повторите.'

    sequence = secrets.randbelow(65536)
    changes = [settings_frame((sequence + index) & 0xffff, field, value)
               for index, (field, value) in enumerate(requested.items()) if current[field] != value]
    if not changes:
        return current, 'Настройки уже совпадают.'

    write_error = None
    try:
        for packet in changes:
            if session.client is not client or not client.is_connected:
                raise ConnectionError('Связь потеряна')
            await asyncio.wait_for(client.write_gatt_char(channel, packet, response=False), .5)
            await asyncio.sleep(.4)
    except Exception as error:
        write_error = error

    try:
        observed = await read_settings(session, address)
    except Exception as error:
        cause = f' Ошибка записи: {write_error}.' if write_error else ''
        raise RuntimeError(f'Итог записи неизвестен. Считайте профиль повторно.{cause}') from error
    if write_error:
        return observed, f'Запись прервана: {write_error}. Показаны считанные значения.'
    if observed != requested:
        return observed, 'Ronin вернул другие значения. Показан фактический профиль.'
    return observed, 'Настройки применены и подтверждены повторным чтением.'
