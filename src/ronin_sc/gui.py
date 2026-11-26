import asyncio
import json
import math
import sys
import threading
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import Qt, Signal, QObject, QPointF, QRectF, QEvent, QSettings, QSignalBlocker
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap, QPen, QFont, QKeySequence, QShortcut, QIcon
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QComboBox, QPlainTextEdit, QSlider, QFileDialog, QCheckBox,
    QDialog, QDialogButtonBox, QGridLayout, QFormLayout, QSpinBox, QFrame, QTabWidget,
    QKeySequenceEdit, QMessageBox, QLineEdit, QAbstractSpinBox)
from .ble import DiagnosticSession
from .control import preview_axes
from .atti import read_attitude, watch_attitude
from .settings import apply_settings, read_settings
from .presets import SLOTS, load_presets, preset_path, save_preset
from .route import at_point, recall_roll, follow_route, follow_waypoints
from .waypoint_editor import WaypointEditor
from .stand import ADDRESS, center, dual_axis_offsets, joystick_direction, pulse
from .theme import STYLE
from .i18n import MESSAGES, status_text, translate


ICON = Path(__file__).parent / 'assets' / 'ronin.ico'


class DeviceBanner(QWidget):
    def __init__(self):
        super().__init__()
        self.photo = QPixmap(str(ICON.with_name('device-hero.jpg')))
        self.setMinimumHeight(180)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), 12, 12)
        painter.setClipPath(path)
        painter.fillRect(self.rect(), Qt.black)
        if not self.photo.isNull():
            width = self.width() * .57
            height = width * self.photo.height() / self.photo.width()
            painter.drawPixmap(QRectF(self.width() - width, -height * .035, width, height),
                               self.photo, QRectF(self.photo.rect()))


def style_native_caption(window):
    if sys.platform != 'win32' or QApplication.platformName() != 'windows':
        return
    import ctypes
    hwnd = ctypes.c_void_p(int(window.winId()))
    # Windows 10 supports immersive dark captions, Windows 11 also accepts explicit colors.
    for attribute, value in ((20, 1), (35, 0x131111), (36, 0xF1EFEF)):
        setting = ctypes.c_int(value)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(setting), ctypes.sizeof(setting))


def card(title, surface='plain'):
    frame = QFrame()
    frame.setProperty('surface', surface)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(16, 13, 16, 13)
    label = QLabel(title)
    label.setProperty('role', 'section')
    layout.addWidget(label)
    return frame, layout


class Bridge(QObject):
    event = Signal(str, object)
    done = Signal()
    closed = Signal()


class Worker:
    def __init__(self, bridge):
        self.bridge = bridge
        self.ready = threading.Event()
        self.startup_error = None
        self.thread = threading.Thread(target=self.run, name="BLE-loop", daemon=True)
        self.thread.start()
        if not self.ready.wait(15):
            raise RuntimeError("BLE поток не запустился за 15 секунд")
        if self.startup_error:
            raise RuntimeError("Ошибка запуска BLE: " + str(self.startup_error)) from self.startup_error

    def run(self):
        try:
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            self.session = DiagnosticSession(self.bridge.event.emit)
            self.attitude_task = None
        except Exception as error:
            self.startup_error = error
            return
        finally:
            self.ready.set()
        self.loop.run_forever()
        self.loop.close()

    def submit(self, factory):
        async def execute():
            try:
                await factory()
            except Exception as error:
                self.bridge.event.emit("status", f"Ошибка: {type(error).__name__}: {error}")
            finally:
                self.bridge.done.emit()
        asyncio.run_coroutine_threadsafe(execute(), self.loop)

    def set_live_attitude(self, enabled):
        def update():
            if self.attitude_task is not None and not self.attitude_task.done():
                if not enabled:
                    self.attitude_task.cancel()
                return
            if enabled:
                self.attitude_task = self.loop.create_task(self.watch())
        self.loop.call_soon_threadsafe(update)

    async def watch(self):
        client = self.session.client
        while client is not None and self.session.client is client and client.is_connected:
            try:
                await watch_attitude(self.session, ADDRESS, self.bridge.event.emit)
            except Exception:
                self.bridge.event.emit('atti_stale', None)
                await asyncio.sleep(2)
            else:
                break

    def close(self):
        async def shutdown():
            try:
                if self.attitude_task is not None:
                    self.attitude_task.cancel()
                    await asyncio.gather(self.attitude_task, return_exceptions=True)
                await self.session.disconnect()
            except Exception as error:
                self.bridge.event.emit("status", f"Ошибка отключения: {error}")
            finally:
                self.bridge.closed.emit()
                self.loop.call_soon(self.loop.stop)
        asyncio.run_coroutine_threadsafe(shutdown(), self.loop)


class Stick(QWidget):
    changed = Signal(float, float)
    released = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(220, 220)
        self.point = QPointF()
        self.dragging = False

    def reset(self):
        self.dragging = False
        self.point = QPointF()
        self.changed.emit(0, 0)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.dragging = True
            self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        if self.dragging:
            r = self.travel_radius()
            x = (event.position().x() - self.width()/2) / r
            y = (event.position().y() - self.height()/2) / r
            x, y = preview_axes(x, -y, 100)
            self.point = QPointF(x, y)
            self.changed.emit(x, y)
            self.update()

    def mouseReleaseEvent(self, event):
        self.reset()
        self.released.emit()

    def event(self, event):
        if event.type() == QEvent.UngrabMouse and getattr(self, 'dragging', False):
            self.reset()
            self.released.emit()
        return super().event(event)

    def travel_radius(self):
        return min(self.width(), self.height()) * .32

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        r = self.travel_radius()
        cap = min(32, r * .31)
        rim = r + cap * .52
        knob = c + self.point * r
        p.setBrush(QColor('#151517'))
        p.setPen(QPen(QColor('#525257'), 1.4))
        p.drawEllipse(c, rim, rim)
        p.setPen(QPen(QColor('#79797f'), 1.5))
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            tip = c + QPointF(dx, dy) * (rim - 11)
            base = tip - QPointF(dx, dy) * 8
            wing = QPointF(-dy, dx) * 5
            p.drawLine(tip, base + wing)
            p.drawLine(tip, base - wing)
            p.drawLine(base + wing, base - wing)
        p.setBrush(QColor('#fd654e' if self.dragging else '#ececed' if self.isEnabled() else '#808085'))
        p.setPen(Qt.NoPen)
        p.drawEllipse(knob, cap, cap)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Ronin Control · SC R18")
        self.setWindowIcon(QIcon(str(ICON)))
        self.setStyleSheet(STYLE)
        self.setFont(QFont("Segoe UI", 10))
        self.resize(1160, 710)
        self.connected = self.busy = self.closing = self.can_close = False
        self.motion_stop = None
        self.motion_axes = None
        self.center_stop = None
        self.route_stop = None
        self.profile = None
        self.preset_file = preset_path()
        self.presets = {}
        self.preferences = QSettings('RoninSC', 'RoninControl')
        self.exit_requested = False
        self.language = self.preferences.value('language', 'ru', type=str)
        self.status_message = ''
        self.atti_message = 'ATTI: показаний пока нет'
        self.profile_message = 'Профиль 02: настройки пока не считаны'
        self.keys = [self.preferences.value(f'preset_key/{slot}', str(slot), type=str) for slot in SLOTS]
        saved = self.preferences.value('last_ronin', '', type=str)
        self.saved_address = saved if saved == ADDRESS else ''
        self.gesture_used = False
        self.bridge = Bridge()
        self.worker = Worker(self.bridge)
        self.bridge.event.connect(self.event_received)
        self.bridge.done.connect(self.finished)
        self.bridge.closed.connect(self.closed)
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(24, 16, 24, 14)
        layout.setSpacing(12)
        header = QHBoxLayout()
        self.home_button = QPushButton("‹  Устройство")
        self.home_button.clicked.connect(lambda: self.open_screen('settings' if self.screen == 'diag' else 'home'))
        header.addWidget(self.home_button)
        self.page_title = QLabel()
        self.page_title.setProperty('role', 'section')
        header.addWidget(self.page_title, 1)
        self.connection_label = QLabel()
        header.addWidget(self.connection_label)
        layout.addLayout(header)
        row = QHBoxLayout()
        self.devices = QComboBox()
        self.devices.setMinimumContentsLength(10)
        self.devices.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.scan = QPushButton("Найти устройства")
        self.connect_button = QPushButton("Подключить")
        self.connect_button.setProperty('role', 'primary')
        self.saved_button = QPushButton("Подключить сохранённый Ronin")
        self.saved_button.setProperty('role', 'primary')
        self.disconnect_button = QPushButton("Отключить")
        for w in (self.saved_button, self.scan, self.devices, self.connect_button, self.disconnect_button):
            row.addWidget(w)
        self.status = QLabel(self.status_message)
        self.status.setWordWrap(True)
        self.status.setProperty('role', 'muted')

        tabs = self.tabs = QTabWidget()
        tabs.tabBar().hide()
        control = QWidget()
        diagnostics = QWidget()
        tabs.addTab(control, "Управление")
        tabs.addTab(diagnostics, "Диагностика")
        home = QWidget()
        tabs.addTab(home, 'Ronin-SC')
        settings = QWidget()
        tabs.addTab(settings, 'Settings')
        settings_layout = QVBoxLayout(settings)
        settings_layout.setContentsMargins(20, 20, 20, 20)
        settings_layout.setSpacing(16)
        form = QFormLayout()
        form.setVerticalSpacing(16)
        self.language_select = QComboBox()
        self.language_select.addItem('Русский', 'ru')
        self.language_select.addItem('English', 'en')
        self.language_select.setCurrentIndex(1 if self.language == 'en' else 0)
        self.language_select.setAccessibleName('Language / Язык')
        form.addRow(QLabel("Язык интерфейса"), self.language_select)
        self.minimize_on_close = QCheckBox("При закрытии сворачивать на панель задач")
        self.minimize_on_close.setChecked(self.preferences.value('minimize_on_close', False, type=bool))
        self.minimize_on_close.toggled.connect(lambda on: self.preferences.setValue('minimize_on_close', on))
        form.addRow(self.minimize_on_close)
        settings_layout.addLayout(form)
        self.diagnostics_button = QPushButton("Диагностика")
        self.diagnostics_button.clicked.connect(lambda: self.open_screen('diag'))
        settings_layout.addWidget(self.diagnostics_button, 0, Qt.AlignLeft)
        settings_layout.addStretch()
        self.exit_button = QPushButton("Выйти из приложения")
        self.exit_button.clicked.connect(self.exit_application)
        settings_layout.addWidget(self.exit_button, 0, Qt.AlignLeft)
        dashboard = QVBoxLayout(home)
        dashboard.setContentsMargins(12, 8, 12, 12)
        device = DeviceBanner()
        device_layout = QVBoxLayout(device)
        device_layout.setContentsMargins(32, 18, 26, 20)
        device_layout.addStretch()
        device_layout.addWidget(QLabel("DJI   /   R18   /   Bluetooth LE"))
        device_layout.addSpacing(12)
        row.addStretch()
        device_layout.addLayout(row)
        device_layout.addStretch()
        dashboard.addWidget(device)
        modes = QGridLayout()
        self.screen_names = {'home': 'Устройство', 'stick': 'Виртуальный джойстик',
                             'track': 'Точки маршрута', 'presets': 'Пресеты',
                             'pair': 'Между пресетами', 'profile': 'Профиль', 'diag': 'Диагностика', 'settings': 'Настройки'}
        for index, (key, glyph) in enumerate((('stick','◎'), ('track','⌁'), ('presets','▦'),
                                                ('pair','⇄'), ('profile','☷'), ('settings','⚙'))):
            tile = QPushButton()
            tile.setObjectName('modeTile')
            tile.setProperty('screen', key)
            tile.setProperty('glyph', glyph)
            tile.clicked.connect(lambda checked, target=key: self.open_screen(target))
            modes.addWidget(tile, index // 3, index % 3)
        dashboard.addLayout(modes, 1)
        self.screen = 'home'
        self.tiles = home.findChildren(QPushButton, 'modeTile')
        workspace = QHBoxLayout(control)
        workspace.setContentsMargins(0, 8, 0, 0)
        workspace.setSpacing(12)
        motion, motion_layout = card("Джойстик", 'motion')
        right = QVBoxLayout()
        workspace.addLayout(right)
        self.work_layout = workspace
        self.motion_panel = motion
        workspace.addWidget(motion, 4)
        telemetry = QFrame()
        telemetry.setProperty('surface', 'telemetry')
        meters = QHBoxLayout(telemetry)
        meters.setContentsMargins(16, 8, 12, 8)
        layout.addWidget(telemetry)
        layout.addWidget(tabs, 1)
        layout.addWidget(self.status)
        self.atti_label = QLabel()
        meters.addWidget(self.atti_label)
        self.angle_values = {}
        for axis in ('Pan', 'Tilt', 'Roll'):
            column = QVBoxLayout()
            column.setSpacing(0)
            caption = QLabel(axis)
            caption.setProperty('role', 'axis')
            reading = QLabel('—')
            reading.setProperty('role', 'reading')
            reading.setAccessibleName(axis)
            column.addWidget(caption)
            column.addWidget(reading)
            meters.addLayout(column, 1)
            self.angle_values[axis.lower()] = reading
        stop = QPushButton("■   STOP    Esc")
        stop.setProperty('role', 'stop')
        meters.addWidget(stop)
        self.route_modes = QTabWidget()
        self.route_modes.setObjectName('tools')
        self.route_modes.tabBar().hide()
        right.addWidget(self.route_modes, 1)
        presets_card, preset_layout = card("Пресеты")
        profile_card, profile_layout = card("Настройки джойстика")
        diagnostic_layout = QVBoxLayout(diagnostics)
        self.gatt = QPlainTextEdit()
        self.gatt.setReadOnly(True)
        self.gatt.setPlaceholderText("Здесь появятся сервисы, характеристики, свойства и дескрипторы GATT")
        diagnostic_layout.addWidget(QLabel("Сервисы и характеристики GATT"))
        diagnostic_layout.addWidget(self.gatt)
        self.demo = QCheckBox("Попробовать джойстик без подключения")

        self.stand = QCheckBox("Включить управление")

        self.hold_motion = QCheckBox("Двигать, пока удерживаю")

        self.dual_axis = QCheckBox("Pan и Tilt вместе")

        self.roll_input = None
        self.roll_slider = QSlider(Qt.Horizontal)
        self.roll_slider.setRange(-2, 2)
        self.roll_slider.setAccessibleName("Roll")
        self.roll_slider.setFocusPolicy(Qt.NoFocus)
        motion_layout.addWidget(QLabel("Крен / Roll"))
        motion_layout.addWidget(self.roll_slider)
        self.roll_slider.sliderMoved.connect(self.move_roll)
        self.roll_slider.sliderReleased.connect(self.release_roll)
        self.stick = Stick()
        motion_layout.addWidget(self.stick, 1)
        self.speed = QSlider(Qt.Horizontal)
        self.speed.setRange(1, 100)
        self.speed.setValue(10)
        self.axes = QLabel()
        self.axes.setWordWrap(True)
        motion_layout.addWidget(self.axes)
        motion_layout.addWidget(self.speed)
        row2 = QHBoxLayout()
        self.center_button = QPushButton("В центр")
        self.settings_button = QPushButton("Считать настройки")
        self.edit_settings_button = QPushButton("Изменить настройки")
        self.settings_label = QLabel("Профиль 02: настройки пока не считаны")
        export = QPushButton("Сохранить JSON отчёт")
        save_log = QPushButton("Сохранить журнал")
        for w in (self.settings_button, self.edit_settings_button):
            row2.addWidget(w)
        self.atti_label.setWordWrap(True)
        self.atti_label.setMaximumWidth(120)
        self.atti_label.setProperty('role', 'muted')
        self.settings_label.setWordWrap(True)
        profile_layout.addWidget(self.settings_label)
        profile_layout.addLayout(row2)
        profile_layout.addStretch()
        motion_layout.addWidget(self.center_button)
        for control_option in (self.stand, self.dual_axis, self.hold_motion, self.demo):
            motion_layout.addWidget(control_option)
        preset_row = QHBoxLayout()
        self.preset_slot = QComboBox()
        for slot in SLOTS:
            self.preset_slot.addItem(f"Позиция {slot}", slot)
        self.save_position_button = QPushButton("Сохранить текущую позицию")
        self.preset_label = QLabel()
        self.preset_label.setWordWrap(True)
        quick = QHBoxLayout()
        self.preset_buttons = []
        for index, slot in enumerate(SLOTS):
            button = QPushButton()
            button.setProperty('role', 'preset')
            button.clicked.connect(lambda checked=False, index=index: self.select_position(index))
            quick.addWidget(button, 1)
            self.preset_buttons.append(button)
        preset_layout.addLayout(quick)
        self.hotkeys_button = QPushButton("Назначить клавиши")
        self.hotkeys_button.clicked.connect(self.edit_hotkeys)
        for widget in (self.preset_slot, self.save_position_button, self.hotkeys_button):
            preset_row.addWidget(widget)
        preset_layout.addLayout(preset_row)
        preset_layout.addWidget(self.preset_label)
        timing_form = QFormLayout()
        self.preset_duration = QSpinBox()
        self.preset_duration.setRange(1, 10)
        self.preset_delay = QSpinBox()
        self.preset_delay.setRange(0, 5)
        timing_form.addRow(QLabel("Время перехода (меньше — быстрее)"), self.preset_duration)
        timing_form.addRow(QLabel("Задержка перед стартом"), self.preset_delay)
        preset_layout.addLayout(timing_form)
        self.preset_duration.valueChanged.connect(self.save_preset_timing)
        self.preset_delay.valueChanged.connect(self.save_preset_timing)
        preset_layout.addStretch()
        self.waypoint_editor = WaypointEditor(self.preferences, self.t)
        self.route_modes.addTab(self.waypoint_editor, 'Точки маршрута')
        quick_route = QWidget()
        quick_route_layout = QVBoxLayout(quick_route)
        quick_route_layout.setContentsMargins(0, 8, 0, 0)
        self.route_modes.addTab(quick_route, 'Две сохранённые позиции')
        self.route_modes.addTab(presets_card, 'Пресеты')
        self.route_modes.addTab(profile_card, 'Профиль')
        route_row = QHBoxLayout()
        self.route_start = QComboBox()
        self.route_end = QComboBox()
        for slot in SLOTS:
            for box in (self.route_start, self.route_end):
                box.addItem(f"Позиция {slot}", slot)
        self.route_end.setCurrentIndex(1)
        self.route_duration = QSpinBox()
        self.route_duration.setRange(1, 10)
        self.route_duration.setValue(8)
        self.route_duration.setSuffix(" с")
        self.route_pause = QSpinBox()
        self.route_pause.setRange(0, 5)
        self.route_pause.setValue(2)
        self.route_pause.setSuffix(" с")
        self.route_button = QPushButton("Начать маршрут")
        self.route_button.setProperty('role', 'primary')
        for widget in (QLabel("От"), self.route_start, QLabel("До"), self.route_end):
            route_row.addWidget(widget)
        quick_route_layout.addLayout(route_row)
        timing = QHBoxLayout()
        for widget in (QLabel("Длительность"), self.route_duration, QLabel("Пауза"), self.route_pause):
            timing.addWidget(widget)
        timing.addStretch()
        timing.addWidget(self.route_button)
        quick_route_layout.addLayout(timing)
        quick_route_layout.addStretch()
        note = QLabel("Перед движением освободите ход осей. STOP прерывает джойстик и маршрут.")
        note.setWordWrap(True)
        note.setProperty('role', 'muted')
        motion_layout.addWidget(note)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(2000)
        diagnostic_layout.addWidget(QLabel("Журнал сеанса"))
        diagnostic_layout.addWidget(self.log)
        files = QHBoxLayout()
        files.addWidget(export)
        files.addWidget(save_log)
        files.addStretch()
        diagnostic_layout.addLayout(files)
        self.scan.clicked.connect(lambda: self.start(self.worker.session.scan))
        self.connect_button.clicked.connect(self.connect_selected)
        self.saved_button.clicked.connect(self.connect_saved)
        self.disconnect_button.clicked.connect(lambda: self.start(self.worker.session.disconnect))
        self.demo.toggled.connect(self.demo_changed)
        self.stick.changed.connect(self.preview)
        self.stick.changed.connect(self.move_stand)
        self.stick.released.connect(self.release_stand)
        self.stand.toggled.connect(self.refresh)
        self.stand.toggled.connect(lambda: self.preview(self.stick.point.x(), self.stick.point.y()))
        self.dual_axis.toggled.connect(lambda: self.preview(self.stick.point.x(), self.stick.point.y()))
        self.speed.valueChanged.connect(lambda: self.preview(self.stick.point.x(), self.stick.point.y()))
        stop.clicked.connect(self.stop_stand)
        self.stop_shortcut = QShortcut(QKeySequence('Esc'), self)
        self.stop_shortcut.setAutoRepeat(False)
        self.stop_shortcut.activated.connect(self.stop_stand)
        self.center_button.clicked.connect(self.center_stand)
        self.settings_button.clicked.connect(self.read_profile)
        self.edit_settings_button.clicked.connect(self.edit_profile)
        self.save_position_button.clicked.connect(self.save_position)
        self.route_button.clicked.connect(self.start_route)
        self.waypoint_editor.capture_requested.connect(self.capture_waypoint)
        self.waypoint_editor.play_requested.connect(self.start_waypoints)
        self.route_start.currentIndexChanged.connect(self.refresh)
        self.route_end.currentIndexChanged.connect(self.refresh)
        self.preset_slot.currentIndexChanged.connect(self.show_preset)
        self.preset_shortcuts = []
        for index, slot in enumerate(SLOTS):
            shortcut = QShortcut(QKeySequence.fromString(self.keys[index], QKeySequence.PortableText), self)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(lambda index=index: self.preset_hotkey(index))
            self.preset_shortcuts.append(shortcut)
        export.clicked.connect(self.export)
        save_log.clicked.connect(self.save_log)
        dynamic = {self.status, self.atti_label, self.settings_label}
        self.localized_widgets = [(widget, widget.text())
                                  for kind in (QLabel, QPushButton, QCheckBox)
                                  for widget in root.findChildren(kind)
                                  if widget not in dynamic and widget.text() in MESSAGES]
        self.language_select.currentIndexChanged.connect(self.change_language)
        try:
            self.presets = load_presets(self.preset_file)
        except (OSError, ValueError, TypeError) as error:
            self.event_received("status", f"Ошибка чтения пресетов: {error}")
        self.apply_language()

    def t(self, message, **values):
        return translate(self.language, message, **values)

    def open_screen(self, key):
        self.screen = key
        self.page_title.setText(self.t(self.screen_names[key]))
        self.home_button.setVisible(key != 'home')
        self.home_button.setText('‹  ' + self.t('Настройки' if key == 'diag' else 'Устройство'))
        self.tabs.setCurrentIndex({'home': 2, 'diag': 1, 'settings': 3}.get(key, 0))
        self.work_layout.setStretch(0, 5 if key in ('track', 'presets') else 0)
        self.motion_panel.setVisible(key in ('stick', 'track', 'presets'))
        self.route_modes.setVisible(key not in ('stick', 'home', 'diag'))
        index = {'track': 0, 'pair': 1, 'presets': 2, 'profile': 3}.get(key)
        if index is not None:
            self.route_modes.setCurrentIndex(index)

    def change_language(self):
        self.language = self.language_select.currentData()
        self.preferences.setValue('language', self.language)
        self.preferences.sync()
        self.apply_language()

    def apply_language(self):
        for widget, message in self.localized_widgets:
            widget.setText(self.t(message))
        for index, message in enumerate(('Управление', 'Диагностика')):
            self.tabs.setTabText(index, self.t(message))
        for index, message in enumerate(('Точки маршрута', 'Между пресетами', 'Пресеты', 'Профиль')):
            self.route_modes.setTabText(index, self.t(message))
        for tile in self.tiles:
            label = self.t(self.screen_names[tile.property('screen')])
            tile.setText(tile.property('glyph') + '\n' + label)
            tile.setAccessibleName(label)
        self.open_screen(self.screen)
        self.waypoint_editor.localize()
        self.gatt.setPlaceholderText(self.t('Здесь появятся сервисы, характеристики, свойства и дескрипторы GATT'))
        for spin in (self.route_duration, self.route_pause, self.preset_duration, self.preset_delay):
            spin.setSuffix(self.t(' с'))
        self.status.setText(status_text(self.language, self.status_message))
        self.status.setVisible(bool(self.status_message))
        self.atti_label.setText(self.t(self.atti_message))
        self.render_profile()
        self.preview(self.stick.point.x(), self.stick.point.y())
        self.show_preset()
        self.show_route_points()
        for index in range(self.devices.count()):
            label = self.devices.itemText(index)
            if label.startswith('Ronin-SC · '):
                self.devices.setItemText(index, self.t('Ronin-SC · сохранён'))
            elif self.language == 'en':
                self.devices.setItemText(index, label.replace('Без имени |', 'Unnamed device |'))
            else:
                self.devices.setItemText(index, label.replace('Unnamed device |', 'Без имени |'))
        self.refresh()

    def render_profile(self):
        if self.profile is None:
            self.settings_label.setText(self.t(self.profile_message))
        else:
            self.settings_label.setText(self.t(
                'Профиль 02 · скорость Pan {pan_speed}, Tilt {tilt_speed} · плавность Pan {pan_smoothing}, Tilt {tilt_smoothing}',
                **self.profile))

    def refresh(self):
        idle = not self.busy and not self.closing
        state = self.t("●  Подключено" if self.connected else "○  Нет подключения")
        if self.connection_label.text() != state:
            self.connection_label.setText(state)
            self.connection_label.setProperty('role', 'connected' if self.connected else 'muted')
            self.connection_label.style().unpolish(self.connection_label)
            self.connection_label.style().polish(self.connection_label)
        self.saved_button.setVisible(bool(self.saved_address) and not self.connected)
        self.saved_button.setEnabled(idle and not self.connected)
        self.scan.setEnabled(idle and not self.connected)
        self.scan.setVisible(not self.connected)
        self.connect_button.setVisible(not self.connected and self.devices.count() > 0)
        self.devices.setVisible(not self.connected and self.devices.count() > 0)
        self.disconnect_button.setVisible(self.connected)
        self.connect_button.setEnabled(idle and not self.connected and self.devices.count() > 0)
        self.disconnect_button.setEnabled(idle and self.connected)
        self.devices.setEnabled(idle and not self.connected)
        self.demo.setEnabled(not self.connected and idle)
        self.demo.setVisible(not self.connected)
        eligible = self.connected and self.devices.currentData() == ADDRESS and not self.closing
        self.stand.setEnabled(eligible and idle)
        self.hold_motion.setEnabled(eligible and idle and self.stand.isChecked())
        self.dual_axis.setEnabled(eligible and idle)
        self.center_button.setEnabled(eligible and idle and self.stand.isChecked())
        self.save_position_button.setEnabled(eligible and idle)
        start, target = self.route_start.currentData(), self.route_end.currentData()
        self.route_button.setEnabled(eligible and idle and self.stand.isChecked()
                                     and start != target and start in self.presets and target in self.presets)
        self.waypoint_editor.set_controls(idle, eligible and idle, eligible and idle and self.stand.isChecked())
        for control in (self.route_start, self.route_end, self.route_duration, self.route_pause, self.preset_duration, self.preset_delay):
            control.setEnabled(idle)
        self.settings_button.setEnabled(eligible and idle)
        self.edit_settings_button.setEnabled(eligible and idle and self.profile is not None)
        self.roll_slider.setEnabled(eligible and self.stand.isChecked() and (idle or self.roll_input is not None))
        self.stick.setEnabled((self.demo.isChecked() and not self.connected and idle)
                              or (eligible and self.stand.isChecked() and (idle or self.motion_stop is not None)))
        self.speed.setEnabled(self.demo.isChecked() and idle)
        self.speed.setVisible(self.demo.isChecked())
        self.hotkeys_button.setEnabled(idle)
        for button in self.preset_buttons:
            button.setEnabled(idle)

    def demo_changed(self):
        self.stick.reset()
        self.refresh()

    def preview(self, x, y):
        if self.connected:
            if not self.stand.isChecked():
                self.axes.setText(self.t('Включите управление, чтобы двигать Ronin.'))
            elif self.dual_axis.isChecked():
                pan, tilt = dual_axis_offsets(x, y)
                self.axes.setText(f"Pan {pan / 170:+.0%}    Tilt {tilt / 152:+.0%}")
            else:
                self.axes.setText(self.t('Потяните стик: горизонталь — Pan, вертикаль — Tilt.'))
            return
        if not self.demo.isChecked():
            self.axes.setText(self.t('Подключите Ronin или включите демо.'))
            return
        pan, tilt = preview_axes(x, y, self.speed.value())
        self.axes.setText(self.t('Демо: Pan {pan:+.2f}, Tilt {tilt:+.2f} · лимит {speed}%',
                                 pan=pan, tilt=tilt, speed=self.speed.value()))

    def start(self, factory):
        self.busy = True
        self.demo.setChecked(False)
        self.stick.reset()
        self.refresh()
        self.worker.submit(factory)

    def connect_selected(self):
        address = self.devices.currentData()
        self.start(lambda: self.worker.session.connect(address))

    def connect_saved(self):
        address = self.saved_address
        if not address or address != ADDRESS or self.connected or self.busy:
            return
        index = self.devices.findData(address)
        if index < 0:
            self.devices.addItem(self.t("Ronin-SC · сохранён"), address)
            index = self.devices.count() - 1
        self.devices.setCurrentIndex(index)
        self.start(lambda: self.worker.session.connect_saved(address))

    def move_roll(self, step):
        if self.roll_input is not None:
            self.worker.loop.call_soon_threadsafe(self.roll_input.__setitem__, 0, step)
            return
        if not step or self.busy or not self.roll_slider.isEnabled() or not self.roll_slider.isSliderDown():
            return
        self.busy = True
        state = self.roll_input = [step]
        address = self.devices.currentData()
        stop = self.motion_stop = asyncio.Event()
        self.refresh()
        self.worker.submit(lambda: pulse(self.worker.session, address, None, stop, hold=True, roll_step=lambda: state[0]))

    def release_roll(self):
        if self.roll_input is not None:
            self.release_stand()
        self.roll_slider.setValue(0)

    def finished(self):
        self.roll_input = None
        self.roll_slider.setValue(0)
        self.motion_stop = None
        self.motion_axes = None
        self.center_stop = None
        self.route_stop = None
        self.busy = False
        if self.closing:
            self.worker.close()
            return
        self.refresh()

    def move_stand(self, x, y):
        if self.motion_axes is not None and self.stick.dragging:
            offsets = dual_axis_offsets(x, y)
            self.worker.loop.call_soon_threadsafe(self.motion_axes.__setitem__, 0, offsets)
            return
        if (self.busy or self.closing or self.gesture_used or not self.stick.dragging
                or not self.stand.isChecked() or not self.connected):
            return
        direction = joystick_direction(x, y)
        dual = self.dual_axis.isChecked()
        offsets = dual_axis_offsets(x, y) if dual else None
        if (dual and offsets == (0, 0)) or (not dual and direction is None):
            return
        self.gesture_used = True
        self.busy = True
        stop = self.motion_stop = asyncio.Event()
        address = self.devices.currentData()
        hold = self.hold_motion.isChecked()
        axes = self.motion_axes = [offsets] if dual and hold else None
        sample = (lambda: axes[0]) if axes is not None else (lambda: offsets) if dual else None
        self.refresh()
        self.worker.submit(lambda: pulse(self.worker.session, address, direction, stop, hold=hold, axes=sample))

    def release_stand(self):
        self.gesture_used = False
        if self.motion_stop is not None:
            self.worker.loop.call_soon_threadsafe(self.motion_stop.set)

    def center_stand(self):
        if not self.center_button.isEnabled():
            return
        self.busy = True
        stop = self.center_stop = asyncio.Event()
        address = self.devices.currentData()
        self.stick.reset()
        self.refresh()
        self.worker.submit(lambda: center(self.worker.session, address, stop))

    def release_manual_controls(self):
        self.release_stand()
        self.roll_slider.setSliderDown(False)
        self.roll_slider.setValue(0)
        self.stick.reset()

    def cancel_motion(self):
        self.release_manual_controls()
        if self.center_stop is not None:
            self.worker.loop.call_soon_threadsafe(self.center_stop.set)
        if self.route_stop is not None:
            self.worker.loop.call_soon_threadsafe(self.route_stop.set)

    def stop_stand(self):
        self.cancel_motion()
        self.stand.setChecked(False)

    def event_received(self, kind, value):
        if kind == "status":
            if value == 'GATT обнаружен. Авторизация Ronin и моторы не проверены.':
                value = 'Bluetooth подключён.'
            self.status_message = value
            translated = status_text(self.language, value)
            self.status.setText(translated)
            self.status.setVisible(bool(translated))
            self.log.appendPlainText(f"{datetime.now():%H:%M:%S} {translated}")
        elif kind == "devices":
            self.devices.clear()
            for d in value:
                self.devices.addItem(f"{self.t(d['name'])} | {d['address']} | {d['rssi']} dBm", d['address'])
        elif kind == "gatt":
            self.gatt.setPlainText(json.dumps(value, ensure_ascii=False, indent=2))
        elif kind == "connected":
            for reading in self.angle_values.values():
                reading.setText('—')
            self.connected = value
            if value and self.devices.currentData() == ADDRESS:
                self.saved_address = ADDRESS
                self.preferences.setValue('last_ronin', ADDRESS)
                self.preferences.sync()
            self.profile = None
            self.hold_motion.setChecked(False)
            live = value and self.devices.currentData() == ADDRESS and not self.closing
            self.atti_message = "ATTI: получаю углы…" if live else "ATTI: показаний пока нет"
            self.atti_label.setText(self.t(self.atti_message))
            if not self.closing:
                self.worker.set_live_attitude(live)
            self.profile_message = "Профиль 02: настройки пока не считаны"
            self.render_profile()
            self.demo.setChecked(False)
            self.stop_stand()
        elif kind == "atti":
            if self.connected:
                for axis, reading in self.angle_values.items():
                    reading.setText(f"{value[axis]:+.1f}°")
                self.atti_message = f"ATTI · {datetime.now():%H:%M:%S}"
                self.atti_label.setText(self.atti_message)
            return
        elif kind == "atti_stale" and self.connected:
            for reading in self.angle_values.values():
                reading.setText('—')
            self.atti_message = "ATTI: жду свежие показания…"
            self.atti_label.setText(self.t(self.atti_message))
            return
        elif kind == "presets":
            self.presets = value
            self.show_preset()
            self.show_route_points()
        elif kind == 'waypoint_captured':
            self.waypoint_editor.add(value)
        elif kind == 'route_cycle':
            cycle, total = value
            self.log.appendPlainText(self.t('Цикл {n} из {total}', n=cycle, total=total))
        elif kind == 'waypoint_missed':
            cycle, total, index, target, actual = value
            measured = '—' if actual is None else f"{actual['pan']:.1f}° / {actual['tilt']:.1f}°"
            self.log.appendPlainText(self.t(
                'Цикл {n}/{total}, точка {i}. Цель Pan/Tilt {pan:.1f}° / {tilt:.1f}°. ATTI {actual}',
                n=cycle, total=total, i=index, pan=target['pan'], tilt=target['tilt'], actual=measured))
        elif kind in ('waypoint_reached', 'waypoint_moving'):
            index, count = value
            text = 'Точка {index} из {count}' if kind == 'waypoint_reached' else 'Переход к точке {index} из {count}'
            self.waypoint_editor.count.setText(self.t(text, index=index, count=count))
        elif kind == "profile" and self.connected:
            self.profile = value
            self.render_profile()
        elif kind == "profile_error" and self.connected:
            self.profile = None
            self.profile_message = "Профиль 02: настройки не получены"
            self.render_profile()
        self.refresh()

    def save_preset_timing(self):
        slot = self.preset_slot.currentData()
        self.preferences.setValue(f'preset_duration/{slot}', self.preset_duration.value())
        self.preferences.setValue(f'preset_delay/{slot}', self.preset_delay.value())

    def show_preset(self):
        slot = self.preset_slot.currentData()
        angles = self.presets.get(slot)
        with QSignalBlocker(self.preset_duration), QSignalBlocker(self.preset_delay):
            self.preset_duration.setValue(self.preferences.value(f'preset_duration/{slot}', 8, type=int))
            self.preset_delay.setValue(self.preferences.value(f'preset_delay/{slot}', 0, type=int))
        for index, number in enumerate(SLOTS):
            self.preset_slot.setItemText(index, self.t('Позиция {slot}', slot=number))
        if angles is None:
            self.preset_label.setText(self.t("Выберите слот и сохраните текущую позицию."))
        else:
            self.preset_label.setText(f"Pan {angles['pan']:+.1f}°  Tilt {angles['tilt']:+.1f}°  "
                f"Roll {angles['roll']:+.1f}°")
        for index, button in enumerate(self.preset_buttons):
            number = SLOTS[index]
            key = QKeySequence.fromString(self.keys[index], QKeySequence.PortableText).toString()
            button.setText(f"{number:02}\n{key or '—'}")
            button.setProperty('selected', number == slot)
            button.setProperty('filled', number in self.presets)
            hint = 'Позиция {slot}' if number in self.presets else 'Позиция {slot} пока пуста'
            button.setToolTip(self.t(hint, slot=number))
            button.setAccessibleName(self.t(hint, slot=number))
            button.style().unpolish(button)
            button.style().polish(button)

    def preset_hotkey(self, index):
        focus = QApplication.focusWidget()
        if QApplication.activePopupWidget() is not None:
            return
        while focus is not None:
            if isinstance(focus, (QLineEdit, QAbstractSpinBox, QPlainTextEdit, QKeySequenceEdit)):
                return
            focus = focus.parentWidget()
        self.select_position(index)

    def edit_hotkeys(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(self.t("Клавиши пресетов"))
        form = QFormLayout(dialog)
        form.addRow(QLabel(self.t("Нажмите клавишу или сочетание. Пустое поле отключает клавишу.")))
        edits = []
        for slot, key in zip(SLOTS, self.keys):
            editor = QKeySequenceEdit(QKeySequence.fromString(key, QKeySequence.PortableText))
            editor.setMaximumSequenceLength(1)
            editor.setClearButtonEnabled(True)
            line = editor.findChild(QLineEdit)
            if line is not None:
                line.setPlaceholderText(self.t('Нажмите клавишу'))
            form.addRow(self.t('Позиция {slot}', slot=slot), editor)
            edits.append(editor)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText(self.t("Сохранить"))
        buttons.button(QDialogButtonBox.Cancel).setText(self.t("Отмена"))
        form.addRow(buttons)

        def save():
            keys = [edit.keySequence().toString(QKeySequence.PortableText) for edit in edits]
            used = [key for key in keys if key]
            if len(set(used)) != len(used) or any(key in {'Esc', 'Tab', 'Backtab', 'Return', 'Enter', 'Space'} for key in used):
                QMessageBox.warning(dialog, self.t("Проверьте клавиши"), self.t(
                    "Назначьте разные клавиши. Esc, Tab, Enter и пробел заняты управлением окна."))
                return
            self.keys = keys
            for slot, key, shortcut in zip(SLOTS, keys, self.preset_shortcuts):
                shortcut.setKey(QKeySequence.fromString(key, QKeySequence.PortableText))
                self.preferences.setValue(f'preset_key/{slot}', key)
            self.preferences.sync()
            self.show_preset()
            dialog.accept()

        buttons.accepted.connect(save)
        buttons.rejected.connect(dialog.reject)
        dialog.exec()

    def show_route_points(self):
        for index, slot in enumerate(SLOTS):
            angles = self.presets.get(slot)
            label = (f"{slot}: Pan {angles['pan']:+.1f}° / Tilt {angles['tilt']:+.1f}°" if angles
                     else self.t('{slot}: пусто', slot=slot))
            self.route_start.setItemText(index, label)
            self.route_end.setItemText(index, label)

    def start_route(self):
        if not self.route_button.isEnabled():
            return
        first = self.presets[self.route_start.currentData()]
        second = self.presets[self.route_end.currentData()]
        self.launch_route(first, second, self.route_duration.value(), self.route_pause.value())

    def capture_waypoint(self):
        if not self.waypoint_editor.add_button.isEnabled():
            return
        address = self.devices.currentData()

        async def capture():
            angles = await read_attitude(self.worker.session, address)
            self.bridge.event.emit('atti', angles)
            self.bridge.event.emit('waypoint_captured', angles)

        self.start(capture)

    def start_waypoints(self, cycles):
        if not self.waypoint_editor.play_button.isEnabled():
            return
        address = self.devices.currentData()
        points = tuple(self.waypoint_editor.points)
        tolerance = self.waypoint_editor.tolerance.value()
        round_trip = self.waypoint_editor.round_trip.isChecked()
        stop = self.route_stop = asyncio.Event()

        async def move():
            angles, message = await follow_waypoints(self.worker.session, address, points, stop, self.bridge.event.emit, round_trip, cycles, tolerance)
            if angles is not None:
                self.bridge.event.emit('atti', angles)
            self.bridge.event.emit('status', message)

        self.start(move)

    def launch_route(self, first, second, duration, pause, delay=0):
        address = self.devices.currentData()
        stop = self.route_stop = asyncio.Event()

        async def move():
            if delay:
                self.bridge.event.emit('status', 'Задержка перед стартом')
                try:
                    await asyncio.wait_for(stop.wait(), delay)
                    self.bridge.event.emit('status', 'Маршрут остановлен.')
                    return
                except TimeoutError:
                    pass
            if first is None and not -30 <= second['roll'] <= 30:
                raise ValueError('Roll пресета вне диапазона ±30°')
            angles, message = await follow_route(self.worker.session, address, first, second, duration, pause, stop)
            if first is None and angles is not None and not stop.is_set() and at_point(angles, second):
                angles, message = await recall_roll(self.worker.session, address, second['roll'], angles, stop)
                if not stop.is_set() and not at_point(angles, second):
                    message = 'Конечная точка не подтверждена. Показан фактический угол.'
            if angles is not None:
                self.bridge.event.emit("atti", angles)
            self.bridge.event.emit("status", message)

        self.start(move)

    def select_position(self, index):
        self.preset_slot.setCurrentIndex(index)
        angles = self.presets.get(self.preset_slot.currentData())
        address = self.devices.currentData()
        if (angles is None or not self.stand.isChecked() or not self.connected
                or self.busy or self.closing or address != ADDRESS):
            return
        self.launch_route(None, angles, self.preset_duration.value(), 0, self.preset_delay.value())

    def save_position(self):
        if not self.save_position_button.isEnabled():
            return
        slot = self.preset_slot.currentData()
        address = self.devices.currentData()

        async def read_and_save():
            angles = await read_attitude(self.worker.session, address)
            presets = save_preset(self.preset_file, slot, angles)
            self.bridge.event.emit("atti", angles)
            self.bridge.event.emit("presets", presets)
            self.bridge.event.emit("status", f"Позиция {slot} сохранена")

        self.start(read_and_save)

    def read_profile(self):
        if not self.settings_button.isEnabled():
            return
        address = self.devices.currentData()
        self.profile = None
        self.profile_message = "Профиль 02: ожидаю ответ Ronin…"
        self.render_profile()

        async def read():
            try:
                settings = await read_settings(self.worker.session, address)
            except Exception:
                self.bridge.event.emit("profile_error", None)
                raise
            self.bridge.event.emit("profile", settings)

        self.start(read)

    def edit_profile(self):
        if not self.edit_settings_button.isEnabled():
            return
        baseline = self.profile.copy()
        address = self.devices.currentData()
        dialog = QDialog(self)
        dialog.setWindowTitle(self.t("Настройки Pan и Tilt · профиль 02"))
        form = QFormLayout(dialog)
        inputs = {}
        for key, label, maximum in (
            ('pan_speed', 'Скорость Pan', 100), ('tilt_speed', 'Скорость Tilt', 100),
            ('pan_smoothing', 'Плавность Pan', 30), ('tilt_smoothing', 'Плавность Tilt', 30),
        ):
            spin = QSpinBox(dialog)
            spin.setRange(0, maximum)
            spin.setValue(baseline[key])
            form.addRow(self.t(label), spin)
            inputs[key] = spin
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(self.t("Применить"))
        buttons.button(QDialogButtonBox.Cancel).setText(self.t("Отмена"))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.Accepted or not self.connected or self.profile != baseline:
            return
        requested = {key: spin.value() for key, spin in inputs.items()}
        if requested == baseline:
            return
        self.profile = None
        self.profile_message = "Профиль 02: применяю и проверяю настройки…"
        self.render_profile()

        async def apply():
            try:
                observed, message = await apply_settings(self.worker.session, address, baseline, requested)
            except Exception:
                self.bridge.event.emit("profile_error", None)
                raise
            self.bridge.event.emit("profile", observed)
            self.bridge.event.emit("status", message)

        self.start(apply)

    def export(self):
        if self.busy:
            self.event_received("status", "Дождитесь завершения BLE операции перед экспортом")
            return
        path, _ = QFileDialog.getSaveFileName(self, self.t("Сохранить отчёт"), "ble-report.json", "JSON (*.json)")
        if path:
            async def save():
                self.worker.session.export(path)
                self.bridge.event.emit("status", "Отчёт сохранён: " + path)
            self.start(save)

    def save_log(self):
        from pathlib import Path
        path, _ = QFileDialog.getSaveFileName(self, self.t("Сохранить журнал"), "session.log", "Log (*.log)")
        if path:
            try:
                Path(path).write_text(self.log.toPlainText(), encoding="utf-8")
            except OSError as error:
                self.event_received("status", str(error))

    def changeEvent(self, event):
        if event.type() == QEvent.ActivationChange and not self.isActiveWindow() and hasattr(self, "stick"):
            self.release_manual_controls()
        super().changeEvent(event)

    def exit_application(self):
        self.exit_requested = True
        self.close()

    def closeEvent(self, event):
        if self.can_close:
            event.accept()
        elif self.minimize_on_close.isChecked() and not self.exit_requested and not self.closing:
            event.ignore()
            self.release_manual_controls()
            self.showMinimized()
        else:
            event.ignore()
            if not self.closing:
                self.closing = True
                self.stop_stand()
                self.refresh()
                if not self.busy:
                    self.worker.close()

    def closed(self):
        self.can_close = True
        self.close()


def main():
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(ICON)))
    window = Window()
    style_native_caption(window)
    window.show()
    if "--smoke-test" in sys.argv:
        from PySide6.QtCore import QTimer
        QTimer.singleShot(500, window.exit_application)
    return app.exec()


if __name__ == "__main__":
    main()
