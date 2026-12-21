# FMEA Report Generator — Build Contract

This is the single source of truth for everyone building the app. Engineers
upload an FMEA workbook, review the extracted data, preview the report and export
a PDF (optionally emailing it: "Send via Outlook" opens a new classic-Outlook email with the PDF
attached). The app is **one-time use**:
nothing is stored, and the workbook, report and PDF last only for the current page
visit (4.1). **Accuracy of extraction and counts is the top priority**; never invent,
silently drop, or double count data.

This version describes the app **as built and accepted** after the component
builds and their adversarial reviews (see the Change log at the end). Items that
were requested but not decided are listed in section 7. The user-facing guide is
`README.md`.

Shared, owner-controlled files (do **not** edit; if you need a change, report it
as a contract change request): `backend/config/mapping.py`,
`backend/report/models.py`, `backend/settings.py`, this file.

Constraints for all code:
- Python code must run on **Python 3.11** (Databricks) — no 3.12+ syntax or APIs
  (no `type X = ...`, no PEP 695 generics, no `itertools.batched`, no PEP 701
  f-strings that reuse quotes or backslashes inside braces, etc.). Local interpreter
  is 3.14 and **no 3.11 interpreter is available**: 3.11 compatibility is checked
  syntactically (`ast.parse(..., feature_version=(3, 11))` plus an f-string token
  scan), not by running the tests on 3.11.
- No Windows-only paths. Assets via `backend.settings.ASSETS_DIR`. The one Windows-only
  feature, "Email the PDF" (`backend/mail/outlook.py`, section 4.2), is switched off on every
  other platform.
- **One-time use, no database** (section 4.1). The uploaded workbook is read in memory and never
  saved; the report, preview and PDF exist only for the current page visit while signed in.
- Never write uploads or PDFs to disk; work in memory (`io.BytesIO`). Single exception: "Email the
  PDF" writes the PDF into a fresh temporary folder for Outlook to attach and deletes that folder
  straight after (section 4.2).
- Runtime dependencies are only those in `requirements.txt`. Test-only packages
  (pytest, httpx, PyMuPDF — AGPL) stay in `requirements-dev.txt`. No extra package for Outlook
  (no pywin32): it is driven through Windows PowerShell.
- Plain-language, engineer-facing messages. No stack traces or technical jargon in the UI.
- Documentation and tests use SYNTHETIC data only. No engineer workbook, and no value taken from
  one, is kept in the project (section 1).

---

## 1. Layout and ownership

```
README.md                  setup, rules and deployment guide for engineers/operators       [DOCS]
app.py                     entrypoint: uvicorn.run(**server_options(settings))             [API]
app.yaml                   Databricks Apps config (inert locally)                        [API]
render.yaml                Render Blueprint for the spare server copy (inert locally)    [API]
requirements.txt / -dev    pinned deps                                                    [owner]
.env.example                                                                              [API]
backend/
  settings.py              env settings (+ optional .env in the project root)             [owner]
  config/mapping.py        sheet/cell/header/code mapping + strategy names/colours       [owner]
  report/models.py         pydantic Report model                                          [owner]
  excel/reader.py          open workbook from bytes, cell cleaning, merged ranges,        [PARSER]
                           formula scan, WorkbookOpenError
  excel/linking.py         UOIR IDs in analysis-tab names, tab and coverage checks        [PARSER]
  report/formatting.py     format_date, parse_date_text, make_pdf_filename, text helpers  [PARSER]
  report/summary.py        counts per analysis tab, recommendations                       [PARSER]
  report/builder.py        build_report(data, filename) -> Report                          [PARSER]
  pdf/                     render_pdf(report) -> bytes                                     [PDF]
    fonts.py styles.py text.py cover.py document.py flowtable.py tables.py charts.py
    sections.py render.py
  auth/passwords.py        scrypt hashing                                                  [API]
  auth/service.py          sign-in rate limiter, current-user dependency, cookie middleware [API]
  sessions/store.py        in-memory session store                                         [API]
  api/services.py          ReportServices (lazy builder / renderer)                        [API]
  api/upload.py            streaming in-memory multipart reader                            [API]
  api/upload_rules.py      upload messages and name checks, moved out of upload.py         [API]
  api/report_rules.py      report-route messages, request models, pdf_for_session          [API]
  browser/dispatch.py      BrowserEngine: the report routes as Python calls (public site   [API]
                           only; the server never imports it)
  api/routes_auth.py, api/routes_report.py   FastAPI routers (email endpoint in routes_report) [API]
  mail/outlook.py          "Email the PDF": availability, recipients, email text,          [API]
                           PowerShell/Outlook launcher (OutlookMailer)
  main.py                  create_app(), middleware, error handlers, frontend serving     [API]
  tests/                   conftest.py, test_excel_*.py, test_summary_*.py,
                           test_local_workbook_smoke.py (opt-in) [PARSER];
                           test_pdf_*.py [PDF] (test_pdf_fixtures.py = helpers, no tests);
                           test_api_*.py, test_mail_outlook.py [API];
                           test_browser_dispatch.py, test_browser_messages.py,
                           test_pages_tools.py [API]
.github/workflows/pages.yml        "Publish browser edition": tests, parity, data guard, publish [API]
tools/pages/                       site tools: data guard, engine fetch, bundles, assemble,    [API]
                                   publish, parity, e2e (browser edition, 4.3)
tools/make_synthetic_workbook.py   SYNTHETIC edge / clean / sample-like workbook generator [PARSER]
tools/hash_password.py             prints an ADMIN_PASSWORD_HASH                           [API]
tools/check_outlook_script.py      Windows only: PowerShell's parser checks the Outlook script [API]
                                   (parsed, never run; not part of the test suite)
frontend/                  React (Vite, JavaScript) app, builds to frontend/dist           [FRONTEND]
  src/engine/              browser edition: browserServer.js, serverMessages.js, engineHost.js, [FRONTEND]
                           engine.worker.js, gate.js, installCore.js, buildInputs.js (4.3)
  vite.pages.config.js     Pages build, --mode pages -> frontend/dist-pages/ (6)         [FRONTEND]
  src/styles/fonts.css     self-hosted sign-in fonts (with src/assets/fonts/, OFL)       [FRONTEND]
  src/lib/email.js         browser copy of the recipient check (same rules as the server)
  src/lib/pageHeading.js   pageHeading(nav, report): the top bar's title and subtitle for each page (6)
  src/lib/report.js        sectionLabel / issuesForSection / findSection / issueTarget: sections are keyed
                           by tab name (sheet_name) (6)
  src/components/AppIcon.tsx   app icons (THEME-GUIDE section 11); "fmea" = gear + warning badge
```

Shared test helpers live in `backend/tests/conftest.py` (PARSER: `sample_workbook_bytes`,
`synthetic_tool`, `edge_workbook_bytes`, `clean_workbook_bytes`, `clean_workbook_with`) or
in component-prefixed modules without tests (`test_pdf_fixtures.py`).

Test workbooks: every workbook the tests use is built in memory by
`tools/make_synthetic_workbook.py` (`--variant edge|clean|sample`) and holds only invented values
labelled SYNTHETIC. `sample_workbook_bytes` is the **sample-like** workbook: the sheets, layout and
quirks of a full engineer workbook with invented content (expected results in 3.11); it is always
available, so no test skips for want of a file. No engineer workbook is read by the default test
run or kept in the project.

Checking a real workbook stays possible on your own machine: the opt-in smoke test
`backend/tests/test_local_workbook_smoke.py` is skipped unless `FMEA_SAMPLE_WORKBOOK` points at an
existing file. The file is read in place (never copied or saved) and only value-free invariants are
asserted: it parses, has a station and at least one UOIR, `pdf_filename` is
`FMEA_Report_*.pdf`, `can_export` matches the error list, and `render_pdf` returns bytes starting
with `%PDF`. Never write a value from a real workbook into a test, fixture or document.
Reports, office files, archives, mail files and browser-edition outputs are never committed; see
`.gitignore`.

## 2. Module interfaces

```python
# backend/excel/reader.py (re-exported by backend/report/builder.py: same class)
class WorkbookOpenError(Exception):          # unreadable / not an Excel workbook
    message: str                               # plain-language, shown to the user

# backend/report/builder.py
def build_report(data: bytes, filename: str) -> Report: ...
    # Never raises for content problems: they become Report.issues.

# backend/report/formatting.py
def format_date(d: date | datetime | None) -> str      # "7 December 2025" ("" for None); datetime with a
                                                        # non-midnight time -> "7 December 2025 08:36"
def parse_date_text(text: str) -> date | None          # formats in 3.4
def make_pdf_filename(station: str, d: date | None) -> str
    # FMEA_Report_<station: whitespace->"_", only [A-Za-z0-9_-] kept, "_" runs collapsed,
    #   leading/trailing "_" trimmed; blank -> "Station">_<YYYY-MM-DD | "undated">.pdf
    # e.g. ("SYNTHETIC Station #1", 2026-06-15) -> "FMEA_Report_SYNTHETIC_Station_1_2026-06-15.pdf"

# backend/pdf/render.py
def render_pdf(report: Report) -> bytes       # renders regardless of can_export (API gates export);
                                               # one render at a time per process (lock)

# backend/auth/passwords.py
def hash_password(password: str) -> str       # "scrypt$<n>$<r>$<p>$<salt b64>$<dk b64>", n=16384 r=8 p=1, 16-byte salt, dklen=32
def verify_password(password: str, encoded: str) -> bool   # constant-time; False on malformed input
def is_password_hash(encoded: str) -> bool    # verify accepts n power of two <= 2**17, r <= 16, p <= 4

# backend/api/services.py — the object create_app(services=...) expects
class ReportServices:
    def build_report(self, data: bytes, filename: str) -> Report
    def render_pdf(self, report: Report) -> bytes
    def open_error_message(self, exc: BaseException) -> str | None   # message if exc is a WorkbookOpenError
    # builder and renderer are imported lazily (importing backend.main loads neither)

# backend/api/upload_rules.py (move only; re-exported under the same names by backend/api/upload.py)
def wrong_type_message(extensions) -> str;  def too_large_message(max_bytes: int) -> str
MSG_NO_FILE;  MSG_INCOMPLETE
def clean_filename(raw: str) -> str;  def has_accepted_extension(filename: str, extensions) -> bool

# backend/api/report_rules.py (move only; re-exported under the same names by backend/main.py and
# backend/api/routes_report.py)
MSG_SERVER_ERROR;  MSG_BAD_REQUEST_FORMAT;  MSG_UPLOAD_SUPERSEDED;  MSG_EXPORT_BLOCKED
MSG_PDF_FAILED;  MSG_EMAIL_UNAVAILABLE
class AcceptanceRequest(BaseModel): report_id: str; ids: list[str]; accepted: bool
class EmailRequest(BaseModel): to: str = ""
def pdf_for_session(store, session, services) -> tuple[Report | None, bytes | None]

# backend/browser/dispatch.py — public site only (4.3); FastAPI-free; never imported by the server
class BrowserEngine:
    def __init__(self, *, max_upload_mb: int = 20, services: ReportServices | None = None)
        # one SessionStore(idle_minutes=60, max_sessions=1) and one session for the user "admin"
    def warm_up(self) -> None                                  # imports the builder and renderer; may raise
    def load_workbook(self, filename: str, data: bytes) -> dict    # POST /api/workbook
    def get_report(self) -> dict                                   # GET  /api/report
    def discard(self) -> dict                                      # DELETE /api/workbook (204)
    def set_acceptance(self, body: str) -> dict                    # POST /api/report/issues/acceptance (body: JSON text)
    def get_pdf(self, have_version: int | None) -> dict            # GET /api/report/pdf: export gate first, then the cache
    def email(self, body: str) -> dict                             # POST /api/report/email: 422 for a bad body, else 501
    # Every method returns a reply dict and never raises (except warm_up). Keys: status (int);
    # detail (error text); json (the report as JSON text); error_count (409 from get_pdf);
    # pdf (bytes; left out when have_version equals pdf_version); pdf_version (int);
    # restart (True only after MemoryError or RecursionError: the engine must be restarted).
    # Statuses, details and report JSON equal the server's, checked by test_browser_dispatch.py.

# backend/mail/outlook.py — "Email the PDF" (section 4.2)
def outlook_email_available(settings: Settings, platform: str = sys.platform) -> bool
    # True only when platform == "win32" and OUTLOOK_EMAIL != "off" and (OUTLOOK_EMAIL == "on" or
    #   (AUTH_MODE == "local" and HOST in {"127.0.0.1", "localhost", "::1"}))
def classic_outlook_ready(platform: str = sys.platform, *, class_registered=..., new_outlook_selected=...) -> bool
    # True on Windows when classic Outlook's COM class is registered and UseNewOutlook != 1 (4.2)
# OutlookMailer.available(settings) = outlook_email_available(...) and (OUTLOOK_EMAIL == "on" or classic_ready())
def parse_recipients(text: str | None) -> list[str]   # raises RecipientError (.message = plain text)
def email_subject(station: str | None, analysis_date_text: str | None) -> str
def email_intro_html(station: str | None, analysis_date_text: str | None) -> str
def safe_attachment_name(name: str | None) -> str     # Windows-safe "<name>.pdf"; idempotent
class OutlookMailer:                                  # one instance on app.state.outlook
    def __init__(self, runner: Runner | None = None, platform: str = sys.platform,
                 timeout: float = 120.0, lock: threading.Lock | None = None)
        # runner(args, env, timeout) -> RunResult(returncode, stderr); default starts PowerShell.
        # lock defaults to one process-wide lock (tried without waiting).
    def available(self, settings: Settings) -> bool
    def open_draft(self, *, recipients, subject, intro_html, pdf_bytes, attachment_name) -> None
        # blocking (call it in the threadpool); raises OutlookBusy or OutlookFailed

# backend/main.py
def create_app(settings: Settings | None = None, services: object | None = None,
               frontend_dist: Path | str | None = None,
               outlook: OutlookMailer | None = None,
               extra_local_hosts: Iterable[str] = ()) -> FastAPI ; app = create_app()
    # keyword arguments are for tests; with none it uses get_settings(), ReportServices(), frontend/dist,
    # OutlookMailer() (the real PowerShell runner). extra_local_hosts adds Host names the local-only
    # check accepts besides 127.0.0.1/localhost/::1 (tests pass TestClient's "testserver").
    # Raises ValueError at startup for an unknown AUTH_MODE, an OUTLOOK_EMAIL other than
    # auto/on/off, or an invalid SESSION_COOKIE_NAME.

# app.py
def server_options(settings: Settings, platform: str = sys.platform) -> dict   # kwargs for uvicorn.run
```

## 3. Workbook rules (PARSER)

### 3.1 Opening
- Accept `.xlsx` / `.xlsm` (checked by the API before calling the builder). Open with
  `openpyxl.load_workbook(BytesIO(data), read_only=True, data_only=True, keep_links=False)` —
  a `Notifications` sheet can hold tens of thousands of rows, so full mode is ~10x slower. Never evaluate macros,
  formulas or external links.
- read-only mode has no merged-cell info: read `<mergeCell ref=...>` from each used sheet's
  XML in the zip (map sheet name -> part via `xl/workbook.xml` + `xl/_rels/workbook.xml.rels`).
  Sheet visibility (`state="hidden"|"veryHidden"`) and chart sheets (non-worksheet parts) also
  come from the workbook part. Single-cell merge refs are ignored.
- Only the used sheets are read: `Team Member`, `UOIR` and **every analysis tab** (3.3, 3.6): hidden
  tabs, tabs for an ID that is not on the UOIR sheet and tabs that share an ID are read and checked
  too. Each sheet's real extent is read (`reset_dimensions()`), so a wrong stored `<dimension>`
  does not hide cells.
- Formulas: while scanning a used sheet's XML, a cell with `<f>` and no cached `<v>` -> warning
  `FORMULA_NO_VALUE` (one per cell). A `t="str"` cell with an empty `<v>` is a saved empty result
  and is not flagged. (Replaces the earlier idea of a second `data_only=False` pass.)
- Anything that stops the file opening or a used sheet being read -> `WorkbookOpenError("This file
  could not be opened as an Excel workbook. Save it as .xlsx in Excel and try again.")`.

### 3.2 Cell text (`clean_text`)
- None -> "". `\xa0` -> space. `\r\n`/`\r` -> `\n`. Collapse runs of spaces/tabs inside a line
  to one space; strip each line; drop leading/trailing empty lines. Whitespace-only -> "".
- bool -> "TRUE"/"FALSE". int -> `str(int)`; integral float -> `str(int(v))`; other float ->
  fixed-point without exponent, trailing zeros removed. If number_format is all zeros
  (e.g. "00000000") and the value is a whole number, zero-pad to that width with the sign in
  front (-5 with "0000" -> "-0005"). Non-whole numbers are never padded or rounded.
- date/datetime -> `format_date`. time -> "HH:MM".
- Comparison key (`value_key` / `text_key`): clean_text with all whitespace (incl. newlines)
  collapsed to one space. Case is kept (duplicates must be exact).

### 3.2a Merged cells in data rows (all tables)
- **Display:** the analysis table shows merges as merges; covered cells are "".
- **Derived values** (Team Member rows, UOIR rows, analysis task records, duplicate check): a
  covered cell takes the merge's top-left value **only when the merge starts on a data row (at
  or below the first data row) and the cell is in the same column as the top-left cell** (carry
  down). Every other covered cell (a header merged down into data, a value merged sideways such
  as Trade over KKS, block spill-over from another column) counts as **blank**, so the normal
  blank-value checks report it. Implemented as `SheetGrid.carried_text` / `carried_raw`.
- The end of each table is found from each cell's **own** text, not carried values. Fixed cells
  (`A2`, `A3`, `B2`, `B3`, analysis `B1`) are read from the cell itself.

### 3.3 Sheets
- Locate sheets by trimmed, case-insensitive name, among worksheets only. `Team Member` or `UOIR`
  missing -> error `SHEET_MISSING` (no sheet location). `Notifications`, `Sheet3` (`IGNORED_SHEETS`)
  are never opened/iterated (no issue).
- Worksheets whose name matches `ANALYSIS_SHEET_PATTERN` are **analysis tabs** (recognised by the
  pattern only; the IDs in the name are read later, 3.6). A worksheet whose trimmed name starts with
  "UOIR" (any case) but does not match the pattern and is not the UOIR sheet -> warning
  `ANALYSIS_SHEET_NAME_UNREADABLE` (3.6). Any other sheet (including chart sheets) -> info
  `SHEET_NOT_USED` ("Sheet 'X' is not used in the report.").

### 3.4 Team Member
- Station = `B2`, Date of Analysis = `B3`. Blank -> error `STATION_BLANK` / `ANALYSIS_DATE_BLANK`.
  B3 must be an Excel date; a text date is parsed with formats `%d/%m/%Y %d-%m-%Y %d.%m.%Y
  %d-%b-%y %d-%b-%Y %d %B %Y %d %b %Y %Y-%m-%d`; unparseable -> error `ANALYSIS_DATE_INVALID`.
  The typed text (trimmed) is kept: `analysis_date_text` shows it as written (for example "TBC June
  2026") on the cover, in the app's Date of Analysis fact and in the email subject and intro, while
  `analysis_date` stays None and the file name uses `undated`. It reaches the PDF and the email only once
  the error has been accepted (3.10a); the review screens show it straight after upload.
- `A2` should contain "station", `A3` "date of analysis" (case-insensitive, whitespace collapsed)
  else warning `LABEL_UNEXPECTED` (layout may have changed). The expected words currently live in
  `builder._TEAM_LABELS` (see 7).
- Team header row: first row within `HEADER_SEARCH_ROWS` containing headers Name and Staff No
  (normalised). Not found -> error `TEAM_HEADER_MISSING` (no members read). Found but No or
  Section missing -> error `TEAM_HEADER_MISSING` naming the columns (rows are still read).
- Rows below the header until the first row where Name, Staff No and Section are all blank
  (own cell text; No may be pre-filled). Values use the carry rule (3.2a). No members -> warning
  `TEAM_EMPTY`.
- Rows below that closing empty row with Name plus Staff No or Section -> one warning
  `ROWS_AFTER_BLANK_ROW` listing the rows (first 8, then "N more"), located at the first such row:
  "Row 9 of 'Team Member' has a team member, but the table ends at the empty row 8, so it is not
  in the report. Remove the empty rows in between and upload again."

### 3.5 UOIR sheet
- Header row: first row within `HEADER_SEARCH_ROWS` containing "UOIR ID" and "Title". Not found ->
  error `UOIR_HEADER_MISSING` (nothing read). Any other `UOIR_COLUMNS` header missing -> error
  `UOIR_HEADER_MISSING` naming the missing headers (rows are still read).
- Data rows until the first row where every mapped column except No is blank (own cell text).
  Values use the carry rule (3.2a).
- Blank UOIR ID or Title on a data row -> error `UOIR_VALUE_BLANK`. No rows -> error `UOIR_NONE`.
- UOIR ID: clean_text (numeric 501 -> "501"). Dates: Excel date/datetime -> `date` (the `*_text`
  keeps a non-midnight time: "7 December 2025 08:36"); text that parses -> that date and
  `format_date(date)`; otherwise keep the text and warning `UOIR_DATE_NOT_DATE`.
  Blank Equipment -> warning `UOIR_EQUIPMENT_BLANK`.
- `failure_details`: every data row, in sheet order, exactly as written.
- UOIR records: one per distinct UOIR ID **with leading zeros removed** ("0501" and "501" are one
  UOIR; the shown ID is the first row's text), in first-appearance order. `Report.uoir_ids` lists
  these shown IDs (blank IDs excluded). `equipment` = distinct non-blank Equipment values
  (compared by `text_key`, order kept). Title = the **first non-blank Title** of that ID (a blank
  first Title is replaced silently; the blank row is already a `UOIR_VALUE_BLANK` error). A later
  non-blank Title that differs (by `text_key`) -> warning `UOIR_DUPLICATE_ID_CONFLICT` naming the
  row the used Title came from. The records feed the tab checks and titles (3.6); they are not
  report sections (the sections are the analysis tabs, 3.10).
- Date of Analysis is taken from `B3` as written and is **never compared with the fault dates**
  (user decision 2026-11-04; the former `DATE_OF_ANALYSIS_BEFORE_FAULT` warning is removed).
- Rows below the closing empty row with both UOIR ID and Title filled -> warning
  `ROWS_AFTER_BLANK_ROW`, **one per row**, with `uoir_id` set: "Row 8 of 'UOIR' has UOIR ID 699,
  but the table ends at the empty row 7, so it is not in Failure Details. Remove the empty rows in
  between and upload again." (Severity for UOIR rows: see 7.) Its analysis tab, if any, is still
  included (as a tab for an ID that is not on the UOIR sheet, 3.6).

### 3.6 Analysis tabs: IDs, coverage and titles (linking.py, builder.py)
One report section per analysis tab (3.3). A tab name can list several UOIR IDs, so one tab can cover
several UOIRs. Terms: a **listed ID** is a UOIR ID on the UOIR sheet; a **single-UOIR tab** is a tab
whose name gives exactly one ID and that ID is listed.

**UOIR IDs in a tab name** (`parse_tab_name`, pure; the UOIR list is passed in):
1. The first number after "UOIR ID" (pattern `ANALYSIS_SHEET_PATTERN`, case-insensitive: `UOIR`,
   optional spaces, `ID`, optional spaces, optional `:`/`#`/`-`, digits, remainder) is always an ID.
2. Right after it, a further number counts as an ID while all of these hold: it is separated from
   the previous ID by whitespace (including non-breaking spaces), a comma or `&`, in any mix
   (`901 902`, `901, 902`, `901,902`, `901 & 902`); it ends at the end of the name, whitespace or
   one of `, & - :` (so `132kV` and `2x` are never IDs); and it **is a listed ID** (compared
   without leading zeros).
3. Scanning stops at the first number or word that does not qualify; the **title fragment** starts
   there, with leading separators (`- : , &`, whitespace, non-breaking spaces) removed. A `-`
   between IDs is not a separator, so `901-902` and `901 - 902` stop after 901. An ID repeated in
   one name counts once. If no UOIR row could be read, only the first number counts.
4. Each ID is shown as written on the UOIR sheet (its first row) when listed, otherwise as written
   in the tab name.

Examples (SYNTHETIC; listed IDs 901, 902, 903):

| Tab name | IDs | Fragment |
|---|---|---|
| `UOIR ID 901 902 - SYNTHETIC Pump trip` | 901, 902 | `SYNTHETIC Pump trip` |
| `UOIR ID 901, 902 & 903 - Fan` | 901, 902, 903 | `Fan` |
| `UOIR ID 901,902,903` | 901, 902, 903 | (empty) |
| `UOIR ID 905 2 fans trip` (905 listed) | 905 | `2 fans trip` |
| `UOIR ID 901 132kV breaker` | 901 | `132kV breaker` |
| `UOIR ID 901 - 902 - Pump` | 901 | `902 - Pump` (902: `UOIR_ID_NOT_READ`) |
| `UOIR ID 999 902 - Valve` (999 not listed) | 999, 902 | `Valve` |

Known limits: a title that starts with a number that is also a listed ID is read as an ID; Excel
allows 31 characters in a tab name, so about 5 three-digit IDs fit with no title (`UOIR ID
901,902,903` saves room); a UOIR that fits in no tab name appears only in Failure Details and gets
the info `ANALYSIS_SHEET_MISSING`.

**Section title** (`AnalysisSection.title`; the first non-blank of):
- single-UOIR tab: the UOIR sheet Title of that ID (3.5); then B1 **when B1 counts as a title**
  (`ANALYSIS_TITLE_CELL`, not inside the analysis table when the header is on row 1); then the
  fragment;
- any other tab (several IDs, or an unlisted ID): B1 when it counts; then the first non-blank UOIR
  sheet Title among the tab's listed IDs, in tab-name order; then the fragment.
- all blank -> "".

**Section equipment**: the Equipment values of every listed UOIR the tab covers, in UOIR sheet order
(each UOIR's own values in their existing order), repeats removed by `text_key`. A tab with no
listed ID has none (its Recommendation headings are the KKS alone). Same as before for a single-UOIR tab.

**Order of sections** (`Report.analyses`): by the earliest UOIR sheet position of any listed ID the
tab covers, then workbook tab order; tabs with no listed ID come last, in workbook tab order.

**Build order** (`builder.py`): sort the sheets (analysis tabs by pattern only) -> read Team Member
and the UOIR sheet -> parse every analysis tab's name against the listed IDs -> tab checks
(`ANALYSIS_SHEET_UNLISTED`, `ANALYSIS_SHEET_HIDDEN`; `ANALYSIS_SHEET_NAME_UNREADABLE` while sorting)
and coverage checks (`ANALYSIS_SHEET_NONE`, `UOIR_IN_SEVERAL_TABS`, `UOIR_ID_NOT_READ`,
`ANALYSIS_SHEET_MISSING`) -> read each tab once (title, equipment, table, notes, tasks, summary,
recommendations; the two title checks are raised here, once it is known whether B1 counts as a
title) -> sort the sections. A tab that cannot be read at all fails the upload (`WorkbookOpenError`).

Checks (messages copied from `linking.py`; examples SYNTHETIC):
- `ANALYSIS_SHEET_MISSING` -> **info**. A listed ID is named by no tab; located on the UOIR sheet,
  first row of that ID. Not raised when `ANALYSIS_SHEET_NONE` is raised, nor for an ID that gets
  `UOIR_ID_NOT_READ`. "UOIR ID 903 is not named in any analysis tab, so it is only shown in Failure
  Details. If a tab covers it, add 903 to that tab's name and upload again."
- `UOIR_ID_NOT_READ` -> warning. A listed ID that no tab names appears as a separate number in an
  analysis tab's title fragment, or in the name of any sheet the report does not use (one that gets
  `ANALYSIS_SHEET_NAME_UNREADABLE` or `SHEET_NOT_USED`, e.g. a misspelled `UIOR ID 902 - Pump` or
  `FMEA UOIR ID 902`; `Notifications` and `Sheet3` are never looked at). Tab fragments are searched
  first, then the unused sheets, both in workbook order; the first hit is named. Located on the UOIR
  sheet. "UOIR ID 902 appears in the name of tab 'UOIR ID 901 - 902 - Pump', but
  it was not read as one of the tab's IDs. Write every ID right after 'UOIR ID', separated by
  spaces, commas or &, for example 'UOIR ID 123 124 - Title', and upload again."
- `ANALYSIS_SHEET_NAME_UNREADABLE` -> warning. See 3.3; located on that sheet. "Sheet 'UOIR 901 -
  Fan' looks like an analysis tab, but its name does not start with 'UOIR ID' and a number, so it is
  not in the report. Rename it like 'UOIR ID 123 - Title of the UOIR' and upload again."
- `ANALYSIS_SHEET_UNLISTED` -> warning. The tab's first ID is not on the UOIR sheet (only the first
  ID can be unlisted). The tab **is included**. Skipped when no UOIR row was read. "Tab 'UOIR ID 999 -
  SYNTHETIC Valve' is for UOIR ID 999, which is not in the UOIR list. It is included in the report.
  Add UOIR ID 999 to the UOIR sheet if it belongs there."
- `UOIR_IN_SEVERAL_TABS` -> warning. A listed ID is named by two or more tabs (not raised for
  unlisted IDs); all the tabs are used. Located on the UOIR sheet. "UOIR ID 902 is named in 2 tabs:
  'UOIR ID 901 902 - SYNTHETIC Pump' and 'UOIR ID 902 - SYNTHETIC Pump'. Both are in the report.
  Check that this is intended." ("All of them are" for 3 or more; tab names in workbook order.)
- `ANALYSIS_SHEET_TITLE_MISMATCH` -> warning. The fragment is not empty and matches **none** of: B1
  (when it counts) and the non-blank UOIR sheet Titles of the tab's listed IDs. Fragment match:
  normalise both (lowercase, `\xa0` -> space, remove characters Excel forbids in tab names
  `[]:*?/\`, collapse whitespace) and require fragment ⊆ title (empty fragment matches). Skipped
  when there is nothing to compare with or no UOIR row was read. The message names only what was
  compared: "The name of tab 'UOIR ID 901 902 - Fan' does not match cell B1 ('SYNTHETIC Pump trip')
  or the Title of UOIR ID 901 ('…') or 902 ('…'). It is still used; check that it is the right tab."
- `ANALYSIS_TITLE_CELL_MISMATCH` -> warning. **Single-UOIR tabs only**: B1 is non-blank, counts as a
  title (not inside the analysis table) and its `text_key` differs (case-insensitive) from the UOIR
  Title; skipped when the UOIR Title is blank. Skipped for every other tab (the B1 cross-check does
  not apply to a tab that covers several UOIRs).
- `ANALYSIS_SHEET_HIDDEN` -> warning. "Tab '…' (UOIR ID 901, 902) is hidden in Excel. It is included
  in the report."
- `ANALYSIS_SHEET_NONE` -> **error**. The workbook has no analysis tab at all. Raised whenever the UOIR
  sheet's header row was found (`uoir_table_read`), even if every UOIR ID is blank; skipped only
  when that header was not found, because that already blocks export. Located nowhere. "The workbook has no analysis
  tabs, so the report would have no FMEA Analysis. Add a tab named like 'UOIR ID 123 - Title of the
  UOIR' and upload again."

Issue locations: an issue raised for or inside a tab has `sheet` = the tab name and `uoir_id` = the
tab's IDs joined with ", " ("901, 902"; "901" for a one-ID tab). That covers every table-reading
issue and the five tab checks above. UOIR sheet issues (`UOIR_*`, `ROWS_AFTER_BLANK_ROW` on the
UOIR sheet, `ANALYSIS_SHEET_MISSING`, `UOIR_ID_NOT_READ`, `UOIR_IN_SEVERAL_TABS`) keep `sheet` = the
UOIR sheet and one ID. The app finds a section by `sheet`, never by `uoir_id`. On one tab,
`ANALYSIS_SHEET_UNLISTED` and `ANALYSIS_SHEET_HIDDEN` are raised before the tab is read, so with
equal severity and no row they sort before `ANALYSIS_SHEET_TITLE_MISMATCH`.

Removed: the error for several tabs with one ID (they are now all used) and the title
tie-break that marked the other tabs `SHEET_NOT_USED` (`SHEET_NOT_USED` stays for sheets that are
not used at all).

### 3.7 Analysis tab
- Header row: first row within `HEADER_SEARCH_ROWS` whose normalised cells include every
  `ANALYSIS_HEADER_MARKERS`. Not found -> error `ANALYSIS_HEADER_MISSING`; `analysis` stays None,
  no notes, no tasks, summary None.
- Table extent: columns first..last non-blank header cell of that row; the No. column is the
  header whose normalised text is `no`. Data rows: from header_row+1 until the first row where
  every cell between the first and last header column, except the No. column, is blank (own text).
- Header display text = clean_text (numeric headers 1,2,3 -> "1","2","3"). A blank header inside the
  range: keep the column (header "") only if any data cell in it is non-blank, otherwise drop it.
- Map `ANALYSIS_COLUMNS` by normalised header among the kept columns. Any `ANALYSIS_REQUIRED_HEADERS`
  missing -> error `ANALYSIS_HEADER_MISSING`; a mapped header (No. included) appearing twice -> error
  `ANALYSIS_HEADER_DUPLICATE` (located at the second cell). In both cases `analysis` and `notes` are
  still built, but `tasks` and `recommendations` are empty and **`summary` is None**.
- No data rows -> error `ANALYSIS_NO_ROWS`; with good headers the summary is **all zeros** (the
  standard strategy rows, empty pie, pie_total 0).
- Rows below the closing empty row (from last data row + 2) where **at least 3** of the
  `ANALYSIS_REQUIRED_VALUES` columns are filled -> one warning `ROWS_AFTER_BLANK_ROW` listing the
  rows (first 8, then "N more"): "Rows 15 and 16 of '<tab>' have analysis values, but the table ends
  at the empty row 14, so they are not in the table or the counts. Remove the empty rows in between
  and upload again." (Heuristic: a large notes block below the table can also trigger it.)
- `AnalysisTable`: display text per cell. Merged ranges intersecting the data rows and kept columns
  are clipped to them; every covered cell (not the range's own top-left) is "". A clipped range is
  recorded in `merged` (table-relative indexes) only if it still spans more than one row or column.
  Excel does not allow overlapping merges; consumers must still tolerate overlaps (PDF and frontend
  draw overlapping ranges unmerged).
- Effective values for derived data follow 3.2a. If a merge that starts on a data row covers more
  than one data row in a table column -> info `MERGED_CELLS_CARRIED` once per tab (row None, so it
  sorts first within its sheet), naming only the columns that really carry.
- `notes`: every non-blank cell of the sheet outside the table rectangle
  (header_row..last data row × first..last header column), excluding `B1`, row-major order. Whole
  numbers in the No. column below the table (pre-filled template numbering) are not notes.
- `TaskRecord` per data row from effective values:
  - Required values (`ANALYSIS_REQUIRED_VALUES`) blank -> error `REQUIRED_VALUE_BLANK` per cell
    ("Failure Effect is empty on row 7 of 'UOIR ID 501 - Pump Trip due to'. Fill it in and upload again.").
    The message uses the header on one line (a header typed over two lines is joined); `column`
    keeps the workbook text.
  - `strategy_code = normalise_code(value)`; `strategy_raw` = clean_text. Non-blank code not in
    `STRATEGY_NAMES`: starts with "R-" -> info `STRATEGY_DERIVED_NAME` (name "Redesign X");
    otherwise warning `STRATEGY_UNKNOWN` (shown as the code itself).
  - `new_task`: lowercase trimmed value in `YES_VALUES` -> "yes"; in `NO_VALUES` -> "no"; blank ->
    "blank"; else "invalid" + error `NEW_TASK_INVALID` ("New Task must be Yes or No …").
    Blank on a non-NSM row -> warning `NEW_TASK_BLANK`. NSM with Yes/No -> warning
    `NSM_NEW_TASK_FILLED` (still counted by its value).
  - `trade_key` = value_key(trade).upper(). Different spellings (by `text_key`) merged into one key ->
    info `TRADE_SPELLING_MERGED`, once per key per tab, located at the row of the second spelling.
  - Exact duplicates: a row whose `text_key` tuple over every kept table column except No. (carry
    rule applied) equals an earlier row's -> `is_duplicate=True`, `duplicate_of_row` set, warning
    `DUPLICATE_ROW` ("Row 9 is identical to row 6 and is counted once.").
  - Row-level issues (`REQUIRED_VALUE_BLANK`, `STRATEGY_*`, `NEW_TASK_*`, `NSM_NEW_TASK_FILLED`) are
    raised for every row, duplicates included.

### 3.8 Summary (summary.py) — per analysis tab, over records with `is_duplicate == False` ("counted")
- `summary` is None when the tab has no header row, or has missing/duplicate mapped headers (3.7).
  Consumers must handle None. All counts are per tab (a tab that covers several UOIRs gives one set
  of counts); the UOIR figures count distinct UOIR IDs on the UOIR sheet (`Report.uoir_ids`).
- `failure_mode_count` = len(counted). *(A failure mode with several different tasks/strategies counts once per row; only exact duplicates are ignored.)*
- `maintenance_task_count` = counted with `strategy_code != "NSM"`.
- `task_executed_count` = counted with `new_task == "no"`.
- `strategy_rows`: `STANDARD_STRATEGY_CODES` in order (always, zeros included), then other
  non-blank codes in first-appearance order, then a `""` "Not specified" row only if any counted
  record has a blank code. existing = count "no", new = count "yes", total = all counted with that
  code. label = `strategy_label(code)`, color = `strategy_color(code)`, standard = code in STANDARD.
  Every code not in `STRATEGY_COLORS` (unknown, other `R-`, blank) gets `UNKNOWN_STRATEGY_COLOR`
  (see 7).
- `pie`: strategy_rows with total > 0 in the same order; `pie_total` = sum; percent to one decimal
  using largest-remainder (integer arithmetic; ties go to the earlier slice) so the slices sum to
  exactly 100.0 (empty list when pie_total == 0).
- `work_centre_rows`: counted records with new_task in {yes, no}, grouped by trade_key ("" ->
  `TRADE_NOT_SPECIFIED_LABEL`); label = first-seen trade text; executed = no, pending = yes,
  total = executed + pending; sorted by total desc, ties by first appearance.
- `not_counted`: counted non-NSM records with new_task "blank" (reason "New Task blank") or
  "invalid" (reason "New Task is not Yes or No"); `strategy` = code, or the raw text when the code is
  blank. NSM rows with blank New Task are expected and are not listed.
- `duplicate_rows`: source rows of duplicates.

### 3.9 Recommendations
- Per analysis tab, rows = counted records in workbook order (any new_task value): failure_mode, task,
  frequency, new_task.
- Grouped by KKS (key = value_key(kks).upper()), groups in first-appearance order, rows keep
  workbook order within a group. equipment = " / ".join(AnalysisSection.equipment) (3.6);
  heading = ", ".join of the non-empty parts of (equipment, kks): `f"{equipment}, {kks}"`, just kks
  when equipment is empty, just equipment when kks is blank (already an error), "" when both are
  empty (the PDF then shows "KKS not specified").

### 3.10 Report
- `Report.uoir_ids` = the distinct UOIR IDs on the UOIR sheet (3.5). `Report.analyses` = one
  `AnalysisSection` per analysis tab, ordered as in 3.6: `sheet_name` (the tab name; unique, the
  section's key in the app), `uoir_ids` (the tab's IDs in tab-name order), `title`, `equipment`,
  `notes`, `analysis`, `tasks`, `summary`, `recommendations`. `failure_details` is unchanged (one
  row per UOIR sheet row). The earlier list with one section for each UOIR ID is gone.
- Every issue has `id`, `acceptable` and `accepted`; the report has `report_id` (3.10a).
  `can_export` = no issue with severity "error" and `accepted == False` (`export_allowed(issues)`;
  `open_error_count(issues)` counts those errors). `pdf_filename` = `make_pdf_filename`.
  `analysis_date_text` = format_date(analysis_date) when a date was read, otherwise the trimmed
  typed text when B3 is not a date (3.4), otherwise "". `generated_at` = `datetime.now()`.
- Issues ordered by (severity error < warning < info, sheet tab index with sheet None first,
  row with None first); the sort is stable, so equal keys keep the order they were found in.

### 3.10a Accepting issues (value errors) and marking warnings as checked

Engineers can accept value errors on Data Checks so the report goes out with the data as written
in the workbook, and mark warnings as checked. Acceptance lasts for this upload only (nothing is
saved; a new upload, sign-out or closing the page clears it; 4.1).
- **Fields.** `finalise_report(report, not_acceptable_rows)` (`backend/report/models.py`) runs last
  in the builder and returns a copy with a new `report_id` (`secrets.token_hex(8)`, new for every
  built report), each issue's `id` ("1", "2", ... = its position in the final sorted list),
  `acceptable` (see below) and `can_export`. `accepted` starts False and changes only through the
  API (4).
- **Which issues are acceptable.** An error whose code is in `ACCEPTABLE_ERROR_CODES`
  (`backend/config/mapping.py`: `REQUIRED_VALUE_BLANK`, `NEW_TASK_INVALID`, `UOIR_VALUE_BLANK`,
  `STATION_BLANK`, `ANALYSIS_DATE_BLANK`, `ANALYSIS_DATE_INVALID`), and every warning (accepting a
  warning marks it as checked and does not change `can_export`). Structural errors and info notes
  are never acceptable. An error code added later is not acceptable until it is added to that list.
- **All-blank row.** When every `ANALYSIS_REQUIRED_VALUES` cell of one analysis row is blank (for
  example a second header row, or a row holding only a Frequency), that row's
  `REQUIRED_VALUE_BLANK` issues are not acceptable: it is not an analysis row with a missing value.
  The builder decides this per row (`all_blank_rows`) and passes the rows to `finalise_report`.
- **What the report shows for accepted values.** Counts follow the existing rules; accepted values
  go in as written. A blank Strategy gives the "Not specified" row and slice, a blank Trade "Trade
  not specified", a blank KKS its own Recommendation group (3.9). `NEW_TASK_INVALID` shows the value
  as written ("Done"), leaves the row out of the Existing/New and Work-Centre counts and lists it in
  the "Not counted" note (NSM rows never, 3.8). `UOIR_VALUE_BLANK`: a blank Title leaves the Failure
  Details cell blank (section headings use the existing fallback); a blank UOIR ID shows the row
  with a blank ID but it is not a UOIR (a tab naming that ID becomes an unlisted tab). A blank
  Station shows blank on the cover and running header (file name uses `Station`); a blank or
  invalid date shows on the cover as in 3.4 (file name `undated`).
- **The PDF looks normal.** No list of accepted issues and no marks.

### 3.11 Expected results for the SYNTHETIC sample-like workbook (tests)
The `sample` variant of `tools/make_synthetic_workbook.py` copies the sheets, layout and quirks of
a full engineer workbook with invented content: trailing spaces in labels and headers, numeric staff
numbers and UOIR IDs, pre-numbered empty team rows, tab names cut to 31 characters, multi-line
CA/PA text, non-breaking-space blanks, notes beside and below a table, one failure mode over several
task rows, and large ignored sheets. Asserted by `backend/tests/test_excel_sample_workbook.py` and,
through the API and the PDF, by `backend/tests/test_e2e_report_consistency.py`.
- station "SYNTHETIC Station S9"; analysis_date 2025-10-06 ("6 October 2025", earlier than every
  fault date and taken as written); no issues at all (can_export True); pdf_filename
  "FMEA_Report_SYNTHETIC_Station_S9_2025-10-06.pdf".
- team: 7 members (rows 6–12); staff numbers are numeric cells (one stored as a float) and come out
  as 8-digit text with no ".0"; rows 13–14 (No 8, 9 only) excluded.
- failure_details: UOIR 712, 705, 748 (rows 5–7, workbook order, not sorted); the trailing space of
  an Equipment value is trimmed; multi-line CA keeps its line breaks.
- UOIR 712 (tab "UOIR ID 712 - Turbine ESD (Emer", header row 2, 22 columns, 12 rows 3–14, no
  merges; one failure mode over three task rows, the repeats with a blank No.): FM 12, MT 12,
  Executed 6. Strategy (existing/new/total): OC 2/3/5, SR 0/0/0, SD 2/0/2, FF 0/1/1, NSM 0/0/0,
  R-SPARE 2/1/3, N/A 0/0/0, R-HARDWARE 0/1/1 (raw "R-hardware"). Pie total 12 (41.7 / 16.7 / 8.3 /
  25.0 / 8.3). New Task "Yes " -> yes, "NO" -> no. Work centres (total, executed/pending):
  SYNELEC 4 (2/2), SYNINCS 3 (1/2), SYNOPER 3 (1/2), SYNMECH 2 (2/0). Recommendation groups:
  "SYNTHETIC Lube Oil Pressure Switch Rack, SYN10/AB020-120" (11 rows) and
  "SYNTHETIC Lube Oil Pressure Switch Rack, SYN11/AC300-390 XS01-02" (1 row, source_row 4).
  Notes: B18 (below the table, after empty rows).
- UOIR 705 (tab "UOIR ID 705 - Deaerator Level T", a piece from the middle of the title; 7 rows
  3–9, every blank typed as non-breaking spaces, so the No. column is blank): FM 7, MT 6,
  Executed 2. OC 2/1/3, SR 0/1/1, FF 0/1/1, NSM 0/0/1 (New Task blank), R-SOFTWARE 0/1/1 (raw
  "\xa0R-software"). Pie total 7 (42.8 / 14.3 / 14.3 / 14.3 / 14.3). Work centres: SYNINCS 5 (2/3),
  SYNMECH 1 (0/1) (SYNOPER has only the NSM row -> not listed). not_counted empty; no
  NEW_TASK_BLANK; no notes. One group "SYNTHETIC Deaerator Level Transmitter, SYN30/CP101-102" (7 rows).
- UOIR 748 (tab "UOIR ID 748 - SYNTHETIC Condens", 9 rows 3–11): FM 9, MT 9, Executed 4.
  OC 3/1/4, SR 0/1/1, SD 1/0/1, FF 0/1/1, NSM 0/0/0, R-SPARE 0/1/1, R-PRO 0/1/1. Pie total 9
  (44.5 / 11.1 x 5). Work centres: SYNINCS 5 (3/2), SYNBOIL 2 (1/1), SYNOPER 2 (0/2). Notes: C1 (next
  to the title, above the table). One group "SYNTHETIC Condensate Recirculation Valve,
  SYN40AA310/320" (9 rows).
- Each of these tabs names one listed ID, so each is a single-UOIR tab; they are read through
  `Report.analyses` (three sections, in the order 712, 705, 748; `uoir_ids` lists the same three IDs) and the workbook still has no issues.
- All counts above are invented for this workbook; none is taken from a real workbook.
- `Notifications` (300 filler rows) and `Sheet3` are ignored without a message.
- `build_report` on this workbook stays under 3 s (test limit).

### 3.12 Issue code catalogue

| Severity | Codes | Acceptable |
|---|---|---|
| error, value (blocks preview/export until accepted) | `STATION_BLANK`, `ANALYSIS_DATE_BLANK`, `ANALYSIS_DATE_INVALID`, `UOIR_VALUE_BLANK`, `REQUIRED_VALUE_BLANK`, `NEW_TASK_INVALID` (exactly `ACCEPTABLE_ERROR_CODES`) | Yes (except `REQUIRED_VALUE_BLANK` on an all-blank row, 3.10a) |
| error, structural (blocks preview/export) | `SHEET_MISSING`, `TEAM_HEADER_MISSING`, `UOIR_HEADER_MISSING`, `UOIR_NONE`, `ANALYSIS_SHEET_NONE`, `ANALYSIS_HEADER_MISSING`, `ANALYSIS_HEADER_DUPLICATE`, `ANALYSIS_NO_ROWS` | No |
| warning | `LABEL_UNEXPECTED`, `TEAM_EMPTY`, `ROWS_AFTER_BLANK_ROW`, `UOIR_DATE_NOT_DATE`, `UOIR_EQUIPMENT_BLANK`, `UOIR_DUPLICATE_ID_CONFLICT`, `FORMULA_NO_VALUE`, `ANALYSIS_SHEET_TITLE_MISMATCH`, `ANALYSIS_TITLE_CELL_MISMATCH`, `ANALYSIS_SHEET_HIDDEN`, `ANALYSIS_SHEET_UNLISTED`, `ANALYSIS_SHEET_NAME_UNREADABLE`, `UOIR_ID_NOT_READ`, `UOIR_IN_SEVERAL_TABS`, `STRATEGY_UNKNOWN`, `NEW_TASK_BLANK`, `NSM_NEW_TASK_FILLED`, `DUPLICATE_ROW` | Yes (marks it as checked) |
| info | `SHEET_NOT_USED`, `ANALYSIS_SHEET_MISSING`, `MERGED_CELLS_CARRIED`, `STRATEGY_DERIVED_NAME`, `TRADE_SPELLING_MERGED` | No |

A new code must be added here and to the README "Checks and messages" tables.

## 4. API (API owner) — all JSON errors are `{"detail": "<plain message>"}`

| Method & path | Auth | Behaviour |
|---|---|---|
| `GET /api/health` | no | `{"status":"ok"}` |
| `POST /api/auth/login` `{username,password}` | no | 200 `{"user":{"name":"admin"},"auth_mode":"local","features":{"outlook_email":<bool>}}` + a **new** session cookie (any previous session of that browser is destroyed); 401 "Incorrect username or password."; 429 "Too many sign-in attempts. Please wait a few minutes and try again." with `Retry-After: <seconds>` after 5 failures in 5 min per username+client **or** 50 failures in 5 min per client across all usernames; 400 "Sign-in is handled by Databricks for this app." in databricks mode |
| `POST /api/auth/logout` | yes | 204; session (and its report) destroyed, cookie cleared |
| `GET /api/auth/me` | yes | 200 `{"user":{"name":…},"auth_mode":…,"features":{"outlook_email":<bool>}}`; 401 when not signed in. In databricks mode it returns 200 (creating the session) whenever a valid identity header is present. `features.outlook_email` = `OutlookMailer.available(settings)` (4.2: allowed by the settings and classic Outlook in use); exactly `true` gives the Outlook-draft button, anything else the mail-app fallback |
| `POST /api/workbook` multipart `file` | yes | See upload rules below. 200 Report JSON (content issues are inside the report). Only a **successful** upload replaces the session's report and PDF cache; any failure keeps the previous ones. Parsing runs in the threadpool. 409 "This upload was cancelled before it finished: the workbook was closed or another upload started. Upload the workbook again to continue." when, while this upload was being read, the workbook was discarded (`DELETE /api/workbook`, sign-out) or a newer upload started (that one wins), or the browser disconnected (Cancel, page left; the previous report is then kept); nothing is stored (4.1). |
| `GET /api/report` | yes | 200 Report JSON; 404 "No workbook uploaded yet." **Not called by the frontend**: a page never restores a report from the server (4.1). Kept for tests. |
| `DELETE /api/workbook` | yes | 204, clears report and PDF cache (also 204 when there is none) and cancels an upload still being read. The frontend calls it when the workspace opens, on `pagehide` (keepalive) while the page holds a report or an upload is running, when the workspace itself fails to draw, for **Remove** (Upload step), and for **Upload another** and **Finish** (Export step) (4.1) |
| `GET /api/report/pdf?download=0\|1` | yes | 404 if no report; 409 `{"detail":"Fix the errors listed before previewing or exporting.","error_count":n}` if `can_export` false, where `n` = `open_error_count` (errors not accepted); else `application/pdf`, `Content-Disposition: inline\|attachment; filename="<ASCII-safe pdf_filename>"` plus `; filename*=UTF-8''<percent-encoded>` when the ASCII form had to change, `Cache-Control: no-store`. PDF bytes cached per session until the next upload/delete; a per-session lock makes concurrent preview + download render once. Render failure -> 500 "The PDF could not be created. Please try again or contact support." (logged, not cached). A `download` value that is not a boolean -> 422. |
| `POST /api/report/issues/acceptance` `{"report_id": "<string>", "ids": ["3","7"], "accepted": true}` | yes | Accepts value errors / marks warnings as checked (`accepted: true`) or undoes it (`false`) for the current report. Body is the pydantic model `AcceptanceRequest` (never read with `request.json()`: a `text/plain` body gets 422, and the Origin check applies). 200 = the updated report JSON (same shape as `GET /api/report`) with `can_export` recomputed. Idempotent (accepting an accepted item, or undoing one that is not accepted, changes nothing); duplicate ids count once; the PDF cache is kept (`report_version` is not bumped), because acceptance does not change the PDF, and `GET /api/report/pdf` and the email endpoint check `can_export` before using it, so an Undo blocks them again at once. Errors: see 4.1 |
| `POST /api/report/email` `{"to": "<string>"}` | yes | Opens a new classic-Outlook email with the PDF attached on the computer running the server (Display, never Send). 200 `{"status":"opened","recipients":[…normalised…],"attachment":"<file name>"}`. Errors and the order they are checked: see 4.2 |

Upload rules (`backend/api/upload.py`, streaming, in memory only — Starlette's form parser is not
used because it spools files over 1 MB to disk):
- Not `multipart/form-data`, no `file` part, or a form sent with no file chosen -> 400 "No file was
  received. Please choose an Excel workbook and try again." Only the first `file` part is used.
- File name (folders and control characters stripped) not ending in `.xlsx`/`.xlsm` -> 400 "Please
  upload an Excel workbook (.xlsx or .xlsm)." (checked as soon as the part headers arrive).
- File bytes > `MAX_UPLOAD_MB` -> 413 "The file is larger than 20 MB. Please upload a smaller
  workbook." (size from settings). A declared `Content-Length` above the limit + 1 MB overhead is
  rejected before reading; bytes are counted as they arrive either way (chunked bodies too).
- Body ends early / client disconnects -> 400 "The upload did not finish. Please try again."
- `WorkbookOpenError` -> 400 with its message. Any other builder exception -> generic 500.

Other responses (all `{"detail": …}` with a plain string):
- Any request body over **64 KB** except `/api/workbook` -> 413 "This request is too large to
  process." (early from `Content-Length`, or counted while streaming).
- Invalid JSON / wrong field types -> 422 "Some of the information sent was missing or not in the
  expected format."
- Unknown `/api` paths (any method) -> 404 "Not found."
- 401 wording: local "Please sign in to continue."; databricks "Your Databricks sign-in could not be
  confirmed. Please open the app again from Databricks."
- HTTP errors that carry only the standard reason phrase get a default plain message (400, 401,
  403, 404, 405, 413, 429).
- Unhandled exceptions -> 500 "Something went wrong on the server. Please try again or contact
  support." (logged with the path `%r`-escaped), no stack trace.
- Proxy/gateway errors (502/503/504) are not produced by the app; the frontend has its own messages.

Auth modes (`AUTH_MODE`):
- `local` — username/password against `ADMIN_USERNAME` / `ADMIN_PASSWORD_HASH`. Username compared
  after trimming (case-sensitive, constant time); the password hash is always checked, even for a
  wrong username. Username or password longer than 1024 characters is a failed attempt. Each attempt
  is counted as a failure up front (atomically) and a success clears only the username+client
  count. Limiter keys are `sha256(trimmed lowercase username)` + client host (≤ 64 chars); both
  tables are LRU-bounded (10,000 keys). While blocked, the password is not checked.
  `X-Forwarded-*` headers are never trusted in local mode (and uvicorn `proxy_headers` is off).
  An unknown/expired cookie on a protected request gets 401 and the cookie is cleared.
- `databricks` — no login page; user from `X-Forwarded-Email` (fallback
  `X-Forwarded-Preferred-Username`, `X-Forwarded-User`); the first non-empty header is used and must
  be ≤ 320 characters with no control characters, otherwise 401. A session is created on the first
  request; if the cookie's session belongs to a different user it is destroyed and a new one is
  created (never show another user's report). Each user keeps at most **5** sessions: creating a
  sixth ends that user's least recently used session (other users unaffected). `/api/auth/login`
  returns 400. The server must only be reachable through the Databricks proxy (logged at startup).

Session cookie: name `SESSION_COOKIE_NAME` (default `fmea_session`; invalid name -> ValueError at
startup), value `secrets.token_urlsafe(32)`, HttpOnly, SameSite=Lax, Path=/, Secure from
`COOKIE_SECURE` (app.yaml sets true). Cookies are written by one middleware so every response type
gets the same flags; clearing sends Max-Age=0 and an expired date. Server-side store with idle
timeout `SESSION_IDLE_MINUTES`, cap `MAX_SESSIONS` (evict least-recently used). Sessions, reports and
PDFs are in memory only; one uvicorn worker, one instance. No separate CSRF token (SameSite=Lax +
JSON bodies + same-origin fetches).

`main.py`:
- Serves `frontend/dist` when present. `/assets/*` (GET/HEAD) -> the file inside `dist/assets`, or
  JSON 404 "Not found." when missing (never index.html). Any other non-`/api` GET/HEAD -> an
  existing **top-level** file in `dist` (e.g. a favicon; not `index.html`) is served as a file;
  everything else -> `index.html` with `Cache-Control: no-cache` (also for `/index.html`). If
  `index.html` is missing -> 404 "The web interface is not available. Build the frontend (npm run
  build) and restart."
- Static paths are checked name by name **before any filesystem access**: empty parts (`//host`),
  `.`/`..`/dotfiles, backslashes, `:` (drive letters, `::$DATA`), `*?"<>|`, control characters,
  trailing dots/spaces, Windows device names and paths over 512 characters are refused; the resolved
  path must still be inside the folder. Explicit media types for frontend files (not the Windows
  registry).
- Local-only check (`LocalOnlyMiddleware`, installed only when `AUTH_MODE=local` and `HOST` is
  `127.0.0.1`, `localhost` or `::1`): a request whose Host header name (port ignored; `[::1]:port`
  accepted) is not one of those three gets 403 `{"detail":"This app only answers on this computer's
  own address. Open it at http://127.0.0.1:<PORT>."}`, and so does a POST/PUT/PATCH/DELETE whose
  Origin header is present and not `http(s)://` one of those names (`null` included). This blocks
  DNS-rebinding pages (another site's name pointed at 127.0.0.1) from signing in, uploading or
  opening Outlook. Not installed with `HOST=0.0.0.0` (shared on the network) or in databricks mode.
- Security headers on every response (errors included): `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: same-origin`, `X-Frame-Options: SAMEORIGIN` (the PDF preview iframe is
  same-origin); `Cache-Control: no-store` on `/api` responses that set none.
- FastAPI docs are disabled (`docs_url`, `redoc_url`, `openapi_url` = None).
- Startup logs: warning while the built-in development password hash is used; error when
  `ADMIN_PASSWORD_HASH` is not a valid hash; info reminder in databricks mode; warning when
  `OUTLOOK_EMAIL=on` is used while the app is not local-only (Outlook would open on the server's
  computer, whoever uses the app).
- `app.state.outlook` holds the `OutlookMailer` (`create_app(outlook=...)` in tests).

`app.py`: `uvicorn.run("backend.main:app", **server_options(settings))` with `host`, `port`,
`workers=1`, `loop="asyncio:SelectorEventLoop"` on Windows only (the Proactor loop stops accepting
connections for good after an aborted connection, WinError 64) and `"auto"` elsewhere, `log_level`
from `LOG_LEVEL`, `server_header=False`, and `proxy_headers = (AUTH_MODE == "databricks")`.

Settings (`backend/settings.py`): `AUTH_MODE` (local), `ADMIN_USERNAME` (admin), `ADMIN_PASSWORD_HASH`
(built-in development hash), `SESSION_IDLE_MINUTES` (60), `MAX_SESSIONS` (200), `MAX_UPLOAD_MB` (20),
`COOKIE_SECURE` (false), `SESSION_COOKIE_NAME` (fmea_session), `HOST` (127.0.0.1; app.yaml 0.0.0.0),
port = `DATABRICKS_APP_PORT` or `PORT` or 8000, `LOG_LEVEL` (info), `OUTLOOK_EMAIL` (auto; trimmed and
lower-cased; `auto`, `on` or `off`, anything else stops the app at startup; app.yaml `off`) ->
`Settings.outlook_email`. A `.env` in the project root is loaded first; real environment variables
win. Settings are cached: restart after changing them.

### 4.1 One-time use (no database)

The app keeps nothing between visits. There is no database and no file store.
- **Server.** The upload is streamed into memory and never written to disk (4, upload rules). Each
  session holds at most one report and the PDF rendered from it, in memory only. They are dropped by
  `DELETE /api/workbook`, sign-out (the session is destroyed), the idle timeout
  (`SESSION_IDLE_MINUTES`), eviction when the store is full (`MAX_SESSIONS`), a restart, and replaced
  by the next successful upload. An upload stores its report only if nothing newer happened while it
  was being read: `SessionStore.begin_upload` numbers each upload, `clear_report` (DELETE, and the
  session ending) bumps the number, and `set_report(..., upload=n)` stores nothing when it changed; a
  browser that disconnected (Cancel, page left) is checked with `request.is_disconnected()` before
  storing. Either way the upload answers 409 and keeps nothing.
- **Browser (one page visit).** `Workspace` never restores a report with `GET /api/report`. On mount it
  awaits `discardWorkbook()` (`DELETE /api/workbook`, 404 treated as fine) and keeps its loading
  state ("Preparing your workspace…") until that finishes, so an upload cannot race the discard; it
  then starts on **Upload** with no report. If the discard fails (other than 401) it shows "The
  workspace could not be prepared" with **Try again**.
- `window` `pagehide` (refresh, closing the tab, going to another site) -> any running upload is
  aborted and, **only when this page holds a report or had an upload running** (so closing an older
  tab that holds nothing does not close the workbook of another tab), `discardWorkbookOnExit()` sends
  `fetch('/api/workbook', {method: 'DELETE', keepalive: true, credentials: 'same-origin', headers: {Accept: 'application/json'}})`
  with every error swallowed (best effort; if it never arrives, the next visit's mount discard, the
  idle timeout or sign-out clears the report). In mock mode it does nothing (the mock report lives in
  page memory).
- `pageshow` with `event.persisted` (page restored from the back/forward cache) ->
  `window.location.reload()`, so a stale report is never shown.
- If the workspace itself fails to draw, the page-level `ErrorBoundary` (`onError`) calls
  `discardWorkbookOnExit()` at once, since the screen holding the report and its `pagehide` handler
  are gone.
- Cancel during an upload aborts the request; the server sees the disconnect and keeps nothing (the
  report the page still shows, if any, stays).
- Moving between the app's own steps (Upload, Review Data and its sections, Preview, Export) is
  client-side and keeps the report; Upload with a report open shows the file card (6), not an empty
  drop area. Sign-out (top bar) calls `POST /api/auth/logout`, which destroys the session and its
  report. A file dropped outside the upload card is ignored (6, "Stray drops"): otherwise the browser
  would open it, leaving the page and so discarding the workbook.
- **Remove** (Upload step), **Upload another** and **Finish** (Export step) await `discardWorkbook()`
  (`DELETE /api/workbook`) and only then drop the report: Remove and Upload another show an empty
  Upload step, Finish shows the "Report complete" screen (step `'done'`). A failed discard keeps the
  report and shows the error ("Not removed" / "Not cleared"). The user stays signed in.
- Wording (exact strings). Upload step note: "Nothing is saved in this app. Your workbook and report
  are cleared when you sign out or close this page." Sign-in page footer: "Nothing is saved —
  cleared when you leave."
- The session cookie belongs to the browser, not the tab: opening the app in another tab runs the
  mount discard and so closes the workbook of the first tab. On the public site (4.3) tabs are
  independent: each tab has its own engine and workbook, and opening another tab never closes one.
- A **404** from preview (prepare-PDF), download or email means the server no longer holds the
  report: the app goes back to Upload with no report and an info notice ("Workbook closed"):
  "This workbook is no longer open. It is closed when you sign out, refresh or leave the page, or
  open the app in another tab. Upload it again to continue." (`WORKBOOK_CLOSED_MESSAGE` in
  `src/api/client.js`). Starting a new upload clears the notice.

Accepting issues (`SessionStore.update_issue_acceptance`, copy-on-write under the store lock: it
builds an updated copy of the report and assigns it, never editing the stored report in place).
Acceptance belongs to one built report: a new upload has a new `report_id` with nothing accepted,
and sign-out, closing the page and the idle timeout discard the report and its acceptance. Refusals
are `AcceptanceError(status, detail)`, checked in this order (the first that applies wins and nothing
changes):

| # | Status | When | Message |
|---|---|---|---|
| 1 | 404 | no report | "No workbook uploaded yet." |
| 2 | 409 | `report_id` is empty or not the current report | "This workbook is no longer open here. Upload it again." |
| 3 | 400 | `ids` is empty | "Choose at least one item." |
| 4 | 400 | more ids than the report has issues (counted as sent, before duplicates are removed) | "Too many items in one request." |
| 5 | 400 | an id is unknown | "Some of these items are no longer in the report. Upload the workbook again." |
| 6 | 400 | an id is not acceptable (3.10a), in either direction (accept or undo) | "This item can't be accepted. Fix it in the workbook and upload again." |

The frontend treats a **404 or 409** from this endpoint like one from preview, download or email:
back to Upload with the "Workbook closed" notice (below). A 400 shows its message in an alert and
changes nothing.

### 4.2 Email the PDF (Outlook draft, or mail-app fallback)

The app never sends email. Two ways, chosen by `features.outlook_email`:

- **Outlook draft** (`outlook_email` true, button "Send via Outlook"): the server asks the classic
  Outlook desktop app, on the computer running the server, to show a **new email** (Display, never
  Send) with To, Subject, a short introduction and the PDF attached; the user checks it and presses
  Send in Outlook (the button name says what the user is about to do; the app itself never sends,
  user decision 2026-11-05). The script checks the PDF is attached and discards a half-made email
  (Launch, below). Implemented in `backend/mail/outlook.py` with PowerShell COM automation
  (`New-Object -ComObject Outlook.Application`); no Python or npm package was added.
- **Mail-app fallback** (`outlook_email` false, button "Download PDF & open email"): entirely in the
  browser (`src/lib/email.js` `mailtoLink`). From the click it opens
  `mailto:<recipients joined with ",">?subject=…&body=…` (same subject as `email_subject`, plain-text
  version of `email_intro_html`; "@" kept, everything else percent-encoded) and then downloads the PDF
  as the Download button does. A `mailto:` link can never carry an attachment, so the user attaches
  the PDF by hand; the card text and the success message say so plainly (6). Works with any default
  mail app, including the new Outlook for Windows, which cannot be automated. (An email without its
  PDF seen on 2026-11-05 came from this fallback while the new Outlook was in use; the classic-Outlook
  draft attached the PDF.)

Availability of the draft (`OutlookMailer.available`, reported as `features.outlook_email` by
`/api/auth/me` and `/api/auth/login`, checked on every request):
`outlook_email_available(settings)` — `sys.platform == "win32"`, `OUTLOOK_EMAIL` not `off`, and
either `OUTLOOK_EMAIL=on` or (`auto`, the default) `AUTH_MODE=local` with `HOST` one of
`127.0.0.1`, `localhost`, `::1` (the browser and Outlook are on the same PC) — **and**, unless
`OUTLOOK_EMAIL=on`, `classic_outlook_ready()`: the `Outlook.Application\CLSID` class is registered
(HKCR) and `UseNewOutlook` under `HKCU\Software\Microsoft\Office\16.0\Outlook\Preferences` is not 1.
With the "New Outlook" toggle on, classic Outlook started for automation hands over to the new
Outlook and exits; Windows only reports that after ~30 s (DCOM event 10010,
CO_E_SERVER_EXEC_FAILURE 0x80080005), so the app checks first. Registry errors count as "not
ready". app.yaml sets `off`.

`POST /api/report/email`, body `{"to": "<string>"}` (`to` defaults to ""; the server still accepts
an empty list, which opens the email with an empty To line, but the Export step's button needs at
least one address, so the browser never sends one). A body over 64 KB gets 413 from the middleware
first; after that the checks run in this order:

| Status | When | Body |
|---|---|---|
| 401 | not signed in | usual 401 message |
| 422 | malformed JSON, or `to` not a string | usual 422 message |
| 501 | draft not available (rule above) | `{"detail":"Outlook can only open the email here when the app runs on your own computer with the classic Outlook app. Download the PDF and attach it to an email instead."}` |
| 400 | bad recipient list (rules below) | `{"detail":"<plain message naming the first bad address>"}` |
| 404 | the session has no report | `{"detail":"No workbook uploaded yet."}` |
| 409 | the report has errors | `{"detail":"Fix the errors listed before previewing or exporting.","error_count":n}` (as the PDF endpoint) |
| 500 | the PDF render failed | as the PDF endpoint |
| 429 | another Outlook launch is still running in this process (non-blocking, process-wide lock) | `{"detail":"Outlook is still opening the previous email. Please wait a moment."}` |
| 502 | PowerShell could not start, exited non-zero (Outlook missing, not signed in, COM error, the PDF not attached) or took over 120 s | `{"detail":"Outlook could not open a new email. Make sure Outlook is installed and signed in, or download the PDF and attach it yourself."}` |
| 200 | the email is open in Outlook | `{"status":"opened","recipients":[…],"attachment":"<file name>"}` |

So a 501 or 400 can arrive even when the workbook is already gone; the frontend treats a 404 as
"Workbook closed" whenever it arrives.

Recipient rules (`parse_recipients`; the browser runs the same check first, `src/lib/email.js`):
- the typed text is at most 2000 characters ("The list of email addresses is too long. Enter at most
  20 addresses.");
- split on `;`, `,` and whitespace including new lines (the server's whitespace set equals
  JavaScript's `\s`); drop empty entries (no further trimming, so other control characters at the
  edges are refused, not dropped); de-duplicate ignoring case, keeping the first spelling; at most
  20 addresses after de-duplication ("Enter at most 20 email addresses.");
- each address: exactly one `@`, a non-empty local part, a domain with at least one dot and no empty
  labels, at most 254 characters, and no spaces, control or format characters (Unicode C* and Z*:
  zero-width, bidi marks, soft hyphen, C1 controls, private use), double quotes, angle brackets,
  commas or semicolons; an apostrophe is allowed (`o'name@…`);
- error: `"<address>" is not a valid email address. Check it and try again.` (address shown with
  control/space characters as `?`, cut to 80 characters). The browser gives exactly the same
  messages (lengths counted in characters, as on the server) and sends the list it accepted joined
  with `";"`, which is never longer than what was typed, so it always passes the length check.
- browser only: the Export step calls `parseRecipients(text, { required: true })`, so a box holding
  only separators gives "Enter at least one email address." (`MSG_NO_RECIPIENTS`); without
  `required` (the default, as on the server) an empty list is fine.

Email content:
- Subject `FMEA Report - <station> - <analysis_date_text>`; a missing part is left out with its
  dash (`FMEA Report - <station>`, `FMEA Report`). Line breaks and control characters in the values
  become single spaces.
- HTML introduction inserted at the **top** of the body, right after the `<body…>` tag (prepended
  when there is none), so Outlook's default signature, added when the email is displayed, stays
  below it: `Hello,<br><br>Please find attached the Failure Mode Effect Analysis (FMEA) report for
  <b>{station}</b> (Date of Analysis: {date}).<br><br>`, values HTML-escaped; without a station the
  `for <b>{station}</b>` part is dropped, without a date the bracketed part is dropped.
- Attachment name = `safe_attachment_name(report.pdf_filename)`: characters Windows forbids
  (`<>:"/\|?*`) and control/format characters -> `_`, spaces collapsed, leading/trailing spaces and
  dots removed, Windows device names (CON, NUL, COM1…) prefixed with `_`, ends in `.pdf`, at most 150
  characters, `FMEA_Report.pdf` when nothing is left. Applying it twice changes nothing.

Launch (`OutlookMailer.open_draft`, run in the threadpool):
- PDF bytes come from the same per-session cache as `GET /api/report/pdf` (rendered once, reused).
- Takes the process-wide lock without waiting (`OutlookBusy` -> 429 when held).
- Writes the PDF into a fresh `tempfile.mkdtemp(prefix="fmea-mail-")` folder under the attachment
  name, then runs `%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe -NoProfile
  -NonInteractive -ExecutionPolicy Bypass -Command <POWERSHELL_SCRIPT>`. PowerShell is started by
  full path (a bare `powershell.exe` could be picked up from the current folder).
- `POWERSHELL_SCRIPT` is fixed text with no double quotes. Values reach it **only** through the
  environment variables `FMEA_MAIL_TO` (addresses joined with `"; "`), `FMEA_MAIL_SUBJECT`,
  `FMEA_MAIL_INTRO_HTML` and `FMEA_MAIL_ATTACHMENT` (NUL characters removed); they are never
  interpolated into the script. `$mail = $null` is set before the `try`. The script checks the
  attachment file exists, creates `Outlook.Application`, `CreateItem(0)`, HTML format, sets To (when
  given) and Subject, `Attachments.Add(path)`, then **checks the attachment**
  (`if ($mail.Attachments.Count -lt 1) { throw 'The PDF could not be attached.' }`),
  `Display($false)`, inserts the introduction as above, **checks the attachment again** (rewriting
  `HTMLBody` must not lose it), then brings the email window to the front (best effort: a failure
  there does not fail the request, the email is already open) and exits 0.
- Any other failure: the `catch` writes the reason to stderr, closes a draft already created with
  `$mail.Close(1)` (olDiscard: closed without saving and without a prompt, so no half-made email or
  draft is left; inside its own `try { } catch { }`) and exits 1 -> 502. The script never calls
  `Save`/`SaveAs`, and never `Close` on the success path. Exactly two failures are swallowed: bringing
  the window to the front and that discard. `backend/tests/test_mail_outlook.py` asserts the order of
  both checks, the discard and the single success exit.
- `creationflags=CREATE_NO_WINDOW` on Windows, stdin/stdout discarded, stderr captured; timeout
  120 s.
- **Always** deletes the temporary folder in `finally`, whatever happened (Outlook copied the file
  into the email when it was attached); up to three tries with short waits (a virus scanner may still
  hold the file), then a warning naming the folder.
- Logging: only the number of recipients, never the addresses; PowerShell's error text is logged at
  most 300 characters with anything address-like replaced by `<address>`.
- The runner (`runner(args, env, timeout) -> RunResult`) is injectable. Tests always pass a fake
  runner and a non-Windows platform unless a test asks for Windows, so they never start PowerShell
  or Outlook. `python tools/check_outlook_script.py` (Windows, outside the test suite) only parses
  the script with PowerShell's parser and checks that a broken copy is rejected.

### 4.3 Browser edition (public site)

- Where it runs (design spec 3, 4.1, 4.2): the public site runs the same core in the visitor's
  browser. Pyodide 314.0.8 runs in a module worker started from a `blob:` bootstrap. The parser,
  builder, PDF, session store (`sessions/store.py`) and report services (`api/services.py`) run
  unchanged. The new `BrowserEngine` (section 2, `backend/browser/dispatch.py`, public site only)
  calls them in place of the FastAPI routes; it imports `api/upload_rules`, `api/report_rules`,
  `api/services`, `sessions/store`, `report/models` and `config/mapping`, so a change to any of
  them reaches the public site too. The server never imports `backend/browser/dispatch.py`.
- The transport (spec 4.3): `frontend/src/api/client.js` has four branches behind
  `import.meta.env.MODE === 'pages'`. `frontend/src/engine/browserServer.js` answers every `/api`
  call as a `Response` with the server's statuses and messages, copied in `serverMessages.js` and
  checked by `test_browser_messages.py`. A path or method the server does not have answers 404
  "Not found.".
- Sign-in (spec 4.4, 9.1): `gate.json` is `{"v": 1, "hash": <scrypt hash>}`; the username is
  `admin`; the lockout is per tab, 5 failures in 5 minutes per normalised username. It is a gate,
  not a lock: the check runs in the page and the hash is public. Nothing is behind it, because the
  workbook never leaves the tab.
- The marker and tabs (spec 4.4, 9.2): `sessionStorage` key `fmea-genco.signin` (root) or
  `fmea-genco-try.signin` (test copy), value `{"v": 1, "at": <epoch ms>}`, and a `BroadcastChannel`
  of the same name. The idle limit is 60 minutes, checked every 60 s and on `visibilitychange`.
  Nothing else is stored.
- The engine's lifecycle (spec 4.2, 4.4, 8): sign-out replaces this tab's worker and ends the
  worker of every other open tab that holds a sign-in marker. An upload over a running call
  replaces the worker. Remove, Finish, Upload another, a new sign-in and Cancel after the bytes
  were handed over replace it if it received workbook bytes, and so does an expired marker found
  at a call or at `getMe`. The idle check (every 60 s and on `visibilitychange`) ends a worker
  that received bytes. An ended worker starts again on demand: the next action asks to sign in
  again, and the sign-in page's `getMe` starts a new one. A crash restarts it, and a pending call
  answers 500 (`MSG_PDF_FAILED` for the PDF, `MSG_SERVER_ERROR` otherwise). A start that fails
  or takes longer than 180 s answers 503 to the calls waiting for it: at the opening the page
  shows "The workspace could not be prepared" with Try again, during an upload "Upload failed"
  with the 503 text.
- The PDF and email (spec 4.3, 6 rows 20-25): one Blob and one object URL per (epoch, pdfVersion),
  revoked at every reset; the download URL is revoked after 30 s. Email answers 501, and
  `GET /api/auth/me` (and the sign-in answer) report `features.outlook_email: false`.
  `/api/health` answers 404 "Not found.".
- The differences from the server: design spec section 6.
- The shared origin (spec 9.4): publish only trusted apps under the account, and never create a
  user-site repository named `easa-26.github.io` (its root could register a service worker that
  controls `/FMEA-Genco/`).
- Publishing (spec 7.1, 7.2, 7.4, 11.4): `.github/workflows/pages.yml` ("Publish browser
  edition") publishes to `gh-pages` only after the tests, the parity check and the data guard
  pass. Old program files are kept for 7 days. After the switch-over, re-run only runs on `main`:
  re-running an older run of `feature/browser-edition` would publish its old build at `/try/`
  again.

## 5. PDF (PDF owner)

- ReportLab platypus, `BaseDocTemplate`, fonts registered from `backend/assets/fonts` as
  `Sans`, `Sans-Bold`, `Sans-Italic`, `Sans-BoldItalic` (Liberation Sans), embedded as subsets.
  Selectable text; no screenshots. No default Helvetica/Times references (drawings and tables set
  the font explicitly).
- Symbol fallback: a character missing from Liberation Sans that exists in the standard
  **ZapfDingbats** font (✓ ✔ ✗ ✘ ★ …) is drawn in ZapfDingbats (a standard, non-embedded PDF font).
  Characters in neither (⚠ ☐ CJK emoji) print as empty boxes (see 7).
- Page templates: `cover` A4 portrait (no header/footer); `a4` A4 portrait; `a3` A3 landscape.
  Margins: top 20 mm, bottom 16 mm, sides 15 mm (A4) / 12 mm (A3); every body frame has the same
  height. Every non-cover page: header "FMEA Report · <station>" (station whitespace collapsed;
  just "FMEA Report" when blank; shortened with "…" to fit one line; 7.5 pt muted, left, with a
  hairline under it) and footer "Page X of Y" (right). Page numbers count the cover. Use a
  NumberedCanvas; take page size from the canvas per page (doc.width/pagesize stay A4 in mixed
  documents).
- White, print-friendly pages with restrained blue: primary `#1A5A9A`, headings ink `#0A2340`,
  body ink `#1F2933`, muted `#5B6770`; table header fill `#1E6FBF` with white bold text, zebra
  `#F4F8FC`, hairlines `#D5E1EC` (inner grid), **rule `#A9BFD4`** (table
  outline, lines between merged groups, legend rules).
- Body table text: 8 pt on A4 pages, 7.5 pt on A3 analysis pages.
- Order:
  1. **Cover** — port `design-preview/front_page_preview.py` exactly (approved design, verified
     pixel-identical): gradient, motif, "ALCM - Maintenance Strategy" + pulse icon, TNB GENCO logo card
     (`backend/assets/tnb-genco-logo.png`), 3-line title, "Station : <station>",
     "Date of Analysis : <analysis_date_text>", blank white PREPARED BY / APPROVED BY cards (never
     filled). Very long values step the detail text down from 13 pt to 9 pt and are shortened with
     "…" only if they still do not fit above the cards; a word wider than the value column is broken
     between characters. Normal names render exactly as approved.
  2. **Introduction** (A4) — "Introduction"; "Failure Details" table with columns from
     `FAILURE_DETAILS_LABELS` (UOIR ID, Title, Faulty Date, UOIR ID Date, Corrective Action (CA),
     Preventive Action (PA), Equipment), one row per `failure_details` entry, long/multiline text
     wrapped (keep `\n` as line breaks), header repeated; then "Team Members" table (No, Name, Staff
     No, Section). Empty lists show "No failure details were found in the workbook." / "No team
     members were found in the workbook."
  3. For each section in `report.analyses` (one per analysis tab, 3.6 order) a page pair; a tab that
     covers several UOIRs gets one pair, headed with all its IDs:
     - **A3 landscape** page: "Analysis: FMEA Analysis", then aligned key/value rows "UOIR ID : <ids>"
       ("901, 902"), "Title : <title>", one "Note : <text>" row per note; then the full `analysis` table: every
       column (header text exactly as in the workbook) and every row, in order. Body 7.5 pt, header
       bold 7.5 pt, header repeated on continuation pages. No analysis -> "No analysis table was read
       from this tab."; no columns -> "The analysis worksheet has
       no table columns."; no rows -> header plus "The analysis worksheet has no data rows."
       - Column widths: flag columns (H, S, E, O, 1, 2, 3, H4, H5, S4) 16 pt and centred; No., New
         Task and Frequency centred; width hints for known columns (No. 24, Failure Mode 112, Failure
         Effect 132, RecommendedStrategy 64, Task 168, Frequency 48, Trade 54, KKS 90, New Task 34,
         Review task 78, Maintenance Plan No 62, Remark 100; others 70), text columns scaled to the
         frame. When extra columns make it narrower, each text column keeps at least 26 pt while there
         is room; with very many columns everything shrinks evenly and cell side padding is reduced
         (so 300+ columns still lay out, though unreadably).
       - Long tokens never overflow: break opportunities after `/ \ - _ . , ; : + |` and at
         lower→upper case or letter↔digit changes; a word only slightly too wide sets **that cell**
         up to 20 % smaller (7.5 -> 6 pt); a word wider still is broken between characters.
       - Header labels: a label taller than its share of 35 % of the page height is set smaller in
         that cell only (down to 4 pt) and shortened with "…" only if it still does not fit.
       - Merges: ranges are used as SPAN unless they overlap an earlier range or their covered cells
         hold text (then drawn unmerged, text never hidden). Rows joined by vertical merges form a
         band (shared zebra, rule line between bands). A merged group ≤ 40 % of the frame height moves
         to the next page intact; a larger group splits between rows with the value repeated on the
         next page followed by "(cont.)". An empty merged cell never shows "(cont.)". A one-row
         horizontal merge that fitted completely above a row split is not repeated below it.
       - A single row taller than a page (or the first row where it must be placed) splits inside the
         row at line boundaries; the identifying column(s) are repeated with "(cont.)" on the
         continuation (No. and Failure Mode in the analysis table; the first column in other
         tables). Merged text taller than an empty page -> that one group is drawn unmerged (text
         splits inside its row); later groups keep their merges.
     - **A4 portrait** page: "Analysis: FMEA Summary", "UOIR ID : <ids>", "Title : <title>"; summary
       None -> "No summary is available for this tab."; otherwise three cards in a row: Failure
       Mode, Maintenance Task, Task Executed (label + big number); section "Existing vs Revised" with
       sub-heading "Recommended Strategy": vector pie chart (reportlab.graphics, plain pie, white
       slice separators, a single slice drawn as a full disc, colours from `PieSlice.color`) with a
       legend table Strategy | Count | % for every slice and a final **Total** row (empty pie ->
       "No strategy values to chart."). When pie + legend would take more than 80 % of the page (in
       practice dozens of strategies) the pie is drawn first and a full-width legend follows,
       continuing on the next page with its header repeated; the headings stay with the pie and the
       first legend rows. Then the table Code | Strategy | Existing | New from `strategy_rows` (blank
       code shows "—"); section "Work-Centre Execution": table Work Centre | Total | Executed |
       Pending (none -> "No rows with New Task set to Yes or No."); under it one line per
       `not_counted` row ("Not counted: row 8 (OC, SYNMECH-A) — New Task blank.") and per duplicate
       ("Row 9 is identical to an earlier row and was counted once."). Keep the summary on one page
       when it fits; otherwise flow with repeated table headers.
  4. **Recommendation** (A4, starts on a new page, continuous): "Recommendation"; for each section a
     heading "UOIR ID <ids>: <title>" ("UOIR ID 901, 902: <title>"); for each group a sub-heading `group.heading` ("KKS not
     specified" when empty); table with a 2-row header: "Failure Mode" (spans both header rows) |
     "Recommendations" (spans Task and Frequency) / "Task" | "Frequency"; rows in order; header
     repeated on continuation pages; keep headings with the header + first 2 rows (CondPageBreak,
     capped at 80 % of the page), never orphan a heading. Do not force a page break per section. No
     groups -> "No recommendations for this tab."; no sections -> "No analysis tabs were found in the
     workbook." (blocked from export by `ANALYSIS_SHEET_NONE`). The Introduction's Failure Details keeps
     one row per UOIR sheet row; tab names are not printed.
- Escape `& < >` in Paragraph text; empty cells render empty.
- PDF metadata: title "Failure Mode Effect Analysis (FMEA) Report", subject = station with whitespace
  and newlines collapsed, creator "FMEA Report Generator".
- Performance guide: ~0.3 s for a normal report; about 6 ms per analysis row for very large tables.

## 6. Frontend (FRONTEND owner)

- React + Vite, **JavaScript** (JSX), plain CSS with design tokens (CSS variables), `recharts` for the
  pie (loaded lazily), `lucide-react` icons. No UI framework. Dev server proxies `/api` to
  `http://127.0.0.1:8000`; `npm run build` -> `frontend/dist` (base "/", no source maps). All fetches
  use `credentials: "same-origin"`. Requires Node 20.19+ / 22.12+ to build.
- The Pages build (4.3) uses `vite.pages.config.js` with `--mode pages` and writes
  `frontend/dist-pages/` (ignored by git). The base `/FMEA-Genco/` or `/FMEA-Genco/try/` comes from
  `FMEA_PAGES_BASE`. It uses an ES worker and `assetsInlineLimit: 0`, and adds the exact CSP meta
  of the design spec, referrer `same-origin` and robots `noindex`. Browser-edition code exists only
  behind `import.meta.env.MODE === 'pages'`. `tools/pages/check_default_build.py` keeps it out of
  `frontend/dist`, and `vite.config.js` is unchanged.
- A mock mode (`VITE_MOCK=1`, via `npm run dev:mock` which loads `frontend/.env.mock`) serves a
  SYNTHETIC report JSON from `src/mocks/` so screens can be built and checked without the backend.
  Mock code is only reachable behind `import.meta.env.DEV && VITE_MOCK === '1'`, so a production build
  never contains it. As in the real app the mock report lives only in page memory (a refresh starts
  again on Upload); only the mock sign-in is remembered in `sessionStorage`. Switches: `?mock_reset=1`,
  `?mock_signed_in=1`, `?mock_auth=databricks`, `?mock_outlook=0` (Outlook drafts not offered, so Export
  shows the mail-app fallback);
  passwords `wrong`/`locked`; upload names containing `error` (a report with blocking errors, including
  a section whose `analysis` is null and `ANALYSIS_HEADER_MISSING`, plus an acceptable error, to show
  both item states), `value-error` (a report whose only errors are acceptable: a blank Failure
  Effect, New Task "Done" and a blank Station, so it can be unblocked; checked before `error`), `no-tabs` (no analysis tabs:
  `ANALYSIS_SHEET_NONE`, empty sections), `broken` or `slow` (any other name gives the normal report,
  which has one two-ID section); Email recipients
  containing `outlook-fail` (502) or `outlook-busy` (429); `window.fmeaMock.expireSession()` (next
  request 401) and `window.fmeaMock.closeWorkbook()` (next preview/download/email 404, as after another
  tab). The mock answers `POST /api/report/email` with the same 200/400/404/409/429/501/502 replies
  as the server (it checks 404/409 before 501/400). If the model changes, regenerate `src/mocks/synthetic-report.json` and validate it
  against `backend/report/models.py`. `src/lib/report.js` holds the section helpers (`sectionLabel`:
  "901, 902"; `issuesForSection`: issues whose `sheet` is the section's `sheet_name`; `findSection`;
  `issueTarget` for "Show in table").
- Visual direction: IZ's Genco Project Theme, rebuilt in plain CSS (`frontend/src/styles/genco-theme.css`,
  imported first; `tokens.css` maps the app's own names onto it). A navy `#041225` frame (sidebar 256px
  + top bar 80px) round a gray-50 `#F9FAFB` canvas with a rounded top-left corner; white cards
  (rounded-2xl, hairline gray-100); electric blue `#0066FF` is the only accent; the current page in the
  sidebar has a 4px emerald `#34D399` bar, a soft electric glow and fill. Sidebar: TNB GENCO · TED
  brandmark, then the **product block** (`.gt-product`, padding 16px; theme guide section 6): a
  `.gt-product-head` row with the app icon `<AppIcon app="fmea">` in a 44px `.gt-product-icon` tile
  (12px radius, electric-400 at 10% fill, 1px inset ring electric-200 at 14%, icon electric-300
  `#7AB3FF` at 24px, decorative) and the name "FMEA Report" beside it (20px bold white), then the
  description "Failure Mode & Effects Analysis" underneath (14px medium, electric-100 at 80%). The
  sidebar is on every workspace page, so the icon is always in view and **no page repeats it** (the
  Upload page no longer shows it; outside the workspace it appears only on the sign-in screen and the
  loading splash). The sidebar foot names the team that runs this process: "Team" / "ALCM -
  Maintenance Strategy" (lucide `Users` icon).
  **Page titles live only in the top bar** (theme guide section 4, "Top bar"): pages have no heading
  of their own (no PageHeader, eyebrow or lead text; `PageHeader.jsx` is deleted). A page's buttons
  sit in a right-aligned action row at its top, `<div className="page-actions">` (`styles/flow.css`),
  with no heading in it.
  Status colours (Tailwind amber/red/green) only for warnings and errors, each with an icon + label
  (decorative exceptions, aria-hidden: the sign-in drawing's amber parts (crack, Detail A circle,
  leader and callout ring, crack origin, ROOT CAUSE FOUND stamp, and the GENERATE flash on submit),
  and the loading screens' ghost report, which flashes one row amber).
  Light mode only (the theme's dark values live in genco-theme.css but nothing switches them on).
  Motion: only short entrances (0.2–0.35s) plus the functional spinner, upload progress and row
  flash; the sign-in page's blueprint drawing (the gear draws itself once, then the failure story
  loops slowly every 16s, beach marks ripple softly from the crack origin, and the GENERATE arrow
  flashes once on each submit); the loading and error screens have the theme's slow animated background
  (drifting glows, meshing gears along the bottom and, from 640px wide, a ghost report page building
  itself in the top-right corner); all decorative; all of it stops under prefers-reduced-motion (the
  drawing and the report page then show complete). The Front Page cover preview and the strategy
  colours keep the PDF's own palette. Font: system UI sans; the sign-in page alone uses Barlow
  Condensed (app name, "Sign in") and JetBrains Mono (everything else), self-hosted
  (`src/styles/fonts.css`, `src/assets/fonts/`, imported by `main.jsx` before `login-blueprint.css`)
  in every build, with system fallbacks. The page scrolls in the window. Must work down to 1280px wide and
  degrade sensibly on tablet (≤ 1100px: the sidebar becomes a drawer; hidden when closed, focus moves
  to Close, Escape/Close/backdrop return focus to the menu button).
- Accessibility as built: keyboard focus ring electric-500 `#1A75FF` on light surfaces and electric-400
  `#3D8FFF` on the navy frame; muted text gray-500 `#6B7280` (≥ 4.5:1 on white and gray-50; gray-600
  on tinted fills); a section's error/warning status in the sidebar uses icons with labels, not colour alone; the pie is
  not a keyboard stop and carries an `aria-label` listing every slice; "Sign in" is the sign-in page's
  only h1, and in the workspace the top bar's page title (`h1#page-title`) is every page's only h1
  (cards use h2). Disabled buttons use the theme's 60% fade (disabled controls are exempt from WCAG
  contrast); the reason beside a disabled Next button (red-700) stays at ≥ 4.5:1 and is linked to the
  button with `aria-describedby`. Scrolling tables take keyboard focus (`tabIndex` 0) with a label:
  the Failure Details / Team Members scrollers (`role="region"`, "Failure Details table" / "Team
  Members table"), the analysis table scroller ("FMEA Analysis table for UOIR ID <ids>", e.g. "… for UOIR ID 901, 902") and the
  Workbook data tab panel.
- Screens / flow: **Sign in** -> workspace with stepper **Upload Excel → Review Data → Preview Report → Export PDF**,
  then the **Report complete** screen after Finish. `nav.step` is `'upload' | 'review' | 'preview' |
  'export' | 'done'`. After a successful upload the app **stays on Upload** (the file card offers
  Proceed); it never jumps to Review Data by itself.
  - Sign in: the theme's split on navy as an engineering blueprint (the FMEA counterpart of FM.ai's
    "spreadsheet terminal"; `LoginScreen.jsx`, `BlueprintDrawing.jsx`, `styles/login-blueprint.css`).
    Fits one window at 100% zoom from 1024px wide (padding and gaps follow the window height; the
    drawing takes the height left). Left (1024px and up): app badge (icon + "Failure Mode & Effects
    Analysis"), "FMEA Report" (app name, "Report" in the accent colour), tagline "Upload. Verify.
    Export." after a drafting-compass icon, the drawing (a frame with zones A–L and 1–6: a 12-tooth
    gear technical drawing, a fatigue crack, Detail A — fatigue origin with beach marks, GENERATE into
    a report stamped ROOT CAUSE FOUND; the GENERATE arrow flashes on each submit), and three feature
    cells (Upload Excel worksheets · Run data checks · Preview and export the report). TNB GENCO · TED
    logo per the theme guide's logo standard (as in FM.ai; no "Developed by" label): from 640px wide,
    top right of the sign-in panel in a 40px row level with the app badge, height
    clamp(1.5rem, 4vh, 2.25rem); on phones, centred 24px under the form at 32px. Team credit per the
    theme guide: "Built by EASA ↗" (only "EASA" and its arrow link to https://gencodev.tnb.com.my/easa/,
    new tab; screen readers hear "(opens in a new tab)"), bottom right of the sign-in panel in its bottom
    padding, right-aligned with the logo; centred under the card on phones. Right: the card as a
    dark title block ("FMEA Report" + "Failure Mode & Effects Analysis", "Sign in",
    "Use the account given to you by your ALCM administrator."); username/password; plain error messages
    (empty fields, 401, 429); skipped entirely when `/api/auth/me` returns `auth_mode: "databricks"`
    (no Sign out button; "Signed in with Databricks"). Any 401 from a signed-in call returns to sign-in
    with a "Session ended" notice. Footer: "Nothing is saved — cleared when you leave."
  - `features` comes from `/api/auth/me` and `/api/auth/login` (`App.jsx`; `outlook_email` is true only
    when the server sends exactly `true`) and flows App -> Workspace -> ExportView.
  - Workspace lifecycle: one-time use as in 4.1 (discard on mount behind "Preparing your workspace…",
    discard on `pagehide`, reload on a back/forward-cache `pageshow`, 404 -> Upload with the "Workbook
    closed" notice).
  - Shell: navy sidebar (brand, product block with the app icon, stepper, section nav: **Data
    Checks**, Front Page, Introduction, Analysis (one entry per analysis tab), Recommendation; at the bottom the team
    "ALCM - Maintenance Strategy"). The stepper's steps open directly once a workbook is read. Top
    bar (`TopBar` props: heading, report, counts, user, authMode, onMenu, onShowChecks, onSignOut):
    menu button (tablet), the **page title** `h1#page-title` (`.gt-topbar-title`, 24px bold white;
    `tabIndex` -1, focused from script only, no focus ring) with the **subtitle** under it
    (`.gt-topbar-subtitle`, 14px, electric-100 at 80%), each one line cut with "…" and the full text
    in a tooltip; status chips (n errors / n warnings, or "Ready to export"; each opens Data Checks; the counts are
    of open issues only, accepted ones are left out),
    and at the right the **signed-in user** (avatar initial, name, "Signed in" or "Signed in with
    Databricks") with **Sign out** (local mode only). The former "workbook file" block (file name,
    station · date) is gone: the file name is in the Step 2 and Step 3 subtitles. At ≤ 820px the
    title drops to 20px, the chips move to a second row (row 1: menu, title, user) and the user's
    name and status line are visually hidden (kept for screen readers); at ≤ 640px Sign out becomes
    an icon button with its label as accessible name. There is **no Export or Upload another button
    in the top bar**: exporting is step 4. (`Sidebar` props: report, counts, nav, sectionKey,
    uploadBusy, onStep, onSection, onClose; `sectionKey` is the selected section's tab name. Each
    Analysis entry shows the tab's IDs ("901, 902") and title, with an error or warning marker from
    the issues whose `sheet` is that tab; its tooltip is "<tab name>: <title>", or just the tab name
    when the title is blank. No tab-name caption is shown.)
  - Page titles and subtitles: `pageHeading(nav, report)` (`src/lib/pageHeading.js`) gives
    `{ title, subtitle }` for the page on screen; Workspace passes it to `TopBar` as `heading`.

    | Page (`nav`) | Title (the page's h1) | Subtitle |
    |---|---|---|
    | `'upload'`, and any other step but `'done'` while no report is open (also "Preparing your workspace…") | "Upload the FMEA workbook" | "Step 1 of 4 · Upload Excel" |
    | `'review'`, Data Checks (and any section not listed below) | "Review data" | "Step 2 of 4 · What was read from <source_filename>" |
    | `'review'`, `front` | "Front Page" | "Report section · The cover of the report, as it will appear on the first page of the PDF" |
    | `'review'`, `intro` | "Introduction" | "Report section · Failure details and the analysis team, exactly as written in the workbook" |
    | `'review'`, `analysis` | "Analysis" | "Report section · The FMEA Analysis table and FMEA Summary counts for each analysis tab" |
    | `'review'`, `recommendation` | "Recommendation" | "Report section · Maintenance tasks for each analysis tab, grouped by Equipment and KKS" |
    | `'preview'` | "Preview report" | "Step 3 of 4 · <pdf_filename>, exactly as it will be exported" |
    | `'export'` | "Export PDF" | "Step 4 of 4 · Download the finished report, or email it" |
    | `'done'` with no report | "Report complete" | "The workbook and report have been cleared from the app" |

    While the workspace is being prepared the title is "Upload the FMEA workbook" with no subtitle;
    when it could not be prepared, "Workspace not ready" with no subtitle.
  - Focus after a page change: Workspace watches the page key (step, plus the section on Review
    Data) and compares it with the last page shown (so React's development double run of effects
    is not a page change, and the first page of the visit is left alone). Back / Next, Proceed,
    Finish and the like live inside the page they leave, so the pressed button disappears with it;
    when focus has fallen to `<body>`, it moves to `#page-title` (`preventScroll`), which screen
    readers read out. Focus that the new page placed itself (the Upload card's buttons; the Analysis
    table's scroller after **Show in table**) or that is still on a desktop sidebar link stays.
    Picking a step or section in the **tablet drawer** closes it and moves focus to `#page-title`.
  - Stray file drops: Workspace listens for `dragover` and `drop` on `window`. For a drag that
    carries files (`dataTransfer.types` includes `Files`) outside `.dropzone` (the upload card
    handles its own events) it calls `preventDefault` and sets `dropEffect = 'none'`, so the cursor
    shows "no drop" and the browser never opens the file, leaves the page or discards the open
    workbook (4.1). Other drags (e.g. text into the Recipients box) are left alone.
  - Step navigation (`src/components/StepNav.jsx`, styles in `styles/flow.css`), in the page's
    right-aligned `page-actions` row at the top of each page: `back` = secondary "← <step name>"
    (aria-label "Back to <step name>"), `next` = primary "<step name> →" (aria-label "Next: <step
    name>"), disabled with a visible `reason` beside it. At ≤ 640px the row spans the width with Back
    at the left and Next at the right. `ReviewStepNav` (same file; props counts, onBack, onNext) is
    the Step 2 pair, used by **every Review Data page**: Data Checks, Front Page, Introduction,
    Analysis and Recommendation (Workspace passes `counts`, `onBack` and `onNext` to each).

    | Step | Back | Next |
    |---|---|---|
    | 1 Upload Excel | none | "Proceed to Review Data" on the file card |
    | 2 Review Data (Data Checks and every report section) | "Upload Workbook" (to Upload, which shows the file card) | "Preview Report"; disabled with "Fix n errors to preview" (n = open errors; also disabled while `report.can_export` is false) |
    | 3 Preview Report | "Review Data" (to Data Checks) | "Export PDF Report"; disabled with "Fix n errors to export" when `can_export` is false |
    | 4 Export PDF | "Preview Report" (disabled while the report is being cleared) | none; "Upload another" and (when `can_export`) "Finish" at the bottom right |

  - Upload (`UploadView` props: report, upload, notice, onFile, onCancel, onDismissError,
    onDismissNotice, onContinue, onRemove): no heading and no app icon in the page (title and
    subtitle in the top bar, the icon in the sidebar product block) and no action row (Proceed is on
    the file card). A note at the top (`ShieldCheck` icon): "Nothing is saved in this app. Your
    workbook and report are cleared when you sign out or close this page." One card:
    - no report: drag-and-drop zone + "Browse files"; client checks `~$` lock files, `.xls` (save as
      .xlsx), other extensions, empty files and size (hard-coded 20 MB in `src/api/client.js`, see 7);
    - uploading: progress, Cancel, then a "reading workbook" state;
    - report open: the **file card replaces the drop area** in the same card: "Workbook uploaded",
      the file name, "station · date · n UOIRs" (distinct UOIR IDs on the UOIR sheet; plus "n errors" when there are any), **Remove**
      (secondary, lucide `Trash2`; "Removing…" while it runs; awaits `onRemove`, a failure shows a
      "Not removed" alert and keeps the report) and **Proceed to Review Data** (primary, described by
      the file name and meta). Dropping a file on the card then only shows the note "Remove the
      current workbook first to upload a different one." (every drag is `preventDefault`ed, so the
      browser never opens the file and leaves the page; drops outside the card: see "Stray drops").

    Errors from the API show above the card. Focus: Proceed after a successful upload, "Browse files"
    after Cancel, a failed upload or a removal, Remove after a failed removal. The "What the workbook
    needs" card stays below. Its analysis line is titled "Analysis tabs named by UOIR ID": "Named like
    'UOIR ID 123 - Title of the UOIR'. A tab that covers several UOIRs lists every ID after 'UOIR ID',
    separated by spaces, commas or &: 'UOIR ID 123 124 - Title' or 'UOIR ID 123,124,125'. Excel allows
    31 characters, so shorten the title part if needed." followed by the required columns. The "Workbook closed" notice (4.1) shows here until dismissed or a new
    upload starts.
  - Review Data (`ChecksView` props: report, counts, onShowInTable, onBack, onNext): no heading
    (top bar: "Review data" / "Step 2 of 4 · What was read from <source_filename>"); the
    `page-actions` row with Back / Next; four fact cards (Station, Date of Analysis, UOIRs =
    `report.uoir_ids.length`, Team members) with **no sheet or cell captions**; "Ready to export" or "Export blocked" banner (no
    buttons inside it); groups "Must fix before export" (errors) and "Please check" (warnings), hidden
    when empty; "For
    information" (info) collapsed by default and hidden when empty; each item shows the message and
    location chips (sheet, row, column, cell) and, when it points into an analysis table, **Show in
    table** (opens the section whose `sheet_name` equals the issue's `sheet`, scrolls to the column
    and marks the row/cell; it stays on accepted items). UOIR sheet issues show here only; they do not mark an Analysis entry.
  - Review Data, accepting issues (`ChecksView`, `Workspace`; 3.10a, 4). `ChecksView` also takes
    `onAcceptance(ids, accepted)`, `acceptanceBusy` and `onWorkbookClosed`; `counts` are of open
    issues (`openIssues(report.issues)` in `lib/report.js` drops accepted ones; every `counts`
    consumer follows: top-bar chips, sidebar badge and step detail, Next reasons, Export's warnings
    alert, the Upload card, section counts and markers). Groups, in order: "Must fix before export"
    (errors not accepted), "Please check" (warnings not accepted), "For information" (collapsed),
    and **"Accepted"** (accepted errors and warnings in report order, collapsed by default, showing
    its count). Items are keyed by `issue.id`. An acceptable item that is not accepted has an
    **Accept** button (accessible name "Accept: " + the start of the message); an error that cannot
    be accepted shows the muted note "Fix this in the workbook"; an accepted item has **Undo**.
    "Must fix before export" has **Accept all** (accepts every acceptable error in the group; hidden
    when none is acceptable) and "Please check" has **Accept all**. The note "Accepted values go into
    the PDF exactly as they are in the workbook." shows in the Accepted group (also while collapsed)
    and under the error group when it has an Accept button. Banner ("N accepted" = accepted errors
    plus accepted warnings; its small label reads "Blocked" while blocked): open errors ->
    "Export blocked · N errors left", body "Fix them in the workbook, or accept the ones with an
    Accept button." (when at least one open error is acceptable) or the existing "Fix them in
    Excel, ..." text; no open errors but open warnings -> "Ready to export · N items worth
    checking" plus " · M accepted" when M > 0; no open errors or warnings but some accepted ->
    "Ready to export · M accepted" with the note as body; otherwise the existing banners.
    Every Accept, Accept all and Undo button is disabled while any acceptance request runs. Success:
    `Workspace.replaceReport(next)` sets the report only when `next.report_id` equals the current
    one and does not reset the page, section, tabs, focus or scroll (`applyReport` does). 404 or 409
    -> `onWorkbookClosed` ("Workbook closed", 4.1); 400 -> the message in an alert, nothing changes.
    Focus: after Accept it moves to the next item's Accept button in the same group, else that
    group's heading, else the Accepted toggle; after Undo to the next item in Accepted, else the
    Accepted toggle, else (nothing left in Accepted) the Accept button of the item that went back.
  - Analysis table marks: a row whose issues are all accepted shows a neutral grey **"Accepted"**
    mark (tooltip "Accepted: <message>") instead of the red or amber one; a row with an open
    issue, including an accepted error plus an open warning, keeps the amber (or red) mark.
    The Preview and Export blocked lists (`BlockedByErrors`) list open errors only and say "or
    accept them on Data Checks" only when at least one open error is acceptable.
  - Review Data, **Workbook data** card (`src/components/WorkbookData.jsx`) below the checks: the
    data itself, **read-only** (user decision 2026-11-05: no editing in the app; the workbook stays
    the single source of truth), with the note "Read-only. To change anything, edit the workbook in
    Excel and upload it again." Tabs with counts: **Team Members** (Station, Date of Analysis, team
    table), **Failure Details** (table), **Analysis** (the tab's count is `report.analyses.length`; section
    selector, `SectionHeading` with the IDs and title, notes, "n rows · n columns", the analysis table
    with its Row column; no row focus). Empty states point to the checks above and end "The checks
    above say what to fix." ("No analysis tabs were found in the workbook." / "The analysis table
    could not be read from this tab."). No sheet or cell references in this card. The tab panel and the table scrollers
    take keyboard focus (labelled regions, see Accessibility). The Failure Details and Team Members
    tables come from `src/components/IntroTables.jsx`, shared with the Introduction section.
  - Report sections (no heading of their own: title and subtitle in the top bar, see "Page titles
    and subtitles"; the `page-actions` row holds `ReviewStepNav`): **Review Data names no sheet or
    cell** (user item 5; only a data-check message's location chips say where a problem is).
  - Front Page (`FrontPageView` props: report, counts, onBack, onNext): HTML rendition of the cover
    data (station, date, blank Prepared by / Approved by boxes) and an "On this page" card: Station
    and Date of Analysis show their value only ("Not found in the workbook" when blank), with **no
    "Team Member sheet, cell B2/B3" caption**; Prepared by / Approved by "Left blank for signatures"
    ("Signed on the printed or digital copy"); PDF file name ("Station and Date of Analysis").
  - Introduction (`IntroductionView` props: report, counts, onBack, onNext): Failure Details and Team
    Members tables (wrapping, multiline preserved; the shared `IntroTables.jsx`); the card meta is
    the count only ("n rows", "n members"), with **no "· UOIR sheet" / "· Team Member sheet"
    caption**.
  - Analysis (`AnalysisView` props: report, counts, section, onSelectSection, tab, onTab, focus,
    onShowChecks, onBack, onNext): `SectionSelector` (`src/components/SectionSelector.jsx`; one card
    per analysis tab with its IDs, title and counts; group label "Choose an analysis tab"; the card's
    tooltip is "<tab name>: <title>", no visible tab-name caption) and `SectionHeading`
    (`SectionHeading.jsx`: "UOIR ID 901, 902", title, equipment, issue counts). The selection is
    keyed by `sheet_name`. Empty states: "No analysis tabs were found in the workbook. See Data
    checks." and "The analysis table could not be read from this tab. See Data checks.". Tabs **FMEA Analysis**
    (notes above; full table with horizontal scroll, sticky header and an extra muted **Row** column with the Excel row number,
    not part of the report; merged cells via rowSpan/colSpan; cells drawn by header column so short or
    long `cells` lists never shift columns; merges outside the table ignored, others clipped, overlaps
    skipped; duplicate and warning rows marked) and **FMEA Summary** (3 cards; "Existing vs Revised"
    pie + legend with counts & % + strategy table, same colours, standard zero rows muted;
    "Work-Centre Execution" table; not-counted/duplicate notes; empty states when `summary` is None or
    the pie is empty).
  - Recommendation (`RecommendationView` props: report, counts, section, onSelectSection, tab, onTab,
    onBack, onNext): `SectionSelector` (recommendation variant); tabs **New Task = Yes** and **New Task = No**, plus **New Task not
    set** only when such rows exist. "Not set" holds **every row whose new_task is not "yes" or "no"**
    (blank, invalid or unexpected), so each row is in exactly one tab; rows there are tagged "NSM · not
    required", "Blank" or "Not Yes or No: "<value>"". Switching to a section without such rows falls back
    to the Yes tab. A filter with no rows says "No rows in this analysis tab have New Task = Yes." (likewise
    "… = No.", and "Every row in this analysis tab has New Task set."). Groups with `heading`; table Failure Mode | Recommendations (Task, Frequency) with
    the Row column. Tabs are view filters only ("Tabs only filter this view. The PDF lists every row.").
  - DOM ids and keys: React keys use `sheet_name`; ids that were built from a UOIR ID (the summary
    cards' headings and their `aria-labelledby`) come from `useId()`, because tab names and joined IDs
    contain spaces. Screen texts that said "this UOIR" / "every UOIR" about analysis or
    recommendations say "this tab" / "every analysis tab" (SummaryPanel, RecommendationView,
    ExportView, page subtitles, ErrorBoundary). The Export "PDF contents" card reads "3 analysis tabs
    (7 UOIRs): FMEA Analysis on A3 landscape and FMEA Summary on A4" and "Tasks grouped by Equipment
    and KKS for every analysis tab".
  - Preview (`PreviewView` props: report, counts, onShowChecks, onBack, onNext, onWorkbookClosed):
    no heading (the top bar's subtitle carries the PDF's file name); the `page-actions` row with
    Back / Next; **view only**, with no download or Export button on this step (user request: the
    PDF is downloaded once, on Export). First `GET /api/report/pdf?download=0` with fetch, abandoning the body once the
    headers arrive, so 409/500 show as plain messages; then `<iframe>` on the preview address (served
    from the PDF cache) with `#toolbar=0&navpanes=0` appended (`viewOnly`: added once, after any
    existing fragment, never when a `toolbar=` is already there), which asks the browser's PDF viewer
    to hide its toolbar with the download and print buttons (a viewer that ignores the parameters
    still shows it). A strip above the frame: "Preview only. Download or email the PDF in the next
    step.", **Reload** and **Open in new tab** (the same view-only address). Hint under it: "If the
    preview stays blank, your browser may not show PDFs inside the page. Use “Open in new tab”
    instead." Shows a "Preview blocked" state listing the errors instead when `can_export` is false.
    A 404 -> "Workbook closed" (4.1).
  - Export (`ExportView` props: report, counts, features, delivered, onDelivered, onShowChecks,
    onBack, onWorkbookClosed, onUploadAnother, onFinish): no heading (top bar: "Export PDF" / "Step 4
    of 4 · Download the finished report, or email it"); the `page-actions` row holds Back "Preview
    Report" only (the former "Preview first" button and the top bar's auto-start download are gone).
    **Download PDF** via `fetch('/api/report/pdf?download=1')` -> blob -> `<a download=pdf_filename>`,
    so a failure shows a clear message instead of a JSON page; "Preparing PDF…", then "The PDF was
    saved by your browser. Check your Downloads folder." and "Download again"; "Try again" after a
    failure; "Export blocked" state when `can_export` is false. A 404 -> "Workbook closed" (4.1).
    - **Delivered** (`delivered`, kept by Workspace, not by the Export view): set through
      `onDelivered` after a successful download, a "Send via Outlook" email or the mail-app fallback;
      it survives Back to Preview and Next again, and is reset whenever the report changes
      (`applyReport`: a new upload, Remove, Upload another, Finish, "Workbook closed").
    - **Leaving** (`leaving` = `'finish' | 'upload' | null`, kept by ExportView): while Finish or
      Upload another is clearing the report, Download, Back and the email form (input read-only,
      Send and "…instead" buttons disabled) are locked as well as both bottom buttons, so nothing new
      starts.
    - A request still running when the report was cleared can come back "workbook closed" after the
      Export page is gone; it is ignored then (the view tracks whether it is still mounted), so the
      next screen never shows a stray "Workbook closed" notice.
  - Export, **Email the PDF (optional)** card (under the download card, only when
    `report.can_export`): "(optional)" in the card title; a text input labelled "Recipients"
    (label/for, hint "Enter at least one address to send. Separate several with a semicolon." linked
    by `aria-describedby`; it also says why the button is disabled, since a disabled button cannot
    take focus), and one button chosen by `features.outlook_email`, **disabled until something is
    typed** (and while working or leaving); the browser check is
    `parseRecipients(to, { required: true })`:
    - true: "Send via Outlook" (lucide `Mail` icon); card text "Opens a new email in Outlook with the
      PDF attached and the recipients filled in. Nothing is sent until you press Send in Outlook.";
      working state "Opening Outlook…"; success alert "Outlook opened a new email with <pdf_filename>
      attached. Check it, then press Send in Outlook."; error alert with the server message; on 502
      or 501 the alert also has a "Download PDF & open email instead" button (the fallback below).
    - false: "Download PDF & open email"; card text "This computer can't attach the PDF to a new email
      automatically. The PDF is downloaded and a new email opens with the recipients filled in; attach
      the PDF, then press Send."; the click opens the `mailto:` link (4.2) straight away (while it
      still counts as the user's action), then downloads the PDF ("Downloading PDF…"); success alert
      "A new email opened in your mail app and <pdf_filename> was saved to your Downloads folder. The
      PDF is not attached yet: attach it to the email, then press Send."
    The recipient check of 4.2 runs in the browser first (`src/lib/email.js`); a bad address marks the
    input `aria-invalid` and points it at the error. Status messages sit in an `aria-live="polite"`
    region. A 404 -> "Workbook closed".
  - Export, bottom right: **Upload another** (secondary, lucide `Upload`; always shown, also when
    export is blocked) and **Finish** (primary, lucide `CircleCheck`; **only when `can_export`**:
    with blocking errors there is no finished report to complete, so the row offers Upload another
    only, and it acts straight away). Both are disabled while a download or email is running. If the
    report can be exported and the PDF was not yet delivered (`delivered` false: neither downloaded
    nor emailed for this report), the first click shows a "Not saved yet" warning: "The PDF hasn't
    been downloaded or emailed yet. When you continue, the report is cleared and can't be opened
    again." with "Finish anyway" / "Upload another anyway" (focused) and Cancel (focus back to the
    button); the warning closes by itself once the PDF is delivered. Then "Finishing…" / "Clearing
    the report…" while `onFinish` / `onUploadAnother` discard the workbook (4.1; the page is
    `leaving`, above); a failure shows a "Not cleared" alert and keeps the report. Upload another ->
    empty Upload step; Finish -> Report complete.
  - Report complete (`src/views/CompleteView.jsx`, step `'done'`, prop onStartNew): no heading of
    its own (top bar: "Report complete" / "The workbook and report have been cleared from the app");
    one card (`aria-label` "Report complete") with a check icon, "Upload the next workbook whenever
    you're ready." (it does not repeat the subtitle) and **Start a new report** (to Upload). The user
    stays signed in. Focus moves to the top bar's title (the Finish button is gone; "Focus after a
    page change").
  - Error messages: server `detail` strings are shown when plain; otherwise per-status fallbacks,
    including 502/503/504 ("The FMEA service is not available right now…") and network failures.
  - **ErrorBoundary** (`src/components/ErrorBoundary.jsx`): a "section" boundary around the content
    area shows a plain "This part of the report could not be shown" message (sidebar and top bar keep
    working; it resets when the section (its `sheet_name`) or tab changes); an outer "page" boundary offers
    "Reload the page". Details go to the console only.
  - Loading, empty ("Upload a workbook to begin"), error and success states everywhere. No technical
    jargon, no raw JSON, no stack traces.

## 7. Open change requests (not decided; current behaviour stays until the owner decides)

| Area | Request | Current behaviour |
|---|---|---|
| Parser 3.5 | Should `ROWS_AFTER_BLANK_ROW` be an error for UOIR rows (a whole UOIR is left out of Failure Details)? | warning |
| Mapping | Move the Team Member label words ("station", "date of analysis") into `mapping.py` | constant `_TEAM_LABELS` in `builder.py` |
| Mapping / summary | Distinct fallback colours for unknown and extra `R-` strategy codes | all share `#c3c2b7` |
| PDF fonts | Embed a symbol-capable font (e.g. a DejaVu Sans subset) or formally allow non-embedded ZapfDingbats | ZapfDingbats fallback; other symbols print as boxes |
| API / frontend | Expose `max_upload_mb` to the browser (e.g. in `/api/auth/me`) | frontend hard-codes 20 MB |
| API | Lightweight PDF readiness check (`HEAD /api/report/pdf` or a status endpoint) | frontend GETs and abandons the body |
| API | Force `Secure` cookies automatically in databricks mode | depends on `COOKIE_SECURE` (true in app.yaml) |
| API | Concurrency limit (semaphore) for parsing/rendering per process, taken before the body is read | signed-in users trusted; parallel uploads each hold up to `MAX_UPLOAD_MB` in memory |
| Tests (owner) | Starlette 1.6 deprecates `TestClient` with httpx; pin a compatible client before upgrading | warning only |
| Frontend | Trap focus in the open tablet drawer; more room in the top bar at 1280px; sidebar UOIR links from Recommendation stay in Recommendation | not done |
| Parser | Two-row analysis headers (group header above sub-headers) | not supported; sub-header row read as data (blank-value errors) |
| Email | Keep checking "Send via Outlook" against real classic Outlook installs (introduction above the default signature, Outlook's "another program is accessing" security prompt) | 2026-11-05: on a PC with classic Outlook, test drafts opened with the PDF attached; the script now also checks the attachment twice and discards a half-made email (4.2). With the new Outlook (2026-11-04) the draft is refused by Windows (DCOM 10010) and the app offers the mail-app fallback, which cannot attach the PDF |
| API / frontend | Tie the report to the page that uploaded it (e.g. a report id checked by preview, download and email), so a stale tab can never get another tab's PDF | one report per browser session: opening a second tab closes the first tab's workbook, but if the second tab then uploads, a not-refreshed first tab's Preview/Export/Email serve the second tab's workbook. On the public site (4.3) each tab has its own engine and report, so this cannot happen there. |

## Change log

- **2026-12-20 — Browser edition on the public link.** (User request; the design is
  `docs/superpowers/specs/2026-12-15-browser-edition-design.md`.) The public site runs the whole
  app inside the visitor's browser (Pyodide in a Web Worker), with the same features, screens and
  server answers, and nothing stored.
  - 1: new files and folders (`api/upload_rules.py`, `api/report_rules.py`, `browser/dispatch.py`,
    `tools/pages/`, `.github/workflows/pages.yml`, `src/engine/`, `vite.pages.config.js`,
    `src/styles/fonts.css`); the `.gitignore` sentence now names browser-edition outputs; the
    `render.yaml` line now names the spare server copy.
  - 2: the moved names of `upload_rules` and `report_rules` (move only; re-exported under the same
    names) and `class BrowserEngine`.
  - 4.1: on the public site tabs are independent.
  - 4.3 (new): the browser edition (transport, sign-in gate, marker, lifecycle, PDF and email,
    shared origin, publishing).
  - 6: the Pages build; the sign-in fonts are self-hosted in every build.
  - 7: the stale-tab row notes that the public site cannot have this problem.

- **2026-11-07 — Accepting issues.** (User request; the design is
  `docs/superpowers/specs/2026-11-07-accept-issues-design.md`.) Engineers can accept value errors
  on Data Checks (Accept, Accept all, Undo; an "Accepted" group) and mark warnings as checked; the
  accepted values go into the PDF as written, and the PDF looks normal. Acceptance lasts for this
  upload only.
  - 3.4: text in B3 that is not a date is kept as typed in `analysis_date_text`. 3.6:
    `ANALYSIS_SHEET_NONE` is raised whenever the UOIR header was found, even with every UOIR ID blank.
  - 3.10, new 3.10a, 3.12: `Issue.id` / `acceptable` / `accepted`, `Report.report_id`;
    `can_export` = no error that is not accepted; `ACCEPTABLE_ERROR_CODES`; the all-blank-row
    exception; an "Acceptable" column in the code catalogue.
  - 4, 4.1: `POST /api/report/issues/acceptance` (404/409/400 refusals); the PDF and email 409
    `error_count` counts open errors only; the PDF cache is kept across acceptance changes.
  - 6: Data Checks groups, buttons, note and banners; open-issue counts everywhere; Next gated on
    `can_export`; grey "Accepted" mark in the analysis table; mock `value-error` variant.

- **2026-11-06 — Misspelled analysis tab names warn.** (User request after the final review of the
  analysis-per-tab change.) `UOIR_ID_NOT_READ` now also looks in the names of every unused sheet
  (`SHEET_NOT_USED` ones included), so a misspelled tab such as `UIOR ID 902 - Pump` or
  `FMEA UOIR ID 902` gives a warning naming that sheet instead of only the `ANALYSIS_SHEET_MISSING`
  info note. A sheet without such a number keeps the info notes.
- **2026-11-06 — Analysis per tab: one analysis section per "UOIR ID ..." worksheet tab.**
  (User request; the design is `docs/superpowers/specs/2026-11-06-analysis-per-tab-design.md`.)
  - A tab name can list several UOIR IDs (`UOIR ID 901 902 - Title`, `UOIR ID 901,902,903`,
    `UOIR ID 901, 902 & 903`); the tab covers all of them. FMEA Analysis, FMEA Summary and
    Recommendation have one section per **tab**, not per UOIR ID. Failure Details and the Introduction
    still have one row per UOIR sheet row. A UOIR that no tab names is only an info note.
  - Model: `Report.uoirs` / `UoirSection` are replaced by `Report.uoir_ids` (distinct UOIR sheet
    IDs) and `Report.analyses` (`AnalysisSection`: `sheet_name`, `uoir_ids`, `title`, `equipment`, ...).
  - 3.1, 3.3, 3.6: every analysis tab is read and checked, hidden, unlisted or sharing an ID; a tab
    for an ID not on the UOIR sheet is included with a warning. A heading shows all the tab's IDs.
    Title: single-UOIR tab = UOIR sheet Title, then B1 when B1 counts as a title (not inside the
    analysis table), then the name fragment; any other tab = B1 when it counts, then the first listed
    Title, then the fragment. Equipment is the union over the tab's listed UOIRs. Sections follow the
    UOIR sheet order, tabs with no listed ID last.
  - 3.12 codes. Removed: `ANALYSIS_SHEET_AMBIGUOUS` and the same-ID title tie-break (the 7 row).
    Changed: `ANALYSIS_SHEET_MISSING` is now **info** (a listed ID named by no tab);
    `ANALYSIS_SHEET_UNLISTED` now says the tab is included. New: `ANALYSIS_SHEET_NONE` (error, no
    analysis tab at all), `ANALYSIS_SHEET_NAME_UNREADABLE` (warning, a sheet starting "UOIR" that is not
    read as an analysis tab, replacing `SHEET_NOT_USED` for it), `UOIR_ID_NOT_READ` (warning) and
    `UOIR_IN_SEVERAL_TABS` (warning). `ANALYSIS_TITLE_CELL_MISMATCH` is for single-UOIR tabs only;
    `ANALYSIS_SHEET_TITLE_MISMATCH` compares the fragment with B1 and every covered UOIR Title.
    `ROWS_AFTER_BLANK_ROW` on the UOIR sheet now says "not in Failure Details".
  - 5: one Analysis + Summary page pair per tab, headed "UOIR ID : 901, 902"; Recommendation has one
    heading per tab; new empty-state texts say "this tab" / "No analysis tabs were found...".
  - 6: screens use `report.analyses`; the selection is keyed by `sheet_name`; `UoirSelector` /
    `UoirHeading` became `SectionSelector` / `SectionHeading`; views take `section` /
    `onSelectSection`; issues match a section by `issue.sheet`; UOIR sheet issues show in Data Checks only.
    Sidebar entries and selector cards carry the tooltip "<tab name>: <title>" and no visible tab-name
    caption. Counts: "UOIRs" = `report.uoir_ids.length`, "Analysis" = `report.analyses.length`. Page
    subtitles, empty states and the Upload and Export texts say "analysis tab". The mock server has
    three upload variants by file name: normal (one two-ID section), `error` (blocking errors) and
    `no-tabs` (no analysis tabs).
- **2026-11-05 — design pass: app icon in the sidebar, page titles in the top bar; review fixes.**
  (User request. The design pass is design only, nothing works differently; it follows IZ's theme
  guide, sections 3, 4 "Top bar", 6 product block and 11 "Using it". The review fixes follow an
  earlier review of the step-by-step flow below.)
  - 6 sidebar: the product block shows `<AppIcon app="fmea">` in a 44px tile (12px radius,
    electric-400 at 10%, 1px inset ring electric-200 at 14%, icon electric-300 `#7AB3FF` at 24px)
    beside "FMEA Report" (20px bold white, the user's chosen name), with "Failure Mode & Effects
    Analysis" (14px medium, electric-100 at 80%) underneath; `.gt-product` padding 16px; new
    `.gt-product-head` / `.gt-product-icon` in `genco-theme.css`. The icon left the Upload page.
  - 6 top bar: the page title (`h1#page-title`, the page's only h1) and subtitle from
    `src/lib/pageHeading.js` replace the "workbook file" block; the file name is now in the Step 2
    and Step 3 subtitles. `TopBar` takes `heading`. `PageHeader.jsx` is deleted: pages have no
    heading, eyebrow or lead text, and their buttons sit in a right-aligned `page-actions` row
    (`styles/flow.css`).
  - Review fixes. 6 flow: `ReviewStepNav` gives Back / Next on every Review Data page (Data Checks,
    Front Page, Introduction, Analysis, Recommendation); Workspace focuses `#page-title` after a step
    or section change when focus fell to `<body>`; window-level `dragover` / `drop` are
    `preventDefault`ed outside `.dropzone`, so a stray dropped file no longer navigates away and
    discards the workbook (4.1).
  - 6 Export: `delivered` (downloaded or emailed) moved to Workspace (survives Back / Next, reset on
    a new report; props `delivered` / `onDelivered`); `leaving` (Finish / Upload another running)
    lifted into ExportView and locks Download, the email form and Back; a late "workbook closed"
    reply after the view is gone is ignored; Finish is hidden when export is blocked (Upload another
    only); recipient hint "Enter at least one address to send. Separate several with a semicolon."
  - 6 Review Data (item 5, no sheet or cell naming): the Front Page "Team Member sheet, cell B2/B3"
    captions and the Introduction "· UOIR sheet" / "· Team Member sheet" captions are removed. The
    Workbook data tab panel and the table scrollers take keyboard focus (labelled regions).
    `CompleteView` has no heading (its title is in the top bar) and no longer repeats the subtitle.
- **2026-11-05 — step-by-step flow, top bar user, read-only Workbook data, Send via Outlook.**
  (User request; numbers are the user's items.)
  - 6 shell: the top bar's "Upload another" and locked **Export PDF** button are gone; the signed-in
    user and Sign out moved there from the sidebar (1). The sidebar foot now names the team, "ALCM -
    Maintenance Strategy", which left the brand block (15). `TopBar` / `Sidebar` props changed.
  - 6 flow: `StepNav` Back / Next on every step (7, 8, 10); after an upload the app stays on Upload,
    and the card shows the file with **Remove** (trash can) and **Proceed to Review Data** in place
    of the drop area (4). The Upload sub-text is removed (3); the one-time-use note is now "Nothing is
    saved in this app. Your workbook and report are cleared when you sign out or close this page.",
    with matching sign-in footer wording (2).
  - 6 Review Data: fact cards lose their sheet/cell captions (5); new read-only **Workbook data**
    card with Team Members / Failure Details / Analysis tabs (6; user decided read-only, no editing);
    the banner's "Preview report" and the header's "Review the report" buttons are removed (7).
    `IntroTables.jsx` shares the Introduction tables.
  - 6 Preview: view only; no Export/download button, and `#toolbar=0&navpanes=0` asks the PDF viewer
    to hide its toolbar (9); Reload / Open in new tab moved to a strip above the frame.
  - 6 Export: Back only ("Preview first" and the auto-start download removed) (10); "Email the PDF
    (optional)" (11); "Open in Outlook" renamed **Send via Outlook** and disabled until a recipient
    is typed; it still only opens the email, the user presses Send (13; user decision); browser
    `parseRecipients(…, { required: true })` and "Enter at least one email address."; the mail-app
    fallback says plainly that the PDF must be attached by hand (12). New **Upload another** /
    **Finish** with a "Not saved yet" check, and the **Report complete** screen (`CompleteView`, step
    `'done'`); the user stays signed in (14; user decided Finish clears the report).
  - 4.2 (12): the "PDF not attached" email came from the mail-link fallback while the new Outlook was
    in use; the classic-Outlook draft attached it. The PowerShell script now checks
    `Attachments.Count` after `Attachments.Add` and again after the introduction, and on any failure
    closes the draft with `Close(1)` (olDiscard, never saved) before exiting 1 (502). Tests in
    `test_mail_outlook.py`. 4: `DELETE /api/workbook` is also used by Upload another and Finish
    (4.1). 7: the Outlook row updated.
- **2026-11-04 — Email the PDF works with the new Outlook (mail-app fallback).**
  - Real test: on a PC with the "New Outlook" toggle on, the Outlook draft failed after ~34 s
    (CO_E_SERVER_EXEC_FAILURE; the new Outlook cannot be automated).
  - `classic_outlook_ready()` (registry: Outlook.Application class registered, UseNewOutlook != 1)
    now gates `features.outlook_email` unless `OUTLOOK_EMAIL=on`; checked on every request.
  - When drafts are not offered, the Export card shows "Download PDF & open email" (mailto: link
    + PDF download, 4.2/5) instead of a note; a 502/501 from "Open in Outlook" offers the same
    fallback. 501 message reworded.
- **2026-11-04 — review fixes for one-time use and Email the PDF.**
  - Security: `LocalOnlyMiddleware` (local-only Host and Origin check, 403) when the app runs only
    for this computer; `create_app(extra_local_hosts=...)` for tests.
  - 4.1: an upload still being read keeps nothing when the workbook is discarded, a newer upload
    starts or the browser disconnects (409); `pagehide` discards only when the page holds a report
    or an upload; a workspace that fails to draw discards at once.
  - 4.2: apostrophes allowed in addresses; the browser check gives the server's exact rules and
    messages (Unicode C*/Z* refused, no extra trimming) and sends the list joined with `";"`.
  - 3.11 / tests: the sample-like workbook's rows were changed so none of its counts match a real
    workbook; remaining real-looking fragments (a KKS unit range, a date, a UOIR ID, a user folder
    path) were replaced in tests. The PowerShell parse check moved out of the test suite to
    `tools/check_outlook_script.py`.

- **2026-11-04 — one-time use, Email the PDF, real data removed.**
  - 4.1 (new): no database; the workbook is read in memory and never saved; the frontend no longer
    restores the report with `GET /api/report` but calls `DELETE /api/workbook` when the workspace
    opens and on `pagehide` (keepalive), reloads on a back/forward-cache `pageshow`, and turns a 404
    from preview/download/email into the "Workbook closed" notice. Sign-in footer and Upload note
    say so.
  - 4.2 (new): optional "Email the PDF" on the Export step opens a new classic-Outlook email (Display,
    never Send) through PowerShell COM automation, local Windows only; `OUTLOOK_EMAIL`
    (auto/on/off, app.yaml off); `features.outlook_email` in `/api/auth/me` and `/api/auth/login`;
    `POST /api/report/email`; `backend/mail/outlook.py`; `create_app(outlook=...)`. The PDF is copied
    to a temporary folder only while Outlook attaches it.
  - 1, 3.11, tests: the real sample workbook (its path and its expected values) is gone. Tests use the
    SYNTHETIC sample-like workbook (`--variant sample`), which never skips; `FMEA_SAMPLE_WORKBOOK` now
    only drives the opt-in value-free smoke test `test_local_workbook_smoke.py`. Work-centre codes in
    tests and examples are SYN* codes.
  - 6: mock switches `?mock_outlook=0`, `outlook-fail`/`outlook-busy` recipients and
    `window.fmeaMock.closeWorkbook()`; `?mock_report` removed (the mock no longer keeps a report).

- **2026-11-04 — Date of Analysis taken as written.** Removed the `DATE_OF_ANALYSIS_BEFORE_FAULT`
  warning: Date of Analysis comes from `B3` on Team Member and is not compared with the fault dates
  (user decision). B3 blank / not a date are still errors. Sample workbook now has no issues.
- **2026-09-17 — final verification fixes.** Pre-filled whole numbers in the No. column below an
  analysis table are no longer collected as notes; tests no longer hold a real staff number;
  README.md may document the initial development account (password-location test updated).
- **2026-09-17 — as-built update after component builds and adversarial reviews.**
  - Added `README.md` (setup, workbook rules, calculations, messages, PDF, deployment, security,
    limitations) and made the contract describe the accepted implementation.
  - 1–2: layout lists the modules actually built (`api/services.py`, `api/upload.py`, PDF modules,
    `ErrorBoundary`, review test files); `WorkbookOpenError` lives in `excel/reader.py`;
    `make_pdf_filename` trims `_`; `create_app` test keyword arguments and the services interface;
    `server_options`. The 3.11 check is syntactic only.
  - 3.1: `FORMULA_NO_VALUE` found by an XML scan; `keep_links=False`; only used sheets read.
  - 3.2: zero-padding only for whole numbers, sign before the padding.
  - 3.2a (new): merged-cell carry rule — carry down only within the same column from a merge that
    starts on a data row, applied to Team Member, UOIR and analysis rows; `MERGED_CELLS_CARRIED` only
    for real carries.
  - 3.4/3.5/3.7: new warning `ROWS_AFTER_BLANK_ROW` with its thresholds; header-missing behaviour;
    UOIR IDs keyed without leading zeros; first non-blank Title used and named in
    `UOIR_DUPLICATE_ID_CONFLICT`; Excel datetimes keep their time in the text.
  - 3.6: title checks skipped when the Title is blank; `B1` check skipped when `B1` is inside the
    table; info `SHEET_NOT_USED` for extra same-ID tabs; `ANALYSIS_SHEET_TITLE_MISMATCH` only for a
    single candidate.
  - 3.7/3.8: `summary` None on missing/duplicate headers, all zeros on `ANALYSIS_NO_ROWS`; issue
    granularity; one-line header in `REQUIRED_VALUE_BLANK`.
  - 3.9: heading rule for blank KKS/equipment. 3.10: issue sort key. 3.12 (new): issue catalogue.
  - 4: extra plain responses (400 no file / upload incomplete, 422, 404 unknown API path, 401 wording
    per mode, default messages); 64 KB body limit (413); per-client sign-in ceiling (50 / 5 min) and
    `Retry-After`; hashed limiter keys; `filename*` in `Content-Disposition`; failed uploads keep the
    previous report; databricks per-user session cap (5); `proxy_headers` only in databricks mode;
    Windows Selector event loop, `server_header=False`; static-file path safety, top-level dist files,
    `/assets` 404, `index.html` no-cache; docs disabled; invalid `SESSION_COOKIE_NAME` fails at startup.
  - 5: rule colour `#A9BFD4`; ZapfDingbats symbol fallback; per-cell shrink (≤ 20 %); header shrink
    to 4 pt then ellipsis; column width floor and padding shrink; pie-then-legend for long legends
    and legend Total row; single-row split repeats identifying columns with "(cont.)"; unmerged
    fallback for merged text taller than a page; no repeat of completed one-row merges; no "(cont.)"
    on empty merged cells; "KKS not specified"; empty-section messages; header ellipsis and cover
    station fallback; metadata subject collapsed; render lock.
  - 6: Data Checks section, Row column, Preview fetch-then-iframe, Export via blob, top-bar Export
    behaviour, "New Task not set" tab includes invalid/unexpected values, ErrorBoundary,
    accessibility fixes (focus ring, faint token, status icons, pie tab stops, tablet drawer),
    502/503/504 messages, mock-mode script and switches.
  - 7 (new): open change requests collected from builders and reviewers.
  - Example messages outside 3.11 now use SYNTHETIC values. 3.11 (the real-workbook expectations
    asserted by `test_excel_sample_workbook.py`) is unchanged.
