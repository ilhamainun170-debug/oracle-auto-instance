"""
Telegram Notification Subsystem.
Dispatches real-time alerts, retry heartbeats, and document attachments (SSH Keys) via Telegram Bot API.
"""

import os
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, Any, Optional, Tuple
import requests
from config.settings import TelegramConfig
from ssh.exporter import SSHExporter
from logger.log_manager import logger


class TelegramNotifier:
    """Handles sending automated Telegram notifications and SSH key files for creation events."""

    def __init__(self, config: TelegramConfig):
        self.config = config
        self.bot_token = config.bot_token.get_secret_value() if config.bot_token else ""
        self.chat_id = config.chat_id
        self.base_url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        self.document_url = f"https://api.telegram.org/bot{self.bot_token}/sendDocument"

    def send_message(self, message: str) -> Tuple[bool, str]:
        """
        Sends an HTML/Markdown formatted message to the configured Telegram chat ID.
        """
        if not self.config.enabled or not self.bot_token or not self.chat_id:
            logger.info("Telegram notifications are disabled or missing credentials.")
            return False, "Telegram notifications disabled."

        payload = {
            "chat_id": self.chat_id,
            "text": message,
            "parse_mode": "HTML",
            "disable_web_page_preview": True
        }

        try:
            response = requests.post(self.base_url, json=payload, timeout=10)
            if response.status_code == 200:
                logger.info(f"Telegram notification sent successfully to Chat ID '{self.chat_id}'.")
                return True, "Message delivered successfully."
            else:
                err = f"Telegram API HTTP {response.status_code}: {response.text}"
                logger.warning(err)
                return False, err
        except Exception as ex:
            err = f"Failed to deliver Telegram notification: {ex}"
            logger.error(err)
            return False, err

    def send_document(self, file_path: str, caption: str = "") -> Tuple[bool, str]:
        """
        Sends a file attachment (SSH Key document) to Telegram.
        """
        if not self.config.enabled or not self.bot_token or not self.chat_id:
            return False, "Telegram notifications disabled."

        path = Path(file_path)
        if not path.is_file():
            return False, f"File not found: {file_path}"

        try:
            with open(path, "rb") as f:
                files = {"document": (path.name, f, "application/octet-stream")}
                data = {"chat_id": self.chat_id, "caption": caption, "parse_mode": "HTML"}
                response = requests.post(self.document_url, data=data, files=files, timeout=30)
                if response.status_code == 200:
                    logger.info(f"Successfully sent SSH document '{path.name}' to Telegram.")
                    return True, "Document sent successfully."
                else:
                    logger.warning(f"Failed to send Telegram document '{path.name}': {response.text}")
                    return False, response.text
        except Exception as ex:
            logger.error(f"Error uploading document '{path.name}' to Telegram: {ex}")
            return False, str(ex)

    def send_ssh_keys_documents(self, instance_name: str, keys_dir: str = "./keys") -> Tuple[bool, str]:
        """
        Sends BOTH private key (id_rsa), public key (id_rsa.pub), and ZIP bundle to Telegram chat.
        """
        target_dir = Path(keys_dir) / instance_name
        priv_key = target_dir / "id_rsa"
        pub_key = target_dir / "id_rsa.pub"

        if not priv_key.is_file() or not pub_key.is_file():
            return False, f"SSH key pair missing in {target_dir}"

        # 1. Send Private Key file
        self.send_document(
            str(priv_key),
            caption=f"🔑 <b>PRIVATE KEY (`id_rsa`)</b>\nFor instance: <code>{instance_name}</code>\n⚠️ Keep this private key secure!"
        )

        # 2. Send Public Key file
        self.send_document(
            str(pub_key),
            caption=f"🔓 <b>PUBLIC KEY (`id_rsa.pub`)</b>\nFor instance: <code>{instance_name}</code>"
        )

        # 3. Send ZIP Archive Bundle
        try:
            zip_path = SSHExporter.create_zip_archive(instance_name, keys_dir=keys_dir)
            self.send_document(
                zip_path,
                caption=f"📦 <b>SSH KEYS BUNDLE (.ZIP)</b>\nContains both <code>id_rsa</code> and <code>id_rsa.pub</code>"
            )
        except Exception as ex:
            logger.warning(f"Could not send ZIP bundle: {ex}")

        return True, "All SSH keys delivered to Telegram."

    def test_connection(self) -> Tuple[bool, str]:
        """Verifies Telegram Bot Token and Chat ID by sending a test ping."""
        test_msg = "<b>🤖 Oracle Cloud Auto Instance Creator</b>\n\n✅ <i>Telegram Bot notification integration test successful!</i>"
        return self.send_message(test_msg)

    def notify_creation_started(self, session_id: str, instance_name: str, region: str):
        """Sends notification when instance creation retry loop starts."""
        if not self.config.notify_on_retry:
            return
        msg = (
            f"🔄 <b>PENCARIAN KAPASITAS ORACLE DIMULAI</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"🆔 <b>Session ID:</b> <code>{session_id}</code>\n"
            f"🖥 <b>Instance:</b> <code>{instance_name}</code>\n"
            f"📍 <b>Region:</b> <code>{region}</code>\n"
            f"⚙ <b>Spec:</b> 1 OCPU / 6 GB RAM (Always Free)\n\n"
            f"<i>Mesin sedang aktif mencoba membuat instance...</i>"
        )
        self.send_message(msg)

    def notify_creation_success(self, details: Dict[str, Any]):
        """Sends detailed success notification upon instance creation and uploads SSH keys."""
        if not self.config.notify_on_success:
            return

        instance_name = details.get('display_name', 'Oracle-Ubuntu-A1-Free')
        keys_dir = details.get('keys_base_dir', './keys')

        msg = (
            f"🎉 <b>INSTANCE CREATED SUCCESSFULLY!</b> 🎉\n\n"
            f"🖥 <b>Name:</b> <code>{instance_name}</code>\n"
            f"🌐 <b>Public IPv4:</b> <code>{details.get('public_ip', 'N/A')}</code>\n"
            f"⚡ <b>Shape:</b> <code>{details.get('shape', 'N/A')}</code>\n"
            f"🧠 <b>Specs:</b> {details.get('ocpus', 1.0)} OCPU / {details.get('memory_gb', 6.0)} GB RAM\n"
            f"📍 <b>Location:</b> AD: {details.get('availability_domain')} | FD: {details.get('fault_domain')}\n"
            f"🔢 <b>Total Retries:</b> {details.get('attempts', 1)}\n\n"
            f"🔑 <b>SSH Keys files sent below!</b>"
        )
        self.send_message(msg)

        # Upload SSH Keys (Private key, Public key, and ZIP archive) directly to Telegram
        self.send_ssh_keys_documents(instance_name, keys_dir=keys_dir)

    def send_daily_summary_report(
        self,
        total_attempts_24h: int,
        success_probability_pct: float,
        spec_details: Dict[str, Any],
        total_attempts_all: Optional[int] = None,
        report_label: Optional[str] = None
    ) -> Tuple[bool, str]:
        """
        Dispatches scheduled summary report (06:00 & 12:00 WIB) to Telegram.
        """
        ocpus = spec_details.get("ocpus", 1.0)
        ram = spec_details.get("memory_in_gbs", 6.0)
        region = spec_details.get("region", "ap-batam-1")

        if not report_label:
            now_wib = datetime.now(timezone(timedelta(hours=7)))
            if now_wib.hour == 6:
                report_label = "06:00 PAGI WIB"
            elif now_wib.hour == 12:
                report_label = "12:00 SIANG WIB"
            else:
                report_label = now_wib.strftime("%H:%M WIB")

        total_all_line = (
            f"📌 <b>Total Seluruh Percobaan:</b> {total_attempts_all} kali\n"
            if total_attempts_all is not None
            else ""
        )

        msg = (
            f"📊 <b>LAPORAN PROGRES ({report_label})</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"⚙ <b>Spesifikasi Target:</b> {ocpus} OCPU / {ram} GB RAM (Always Free)\n"
            f"📍 <b>Region Target:</b> <code>{region}</code>\n\n"
            f"🔄 <b>Percobaan (24 Jam Terakhir):</b> {total_attempts_24h} kali\n"
            f"{total_all_line}"
            f"📈 <b>Perkiraan Peluang Sukses Hari Ini:</b> <b>{success_probability_pct}%</b>\n\n"
            f"💡 <i>Catatan: Spesifikasi {ocpus} OCPU / {ram} GB RAM memiliki ketersediaan kapasitas jauh lebih tinggi daripada 2 OCPU. Mesin terus mencoba secara otomatis!</i>"
        )
        return self.send_message(msg)
