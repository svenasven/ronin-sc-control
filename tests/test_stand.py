import asyncio
from types import SimpleNamespace
import pytest

from ronin_sc.analyze import Decoder
from ronin_sc.stand import ADDRESS, CHARACTERISTIC, NOTIFY, SERVICE, center, dual_axis_offsets, joystick_direction, pulse


def test_center_sends_captured_command_and_matches_response(monkeypatch):
    monkeypatch.setattr('ronin_sc.stand.secrets.randbelow', lambda _: 0x249f)
    actions = []
    tx = SimpleNamespace(properties=['write-without-response'])
    rx = SimpleNamespace(uuid=NOTIFY, properties=['notify'])

    class Client:
        address = ADDRESS
        is_connected = True
        services = SimpleNamespace(get_service=lambda _: SimpleNamespace(
            get_characteristic={CHARACTERISTIC: tx, NOTIFY: rx}.get))

        async def start_notify(self, char, callback):
            assert char is rx
            self.callback = callback
            actions.append('subscribed')

        async def write_gatt_char(self, char, data, *, response):
            assert char is tx and not response
            assert data.hex() == '550f04a202049f2440044cfe017bd1'
            actions.append('sent')
            self.callback(rx, bytes.fromhex('550e046604029f2480044c0032e6'))

        async def stop_notify(self, char):
            assert char is rx
            actions.append('unsubscribed')

    async def run():
        session = SimpleNamespace(client=Client(), emit=lambda _, message: actions.append(message))
        await center(session, ADDRESS, asyncio.Event())

    asyncio.run(run())
    assert actions == ['subscribed', 'sent', 'Ronin подтвердил приём команды. Проверьте положение осей.', 'unsubscribed']


def test_stick_direction_uses_dominant_axis_and_dead_zone():
    assert joystick_direction(.15, -.3) is None
    assert joystick_direction(.8, -.4) == 'right'
    assert joystick_direction(-.8, .4) == 'left'
    assert joystick_direction(.4, -.8) == 'up'
    assert joystick_direction(-.4, .8) == 'down'


def test_dual_axis_has_dead_zone_signs_and_bounded_diagonal():
    assert dual_axis_offsets(.1, -.1) == (0, 0)
    assert dual_axis_offsets(1, 0) == (170, 0)
    assert dual_axis_offsets(0, -1) == (0, 152)
    pan, tilt = dual_axis_offsets(1, 1)
    assert (pan, tilt) == (120, -107)
    assert dual_axis_offsets(-1, -1) == (-120, 107)


@pytest.mark.parametrize(('hold', 'stop_after', 'expected_moves', 'dual'),
                         [(False, None, 1, False), (True, 3, 2, False),
                          (True, 8, 7, False), (True, 4, 3, True)])
def test_pulse_stops_with_neutral(hold, stop_after, expected_moves, dual):
    async def run():
        stop = asyncio.Event()
        writes = []
        characteristic = SimpleNamespace(properties=['write-without-response'])

        def get_characteristic(uuid):
            assert uuid == CHARACTERISTIC
            return characteristic

        def get_service(uuid):
            assert uuid == SERVICE
            return SimpleNamespace(get_characteristic=get_characteristic)

        async def write(char, packet, *, response):
            assert char is characteristic and not response
            session.tilt_sample = (client, asyncio.get_running_loop().time(), 0)
            writes.append(Decoder().feed(packet)[0]['payload_hex'])
            if len(writes) == stop_after:
                stop.set()

        client = SimpleNamespace(address=ADDRESS, is_connected=True, write_gatt_char=write,
                                 services=SimpleNamespace(get_service=get_service))
        session = SimpleNamespace(client=client, emit=lambda *args: None)
        axes = (lambda: (120, -107) if len(writes) == 1 else (0, 0)) if dual else None
        session.tilt_sample = (client, asyncio.get_running_loop().time(), 0)
        await pulse(session, ADDRESS, 'down', stop, hold=hold, axes=axes)
        neutral = '000400040004000002'
        moves = ['950300047804000002', neutral, neutral] if dual else ['680300040004000002'] * expected_moves
        assert writes == [neutral] + moves + [neutral]
        stop.set()
        await pulse(session, ADDRESS, 'down', stop, hold=hold)
        assert len(writes) == expected_moves + 2

    asyncio.run(run())

def test_tilt_guard_blocks_only_outward_motion_and_requires_live_feedback():
    from ronin_sc.stand import guarded_tilt
    client = object()
    session = SimpleNamespace(tilt_sample=(client, 1, 92.1))
    assert guarded_tilt(session, client, 152, 1.2) == 0
    assert guarded_tilt(session, client, -152, 1.2) == -152
    session.tilt_sample = (client, 1, -52.8)
    assert guarded_tilt(session, client, -152, 1.2) == 0
    assert guarded_tilt(session, client, 152, 1.2) == 152
    assert guarded_tilt(session, client, 152, 3) == 0
    assert guarded_tilt(session, object(), 152, 1.2) == 0

def test_roll_frames_match_isolated_android_capture():
    import struct
    from ronin_sc.stand import joystick_frame
    for offset in (-485, -129, 0, 132, 335):
        assert joystick_frame(42, roll=offset)[11:-2] == struct.pack('<HHH', 1024, 1024+offset, 1024) + bytes([0,0,2])
    with pytest.raises(ValueError):
        joystick_frame(42, pan=170, roll=132)
