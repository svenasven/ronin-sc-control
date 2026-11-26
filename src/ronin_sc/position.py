"""Encode absolute Pan/Tilt positions."""
import asyncio
import secrets
import struct

from .atti import read_attitude
from .route import angle_ticks
from .stand import check_tilt_ticks, command_frame, stand_channel


def pan_frame(sequence, target):
    return combined_frame(sequence, target, 0)


def tilt_frame(sequence, target):
    return combined_frame(sequence, 0, target)


def combined_frame(sequence, pan, tilt):
    if any(type(value) is not int or not -32768 <= value <= 32767 for value in (pan, tilt)):
        raise ValueError('Угол не помещается в поле координаты Ronin')
    check_tilt_ticks(tilt)
    return command_frame(sequence, 0x14, struct.pack('<hhhBB', pan, 0, tilt, 5, 20))


def nearby_target(current, saved):
    target = angle_ticks(saved['pan'])
    return None if target == angle_ticks(current['pan']) else target


def position_target(current, saved):
    pan, tilt = (angle_ticks(saved[axis]) for axis in ('pan', 'tilt'))
    if (pan, tilt) == tuple(angle_ticks(current[axis]) for axis in ('pan', 'tilt')):
        return None
    if tilt == 0:
        return 'pan', pan
    if pan == 0:
        return 'tilt', tilt
    return 'both', (pan, tilt)


async def recall_position(session, address, saved, stop):
    client, _, channel = stand_channel(session, address)
    if stop.is_set():
        return None, 'Переход отменён'
    current = await read_attitude(session, address)
    destination = position_target(current, saved)
    if stop.is_set():
        return current, 'Переход отменён'
    if destination is None:
        return current, 'Ronin уже у сохранённой позиции'
    axis, target = destination
    if session.client is not client or not client.is_connected:
        raise ConnectionError('Связь потеряна до отправки команды')
    sequence = secrets.randbelow(65536)
    if axis == 'both':
        packet = combined_frame(sequence, *target)
        expected = dict(zip(('pan', 'tilt'), target))
    else:
        encoder = pan_frame if axis == 'pan' else tilt_frame
        packet = encoder(sequence, target)
        expected = {axis: target}
    await asyncio.wait_for(client.write_gatt_char(channel, packet, response=False), .5)
    await asyncio.sleep(2)
    observed = await read_attitude(session, address)
    label = 'Pan и Tilt' if axis == 'both' else axis.title()
    if all(abs(round(observed[name] * 10) - value) <= 2 for name, value in expected.items()):
        return observed, f'Позиция {label} подтверждена по ATTI'
    return observed, f'Цель {label} не подтверждена. Показаны фактические углы.'
