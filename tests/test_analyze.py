from ronin_sc.analyze import Decoder, attitude


def test_attitude_matches_real_capture():
    frame = {'command_set': 4, 'command_id': 0x66,
             'payload_hex': '010601040701fe0801030a01000b01000c010022029aff23020000240221ff'}
    assert attitude(frame) == {'pan': -22.3, 'tilt': -10.2, 'roll': 0.0}
    assert attitude(dict(frame, payload_hex=frame['payload_hex'][:-2])) is None

# Actual receive frames from the user's device; no transmit fixtures.
PACKET = bytes.fromhex("551104920402430b0000f110c004008585")


def test_received_frame_and_fragmentation():
    decoder = Decoder()
    assert decoder.feed(PACKET[:5]) == []
    frames = decoder.feed(PACKET[5:] + PACKET)
    assert len(frames) == 2
    assert frames[0]["command_set"] == 0
    assert frames[0]["command_id"] == 0xf1
    assert frames[0]["payload_hex"] == "10c00400"
    assert not decoder.buffer


def test_corrupt_packet_rejected_and_resynchronized():
    bad = bytearray(PACKET)
    bad[-1] ^= 1
    decoder = Decoder()
    frames = decoder.feed(b'garbage' + bad + PACKET)
    assert len(frames) == 1
    assert decoder.rejected_bytes == len(b'garbage') + len(bad)
