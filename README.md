
# SSL Expiry Monitoring (Tencent Cloud)

This script checks SSL certificate expiry from Tencent Cloud and sends an email notification when the remaining validity is below a defined threshold.

## Features

* Fetch SSL certificate details via Tencent Cloud API
* Convert expiry time to WIB timezone
* Calculate remaining days
* Send email alert when certificate is near expiry
* Exit codes for automation (Jenkins, Cron, etc.)

---

## Requirements

* Python 3.8+
* Internet access
* Tencent Cloud account
* SMTP server (for email notifications)

---

## Installation

No manual dependency installation needed.
The script will auto-install required package:

* `tencentcloud-sdk-python`

---

## Configuration

Set environment variables (recommended via `.env` or export):

### Tencent Cloud

```
TENCENT_SECRET_ID=your_secret_id
TENCENT_SECRET_KEY=your_secret_key
CERT_ID=your_certificate_id
WARNING_DAYS=30
```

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

## Access Key Recommendation (Important)

Do **NOT** use root account credentials.

Create a **CAM user** with minimum required permission:

* Policy: `QcloudSSLReadOnlyAccess`

This ensures:

* Read-only access to SSL certificates
* Reduced security risk if credentials are exposed

### Steps:

1. Go to Tencent Cloud Console
2. Navigate to **CAM (Cloud Access Management)**
3. Create new user
4. Assign policy:

   * `QcloudSSLReadOnlyAccess`
5. Generate **SecretId** and **SecretKey**
6. Use those credentials in the script

---

## Usage

Run manually:

```
python ssl_check.py
```

Or via cron:

```
35 15 * * * /usr/bin/python3 /path/to/script.py
```

---

## Exit Codes

| Code | Meaning                                       |
| ---- | --------------------------------------------- |
| 0    | OK (certificate still valid)                  |
| 1    | Warning (expiry within threshold, email sent) |
| 2    | Error (configuration/API failure)             |

---

## Email Format

Example:

```
Subject:
[25 Days Left] SSL Expiry Warning - example.com

Body:
Domain : example.com
Certificate ID : WsMapnEG
Days Left : 25
Expiry Date : Wed, 15/04/2026 16:23 WIB

Action required.
```

---

## Notes

* Script uses **SMTP over SSL** (`SMTP_SSL`)
* Make sure port matches your SMTP provider (usually 465)
* If using port 587, switch to `starttls()` instead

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