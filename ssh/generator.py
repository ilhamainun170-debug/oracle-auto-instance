"""
SSH Key Pair Generator Module.
Generates RSA 4096-bit key pairs, handles secure storage, and cleanup for failed attempts.
"""

import os
import shutil
from pathlib import Path
from typing import Tuple
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization
from logger.log_manager import logger


class SSHKeyGenerator:
    """Handles generation and lifecycle of RSA 4096-bit key pairs for OCI Compute instances."""

    @staticmethod
    def generate_key_pair(instance_name: str, keys_dir: str = "./keys") -> Tuple[str, str, str]:
        """
        Generates RSA 4096-bit key pair, saves private and public keys to:
        {keys_dir}/{instance_name}/id_rsa and {keys_dir}/{instance_name}/id_rsa.pub.

        Returns:
            Tuple[str, str, str]: (private_key_path, public_key_path, public_key_content)
        """
        target_dir = Path(keys_dir) / instance_name
        target_dir.mkdir(parents=True, exist_ok=True)

        private_key_path = target_dir / "id_rsa"
        public_key_path = target_dir / "id_rsa.pub"

        # Generate RSA 4096 key pair
        private_key = rsa.generate_private_key(
            public_exponent=65537,
            key_size=4096,
        )

        # Export private key in OpenSSH format
        pem_private = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.OpenSSH,
            encryption_algorithm=serialization.NoEncryption(),
        )

        # Export public key in OpenSSH format
        pub_public = private_key.public_key().public_bytes(
            encoding=serialization.Encoding.OpenSSH,
            format=serialization.PublicFormat.OpenSSH,
        )

        # Write private key
        with open(private_key_path, "wb") as f:
            f.write(pem_private)

        # Restrict POSIX file permissions (chmod 600)
        try:
            os.chmod(private_key_path, 0o600)
        except Exception:
            pass  # Windows permissions handled natively

        # Write public key
        with open(public_key_path, "wb") as f:
            f.write(pub_public)

        pub_content = pub_public.decode("utf-8").strip()
        logger.info(f"Generated fresh SSH key pair for attempt '{instance_name}' in: {target_dir}")

        return str(private_key_path), str(public_key_path), pub_content

    @staticmethod
    def cleanup_key_pair(instance_name: str, keys_dir: str = "./keys"):
        """Deletes SSH key pair files if an attempt fails."""
        target_dir = Path(keys_dir) / instance_name
        if target_dir.exists():
            try:
                shutil.rmtree(target_dir)
                logger.info(f"Auto-deleted failed attempt SSH keys directory: {target_dir}")
            except Exception as ex:
                logger.warning(f"Could not delete SSH keys directory {target_dir}: {ex}")
