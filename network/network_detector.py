"""
Network Resource Detector Module.
Inspects OCI compartment for existing VCNs, Subnets, and Gateways (IPv4-only).
"""

from typing import Optional, List, Dict, Any
import oci
from auth.oci_auth import OCIAuthManager
from config.settings import NetworkConfig
from logger.log_manager import logger


class NetworkDetector:
    """Detects existing network resources within a given OCI compartment."""

    def __init__(self, auth_manager: OCIAuthManager, compartment_ocid: str):
        self.auth_manager = auth_manager
        self.compartment_ocid = compartment_ocid
        self.net_client = auth_manager.get_network_client()

    def find_vcn_by_name(self, vcn_name: str) -> Optional[oci.core.models.Vcn]:
        """Finds an existing VCN by display name in the compartment."""
        try:
            vcns: List[oci.core.models.Vcn] = self.net_client.list_vcns(self.compartment_ocid).data
            for vcn in vcns:
                if vcn.display_name == vcn_name and vcn.lifecycle_state in ["AVAILABLE", "PROVISIONING"]:
                    logger.info(f"Existing VCN found: '{vcn.display_name}' ({vcn.id})")
                    return vcn
        except Exception as ex:
            logger.error(f"Error listing VCNs: {ex}")
        return None

    def find_public_subnet(self, vcn_id: str, subnet_name: str) -> Optional[oci.core.models.Subnet]:
        """Finds a public subnet within the specified VCN."""
        try:
            subnets: List[oci.core.models.Subnet] = self.net_client.list_subnets(
                compartment_id=self.compartment_ocid,
                vcn_id=vcn_id
            ).data
            for subnet in subnets:
                # Ensure it's public (prohibit_public_ip_on_vnic == False)
                if subnet.display_name == subnet_name or not subnet.prohibit_public_ip_on_vnic:
                    if subnet.lifecycle_state in ["AVAILABLE", "PROVISIONING"]:
                        logger.info(f"Existing Public Subnet found: '{subnet.display_name}' ({subnet.id})")
                        return subnet
        except Exception as ex:
            logger.error(f"Error listing Subnets: {ex}")
        return None
