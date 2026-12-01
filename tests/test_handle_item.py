"""Tests af beskeden om en fratrådt leder."""

from ats_framework.processes import handle_item


def test_build_email():
    subject, html = handle_item.build_email(
        {
            "lisid": "10",
            "navn": "Anna <A>",
            "startdato": "2026-11-01",
            "statuskode": "7",
        }
    )
    assert subject == "Registreret leder lader til at være fratrådt: Anna <A>"
    assert "lader til at være fratrådt" in html
    assert "<td>10</td>" in html
    assert "Anna &lt;A&gt;" in html
    assert "01-11-2026" in html


def test_build_email_without_current_employment():
    _, html = handle_item.build_email(
        {"lisid": "10", "navn": "Anna", "startdato": None, "statuskode": None}
    )
    assert "Ingen aktuel ansættelse fundet" in html


def test_handle_item_sends(monkeypatch):
    sent = []
    monkeypatch.setattr(handle_item, "send_email", lambda s, h: sent.append((s, h)))
    handle_item.handle_item(
        {"lisid": "10", "navn": "Anna", "startdato": "2026-11-01", "statuskode": "7"},
        "10_2026-11-01",
    )
    assert len(sent) == 1


def test_status_text_in_email():
    _, html = handle_item.build_email(
        {
            "lisid": "10",
            "navn": "A",
            "startdato": None,
            "statuskode": "7",
            "statustekst": "Fratrådt",
        }
    )
    assert "7 (Fratrådt)" in html


def test_azident_in_email():
    _, html = handle_item.build_email(
        {
            "lisid": "10",
            "navn": "A",
            "azident": "az12345",
            "startdato": None,
            "statuskode": "7",
        }
    )
    assert "<th align='left'>AZ-ident</th><td>az12345</td>" in html
