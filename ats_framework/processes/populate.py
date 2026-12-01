"""Bygger køens items: registrerede ledere uden aktiv aktuel ansættelse."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from ats_framework.helpers import db, settings
from ats_framework.processes.compare import find_resigned

TIMEZONE = ZoneInfo("Europe/Copenhagen")


def today() -> date:
    """Dagens dato i dansk tid."""
    return datetime.now(TIMEZONE).date()


def collect_items() -> list[dict]:
    """Læser begge tabeller og returnerer et kø-item pr. fratrådt leder.

    Returns:
        Kø-items som ``{"reference": ..., "data": ...}``.

    Raises:
        ValueError: Hvis opsætningen i miljøet mangler eller er ugyldig.
    """
    source = settings.load_source_settings()
    employment = settings.load_employment_settings()
    # Fejl i modtageropsætningen skal vise sig allerede ved kø-fyldningen.
    settings.notify_recipients()

    leaders = db.fetch_leaders(source)
    employments = db.fetch_current_employments(employment, today(), leaders)
    return find_resigned(leaders, employments, employment.active_status_codes)
