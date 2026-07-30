# SSL Expiry Monitoring (Tencent Cloud)

This script checks SSL certificate expiry from Tencent Cloud (via STS AssumeRole) and sends a consolidated email notification when one or more certificates are near their expiry threshold.

## Features

* Fetch SSL certificate details for **multiple certificates** via Tencent Cloud API
* Uses **STS AssumeRole** temporary credentials for enhanced security
* Convert expiry time to WIB timezone (UTC+7)
* Calculate remaining days for each certificate
* Send a **single consolidated email** when any certificate is near expiry
* Domain-specific renewal instructions embedded in the email body
* Auto-install dependencies at runtime
* Exit codes for automation (Jenkins, Cron, etc.)

---

## Requirements

* Python 3.8+
* Internet access
* Tencent Cloud account with a CAM role configured for STS AssumeRole
* SMTP server (for email notifications)

---

## Installation

No manual dependency installation needed.
The script will auto-install the required package:

* `tencentcloud-sdk-python`

---

## Configuration

Set environment variables (recommended via `.env` or export):

### Tencent Cloud

```
TENCENT_SECRET_ID=your_secret_id
TENCENT_SECRET_KEY=your_secret_key
CERT_ID=cert_id_1,cert_id_2,cert_id_3
WARNING_DAYS=90
```

`CERT_ID` supports **multiple certificate IDs** separated by commas. The script will check all of them and report any that are expiring.

### SMTP (Email)

```
SMTP_HOST=smtp.example.com
SMTP_PORT=465
SMTP_USER=your_user
SMTP_PASS=your_password
EMAIL_FROM=sender@example.com
EMAIL_TO=recipient1@example.com,recipient2@example.com
```

---

## How It Works

### STS AssumeRole

The script does **not** use the provided credentials directly for API calls. Instead, it:

1. Uses `TENCENT_SECRET_ID` / `TENCENT_SECRET_KEY` to call STS AssumeRole
2. Obtains temporary credentials (valid for 1 hour)
3. Uses those temporary credentials to fetch certificate details

This means the static credentials only need the `sts:AssumeRole` permission, and the target role holds the actual SSL read permission — reducing the blast radius if credentials are exposed.

### Certificate Check Flow

1. Iterate over all certificate IDs in `CERT_ID`
2. For each, call `DescribeCertificateDetail` to get domain and expiry
3. Calculate days remaining in WIB timezone
4. Collect all certificates that fall below `WARNING_DAYS`
5. If any warnings exist, send a single consolidated email
6. The email subject highlights the most urgent certificate

---

## Access Key Recommendation

Do **NOT** use root account credentials.

Create a **CAM user** with the minimum required permission:

* Policy: `sts:AssumeRole` (to assume the target role)

The target role (configured in the script) should have:

* Policy: `QcloudSSLReadOnlyAccess`

This ensures:

* Static credentials only allow role assumption, not direct API access
* SSL read access is scoped to temporary credentials
* Reduced security risk if static credentials are exposed

### Steps:

1. Go to Tencent Cloud Console
2. Navigate to **CAM (Cloud Access Management)**
3. Create a new CAM user with `sts:AssumeRole` permission
4. Generate **SecretId** and **SecretKey** for that user
5. Create or use an existing role with `QcloudSSLReadOnlyAccess` policy
6. Update the `ROLE_ARN` variable in the script to match your role
7. Use the CAM user credentials in the environment variables

---

## Usage

Run manually:

```
python main.py
```

Or via cron:

```
35 15 * * * /usr/bin/python3 /path/to/main.py
```

---

## Exit Codes

| Code | Meaning                                                |
| ---- | ------------------------------------------------------ |
| 0    | OK (all certificates still valid)                      |
| 1    | Warning (at least one certificate near expiry, email sent) |
| 2    | Error (configuration/API failure, or all certs errored)    |

---

## Email Format

### Single Certificate Warning

```
Subject:
[25 Days Left] SSL Expiry Warning - example.com

Body:
Root Account : <account_name> - Tencent Cloud

The following 1 certificate(s) are expiring soon:

--------------------------------------------------
Domain         : example.com
Certificate ID : WsMapnEG
Days Left      : 25
Expiry Date    : Wed, 15/04/2026 16:23 WIB

Action required.
```

### Multiple Certificate Warning

```
Subject:
[10 Days Left] SSL Expiry Warning - urgent.example.com and 2 more

Body:
Root Account : <account_name> - Tencent Cloud

The following 3 certificate(s) are expiring soon:

--------------------------------------------------
Domain         : urgent.example.com
Certificate ID : CertId001
Days Left      : 10
Expiry Date    : Wed, 20/04/2026 16:23 WIB
--------------------------------------------------
Domain         : other.example.com
Certificate ID : CertId002
Days Left      : 15
Expiry Date    : Mon, 25/04/2026 10:00 WIB
--------------------------------------------------
Domain         : another.example.com
Certificate ID : CertId003
Days Left      : 20
Expiry Date    : Sat, 30/04/2026 08:00 WIB

Action required.
```

### Domain-Specific Instructions

The script can include tailored renewal instructions per domain (e.g., DNS validation vs. file validation). Configure these by editing the `domain_instructions` dictionary in the script.

---

## Notes

* Script uses **SMTP over SSL** (`SMTP_SSL`)
* Make sure port matches your SMTP provider (usually 465)
* If using port 587, switch to `starttls()` instead
* STS temporary credentials expire after 1 hour — the script runtime is negligible by comparison
* `WARNING_DAYS` defaults to **90** if not set

---

## Common Issues

### 1. Invalid EMAIL_TO

```
not a valid identifier
```

Fix:

```
export EMAIL_TO="user1@example.com,user2@example.com"
```

### 2. SMTP Failure

* Check credentials
* Check port (465 vs 587)
* Ensure firewall allows outbound SMTP

### 3. STS AssumeRole Failure

* Verify the CAM user has `sts:AssumeRole` permission
* Verify the target role ARN is correct
* Check that the role trust policy allows the CAM user to assume it

### 4. Multiple CERT_ID Format

Ensure certificate IDs are comma-separated without spaces (or with spaces — the script trims them):

```
export CERT_ID="certId1,certId2,certId3"
```