"""
Log Manager for Oracle Cloud Auto Instance Creator.
Configures Loguru logger with custom sinks, formatting, and secret masking.
"""

import sys
import re
from pathlib import Path
from loguru import logger

# Regex patterns for sensitive data redaction
SECRET_PATTERNS = [
    r"-----BEGIN [A-Z ]+ PRIVATE KEY-----[\s\S]*?-----END [A-Z ]+ PRIVATE KEY-----",
    r"bot_token=[\'\"][^\'\"]+[\'\"]",
    r"bot[0-9]+:[A-Za-z0-9_-]+",
    r"fingerprint=[\'\"][^\'\"]+[\'\"]",
]


def redact_secrets(message: str) -> str:
    """Replaces sensitive tokens and private key strings with REDACTED markers."""
    redacted = message
    for pattern in SECRET_PATTERNS:
        redacted = re.sub(pattern, "[REDACTED_SECRET]", redacted, flags=re.MULTILINE)
    return redacted


def secret_filter(record: dict) -> bool:
    """Loguru record filter that redacts sensitive information in the message."""
    record["message"] = redact_secrets(record["message"])
    return True


def setup_logger(log_dir: str = "./logs", log_level: str = "INFO"):
    """Initializes Loguru logger with console and file sinks."""
    Path(log_dir).mkdir(parents=True, exist_ok=True)
    logger.remove()  # Clear default handlers

    # Console handler with formatting
    logger.add(
        sys.stderr,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level:8}</level> | <cyan>{name}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
        level=log_level,
        filter=secret_filter,
        colorize=True,
    )

    # File sink for general application logs
    log_file = Path(log_dir) / "app.log"
    logger.add(
        str(log_file),
        format="{time:YYYY-MM-DD HH:mm:ss} | {level:8} | {name}:{line} - {message}",
        level=log_level,
        filter=secret_filter,
        rotation="10 MB",
        retention="30 days",
        encoding="utf-8",
    )

    # Dedicated audit log file
    audit_file = Path(log_dir) / "audit.log"
    logger.add(
        str(audit_file),
        format="{time:YYYY-MM-DD HH:mm:ss} | AUDIT | {message}",
        level="INFO",
        filter=lambda r: "AUDIT" in r["extra"] and secret_filter(r),
        rotation="10 MB",
        retention="60 days",
        encoding="utf-8",
    )

    return logger
