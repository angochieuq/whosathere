import smtplib
from email.message import EmailMessage

import keyring

from whosathere.config import EmailConfig
from whosathere.notify.base import Alert

SERVICE = "whosathere"
PASSWORD_USER = "email_password"

SMTP_PRESETS = {
    "gmail.com": ("smtp.gmail.com", 587, True),
    "googlemail.com": ("smtp.gmail.com", 587, True),
    "outlook.com": ("smtp-mail.outlook.com", 587, True),
    "hotmail.com": ("smtp-mail.outlook.com", 587, True),
    "live.com": ("smtp-mail.outlook.com", 587, True),
    "office365.com": ("smtp.office365.com", 587, True),
    "yahoo.com": ("smtp.mail.yahoo.com", 587, True),
    "icloud.com": ("smtp.mail.me.com", 587, True),
    "me.com": ("smtp.mail.me.com", 587, True),
    "zoho.com": ("smtp.zoho.com", 587, True),
    "fastmail.com": ("smtp.fastmail.com", 587, True),
}


def smtp_preset_for(email: str) -> tuple[str, int, bool] | None:
    """Return (smtp_host, smtp_port, use_tls) inferred from the address domain, or None if unknown."""
    if "@" not in email:
        return None
    domain = email.rsplit("@", 1)[1].strip().lower()
    return SMTP_PRESETS.get(domain)


def get_email_password() -> str | None:
    return keyring.get_password(SERVICE, PASSWORD_USER)


def set_email_password(password: str) -> None:
    keyring.set_password(SERVICE, PASSWORD_USER, password)


class EmailNotifier:
    name = "email"

    def __init__(self, cfg: EmailConfig, password: str | None):
        self._cfg = cfg
        self._password = password

    def send(self, alert: Alert) -> None:
        cfg = self._cfg
        try:
            msg = EmailMessage()
            msg["Subject"] = alert.title
            msg["From"] = cfg.username
            msg["To"] = cfg.to
            msg.set_content(alert.body)
            if alert.photo_jpeg:
                msg.add_attachment(
                    alert.photo_jpeg,
                    maintype="image",
                    subtype="jpeg",
                    filename="evidence.jpg",
                )

            with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=20) as smtp:
                if cfg.use_tls:
                    smtp.starttls()
                if cfg.username and self._password:
                    smtp.login(cfg.username, self._password)
                smtp.send_message(msg)
        except Exception as e:
            text = str(e)
            if self._password:
                text = text.replace(self._password, "***")
            raise RuntimeError(text) from None
