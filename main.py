import subprocess
import sys
import json
import os
import ssl
from datetime import datetime, timezone, timedelta
import smtplib
from email.mime.text import MIMEText


# =========================
# LOGGER
# =========================
def log(stage, msg):
    print(f"[{stage}] {msg}", flush=True)


# =========================
# OPTIONAL SECRET OBJECT
# =========================
secret = {}


def get_config(key, default=None):
    value = secret.get(key) or os.environ.get(key) or default
    log("CONFIG", f"{key}={'SET' if value else 'MISSING'}")
    return value


# =========================
# RUNTIME DEPENDENCY SETUP
# =========================
def ensure_package(import_name, pip_name=None):
    log("BOOT", f"Checking dependency: {import_name}")

    try:
        __import__(import_name)
        log("BOOT", f"{import_name} already installed")

    except ImportError:
        pkg = pip_name or import_name

        log("BOOT", f"Installing {pkg} ...")

        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "--no-cache-dir", pkg],
            timeout=60
        )

        log("BOOT", f"{pkg} installed successfully")


ensure_package("tencentcloud", "tencentcloud-sdk-python")


# =========================
# IMPORT AFTER INSTALL
# =========================
from tencentcloud.common import credential
from tencentcloud.sts.v20180813 import sts_client, models as sts_models
from tencentcloud.ssl.v20191205 import ssl_client, models


# =========================
# CONFIG
# =========================
TENCENT_SECRET_ID = get_config("TENCENT_SECRET_ID")
TENCENT_SECRET_KEY = get_config("TENCENT_SECRET_KEY")

CERT_IDS = [
    cid.strip()
    for cid in get_config("CERT_ID", "").split(",")
    if cid.strip()
]
WARNING_DAYS = int(get_config("WARNING_DAYS", 90))

SMTP_HOST = get_config("SMTP_HOST")
SMTP_PORT = int(get_config("SMTP_PORT", 465))
SMTP_USER = get_config("SMTP_USER")
SMTP_PASS = get_config("SMTP_PASS")

EMAIL_FROM = get_config("EMAIL_FROM")
EMAIL_TO = get_config("EMAIL_TO")

# =========================
# ASSUME ROLE CONFIG
# =========================
ROLE_ARN = "qcs::cam::uin/200045745575:roleName/tf-exec-admin"
ROLE_SESSION_NAME = "ssl-expiry-check"


# =========================
# VALIDATION
# =========================
if not TENCENT_SECRET_ID:
    log("ERROR", "missing_TENCENT_SECRET_ID")
    sys.exit(2)

if not TENCENT_SECRET_KEY:
    log("ERROR", "missing_TENCENT_SECRET_KEY")
    sys.exit(2)


# =========================
# ASSUME ROLE
# =========================
def assume_role():
    log("STS", f"Assuming role: {ROLE_ARN}")

    base_cred = credential.Credential(
        TENCENT_SECRET_ID,
        TENCENT_SECRET_KEY
    )

    client = sts_client.StsClient(
        base_cred,
        "ap-singapore"
    )

    req = sts_models.AssumeRoleRequest()

    req.from_json_string(json.dumps({
        "RoleArn": ROLE_ARN,
        "RoleSessionName": ROLE_SESSION_NAME,
        "DurationSeconds": 3600
    }))

    resp = client.AssumeRole(req)

    data = json.loads(resp.to_json_string())

    creds = data["Credentials"]

    log("STS", "Assume role success")

    return credential.Credential(
        creds["TmpSecretId"],
        creds["TmpSecretKey"],
        creds["Token"]
    )


# =========================
# EMAIL FUNCTION
# =========================
def send_email(subject, body):
    log("MAIL", "Preparing email")

    if not all([
        SMTP_HOST,
        SMTP_PORT,
        SMTP_USER,
        SMTP_PASS,
        EMAIL_FROM,
        EMAIL_TO
    ]):
        log("MAIL", "Missing SMTP config, skipping email")
        return

    recipients = [x.strip() for x in EMAIL_TO.split(",")]

    msg = MIMEText(body)

    msg["Subject"] = subject
    msg["From"] = EMAIL_FROM
    msg["To"] = ", ".join(recipients)

    try:
        log("MAIL", f"Connecting SMTP SSL {SMTP_HOST}:{SMTP_PORT}")

        context = ssl.create_default_context()

        server = smtplib.SMTP_SSL(
            SMTP_HOST,
            SMTP_PORT,
            timeout=20,
            context=context
        )

        server.set_debuglevel(1)

        log("MAIL", "Authenticating SMTP")
        server.login(SMTP_USER, SMTP_PASS)

        log("MAIL", "Sending email")
        server.sendmail(
            EMAIL_FROM,
            recipients,
            msg.as_string()
        )

        server.quit()

        log("MAIL", "Email sent successfully")

    except Exception as e:
        log("MAIL", f"Failed to send email: {str(e)}")


# =========================
# GET CERT INFO
# =========================
def get_cert_info(cert_id: str):
    log("API", f"Initializing Tencent client for cert_id={cert_id}")

    # Use AssumeRole temporary credential
    cred = assume_role()

    client = ssl_client.SslClient(
        cred,
        "ap-singapore"
    )

    req = models.DescribeCertificateDetailRequest()

    req.from_json_string(json.dumps({
        "CertificateId": cert_id
    }))

    log("API", "Calling DescribeCertificateDetail")

    resp = client.DescribeCertificateDetail(req)

    data = json.loads(resp.to_json_string())

    expire_str = data.get("CertEndTime")
    domain = data.get("Domain", "UNKNOWN")

    if not expire_str:
        raise Exception("CertEndTime_not_found")

    tz_utc8 = timezone(timedelta(hours=8))
    tz_wib = timezone(timedelta(hours=7))

    expiry_utc8 = datetime.strptime(
        expire_str,
        "%Y-%m-%d %H:%M:%S"
    ).replace(tzinfo=tz_utc8)

    expiry_wib = expiry_utc8.astimezone(tz_wib)

    return {
        "expiry_utc8": expiry_utc8,
        "expiry_wib": expiry_wib,
        "domain": domain
    }


# =========================
# MAIN
# =========================
def main():
    log("MAIN", f"Starting SSL expiry check for {len(CERT_IDS)} cert(s)")

    warnings = []
    errors = []

    for cert_id in CERT_IDS:
        try:
            info = get_cert_info(cert_id)

            expiry_utc8 = info["expiry_utc8"]
            expiry_wib = info["expiry_wib"]
            domain = info["domain"]

            expiry_utc = expiry_utc8.astimezone(timezone.utc)

            now_utc = datetime.utcnow().replace(
                tzinfo=timezone.utc
            )

            days_left = (expiry_utc - now_utc).days

            log("RESULT", f"cert_id={cert_id} domain={domain} days_left={days_left}")

            if days_left <= WARNING_DAYS:
                warnings.append({
                    "cert_id": cert_id,
                    "domain": domain,
                    "days_left": days_left,
                    "expiry_wib": expiry_wib,
                })

        except Exception as e:
            log("ERROR", f"cert_id={cert_id} error={str(e)}")
            errors.append({"cert_id": cert_id, "error": str(e)})

    if warnings:
        # Build a consolidated email body
        lines = [
            "Root Account : network_sec_prod (200045745575) - Tencent Cloud",
            "",
            f"The following {len(warnings)} certificate(s) are expiring soon:",
            "",
        ]

        for w in warnings:
            lines.append("-" * 50)
            lines.append(f"Domain         : {w['domain']}")
            lines.append(f"Certificate ID : {w['cert_id']}")
            lines.append(f"Days Left      : {w['days_left']}")
            lines.append(
                f"Expiry Date    : {w['expiry_wib'].strftime('%a, %d/%m/%Y %H:%M')} WIB"
            )

        lines.append("")
        lines.append("Action required.")

        # Domain-specific instructions
        domain_instructions = {
            "platform-jenkins.xlaxiata.id": (
                "  - This certificate uses FILE validation. Manual actions are needed.\n"
                "    Please refer to the runbook for the renewal guide:\n"
                "    https://gitrepo.xlaxiata.id/devops/platform/tencent-jenkins-setup/-/blob/master/runbook-renew-ssl-certificate.md?ref_type=heads"
            ),
            "gitrepo.xlaxiata.id": (
                "  - This certificate uses DNS validation.\n"
                "    Please ask the helpdesk to update the DNS record:\n"
                "    https://www.tencentcloud.com/document/product/1007/45895?has_map=1"
            ),
        }

        for w in warnings:
            domain = w["domain"]
            if domain in domain_instructions:
                lines.append("")
                lines.append(domain_instructions[domain])

        if errors:
            lines.append("")
            lines.append("The following certificate(s) encountered errors:")
            for e in errors:
                lines.append(f"  - {e['cert_id']}: {e['error']}")

        body = "\n".join(lines)

        # Subject uses the most urgent cert (fewest days left)
        most_urgent = min(warnings, key=lambda w: w["days_left"])

        suffix = (
            f" and {len(warnings) - 1} more"
            if len(warnings) > 1
            else ""
        )

        subject = (
            f"[{most_urgent['days_left']} Days Left] "
            f"SSL Expiry Warning - {most_urgent['domain']}{suffix}"
        )

        send_email(subject, body)

        sys.exit(1)

    elif errors:
        log("RESULT", "All certs errored, no warnings to send")
        sys.exit(2)

    else:
        log("RESULT", "status=OK")
        sys.exit(0)


if __name__ == "__main__":
    main()
