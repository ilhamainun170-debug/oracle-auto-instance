"""
Retry Interval & Backoff Strategy Module.
Calculates wait times between creation attempts from RetryConfig presets (default: 1 minute).
"""

from config.settings import RetryConfig
from logger.log_manager import logger


class BackoffCalculator:
    """Calculates delay duration (in seconds) between creation attempts."""

    def __init__(self, retry_config: RetryConfig):
        self.retry_config = retry_config

    def get_delay_seconds(self, attempt_count: int) -> int:
        """
        Calculates delay in seconds from presets_minutes (defaults to 60s / 1 minute).
        """
        presets = self.retry_config.presets_minutes or [1]
        if self.retry_config.use_exponential_backoff:
            idx = min(max(attempt_count - 1, 0), len(presets) - 1)
            minutes = presets[idx]
        else:
            minutes = presets[0]

        delay = max(1, int(minutes * 60))
        logger.info(f"Retry Backoff Calculator: Next attempt in {delay} seconds ({delay / 60:.1f} minute(s)).")
        return delay
