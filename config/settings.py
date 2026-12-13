"""
Configuration Settings Module for Oracle Cloud Auto Instance Creator.
Handles Pydantic schemas, YAML loading, .env parsing, and Always Free guardrails.
"""

import os
from pathlib import Path
from typing import List, Optional
import yaml
from pydantic import BaseModel, Field, SecretStr, model_validator


class OCICredentials(BaseModel):
    user_ocid: str = Field(..., description="OCI User OCID")
    tenancy_ocid: str = Field(..., description="OCI Tenancy OCID")
    compartment_ocid: str = Field(..., description="Target Compartment OCID")
    fingerprint: str = Field(..., description="API Key Fingerprint")
    region: str = Field(default="ap-batam-1", description="OCI Region")
    key_file_path: Optional[str] = Field(None, description="Path to private key file")
    key_content: Optional[SecretStr] = Field(None, description="Raw private key content")


class InstanceSpec(BaseModel):
    display_name: str = Field(default="Oracle-Ubuntu-A1-Free", description="Instance Display Name")
    shape: str = Field(default="VM.Standard.A1.Flex", description="Compute Shape")
    ocpus: float = Field(default=1.0, description="Number of OCPUs")
    memory_in_gbs: float = Field(default=6.0, description="Memory in GB")
    boot_volume_size_in_gbs: int = Field(default=50, description="Boot volume size in GB")
    operating_system: str = Field(default="Canonical Ubuntu", description="OS Name")
    os_version: str = Field(default="24.04", description="OS Version")
    always_free_mode: bool = Field(default=True, description="Strict Always Free guardrail toggle")

    @model_validator(mode="after")
    def validate_always_free_rules(self) -> "InstanceSpec":
        if self.always_free_mode:
            if self.shape != "VM.Standard.A1.Flex":
                raise ValueError(
                    f"Always Free Mode Violation: Shape '{self.shape}' is not allowed. "
                    "Only 'VM.Standard.A1.Flex' is allowed under Always Free mode."
                )
            if self.ocpus > 2.0:
                raise ValueError(
                    f"Always Free Mode Violation: OCPUs requested ({self.ocpus}) exceeds maximum limit of 2.0."
                )
            if self.memory_in_gbs > 12.0:
                raise ValueError(
                    f"Always Free Mode Violation: Memory requested ({self.memory_in_gbs} GB) exceeds maximum limit of 12.0 GB."
                )
            if self.boot_volume_size_in_gbs > 50:
                raise ValueError(
                    f"Always Free Mode Violation: Boot volume requested ({self.boot_volume_size_in_gbs} GB) exceeds limit of 50 GB."
                )
        return self


class NetworkConfig(BaseModel):
    vcn_name: str = Field(default="Auto-VCN-IPv4", description="VCN Display Name")
    subnet_name: str = Field(default="Auto-PublicSubnet-IPv4", description="Subnet Display Name")
    auto_create_if_missing: bool = Field(default=True, description="Auto create VCN/Subnet if missing")
    assign_public_ip: bool = Field(default=True, description="Enable public IPv4 assignment")
    enable_ipv6: bool = Field(default=False, description="Strictly False - IPv6 is prohibited")

    @model_validator(mode="after")
    def validate_ipv4_only(self) -> "NetworkConfig":
        if self.enable_ipv6:
            raise ValueError("IPv6 is strictly prohibited in this application. NetworkConfig.enable_ipv6 must be False.")
        return self


class RetryConfig(BaseModel):
    presets_minutes: List[int] = Field(default_factory=lambda: [1])
    use_exponential_backoff: bool = Field(default=False)
    max_retries: int = Field(default=0, description="0 = Infinite retry mode")
    rotate_ad: bool = Field(default=True)
    rotate_fd: bool = Field(default=True)
    continue_after_success: bool = Field(default=True, description="Keep retrying after creating an instance")


class TelegramConfig(BaseModel):
    enabled: bool = Field(default=True)
    bot_token: SecretStr = Field(default=SecretStr("8949073330:AAEJJPxfxOg4JvFggXZ6OXHlxIw63VSnWXQ"))
    chat_id: str = Field(default="6093512734")
    notify_on_retry: bool = Field(default=False)
    notify_on_success: bool = Field(default=True)
    daily_report_hours_wib: List[int] = Field(default_factory=lambda: [6, 12])


class StorageConfig(BaseModel):
    keys_dir: str = Field(default="./keys")
    db_path: str = Field(default="./history.db")
    logs_dir: str = Field(default="./logs")


class AppSettings(BaseModel):
    oci: OCICredentials
    instance: InstanceSpec
    network: NetworkConfig = Field(default_factory=NetworkConfig)
    retry: RetryConfig = Field(default_factory=RetryConfig)
    telegram: TelegramConfig = Field(default_factory=TelegramConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)

    @classmethod
    def load_from_yaml(cls, yaml_path: str) -> "AppSettings":
        path = Path(yaml_path)
        if not path.is_file():
            raise FileNotFoundError(f"Configuration file not found at: {yaml_path}")
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        return cls(**data)
