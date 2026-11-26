"""Encode two-point Motion Control requests observed on Ronin-SC 1.6.0.50."""
import asyncio
from dataclasses import dataclass
import secrets
import struct

from .atti import read_attitude
from .stand import check_tilt_ticks, pulse, command_frame, stand_channel


MAX_WAYPOINTS = 10


@dataclass(frozen=True)
class Waypoint:
    pan: float
    tilt: float
    roll: float
    duration: int = 8
    pause: int = 2

    @property
    def angles(self):
        return {'pan': self.pan, 'tilt': self.tilt, 'roll': self.roll}


def angle_ticks(degrees):
    """Encode a captured ATTI angle in the signed 16-bit route field."""
    if type(degrees) not in (int, float) or not -3276.8 <= degrees <= 3276.7:
        raise ValueError('Угол не помещается в поле координаты Ronin')
    return round(degrees * 10)


def route_frame(sequence, start_pan, target_pan, move_ticks, dwell_ticks, *, start_tilt=0, target_tilt=0):
    if any(type(value) is not int or not -32768 <= value <= 32767
           for value in (start_pan, start_tilt, target_pan, target_tilt)):
        raise ValueError('Угол не помещается в поле координаты Ronin')
    if not 0 < move_ticks <= 100 or not 0 <= dwell_ticks <= 50:
        raise ValueError('Время вне пределов стендового маршрута')
    check_tilt_ticks(start_tilt)
    check_tilt_ticks(target_tilt)
    points = struct.pack('<10h', 0, dwell_ticks, 0, start_tilt, start_pan,
                        move_ticks, dwell_ticks, 0, target_tilt, target_pan)
    return command_frame(sequence, 0x62, b'\x02\x02' + points)


def route_stop_frame(sequence):
    return command_frame(sequence, 0x62, b'\x06')


def validate_points(first, second):
    start, target = (tuple(angle_ticks(point[axis]) for axis in ('pan', 'tilt')) for point in (first, second))
    check_tilt_ticks(start[1])
    check_tilt_ticks(target[1])
    return start, target


def separation_ticks(observed, target):
    pan = angle_ticks(observed['pan']) - angle_ticks(target['pan'])
    tilt = angle_ticks(observed['tilt']) - angle_ticks(target['tilt'])
    return max(abs((pan + 1800) % 3600 - 1800), abs(tilt))


def at_point(observed, target):
    return separation_ticks(observed, target) <= 3


def waypoint_limit(start, target, tolerance):
    # A stationary gimbal must not pass a short leg solely due to a generous tolerance.
    return max(3, min(round(tolerance * 10), separation_ticks(start, target) // 2))


async def confirm_waypoint(session, address, angles, target, stop, limit):
    # A motor-stop acknowledgement can precede the settled telemetry sample.
    for _ in range(5):
        if angles is None or separation_ticks(angles, target) <= limit or stop.is_set():
            break
        try:
            await asyncio.wait_for(stop.wait(), .2)
            break
        except TimeoutError:
            angles = await read_attitude(session, address)
    return angles


async def follow_route(session, address, first, second, duration, pause, stop):
    client, _, channel = stand_channel(session, address)
    if stop.is_set():
        return None, 'Маршрут отменён до запуска'
    current = await read_attitude(session, address)
    if stop.is_set():
        return current, 'Маршрут отменён до запуска'
    from_current = first is None
    if from_current:
        first = current
    (start_pan, start_tilt), (target_pan, target_tilt) = validate_points(first, second)
    if not at_point(current, first):
        current, message = await follow_route(session, address, None, first, duration, 0, stop)
        if stop.is_set() or current is None or not at_point(current, first):
            return current, message
    if (start_pan, start_tilt) == (target_pan, target_tilt):
        if pause and not from_current:
            try:
                await asyncio.wait_for(stop.wait(), 2 * pause)
            except TimeoutError:
                pass
        return current, 'Маршрут остановлен.' if stop.is_set() else 'Ronin уже у сохранённой позиции'
    sequence = secrets.randbelow(65536)
    packet = route_frame(sequence, start_pan, target_pan, duration * 10, pause * 10,
                         start_tilt=start_tilt, target_tilt=target_tilt)

    async def send(payload):
        if session.client is not client or not client.is_connected:
            raise ConnectionError('Связь потеряна. Остановку маршрута нельзя подтвердить.')
        await asyncio.wait_for(client.write_gatt_char(channel, payload, response=False), .5)

    interrupted = False
    try:
        await send(packet)
        session.emit('status', 'Маршрут запущен. Нажмите STOP для остановки.')
        try:
            await asyncio.wait_for(stop.wait(), duration + 2 * pause + 1)
            interrupted = True
        except TimeoutError:
            pass
    finally:
        await send(route_stop_frame((sequence + 1) & 0xffff))
        session.emit('status', 'Команда остановки маршрута отправлена. Считываю ATTI.')

    observed = await read_attitude(session, address)
    if interrupted:
        return observed, 'Команда STOP отправлена. Показан угол после команды.'
    if at_point(observed, second):
        return observed, 'Маршрут завершён. Конечная точка подтверждена по ATTI.'
    return observed, 'Конечная точка не подтверждена. Показан фактический угол.'


async def recall_roll(session, address, target, observed, stop):
    # The stock app's lowest observed joystick steps, followed by neutral and a fresh ATTI sample.
    if not -30 <= target <= 30:
        raise ValueError('Roll пресета вне диапазона ±30°')
    for _ in range(120):
        error = target - observed['roll']
        if abs(error) <= .5:
            return observed, 'Пресет подтверждён по ATTI.'
        if stop.is_set():
            break
        step = 1 if error > 0 else -1
        await pulse(session, address, None, stop, roll_step=lambda: step)
        if stop.is_set():
            break
        observed = await read_attitude(session, address)
        if abs(target - observed['roll']) >= abs(error):
            return observed, 'Крен не приближается к цели. Переход остановлен.'
    return observed, 'Маршрут остановлен.'


def route_legs(count, round_trip, cycles):
    for cycle in range(cycles):
        if cycle and not round_trip:
            yield count - 1, 0
        for dest in range(1, count):
            yield dest - 1, dest
        if round_trip:
            for dest in reversed(range(count - 1)):
                yield dest + 1, dest


async def follow_waypoints(session, address, points, stop, progress, round_trip=False, cycles=1, tolerance=3.0):
    if not 0.3 <= tolerance <= 20:
        raise ValueError("Допуск точки вне диапазона 0,3–20°")
    if not 2 <= len(points) <= MAX_WAYPOINTS:
        raise ValueError('Добавьте от 2 до 10 точек маршрута.')
    for point in points:
        if not 1 <= point.duration <= 10 or not 0 <= point.pause <= 5:
            raise ValueError('Время вне пределов стендового маршрута')
    for first, second in zip(points, points[1:]):
        validate_points(first.angles, second.angles)

    observed = await read_attitude(session, address)
    first = points[0]
    if not at_point(observed, first.angles):
        progress('waypoint_moving', (1, len(points)))
        limit = waypoint_limit(observed, first.angles, tolerance)
        observed, message = await follow_route(session, address, None, first.angles, first.duration, 0, stop)
        observed = await confirm_waypoint(session, address, observed, first.angles, stop, limit)
        if stop.is_set():
            return observed, 'Маршрут остановлен.'
        if observed is None or separation_ticks(observed, first.angles) > limit:
            progress('waypoint_missed', (1, cycles, 1, first.angles, observed))
            return observed, message

    async def wait_at_point(index, seconds):
        progress('waypoint_reached', (index, len(points)))
        if seconds:
            try:
                await asyncio.wait_for(stop.wait(), seconds)
            except TimeoutError:
                pass
        return stop.is_set()

    if await wait_at_point(1, first.pause):
        return observed, 'Маршрут остановлен.'
    cycle_started = False
    cycle = 1
    progress('route_cycle', (cycle, cycles))
    for origin, dest in route_legs(len(points), round_trip, cycles):
        if (round_trip and origin == 0 and dest == 1 and cycle_started) or (not round_trip and dest == 0):
            cycle += 1
            progress('route_cycle', (cycle, cycles))
        cycle_started = True
        index = dest + 1
        second = points[dest]
        if stop.is_set():
            return observed, 'Маршрут остановлен.'
        progress('waypoint_moving', (index, len(points)))
        limit = waypoint_limit(observed, second.angles, tolerance)
        angles, _ = await follow_route(session, address, None, second.angles,
                                       points[max(origin, dest) if round_trip else dest].duration, 0, stop)
        angles = await confirm_waypoint(session, address, angles, second.angles, stop, limit)
        if angles is not None:
            observed = angles
        if stop.is_set():
            return observed, 'Маршрут остановлен.'
        if angles is None or separation_ticks(angles, second.angles) > limit:
            progress('waypoint_missed', (cycle, cycles, index, second.angles, angles))
            return observed, 'Точка маршрута не подтверждена. Дальнейшие переходы отменены.'
        if await wait_at_point(index, second.pause):
            return observed, 'Маршрут остановлен.'
    return observed, 'Все точки маршрута пройдены.'
