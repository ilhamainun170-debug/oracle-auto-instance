"""
Compute Instance Service Module.
Handles Availability/Fault Domain resolution and OCI Compute launch requests.
"""

from typing import List, Optional, Tuple, Dict, Any
import oci
from auth.oci_auth import OCIAuthManager
from config.settings import InstanceSpec
from compute.cost_protector import CostProtector
from compute.image_resolver import ImageResolver
from logger.log_manager import logger


class InstanceService:
    """Manages OCI compute instance provisioning and metadata resolution."""

    def __init__(self, auth_manager: OCIAuthManager, compartment_ocid: str):
        self.auth_manager = auth_manager
        self.compartment_ocid = compartment_ocid
        self.compute_client = auth_manager.get_compute_client()
        self.identity_client = auth_manager.get_identity_client()
        self.image_resolver = ImageResolver(auth_manager, compartment_ocid)

    def list_availability_domains(self) -> List[str]:
        """Returns list of Availability Domain names for the tenancy/region."""
        try:
            response = self.identity_client.list_availability_domains(self.compartment_ocid)
            ads = [ad.name for ad in response.data]
            logger.info(f"Resolved {len(ads)} Availability Domains: {ads}")
            return ads
        except Exception as ex:
            logger.error(f"Failed to list Availability Domains: {ex}")
            raise ex

    def list_fault_domains(self, availability_domain: str) -> List[str]:
        """Returns list of Fault Domain names for a specific Availability Domain."""
        try:
            response = self.identity_client.list_fault_domains(
                compartment_id=self.compartment_ocid,
                availability_domain=availability_domain
            )
            fds = [fd.name for fd in response.data]
            return fds
        except Exception as ex:
            logger.warning(f"Failed to list Fault Domains for '{availability_domain}': {ex}")
            return ["FAULT-DOMAIN-1", "FAULT-DOMAIN-2", "FAULT-DOMAIN-3"]

    def launch_instance(
        self,
        spec: InstanceSpec,
        subnet_id: str,
        ssh_public_key: str,
        availability_domain: str,
        fault_domain: Optional[str] = None,
        image_id: Optional[str] = None
    ) -> Tuple[bool, Optional[oci.core.models.Instance], str]:
        """
        Launches an OCI Compute Instance with strict cost protection.

        Returns:
            Tuple[bool, Optional[Instance], str]: (success, instance_object, message_or_error)
        """
        # 1. Cost Protector Guardrail Validation
        valid, cost_msg = CostProtector.validate_instance_spec(spec)
        if not valid:
            return False, None, cost_msg

        # 2. Dynamic Image Resolution if not provided
        if not image_id:
            image_id = self.image_resolver.get_latest_ubuntu_image_ocid(
                shape=spec.shape,
                os_name=spec.operating_system,
                os_version=spec.os_version
            )

        # 3. Construct Launch Details
        vnic_details = oci.core.models.CreateVnicDetails(
            assign_public_ip=spec.always_free_mode or True,
            subnet_id=subnet_id,
            display_name=f"{spec.display_name}-VNIC",
        )

        shape_config = oci.core.models.LaunchInstanceShapeConfigDetails(
            ocpus=spec.ocpus,
            memory_in_gbs=spec.memory_in_gbs
        )

        source_details = oci.core.models.InstanceSourceViaImageDetails(
            image_id=image_id,
            boot_volume_size_in_gbs=spec.boot_volume_size_in_gbs
        )

        launch_details = oci.core.models.LaunchInstanceDetails(
            compartment_id=self.compartment_ocid,
            availability_domain=availability_domain,
            fault_domain=fault_domain,
            display_name=spec.display_name,
            shape=spec.shape,
            shape_config=shape_config,
            source_details=source_details,
            create_vnic_details=vnic_details,
            metadata={"ssh_authorized_keys": ssh_public_key.strip()}
        )

        logger.info(
            f"Attempting to launch instance '{spec.display_name}' in AD '{availability_domain}', "
            f"FD '{fault_domain or 'AUTO'}'..."
        )

        try:
            response = self.compute_client.launch_instance(launch_details)
            instance = response.data
            logger.info(f"Instance Launch Command Accepted! Instance OCID: {instance.id}")
            return True, instance, f"Instance created successfully. OCID: {instance.id}"
        except oci.exceptions.ServiceError as se:
            logger.warning(f"OCI Service Error ({se.status} / {se.code}): {se.message}")
            return False, None, f"ServiceError ({se.status} - {se.code}): {se.message}"
        except Exception as ex:
            logger.error(f"Unexpected launch error: {ex}")
            return False, None, f"Error: {str(ex)}"
