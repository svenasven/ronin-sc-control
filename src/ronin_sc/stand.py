"""Bounded movement on the physical Ronin verified in this workspace."""
import asyncio
import math
import secrets
import struct

from .analyze import Decoder, crc
from .notifications import notifications

# Use only the R18 explicitly configured by this Windows user.
import os
import re
from PySide6.QtCore import QSettings

def configured_address():
    saved = QSettings('RoninSC', 'RoninControl').value('last_ronin', '', type=str)
    address = os.environ.get('RONIN_SC_ADDRESS', saved).strip().upper()
    return address if re.fullmatch(r'(?:[0-9A-F]{2}:){5}[0-9A-F]{2}', address) else ''

ADDRESS = configured_address()
SERVICE = '0000fff0-0000-1000-8000-00805f9b34fb'
CHARACTERISTIC = '0000fff5-0000-1000-8000-00805f9b34fb'
NOTIFY = '0000fff4-0000-1000-8000-00805f9b34fb'
OFFSETS = {'right': (170, 0), 'left': (-268, 0), 'down': (0, -152), 'up': (0, 356)}


# User-selected endpoints measured via ATTI on this R18 (degrees).
TILT_MIN, TILT_MAX = -52.8, 92.1
TILT_FEEDBACK_TIMEOUT = 1.5


def check_tilt_ticks(value):
    if not TILT_MIN * 10 <= value <= TILT_MAX * 10:
        raise ValueError('Tilt вне рабочего диапазона установки: от −52,8° до +92,1°')


def guarded_tilt(session, client, tilt, now):
    sample = getattr(session, 'tilt_sample', None)
    if sample is None:
        return 0
    source, when, angle = sample
    if source is not client or now - when > TILT_FEEDBACK_TIMEOUT or not math.isfinite(angle):
        return 0
    if tilt > 0 and angle >= TILT_MAX or tilt < 0 and angle <= TILT_MIN:
        return 0
    return tilt


def dual_axis_offsets(x, y):
    """Map the screen stick to bounded, proportional Pan and Tilt commands."""
    if not math.isfinite(x) or not math.isfinite(y):
        return 0, 0
    radius = math.hypot(x, y)
    if radius <= .15:
        return 0, 0
    gain = (min(radius, 1) - .15) / (.85 * radius)
    return round(x * gain * 170), round(-y * gain * 152)


def joystick_direction(x, y):
    if max(abs(x), abs(y)) < .35:
        return None
    if abs(x) >= abs(y):
        return 'right' if x > 0 else 'left'
    return 'down' if y > 0 else 'up'


ROLL_STEPS = {-2: -485, -1: -129, 0: 0, 1: 132, 2: 335}


def joystick_frame(sequence, pan=0, tilt=0, roll=0):
    if roll not in ROLL_STEPS.values() or (roll and (pan or tilt)):
        raise ValueError('Недопустимая команда Roll')
    if (type(pan) is not int or type(tilt) is not int
            or (pan, tilt) not in OFFSETS.values() and not (-170 <= pan <= 170 and -152 <= tilt <= 152)):
        raise ValueError('Отклонение джойстика вне диапазона')
    payload = struct.pack('<HHH', 1024 + tilt, 1024 + roll, 1024 + pan) + b'\0\0\x02'
    return command_frame(sequence, 0x01, payload)


def command_frame(sequence, command, payload):
    header = bytes([0x55, 13 + len(payload), 0x04])
    packet = (header + bytes([crc(header, 0x77, 0x8c)]) + b'\x02\x04'
              + struct.pack('<H', sequence) + bytes([0x40, 0x04, command]) + payload)
    return packet + struct.pack('<H', crc(packet, 0x3692, 0x8408))


def stand_channel(session, address):
    if not ADDRESS or address != ADDRESS:
        raise ValueError('Стендовый режим доступен только для проверенного Ronin')
    client = session.client
    if client is None or not client.is_connected or client.address.upper() != ADDRESS:
        raise ConnectionError('Нет связи с проверенным Ronin')
    service = client.services.get_service(SERVICE)
    char = service.get_characteristic(CHARACTERISTIC) if service else None
    if char is None or 'write-without-response' not in char.properties:
        raise RuntimeError('Характеристика управления FFF5 недоступна')
    return client, service, char


async def center(session, address, stop):
    client, service, char = stand_channel(session, address)
    notify = service.get_characteristic(NOTIFY)
    if notify is None or 'notify' not in notify.properties:
        raise RuntimeError('Характеристика ответа FFF4 недоступна')
    seq = secrets.randbelow(65536)
    reply = asyncio.get_running_loop().create_future()
    decoder = Decoder()

    def receive(_, data):
        for frame in decoder.feed(data):
            if (frame['sequence'] == seq and frame['command_set'] == 4
                    and frame['command_id'] == 0x4c and frame['flags_raw'] & 0x80
                    and frame['sender_raw'] == 4 and frame['receiver_raw'] == 2 and not reply.done()):
                reply.set_result(frame['payload_hex'])

    if stop.is_set():
        return
    async with notifications(session, client, notify, receive):
        if stop.is_set():
            return
        if session.client is not client or not client.is_connected:
            raise ConnectionError('Связь потеряна до отправки команды')
        await asyncio.wait_for(client.write_gatt_char(char, command_frame(seq, 0x4c, b'\xfe\x01'), response=False), .5)
        try:
            status = await asyncio.wait_for(reply, 2)
        except TimeoutError:
            session.emit('status', 'Ответ на центрирование не получен. Проверьте положение Ronin.')
        else:
            message = ('Ronin подтвердил приём команды. Проверьте положение осей.' if status == '00'
                       else f'Ответ Ronin на центрирование: {status}. Проверьте положение осей.')
            session.emit('status', message)


async def pulse(session, address, direction, stop, *, hold=False, axes=None, roll_step=None):
    client, _, char = stand_channel(session, address)
    sequence = secrets.randbelow(65536)

    async def send(pan=0, tilt=0, roll=0):
        nonlocal sequence
        if session.client is not client or not client.is_connected:
            raise ConnectionError('Связь потеряна')
        await asyncio.wait_for(client.write_gatt_char(char, joystick_frame(sequence, pan, tilt, roll), response=False), .5)
        sequence = (sequence + 1) & 0xffff

    if stop.is_set():
        return
    await send()
    try:
        await asyncio.wait_for(stop.wait(), .2)
        return
    except TimeoutError:
        if stop.is_set():
            return
    try:
        while not stop.is_set():
            roll = 0
            if roll_step is not None:
                offsets = (0, 0)
                wanted = ROLL_STEPS[roll_step()]
                sample = getattr(session, 'roll_sample', None)
                if sample and sample[0] is client and asyncio.get_running_loop().time() - sample[1] <= TILT_FEEDBACK_TIMEOUT:
                    if (wanted > 0 and sample[2] < 30) or (wanted < 0 and sample[2] > -30):
                        roll = wanted
            else:
                offsets = axes() if axes is not None else OFFSETS[direction]
            if not hold and offsets == (0, 0) and not roll:
                break
            pan, tilt = offsets
            await send(pan, guarded_tilt(session, client, tilt, asyncio.get_running_loop().time()), roll)
            try:
                await asyncio.wait_for(stop.wait(), .2)
                break
            except TimeoutError:
                if not hold:
                    break
    finally:
        await send()
    session.emit('status', 'Движение завершено, нейтраль отправлена')
