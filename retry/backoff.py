"""
Retry Interval & Backoff Strategy Module.
Calculates wait times between creation attempts.
"""

import random
from typing import List
from config.settings import RetryConfig
from logger.log_manager import logger


class BackoffCalculator:
    """Calculates delay duration (in seconds) between retries."""

    def __init__(self, retry_config: RetryConfig):
        self.retry_config = retry_config
        self.presets = [m * 60 for m in retry_config.presets_minutes] if retry_config.presets_minutes else [60, 120, 300, 600, 900, 1800]

    def get_delay_seconds(self, attempt_count: int) -> int:
        """
        Calculates delay in seconds for the given attempt index (1-based).
        """
        if self.retry_config.use_exponential_backoff:
            # Exponential backoff formula: min(30 min, 60 * (2 ** (attempt - 1))) + jitter
            base_delay = 60 * (2 ** min(attempt_count - 1, 5))
            jitter = random.randint(1, 15)
            delay = min(1800, base_delay + jitter)
        else:
            # Preset step selection
            idx = min(attempt_count - 1, len(self.presets) - 1)
            delay = self.presets[idx]

        logger.info(f"Retry Backoff Calculator: Next attempt in {delay} seconds ({delay / 60:.1f} minutes).")
        return delay
