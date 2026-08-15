"""
OCI Authentication and Client Initialization Module.
Provides config builder and identity validation tools for Oracle Cloud Infrastructure.
"""

from typing import Dict, Any, Tuple
import oci
from config.settings import OCICredentials
from logger.log_manager import logger


class OCIAuthManager:
    """Manages OCI SDK authentication dictionary and client instantiation."""

    def __init__(self, credentials: OCICredentials):
        self.credentials = credentials

    def build_config_dict(self) -> Dict[str, Any]:
        """Builds standard dictionary expected by OCI SDK clients."""
        config = {
            "user": self.credentials.user_ocid,
            "fingerprint": self.credentials.fingerprint,
            "tenancy": self.credentials.tenancy_ocid,
            "region": self.credentials.region,
        }

        if self.credentials.key_content:
            config["key_content"] = self.credentials.key_content.get_secret_value()
        elif self.credentials.key_file_path:
            config["key_file"] = self.credentials.key_file_path
        else:
            raise ValueError("Either key_file_path or key_content must be provided in OCICredentials.")

        return config

    def validate_credentials(self) -> Tuple[bool, str]:
        """
        Validates OCI credentials by attempting to retrieve Tenancy metadata
        via OCI IdentityClient.
        """
        try:
            config = self.build_config_dict()
            oci.config.validate_config(config)
            
            identity_client = oci.identity.IdentityClient(config)
            tenancy_response = identity_client.get_tenancy(self.credentials.tenancy_ocid)
            
            tenancy_name = tenancy_response.data.name
            logger.info(f"OCI Authentication Successful. Tenancy Name: '{tenancy_name}', Region: '{self.credentials.region}'")
            return True, f"Successfully authenticated to tenancy '{tenancy_name}'."
        except oci.exceptions.ServiceError as se:
            err_msg = f"OCI Service Error ({se.status}): {se.message}"
            logger.error(err_msg)
            return False, err_msg
        except oci.exceptions.InvalidConfig as ic:
            err_msg = f"OCI Config Invalid: {str(ic)}"
            logger.error(err_msg)
            return False, err_msg
        except Exception as ex:
            err_msg = f"OCI Auth Failed: {str(ex)}"
            logger.error(err_msg)
            return False, err_msg

    def get_identity_client(self) -> oci.identity.IdentityClient:
        """Returns an initialized OCI IdentityClient."""
        config = self.build_config_dict()
        return oci.identity.IdentityClient(config)

    def get_compute_client(self) -> oci.core.ComputeClient:
        """Returns an initialized OCI ComputeClient."""
        config = self.build_config_dict()
        return oci.core.ComputeClient(config)

    def get_network_client(self) -> oci.core.VirtualNetworkClient:
        """Returns an initialized OCI VirtualNetworkClient."""
        config = self.build_config_dict()
        return oci.core.VirtualNetworkClient(config)
