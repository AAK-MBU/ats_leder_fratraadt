"""Tests af opsætningen fra miljøet."""

import pytest

from ats_framework.helpers import settings
from ats_framework.helpers.settings import quote_identifier


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Ledere", "[Ledere]"),
        ("dbo.Ledere", "[dbo].[Ledere]"),
        ("[DB].[dbo].[Forløb tabel]", "[DB].[dbo].[Forløb tabel]"),
        ("DB.dbo.[Forløb]", "[DB].[dbo].[Forløb]"),
    ],
)
def test_quote_identifier(value, expected):
    assert quote_identifier(value) == expected


@pytest.mark.parametrize(
    "value",
    ["", "dbo.", "dbo..x", "x; DROP TABLE y", "a.b.c.d.e", "x--", "[a]]"],
)
def test_quote_identifier_rejects(value):
    with pytest.raises(ValueError):
        quote_identifier(value)


def test_column_must_be_single_part():
    with pytest.raises(ValueError):
        quote_identifier("dbo.CPR", max_parts=1)


def test_employment_settings(monkeypatch):
    monkeypatch.setenv("EMPLOYMENT_DB_CONNECTION_STRING", "Driver=x")
    monkeypatch.setenv("EMPLOYMENT_TABLE", "dbo.Forloeb")
    monkeypatch.setenv("EMPLOYMENT_STATUS_COLUMN", "")
    monkeypatch.delenv("ACTIVE_STATUS_CODES", raising=False)
    s = settings.load_employment_settings()
    assert s.table == "[dbo].[Forloeb]"
    assert s.status_column == "[Statuskode]"
    assert s.active_status_codes == frozenset({"1", "3", "5"})


def test_missing_required(monkeypatch):
    monkeypatch.delenv("SOURCE_DB_CONNECTION_STRING", raising=False)
    with pytest.raises(ValueError, match="SOURCE_DB_CONNECTION_STRING"):
        settings.load_source_settings()


def test_notify_recipients(monkeypatch):
    monkeypatch.setenv("NOTIFY_EMAIL", "a@x.dk; b@x.dk")
    assert settings.notify_recipients() == ["a@x.dk", "b@x.dk"]
    monkeypatch.setenv("NOTIFY_EMAIL", "")
    with pytest.raises(ValueError):
        settings.notify_recipients()


def test_source_settings_filter(monkeypatch):
    monkeypatch.setenv("SOURCE_DB_CONNECTION_STRING", "Driver=x")
    monkeypatch.setenv("SOURCE_TABLE", "dbo.Ledere")
    monkeypatch.setenv("SOURCE_FILTER_TABLE", "dbo.Ejer")
    monkeypatch.delenv("SOURCE_FILTER_COLUMN", raising=False)
    monkeypatch.delenv("SOURCE_FILTER_EXCLUDE_VALUES", raising=False)
    s = settings.load_source_settings()
    assert s.filter_table == "[dbo].[Ejer]"
    assert s.filter_column == "[EJERTYPE]"
    assert s.filter_exclude_values == ("2",)


def test_source_settings_requires_filter_table(monkeypatch):
    monkeypatch.setenv("SOURCE_DB_CONNECTION_STRING", "Driver=x")
    monkeypatch.setenv("SOURCE_TABLE", "dbo.Ledere")
    monkeypatch.delenv("SOURCE_FILTER_TABLE", raising=False)
    with pytest.raises(ValueError, match="SOURCE_FILTER_TABLE"):
        settings.load_source_settings()
