"""
Telegram Notification Subsystem.
Dispatches real-time alerts via Telegram Bot API.
"""

from typing import Dict, Any, Tuple
import requests
from config.settings import TelegramConfig
from logger.log_manager import logger


class TelegramNotifier:
    """Handles sending automated Telegram notifications for creation events."""

    def __init__(self, config: TelegramConfig):
        self.config = config
        self.bot_token = config.bot_token.get_secret_value() if config.bot_token else ""
        self.chat_id = config.chat_id
        self.base_url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"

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

    def test_connection(self) -> Tuple[bool, str]:
        """Verifies Telegram Bot Token and Chat ID by sending a test ping."""
        test_msg = "<b>🤖 Oracle Cloud Auto Instance Creator</b>\n\n✅ <i>Telegram Bot notification integration test successful!</i>"
        return self.send_message(test_msg)

    def notify_creation_started(self, session_id: str, instance_name: str, region: str):
        """Sends notification when instance creation retry loop starts."""
        if not self.config.notify_on_retry:
            return
        msg = (
            f"🚀 <b>Oracle Cloud Auto Instance Creator</b>\n\n"
            f"<b>Status:</b> Provisioning Retry Started\n"
            f"<b>Session ID:</b> <code>{session_id}</code>\n"
            f"<b>Instance Name:</b> <code>{instance_name}</code>\n"
            f"<b>Region:</b> <code>{region}</code>"
        )
        self.send_message(msg)

    def notify_creation_success(self, details: Dict[str, Any]):
        """Sends detailed success notification upon instance creation."""
        if not self.config.notify_on_success:
            return

        msg = (
            f"🎉 <b>INSTANCE CREATED SUCCESSFULLY!</b> 🎉\n\n"
            f"🖥 <b>Name:</b> <code>{details.get('display_name', 'N/A')}</code>\n"
            f"🌐 <b>Public IPv4:</b> <code>{details.get('public_ip', 'N/A')}</code>\n"
            f"⚡ <b>Shape:</b> <code>{details.get('shape', 'N/A')}</code>\n"
            f"🧠 <b>Specs:</b> {details.get('ocpus', 1.0)} OCPU / {details.get('memory_gb', 6.0)} GB RAM\n"
            f"📍 <b>Location:</b> AD: {details.get('availability_domain')} | FD: {details.get('fault_domain')}\n"
            f"🔢 <b>Total Retries:</b> {details.get('attempts', 1)}\n"
            f"🔑 <b>SSH Keys:</b> Saved locally under <code>{details.get('ssh_key_dir')}</code>\n\n"
            f"<i>Powered by Oracle Cloud Auto Instance Creator</i>"
        )
        self.send_message(msg)

    def send_daily_summary_report(
        self,
        total_attempts_24h: int,
        success_probability_pct: float,
        spec_details: Dict[str, Any]
    ) -> Tuple[bool, str]:
        """
        Dispatches daily 12:00 PM WIB summary report to Telegram.
        """
        ocpus = spec_details.get("ocpus", 1.0)
        ram = spec_details.get("memory_in_gbs", 6.0)
        region = spec_details.get("region", "ap-batam-1")

        msg = (
            f"📊 <b>LAPORAN HARIAN PROGRES (12:00 SIANG)</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"⚙ <b>Spesifikasi Target:</b> {ocpus} OCPU / {ram} GB RAM (Always Free)\n"
            f"📍 <b>Region Target:</b> <code>{region}</code>\n\n"
            f"🔄 <b>Total Percobaan (24 Jam Terakhir):</b> {total_attempts_24h} kali\n"
            f"📈 <b>Perkiraan Peluang Sukses Hari Ini:</b> <b>{success_probability_pct}%</b>\n\n"
            f"💡 <i>Catatan: Spesifikasi {ocpus} OCPU / {ram} GB RAM memiliki ketersediaan kapasitas jauh lebih tinggi daripada 2 OCPU. Mesin terus mencoba secara otomatis 24/7!</i>"
        )
        return self.send_message(msg)
