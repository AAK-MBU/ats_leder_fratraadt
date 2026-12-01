"""Sender besked om en registreret leder, der lader til at være fratrådt."""

import logging
from datetime import date
from html import escape

from ats_framework.helpers.email import send_email

logger = logging.getLogger(__name__)

SUBJECT = "Registreret leder lader til at være fratrådt: {navn}"


def _format_date(value: str | None) -> str:
    """ISO-dato som dd-mm-åååå, eller en forklaring hvis den mangler."""
    if not value:
        return "Ingen aktuel ansættelse fundet"
    return date.fromisoformat(value).strftime("%d-%m-%Y")


def _format_status(data: dict) -> str:
    """Statuskoden med statusteksten i parentes, hvis den findes."""
    code = data.get("statuskode") or "-"
    text = data.get("statustekst")
    return f"{code} ({text})" if text else code


def build_email(data: dict) -> tuple[str, str]:
    """Bygger emne og HTML-brødtekst for et kø-item.

    Args:
        data: Kø-itemets data med nøglerne ``lisid``, ``navn``, ``azident``, ``startdato``
            (ISO-dato eller None), ``statuskode`` og ``statustekst`` (begge
            eventuelt None).

    Returns:
        Emnelinjen og brødteksten.
    """
    rows = [
        ("LISID", data.get("lisid") or ""),
        ("Navn", data.get("navn") or ""),
        ("AZ-ident", data.get("azident") or ""),
        ("Startdato for aktuel ansættelse", _format_date(data.get("startdato"))),
        ("Statuskode", _format_status(data)),
    ]
    table = "".join(
        f"<tr><th align='left'>{escape(k)}</th><td>{escape(str(v))}</td></tr>"
        for k, v in rows
    )
    html = (
        "<p>Den registrerede leder lader til at være fratrådt. Den aktuelle "
        "ansættelse har ikke en aktiv statuskode.</p>"
        f"<table border='1' cellpadding='4' cellspacing='0'>{table}</table>"
    )
    return SUBJECT.format(navn=data.get("navn") or data.get("lisid") or ""), html


def handle_item(item_data: dict, item_reference: str) -> None:
    """Sender mail om lederen i kø-itemet.

    Args:
        item_data: Kø-itemets data (se ``build_email``).
        item_reference: Kø-itemets reference.
    """
    subject, html = build_email(item_data)
    send_email(subject, html)
    logger.info("Sent resignation notice for %s", item_reference)
