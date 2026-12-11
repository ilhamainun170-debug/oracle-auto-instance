"""
Scheduled Summary Report Dispatcher & Background Scheduler (06:00 & 12:00 WIB).
"""

import threading
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional, Set, Tuple

from config.settings import AppSettings
from db.history_repository import HistoryRepository
from logger.log_manager import logger
from notifications.telegram_bot import TelegramNotifier

WIB_TZ = timezone(timedelta(hours=7))


def format_wib_label(hour: int) -> str:
    """Returns a human-readable WIB schedule label for the given hour."""
    if hour == 6:
        return "06:00 PAGI WIB"
    if hour == 12:
        return "12:00 SIANG WIB"
    return f"{hour:02d}:00 WIB"


def dispatch_summary_report(
    settings: AppSettings,
    notifier: TelegramNotifier,
    repo: HistoryRepository,
    report_label: Optional[str] = None,
) -> Tuple[bool, str, int, int, float]:
    """
    Computes 24h & overall retry counts from SQLite and sends the Telegram summary report.
    """
    total_24h = repo.get_attempts_count_last_24h()
    total_all = repo.get_total_attempts_count()
    prob_pct = repo.calculate_success_probability(
        total_attempts_24h=total_24h,
        ocpus=settings.instance.ocpus,
        memory_gb=settings.instance.memory_in_gbs,
    )
    spec_info = {
        "ocpus": settings.instance.ocpus,
        "memory_in_gbs": settings.instance.memory_in_gbs,
        "region": settings.oci.region,
    }
    success, msg = notifier.send_daily_summary_report(
        total_attempts_24h=total_24h,
        success_probability_pct=prob_pct,
        spec_details=spec_info,
        total_attempts_all=total_all,
        report_label=report_label,
    )
    return success, msg, total_24h, total_all, prob_pct


class DailyReportScheduler:
    """Runs a background thread dispatching Telegram reports at configured WIB hours (06:00 & 12:00)."""

    def __init__(
        self,
        settings: AppSettings,
        notifier: TelegramNotifier,
        db_path: str,
        target_hours_wib: Optional[Iterable[int]] = None,
        poll_interval_sec: int = 20,
    ):
        self.settings = settings
        self.notifier = notifier
        self.db_path = db_path
        hours = target_hours_wib if target_hours_wib is not None else settings.telegram.daily_report_hours_wib
        self.target_hours: Set[int] = set(hours)
        self.poll_interval_sec = poll_interval_sec
        self._stop_event = threading.Event()
        self._sent_slots: Set[Tuple[object, int]] = set()
        self._thread: Optional[threading.Thread] = None

    def should_dispatch(self, now_wib: datetime) -> Optional[int]:
        """Returns the matching target hour if a report is due in this 5-minute window and not yet sent."""
        if now_wib.hour not in self.target_hours or now_wib.minute >= 5:
            return None
        slot = (now_wib.date(), now_wib.hour)
        if slot in self._sent_slots:
            return None
        return now_wib.hour

    def check_and_dispatch(self, now_wib: Optional[datetime] = None) -> bool:
        """Checks whether a scheduled report is due and sends it if needed."""
        current = now_wib or datetime.now(WIB_TZ)
        due_hour = self.should_dispatch(current)
        if due_hour is None:
            return False

        slot = (current.date(), due_hour)
        repo = HistoryRepository(self.db_path)
        success, msg, total_24h, total_all, _ = dispatch_summary_report(
            self.settings,
            self.notifier,
            repo,
            report_label=format_wib_label(due_hour),
        )
        if success:
            self._sent_slots.add(slot)
            logger.info(
                f"Scheduled {format_wib_label(due_hour)} report sent "
                f"(24h={total_24h}, total={total_all})."
            )
            return True

        logger.warning(f"Scheduled {format_wib_label(due_hour)} report failed: {msg}")
        return False

    def _run_loop(self):
        while not self._stop_event.is_set():
            try:
                self.check_and_dispatch()
            except Exception as ex:
                logger.error(f"DailyReportScheduler error: {ex}")
            self._stop_event.wait(self.poll_interval_sec)

    def start(self):
        """Starts the scheduler daemon thread."""
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="wib-report-scheduler")
        self._thread.start()
        logger.info(f"Scheduled Telegram reports active for WIB hours: {sorted(self.target_hours)}")

    def stop(self):
        """Stops the scheduler daemon thread."""
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)
