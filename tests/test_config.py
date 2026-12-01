"""Tests af indlæsningen af .env."""

from ats_framework.helpers import config


def test_empty_env_var_is_filled_from_dotenv(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("A=fra_fil\nB=fra_fil\nC=fra_fil\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("A", "")
    monkeypatch.setenv("B", "fra_system")
    monkeypatch.delenv("C", raising=False)
    config.load_env()
    import os  # noqa: PLC0415

    assert os.environ["A"] == "fra_fil"
    assert os.environ["B"] == "fra_system"
    assert os.environ["C"] == "fra_fil"
