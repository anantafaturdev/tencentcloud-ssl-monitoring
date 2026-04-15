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
from tencentcloud.ssl.v20191205 import ssl_client, models


# =========================
# CONFIG
# =========================
TENCENT_SECRET_ID = get_config("TENCENT_SECRET_ID")
TENCENT_SECRET_KEY = get_config("TENCENT_SECRET_KEY")

CERT_ID = get_config("CERT_ID", "WsMapnEG")
WARNING_DAYS = int(get_config("WARNING_DAYS", 90))

SMTP_HOST = get_config("SMTP_HOST")
SMTP_PORT = int(get_config("SMTP_PORT", 587))
SMTP_USER = get_config("SMTP_USER")
SMTP_PASS = get_config("SMTP_PASS")
EMAIL_FROM = get_config("EMAIL_FROM")
EMAIL_TO = get_config("EMAIL_TO")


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
# EMAIL FUNCTION
# =========================
def send_email(subject, body):
    log("MAIL", "Preparing email")

    if not all([SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, EMAIL_FROM, EMAIL_TO]):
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

        server.login(SMTP_USER, SMTP_PASS)
        server.sendmail(EMAIL_FROM, recipients, msg.as_string())
        server.quit()

        log("MAIL", "Email sent successfully")

    except Exception as e:
        log("MAIL", f"Failed to send email: {str(e)}")


# =========================
# GET CERT INFO
# =========================
def get_cert_info(cert_id: str):
    log("API", f"Initializing Tencent client for cert_id={cert_id}")

    cred = credential.Credential(
        TENCENT_SECRET_ID,
        TENCENT_SECRET_KEY
    )

    client = ssl_client.SslClient(cred, "ap-singapore")

    req = models.DescribeCertificateDetailRequest()
    req.from_json_string(json.dumps({
        "CertificateId": cert_id
    }))

    log("API", "Calling DescribeCertificateDetail...")
    resp = client.DescribeCertificateDetail(req)

    data = json.loads(resp.to_json_string())

    expire_str = data.get("CertEndTime")
    domain = data.get("Domain", "UNKNOWN")

    if not expire_str:
        raise Exception("CertEndTime_not_found")

    tz_utc8 = timezone(timedelta(hours=8))
    tz_wib = timezone(timedelta(hours=7))

    expiry_utc8 = datetime.strptime(
        expire_str, "%Y-%m-%d %H:%M:%S"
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
    log("MAIN", "Starting SSL expiry check")

    try:
        info = get_cert_info(CERT_ID)

        expiry_utc8 = info["expiry_utc8"]
        expiry_wib = info["expiry_wib"]
        domain = info["domain"]

        expiry_utc = expiry_utc8.astimezone(timezone.utc)
        now_utc = datetime.utcnow().replace(tzinfo=timezone.utc)

        days_left = (expiry_utc - now_utc).days

        log("RESULT", f"days_left={days_left}")

        if days_left <= WARNING_DAYS:
            subject = f"[{days_left} Days Left] SSL Expiry Warning - {domain}"

            body = f"""
Domain : {domain}
Certificate ID : {CERT_ID}
Days Left : {days_left}
Expiry Date : {expiry_wib.strftime('%a, %d/%m/%Y %H:%M')} WIB

Action required.
"""

            send_email(subject, body)
            sys.exit(1)
        else:
            log("RESULT", "status=OK")
            sys.exit(0)

    except Exception as e:
        log("ERROR", str(e))
        sys.exit(2)


if __name__ == "__main__":
    main()
