import asyncio
from types import SimpleNamespace

import pytest

from ronin_sc.route import Waypoint, follow_route, follow_waypoints, route_frame, route_stop_frame, validate_points


def test_route_packets_match_stock_app():
    assert route_frame(16045, -760, 31, 80, 20).hex() == '5523042e0204ad3e4004620202000014000000000008fd50001400000000001f00265f'
    assert route_stop_frame(16064).hex() == '550e04660204c03e4004620682c1'


def test_same_pan_tilt_with_different_roll_completes_without_motor_command(monkeypatch):
    pose = {'pan': 110, 'tilt': 65, 'roll': -24}

    async def read(*_):
        return pose

    monkeypatch.setattr('ronin_sc.route.read_attitude', read)
    monkeypatch.setattr('ronin_sc.route.stand_channel', lambda *_: (None, None, None))

    async def run():
        return await asyncio.wait_for(follow_route(None, 'address', None, dict(pose, roll=31),
                                                   8, 5, asyncio.Event()), 1)

    observed, message = asyncio.run(run())
    assert observed == pose and 'у сохранённой позиции' in message


@pytest.mark.parametrize('from_current', [False, True])
def test_route_stop_is_sent_when_requested(monkeypatch, from_current):
    first = {'pan': 1, 'tilt': -2, 'roll': 12}
    second = dict(first, pan=-135, tilt=62)
    assert validate_points(first, second) == ((10, -20), (-1350, 620))
    with pytest.raises(ValueError, match='координаты'):
        validate_points(first, dict(second, pan=3276.8))

    async def run():
        stop = asyncio.Event()
        writes = []
        channel = object()

        async def write(char, data, *, response):
            assert char is channel and not response
            writes.append(data)
            stop.set()

        async def read(*_):
            return first

        client = SimpleNamespace(is_connected=True, write_gatt_char=write)
        session = SimpleNamespace(client=client, emit=lambda *_: None)
        monkeypatch.setattr('ronin_sc.route.stand_channel', lambda *_: (client, None, channel))
        monkeypatch.setattr('ronin_sc.route.read_attitude', read)
        route_start = None if from_current else first
        observed, message = await follow_route(session, 'address', route_start, second, 8, 2, stop)
        assert observed == first and 'STOP' in message
        assert len(writes) == 2 and writes[1][11:-2] == b'\x06'
        assert writes[0][11:-2] == route_frame(0, 10, -1350, 80, 20, start_tilt=-20, target_tilt=620)[11:-2]

    asyncio.run(run())


@pytest.mark.parametrize('stop_after_first', [False, True])
def test_waypoints_follow_order_and_do_not_restart_after_stop(monkeypatch, stop_after_first):
    points = (Waypoint(0, 0, 0, pause=0), Waypoint(.1, 0, 15, duration=3, pause=0),
              Waypoint(123, -48, 0, duration=6, pause=0))
    steps = []
    progress = []

    async def read(*_):
        return points[0].angles

    async def segment(_, address, first, second, duration, pause, stop):
        steps.append((first, second, duration, pause))
        if stop_after_first:
            stop.set()
        return second, 'result'

    monkeypatch.setattr('ronin_sc.route.read_attitude', read)
    monkeypatch.setattr('ronin_sc.route.follow_route', segment)

    async def run():
        return await follow_waypoints(None, 'address', points, asyncio.Event(), lambda *row: progress.append(row))

    observed, _ = asyncio.run(run())
    assert steps[0] == (None, points[1].angles, 3, 0)
    if stop_after_first:
        assert len(steps) == 1 and observed == points[1].angles
    else:
        assert steps[1] == (None, points[2].angles, 6, 0)
        assert observed == points[2].angles and progress[-1] == ('waypoint_reached', (3, 3))

def test_route_approaches_first_point_before_playback(monkeypatch):
    points = [Waypoint(12, 45, 18, pause=0), Waypoint(12, 45, 20, pause=0)]
    current = dict(points[0].angles, pan=-142)
    calls = []

    async def read(*_):
        return current

    async def segment(session, address, first, second, duration, pause, stop):
        calls.append((first, second))
        return second, 'ok'

    monkeypatch.setattr('ronin_sc.route.read_attitude', read)
    monkeypatch.setattr('ronin_sc.route.follow_route', segment)
    asyncio.run(follow_waypoints(None, 'address', points, asyncio.Event(), lambda *_: None))
    assert calls == [(None, points[0].angles), (None, points[1].angles)]

@pytest.mark.parametrize('tilt', [-52.9, 92.2])
def test_route_rejects_outside_controlled_tilt_range(tilt):
    low = dict(pan=180, tilt=-52.8, roll=12)
    high = dict(low, tilt=92.1)
    assert validate_points(low, high) == ((1800, -528), (1800, 921))
    with pytest.raises(ValueError, match='Tilt'):
        validate_points(low, dict(high, tilt=tilt))
    with pytest.raises(ValueError, match='Tilt'):
        route_frame(1, 0, 0, 10, 0, target_tilt=round(tilt * 10))

def test_round_trip_preserves_edge_order_across_cycles():
    from ronin_sc.route import route_legs
    assert list(route_legs(3, True, 2)) == [(0,1),(1,2),(2,1),(1,0)] * 2


def test_recall_roll_confirms_feedback_and_stops_if_stalled(monkeypatch):
    from ronin_sc.route import recall_roll
    moves = []
    async def pulse(*args, roll_step):
        moves.append(roll_step())
    async def read(*args):
        return {'roll': 1.1}
    monkeypatch.setattr('ronin_sc.route.pulse', pulse)
    monkeypatch.setattr('ronin_sc.route.read_attitude', read)
    angles, message = asyncio.run(recall_roll(None, None, 1.3, {'roll': 0}, asyncio.Event()))
    assert angles['roll'] == 1.1 and 'ATTI' in message and moves == [1]
    _, message = asyncio.run(recall_roll(None, None, -5, angles, asyncio.Event()))
    assert 'остановлен' in message and moves == [1,-1]

def test_forward_cycles_end_at_last_point():
    from ronin_sc.route import route_legs
    assert list(route_legs(3, False, 1)) == [(0, 1), (1, 2)]
    assert list(route_legs(3, False, 2)) == [(0, 1), (1, 2), (2, 0), (0, 1), (1, 2)]


@pytest.mark.parametrize('settles', [True, False])
def test_waypoints_confirm_feedback_before_continuing_99_cycles(monkeypatch, settles):
    points = [Waypoint(0, 0, 0, pause=0), Waypoint(20, 0, 0, pause=0)]
    steps, events = [], []
    async def read(*_):
        return points[int(bool(steps) and settles)].angles
    async def segment(session, address, first, second, duration, pause, stop):
        steps.append(second)
        return (points[0].angles if len(steps) == 1 else second), ''
    monkeypatch.setattr('ronin_sc.route.read_attitude', read)
    monkeypatch.setattr('ronin_sc.route.follow_route', segment)
    asyncio.run(follow_waypoints(None, '', points, asyncio.Event(), lambda *e: events.append(e), cycles=99))
    assert len(steps) == (197 if settles else 1)
    assert ('route_cycle', (99, 99)) in events if settles else events[-1][0] == 'waypoint_missed'


def test_pan_wrap_is_same_orientation():
    from ronin_sc.route import at_point
    assert at_point(dict(pan=-179.9, tilt=0), dict(pan=180, tilt=0))


def test_cycles_accept_repeatable_five_degree_offset(monkeypatch):
    points = [Waypoint(0, 0, 0, pause=0), Waypoint(25, 0, 0, pause=0)]
    destinations = []
    async def read(*args):
        return points[0].angles
    async def segment(session, address, first, target, duration, pause, stop):
        assert first is None  # follow_route uses fresh ATTI as packet origin
        destinations.append(target['pan'])
        return dict(target, pan=target['pan'] + 5), ''
    monkeypatch.setattr('ronin_sc.route.read_attitude', read)
    monkeypatch.setattr('ronin_sc.route.follow_route', segment)
    _, message = asyncio.run(follow_waypoints(None, '', points, asyncio.Event(), lambda *_: None,
                                               cycles=99, tolerance=6))
    assert destinations == [25, 0] * 98 + [25]
    assert message == 'Все точки маршрута пройдены.'


def test_short_leg_requires_progress_even_with_large_tolerance():
    from ronin_sc.route import waypoint_limit
    assert waypoint_limit(dict(pan=0, tilt=0), dict(pan=2, tilt=0), 20) == 10
