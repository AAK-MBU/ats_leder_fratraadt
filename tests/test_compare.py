"""Tests af sammenligningen mellem kildetabel og forløbstabel."""

from datetime import date, datetime
from decimal import Decimal

from ats_framework.processes.compare import (
    NO_CURRENT_EMPLOYMENT,
    EmploymentRow,
    LeaderRow,
    find_resigned,
    normalize_cpr,
    normalize_status,
)

ACTIVE = frozenset({"1", "3", "5"})


def emp(cpr, start, status, end=None):
    return EmploymentRow(cpr=cpr, startdato=start, slutdato=end, statuskode=status)


def test_normalize_cpr():
    assert normalize_cpr("010101-1234") == "0101011234"
    assert normalize_cpr(101011234) == "0101011234"
    assert normalize_cpr(" 0101011234 ") == "0101011234"
    assert normalize_cpr("123") == ""
    assert normalize_cpr(None) == ""


def test_normalize_status():
    assert normalize_status(1) == "1"
    assert normalize_status(1.0) == "1"
    assert normalize_status(Decimal("5")) == "5"
    assert normalize_status(" 3 ") == "3"
    assert normalize_status("S") == "S"


def test_active_leader_is_not_queued():
    leaders = [LeaderRow("0101011234", 10, "Anna")]
    employments = [emp("010101-1234", date(2020, 1, 1), 1)]
    assert find_resigned(leaders, employments, ACTIVE) == []


def test_inactive_status_is_queued():
    leaders = [LeaderRow("0101011234", 10, "Anna")]
    employments = [emp("0101011234", datetime(2026, 11, 1), "7")]  # noqa: DTZ001 (pyodbc giver naive datetimes)
    assert find_resigned(leaders, employments, ACTIVE) == [
        {
            "reference": "10_2026-11-01",
            "data": {
                "lisid": "10",
                "navn": "Anna",
                "azident": "",
                "startdato": "2026-11-01",
                "statuskode": "7",
                "statustekst": None,
            },
        }
    ]


def test_one_active_employment_among_several_is_enough():
    leaders = [LeaderRow("0101011234", 10, "Anna")]
    employments = [
        emp("0101011234", date(2026, 11, 1), 8),
        emp("0101011234", date(2015, 1, 1), 3),
    ]
    assert find_resigned(leaders, employments, ACTIVE) == []


def test_latest_current_row_is_reported():
    leaders = [LeaderRow("0101011234", 10, "Anna")]
    employments = [
        emp("0101011234", date(2026, 1, 1), 8),
        emp("0101011234", date(2026, 6, 1), 7),
    ]
    [item] = find_resigned(leaders, employments, ACTIVE)
    assert item["data"]["startdato"] == "2026-06-01"
    assert item["data"]["statuskode"] == "7"


def test_no_current_employment_is_queued():
    leaders = [LeaderRow("0101011234", 10, "Anna")]
    [item] = find_resigned(leaders, [], ACTIVE)
    assert item["reference"] == f"10_{NO_CURRENT_EMPLOYMENT}"
    assert item["data"]["startdato"] is None
    assert item["data"]["statuskode"] is None


def test_invalid_cpr_and_duplicates_are_skipped():
    leaders = [
        LeaderRow(None, 1, "Uden CPR"),
        LeaderRow("0101011234", 10, "Anna"),
        LeaderRow("010101-1234", 10, "Anna"),
    ]
    employments = [emp("0101011234", date(2026, 11, 1), 7)]
    assert len(find_resigned(leaders, employments, ACTIVE)) == 1


def test_float_lisid_is_written_as_integer():
    [item] = find_resigned([LeaderRow("0101011234", 512.0, "Anna")], [], ACTIVE)
    assert item["reference"] == f"512_{NO_CURRENT_EMPLOYMENT}"
    assert item["data"]["lisid"] == "512"


def test_status_text_is_included():
    row = EmploymentRow("0101011234", date(2026, 11, 1), None, 7, " Fratrådt ")
    [item] = find_resigned([LeaderRow("0101011234", 10, "Anna")], [row], ACTIVE)
    assert item["data"]["statustekst"] == "Fratrådt"
