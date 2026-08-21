"""
Retry Interval & Backoff Strategy Module.
Calculates wait times between creation attempts strictly within 15-20 minutes.
"""

import random
from typing import List
from config.settings import RetryConfig
from logger.log_manager import logger


class BackoffCalculator:
    """Calculates delay duration (in seconds) between retries (strictly 15 to 20 minutes)."""

    def __init__(self, retry_config: RetryConfig):
        self.retry_config = retry_config

    def get_delay_seconds(self, attempt_count: int) -> int:
        """
        Calculates delay in seconds strictly between 15 and 20 minutes (900s - 1200s).
        Uses random jitter within 15-20 minutes to prevent API rate limiting.
        """
        # 15 minutes = 900 seconds, 20 minutes = 1200 seconds
        delay = random.randint(900, 1200)

        logger.info(f"Retry Backoff Calculator: Next attempt in {delay} seconds ({delay / 60:.1f} minutes).")
        return delay
