"""
Main Application Window for PySide6 GUI.
Provides live status dashboard, animated state indicators, retry controls, and log monitor.
"""

import sys
import threading
from pathlib import Path
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFrame, QProgressBar, QPlainTextEdit, QTableWidget,
    QTableWidgetItem, QHeaderView, QFileDialog, QMessageBox, QSplitter
)
from PySide6.QtCore import Qt, Signal, QObject, QTimer

from config.settings import AppSettings
from auth.oci_auth import OCIAuthManager
from retry.engine import RetryEngine
from notifications.telegram_bot import TelegramNotifier
from db.history_repository import HistoryRepository
from ssh.exporter import SSHExporter
from utils.exporter import HistoryExporter
from gui.wizard import ConfigWizardDialog
from gui.styles import DARK_THEME, LIGHT_THEME


class WorkerSignals(QObject):
    """Signal bridge between retry worker thread and Qt main GUI thread."""
    status_updated = Signal(str, dict)
    log_emitted = Signal(str)
    completed = Signal(bool, str)


class MainWindow(QMainWindow):
    """Main PySide6 Window for Oracle Cloud Auto Instance Creator."""

    def __init__(self, config_path: str = "config/default_config.yaml"):
        super().__init__()
        self.config_path = config_path
        self.settings = AppSettings.load_from_yaml(config_path)
        self.repo = HistoryRepository(self.settings.storage.db_path)

        self.signals = WorkerSignals()
        self.signals.status_updated.connect(self._on_worker_status_update)
        self.signals.completed.connect(self._on_worker_completed)

        self.retry_engine = None
        self.worker_thread = None
        self.current_theme_dark = True

        self.setWindowTitle("Oracle Cloud Auto Instance Creator — Production Edition")
        self.resize(1100, 720)
        self.setStyleSheet(DARK_THEME)

        self._init_ui()
        self.refresh_history_table()

    def _init_ui(self):
        main_widget = QWidget()
        main_layout = QHBoxLayout(main_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 1. Sidebar Navigation
        sidebar = QWidget()
        sidebar.setObjectName("SidebarWidget")
        sidebar.setFixedWidth(240)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(15, 20, 15, 20)

        app_title = QLabel("⚡ OCI Creator")
        app_title.setObjectName("SidebarTitle")
        sidebar_layout.addWidget(app_title)

        version_label = QLabel("v1.0.0 | Always Free Mode")
        version_label.setStyleSheet("color: #64748B; font-size: 11px; margin-bottom: 20px;")
        sidebar_layout.addWidget(version_label)

        wizard_btn = QPushButton("⚙ Setup Wizard")
        wizard_btn.clicked.connect(self.open_wizard)
        sidebar_layout.addWidget(wizard_btn)

        keys_btn = QPushButton("🔑 Download SSH Keys (.zip)")
        keys_btn.clicked.connect(self.download_ssh_keys)
        sidebar_layout.addWidget(keys_btn)

        export_btn = QPushButton("📊 Export History Report")
        export_btn.clicked.connect(self.export_history_report)
        sidebar_layout.addWidget(export_btn)

        theme_btn = QPushButton("🌓 Toggle Dark/Light Theme")
        theme_btn.clicked.connect(self.toggle_theme)
        sidebar_layout.addWidget(theme_btn)

        sidebar_layout.addStretch()

        region_lbl = QLabel(f"Region: {self.settings.oci.region}")
        region_lbl.setStyleSheet("color: #94A3B8; font-size: 12px;")
        sidebar_layout.addWidget(region_lbl)

        main_layout.addWidget(sidebar)

        # 2. Main Content Area
        content_area = QWidget()
        content_layout = QVBoxLayout(content_area)
        content_layout.setContentsMargins(20, 20, 20, 20)
        content_layout.setSpacing(15)

        # Dashboard Stat Cards Header
        cards_layout = QHBoxLayout()

        self.card_status = self._create_card("SYSTEM STATUS", "IDLE", "#38BDF8")
        self.card_retries = self._create_card("TOTAL RETRIES", "0", "#F59E0B")
        self.card_location = self._create_card("TARGET AD / FD", "AD-1 / FD-1", "#10B981")
        self.card_ip = self._create_card("PUBLIC IPV4", "Not Created", "#EC4899")

        cards_layout.addWidget(self.card_status[0])
        cards_layout.addWidget(self.card_retries[0])
        cards_layout.addWidget(self.card_location[0])
        cards_layout.addWidget(self.card_ip[0])

        content_layout.addLayout(cards_layout)

        # Action Control Panel
        controls_frame = QFrame()
        controls_frame.setObjectName("CardFrame")
        controls_layout = QHBoxLayout(controls_frame)

        self.start_btn = QPushButton("🚀 Start Auto Creation Retry")
        self.start_btn.setObjectName("PrimaryButton")
        self.start_btn.setFixedHeight(40)
        self.start_btn.clicked.connect(self.start_retry_engine)
        controls_layout.addWidget(self.start_btn)

        self.stop_btn = QPushButton("⏹ Stop Retry")
        self.stop_btn.setObjectName("DangerButton")
        self.stop_btn.setFixedHeight(40)
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_retry_engine)
        controls_layout.addWidget(self.stop_btn)

        content_layout.addWidget(controls_frame)

        # Countdown Progress Bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("Ready to provision instance...")
        content_layout.addWidget(self.progress_bar)

        # Splitter between Log Monitor and History Table
        splitter = QSplitter(Qt.Vertical)

        # Log Console Widget
        log_group = QWidget()
        log_layout = QVBoxLayout(log_group)
        log_layout.setContentsMargins(0, 0, 0, 0)
        log_hdr = QLabel("📜 Live Audit Log Console")
        log_hdr.setStyleSheet("font-weight: bold; color: #94A3B8;")
        log_layout.addWidget(log_hdr)

        self.log_console = QPlainTextEdit()
        self.log_console.setObjectName("LogViewer")
        self.log_console.setReadOnly(True)
        log_layout.addWidget(self.log_console)
        splitter.addWidget(log_group)

        # History Table Widget
        hist_group = QWidget()
        hist_layout = QVBoxLayout(hist_group)
        hist_layout.setContentsMargins(0, 0, 0, 0)
        hist_hdr = QLabel("🕒 Instance Creation History")
        hist_hdr.setStyleSheet("font-weight: bold; color: #94A3B8;")
        hist_layout.addWidget(hist_hdr)

        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels(["ID", "Name", "Status", "Public IPv4", "Region / AD", "Attempts", "Created At"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        hist_layout.addWidget(self.table)
        splitter.addWidget(hist_group)

        content_layout.addWidget(splitter)
        main_layout.addWidget(content_area)
        self.setCentralWidget(main_widget)

    def _create_card(self, title: str, value: str, value_color: str):
        card = QFrame()
        card.setObjectName("CardFrame")
        layout = QVBoxLayout(card)
        lbl_title = QLabel(title)
        lbl_title.setObjectName("CardHeader")
        lbl_val = QLabel(value)
        lbl_val.setObjectName("StatValue")
        lbl_val.setStyleSheet(f"font-size: 18px; font-weight: bold; color: {value_color};")
        layout.addWidget(lbl_title)
        layout.addWidget(lbl_val)
        return card, lbl_val

    def log(self, text: str):
        self.log_console.appendPlainText(text)

    def open_wizard(self):
        wizard = ConfigWizardDialog(self.settings, self)
        if wizard.exec() == ConfigWizardDialog.Accepted:
            self.log("[CONFIG] Settings updated via Configuration Wizard.")

    def toggle_theme(self):
        if self.current_theme_dark:
            self.setStyleSheet(LIGHT_THEME)
            self.current_theme_dark = False
        else:
            self.setStyleSheet(DARK_THEME)
            self.current_theme_dark = True

    def start_retry_engine(self):
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.card_status[1].setText("ACTIVE RETRYING")
        self.card_status[1].setStyleSheet("font-size: 18px; font-weight: bold; color: #F59E0B;")

        self.log("🚀 Starting Instance Provisioning Engine...")

        auth = OCIAuthManager(self.settings.oci)
        notifier = TelegramNotifier(self.settings.telegram)

        def callback(event_type: str, data: dict):
            self.signals.status_updated.emit(event_type, data)

        self.retry_engine = RetryEngine(self.settings, auth, on_status_update=callback)

        def run_thread():
            notifier.notify_creation_started(
                self.retry_engine.session_id,
                self.settings.instance.display_name,
                self.settings.oci.region
            )
            success, details, msg = self.retry_engine.execute_provisioning_loop()
            self.signals.completed.emit(success, msg)
            if success and details:
                notifier.notify_creation_success(details)

        self.worker_thread = threading.Thread(target=run_thread, daemon=True)
        self.worker_thread.start()

    def stop_retry_engine(self):
        if self.retry_engine:
            self.retry_engine.stop()
            self.log("⏹ Stop requested. Waiting for current attempt to finish...")
            self.stop_btn.setEnabled(False)

    def _on_worker_status_update(self, event_type: str, data: dict):
        if event_type == "ATTEMPT_START":
            att = data.get("attempt", 1)
            ad = data.get("ad", "N/A")
            fd = data.get("fd", "N/A")
            self.card_retries[1].setText(str(att))
            self.card_location[1].setText(f"{ad} / {fd}")
            self.log(f"[Attempt #{att}] Launching in AD '{ad}', FD '{fd}'...")

        elif event_type == "ATTEMPT_FAILED":
            att = data.get("attempt", 1)
            err = data.get("error", "Capacity limit")
            sec = data.get("backoff_sec", 60)
            self.log(f"[Attempt #{att} Out of Capacity]: Retrying in {sec}s...")

        elif event_type == "COUNTDOWN":
            rem = data.get("remaining_sec", 0)
            tot = data.get("total_backoff_sec", 1)
            pct = int(((tot - rem) / tot) * 100)
            self.progress_bar.setValue(pct)
            self.progress_bar.setFormat(f"Next retry in {rem} seconds ({pct}%)")

        elif event_type == "SUCCESS":
            ip = data.get("public_ip", "Assigned")
            self.card_ip[1].setText(ip)
            self.card_status[1].setText("SUCCESS!")
            self.card_status[1].setStyleSheet("font-size: 18px; font-weight: bold; color: #10B981;")
            self.log(f"🎉 INSTANCE CREATED! Public IPv4: {ip}")
            self.refresh_history_table()

    def _on_worker_completed(self, success: bool, message: str):
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.progress_bar.setValue(100 if success else 0)
        self.progress_bar.setFormat("Completed" if success else "Stopped")

        if not success:
            self.card_status[1].setText("STOPPED")
            self.card_status[1].setStyleSheet("font-size: 18px; font-weight: bold; color: #EF4444;")

        QMessageBox.information(
            self,
            "Execution Completed",
            f"{'🎉 Instance provisioned successfully!' if success else 'Execution Finished:'}\n\n{message}"
        )

    def download_ssh_keys(self):
        instance_name = self.settings.instance.display_name
        try:
            default_name = f"{instance_name}_ssh_keys.zip"
            save_path, _ = QFileDialog.getSaveFileName(
                self, "Download SSH Key Pair Archive", default_name, "Zip Files (*.zip)"
            )
            if save_path:
                zip_path = SSHExporter.create_zip_archive(instance_name, self.settings.storage.keys_dir, save_path)
                QMessageBox.information(self, "Download Successful", f"✅ SSH Keys packaged into:\n{zip_path}")
        except Exception as ex:
            QMessageBox.critical(self, "Download Error", f"❌ Failed to package SSH keys:\n{ex}")

    def export_history_report(self):
        records = self.repo.get_all_history()
        if not records:
            QMessageBox.warning(self, "Export Warning", "No creation history available to export.")
            return

        save_path, selected_filter = QFileDialog.getSaveFileName(
            self, "Export Audit History Report", "instance_history.pdf", "PDF Report (*.pdf);;CSV (*.csv);;JSON (*.json)"
        )
        if save_path:
            try:
                if save_path.endswith(".pdf"):
                    path = HistoryExporter.export_to_pdf(records, save_path)
                elif save_path.endswith(".json"):
                    path = HistoryExporter.export_to_json(records, save_path)
                else:
                    path = HistoryExporter.export_to_csv(records, save_path)
                QMessageBox.information(self, "Export Successful", f"✅ Report exported to:\n{path}")
            except Exception as ex:
                QMessageBox.critical(self, "Export Error", f"❌ Report export failed:\n{ex}")

    def refresh_history_table(self):
        records = self.repo.get_all_history()
        self.table.setRowCount(len(records))
        for idx, r in enumerate(records):
            self.table.setItem(idx, 0, QTableWidgetItem(str(r.id)))
            self.table.setItem(idx, 1, QTableWidgetItem(r.instance_name))
            self.table.setItem(idx, 2, QTableWidgetItem(r.status))
            self.table.setItem(idx, 3, QTableWidgetItem(r.public_ip or "N/A"))
            self.table.setItem(idx, 4, QTableWidgetItem(f"{r.region} ({r.availability_domain})"))
            self.table.setItem(idx, 5, QTableWidgetItem(str(r.attempt_count)))
            self.table.setItem(idx, 6, QTableWidgetItem(str(r.created_at)[:19] if r.created_at else "N/A"))
