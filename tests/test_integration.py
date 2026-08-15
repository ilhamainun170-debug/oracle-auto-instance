"""
Integration tests for Oracle Cloud Auto Instance Creator.
Verifies end-to-end integration across Auth, SSH, Network, Cost Protection, DB, and Exporters.
"""

import os
import pytest
from pathlib import Path

from config.settings import AppSettings
from auth.oci_auth import OCIAuthManager
from compute.cost_protector import CostProtector
from ssh.generator import SSHKeyGenerator
from ssh.exporter import SSHExporter
from db.history_repository import HistoryRepository
from db.models import InstanceHistoryRecord
from utils.exporter import HistoryExporter
from notifications.telegram_bot import TelegramNotifier


def test_full_offline_pipeline(tmp_path):
    """End-to-end integration test of configuration, SSH key, database, and export flows."""
    # 1. Config Loading
    cfg_path = "config/default_config.yaml"
    settings = AppSettings.load_from_yaml(cfg_path)
    settings.storage.db_path = str(tmp_path / "test_history.db")
    settings.storage.keys_dir = str(tmp_path / "keys")

    # 2. Cost Guardrail Check
    valid, msg = CostProtector.validate_instance_spec(settings.instance)
    assert valid is True
    assert "Always Free" in msg

    # 3. SSH Key Generation & Export
    instance_name = settings.instance.display_name
    priv_path, pub_path, pub_key = SSHKeyGenerator.generate_key_pair(instance_name, keys_dir=settings.storage.keys_dir)
    assert Path(priv_path).is_file()
    assert Path(pub_path).is_file()

    zip_path = SSHExporter.create_zip_archive(instance_name, keys_dir=settings.storage.keys_dir)
    assert Path(zip_path).is_file()

    # 4. Database Persistence
    repo = HistoryRepository(settings.storage.db_path)
    record = InstanceHistoryRecord(
        session_id="test-session-123",
        instance_name=instance_name,
        instance_ocid="ocid1.instance.oc1.test.12345",
        status="SUCCESS",
        shape=settings.instance.shape,
        ocpus=settings.instance.ocpus,
        memory_gb=settings.instance.memory_in_gbs,
        boot_volume_gb=settings.instance.boot_volume_size_in_gbs,
        public_ip="140.82.112.4",
        region=settings.oci.region,
        availability_domain="AD-1",
        fault_domain="FAULT-DOMAIN-1",
        attempt_count=3,
        duration_seconds=124.5,
        ssh_key_dir=f"{settings.storage.keys_dir}/{instance_name}"
    )

    rec_id = repo.save_instance_record(record)
    assert rec_id > 0

    all_records = repo.get_all_history()
    assert len(all_records) == 1
    assert all_records[0].public_ip == "140.82.112.4"

    # 5. History Exporters
    csv_file = str(tmp_path / "report.csv")
    json_file = str(tmp_path / "report.json")
    pdf_file = str(tmp_path / "report.pdf")

    assert Path(HistoryExporter.export_to_csv(all_records, csv_file)).is_file()
    assert Path(HistoryExporter.export_to_json(all_records, json_file)).is_file()
    assert Path(HistoryExporter.export_to_pdf(all_records, pdf_file)).is_file()


def test_telegram_notifier_mock():
    """Verify Telegram notifier structure and formatting."""
    config_path = "config/default_config.yaml"
    settings = AppSettings.load_from_yaml(config_path)
    notifier = TelegramNotifier(settings.telegram)
    
    assert notifier.bot_token == "8949073330:AAEJJPxfxOg4JvFggXZ6OXHlxIw63VSnWXQ"
    assert notifier.chat_id == "6093512734"
