"""
Dynamic Image Resolver Module.
Queries OCI Compute APIs for official Canonical Ubuntu 24.04 LTS image OCIDs dynamically.
"""

from typing import Optional, List
import oci
from auth.oci_auth import OCIAuthManager
from logger.log_manager import logger


class ImageResolver:
    """Dynamically resolves latest Canonical Ubuntu LTS image OCIDs from OCI."""

    def __init__(self, auth_manager: OCIAuthManager, compartment_ocid: str):
        self.auth_manager = auth_manager
        self.compartment_ocid = compartment_ocid
        self.compute_client = auth_manager.get_compute_client()

    def get_latest_ubuntu_image_ocid(
        self,
        shape: str = "VM.Standard.A1.Flex",
        os_name: str = "Canonical Ubuntu",
        os_version: str = "24.04"
    ) -> str:
        """
        Dynamically finds and returns the latest Canonical Ubuntu 24.04 LTS Image OCID
        compatible with the specified shape (VM.Standard.A1.Flex).
        """
        logger.info(f"Dynamically searching for latest '{os_name} {os_version}' image for shape '{shape}'...")
        try:
            response = self.compute_client.list_images(
                compartment_id=self.compartment_ocid,
                shape=shape,
                operating_system=os_name,
                operating_system_version=os_version,
                sort_by="TIMECREATED",
                sort_order="DESC"
            )
            images: List[oci.core.models.Image] = response.data

            if not images:
                # Fallback search for any Canonical Ubuntu image compatible with shape
                logger.warning(f"Exact image '{os_name} {os_version}' not returned. Fallback searching all {os_name} images...")
                response = self.compute_client.list_images(
                    compartment_id=self.compartment_ocid,
                    shape=shape,
                    operating_system=os_name,
                    sort_by="TIMECREATED",
                    sort_order="DESC"
                )
                images = response.data

            if not images:
                raise RuntimeError(
                    f"No compatible '{os_name}' images found for shape '{shape}' in compartment '{self.compartment_ocid}'."
                )

            latest_image = images[0]
            logger.info(
                f"Resolved Image: '{latest_image.display_name}' | OCID: '{latest_image.id}' | Created: {latest_image.time_created}"
            )
            return latest_image.id

        except Exception as ex:
            logger.error(f"Failed to dynamically resolve Ubuntu image: {ex}")
            raise ex
