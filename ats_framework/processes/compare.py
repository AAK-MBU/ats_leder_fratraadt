"""Sammenligning af registrerede ledere med deres aktuelle ansættelse.

En leder regnes som ansat, hvis mindst én af personens aktuelle forløbslinjer
har en statuskode blandt de aktive koder. Ellers bygges et kø-item, der fører
til besked om, at lederen lader til at være fratrådt. Det gælder også ledere
uden nogen aktuel forløbslinje.
"""

import logging
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

logger = logging.getLogger(__name__)

CPR_LENGTH = 10
NO_CURRENT_EMPLOYMENT = "ingen-aktuel-ansaettelse"


@dataclass(frozen=True)
class LeaderRow:
    """En linje i kildetabellen."""

    cpr: Any
    lisid: Any
    navn: Any
    azident: Any = None


@dataclass(frozen=True)
class EmploymentRow:
    """En aktuel linje i forløbstabellen."""

    cpr: Any
    startdato: Any
    slutdato: Any
    statuskode: Any
    statustekst: Any = None


def normalize_cpr(value: Any) -> str:
    """Omsætter et CPR-nummer til 10 cifre uden bindestreg.

    Et CPR gemt som tal har mistet sit foranstillede nul; det lægges på igen.

    Args:
        value: CPR som tekst eller tal, fx ``"010101-1234"`` eller ``101011234``.

    Returns:
        De 10 cifre, eller en tom streng hvis værdien ikke er et CPR-nummer.
    """
    if value is None:
        return ""
    digits = re.sub(r"\D", "", str(value).strip())
    if len(digits) == CPR_LENGTH - 1:
        digits = "0" + digits
    return digits if len(digits) == CPR_LENGTH else ""


def to_text(value: Any) -> str:
    """Omsætter en værdi fra databasen til tekst, så ``1``, ``1.0`` og ``" 1"`` er ens.

    Bruges til statuskoder og LISID, som kan komme som tal, float/decimal
    eller tekst afhængigt af kolonnetypen.
    """
    if isinstance(value, float | Decimal) and value == int(value):
        value = int(value)
    return "" if value is None else str(value).strip()


normalize_status = to_text


def to_date(value: Any) -> date | None:
    """Omsætter en dato fra databasen til ``date``.

    Args:
        value: ``date``, ``datetime`` eller en ISO-datostreng.

    Returns:
        Datoen, eller None hvis værdien er tom eller ikke kan fortolkes.
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip()[:10])
    except ValueError:
        return None


def _latest(rows: list[EmploymentRow]) -> EmploymentRow:
    """Den forløbslinje med den seneste startdato."""
    return max(rows, key=lambda r: to_date(r.startdato) or date.min)


def build_item(leader: LeaderRow, current: EmploymentRow | None) -> dict:
    """Bygger kø-itemet for en leder, der lader til at være fratrådt.

    Referencen er ``<LISID>_<startdato>``, så den samme fratrædelse kun meldes
    én gang, mens en ny aktuel linje (fx efter genansættelse og ny fratrædelse)
    meldes igen. CPR lægges ikke på køen.

    Args:
        leader: Lederens linje i kildetabellen.
        current: Den aktuelle forløbslinje, der vises i beskeden, eller None
            hvis lederen ikke har nogen.

    Returns:
        ``{"reference": ..., "data": {...}}`` til ATS-køen.
    """
    start = to_date(current.startdato) if current else None
    lisid = to_text(leader.lisid)
    return {
        "reference": f"{lisid}_{start.isoformat() if start else NO_CURRENT_EMPLOYMENT}",
        "data": {
            "lisid": lisid,
            "navn": str(leader.navn).strip() if leader.navn is not None else "",
            "azident": str(leader.azident) if leader.azident is not None else "",
            "startdato": start.isoformat() if start else None,
            "statuskode": normalize_status(current.statuskode) if current else None,
            "statustekst": (to_text(current.statustekst) or None) if current else None,
        },
    }


def find_resigned(
    leaders: list[LeaderRow],
    employments: list[EmploymentRow],
    active_status_codes: frozenset[str],
) -> list[dict]:
    """Finder de registrerede ledere, der ikke har en aktiv aktuel ansættelse.

    Args:
        leaders: Linjerne i kildetabellen.
        employments: De aktuelle linjer i forløbstabellen.
        active_status_codes: Statuskoder, der betyder at personen er ansat.

    Returns:
        Ét kø-item pr. leder uden en aktuel linje med aktiv statuskode, uden
        dubletter på reference.
    """
    by_cpr: dict[str, list[EmploymentRow]] = defaultdict(list)
    for row in employments:
        cpr = normalize_cpr(row.cpr)
        if cpr:
            by_cpr[cpr].append(row)

    items: dict[str, dict] = {}
    skipped = 0
    for leader in leaders:
        cpr = normalize_cpr(leader.cpr)
        if not cpr:
            skipped += 1
            continue
        rows = by_cpr.get(cpr, [])
        if any(normalize_status(r.statuskode) in active_status_codes for r in rows):
            continue
        item = build_item(leader, _latest(rows) if rows else None)
        items.setdefault(item["reference"], item)

    if skipped:
        logger.warning("Skipped %d source rows without a valid CPR", skipped)
    logger.info(
        "%d of %d registered leaders appear to have resigned", len(items), len(leaders)
    )
    return list(items.values())
