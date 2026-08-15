"""
Database DTO Models Module.
Defines typed Pydantic models for instance history and audit retry logs.
"""

from typing import Optional
from datetime import datetime
from pydantic import BaseModel


class InstanceHistoryRecord(BaseModel):
    id: Optional[int] = None
    session_id: str
    instance_name: str
    instance_ocid: Optional[str] = None
    status: str  # 'SUCCESS', 'FAILED', 'IN_PROGRESS'
    shape: str
    ocpus: float
    memory_gb: float
    boot_volume_gb: int
    public_ip: Optional[str] = None
    region: str
    availability_domain: str
    fault_domain: str
    attempt_count: int
    duration_seconds: Optional[float] = None
    error_reason: Optional[str] = None
    ssh_key_dir: Optional[str] = None
    created_at: Optional[str] = None


class RetryLogRecord(BaseModel):
    id: Optional[int] = None
    session_id: str
    attempt_number: int
    availability_domain: str
    fault_domain: str
    status_code: Optional[int] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    backoff_seconds: int
    attempted_at: Optional[str] = None
