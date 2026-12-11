"""
OCI Authentication and Client Initialization Module.
Provides config builder and identity validation tools for Oracle Cloud Infrastructure.
"""

import os
import re
from typing import Dict, Any, Tuple
import oci
from config.settings import OCICredentials
from logger.log_manager import logger

_PEM_BLOCK_RE = re.compile(
    r"(-----BEGIN [A-Z0-9 ]+-----)\s*(.*?)\s*(-----END [A-Z0-9 ]+-----)",
    re.DOTALL,
)


def normalize_pem_content(raw: str) -> str:
    """Normalizes PEM private key text from env vars or secrets (handles escaped newlines, CRLF, quotes)."""
    cleaned = raw.strip()
    if (cleaned.startswith('"') and cleaned.endswith('"')) or (
        cleaned.startswith("'") and cleaned.endswith("'")
    ):
        cleaned = cleaned[1:-1].strip()
    cleaned = cleaned.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\r\n", "\n")

    match = _PEM_BLOCK_RE.search(cleaned)
    if not match:
        return cleaned

    header, body, footer = match.groups()
    b64 = re.sub(r"\s+", "", body)
    wrapped = "\n".join(b64[i : i + 64] for i in range(0, len(b64), 64))
    return f"{header}\n{wrapped}\n{footer}\n"


class OCIAuthManager:
    """Manages OCI SDK authentication dictionary and client instantiation."""

    def __init__(self, credentials: OCICredentials):
        self.credentials = credentials

    def build_config_dict(self) -> Dict[str, Any]:
        """Builds standard dictionary expected by OCI SDK clients."""
        # Allow environment variable overrides (useful for GitHub Actions & CI)
        user_ocid = os.environ.get("OCI_USER_OCID") or self.credentials.user_ocid
        tenancy_ocid = os.environ.get("OCI_TENANCY_OCID") or self.credentials.tenancy_ocid
        fingerprint = os.environ.get("OCI_FINGERPRINT") or self.credentials.fingerprint
        region = os.environ.get("OCI_REGION") or self.credentials.region

        config = {
            "user": user_ocid,
            "fingerprint": fingerprint,
            "tenancy": tenancy_ocid,
            "region": region,
        }

        # Check key content from env var or credentials model first
        env_key_content = os.environ.get("OCI_KEY_CONTENT")
        model_key_content = self.credentials.key_content.get_secret_value() if self.credentials.key_content else ""

        if env_key_content and env_key_content.strip():
            normalized = normalize_pem_content(env_key_content)
            if "-----BEGIN" not in normalized or "-----END" not in normalized:
                raise ValueError(
                    "OCI_KEY_CONTENT is set but invalid: missing '-----BEGIN ... PRIVATE KEY-----' / '-----END ...-----' markers."
                )
            config["key_content"] = normalized
        elif model_key_content and "-----BEGIN" in model_key_content:
            config["key_content"] = normalize_pem_content(model_key_content)
        elif (
            self.credentials.key_file_path
            and os.path.exists(self.credentials.key_file_path)
            and os.path.getsize(self.credentials.key_file_path) > 0
        ):
            config["key_file"] = self.credentials.key_file_path
        elif os.path.exists("./oci_api_key.pem") and os.path.getsize("./oci_api_key.pem") > 0:
            config["key_file"] = "./oci_api_key.pem"
        else:
            raise ValueError("OCI API Private Key not found or empty. Provide OCI_KEY_CONTENT or valid key_file_path.")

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
            tenancy_ocid = config["tenancy"]
            tenancy_response = identity_client.get_tenancy(tenancy_ocid)
            
            tenancy_name = tenancy_response.data.name
            logger.info(f"OCI Authentication Successful. Tenancy Name: '{tenancy_name}', Region: '{config['region']}'")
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
