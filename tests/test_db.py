"""Tests af forespørgslerne mod forløbstabellen."""

from datetime import date

from ats_framework.helpers import db
from ats_framework.helpers.settings import EmploymentSettings
from ats_framework.processes.compare import LeaderRow

TODAY = date(2026, 12, 1)


def settings(with_hyphen=False):
    return EmploymentSettings(
        connection_string="x",
        table="[dbo].[Forloeb]",
        cpr_column="[CPR]",
        start_column="[Startdato]",
        end_column="[Slutdato]",
        status_column="[Statuskode]",
        active_status_codes=frozenset({"1", "3", "5"}),
        cpr_with_hyphen=with_hyphen,
    )


def test_queries_are_chunked(monkeypatch):
    monkeypatch.setattr(db, "CPR_CHUNK_SIZE", 2)
    cprs = ["0101011111", "0101012222", "0101013333"]
    queries = db.build_employment_queries(settings(), TODAY, cprs)
    assert len(queries) == 2
    sql, params = queries[0]
    assert sql.endswith("AND [CPR] IN (?, ?)")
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
        return [("0101011234", TODAY, None, 1)]

    monkeypatch.setattr(db, "_fetch_many", fake)
    leaders = [
        LeaderRow("010101-1234", 1, "A"),
        LeaderRow("0101011234", 2, "A"),
        LeaderRow(None, 3, "Uden CPR"),
    ]
    rows = db.fetch_current_employments(settings(), TODAY, leaders)
    assert len(rows) == 1
    [(_, params)] = seen
    assert params == (TODAY, TODAY, "0101011234")


def test_no_leaders_no_query(monkeypatch):
    monkeypatch.setattr(
        db, "_fetch_many", lambda *_: (_ for _ in ()).throw(AssertionError)
    )
    assert db.fetch_current_employments(settings(), TODAY, []) == []
