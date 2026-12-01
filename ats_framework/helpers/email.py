"""SMTP-afsendelse af beskeder om fratrådte ledere.

Modtagerne angives i miljøvariablen ``NOTIFY_EMAIL``. Afsender og SMTP-server
læses fra ``MAIL_SENDER``, ``SMTP_SERVER`` og ``SMTP_PORT``; er de tomme,
bruges konstanterne ``e-mail_noreply``, ``smtp_adm_server`` og ``smtp_port`` i
rpa.Constants.

Ved lokal udvikling (``LOCAL_DEVELOPMENT=true``) omdirigeres alle mails til
``TestEmail``, og brødteksten indledes med de modtagere, mailen ville være
gået til i drift.
"""

import logging
import os
import smtplib
from email.message import EmailMessage

from ats_framework.helpers.settings import notify_recipients

logger = logging.getLogger(__name__)

SENDER_CONSTANT = "e-mail_noreply"
SMTP_SERVER_CONSTANT = "smtp_adm_server"
SMTP_PORT_CONSTANT = "smtp_port"


def _test_mode() -> bool:
    """True hvis processen kører lokalt (``LOCAL_DEVELOPMENT=true``)."""
    return os.getenv("LOCAL_DEVELOPMENT", "").lower() == "true"


def _setting(env_name: str, constant_name: str) -> str:
    """Værdien fra miljøet, ellers konstanten i rpa.Constants."""
    value = os.getenv(env_name, "").strip()
    if value:
        return value
    from mbu_rpa_core.database.connection import RPAConnection  # noqa: PLC0415

    with RPAConnection(db_env="PROD", commit=False) as conn:
        return conn.get_constant(constant_name)["value"]


def send_email(subject: str, html_body: str) -> list[str]:
    """Sender én HTML-mail til modtagerne i ``NOTIFY_EMAIL``.

    Args:
        subject: Emnelinjen.
        html_body: Brødteksten som HTML.

    Returns:
        De adresser, mailen faktisk blev sendt til.

    Raises:
        ValueError: Hvis ``NOTIFY_EMAIL`` ikke er sat, eller hvis processen
            kører lokalt uden ``TestEmail``.
    """
    recipients = notify_recipients()

    if _test_mode():
        test_email = os.getenv("TestEmail")  # noqa: SIM112
        if not test_email:
            raise ValueError("Set env var TestEmail to send emails locally")
        html_body = f"<p>Modtagere i prod: {', '.join(recipients)}</p>" + html_body
        recipients = [test_email]

    msg = EmailMessage()
    msg["To"] = ", ".join(recipients)
    msg["From"] = _setting("MAIL_SENDER", SENDER_CONSTANT)
    msg["Subject"] = subject
    msg.set_content("Din mailklient understøtter ikke HTML.")
    msg.add_alternative(html_body, subtype="html")

    smtp_server = _setting("SMTP_SERVER", SMTP_SERVER_CONSTANT)
    smtp_port = int(_setting("SMTP_PORT", SMTP_PORT_CONSTANT))
    with smtplib.SMTP(smtp_server, smtp_port) as smtp:
        smtp.starttls()
        smtp.send_message(msg)

    logger.info("Sent %r to %s", subject, recipients)
    return recipients
