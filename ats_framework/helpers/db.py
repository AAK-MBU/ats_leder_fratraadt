"""Læsning af kildetabellen og forløbstabellen via pyodbc.

De to tabeller ligger på hver sin SQL Server, så de læses hver for sig, og
sammenligningen sker i Python (``ats_framework.processes.compare``).
Forbindelserne åbnes skrivebeskyttet i den forstand, at der kun køres SELECT
og aldrig committes.
"""

import logging
from collections.abc import Iterable
from datetime import date

from ats_framework.helpers.settings import EmploymentSettings, SourceSettings
from ats_framework.processes.compare import EmploymentRow, LeaderRow, normalize_cpr

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT = 30  # sekunder
# SQL Server tillader højst 2100 parametre pr. kald; to bruges til datoen.
CPR_CHUNK_SIZE = 1000


def _fetch_many(
    connection_string: str, queries: Iterable[tuple[str, tuple]]
) -> list[tuple]:
    """Kører en række SELECT-sætninger over én forbindelse.

    pyodbc importeres først her, så resten af pakken kan importeres og testes
    uden en ODBC-driver.

    Args:
        connection_string: ODBC-forbindelsesstrengen.
        queries: Par af SQL og parametre.

    Returns:
        Alle rækker fra alle sætningerne.
    """
    import pyodbc  # noqa: PLC0415

    rows: list[tuple] = []
    with pyodbc.connect(connection_string, timeout=CONNECT_TIMEOUT) as conn:
        cursor = conn.cursor()
        for sql, params in queries:
            cursor.execute(sql, params)
            rows.extend(tuple(row) for row in cursor.fetchall())
    return rows


def _fetch(connection_string: str, sql: str, params: tuple = ()) -> list[tuple]:
    """Kører én SELECT og returnerer alle rækker."""
    return _fetch_many(connection_string, [(sql, params)])


def format_cpr(cpr: str, with_hyphen: bool) -> str:
    """Formaterer et normaliseret CPR, som forløbstabellen gemmer det.

    Args:
        cpr: 10 cifre.
        with_hyphen: Om formatet er ``ddmmyy-xxxx``.

    Returns:
        CPR-nummeret i forløbstabellens format.
    """
    return f"{cpr[:6]}-{cpr[6:]}" if with_hyphen else cpr


def build_leaders_query(settings: SourceSettings) -> tuple[str, tuple]:
    """Bygger SELECT-sætningen for de registrerede ledere.

    Ledere, hvis LISID står i filtertabellen med en værdi i
    ``filter_exclude_values``, sorteres fra. Filtertabellen ligger i samme
    database som kildetabellen, så det sker i SQL. ``NOT EXISTS`` bruges i
    stedet for en JOIN, så en leder ikke bliver til flere rækker, hvis LISID
    står flere gange i filtertabellen.

    Args:
        settings: Kildetabellens opsætning.

    Returns:
        SQL og parametre.
    """
    s = settings
    placeholders = ", ".join("?" * len(s.filter_exclude_values))
    sql = (
        f"SELECT s.{s.cpr_column}, s.{s.lisid_column}, s.{s.name_column}, "
        f"s.{s.azident_column} "
        f"FROM {s.table} AS s "
        f"WHERE NOT EXISTS (SELECT 1 FROM {s.filter_table} AS f "
        f"WHERE f.{s.filter_lisid_column} = s.{s.lisid_column} "
        f"AND f.{s.filter_column} IN ({placeholders}))"
    )
    return sql, s.filter_exclude_values


def fetch_leaders(settings: SourceSettings) -> list[LeaderRow]:
    """Henter de registrerede ledere fra kildetabellen.

    Ledere, filtertabellen sorterer fra (se ``build_leaders_query``), hentes
    ikke.

    Args:
        settings: Kildetabellens opsætning.

    Returns:
        Én række pr. linje i kildetabellen med CPR, LISID, navn og AZ-ident.
    """
    sql, params = build_leaders_query(settings)
    rows = [
        LeaderRow(cpr=cpr, lisid=lisid, navn=navn, azident=azident)
        for cpr, lisid, navn, azident in _fetch(settings.connection_string, sql, params)
    ]
    logger.info(
        "Fetched %d registered leaders from %s (excluding %s in %s from %s)",
        len(rows),
        settings.table,
        settings.filter_column,
        list(settings.filter_exclude_values),
        settings.filter_table,
    )
    return rows


def build_employment_queries(
    settings: EmploymentSettings, today: date, cprs: list[str]
) -> list[tuple[str, tuple]]:
    """Bygger SELECT-sætningerne for forløbslinjerne, delt i bidder af CPR.

    Args:
        settings: Forløbstabellens opsætning.
        today: Datoen der sammenlignes med.
        cprs: Normaliserede CPR-numre (10 cifre), sorteret og uden dubletter.

    Er ``status_table`` sat, hentes statusteksten med ``OUTER APPLY (SELECT
    TOP 1 ...)``, så en linje hverken forsvinder, når koden mangler i
    statustabellen, eller dubleres, når koden står der flere gange. Ellers
    hentes ``NULL`` som tekst.

    Returns:
        Par af SQL og parametre, én pr. bid på højst ``CPR_CHUNK_SIZE`` CPR.
    """
    s = settings
    if s.status_table:
        text_select = "st.txt"
        text_join = (
            f"OUTER APPLY (SELECT TOP 1 t.{s.status_table_text_column} AS txt "
            f"FROM {s.status_table} AS t "
            f"WHERE t.{s.status_table_code_column} = e.{s.status_column}) AS st "
        )
    else:
        text_select = "NULL"
        text_join = ""
    queries = []
    for i in range(0, len(cprs), CPR_CHUNK_SIZE):
        chunk = [format_cpr(c, s.cpr_with_hyphen) for c in cprs[i : i + CPR_CHUNK_SIZE]]
        placeholders = ", ".join("?" * len(chunk))
        sql = (
            f"SELECT e.{s.cpr_column}, e.{s.start_column}, e.{s.end_column}, "
            f"e.{s.status_column}, {text_select} "
            f"FROM {s.table} AS e "
            f"{text_join}"
            f"WHERE e.{s.start_column} <= ? "
            f"AND (e.{s.end_column} IS NULL OR e.{s.end_column} >= ?) "
            f"AND e.{s.cpr_column} IN ({placeholders})"
        )
        queries.append((sql, (today, today, *chunk)))
    return queries


def fetch_current_employments(
    settings: EmploymentSettings, today: date, leaders: list[LeaderRow]
) -> list[EmploymentRow]:
    """Henter ledernes forløbslinjer, der er aktuelle på datoen.

    En linje er aktuel, når startdatoen ligger på eller før ``today``, og
    slutdatoen er tom eller ligger på eller efter ``today``. Kun linjer for
    ledernes CPR-numre hentes.

    Args:
        settings: Forløbstabellens opsætning.
        today: Datoen der sammenlignes med.
        leaders: De registrerede ledere fra kildetabellen.

    Returns:
        De aktuelle forløbslinjer med CPR, startdato, slutdato, statuskode og
        statustekst.
    """
    cprs = sorted({c for c in (normalize_cpr(r.cpr) for r in leaders) if c})
    if not cprs:
        return []
    queries = build_employment_queries(settings, today, cprs)
    rows = [
        EmploymentRow(
            cpr=cpr, startdato=start, slutdato=end, statuskode=status, statustekst=text
        )
        for cpr, start, end, status, text in _fetch_many(
            settings.connection_string, queries
        )
    ]
    logger.info(
        "Fetched %d current employment rows for %d CPR from %s in %d queries (date %s)",
        len(rows),
        len(cprs),
        settings.table,
        len(queries),
        today,
    )
    return rows
