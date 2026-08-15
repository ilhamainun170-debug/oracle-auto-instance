# Oracle Cloud Auto Instance Creator (Production Edition)

A production-grade, cross-platform Desktop GUI and CLI application built in Python 3.13+ for automatically provisioning Oracle Cloud Infrastructure (OCI) Compute Instances.

When Oracle Cloud returns **Out of Capacity**, this application automatically retries launch requests using smart backoff strategies and Availability/Fault Domain rotation until an instance is successfully created without requiring manual intervention.

---

## Key Features

- **Strict Always Free Guardrails**:
  - Automatically restricts compute shape to `VM.Standard.A1.Flex` (Max 2 OCPU, 12 GB RAM, 50 GB Boot Volume).
  - Dynamically resolves the latest official Canonical Ubuntu 24.04 LTS image OCID (no hardcoded OCIDs).
  - Blocks any billable shape or configuration when Always Free Mode is enabled.

- **IPv4-Only Network Auto-Provisioning**:
  - Automatically detects or provisions missing VCN (`10.0.0.0/16`), Public Subnet (`10.0.1.0/24`), Internet Gateway, Route Table, and Security List.
  - Strictly IPv4-only. IPv6 is completely disabled.

- **SSH Key Security Engine**:
  - Automatically generates RSA 4096-bit key pair (`id_rsa` and `id_rsa.pub`) saved in `./keys/{instance_name}/`.
  - Provides a single-click **"Download SSH Keys (.zip)"** button in GUI.
  - Private key is concealed from logs, dumps, and UI displays.

- **Smart Capacity Retry System**:
  - Automatically handles `Out of Capacity` (HTTP 500, 429, ServiceError).
  - Rotates Availability Domains (AD1 ➔ AD2 ➔ AD3) and Fault Domains (FD1 ➔ FD2 ➔ FD3) round-robin.
  - Configurable backoff intervals (1m, 2m, 5m, 10m, 15m, 30m) or exponential backoff with infinite retry mode.

- **Telegram Bot Notifications**:
  - Instant Telegram alerts for creation startup and successful instance provisioning containing assigned Public IPv4 address, shape, AD/FD, and SSH key location.

- **Cross-Platform Interfaces**:
  - **PySide6 Desktop GUI**: Modern responsive dashboard with dark/light themes, stat cards, progress countdown bar, and live log monitor.
  - **Typer + Rich CLI**: Headless command-line interface.
  - **GitHub Actions**: Pre-configured workflow for automated background scheduled runs.

- **Audit Logging & Report Exporter**:
  - SQLite database history.
  - Export report capabilities to **CSV**, **JSON**, and **PDF**.

---

## Installation & Setup

### 1. Requirements
- Python 3.13+
- Windows 10/11, Linux, or macOS

### 2. Install Dependencies
```bash
git clone https://github.com/user/oracle-auto-instance.git
cd oracle-auto-instance
pip install -r requirements.txt
```

---

## Usage Instructions

### Launching PySide6 Desktop GUI
```bash
python app.py
```

### Running CLI Commands
```bash
# Test OCI Authentication & Connection
python cli.py test-auth

# Test Telegram Bot Notification
python cli.py test-telegram

# Start Automatic Instance Provisioning Retry Engine
python cli.py create --always-free --infinite

# View Instance History Table
python cli.py history

# Export Audit History to PDF, CSV, or JSON
python cli.py export --format pdf --output ./my_report
```

---

## Configuration (`config/default_config.yaml`)

```yaml
oci:
  user_ocid: "ocid1.user.oc1..aaaaaaaapf6ftvyhymvzkbtc6k32kjpaden6n5mb43hvy5fh76eebb4zwajq"
  tenancy_ocid: "ocid1.tenancy.oc1..aaaaaaaamskmvermzaohas3lpdwvdp4uxpps2qdfdgb3fwovsmxoz3hnteba"
  compartment_ocid: "ocid1.tenancy.oc1..aaaaaaaamskmvermzaohas3lpdwvdp4uxpps2qdfdgb3fwovsmxoz3hnteba"
  fingerprint: "9e:49:8e:5c:3a:fc:e0:8c:fa:bf:1a:52:d8:05:4e:0e"
  region: "ap-batam-1"
  key_file_path: "./oci_api_key.pem"

instance:
  display_name: "Oracle-Ubuntu-A1-Free"
  shape: "VM.Standard.A1.Flex"
  ocpus: 2.0
  memory_in_gbs: 12.0
  boot_volume_size_in_gbs: 50
  operating_system: "Canonical Ubuntu"
  os_version: "24.04"
  always_free_mode: true

telegram:
  enabled: true
  bot_token: "8949073330:AAEJJPxfxOg4JvFggXZ6OXHlxIw63VSnWXQ"
  chat_id: "6093512734"
```

---

## GitHub Actions Automated Provisioning

To enable background automated provisioning via GitHub Actions:
1. Push repository to GitHub.
2. Navigate to **Settings > Secrets and variables > Actions**.
3. Add secrets: `OCI_USER_OCID`, `OCI_TENANCY_OCID`, `OCI_COMPARTMENT_OCID`, `OCI_FINGERPRINT`, `OCI_REGION`, `OCI_KEY_CONTENT`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`.
4. Enable `.github/workflows/auto_create_instance.yml`.

---

## Verification & Testing

Run unit and integration test suite:
```bash
python -m pytest tests/ -v
```

---

## License

MIT License — Original, clean, modular software architecture.
