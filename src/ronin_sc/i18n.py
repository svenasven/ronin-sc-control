"""English copy for the Russian-first desktop workspace."""

MESSAGES = {
    "Допуск точки": "Waypoint tolerance",
    'Цикл {n} из {total}': 'Cycle {n} of {total}',
    'Цикл {n}/{total}, точка {i}. Цель Pan/Tilt {pan:.1f}° / {tilt:.1f}°. ATTI {actual}':
        'Cycle {n}/{total}, point {i}. Target Pan/Tilt {pan:.1f}° / {tilt:.1f}°. ATTI {actual}',
    'Один проход': 'Play once', 'Запустить ×{n}': 'Play ×{n}',
    'Сохранить маршрут': 'Save route', 'Открыть маршрут': 'Open route', 'Название маршрута': 'Route name',
    'Туда-обратно': 'Round trip', 'Циклы': 'Cycles', 'Заменить сохранённый маршрут?': 'Replace saved route?',
    'Roll пресета вне диапазона ±30°': 'Preset roll is outside ±30°.',
    'Пресет подтверждён по ATTI.': 'Preset confirmed by ATTI.',
    'Крен не приближается к цели. Переход остановлен.': 'Roll is not approaching the target. Move stopped.',
    'Время перехода (меньше — быстрее)': 'Travel time (shorter is faster)',
    'Задержка перед стартом': 'Start delay',
    'Крен / Roll': 'Roll',
    'Tilt вне рабочего диапазона установки: от −52,8° до +92,1°': 'Tilt outside the working range: −52.8° to +92.1°.',
    'Настройки': 'Settings', 'Язык интерфейса': 'Interface language', 'Выйти из приложения': 'Exit application',
    'При закрытии сворачивать на панель задач': 'Minimize to taskbar on close',
    'Устройство': 'Device', 'Виртуальный джойстик': 'Virtual joystick',
    'Добавьте первую позицию камеры': 'Add your first camera position',
    'Положение камеры': 'Camera orientation', 'Настройки джойстика': 'Joystick settings',
    'Между пресетами': 'Between presets', 'Профиль': 'Profile',
    'Точек: {count}/10 · по настройкам {seconds} с': '{count}/10 points · {seconds} s programmed',
    'Точки маршрута': 'Waypoints', 'Две сохранённые позиции': 'Two saved positions',
    'Наведите Ronin джойстиком и добавьте текущую позицию.': 'Aim with the joystick, then add the current position.',
    '+ Добавить точку': '+ Add waypoint', 'Удалить': 'Remove', 'Воспроизвести': 'Play route',
    'Поднять точку': 'Move waypoint up', 'Опустить точку': 'Move waypoint down',
    'Переход': 'Travel', '{count} из 10 точек. Пауза действует после прибытия.': '{count} of 10 points. Pause applies after arrival.',
    'Точка {index} из {count}': 'Waypoint {index} of {count}',
    'Переход к точке {index} из {count}': 'Moving to waypoint {index} of {count}',
    'Добавьте от 2 до 10 точек маршрута.': 'Add 2 to 10 waypoints.',
    'Маршрут остановлен.': 'Route stopped.',
    'Точка маршрута не подтверждена. Дальнейшие переходы отменены.': 'Waypoint not confirmed. Remaining moves cancelled.',
    'Все точки маршрута пройдены.': 'All waypoints reached.',
    'Управление': 'Control', 'Диагностика': 'Diagnostics',
    'Джойстик': 'Joystick', 'Положение и профиль': 'Live angles & profile',
    'Пресеты': 'Saved positions', 'Маршрут Pan / Tilt': 'Pan / Tilt route',
    'Найти устройства': 'Find devices', 'Подключить': 'Connect', 'Отключить': 'Disconnect',
    'Подключить сохранённый Ronin': 'Connect saved Ronin',
    'Сервисы и характеристики GATT': 'GATT services and characteristics',
    'Здесь появятся сервисы, характеристики, свойства и дескрипторы GATT': 'Discovered GATT services and characteristics appear here.',
    'Попробовать джойстик без подключения': 'Try the joystick without connecting',
    'Включить управление': 'Enable motion controls',
    'Двигать, пока удерживаю': 'Move while held',
    'Pan и Tilt вместе': 'Move Pan and Tilt together',
    'В центр': 'Recenter', 'Считать настройки': 'Read profile', 'Изменить настройки': 'Edit profile',
    'Сохранить JSON отчёт': 'Export JSON', 'Сохранить журнал': 'Save log', 'Журнал сеанса': 'Session log',
    'Сохранить текущую позицию': 'Save current position', 'Назначить клавиши': 'Edit shortcuts',
    'Начать маршрут': 'Start route', 'От': 'From', 'До': 'To', 'Длительность': 'Duration', 'Пауза': 'Pause',
    'Перед движением освободите ход осей. STOP прерывает джойстик и маршрут.': 'Keep the axes clear. STOP ends joystick and route motion.',
    ' с': ' s', '●  Подключено': '●  Connected', '○  Нет подключения': '○  Disconnected',
    'Включите управление, чтобы двигать Ronin.': 'Enable motion controls to move the Ronin.',
    'Потяните стик: горизонталь — Pan, вертикаль — Tilt.': 'Drag the stick: horizontal for Pan, vertical for Tilt.',
    'Подключите Ronin или включите демо.': 'Connect the Ronin or try the demo.',
    'Демо: Pan {pan:+.2f}, Tilt {tilt:+.2f} · лимит {speed}%': 'Demo: Pan {pan:+.2f}, Tilt {tilt:+.2f} · limit {speed}%',
    'ATTI: показаний пока нет': 'ATTI: no readings yet',
    'ATTI: получаю углы…': 'ATTI: reading angles…',
    'ATTI: жду свежие показания…': 'ATTI: waiting for fresh readings…',
    'Профиль 02: настройки пока не считаны': 'Profile 02: settings not loaded',
    'Профиль 02: настройки не получены': 'Profile 02: no settings received',
    'Профиль 02: ожидаю ответ Ronin…': 'Profile 02: waiting for the Ronin…',
    'Профиль 02: применяю и проверяю настройки…': 'Profile 02: applying and checking settings…',
    'Профиль 02 · скорость Pan {pan_speed}, Tilt {tilt_speed} · плавность Pan {pan_smoothing}, Tilt {tilt_smoothing}':
        'Profile 02 · speed Pan {pan_speed}, Tilt {tilt_speed} · smoothing Pan {pan_smoothing}, Tilt {tilt_smoothing}',
    'Позиция {slot}': 'Position {slot}', 'Позиция {slot} пока пуста': 'Position {slot} is empty',
    'Позиция {slot} сохранена': 'Position {slot} saved', '{slot}: пусто': '{slot}: empty',
    'Выберите слот и сохраните текущую позицию.': 'Choose a slot to save the current position.',
    'Ronin-SC · сохранён': 'Ronin-SC · saved', 'Без имени': 'Unnamed device',
    'Клавиши пресетов': 'Preset shortcuts',
    'Нажмите клавишу или сочетание. Пустое поле отключает клавишу.': 'Press a key or combination. Clear a field to remove its shortcut.',
    'Нажмите клавишу': 'Press a key',
    'Сохранить': 'Save', 'Отмена': 'Cancel', 'Применить': 'Apply', 'Сохранить отчёт': 'Save report',
    'Проверьте клавиши': 'Check shortcuts',
    'Назначьте разные клавиши. Esc, Tab, Enter и пробел заняты управлением окна.':
        'Use a different shortcut for each slot. Esc, Tab, Enter and Space are reserved.',
    'Настройки Pan и Tilt · профиль 02': 'Pan and Tilt settings · profile 02',
    'Скорость Pan': 'Pan speed', 'Скорость Tilt': 'Tilt speed',
    'Плавность Pan': 'Pan smoothing', 'Плавность Tilt': 'Tilt smoothing',
    'Дождитесь завершения BLE операции перед экспортом': 'Wait for the current operation to finish before exporting.',
    'Сканирование BLE (8 секунд)…': 'Looking for Bluetooth devices (8 seconds)…',
    'Подключение и обнаружение GATT…': 'Connecting and discovering GATT services…',
    'GATT обнаружен. Авторизация Ronin и моторы не проверены.': 'Bluetooth connected.',
    'Bluetooth подключён.': 'Bluetooth connected.',
    'Ищу сохранённый Ronin…': 'Looking for the saved Ronin…',
    'Диагностическое соединение закрыто.': 'Disconnected.',
    'Связь потеряна. Автоподключение выключено.': 'Connection lost. Reconnect when ready.',
    'Сохранённый Ronin не найден. Проверьте питание и отключите планшет.':
        'Saved Ronin not found. Make sure it is on and disconnected from the tablet.',
    'Движение завершено, нейтраль отправлена': 'Joystick released. Neutral sent.',
    'Ronin подтвердил приём команды. Проверьте положение осей.': 'Ronin accepted the command. Check its position.',
    'Ответ на центрирование не получен. Проверьте положение Ronin.': 'No recenter reply. Check the Ronin’s position.',
    'Маршрут отменён до запуска': 'Route cancelled before starting.',
    'Ronin уже у сохранённой позиции': 'The Ronin is already at the saved position.',
    'Маршрут запущен. Нажмите STOP для остановки.': 'Route started. Press STOP to end it.',
    'Команда остановки маршрута отправлена. Считываю ATTI.': 'Route stop sent. Reading ATTI.',
    'Команда STOP отправлена. Показан угол после команды.': 'STOP sent. Showing the angle after the command.',
    'Маршрут завершён. Конечная точка подтверждена по ATTI.': 'Route complete. ATTI confirms the destination.',
    'Конечная точка не подтверждена. Показан фактический угол.': 'Destination not confirmed. Showing the measured angle.',
    'Подведите Ronin к первой точке маршрута и повторите запуск': 'Move the Ronin to the first route point and try again.',
    'Связь потеряна. Остановку маршрута нельзя подтвердить.': 'Connection lost. Route stop could not be confirmed.',
    'Roll в обеих точках должен быть около 0°': 'Roll must be close to 0° at both points.',
    'Угол не помещается в поле координаты Ronin': 'Angle exceeds the Ronin coordinate field.',
    'Первая и конечная точки должны отличаться минимум на 0,3°': 'Start and end must differ by at least 0.3°.',
    'Профиль изменился с момента чтения. Проверьте значения и повторите.': 'The profile changed since it was read. Review the values and try again.',
    'Настройки уже совпадают.': 'The settings already match.',
    'Настройки применены и подтверждены повторным чтением.': 'Settings applied and verified.',
    'Ronin вернул другие значения. Показан фактический профиль.': 'The Ronin returned different values. Showing the actual profile.',
}


def translate(language, text, **values):
    template = MESSAGES.get(text, text) if language == 'en' else text
    return template.format(**values) if values else template


def status_text(language, message):
    if language != 'en':
        return message
    if message.startswith('Ошибка: '):
        category, _, detail = message.removeprefix('Ошибка: ').partition(': ')
        return f'Error: {category}: {MESSAGES.get(detail, detail)}' if detail else f'Error: {category}'
    if message.startswith('Найдено BLE-устройств: '):
        number = message.split(': ', 1)[1].split('.', 1)[0]
        return f'Bluetooth devices found: {number}.'
    if message.startswith('Отчёт сохранён: '):
        return 'Report saved: ' + message.removeprefix('Отчёт сохранён: ')
    if message.startswith('Позиция ') and message.endswith(' сохранена'):
        return 'Position ' + message.removeprefix('Позиция ').removesuffix(' сохранена') + ' saved.'
    return MESSAGES.get(message, message)
