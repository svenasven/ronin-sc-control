"""Exercise UI lifecycle without scanning or contacting any peripheral."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from threading import Event
from PySide6.QtCore import QEvent, QSettings, QTimer
from PySide6.QtWidgets import QApplication
from ronin_sc.gui import ADDRESS, Window


def test_window_demo_and_clean_shutdown(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    settings = tmp_path / 'window.ini'
    monkeypatch.setattr('ronin_sc.gui.QSettings', lambda *_: QSettings(str(settings), QSettings.IniFormat))
    window = Window()
    window.show()
    editor = window.waypoint_editor
    for pan in (0, 20):
        editor.add(dict(pan=pan, tilt=0, roll=0))
    editor.set_controls(True, False, True)
    editor.cycles.setValue(99)
    requested = []
    editor.play_requested.connect(requested.append)
    editor.play_requested.disconnect(window.start_waypoints)
    editor.play_button.click()
    assert requested == [99] and '99' in editor.play_button.text()
    assert not window.language_select.isVisible() and not window.status.isVisible()
    next(tile for tile in window.tiles if tile.property('screen') == 'settings').click()
    assert window.language_select.isVisible() and window.minimize_on_close.isVisible()
    window.diagnostics_button.click()
    assert window.gatt.isVisible()
    window.home_button.click()
    assert window.language_select.isVisible()
    window.language_select.setCurrentIndex(1)
    assert window.scan.text() == 'Find devices'
    assert window.tabs.tabText(1) == 'Diagnostics'
    assert window.preset_slot.itemText(0) == 'Position 1'
    window.event_received('status', 'Связь потеряна. Автоподключение выключено.')
    assert window.status.text() == 'Connection lost. Reconnect when ready.'
    assert not window.stick.isEnabled()
    window.demo.setChecked(True)
    assert window.stick.isEnabled()
    window.stick.changed.emit(1, 0)
    assert "+0.10" in window.axes.text()
    window.event_received("connected", True)
    assert not window.stick.isEnabled()
    assert not window.demo.isChecked()
    window.devices.addItem('Ronin', ADDRESS)
    window.stand.setChecked(True)
    monkeypatch.setattr(window.worker, 'submit', lambda _: None)
    window.start(lambda: None)
    assert window.stand.isChecked() and not window.stick.isEnabled()
    window.finished()
    assert window.stand.isChecked() and window.stick.isEnabled()
    window.language_select.setCurrentIndex(0)
    assert window.scan.text() == 'Найти устройства' and window.stand.isChecked()
    route, center, manual = Event(), Event(), Event()
    window.route_stop, window.center_stop, window.motion_stop = route, center, manual
    monkeypatch.setattr(window, 'isActiveWindow', lambda: False)
    window.changeEvent(QEvent(QEvent.ActivationChange))
    drained = Event()
    window.worker.loop.call_soon_threadsafe(drained.set)
    assert drained.wait(1) and manual.is_set() and not route.is_set() and not center.is_set()
    window.minimize_on_close.setChecked(True)
    window.close()
    drained.clear()
    window.worker.loop.call_soon_threadsafe(drained.set)
    assert drained.wait(1) and not route.is_set() and not center.is_set()
    assert window.isMinimized() and window.stand.isChecked()
    window.showNormal()
    window.cancel_motion()
    assert route.wait(1) and center.wait(1)
    assert window.stand.isChecked()
    window.event_received("connected", False)
    assert not window.stand.isChecked()
    window.minimize_on_close.setChecked(True)
    window.close()
    assert window.isMinimized() and not window.closing
    assert window.preferences.value('minimize_on_close', type=bool)
    window.showNormal()
    window.exit_button.click()
    watchdog = QTimer()
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(app.quit)
    watchdog.start(5000)
    app.exec()
    watchdog.stop()
    assert window.can_close
    window.worker.thread.join(timeout=2)
    assert not window.worker.thread.is_alive()
