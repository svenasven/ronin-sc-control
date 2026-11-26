"""Waypoint editor kept alongside the physical-style joystick."""
from dataclasses import asdict, replace
import json
import math

from PySide6.QtCore import Qt, QPointF, QRectF, QSignalBlocker, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QInputDialog, QDoubleSpinBox, QCheckBox, QMessageBox, QLabel, QListWidget, QPushButton, QSpinBox, QHBoxLayout, QVBoxLayout, QWidget

from .route import MAX_WAYPOINTS, Waypoint, route_legs


class RoutePlot(QWidget):
    """Pan/Tilt composition map in degrees, shared scale for both axes."""
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.setMinimumHeight(95)

    def coordinates(self):
        area = QRectF(self.rect()).adjusted(18, 15, -18, -15)
        pan_span = max(85, max((abs(p.pan) for p in self.editor.points), default=0))
        tilt_span = max(30, max((abs(p.tilt) for p in self.editor.points), default=0))
        scale = min(area.width() / (2 * pan_span), area.height() / (2 * tilt_span))
        points = [area.center() + QPointF(p.pan, -p.tilt) * scale for p in self.editor.points]
        return area, scale, points

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.editor.ready:
            _, _, points = self.coordinates()
            hits = [(math.hypot(p.x()-event.position().x(), p.y()-event.position().y()), i)
                    for i, p in enumerate(points)]
            if hits:
                distance, index = min(hits)
                if distance <= 12:
                    self.editor.point_list.setCurrentRow(index)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        area, scale, points = self.coordinates()
        origin = area.center()
        painter.fillRect(self.rect(), QColor('#18181a'))
        painter.setPen(QPen(QColor('#363639'), 1, Qt.DotLine))
        for mark in range(-75, 76, 15):
            x = origin.x() + mark * scale
            painter.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
        for mark in (-30, -15, 0, 15, 30):
            y = origin.y() + mark * scale
            painter.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
        painter.setPen(QPen(QColor('#a0a0a5'), 1.5))
        for start, end in zip(points, points[1:]):
            painter.drawLine(start, end)
        selected = self.editor.point_list.currentRow()
        for i in sorted(range(len(points)), key=lambda i: i == selected):
            pos = points[i]
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor('#ffcf50' if i == selected else '#dedee1'))
            painter.drawEllipse(pos, 9, 9)
            painter.setPen(QColor('#111113'))
            painter.drawText(QRectF(pos.x()-9, pos.y()-9, 18, 18), Qt.AlignCenter, str(i+1))


class WaypointEditor(QWidget):
    capture_requested = Signal()
    play_requested = Signal(int)

    def __init__(self, preferences, translate):
        super().__init__()
        self.preferences = preferences
        self.t = translate
        self.points = []
        self.ready = self.capture_ready = self.can_play = False
        try:
            data = json.loads(preferences.value('route_draft', '[]', type=str))
            if not isinstance(data, list) or len(data) > MAX_WAYPOINTS:
                raise ValueError('Invalid route draft')
            points = [Waypoint(**item) for item in data]
            if any(not all(type(v) in (float, int) and math.isfinite(v) for v in p.angles.values())
                   or type(p.duration) is not int or not 1 <= p.duration <= 10
                   or type(p.pause) is not int or not 0 <= p.pause <= 5 for p in points):
                raise ValueError('Invalid route point')
            self.points = points
        except (TypeError, ValueError):
            pass

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 12)
        self.title = QLabel()
        self.title.setProperty('role', 'section')
        layout.addWidget(self.title)
        library = QHBoxLayout()
        self.open_button = QPushButton()
        self.store_button = QPushButton()
        self.round_trip = QCheckBox()
        self.cycles = QSpinBox()
        self.cycles.setRange(1, 99)
        self.round_trip.setChecked(preferences.value('route_round_trip', False, type=bool))
        self.cycles.setValue(preferences.value('route_cycles', 1, type=int))
        self.cycles_label = QLabel()
        for widget in (self.open_button, self.store_button, self.round_trip, self.cycles_label, self.cycles):
            library.addWidget(widget)
        layout.addLayout(library)
        self.store_button.clicked.connect(self.store_named)
        self.open_button.clicked.connect(self.open_named)
        self.round_trip.toggled.connect(self.playback_changed)
        self.cycles.valueChanged.connect(self.playback_changed)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setProperty('role', 'muted')
        layout.addWidget(self.hint)
        self.point_list = QListWidget()
        self.plot = RoutePlot(self)
        layout.addWidget(self.plot, 1)
        self.point_list.setMinimumHeight(60)
        self.point_list.setAlternatingRowColors(True)
        empty_layout = QVBoxLayout(self.point_list.viewport())
        self.empty_label = QLabel()
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setWordWrap(True)
        self.empty_label.setProperty('role', 'muted')
        self.empty_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        empty_layout.addWidget(self.empty_label)
        layout.addWidget(self.point_list, 1)
        actions = QHBoxLayout()
        self.add_button = QPushButton()
        self.up_button = QPushButton('↑')
        self.down_button = QPushButton('↓')
        self.remove_button = QPushButton()
        for button in (self.add_button, self.up_button, self.down_button, self.remove_button):
            actions.addWidget(button)
        layout.addLayout(actions)
        timing = QHBoxLayout()
        self.duration_label, self.pause_label = QLabel(), QLabel()
        self.duration, self.pause = QSpinBox(), QSpinBox()
        self.duration.setRange(1, 10)
        self.pause.setRange(0, 5)
        self.play_button = QPushButton()
        self.play_button.setProperty('role', 'primary')
        for widget in (self.duration_label, self.duration, self.pause_label, self.pause):
            timing.addWidget(widget)
        self.tolerance_label = QLabel()
        self.tolerance = QDoubleSpinBox()
        self.tolerance.setDecimals(1)
        self.tolerance.setRange(.3, 20)
        self.tolerance.setSingleStep(.5)
        self.tolerance.setSuffix('°')
        self.tolerance.setValue(preferences.value('route_tolerance', 3., type=float))
        self.tolerance.valueChanged.connect(self.playback_changed)
        timing.addWidget(self.tolerance_label)
        timing.addWidget(self.tolerance)
        timing.addStretch()
        layout.addLayout(timing)
        footer = QHBoxLayout()
        self.count = QLabel()
        self.count.setWordWrap(True)
        footer.addWidget(self.count, 1)
        footer.addWidget(self.play_button)
        layout.addLayout(footer)

        self.point_list.currentRowChanged.connect(self.update_controls)
        self.duration.valueChanged.connect(self.edit_times)
        self.pause.valueChanged.connect(self.edit_times)
        self.add_button.clicked.connect(self.capture_requested.emit)
        self.play_button.clicked.connect(lambda: self.play_requested.emit(self.cycles.value()))
        self.up_button.clicked.connect(lambda: self.reorder(-1))
        self.down_button.clicked.connect(lambda: self.reorder(1))
        self.remove_button.clicked.connect(self.remove)
        self.localize()

    def library(self):
        return json.loads(self.preferences.value('route_library', '{}', type=str))

    def store_named(self):
        name, ok = QInputDialog.getText(self, self.t('Сохранить маршрут'), self.t('Название маршрута'))
        name = name.strip()
        if not ok or not name:
            return
        routes = self.library()
        if name in routes and QMessageBox.question(self, name, self.t('Заменить сохранённый маршрут?')) != QMessageBox.Yes:
            return
        routes[name] = dict(points=[asdict(p) for p in self.points],
                            round_trip=self.round_trip.isChecked(), cycles=self.cycles.value(), tolerance=self.tolerance.value())
        self.preferences.setValue('route_library', json.dumps(routes, ensure_ascii=False))
        self.update_controls()

    def open_named(self):
        routes = self.library()
        if not routes:
            return
        name, ok = QInputDialog.getItem(self, self.t('Открыть маршрут'), self.t('Название маршрута'),
                                        sorted(routes), 0, False)
        if ok:
            route = routes[name]
            self.points = [Waypoint(**point) for point in route['points']]
            self.round_trip.setChecked(route['round_trip'])
            self.cycles.setValue(route['cycles'])
            self.tolerance.setValue(route.get('tolerance', 3.))
            self.save(0)

    def playback_changed(self):
        self.preferences.setValue('route_round_trip', self.round_trip.isChecked())
        self.preferences.setValue('route_tolerance', self.tolerance.value())
        self.preferences.setValue('route_cycles', self.cycles.value())
        self.redraw()

    def localize(self):
        self.store_button.setText(self.t('Сохранить маршрут'))
        self.open_button.setText(self.t('Открыть маршрут'))
        self.round_trip.setText(self.t('Туда-обратно'))
        self.cycles_label.setText(self.t('Циклы'))
        self.tolerance_label.setText(self.t("Допуск точки"))
        self.tolerance.setAccessibleName(self.tolerance_label.text())
        self.title.setText(self.t('Точки маршрута'))
        self.empty_label.setText(self.t('Добавьте первую позицию камеры'))
        self.hint.setText(self.t('Наведите Ronin джойстиком и добавьте текущую позицию.'))
        self.point_list.setAccessibleName(self.t('Точки маршрута'))
        self.add_button.setText(self.t('+ Добавить точку'))
        self.remove_button.setText(self.t('Удалить'))
        self.up_button.setToolTip(self.t('Поднять точку'))
        self.down_button.setToolTip(self.t('Опустить точку'))
        self.up_button.setAccessibleName(self.up_button.toolTip())
        self.down_button.setAccessibleName(self.down_button.toolTip())
        self.duration_label.setText(self.t('Переход'))
        self.pause_label.setText(self.t('Пауза'))
        for spin in (self.duration, self.pause):
            spin.setSuffix(self.t(' с'))
        self.redraw()

    def redraw(self, row=None):
        selected = self.point_list.currentRow() if row is None else row
        with QSignalBlocker(self.point_list):
            self.point_list.clear()
            for index, point in enumerate(self.points, 1):
                duration = f'{point.duration}{self.t(" с")}'
                self.point_list.addItem(f'{index:02}    Pan {point.pan:+.1f}°    Tilt {point.tilt:+.1f}°'
                                        f'    |    {duration} / {point.pause}{self.t(" с")}')
            if self.points:
                self.point_list.setCurrentRow(min(len(self.points) - 1, max(0, selected)))
        cycles = self.cycles.value()
        self.play_button.setText(self.t('Запустить ×{n}', n=cycles))
        seconds = self.points[0].pause if self.points else 0
        if len(self.points) >= 2:
            round_trip = self.round_trip.isChecked()
            for origin, dest in route_legs(len(self.points), round_trip, cycles):
                edge = max(origin, dest) if round_trip else dest
                seconds += self.points[edge].duration + self.points[dest].pause
        self.empty_label.setVisible(not self.points)
        self.count.setText(self.t('Точек: {count}/10 · по настройкам {seconds} с',
                                  count=len(self.points), seconds=seconds))
        self.update_controls()

    def set_controls(self, ready, capture, play):
        self.ready, self.capture_ready, self.can_play = ready, capture, play
        self.update_controls()

    def update_controls(self):
        self.store_button.setEnabled(self.ready and len(self.points) >= 2)
        self.open_button.setEnabled(self.ready and bool(self.library()))
        self.round_trip.setEnabled(self.ready)
        self.cycles.setEnabled(self.ready)
        self.tolerance.setEnabled(self.ready)
        self.plot.update()
        row = self.point_list.currentRow()
        selected = 0 <= row < len(self.points)
        self.add_button.setEnabled(self.capture_ready and len(self.points) < MAX_WAYPOINTS)
        self.play_button.setEnabled(self.can_play and len(self.points) >= 2)
        self.remove_button.setEnabled(self.ready and selected)
        self.up_button.setEnabled(self.ready and selected and row > 0)
        self.down_button.setEnabled(self.ready and selected and row < len(self.points) - 1)
        self.duration.setEnabled(self.ready and selected)
        self.pause.setEnabled(self.ready and selected)
        if selected:
            with QSignalBlocker(self.duration), QSignalBlocker(self.pause):
                self.duration.setValue(self.points[row].duration)
                self.pause.setValue(self.points[row].pause)

    def add(self, angles):
        if len(self.points) < MAX_WAYPOINTS:
            self.points.append(Waypoint(**angles))
            self.save(len(self.points) - 1)

    def remove(self):
        row = self.point_list.currentRow()
        if 0 <= row < len(self.points):
            self.points.pop(row)
            self.save(row)

    def reorder(self, direction):
        row = self.point_list.currentRow()
        other = row + direction
        if 0 <= row < len(self.points) and 0 <= other < len(self.points):
            self.points[row], self.points[other] = self.points[other], self.points[row]
            self.save(other)

    def edit_times(self):
        row = self.point_list.currentRow()
        if 0 <= row < len(self.points):
            self.points[row] = replace(self.points[row], duration=self.duration.value(), pause=self.pause.value())
            self.save(row)

    def save(self, row):
        self.preferences.setValue('route_draft', json.dumps([asdict(point) for point in self.points]))
        self.redraw(row)
