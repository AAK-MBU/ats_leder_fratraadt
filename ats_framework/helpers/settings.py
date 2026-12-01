"""Processens opsætning, læst fra miljøet (.env eller systemets miljøvariabler).

Forbindelsesstrenge, tabel- og kolonnenavne samt modtageradressen angives som
miljøvariabler. Tabel- og kolonnenavne indsættes i SQL-sætningerne, så de
valideres som SQL Server-identifikatorer og omsluttes af ``[...]``, før de
bruges.
"""

import os
import re
from dataclasses import dataclass

# Én del af et navn: enten allerede i klammer, eller bogstaver/cifre/understreg.
_IDENTIFIER_PART = re.compile(r"\[[^\[\]]+\]|\w+")

DEFAULT_ACTIVE_STATUS_CODES = "1,3,5"


def quote_identifier(value: str, max_parts: int = 4) -> str:
    """Validerer et SQL Server-navn og omslutter hver del af det med klammer.

    Args:
        value: Navnet, fx ``dbo.Ledere``, ``[DB].[dbo].[Forløb]`` eller ``CPR``.
        max_parts: Maks antal punktum-adskilte dele (4 for
            ``server.db.schema.tabel``, 1 for en kolonne).

    Returns:
        Navnet med hver del i klammer, fx ``[dbo].[Ledere]``.

    Raises:
        ValueError: Hvis navnet er tomt, har for mange dele eller indeholder
            andet end bogstaver, cifre og understreg uden for klammer.
    """
    value = value.strip()
    parts = []
    pos = 0
    while pos < len(value):
        match = _IDENTIFIER_PART.match(value, pos)
        if not match:
            raise ValueError(f"Invalid SQL identifier: {value!r}")
        part = match.group(0)
        parts.append(part if part.startswith("[") else f"[{part}]")
        pos = match.end()
        if pos < len(value):
            if value[pos] != ".":
                raise ValueError(f"Invalid SQL identifier: {value!r}")
            pos += 1
            if pos == len(value):
                raise ValueError(f"Invalid SQL identifier: {value!r}")
    if not parts or len(parts) > max_parts:
        raise ValueError(f"Invalid SQL identifier: {value!r}")
    return ".".join(parts)


def parse_list(value: str) -> list[str]:
    """Omsætter en komma- eller semikolonsepareret streng til en liste.

    Args:
        value: Fx ``"1,3,5"`` eller ``"a@x.dk; b@x.dk"``.

    Returns:
        De ikke-tomme elementer uden mellemrum i enderne.
    """
    return [v.strip() for v in value.replace(";", ",").split(",") if v.strip()]


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ValueError(f"Environment variable {name} is not set")
    return value


def _optional(name: str, default: str) -> str:
    return os.getenv(name, "").strip() or default


@dataclass(frozen=True)
class SourceSettings:
    """Kildetabellen med de registrerede ledere.

    Attributes:
        connection_string: ODBC-forbindelsesstreng til kildens SQL Server.
        table: Tabelnavnet i klammer.
        cpr_column: CPR-kolonnen i klammer.
        lisid_column: LISID-kolonnen i klammer.
        name_column: Navnekolonnen i klammer.
        azident_column: AZ-ident-kolonnen i klammer.
        filter_table: Tabellen i samme database, ledere sorteres fra efter,
            i klammer.
        filter_lisid_column: LISID-kolonnen i filtertabellen i klammer.
        filter_column: Kolonnen i filtertabellen, der sorteres på, i klammer.
        filter_exclude_values: Værdier i ``filter_column``, der sorterer en
            leder fra.
    """

    connection_string: str
    table: str
    cpr_column: str
    lisid_column: str
    name_column: str
    azident_column: str
    filter_table: str
    filter_lisid_column: str
    filter_column: str
    filter_exclude_values: tuple[str, ...]


@dataclass(frozen=True)
class EmploymentSettings:
    """Forløbstabellen med ansættelsesoplysninger.

    Attributes:
        connection_string: ODBC-forbindelsesstreng til forløbstabellens SQL Server.
        table: Tabelnavnet i klammer.
        cpr_column: CPR-kolonnen i klammer.
        start_column: Startdato-kolonnen i klammer.
        end_column: Slutdato-kolonnen i klammer.
        status_column: Statuskode-kolonnen i klammer.
        active_status_codes: De statuskoder, der betyder at personen er ansat.
        cpr_with_hyphen: Om CPR i forløbstabellen har formatet ``ddmmyy-xxxx``
            i stedet for 10 cifre.
        status_table: Tabellen i samme database med statustekster, i klammer,
            eller tom hvis statusteksten ikke hentes.
        status_table_code_column: Kodekolonnen i statustabellen i klammer.
        status_table_text_column: Tekstkolonnen i statustabellen i klammer.
    """

    connection_string: str
    table: str
    cpr_column: str
    start_column: str
    end_column: str
    status_column: str
    active_status_codes: frozenset[str]
    cpr_with_hyphen: bool = False
    status_table: str = ""
    status_table_code_column: str = "[Statuskode]"
    status_table_text_column: str = "[Statustekst]"


def load_source_settings() -> SourceSettings:
    """Læser kildetabellens opsætning fra miljøet.

    Raises:
        ValueError: Hvis en påkrævet variabel mangler, et navn er ugyldigt,
            eller ``SOURCE_FILTER_EXCLUDE_VALUES`` er tom.
    """
    exclude = tuple(parse_list(_optional("SOURCE_FILTER_EXCLUDE_VALUES", "2")))
    if not exclude:
        raise ValueError("SOURCE_FILTER_EXCLUDE_VALUES is empty")
    return SourceSettings(
        connection_string=_required("SOURCE_DB_CONNECTION_STRING"),
        table=quote_identifier(_required("SOURCE_TABLE")),
        cpr_column=quote_identifier(_optional("SOURCE_CPR_COLUMN", "CPR"), 1),
        lisid_column=quote_identifier(_optional("SOURCE_LISID_COLUMN", "LISID"), 1),
        name_column=quote_identifier(_optional("SOURCE_NAME_COLUMN", "NAVN"), 1),
        azident_column=quote_identifier(_optional("SOURCE_AZIDENT_COLUMN", "IDENT"), 1),
        filter_table=quote_identifier(_required("SOURCE_FILTER_TABLE")),
        filter_lisid_column=quote_identifier(
            _optional("SOURCE_FILTER_LISID_COLUMN", "LISID"), 1
        ),
        filter_column=quote_identifier(
            _optional("SOURCE_FILTER_COLUMN", "EJERTYPE"), 1
        ),
        filter_exclude_values=exclude,
    )


def load_employment_settings() -> EmploymentSettings:
    """Læser forløbstabellens opsætning fra miljøet.

    Raises:
        ValueError: Hvis en påkrævet variabel mangler, et navn er ugyldigt,
            eller ``ACTIVE_STATUS_CODES`` er tom.
    """
    codes = frozenset(
        parse_list(_optional("ACTIVE_STATUS_CODES", DEFAULT_ACTIVE_STATUS_CODES))
    )
    if not codes:
        raise ValueError("ACTIVE_STATUS_CODES is empty")
    status_table = _optional("EMPLOYMENT_STATUS_TABLE", "")
    return EmploymentSettings(
        connection_string=_required("EMPLOYMENT_DB_CONNECTION_STRING"),
        table=quote_identifier(_required("EMPLOYMENT_TABLE")),
        cpr_column=quote_identifier(_optional("EMPLOYMENT_CPR_COLUMN", "CPR"), 1),
        start_column=quote_identifier(
            _optional("EMPLOYMENT_START_COLUMN", "Startdato"), 1
        ),
        end_column=quote_identifier(_optional("EMPLOYMENT_END_COLUMN", "Slutdato"), 1),
        status_column=quote_identifier(
            _optional("EMPLOYMENT_STATUS_COLUMN", "Statuskode"), 1
        ),
        active_status_codes=codes,
        cpr_with_hyphen=_optional("EMPLOYMENT_CPR_WITH_HYPHEN", "false").lower()
        == "true",
        status_table=quote_identifier(status_table) if status_table else "",
        status_table_code_column=quote_identifier(
            _optional("EMPLOYMENT_STATUS_TABLE_CODE_COLUMN", "Statuskode"), 1
        ),
        status_table_text_column=quote_identifier(
            _optional("EMPLOYMENT_STATUS_TABLE_TEXT_COLUMN", "Statustekst"), 1
        ),
    )


def notify_recipients() -> list[str]:
    """Modtagerne af besked om fratrådte ledere (``NOTIFY_EMAIL``).

    Returns:
        Én eller flere adresser (komma- eller semikolonsepareret i miljøet).

    Raises:
        ValueError: Hvis ``NOTIFY_EMAIL`` ikke er sat.
    """
    recipients = parse_list(_required("NOTIFY_EMAIL"))
    if not recipients:
        raise ValueError("Environment variable NOTIFY_EMAIL is not set")
    return recipients
