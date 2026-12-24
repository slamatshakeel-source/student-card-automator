"""Clean modern stylesheet inspired by Windows 11 Fluent design."""

APP_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #f3f5f9;
    color: #1e293b;
    font-family: "Segoe UI", "Inter", "Noto Sans", sans-serif;
    font-size: 13px;
}

QFrame#TopBar {
    background-color: #0f172a;
    border-bottom: 1px solid #1e293b;
}

QFrame#TopBar QLabel {
    color: #f8fafc;
    background: transparent;
}

QLabel#AppTitle {
    font-size: 16px;
    font-weight: 700;
    color: #ffffff;
}

QLabel#AppSubtitle {
    font-size: 11px;
    color: #94a3b8;
}

QFrame#Card, QGroupBox {
    background-color: #ffffff;
    border: 1px solid #dbe2ec;
    border-radius: 10px;
}

QGroupBox {
    font-weight: 600;
    color: #0f172a;
    margin-top: 12px;
    padding: 14px 14px 12px 14px;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    top: 2px;
    padding: 0 6px;
    background-color: #ffffff;
    color: #334155;
}

QTabWidget::pane {
    border: 1px solid #dbe2ec;
    border-radius: 10px;
    background-color: #f8fafc;
    top: -1px;
}

QTabBar::tab {
    background-color: #e2e8f0;
    color: #334155;
    padding: 9px 18px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-weight: 600;
}

QTabBar::tab:selected {
    background-color: #ffffff;
    color: #4f46e5;
    border: 1px solid #dbe2ec;
    border-bottom-color: #ffffff;
}

QTabBar::tab:hover:!selected {
    background-color: #cbd5e1;
}

QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QComboBox {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 6px 9px;
    color: #0f172a;
    selection-background-color: #6366f1;
    selection-color: #ffffff;
}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus {
    border: 1.5px solid #4f46e5;
}

QPushButton {
    background-color: #ffffff;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 7px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #f1f5f9;
    border-color: #94a3b8;
}

QPushButton:pressed {
    background-color: #e2e8f0;
}

QPushButton:disabled {
    background-color: #e2e8f0;
    color: #94a3b8;
    border-color: #cbd5e1;
}

QPushButton#PrimaryBtn {
    background-color: #4f46e5;
    color: #ffffff;
    border: 1px solid #4338ca;
}

QPushButton#PrimaryBtn:hover {
    background-color: #4338ca;
}

QPushButton#PrimaryBtn:disabled {
    background-color: #a5b4fc;
    border-color: #a5b4fc;
}

QPushButton#SuccessBtn {
    background-color: #16a34a;
    color: #ffffff;
    border: 1px solid #15803d;
}

QPushButton#SuccessBtn:hover {
    background-color: #15803d;
}

QPushButton#SuccessBtn:disabled {
    background-color: #86efac;
    border-color: #86efac;
}

QPushButton#DangerBtn {
    background-color: #dc2626;
    color: #ffffff;
    border: 1px solid #b91c1c;
}

QPushButton#DangerBtn:hover {
    background-color: #b91c1c;
}

QPushButton#DangerBtn:disabled {
    background-color: #fca5a5;
    border-color: #fca5a5;
}

QPushButton#WarningBtn {
    background-color: #d97706;
    color: #ffffff;
    border: 1px solid #b45309;
}

QPushButton#WarningBtn:hover {
    background-color: #b45309;
}

QFrame#TopBar QPushButton {
    background-color: #1e293b;
    color: #f1f5f9;
    border: 1px solid #334155;
}

QFrame#TopBar QPushButton:hover {
    background-color: #334155;
}

QFrame#TopBar QComboBox {
    background-color: #1e293b;
    color: #f8fafc;
    border: 1px solid #334155;
}

QTableWidget {
    background-color: #ffffff;
    alternate-background-color: #f8fafc;
    border: 1px solid #dbe2ec;
    border-radius: 6px;
    gridline-color: #e2e8f0;
}

QHeaderView::section {
    background-color: #f1f5f9;
    color: #334155;
    padding: 6px 8px;
    border: none;
    border-right: 1px solid #dbe2ec;
    border-bottom: 1px solid #cbd5e1;
    font-weight: 600;
}

QProgressBar {
    background-color: #e2e8f0;
    border: none;
    border-radius: 6px;
    height: 16px;
    text-align: center;
    font-weight: 700;
    color: #0f172a;
}

QProgressBar::chunk {
    background-color: #4f46e5;
    border-radius: 6px;
}

QFrame#StatCard {
    background-color: #ffffff;
    border: 1px solid #dbe2ec;
    border-radius: 8px;
}

QLabel#StatValue {
    font-size: 20px;
    font-weight: 700;
    color: #0f172a;
}

QLabel#StatLabel {
    font-size: 11px;
    font-weight: 600;
    color: #64748b;
}

QLabel#PhotoBox {
    background-color: #ffffff;
    border: 1px dashed #94a3b8;
    border-radius: 8px;
    color: #64748b;
}

QPlainTextEdit#LogConsole {
    background-color: #0f172a;
    color: #e2e8f0;
    font-family: "Consolas", "Cascadia Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
    border-radius: 8px;
    padding: 8px;
}

QStatusBar {
    background-color: #e2e8f0;
    color: #334155;
    border-top: 1px solid #cbd5e1;
}
"""
