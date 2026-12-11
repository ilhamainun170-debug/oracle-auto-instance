"""
Database Repository Module.
SQLite database controller for persisting instance creation records and retry audit logs.
"""

import sqlite3
from pathlib import Path
from typing import List, Optional, Tuple
from db.models import InstanceHistoryRecord, RetryLogRecord
from logger.log_manager import logger


class HistoryRepository:
    """SQLite repository for instance creation records and audit logs."""

    def __init__(self, db_path: str = "./history.db"):
        self.db_path = db_path
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        """Creates SQLite database tables if they do not already exist."""
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS instance_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    instance_name TEXT NOT NULL,
                    instance_ocid TEXT,
                    status TEXT NOT NULL,
                    shape TEXT NOT NULL,
                    ocpus REAL NOT NULL,
                    memory_gb REAL NOT NULL,
                    boot_volume_gb INTEGER NOT NULL,
                    public_ip TEXT,
                    region TEXT NOT NULL,
                    availability_domain TEXT NOT NULL,
                    fault_domain TEXT NOT NULL,
                    attempt_count INTEGER NOT NULL,
                    duration_seconds REAL,
                    error_reason TEXT,
                    ssh_key_dir TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS retry_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    attempt_number INTEGER NOT NULL,
                    availability_domain TEXT NOT NULL,
                    fault_domain TEXT NOT NULL,
                    status_code INTEGER,
                    error_code TEXT,
                    error_message TEXT,
                    backoff_seconds INTEGER NOT NULL,
                    attempted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
            conn.commit()
            logger.info(f"SQLite History Repository initialized at: '{self.db_path}'")

    def save_instance_record(self, record: InstanceHistoryRecord) -> int:
        """Inserts a new instance history record."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO instance_history (
                    session_id, instance_name, instance_ocid, status, shape, ocpus, memory_gb,
                    boot_volume_gb, public_ip, region, availability_domain, fault_domain,
                    attempt_count, duration_seconds, error_reason, ssh_key_dir
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """, (
                record.session_id, record.instance_name, record.instance_ocid, record.status,
                record.shape, record.ocpus, record.memory_gb, record.boot_volume_gb,
                record.public_ip, record.region, record.availability_domain, record.fault_domain,
                record.attempt_count, record.duration_seconds, record.error_reason, record.ssh_key_dir
            ))
            conn.commit()
            return cursor.lastrowid

    def log_retry_attempt(self, record: RetryLogRecord):
        """Logs an individual retry attempt."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO retry_logs (
                    session_id, attempt_number, availability_domain, fault_domain,
                    status_code, error_code, error_message, backoff_seconds
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """, (
                record.session_id, record.attempt_number, record.availability_domain, record.fault_domain,
                record.status_code, record.error_code, record.error_message, record.backoff_seconds
            ))
            conn.commit()

    def get_all_history(self) -> List[InstanceHistoryRecord]:
        """Fetches all instance creation records sorted by created_at DESC."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM instance_history ORDER BY created_at DESC;")
            rows = cursor.fetchall()
            return [InstanceHistoryRecord(**dict(row)) for row in rows]

    def get_attempts_count_last_24h(self) -> int:
        """Returns total retry attempts recorded in the last 24 hours."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT COUNT(*) as cnt FROM retry_logs
                WHERE attempted_at >= datetime('now', '-1 day');
            """)
            row = cursor.fetchone()
            return row["cnt"] if row else 0

    def get_total_attempts_count(self) -> int:
        """Returns total retry attempts recorded across all sessions."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) as cnt FROM retry_logs;")
            row = cursor.fetchone()
            return row["cnt"] if row else 0

    def calculate_success_probability(self, total_attempts_24h: int, ocpus: float = 1.0, memory_gb: float = 6.0) -> float:
        """
        Calculates estimated success probability percentage for acquiring instance today.
        Lower OCPU/RAM (e.g. 1 OCPU / 6 GB) has ~3.5x higher availability chance than 2 OCPU / 12 GB.
        """
        # Base probability multiplier for 1 OCPU vs 2+ OCPU
        spec_weight = 3.5 if ocpus <= 1.0 and memory_gb <= 6.0 else 1.0
        
        # Base attempt factor: more continuous retries = higher cumulative probability
        attempts_factor = min(total_attempts_24h * 1.8, 75.0)
        
        # Estimated probability percentage (capped between 25% and 95% for 1 OCPU)
        prob = min(95.0, max(25.0, (15.0 + attempts_factor) * spec_weight / 2.0))
        return round(prob, 1)
