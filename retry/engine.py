"""
Master Retry Engine Module.
Coordinates non-blocking instance creation retry loops, AD/FD rotation, backoff wait timers,
and SSH key lifecycle (auto-delete on failed attempt, auto-upload to Telegram on success).
"""

import shutil
import time
import uuid
from pathlib import Path
from typing import Callable, Optional, Tuple, Dict, Any
from auth.oci_auth import OCIAuthManager
from config.settings import AppSettings
from ssh.generator import SSHKeyGenerator
from network.network_provisioner import NetworkProvisioner
from compute.instance_service import InstanceService
from retry.rotator import DomainRotator
from retry.backoff import BackoffCalculator
from db.history_repository import HistoryRepository
from db.models import RetryLogRecord, InstanceHistoryRecord
from logger.log_manager import logger


class RetryEngine:
    """Master controller managing auto instance retry loops and SSH key lifecycles."""

    def __init__(
        self,
        settings: AppSettings,
        auth_manager: OCIAuthManager,
        on_status_update: Optional[Callable[[str, Dict[str, Any]], None]] = None
    ):
        self.settings = settings
        self.auth_manager = auth_manager
        self.on_status_update = on_status_update
        self.repo = HistoryRepository(self.settings.storage.db_path)
        self.is_running = False
        self.stop_requested = False
        self.session_id = ""

    def stop(self):
        """Requests graceful cancellation of the retry loop."""
        logger.info("Cancellation requested by user. Stopping retry engine...")
        self.stop_requested = True
        self.is_running = False

    def _notify(self, event_type: str, data: Dict[str, Any]):
        """Dispatches status updates to UI or CLI callbacks."""
        if self.on_status_update:
            try:
                self.on_status_update(event_type, data)
            except Exception as ex:
                logger.error(f"Status callback error: {ex}")

    def _sleep_with_countdown(self, backoff_sec: int):
        """Sleeps in 1-second intervals for responsive cancellation and countdown updates."""
        sleep_elapsed = 0
        while sleep_elapsed < backoff_sec and not self.stop_requested:
            time.sleep(1)
            sleep_elapsed += 1
            if sleep_elapsed % 10 == 0:
                remaining = backoff_sec - sleep_elapsed
                self._notify("COUNTDOWN", {
                    "session_id": self.session_id,
                    "remaining_sec": remaining,
                    "total_backoff_sec": backoff_sec
                })

    def _archive_successful_keys(self, instance_name: str, attempt_count: int):
        """Preserves a copy of successful SSH keys so subsequent failed attempts cannot delete them."""
        src_dir = Path(self.settings.storage.keys_dir) / instance_name
        if not src_dir.exists():
            return
        backup_dir = Path(self.settings.storage.keys_dir) / "saved" / f"{instance_name}_{self.session_id}_attempt{attempt_count}"
        backup_dir.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src_dir, backup_dir, dirs_exist_ok=True)

    def execute_provisioning_loop(
        self,
        max_duration_minutes: Optional[int] = None,
    ) -> Tuple[bool, Optional[Dict[str, Any]], str]:
        """
        Executes the main instance creation retry loop.
        Blocks worker thread while sleeping between attempts, supporting instant cancellation.

        Returns:
            Tuple[bool, Optional[Dict], str]: (success, instance_details, message)
        """
        self.is_running = True
        self.stop_requested = False
        self.session_id = str(uuid.uuid4())[:8]
        deadline = (
            time.monotonic() + max_duration_minutes * 60
            if max_duration_minutes and max_duration_minutes > 0
            else None
        )

        logger.info(f"--- Starting Instance Provisioning Session (ID: {self.session_id}) ---")
        self._notify("STARTED", {"session_id": self.session_id, "message": "Provisioning task started."})

        # 1. Initialize Network Subnet (IPv4 Only)
        net_provisioner = NetworkProvisioner(
            self.auth_manager,
            self.settings.oci.compartment_ocid,
            self.settings.network
        )
        try:
            subnet_id = net_provisioner.get_or_create_network()
        except Exception as ex:
            msg = f"Network initialization failed: {ex}"
            logger.error(msg)
            self._notify("ERROR", {"session_id": self.session_id, "error": msg})
            self.is_running = False
            return False, None, msg

        # 2. Resolve Availability & Fault Domains
        compute_service = InstanceService(self.auth_manager, self.settings.oci.compartment_ocid)
        try:
            ads = compute_service.list_availability_domains()
        except Exception as ex:
            msg = f"Failed to list Availability Domains: {ex}"
            logger.error(msg)
            self._notify("ERROR", {"session_id": self.session_id, "error": msg})
            self.is_running = False
            return False, None, msg

        rotator = DomainRotator(
            availability_domains=ads,
            rotate_ad=self.settings.retry.rotate_ad,
            rotate_fd=self.settings.retry.rotate_fd
        )
        backoff_calc = BackoffCalculator(self.settings.retry)

        attempt_count = 0
        max_retries = self.settings.retry.max_retries  # 0 = infinite
        last_success_details: Optional[Dict[str, Any]] = None

        while self.is_running and not self.stop_requested:
            if deadline is not None and time.monotonic() >= deadline:
                msg = f"Maximum session duration ({max_duration_minutes}m) reached."
                logger.info(msg)
                self.is_running = False
                if last_success_details is not None:
                    return True, last_success_details, msg
                return False, None, msg

            attempt_count += 1
            if max_retries > 0 and attempt_count > max_retries:
                msg = f"Maximum retry limit ({max_retries}) reached without success."
                logger.error(msg)
                self._notify("FAILED", {"session_id": self.session_id, "error": msg})
                self.is_running = False
                return False, None, msg

            ad, fd = rotator.get_next_domain_pair()

            # 3. Generate Fresh RSA 4096 Key Pair for this attempt
            ssh_priv, ssh_pub, ssh_pub_content = SSHKeyGenerator.generate_key_pair(
                self.settings.instance.display_name,
                keys_dir=self.settings.storage.keys_dir
            )

            logger.info(
                f"[Attempt #{attempt_count}] Requesting launch in AD '{ad}', FD '{fd}'..."
            )
            self._notify("ATTEMPT_START", {
                "session_id": self.session_id,
                "attempt": attempt_count,
                "ad": ad,
                "fd": fd
            })

            # Attempt OCI Launch
            success, instance_obj, launch_msg = compute_service.launch_instance(
                spec=self.settings.instance,
                subnet_id=subnet_id,
                ssh_public_key=ssh_pub_content,
                availability_domain=ad,
                fault_domain=fd
            )

            backoff_sec = backoff_calc.get_delay_seconds(attempt_count)

            # Persist attempt log into SQLite
            retry_record = RetryLogRecord(
                session_id=self.session_id,
                attempt_number=attempt_count,
                availability_domain=ad,
                fault_domain=fd,
                status_code=200 if success else 500,
                error_code="SUCCESS" if success else "OutOfCapacity",
                error_message=launch_msg,
                backoff_seconds=backoff_sec
            )
            try:
                self.repo.log_retry_attempt(retry_record)
            except Exception as db_err:
                logger.warning(f"Could not persist attempt record to DB: {db_err}")

            if success and instance_obj:
                logger.info(f"SUCCESS! Instance '{instance_obj.display_name}' created successfully on attempt #{attempt_count}.")
                
                # Retrieve Public IP address if assigned
                public_ip = "Assigning..."
                try:
                    vnic_attachments = compute_service.compute_client.list_vnic_attachments(
                        compartment_id=self.settings.oci.compartment_ocid,
                        instance_id=instance_obj.id
                    ).data
                    if vnic_attachments:
                        vnic_id = vnic_attachments[0].vnic_id
                        vnic = compute_service.auth_manager.get_network_client().get_vnic(vnic_id).data
                        public_ip = vnic.public_ip or "Private Subnet Only"
                except Exception as ex:
                    logger.warning(f"Could not immediately fetch Public IP: {ex}")

                details = {
                    "session_id": self.session_id,
                    "instance_id": instance_obj.id,
                    "display_name": instance_obj.display_name,
                    "shape": instance_obj.shape,
                    "ocpus": self.settings.instance.ocpus,
                    "memory_gb": self.settings.instance.memory_in_gbs,
                    "public_ip": public_ip,
                    "availability_domain": ad,
                    "fault_domain": fd,
                    "attempts": attempt_count,
                    "keys_base_dir": self.settings.storage.keys_dir,
                    "ssh_key_dir": f"{self.settings.storage.keys_dir}/{self.settings.instance.display_name}"
                }

                # Save finalized instance history record
                hist_record = InstanceHistoryRecord(
                    session_id=self.session_id,
                    instance_name=instance_obj.display_name,
                    instance_ocid=instance_obj.id,
                    status="SUCCESS",
                    shape=instance_obj.shape,
                    ocpus=self.settings.instance.ocpus,
                    memory_gb=self.settings.instance.memory_in_gbs,
                    boot_volume_gb=self.settings.instance.boot_volume_size_in_gbs,
                    public_ip=public_ip,
                    region=self.settings.oci.region,
                    availability_domain=ad,
                    fault_domain=fd,
                    attempt_count=attempt_count,
                    ssh_key_dir=details["ssh_key_dir"]
                )
                self.repo.save_instance_record(hist_record)

                self._archive_successful_keys(instance_obj.display_name, attempt_count)
                self._notify("SUCCESS", details)
                last_success_details = details

                if self.settings.retry.continue_after_success and (max_retries == 0 or attempt_count < max_retries):
                    if deadline is not None and time.monotonic() + backoff_sec >= deadline:
                        msg = f"Maximum session duration ({max_duration_minutes}m) reached after success."
                        logger.info(msg)
                        self.is_running = False
                        return True, details, msg
                    logger.info(
                        f"Continue-after-success enabled. Waiting {backoff_sec}s before next creation attempt..."
                    )
                    self._sleep_with_countdown(backoff_sec)
                    continue

                self.is_running = False
                return True, details, f"Instance created on attempt #{attempt_count}. IP: {public_ip}"

            # IF ATTEMPT FAILED: Automatically delete/clean up failed attempt SSH keys!
            logger.warning(f"[Attempt #{attempt_count} Failed]: {launch_msg}. Auto-deleting failed attempt SSH keys...")
            SSHKeyGenerator.cleanup_key_pair(
                self.settings.instance.display_name,
                keys_dir=self.settings.storage.keys_dir
            )

            self._notify("ATTEMPT_FAILED", {
                "session_id": self.session_id,
                "attempt": attempt_count,
                "error": launch_msg,
                "backoff_sec": backoff_sec
            })

            if max_retries > 0 and attempt_count >= max_retries:
                msg = f"Maximum retry limit ({max_retries}) reached."
                logger.info(msg)
                self._notify("FAILED", {"session_id": self.session_id, "error": msg})
                self.is_running = False
                if last_success_details is not None:
                    return True, last_success_details, msg
                return False, None, msg

            if deadline is not None and time.monotonic() + backoff_sec >= deadline:
                msg = f"Maximum session duration ({max_duration_minutes}m) reached."
                logger.info(msg)
                self.is_running = False
                if last_success_details is not None:
                    return True, last_success_details, msg
                return False, None, msg

            self._sleep_with_countdown(backoff_sec)

        logger.info("Retry loop terminated.")
        self.is_running = False
        if last_success_details is not None:
            return True, last_success_details, "Retry loop stopped after successful creation."
        return False, None, "Retry loop stopped by user."
