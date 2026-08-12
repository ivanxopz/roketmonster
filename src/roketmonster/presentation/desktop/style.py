APP_STYLE = """
* { font-family: "Segoe UI"; }
QMainWindow, QDialog, QWidget#appRoot { background: #f5f6fb; color: #1d2433; }
QFrame#sidebar { background: #171a2b; border: none; }
QLabel#brand { color: white; font-size: 22px; font-weight: 800; }
QLabel#brandCaption { color: #9da5c2; font-size: 11px; }
QPushButton#navButton {
    color: #c8cce0; background: transparent; border: none; border-radius: 8px;
    text-align: left; padding: 11px 14px; font-size: 13px; font-weight: 600;
}
QPushButton#navButton:hover { background: #252a42; color: white; }
QPushButton#navButton:checked { background: #6c55f7; color: white; }
QLabel#pageTitle { color: #171a2b; font-size: 25px; font-weight: 800; }
QLabel#pageSubtitle { color: #687086; font-size: 12px; }
QFrame#card {
    background: white; border: 1px solid #e2e5ef; border-radius: 12px;
}
QFrame#setupHeader {
    background: white; border: none; border-bottom: 1px solid #e2e5ef;
}
QLabel#metric { color: #6c55f7; font-size: 25px; font-weight: 800; }
QLabel#sectionTitle { color: #252a3d; font-size: 14px; font-weight: 700; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateTimeEdit, QTextEdit {
    background: white; border: 1px solid #d9ddea; border-radius: 7px;
    padding: 7px; min-height: 20px; selection-background-color: #6c55f7;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QDateTimeEdit:focus, QTextEdit:focus { border: 1px solid #6c55f7; }
QPushButton#primaryButton {
    background: #6c55f7; color: white; border: none; border-radius: 8px;
    padding: 9px 16px; font-weight: 700;
}
QPushButton#primaryButton:hover { background: #5842df; }
QPushButton#primaryButton:disabled { background: #b8b3da; }
QPushButton#secondaryButton {
    background: white; color: #4d3bd0; border: 1px solid #bcb4fa;
    border-radius: 8px; padding: 8px 15px; font-weight: 700;
}
QPushButton#secondaryButton:hover { background: #f0edff; }
QPushButton#dangerButton {
    background: white; color: #b42318; border: 1px solid #e6a09a;
    border-radius: 8px; padding: 8px 15px; font-weight: 700;
}
QPushButton#dangerButton:hover { background: #ffebe9; }
QPushButton#dangerButton:disabled { color: #9da5b4; border-color: #d9ddea; }
QTableWidget {
    background: white; alternate-background-color: #fafaff; border: 1px solid #e2e5ef;
    border-radius: 9px; gridline-color: #eceef5; selection-background-color: #e8e4ff;
    selection-color: #252a3d;
}
QHeaderView::section {
    background: #f0f1f7; color: #535b70; border: none; border-bottom: 1px solid #dfe2ec;
    padding: 8px; font-size: 11px; font-weight: 700;
}
QTabWidget::pane {
    background: white; border: 1px solid #dfe2ec; border-radius: 8px;
}
QTabBar::tab {
    background: #eceef5; color: #596176; padding: 8px 16px;
    border: 1px solid #dfe2ec; border-bottom: none;
}
QTabBar::tab:selected { background: white; color: #4d3bd0; font-weight: 700; }
QLabel#success { color: #087f5b; background: #e8f8f1; border-radius: 6px; padding: 8px; }
QLabel#warning { color: #9a6700; background: #fff5d6; border-radius: 6px; padding: 8px; }
QLabel#error { color: #b42318; background: #ffebe9; border-radius: 6px; padding: 8px; }
QLabel#dropZone {
    color: #4d3bd0; background: #f0edff; border: 2px dashed #9b8df8;
    border-radius: 10px; padding: 12px; font-weight: 700;
}
QProgressBar {
    background: #ece9ff; border: none; border-radius: 4px; min-height: 8px;
    max-height: 8px;
}
QProgressBar::chunk { background: #6c55f7; border-radius: 4px; }
"""
