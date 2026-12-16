"""
Integration tests for Oracle Cloud Auto Instance Creator.
Verifies end-to-end integration across Auth, SSH, Network, Cost Protection, DB, and Exporters.
"""

import os
import pytest
from pathlib import Path

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from config.settings import AppSettings
from auth.oci_auth import OCIAuthManager
from compute.cost_protector import CostProtector
from ssh.generator import SSHKeyGenerator
from ssh.exporter import SSHExporter
from db.history_repository import HistoryRepository
from db.models import InstanceHistoryRecord, RetryLogRecord
from utils.exporter import HistoryExporter
from notifications.telegram_bot import TelegramNotifier
from notifications.report_scheduler import DailyReportScheduler, WIB_TZ
from retry.backoff import BackoffCalculator
from retry.engine import RetryEngine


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


def test_scheduled_wib_report_06_and_12(tmp_path):
    """Verify 06:00 and 12:00 WIB report scheduler triggers once per slot and includes attempt totals."""
    settings = AppSettings.load_from_yaml("config/default_config.yaml")
    db_path = str(tmp_path / "sched_test.db")
    repo = HistoryRepository(db_path)
    repo.log_retry_attempt(RetryLogRecord(
        session_id="s1",
        attempt_number=1,
        availability_domain="AD-1",
        fault_domain="FD-1",
        status_code=500,
        error_code="OutOfCapacity",
        error_message="Out of host capacity",
        backoff_seconds=900,
    ))
    assert repo.get_total_attempts_count() == 1

    notifier = TelegramNotifier(settings.telegram)
    notifier.send_message = MagicMock(return_value=(True, "ok"))

    scheduler = DailyReportScheduler(settings, notifier, db_path)

    # 06:00 WIB triggers once
    t_0600 = datetime(2026, 12, 11, 6, 1, tzinfo=WIB_TZ)
    assert scheduler.check_and_dispatch(t_0600) is True
    assert scheduler.check_and_dispatch(t_0600) is False

    # 09:00 WIB does not trigger
    assert scheduler.check_and_dispatch(datetime(2026, 12, 11, 9, 0, tzinfo=WIB_TZ)) is False

    # 12:00 WIB triggers once
    t_1200 = datetime(2026, 12, 11, 12, 0, tzinfo=WIB_TZ)
    assert scheduler.check_and_dispatch(t_1200) is True
    assert scheduler.check_and_dispatch(t_1200) is False

    assert notifier.send_message.call_count == 2
    sent_texts = [call.args[0] for call in notifier.send_message.call_args_list]
    assert "06:00 PAGI WIB" in sent_texts[0]
    assert "12:00 SIANG WIB" in sent_texts[1]
    assert "Total Seluruh Percobaan:</b> 1 kali" in sent_texts[0]


def test_one_minute_backoff_and_continue_after_success(tmp_path):
    """Verify 60s delay and loop continuation after both success and failure."""
    settings = AppSettings.load_from_yaml("config/default_config.yaml")
    settings.storage.db_path = str(tmp_path / "loop_test.db")
    settings.storage.keys_dir = str(tmp_path / "keys")
    settings.retry.max_retries = 2

    calc = BackoffCalculator(settings.retry)
    assert calc.get_delay_seconds(1) == 60
    assert calc.get_delay_seconds(5) == 60

    fake_instance = SimpleNamespace(
        id="ocid1.instance.oc1..fake",
        display_name=settings.instance.display_name,
        shape=settings.instance.shape,
    )
    launch_results = [
        (True, fake_instance, "Instance created"),
        (False, None, "ServiceError (500 - InternalError): Out of host capacity."),
    ]
    events = []
    sleep_calls = []

    auth = OCIAuthManager(settings.oci)
    engine = RetryEngine(settings, auth, on_status_update=lambda ev, data: events.append(ev))
    engine._sleep_with_countdown = lambda sec: sleep_calls.append(sec)

    with patch("retry.engine.NetworkProvisioner") as mock_net, patch("retry.engine.InstanceService") as mock_svc:
        mock_net.return_value.get_or_create_network.return_value = "ocid1.subnet.oc1..fake"
        svc_inst = mock_svc.return_value
        svc_inst.list_availability_domains.return_value = ["AD-1"]
        svc_inst.launch_instance.side_effect = launch_results
        svc_inst.compute_client.list_vnic_attachments.return_value.data = []

        success, details, _ = engine.execute_provisioning_loop()

    assert success is True
    assert details["attempts"] == 1
    assert sleep_calls == [60]
    assert "SUCCESS" in events
    assert "ATTEMPT_FAILED" in events
    saved_dirs = list((tmp_path / "keys" / "saved").iterdir())
    assert len(saved_dirs) == 1
    assert (saved_dirs[0] / "id_rsa").is_file()


def test_max_duration_minutes_stops_cleanly(tmp_path):
    """Verify RetryEngine exits cleanly when max_duration_minutes deadline would be exceeded by backoff."""
    settings = AppSettings.load_from_yaml("config/default_config.yaml")
    settings.storage.db_path = str(tmp_path / "dur_test.db")
    settings.storage.keys_dir = str(tmp_path / "keys")
    settings.retry.max_retries = 0

    auth = OCIAuthManager(settings.oci)
    engine = RetryEngine(settings, auth)
    engine._sleep_with_countdown = MagicMock()

    with patch("retry.engine.NetworkProvisioner") as mock_net, patch("retry.engine.InstanceService") as mock_svc:
        mock_net.return_value.get_or_create_network.return_value = "ocid1.subnet.oc1..fake"
        svc_inst = mock_svc.return_value
        svc_inst.list_availability_domains.return_value = ["AD-1"]
        svc_inst.launch_instance.return_value = (False, None, "Out of host capacity.")

        success, details, msg = engine.execute_provisioning_loop(max_duration_minutes=1)

    assert success is False
    assert details is None
    assert "Maximum session duration (1m) reached" in msg
    engine._sleep_with_countdown.assert_not_called()
