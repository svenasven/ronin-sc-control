"""Dark camera-control workspace inspired by the Ronin-SC iOS remote."""

STYLE = """
QToolButton { color: #efeff1; background: #252527; border: 1px solid #49494c; border-radius: 6px; padding: 7px 10px; }
QToolButton::menu-indicator { image: none; }
QMenu { background: #212123; color: #ededee; border: 1px solid #555559; padding: 5px; }
QMenu::item { padding: 7px 20px; }
QMenu::item:selected { background: #414145; }
QFrame[surface="device"] { background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #343437,stop:1 #18181a); border: 1px solid #37373b; border-radius: 12px; }
QPushButton#modeTile { background: #1d1d20; border: 1px solid #323236; border-radius: 10px; font-size: 16px; min-height: 66px; padding: 12px; }
QPushButton#modeTile:hover, QPushButton#modeTile:focus { background: #303033; border-color: #7b7b80; }
QPushButton#modeTile:pressed { background: #454548; }
QWidget { background: #111113; color: #efeff1; }
QFrame#rail { background: #09090a; border-right: 1px solid #313134; }
QFrame[surface="motion"], QFrame[surface="telemetry"], QTabWidget#tools::pane {
    background: #19191b; border: 1px solid #353538; border-radius: 12px;
}
QFrame[surface="plain"] { border: none; }
QLabel, QCheckBox { background: transparent; }
QLabel[role="brand"] { font-size: 32px; font-weight: 800; font-style: italic; }
QLabel[role="section"] { font-size: 21px; font-weight: 600; }
QLabel[role="axis"], QLabel[role="muted"] { color: #aaaab1; }
QLabel[role="reading"] { color: #fafafa; font: 24px Consolas; }
QLabel[role="connected"] { color: #7ee0aa; }
QPushButton, QComboBox, QSpinBox, QKeySequenceEdit, QLineEdit {
    color: #f2f2f4; background: #28282c; border: 1px solid #444448;
    border-radius: 7px; padding: 6px 9px; min-height: 22px;
}
QPushButton:hover { background: #36363a; border-color: #74747a; }
QPushButton:pressed { background: #45454b; }
QPushButton:disabled, QComboBox:disabled, QSpinBox:disabled { color: #85858c; background: #202023; border-color: #343438; }
QPushButton[role="primary"]:enabled { color: #171719; background: #ededee; font-weight: 600; }
QPushButton[role="primary"]:hover { background: #ffffff; }
QPushButton[role="primary"]:pressed { background: #c5c5cb; }
QPushButton[role="stop"] { color: #fff; background: #2b2c2f; border-color: #595b60; min-width: 86px; font-weight: 700; }
QPushButton[role="stop"]:hover { background: #43454a; }
QPushButton[role="stop"]:pressed { background: #202124; }
QPushButton[role="nav"] { background: transparent; color: #b9b9be; text-align: left; border: none; padding: 9px 12px; }
QPushButton[role="nav"]:checked { color: white; background: #28282c; border-left: 3px solid #ff725e; font-weight: 600; }
QPushButton[role="nav"]:hover { background: #212123; }
QPushButton[role="preset"] { min-height: 44px; }
QPushButton[role="preset"][filled="true"] { border-color: #84848b; }
QPushButton[role="preset"][selected="true"] { border-color: #ff725e; }
QPushButton:focus, QComboBox:focus, QSpinBox:focus, QKeySequenceEdit:focus, QLineEdit:focus { border: 1px solid #ff917f; }
QListWidget, QPlainTextEdit, QComboBox QAbstractItemView {
    background: #19191b; alternate-background-color: #1f1f22; border: 1px solid #38383c;
    border-radius: 6px; padding: 4px; selection-background-color: #49494e; selection-color: white;
}
QListWidget::item { padding: 4px 8px; }
QListWidget::item:selected { background: #37373b; color: white; border-left: 2px solid #ff725e; }
QTabWidget::pane { border: none; }
QTabBar::tab { background: #19191b; color: #aaaab1; padding: 9px 8px; }
QTabBar::tab:selected { color: white; border-bottom: 2px solid #ff725e; }
QCheckBox { spacing: 9px; }
QCheckBox:disabled { color: #97979e; }
QCheckBox::indicator { width: 16px; height: 16px; }
QToolTip { color: #fff; background: #303034; border: 1px solid #66666a; padding: 4px; }
"""
