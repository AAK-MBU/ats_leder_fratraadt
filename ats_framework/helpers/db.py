"""Læsning af kildetabellen og forløbstabellen via pyodbc.

De to tabeller ligger på hver sin SQL Server, så de læses hver for sig, og
sammenligningen sker i Python (``ats_framework.processes.compare``).
Forbindelserne åbnes skrivebeskyttet i den forstand, at der kun køres SELECT
og aldrig committes.
"""

import logging
from datetime import date

from ats_framework.helpers.settings import EmploymentSettings, SourceSettings
from ats_framework.processes.compare import EmploymentRow, LeaderRow

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT = 30  # sekunder


def _fetch(connection_string: str, sql: str, params: tuple = ()) -> list[tuple]:
    """Kører en SELECT og returnerer alle rækker.

    pyodbc importeres først her, så resten af pakken kan importeres og testes
    uden en ODBC-driver.
    """
    import pyodbc  # noqa: PLC0415

    with pyodbc.connect(connection_string, timeout=CONNECT_TIMEOUT) as conn:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        return [tuple(row) for row in cursor.fetchall()]


def fetch_leaders(settings: SourceSettings) -> list[LeaderRow]:
    """Henter alle registrerede ledere fra kildetabellen.

    Args:
        settings: Kildetabellens opsætning.

    Returns:
        Én række pr. linje i kildetabellen med CPR, LISID og navn.
    """
    s = settings
    sql = f"SELECT {s.cpr_column}, {s.lisid_column}, {s.name_column} FROM {s.table}"
    rows = [
        LeaderRow(cpr=cpr, lisid=lisid, navn=navn)
        for cpr, lisid, navn in _fetch(s.connection_string, sql)
    ]
    logger.info("Fetched %d registered leaders from %s", len(rows), s.table)
    return rows


def fetch_current_employments(
    settings: EmploymentSettings, today: date
) -> list[EmploymentRow]:
    """Henter de forløbslinjer, der er aktuelle på datoen.

    En linje er aktuel, når startdatoen ligger på eller før ``today``, og
    slutdatoen er tom eller ligger på eller efter ``today``.

    Args:
        settings: Forløbstabellens opsætning.
        today: Datoen der sammenlignes med.

    Returns:
        De aktuelle forløbslinjer med CPR, startdato, slutdato og statuskode.
    """
    s = settings
    sql = (
        f"SELECT {s.cpr_column}, {s.start_column}, {s.end_column}, {s.status_column} "
        f"FROM {s.table} "
        f"WHERE {s.start_column} <= ? "
        f"AND ({s.end_column} IS NULL OR {s.end_column} >= ?)"
    )
    rows = [
        EmploymentRow(cpr=cpr, startdato=start, slutdato=end, statuskode=status)
        for cpr, start, end, status in _fetch(s.connection_string, sql, (today, today))
    ]
    logger.info(
        "Fetched %d current employment rows from %s (date %s)",
        len(rows),
        s.table,
        today,
    )
    return rows
