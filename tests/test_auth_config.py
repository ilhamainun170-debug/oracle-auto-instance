"""
Unit tests for Module 5.1: Auth, Configuration & Logging Subsystem.
"""

import pytest
from pydantic import ValidationError
from config.settings import AppSettings, OCICredentials, InstanceSpec, NetworkConfig
from logger.log_manager import redact_secrets
from auth.oci_auth import OCIAuthManager, normalize_pem_content


def test_load_default_config():
    """Verify loading default_config.yaml succeeds and yields correct models."""
    config = AppSettings.load_from_yaml("config/default_config.yaml")
    assert config.oci.region == "ap-batam-1"
    assert config.instance.shape == "VM.Standard.A1.Flex"
    assert config.instance.ocpus == 1.0
    assert config.instance.memory_in_gbs == 6.0
    assert config.instance.boot_volume_size_in_gbs == 50
    assert config.network.enable_ipv6 is False


def test_always_free_shape_guardrail():
    """Verify Always Free mode blocks paid compute shapes."""
    with pytest.raises(ValidationError) as exc_info:
        InstanceSpec(shape="VM.Standard.E4.Flex", always_free_mode=True)
    assert "VM.Standard.A1.Flex" in str(exc_info.value)


def test_always_free_resource_guardrails():
    """Verify Always Free mode blocks >2 OCPU or >12 GB RAM or >50 GB boot volume."""
    with pytest.raises(ValidationError) as exc1:
        InstanceSpec(ocpus=4.0, always_free_mode=True)
    assert "OCPUs" in str(exc1.value)

    with pytest.raises(ValidationError) as exc2:
        InstanceSpec(memory_in_gbs=24.0, always_free_mode=True)
    assert "Memory" in str(exc2.value)

    with pytest.raises(ValidationError) as exc3:
        InstanceSpec(boot_volume_size_in_gbs=100, always_free_mode=True)
    assert "Boot volume" in str(exc3.value)


def test_ipv6_strict_prohibition():
    """Verify enable_ipv6=True is strictly rejected."""
    with pytest.raises(ValidationError) as exc:
        NetworkConfig(enable_ipv6=True)
    assert "IPv6 is strictly prohibited" in str(exc.value)


def test_secret_redactor():
    """Verify RSA Private Keys and bot tokens are masked by redactor."""
    sample_key = "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA...\n-----END RSA PRIVATE KEY-----"
    redacted = redact_secrets(sample_key)
    assert "-----BEGIN RSA PRIVATE KEY-----" not in redacted
    assert "[REDACTED_SECRET]" in redacted

    bot_log = "Sending via bot_token='8949073330:AAEJJPxfxOg4JvFggXZ6OXHlxIw63VSnWXQ'"
    redacted_bot = redact_secrets(bot_log)
    assert "8949073330" not in redacted_bot
    assert "[REDACTED_SECRET]" in redacted_bot


def test_oci_auth_manager_config_dict():
    """Verify OCIAuthManager produces standard OCI SDK config dict."""
    creds = OCICredentials(
        user_ocid="ocid1.user.oc1..testuser",
        tenancy_ocid="ocid1.tenancy.oc1..testtenancy",
        compartment_ocid="ocid1.tenancy.oc1..testcompartment",
        fingerprint="9e:49:8e:5c:3a:fc:e0:8c:fa:bf:1a:52:d8:05:4e:0e",
        region="ap-batam-1",
        key_file_path="./oci_api_key.pem",
    )
    auth = OCIAuthManager(creds)
    cfg = auth.build_config_dict()
    assert cfg["user"] == "ocid1.user.oc1..testuser"
    assert cfg["region"] == "ap-batam-1"
    assert cfg["key_file"] == "./oci_api_key.pem"


def test_normalize_pem_content_and_env_override(monkeypatch, tmp_path):
    """Verify OCIAuthManager normalizes escaped newlines/quotes in OCI_KEY_CONTENT and rejects empty files."""
    sample_pem = "-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQCtest\n-----END PRIVATE KEY-----\nOCI_API_KEY"
    mangled = '"' + sample_pem.replace("\n", "\\n") + '"'
    normalized = normalize_pem_content(mangled)
    assert normalized.startswith("-----BEGIN PRIVATE KEY-----\n")
    assert normalized.endswith("-----END PRIVATE KEY-----\n")
    assert "OCI_API_KEY" not in normalized

    monkeypatch.setenv("OCI_KEY_CONTENT", mangled)
    creds = OCICredentials(
        user_ocid="ocid1.user.oc1..testuser",
        tenancy_ocid="ocid1.tenancy.oc1..testtenancy",
        compartment_ocid="ocid1.tenancy.oc1..testcompartment",
        fingerprint="81:19:f1:ea:ef:cc:00:f9:ea:6a:b0:f4:28:24:2a:bf",
        region="ap-batam-1",
    )
    cfg = OCIAuthManager(creds).build_config_dict()
    assert cfg["key_content"] == normalized

    monkeypatch.delenv("OCI_KEY_CONTENT", raising=False)
    empty_pem = tmp_path / "empty.pem"
    empty_pem.write_text("", encoding="utf-8")
    creds_empty = OCICredentials(
        user_ocid="ocid1.user.oc1..testuser",
        tenancy_ocid="ocid1.tenancy.oc1..testtenancy",
        compartment_ocid="ocid1.tenancy.oc1..testcompartment",
        fingerprint="81:19:f1:ea:ef:cc:00:f9:ea:6a:b0:f4:28:24:2a:bf",
        region="ap-batam-1",
        key_file_path=str(empty_pem),
    )
    cfg_fallback = OCIAuthManager(creds_empty).build_config_dict()
    assert cfg_fallback["key_file"] == "./oci_api_key.pem"
