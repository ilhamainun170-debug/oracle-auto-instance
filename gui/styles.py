"""
QSS Stylesheets for PySide6 GUI.
Provides sleek modern dark mode and light mode themes.
"""

DARK_THEME = """
QMainWindow, QDialog {
    background-color: #12181F;
    color: #E2E8F0;
    font-family: 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
}

QWidget {
    color: #E2E8F0;
    font-family: 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
}

/* Sidebar */
#SidebarWidget {
    background-color: #1A232E;
    border-right: 1px solid #2D3748;
}

#SidebarTitle {
    font-size: 16px;
    font-weight: bold;
    color: #38BDF8;
    padding: 15px;
}

QPushButton {
    background-color: #1E293B;
    color: #F8FAFC;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 8px 16px;
    font-size: 13px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #334155;
    border-color: #38BDF8;
}

QPushButton:pressed {
    background-color: #0284C7;
}

QPushButton#PrimaryButton {
    background-color: #0284C7;
    border: none;
    font-weight: bold;
}

QPushButton#PrimaryButton:hover {
    background-color: #0369A1;
}

QPushButton#DangerButton {
    background-color: #DC2626;
    border: none;
    font-weight: bold;
}

QPushButton#DangerButton:hover {
    background-color: #B91C1C;
}

/* Cards & Frames */
QFrame#CardFrame {
    background-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 12px;
}

QLabel#CardHeader {
    font-size: 14px;
    font-weight: bold;
    color: #94A3B8;
}

QLabel#StatValue {
    font-size: 24px;
    font-weight: bold;
    color: #38BDF8;
}

/* Input Fields */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background-color: #0F172A;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 6px 10px;
    color: #F8FAFC;
}

QLineEdit:focus, QComboBox:focus {
    border: 1px solid #38BDF8;
}

/* Progress Bar */
QProgressBar {
    border: 1px solid #334155;
    border-radius: 6px;
    text-align: center;
    background-color: #0F172A;
    color: #F8FAFC;
}

QProgressBar::chunk {
    background-color: #0284C7;
    border-radius: 5px;
}

/* Log Viewer */
QPlainTextEdit#LogViewer {
    background-color: #090D12;
    border: 1px solid #1E293B;
    border-radius: 6px;
    color: #38BDF8;
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 12px;
}

/* Table */
QTableWidget {
    background-color: #1E293B;
    border: 1px solid #334155;
    gridline-color: #334155;
    color: #F8FAFC;
}

QHeaderView::section {
    background-color: #0F172A;
    color: #94A3B8;
    padding: 6px;
    font-weight: bold;
    border: 1px solid #334155;
}
"""

LIGHT_THEME = """
QMainWindow, QDialog {
    background-color: #F8FAFC;
    color: #0F172A;
    font-family: 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
}

QWidget {
    color: #0F172A;
    font-family: 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
}

#SidebarWidget {
    background-color: #E2E8F0;
    border-right: 1px solid #CBD5E1;
}

#SidebarTitle {
    font-size: 16px;
    font-weight: bold;
    color: #0284C7;
    padding: 15px;
}

QPushButton {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 8px 16px;
    font-size: 13px;
}

QPushButton:hover {
    background-color: #F1F5F9;
    border-color: #0284C7;
}

QPushButton#PrimaryButton {
    background-color: #0284C7;
    color: #FFFFFF;
    border: none;
    font-weight: bold;
}

QFrame#CardFrame {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 8px;
    padding: 12px;
}

QLabel#StatValue {
    font-size: 24px;
    font-weight: bold;
    color: #0284C7;
}

QPlainTextEdit#LogViewer {
    background-color: #F1F5F9;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    color: #0F172A;
    font-family: 'Consolas', 'Courier New', monospace;
    font-size: 12px;
}
"""
