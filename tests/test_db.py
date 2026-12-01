"""Tests af forespørgslerne mod forløbstabellen."""

from datetime import date

from ats_framework.helpers import db
from ats_framework.helpers.settings import EmploymentSettings, SourceSettings
from ats_framework.processes.compare import LeaderRow

TODAY = date(2026, 12, 1)


def settings(with_hyphen=False, status_table=""):
    return EmploymentSettings(
        connection_string="x",
        table="[dbo].[Forloeb]",
        cpr_column="[CPR]",
        start_column="[Startdato]",
        end_column="[Slutdato]",
        status_column="[Statuskode]",
        active_status_codes=frozenset({"1", "3", "5"}),
        cpr_with_hyphen=with_hyphen,
        status_table=status_table,
    )


def test_queries_are_chunked(monkeypatch):
    monkeypatch.setattr(db, "CPR_CHUNK_SIZE", 2)
    cprs = ["0101011111", "0101012222", "0101013333"]
    queries = db.build_employment_queries(settings(), TODAY, cprs)
    assert len(queries) == 2
    sql, params = queries[0]
    assert sql.endswith("AND e.[CPR] IN (?, ?)")
    assert "OUTER APPLY" not in sql
    assert params == (TODAY, TODAY, "0101011111", "0101012222")
    assert queries[1][1] == (TODAY, TODAY, "0101013333")


def test_hyphen_format():
    [(_, params)] = db.build_employment_queries(
        settings(with_hyphen=True), TODAY, ["0101011234"]
    )
    assert params[2:] == ("010101-1234",)


def test_fetch_uses_distinct_valid_leader_cprs(monkeypatch):
    seen = []

    def fake(_cs, queries):
        seen.extend(queries)
        return [("0101011234", TODAY, None, 1, "Ansat")]

    monkeypatch.setattr(db, "_fetch_many", fake)
    leaders = [
        LeaderRow("010101-1234", 1, "A"),
        LeaderRow("0101011234", 2, "A"),
        LeaderRow(None, 3, "Uden CPR"),
    ]
    rows = db.fetch_current_employments(settings(), TODAY, leaders)
    assert len(rows) == 1
    assert rows[0].statustekst == "Ansat"
    [(_, params)] = seen
    assert params == (TODAY, TODAY, "0101011234")


def test_no_leaders_no_query(monkeypatch):
    monkeypatch.setattr(
        db, "_fetch_many", lambda *_: (_ for _ in ()).throw(AssertionError)
    )
    assert db.fetch_current_employments(settings(), TODAY, []) == []


def source_settings(exclude=("2",)):
    return SourceSettings(
        connection_string="x",
        table="[dbo].[Ledere]",
        cpr_column="[CPR]",
        lisid_column="[LISID]",
        name_column="[NAVN]",
        azident_column="[IDENT]",
        filter_table="[dbo].[Ejer]",
        filter_lisid_column="[LISID]",
        filter_column="[EJERTYPE]",
        filter_exclude_values=exclude,
    )


def test_leaders_query_excludes_owner_type():
    sql, params = db.build_leaders_query(source_settings())
    assert sql == (
        "SELECT s.[CPR], s.[LISID], s.[NAVN], s.[IDENT] FROM [dbo].[Ledere] AS s "
        "WHERE NOT EXISTS (SELECT 1 FROM [dbo].[Ejer] AS f "
        "WHERE f.[LISID] = s.[LISID] AND f.[EJERTYPE] IN (?))"
    )
    assert params == ("2",)


def test_leaders_query_several_exclude_values():
    sql, params = db.build_leaders_query(source_settings(("2", "4")))
    assert sql.endswith("IN (?, ?))")
    assert params == ("2", "4")


def test_fetch_leaders(monkeypatch):
    monkeypatch.setattr(
        db, "_fetch", lambda _cs, _sql, _params: [("0101011234", 10, "Anna", "az1")]
    )
    [row] = db.fetch_leaders(source_settings())
    assert row == LeaderRow("0101011234", 10, "Anna", "az1")


def test_status_text_is_joined():
    [(sql, _)] = db.build_employment_queries(
        settings(status_table="[dbo].[Status]"), TODAY, ["0101011234"]
    )
    assert sql == (
        "SELECT e.[CPR], e.[Startdato], e.[Slutdato], e.[Statuskode], st.txt "
        "FROM [dbo].[Forloeb] AS e "
        "OUTER APPLY (SELECT TOP 1 t.[Statustekst] AS txt FROM [dbo].[Status] AS t "
        "WHERE t.[Statuskode] = e.[Statuskode]) AS st "
        "WHERE e.[Startdato] <= ? AND (e.[Slutdato] IS NULL OR e.[Slutdato] >= ?) "
        "AND e.[CPR] IN (?)"
    )
