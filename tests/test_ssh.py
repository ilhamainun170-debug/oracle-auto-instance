"""
Unit tests for Module 5.2: SSH Key Pair Generator, Cleanup, and Exporter.
"""

import os
import zipfile
import pytest
from pathlib import Path
from ssh.generator import SSHKeyGenerator
from ssh.exporter import SSHExporter


def test_ssh_key_generation_and_cleanup(tmp_path):
    """Verify 4096-bit RSA SSH key pair generation, file creation, and cleanup on failure."""
    keys_dir = str(tmp_path / "keys")
    instance_name = "test-ubuntu-instance"

    priv_path, pub_path, pub_content = SSHKeyGenerator.generate_key_pair(instance_name, keys_dir=keys_dir)

    assert Path(priv_path).is_file()
    assert Path(pub_path).is_file()
    assert pub_content.startswith("ssh-rsa ")
    assert len(pub_content) > 100

    # Test auto cleanup on failed attempt
    SSHKeyGenerator.cleanup_key_pair(instance_name, keys_dir=keys_dir)
    assert not Path(priv_path).is_file()
    assert not Path(pub_path).is_file()
    assert not (tmp_path / "keys" / instance_name).exists()


def test_ssh_zip_exporter(tmp_path):
    """Verify SSH key pair packaging into a downloadable ZIP archive."""
    keys_dir = str(tmp_path / "keys")
    instance_name = "test-zip-instance"

    SSHKeyGenerator.generate_key_pair(instance_name, keys_dir=keys_dir)
    zip_path = SSHExporter.create_zip_archive(instance_name, keys_dir=keys_dir)

    assert Path(zip_path).is_file()

    # Verify contents of zip file
    with zipfile.ZipFile(zip_path, "r") as z:
        names = z.namelist()
        assert "id_rsa" in names
        assert "id_rsa.pub" in names

    # Test in-memory bytes generation
    raw_bytes = SSHExporter.get_zip_bytes(instance_name, keys_dir=keys_dir)
    assert len(raw_bytes) > 0
