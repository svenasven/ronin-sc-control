import pytest

from ronin_sc.position import nearby_target, pan_frame, position_target


def test_absolute_pan_frames_match_stock_app():
    assert pan_frame(15107, 30).hex() == '551504a90204033b4004141e00000000000514b9d5'
    assert pan_frame(15111, -759).hex() == '551504a90204073b40041409fd00000000051465bd'


def test_recall_accepts_any_recorded_pan_tilt():
    current = {'pan': -135, 'tilt': 42, 'roll': 7}
    assert nearby_target(current, dict(current, pan=175)) == 1750
    assert position_target(current, dict(current, pan=-134.9)) == ('both', (-1349, 420))
    assert position_target(current, current) is None
    assert position_target(current, dict(current, pan=0, tilt=-56)) == ('tilt', -560)
    with pytest.raises(ValueError):
        pan_frame(1, 32768)
