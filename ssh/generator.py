"""
SSH Key Pair Generator Module.
Generates RSA 4096-bit key pairs and stores them securely.
"""

import os
from pathlib import Path
from typing import Tuple
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization
from logger.log_manager import logger


class SSHKeyGenerator:
    """Handles generation of RSA 4096-bit key pairs for OCI Compute instances."""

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

        # Return existing keys if already generated
        if private_key_path.is_file() and public_key_path.is_file():
            logger.info(f"Existing SSH key pair found for instance '{instance_name}' at: {target_dir}")
            with open(public_key_path, "r", encoding="utf-8") as pub_f:
                pub_content = pub_f.read().strip()
            return str(private_key_path), str(public_key_path), pub_content

        logger.info(f"Generating new RSA 4096-bit SSH key pair for instance '{instance_name}'...")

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
        logger.info(f"Successfully generated SSH key pair for '{instance_name}' in: {target_dir}")

        return str(private_key_path), str(public_key_path), pub_content
