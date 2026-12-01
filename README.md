# ats_leder_fratraadt

Tjek af aktive lederregistreringer i LIS mod SD-ansættelsesdata: en ATS-proces, der finder registrerede ledere, som lader til at være fratrådt, og sender en mail om dem.

## Sådan virker den

**`--queue`**
1. Læser linjerne (CPR, LISID, NAVN, AZ-ident) fra kildetabellen (`SOURCE_TABLE`). Ledere, hvis LISID står i filtertabellen (`SOURCE_FILTER_TABLE`, samme database) med `EJERTYPE` i `SOURCE_FILTER_EXCLUDE_VALUES` (standard `2`), sorteres fra i SQL'en.
2. Læser ledernes *aktuelle* linjer fra forløbstabellen (`EMPLOYMENT_TABLE`). En linje er aktuel, når `Startdato <= i dag` og `Slutdato` er tom eller `>= i dag`. Kun ledernes CPR-numre hentes; de sendes som parametre i `IN (...)` i bidder af 1000, da tabellerne ligger på hver sin server.
3. Sammenligner på CPR. CPR-numrene normaliseres til 10 cifre, så bindestreg og et tabt foranstillet nul ikke giver forkerte resultater.
4. En leder er ansat, hvis mindst én aktuel linje har en statuskode i `ACTIVE_STATUS_CODES` (standard `1,3,5`). Alle andre ledere lægges på køen, også dem uden nogen aktuel linje.

Et kø-item har referencen `<LISID>_<startdato>` (eller `<LISID>_ingen-aktuel-ansaettelse`) og indeholder LISID, navn, AZ-ident, startdato, statuskode og statustekst. CPR lægges ikke på køen. Referencer, der allerede findes i køen, tilføjes ikke igen, så samme fratrædelse kun meldes én gang.

**`--process`**: sender én mail pr. item til `NOTIFY_EMAIL` med LISID, navn, AZ-ident, startdato for den aktuelle ansættelse og statuskode med statustekst.

**`--finalize`**: gør ikke noget.

## Opsætning

Kopiér `.env.example` til `.env`, eller sæt variablerne i systemmiljøet:

| Variabel | Beskrivelse |
|---|---|
| `SOURCE_DB_CONNECTION_STRING`, `SOURCE_TABLE` | Kildetabellen (ODBC-forbindelsesstreng og fx `dbo.Ledere`) |
| `SOURCE_CPR_COLUMN`, `SOURCE_LISID_COLUMN`, `SOURCE_NAME_COLUMN`, `SOURCE_AZIDENT_COLUMN` | Kolonnenavne (standard `CPR`, `LISID`, `NAVN`, `IDENT`) |
| `SOURCE_FILTER_TABLE` | Filtertabel i samme database som kildetabellen |
| `SOURCE_FILTER_LISID_COLUMN`, `SOURCE_FILTER_COLUMN` | Kolonnenavne i filtertabellen (standard `LISID`, `EJERTYPE`) |
| `SOURCE_FILTER_EXCLUDE_VALUES` | Værdier der sorterer en leder fra (standard `2`) |
| `EMPLOYMENT_DB_CONNECTION_STRING`, `EMPLOYMENT_TABLE` | Forløbstabellen |
| `EMPLOYMENT_CPR_COLUMN`, `EMPLOYMENT_START_COLUMN`, `EMPLOYMENT_END_COLUMN`, `EMPLOYMENT_STATUS_COLUMN` | Kolonnenavne (standard `CPR`, `Startdato`, `Slutdato`, `Statuskode`) |
| `EMPLOYMENT_CPR_WITH_HYPHEN` | `true` hvis forløbstabellen gemmer CPR som `ddmmyy-xxxx` (standard `false`: 10 cifre) |
| `EMPLOYMENT_STATUS_TABLE` | Valgfri tabel i samme database som forløbstabellen med statustekster. Teksten vises i mailen efter koden |
| `EMPLOYMENT_STATUS_TABLE_CODE_COLUMN`, `EMPLOYMENT_STATUS_TABLE_TEXT_COLUMN` | Kolonnenavne i statustabellen (standard `Statuskode`, `Statustekst`) |
| `ACTIVE_STATUS_CODES` | Statuskoder der betyder "ansat" (standard `1,3,5`) |
| `NOTIFY_EMAIL` | Modtager(e), komma- eller semikolonsepareret |
| `MAIL_SENDER`, `SMTP_SERVER`, `SMTP_PORT` | Valgfri. Tomme betyder, at `e-mail_noreply`, `smtp_adm_server` og `smtp_port` fra rpa.Constants bruges |
| `DBCONNECTIONSTRINGPROD`, `OPENORCHESTRATORKEY` | RPA-databasen (fejlmails og mail-fallback) |
| `LOCAL_DEVELOPMENT`, `TestEmail` | Med `LOCAL_DEVELOPMENT=true` sendes alle mails til `TestEmail` |

Tabelnavne må have op til fire dele (`server.db.schema.tabel`), og kolonnenavne skal være én del. Navnene valideres og omsluttes af `[...]`, før de sættes ind i SQL.

## Kørsel

```sh
uv sync
uv run python main.py --queue
uv run python main.py --process
```

Kræver en ODBC-driver til SQL Server (fx *ODBC Driver 18 for SQL Server*).

## Udvikling

```sh
uv run pytest
uv run ruff check . && uv run ruff format --check .
```
