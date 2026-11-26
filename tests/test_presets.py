from ronin_sc.presets import load_presets, save_preset


def test_positions_persist_and_overwrite_only_selected_slot(tmp_path):
    path = tmp_path / 'positions.json'
    first = {'pan': -22.3, 'tilt': -10.2, 'roll': 0.0}
    second = {'pan': 6.2, 'tilt': 0.0, 'roll': 0.0}
    assert load_presets(path) == {}
    save_preset(path, 1, first)
    save_preset(path, 2, second)
    save_preset(path, 2, first)
    assert load_presets(path) == {1: first, 2: first}
