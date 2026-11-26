import pytest

from ronin_sc.settings import decode_settings, settings_frame


def test_read_observed_profile_without_mixing_other_profiles():
    frame = {'command_set': 4, 'command_id': 0x10,
             'payload_hex': '014801024c0207004d0208004e0209004f0200005002320051023200'}
    assert decode_settings(frame) == {'pan_speed': 50, 'tilt_speed': 50,
                                      'pan_smoothing': 9, 'tilt_smoothing': 8}
    assert decode_settings(dict(frame, payload_hex='01480103' + frame['payload_hex'][8:])) is None
    assert decode_settings(dict(frame, payload_hex=frame['payload_hex'][:-8])) is None


def test_pan_speed_encoding_matches_device_capture():
    assert settings_frame(4844, 'pan_speed', 50).hex() == '5514046d0204ec1240040f480102510232004c8b'
    with pytest.raises(ValueError):
        settings_frame(1, 'pan_smoothing', 31)
