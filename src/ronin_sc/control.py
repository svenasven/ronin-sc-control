"""UI preview only. No BLE references or packet encoders."""
import math


class UnverifiedProtocolError(RuntimeError):
    pass


def motor_command(*args, **kwargs):
    raise UnverifiedProtocolError("Протокол Ronin-SC R18 не подтверждён. Передача запрещена.")


def preview_axes(x: float, y: float, limit: int) -> tuple[float, float]:
    if not all(math.isfinite(v) for v in (x, y, limit)):
        return 0.0, 0.0
    radius = max(1.0, math.hypot(x, y))
    scale = max(0, min(100, limit)) / 100
    return x / radius * scale, -y / radius * scale
