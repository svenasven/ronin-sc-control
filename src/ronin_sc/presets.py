"""Local position slots for the Ronin verified in this workspace."""
import json
import math
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .route import angle_ticks


SLOTS = tuple(range(1, 6))
AXES = ('pan', 'tilt', 'roll')


def preset_path():
    base = Path(os.environ.get('LOCALAPPDATA') or Path.home())
    return base / 'RoninSCDiagnostics' / 'positions.json'


def _validate(angles):
    if set(angles) != set(AXES) or any(type(value) not in (float, int) or not math.isfinite(value)
                                      for value in angles.values()):
        raise ValueError('Некорректные углы позиции')
    for axis in ('pan', 'tilt'):
        angle_ticks(angles[axis])
    return {axis: angles[axis] for axis in AXES}


def load_presets(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError('Некорректный файл позиций')
    return {slot: _validate(data[str(slot)]) for slot in SLOTS if str(slot) in data}


def save_preset(path, slot, angles):
    if slot not in SLOTS:
        raise ValueError('Неизвестный пресет')
    data = load_presets(path)
    data[slot] = _validate(angles)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as temp:
        temp_path = Path(temp.name)
        try:
            json.dump(data, temp, indent=2)
            temp.flush()
            os.fsync(temp.fileno())
        except Exception:
            temp.close()
            temp_path.unlink(missing_ok=True)
            raise
    try:
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)
    return data
