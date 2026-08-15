"""
SSH Key Exporter Module.
Packages SSH key pairs into downloadable ZIP archives.
"""

import io
import zipfile
from pathlib import Path
from typing import Optional
from logger.log_manager import logger


class SSHExporter:
    """Handles packaging and exporting SSH key pairs into ZIP archives."""

    @staticmethod
    def create_zip_archive(instance_name: str, keys_dir: str = "./keys", export_path: Optional[str] = None) -> str:
        """
        Creates a ZIP archive containing id_rsa and id_rsa.pub for instance_name.

        Args:
            instance_name (str): Target instance folder name.
            keys_dir (str): Base keys directory path.
            export_path (Optional[str]): Destination zip file path. If None, saves to {keys_dir}/{instance_name}_ssh_keys.zip.

        Returns:
            str: Path to the generated ZIP archive.
        """
        target_dir = Path(keys_dir) / instance_name
        private_key_path = target_dir / "id_rsa"
        public_key_path = target_dir / "id_rsa.pub"

        if not private_key_path.is_file() or not public_key_path.is_file():
            raise FileNotFoundError(f"SSH key pair not found in: {target_dir}")

        if export_path is None:
            zip_file_path = Path(keys_dir) / f"{instance_name}_ssh_keys.zip"
        else:
            zip_file_path = Path(export_path)

        with zipfile.ZipFile(zip_file_path, "w", zipfile.ZIP_DEFLATED) as zip_out:
            zip_out.write(private_key_path, arcname="id_rsa")
            zip_out.write(public_key_path, arcname="id_rsa.pub")

        logger.info(f"Successfully packaged SSH keys for '{instance_name}' into ZIP: {zip_file_path}")
        return str(zip_file_path)

    @staticmethod
    def get_zip_bytes(instance_name: str, keys_dir: str = "./keys") -> bytes:
        """Returns in-memory ZIP bytes for GUI download stream."""
        target_dir = Path(keys_dir) / instance_name
        private_key_path = target_dir / "id_rsa"
        public_key_path = target_dir / "id_rsa.pub"

        if not private_key_path.is_file() or not public_key_path.is_file():
            raise FileNotFoundError(f"SSH key pair not found in: {target_dir}")

        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zip_out:
            zip_out.write(private_key_path, arcname="id_rsa")
            zip_out.write(public_key_path, arcname="id_rsa.pub")

        return buffer.getvalue()
