"""
First-Launch Setup Wizard Dialog for PySide6 GUI.
Provides guided step-by-step setup and validation for OCI credentials & settings.
"""

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QFormLayout, QGroupBox, QMessageBox, QCheckBox
)
from PySide6.QtCore import Qt
from config.settings import AppSettings
from auth.oci_auth import OCIAuthManager
from notifications.telegram_bot import TelegramNotifier


class ConfigWizardDialog(QDialog):
    """Guided configuration wizard dialog."""

    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Oracle Cloud Auto Instance Creator — Configuration Wizard")
        self.resize(550, 600)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)

        header = QLabel("⚙ Oracle Cloud Credentials & Settings Wizard")
        header.setStyleSheet("font-size: 16px; font-weight: bold; color: #38BDF8; margin-bottom: 10px;")
        layout.addWidget(header)

        # OCI Credentials Group
        oci_group = QGroupBox("Oracle Cloud API Credentials")
        oci_layout = QFormLayout(oci_group)

        self.user_ocid_input = QLineEdit(self.settings.oci.user_ocid)
        self.tenancy_ocid_input = QLineEdit(self.settings.oci.tenancy_ocid)
        self.compartment_ocid_input = QLineEdit(self.settings.oci.compartment_ocid)
        self.fingerprint_input = QLineEdit(self.settings.oci.fingerprint)
        self.region_input = QLineEdit(self.settings.oci.region)
        self.key_path_input = QLineEdit(self.settings.oci.key_file_path or "")

        oci_layout.addRow("User OCID:", self.user_ocid_input)
        oci_layout.addRow("Tenancy OCID:", self.tenancy_ocid_input)
        oci_layout.addRow("Compartment OCID:", self.compartment_ocid_input)
        oci_layout.addRow("Fingerprint:", self.fingerprint_input)
        oci_layout.addRow("Region:", self.region_input)
        oci_layout.addRow("Private Key Path:", self.key_path_input)

        layout.addWidget(oci_group)

        # Always Free Group
        af_group = QGroupBox("Compute Specs & Always Free Guardrails")
        af_layout = QFormLayout(af_group)

        self.instance_name_input = QLineEdit(self.settings.instance.display_name)
        self.shape_label = QLabel("VM.Standard.A1.Flex (2 OCPU, 12 GB RAM, 50 GB Ubuntu 24.04)")
        self.always_free_cb = QCheckBox("Strict Always Free Mode Enabled")
        self.always_free_cb.setChecked(self.settings.instance.always_free_mode)

        af_layout.addRow("Instance Name:", self.instance_name_input)
        af_layout.addRow("Shape Spec:", self.shape_label)
        af_layout.addRow("", self.always_free_cb)

        layout.addWidget(af_group)

        # Telegram Group
        tg_group = QGroupBox("Telegram Bot Notifications")
        tg_layout = QFormLayout(tg_group)

        bot_tok = self.settings.telegram.bot_token.get_secret_value() if self.settings.telegram.bot_token else ""
        self.tg_token_input = QLineEdit(bot_tok)
        self.tg_chat_input = QLineEdit(self.settings.telegram.chat_id)

        test_tg_btn = QPushButton("Test Telegram Bot Ping")
        test_tg_btn.clicked.connect(self._test_telegram)

        tg_layout.addRow("Bot Token:", self.tg_token_input)
        tg_layout.addRow("Chat ID:", self.tg_chat_input)
        tg_layout.addRow("", test_tg_btn)

        layout.addWidget(tg_group)

        # Buttons
        btn_layout = QHBoxLayout()
        test_oci_btn = QPushButton("Validate OCI Connection")
        test_oci_btn.clicked.connect(self._test_oci)
        btn_layout.addWidget(test_oci_btn)

        btn_layout.addStretch()

        save_btn = QPushButton("Save & Close")
        save_btn.setObjectName("PrimaryButton")
        save_btn.clicked.connect(self._save_and_close)
        btn_layout.addWidget(save_btn)

        layout.addLayout(btn_layout)

    def _test_oci(self):
        self._apply_to_settings()
        auth = OCIAuthManager(self.settings.oci)
        valid, msg = auth.validate_credentials()
        if valid:
            QMessageBox.information(self, "OCI Connection Test", f"✅ Connection Successful!\n\n{msg}")
        else:
            QMessageBox.critical(self, "OCI Connection Failed", f"❌ Connection Error:\n\n{msg}")

    def _test_telegram(self):
        self._apply_to_settings()
        notifier = TelegramNotifier(self.settings.telegram)
        success, msg = notifier.test_connection()
        if success:
            QMessageBox.information(self, "Telegram Test", "✅ Telegram message sent successfully!")
        else:
            QMessageBox.critical(self, "Telegram Test Failed", f"❌ Telegram Error:\n\n{msg}")

    def _apply_to_settings(self):
        self.settings.oci.user_ocid = self.user_ocid_input.text().strip()
        self.settings.oci.tenancy_ocid = self.tenancy_ocid_input.text().strip()
        self.settings.oci.compartment_ocid = self.compartment_ocid_input.text().strip()
        self.settings.oci.fingerprint = self.fingerprint_input.text().strip()
        self.settings.oci.region = self.region_input.text().strip()
        self.settings.oci.key_file_path = self.key_path_input.text().strip()
        self.settings.instance.display_name = self.instance_name_input.text().strip()
        self.settings.instance.always_free_mode = self.always_free_cb.isChecked()
        self.settings.telegram.chat_id = self.tg_chat_input.text().strip()

    def _save_and_close(self):
        self._apply_to_settings()
        self.accept()
