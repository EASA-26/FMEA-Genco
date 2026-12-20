# FMEA Report browser edition — design

**Date:** 2026-12-15. **Status:** Draft, revised after three reviews (decision fidelity,
technical accuracy, public-repository safety). Decisions D1–D12 are approved (section 2); the
five items in section 13 wait for the user. File and line references are to the repository at
commit `fcebf11`.
**Branch:** `feature/browser-edition`, in its own git worktree outside the project folder (11.1).
The root of the public site changes only when that branch is merged into `main` with the user's
approval. The test copy at `/FMEA-Genco/try/` is published from the branch only after the user
says yes (D8).

All examples are SYNTHETIC. No real workbook, station, plant, person or password appears here.

**Summary.** The public link `https://easa-26.github.io/FMEA-Genco/` today forwards to a Render
server that the corporate web proxy blocks. The browser edition turns that link into the app
itself. The existing Python core runs unchanged inside the visitor's browser tab: the workbook
reader, the checks, Accept/Undo and the PDF renderer. It runs in Pyodide (Python compiled to
WebAssembly) inside a background Web Worker. GitHub Pages only hands out program files.

The workbook, the report and the PDF never leave the PC and are never stored. The only thing the
page keeps is a small sign-in marker for its open tabs (the time of the last action, no workbook
data), which goes when the tab is closed or the user signs out. The screens, wording and
behaviour stay as they are, apart from the differences listed in section 6.

The local run, Databricks and the committed `frontend/dist` keep working as today (D12). Two
deliberate changes reach them, and neither changes a feature, a message or a screen: the sign-in
fonts are served by the app itself instead of Google Fonts (D6), and three server modules get a
move-only refactor (1.4).

**Goal, in the user's terms.** Engineers on the company network open the same public link, sign
in on the same blueprint page and get the same report and PDF as today. Nobody else, with or
without the link, can reach anyone's files, because no file is ever sent anywhere.

---

## 1. Background

### 1.1 Why

- The corporate web proxy blocks `onrender.com`, so colleagues cannot reach the Render app.
- `github.io` is reachable through the proxy. Probes on 2026-12-15 confirmed `.wasm`, `.zip`,
  `.whl`, `.mjs` and `.json` files from `github.io` arrive with the right MIME types. A
  `github.io`-hosted Pyodide also loaded and ran its packages in a Chromium browser on the company
  network.

### 1.2 What exists today

| Piece | Today |
|---|---|
| Public link | `easa-26.github.io/FMEA-Genco/`, published from the `gh-pages` branch (commit `eb05aa5`): `index.html` and `404.html` forward to `https://fmea-genco.onrender.com/`, plus `.nojekyll`. |
| Render service | `render.yaml`: `branch: main` (line 12), `OUTLOOK_EMAIL=off` (37-39), `SESSION_IDLE_MINUTES=60` (40-41), `MAX_UPLOAD_MB=20` (42-43). Redeploys on every push to `main`. |
| Local run | `python app.py` / `start-app.bat` serve the committed `frontend/dist` (base `/`, `frontend/vite.config.js:15,24`) with the Outlook draft available (`OUTLOOK_EMAIL` defaults to `auto`, `backend/settings.py:60`). `start-app.bat` first rebuilds `frontend/dist` with the default Vite config when the frontend sources are newer (`start-app.bat:36-60`). |
| Databricks | `app.yaml` runs `python app.py` (`app.yaml:9`) on a `frontend/dist` built beforehand (`app.yaml:4-5`), with `AUTH_MODE=databricks` (`:18-19`) and `OUTLOOK_EMAIL=off` (`:36-37`). |
| Sign-in fonts | Every build loads Barlow Condensed and JetBrains Mono from Google Fonts (`frontend/index.html:11-15`). |
| Feasibility | Pyodide 314.0.8 (CPython 3.14.2) ran the core unchanged under Node on a Windows PC. Report data was identical on 3 synthetic workbooks. One 10-page PDF was content-identical: the decompressed content streams, font subsets and logo match; only the compressed `/Length` and `CreationDate` differ. |

### 1.3 Constraint (D1, the user's hard rule)

Features, functionality and UI do not change. The app stays public. No uploaded or generated data
is stored anywhere, and there is no database. Nobody with the link can access anyone's files.

The sign-in marker of 4.4 holds no workbook, report or PDF data: only a format number and the
time of the last action.

### 1.4 Non-goals

- No new features. No JavaScript rewrite of the core.
- No automatic email attachment on the public site (the mail-app path stays as on Render, D5).
- No offline mode and no service worker.
- No change in behaviour for `python app.py`, `start-app.bat`, Databricks or the committed
  `frontend/dist` (D12). Exactly two deliberate changes reach them; neither changes a feature,
  a message or a screen:
  1. **Self-hosted fonts in every build** (D6, 4.5). The local run, Databricks, the committed
     `frontend/dist` and the public site all serve the sign-in fonts themselves: one code path,
     and no request to Google from any build. The font files and `@font-face` rules are the ones
     Google serves today, so the page looks as it does now wherever Google Fonts loads. Where a
     network blocks Google Fonts, the sign-in page now shows its designed fonts instead of the
     system fallback.
  2. **Move-only refactor of three server modules** (4.1). Helpers move out of
     `backend/api/upload.py`, `backend/api/routes_report.py` and `backend/main.py` into two
     FastAPI-free modules, and the old modules import them back under the same names. Every
     response stays the same, and the existing tests pass unchanged.

  `frontend/dist` is rebuilt with the normal build and committed, as usual. The browser-edition
  code is left out of it (4.3), and `tools/pages/check_default_build.py` fails CI if any of it is
  found there (7.1).

---

## 2. Decisions

The user approved these in chat. They are not reopened here. The "Decision" column gives every
approved clause. The last column names the sections that carry each one out, with the few
implementation choices the design had to make.

| # | Decision (approved) | Rationale | Carried out in |
|---|---|---|---|
| D1 | Run the existing Python core (`backend/excel`, `report`, `pdf`, `config`, `settings.py`, `sessions/store.py`, `api/services.py`) unchanged in the browser, with Pyodide in a Web Worker, self-hosted on `easa-26.github.io`. No JavaScript rewrite. | Same code means the same results. A JS rewrite was estimated at 46–76 days, with visible PDF differences. | 4.1 dispatcher, 4.2 worker. The core is bundled from an allowlist of git-tracked files only (4.2). |
| D2 | Keep the blueprint sign-in page, with a new password used only for the public site; never reuse the Render password. The check is a gate, not a lock, and the README says so plainly. The hash is made on the user's own PC with `tools/hash_password.py` and goes into a GitHub Actions repository variable. The build refuses the default development hash and refuses to publish without a hash. The user does the GitHub steps in the GitHub web pages, guided. | A static site cannot keep a secret. Confidentiality comes from the data never leaving the browser. | 4.4 gate; 7.1 publish checks (also refuses the development password); 9.1; 9.6 README; 11.2 guided steps. Variable name `FMEA_PAGES_PASSWORD_HASH`. |
| D3 | Keep Render as a spare until the browser edition is proven on the user's PC. Then the user deletes the service, and `render.yaml` and the README Render section go. | Lets users fall back while the new edition is checked. | 11.5 (also the `render.yaml` line in `docs/CONTRACT.md`). |
| D4 | Each tab keeps its own workbook. One sign-in covers all tabs of the site, with the 60-minute idle sign-out. Signing in in one tab never closes another tab's workbook. | Per-tab engines; the same sign-in experience as today. | 4.4: the marker is kept per tab in `sessionStorage` and shared between the site's open tabs over a `BroadcastChannel`. After every tab of the site is closed, a new tab asks for sign-in again (section 6). |
| D5 | Email on the public site works as on Render today: download the PDF and open a `mailto:` with recipients, subject and body. The local run keeps the Outlook draft. | A web page cannot drive classic Outlook. | `outlook_email: false` (4.4); the email route answers 501, as on Render (4.1). |
| D6 | Self-host the sign-in fonts (Barlow Condensed 700, JetBrains Mono 400/500/600/700), downloaded once with the user's approval (open licence). No visual change. | The page may only talk to its own site (D11). | 4.5. **Scope, set by this design:** every build (local run, Databricks, the committed `frontend/dist` and the public site) self-hosts them: one code path, no Google dependency anywhere. This and the move-only refactor of D12 are the only deliberate changes to the server builds (1.4). |
| D7 | Publish on every push to `main`, only after tests, the parity check and the data-safety guard pass. On any failure nothing is published and the site stays on the last good version. No uploaded or generated Excel/PDF may ever reach the repo or the site. Publish from the `gh-pages` branch. Keep the previous version's hashed files for a few days. Build on a feature branch; nothing goes live until it is merged with the user's approval. | Same rhythm as Render, with gates. | 7.1 workflow, 7.2 data guard, 7.3 `.gitignore`, 7.4 retention (7 days). The `/try/` test copy is asked for separately (D8). |
| D8 | During the build, a test copy at `/FMEA-Genco/try/` (asked before its first publish) while the root keeps forwarding to Render. `/try/` is public, holds no data and is behind the sign-in. The user tests it in Chrome and Edge with a real workbook that stays on the PC. Then switch the root and remove `/try/`, then switch Render off. README public-site section; `docs/CONTRACT.md` updated. | Users are never left without a working link. | 10.5 acceptance, 11.2–11.5; README text 9.6; `docs/CONTRACT.md` changes 14. |
| D9 | Must work in Chrome, Edge and Firefox. Firefox's PDF viewer ignores `toolbar=0`, as today. Automated full-flow tests in all three. | Most users are on Chrome; Edge and Firefox are also in use. | 10.4: Google Chrome and Microsoft Edge through Playwright's `chrome` and `msedge` channels, and Playwright's own Firefox build. |
| D10 | Same messages as today. Engine load failure shows the existing "The workspace could not be prepared" screen. Crash or out-of-memory restarts the engine and shows the existing generic error. Remove, Cancel or a new upload while busy terminates the worker and starts a fresh one immediately. Idle 60 min shows "Your session has ended. Please sign in again.". The engine downloads during sign-in; the opening workspace preparation waits for it, and "Preparing your workspace…" covers the rest. | No new screens or wording. | 4.2 lifecycle, 4.4 idle rule, section 8. A Cancel before the workbook reaches the engine needs no reset, because the worker holds nothing yet (4.3, `engineUpload` step 4). |
| D11 | CSP allows only the site itself: the page may only talk to its own site. The worker inherits the page CSP through a `blob:` bootstrap. No service worker, IndexedDB, Cache Storage or Pyodide IDBFS. Only a namespaced sign-in marker (a signed-in flag plus the last-activity time, no workbook data), cleared at sign-out. The worker is replaced on Remove, Finish, Upload another, sign-out and idle wipe, which releases its WebAssembly memory. `robots` noindex. | Privacy can be enforced and checked, not just promised. | 4.2 bootstrap, 4.4 marker, 4.6 CSP, 9.2 storage. The marker lives in `sessionStorage`, so it also goes when the tab is closed. The idle wipe runs on a timer (every 60 s and on `visibilitychange`) and leaves the screen as it is until the next action (4.4). Remove, Finish, Upload another and the idle wipe replace the worker only if it ever received workbook bytes; one that never did holds nothing to release (4.2). |
| D12 | `python app.py`, `start-app.bat`, Databricks (`app.yaml`) and the committed `frontend/dist` keep working exactly as today. | Other deployments are not affected. | 1.4, 4.1, 4.3, 4.6. **Two deliberate changes reach these builds; neither changes a feature, a message or a screen:** the self-hosted fonts (D6) and a move-only refactor of the server modules `upload.py`, `routes_report.py` and `main.py` (same names re-exported; existing tests unchanged). `frontend/vite.config.js` stays byte-identical. Browser-edition code is guarded by `import.meta.env.MODE === 'pages'`, so the default build drops it, and `check_default_build.py` fails CI if it does not (7.1). `frontend/dist` is rebuilt and committed as usual. |

---

## 3. Overview

```
 Browser tab (easa-26.github.io/FMEA-Genco/)                            GitHub Pages
 ┌──────────────────────────────────────────────────────────────┐      (static files only)
 │ React app (unchanged screens)                                │  GET index.html, assets/*,
 │   └─ src/api/client.js ── MODE === 'pages' branch ────────┐  │  engine/*, gate.json
 │                                                           │  │ ◄──────────────────────
 │ src/engine/browserServer.js  (in-page "server")          ◄┘  │  (no POST, no /api,
 │   - route table → Response objects (same status/detail)      │   never workbook data)
 │   - sign-in gate (scrypt, gate.json), lockout per tab        │
 │   - sign-in marker in sessionStorage; idle timer             │ ◄──► other open tabs of the
 │   - PDF Blob cache + one object URL                          │      site (BroadcastChannel:
 │ src/engine/engineHost.js  (worker lifecycle, generation)     │      sign-in, sign-out,
 │        │ postMessage (ArrayBuffer transferred)               │      last-activity time)
 │        ▼                                                     │
 │ Web Worker (module; blob: bootstrap → dynamic import())      │
 │   Pyodide 314.0.8 + pinned wheels (same site)                │
 │   core JSON (Python) + assets JSON (fonts, logo)             │
 │   backend/browser/dispatch.py → BrowserEngine                │
 │     → existing core: build_report, SessionStore,             │
 │       render_pdf, services                                   │
 └──────────────────────────────────────────────────────────────┘
```

| Piece | What it does | Section |
|---|---|---|
| `backend/browser/dispatch.py` (`BrowserEngine`) | Answers the server's report routes as plain calls on the unchanged core, with the same statuses and messages | 4.1 |
| `frontend/src/engine/engine.worker.js`, `installCore.js` | Start Pyodide from files on the same site, install the core, run one call at a time | 4.2 |
| `frontend/src/engine/engineHost.js` | Worker lifecycle: start, reset, restart after a crash, idle release | 4.2 |
| `frontend/src/engine/browserServer.js`, `buildInputs.js` | In-page answers to `client.js`'s `/api` calls as real `Response` objects; `buildInputs.js` holds the Vite-only inputs, so Node unit tests can load the rest | 4.3 |
| `frontend/src/engine/gate.js` and the sign-in marker | Password check against `gate.json`, per-tab lockout, sign-in shared between open tabs | 4.4 |
| `frontend/vite.pages.config.js`, `tools/pages/`, `.github/workflows/pages.yml` | Pages build, tests, parity check, data guard and publish to `gh-pages` | 4.6, 7 |

---

## 4. Architecture

### 4.1 Python dispatcher

**Where.** A new package `backend/browser/` (`__init__.py`, `dispatch.py`) holds the class
`BrowserEngine`.
- It imports no FastAPI, Starlette or python-multipart, so it can be imported and tested in
  CPython and imported unchanged in Pyodide. A test proves this in a fresh Python process
  (`subprocess.run([sys.executable, '-c', ...])`) with those three blocked, because other tests in
  the same pytest run have already imported them (10.2).
- The server never imports it.
- Python 3.11 syntax, like the rest of the backend (`docs/CONTRACT.md:21`).

**Server modules touched by a move-only refactor.** Three server modules change:
`backend/api/upload.py`, `backend/api/routes_report.py` and `backend/main.py`. They serve the
local run, Databricks and Render, so this is recorded in 1.4 and D12 as a deliberate change to
the server builds, together with the self-hosted fonts (4.5). The change is a move only:
- Some helpers the dispatcher needs live in modules that import FastAPI, Starlette or
  python-multipart (`upload.py:18-20`, `routes_report.py:13-16`, `main.py:16-21`). They move into
  two new FastAPI-free modules.
- The old modules import them back under the same names. The server, every response and these
  existing test imports stay unchanged: `test_api_report.py:10-19`, `test_api_email.py:17-24`,
  `test_api_upload_discard.py:16`, `test_api_app.py:18`.

| New module | Moved from | Contents |
|---|---|---|
| `backend/api/upload_rules.py` | `upload.py:41-65` | `wrong_type_message`, `too_large_message`, `MSG_NO_FILE`, `MSG_INCOMPLETE`, `clean_filename`, `has_accepted_extension` |
| `backend/api/report_rules.py` | `routes_report.py:40-49`, `:164-168`, `:191-205`, `:244-246`; `main.py:46-47` | `MSG_UPLOAD_SUPERSEDED`, `MSG_EXPORT_BLOCKED`, `MSG_PDF_FAILED`, `MSG_EMAIL_UNAVAILABLE`, `MSG_SERVER_ERROR`, `MSG_BAD_REQUEST_FORMAT`, `AcceptanceRequest`, `EmailRequest`, `pdf_for_session` (the body of `_pdf_for_session`; `routes_report.py` keeps `_pdf_for_session = pdf_for_session`) |

- The Outlook messages stay in `routes_report.py`, since only the server uses them.
- `backend/sessions/store.py` is already FastAPI-free and is used as is. It holds
  `MSG_NO_REPORT` and the acceptance refusals (`store.py:29-34`).
- `backend/api/services.py` is also used as is.
- Every server message the browser edition answers with comes from these modules, from
  `backend/auth/service.py` (4.4) or from the 404 text "Not found." (`main.py:75`), never retyped. `test_browser_messages.py` (10.2) checks the JS
  copies against them, including `MSG_NO_REPORT` (`store.py:29`, used in reset answers) and
  `MSG_INCOMPLETE` (moved from `upload.py:53`, used for a file the page cannot read, 4.3).

**Interface.**

```python
class BrowserEngine:
    def __init__(self, *, max_upload_mb: int = 20, services: ReportServices | None = None) -> None
        # One SessionStore(idle_minutes=60, max_sessions=1) and one Session; expiry is never
        # checked here (store.get is never called): sign-in and idle live in the page (4.4).
    def warm_up(self) -> None                       # imports backend.report.builder and backend.pdf.render
    def load_workbook(self, filename: str, data: bytes) -> dict
    def get_report(self) -> dict
    def set_acceptance(self, body: str) -> dict     # body = the JSON text client.js sends
    def get_pdf(self, have_version: int | None) -> dict
    def email(self, body: str) -> dict
    def discard(self) -> dict
```

Every method returns a plain dict and never raises:
- `status` (int)
- `detail` (str, on errors)
- `error_count` (int, PDF 409 only)
- `json` (str: `report.model_dump_json()`, exactly as `routes_report.py:68-70` sends it)
- `pdf` (bytes) and `pdf_version` (int)
- `restart` (bool; true after `MemoryError` or `RecursionError`, see 8)

**`load_workbook`**: the steps of `routes_report.py:110-144` in the same order, with the checks
that `read_single_file` makes on the uploaded part (`upload.py:121-139`, `:198-204`) applied to
the given name and bytes. As on the server, `upload = store.begin_upload(session)` comes first
(`routes_report.py:116`), before the file is checked.

| Case, in checking order | Status | `detail` (source) |
|---|---|---|
| `clean_filename(filename)` is empty | 400 | `MSG_NO_FILE` (`upload.py:52`, `:125-127`, `:200-201`) |
| Extension is not `.xlsx` / `.xlsm` (`has_accepted_extension`, `ACCEPTED_EXTENSIONS` `mapping.py:18`) | 400 | `wrong_type_message(...)` = "Please upload an Excel workbook (.xlsx or .xlsm)." (`upload.py:41-43`, `:130-131`) |
| `len(data) > max_upload_mb * 1024 * 1024` | 413 | `too_large_message(...)` = "The file is larger than 20 MB. Please upload a smaller workbook." (`upload.py:46-49`, `:138-139`) |
| `services.build_report(data, name)` raises `WorkbookOpenError` | 400 | `services.open_error_message(exc)` (`services.py:26-52`, `routes_report.py:129-135`) |
| Any other exception | 500 | `MSG_SERVER_ERROR` "Something went wrong on the server. Please try again or contact support." (`routes_report.py:134`, `main.py:46`, `:270-277`) |
| `store.set_report(session, report, upload=upload)` returns False | 409 | `MSG_UPLOAD_SUPERSEDED` (`routes_report.py:40-43`, `:142-143`) |
| Success | 200 | `json` |

The server's `request.is_disconnected()` check (`routes_report.py:139-140`) has no counterpart
here: a Cancel is handled in the page, which replaces the worker (4.3).

**`set_acceptance`** (`routes_report.py:171-188`):

| Case | Status | `detail` |
|---|---|---|
| Body is not valid JSON, or fails `AcceptanceRequest.model_validate_json` | 422 | `MSG_BAD_REQUEST_FORMAT` (`main.py:47`, `:266-268`) |
| `store.update_issue_acceptance(...)` raises `AcceptanceError` | 404 / 409 / 400 | the store's message, checked in the store's order (`store.py:29-34`, `:219-234`) |
| Any other exception | 500 | `MSG_SERVER_ERROR` |
| Success | 200 | `json` of the returned copy; the PDF cache is kept (`store.py:203-244`) |

**`get_pdf(have_version)`** (`routes_report.py:191-238`) runs `pdf_for_session` on every call, so
the export gate is applied before the cache every time, even when the page already holds the
bytes.

| Case | Status | Payload |
|---|---|---|
| Rendering raised | 500 | `MSG_PDF_FAILED` (`routes_report.py:216-220`); nothing cached |
| No report | 404 | `MSG_NO_REPORT` "No workbook uploaded yet." (`store.py:29`, `routes_report.py:222-223`) |
| `can_export` false | 409 | `detail` = `MSG_EXPORT_BLOCKED`, `error_count` = `open_error_count(report.issues)` (`routes_report.py:224-228`, `models.py:218`) |
| Allowed | 200 | `pdf_version` = the store's `report_version`; `pdf` = the bytes, left out when `have_version == pdf_version` |

**`email(body)`** (`routes_report.py:249-258`):
- a body that fails `EmailRequest.model_validate_json` (`report_rules`, moved from
  `routes_report.py:244-246`) → 422 `MSG_BAD_REQUEST_FORMAT`;
- otherwise 501 `MSG_EMAIL_UNAVAILABLE`. Outlook is never available in a browser, which is
  exactly the server's answer on Render (`render.yaml:37-39`).
- The UI never calls it on this path (`ExportView.jsx:402`, `:107-108`).

**`get_report`** (`routes_report.py:156-161`):
- 404 `MSG_NO_REPORT`, or 200 `json`.
- Never called by the frontend; kept for parity.

**`discard`** (`routes_report.py:147-150`):
- `store.clear_report(session)`, then 204.

**Dropped, unreachable differences.** The two that come from FastAPI's request parsing (a
malformed JSON body before sign-in, other spellings of `download`) are listed in 4.3. One more is
in the upload checks: a file that is both of the wrong type and more than 1 MB over the size
limit gets 413 on the server, from its `Content-Length` (`upload.py:168-171`), and 400 here. It
cannot occur: the Upload step refuses both before calling the API
(`frontend/src/lib/upload.js:11-20`).

### 4.2 Engine worker

**Files** (all in `frontend/src/engine/`):

| File | Role |
|---|---|
| `engine.worker.js` | The module worker: starts Pyodide, installs the core, answers calls one at a time. |
| `installCore.js` | Writes the core and assets JSON into Pyodide's in-memory filesystem. Shared with the Node parity harness (10.3), so the harness tests the exact loading code. |
| `engineHost.js` | Main thread. Exports `createEngineHost({workerUrl, engine, WorkerImpl, now, maxUploadMb})`, which owns the bootstrap and the lifecycle below. |
| `buildInputs.js` | The only module with Vite-only inputs (below). |

**Vite-only inputs.** Node cannot resolve the `?worker&url` import or `__FMEA_ENGINE__` (a Vite
`define`), and `import.meta.env` is undefined there. Only `buildInputs.js` uses them:

```js
import workerPath from './engine.worker.js?worker&url';  // base-prefixed path of the built worker
const base = new URL(import.meta.env.BASE_URL, location.href);
export const workerUrl = new URL(workerPath, location.href).href;
export const engine = {                                   // __FMEA_ENGINE__ = engine-paths.json (4.6)
  indexURL: new URL(__FMEA_ENGINE__.py, base).href,       // engine/py-314.0.8-<12 hex>/
  coreURL: new URL(__FMEA_ENGINE__.core, base).href,      // engine/fmea-core-<12 hex>.json
  assetsURL: new URL(__FMEA_ENGINE__.assets, base).href,  // engine/fmea-assets-<12 hex>.json
  packages: __FMEA_ENGINE__.packages,
};
export const markerKey = {                                // sign-in marker key and channel name (4.4)
  '/FMEA-Genco/': 'fmea-genco.signin',
  '/FMEA-Genco/try/': 'fmea-genco-try.signin',
}[import.meta.env.BASE_URL];                              // the Pages build allows only these two bases (4.6)
```

- `client.js`'s browser branch (guard `import.meta.env.MODE === 'pages'`, 4.3) dynamically
  imports `buildInputs.js` and `browserServer.js` and calls `createBrowserServer` with these
  values (`workerUrl`, `engine`, `markerKey`), `WorkerImpl: Worker`,
  `maxUploadMb: MAX_UPLOAD_MB` (`client.js:13`) and the page's own dependencies (4.3, 4.4).
  `createBrowserServer` creates the host with
  `createEngineHost({workerUrl, engine, WorkerImpl, now, maxUploadMb})`.
- The Node unit tests (10.4) import `createEngineHost` and `createBrowserServer` directly, with a
  fake `WorkerImpl`, fake storage and an injected clock. `client.js` and `buildInputs.js` are
  never loaded in Node.

**How it starts (blob bootstrap, D11).**
- GitHub Pages sends no CSP header. A worker loaded from its own URL would take its CSP from its
  own (empty) response headers, so it would run with no CSP. `worker-src blob:` (4.6) refuses
  such a worker anyway.
- The host starts the worker from a one-line `blob:` script:

  ```js
  const src = 'import(' + JSON.stringify(workerUrl) + ').catch(() => postMessage({type: "failed"}));';
  const bootUrl = URL.createObjectURL(new Blob([src], {type: 'text/javascript'}));
  const worker = new WorkerImpl(bootUrl, {type: 'module', name: 'fmea-engine'});
  ```

- The import must be dynamic. A static `import` in a module worker's graph is fetched as
  destination "worker" and checked against `worker-src` (only `blob:`), so it is refused. A
  dynamic `import()` is checked against `script-src 'self'`.
- A `blob:` worker inherits the creating page's policy, so `connect-src 'self'` and the rest of
  4.6 apply inside the worker, where the workbook is processed.
- **`loaded` handshake.** `engine.worker.js` installs its message handler, then posts
  `{type: 'loaded'}` as its last top-level statement. The host posts `init` only after `loaded`:
  a message sent before the import settles has no handler and is lost.
- The blob URL is revoked at `loaded`, at `failed`, or at the worker's `error` event.
- **CSP violations are forwarded.** A violation inside a worker fires only on the worker's
  global, never on the page's `document`. So `engine.worker.js` adds
  `self.addEventListener('securitypolicyviolation', e => postMessage({type: 'csp', directive: e.effectiveDirective}))`.
  The host logs `console.error('[fmea-engine] CSP blocked: ' + directive)`, with no URL and no
  data, where the end-to-end tests collect it (10.4).

**What it loads**, only from the same site and never from PyPI, a CDN or `micropip`:

| Item | Source of the published copy |
|---|---|
| Pyodide 314.0.8 runtime: `pyodide.mjs`, `pyodide.asm.mjs`, `pyodide.asm.wasm`, `python_stdlib.zip` | npm tarball `pyodide-314.0.8.tgz` from registry.npmjs.org, checked against its npm `dist.integrity` (sha512). Its `pyodide-lock.json` is used only to generate `fmea-lock.json` and is not shipped. |
| Wheels from the Pyodide 314.0.8 lock: pillow 12.2.0, pydantic 2.12.5, pydantic-core 2.41.5, annotated-types 0.7.0, typing-extensions 4.15.0, typing-inspection 0.4.2, charset-normalizer 3.4.7 | `cdn.jsdelivr.net/pyodide/v314.0.8/full/<file_name>`, checked against the `sha256` in that version's `pyodide-lock.json` |
| Pure-Python wheels from PyPI: openpyxl 3.1.5, et_xmlfile 2.0.0, reportlab 4.5.1 | `files.pythonhosted.org`, checked against PyPI's `digests.sha256` for those exact files |
| `fmea-lock.json` | Generated by `tools/pages/build_core_bundle.py` (below) |
| Core: `fmea-core-<12 hex>.json` (the Python files) | Generated by `build_core_bundle.py` |
| Assets: `fmea-assets-<12 hex>.json` (the PDF fonts and logo) | Generated by `build_core_bundle.py` |

`tools/pages/engine-manifest.json` is the pin. It records every source URL and checksum, and the
sha256 of each of the 14 published engine files (4 runtime files and 10 wheels). These files are
downloaded in CI only, by `fetch_engine.py` into its cache folder (7.2, "Where tools write"):
never at runtime and never into git.

**`fmea-lock.json`.** Pyodide's 314.0.8 lock with `info` kept and `packages` cut to the 7 entries
above, copied unchanged, plus one entry for each PyPI wheel. The PyPI entries have the same
fields as Pyodide's own:

| Key (= `name`) | `imports` | `depends` |
|---|---|---|
| `openpyxl` | `["openpyxl"]` | `["et-xmlfile"]` |
| `et-xmlfile` | `["et_xmlfile"]` | `[]` |
| `reportlab` | `["reportlab"]` | `["pillow", "charset-normalizer"]` |

Each also has `version`, `file_name` (the wheel's file name), `sha256` (PyPI's digest),
`install_dir: "site"`, `package_type: "package"`, `unvendored_tests: false` and `tool: {}`. The
file is written with sorted keys and no spaces, so the same inputs always give the same bytes.

Not shipped: `micropip`, `packaging`, `lxml`, `pycryptodome`, and any other package. Pyodide 315
raises the minimum browser versions, so the edition stays on 314.0.8 until a deliberate upgrade.

**Files and folders (content-addressed, so they never change once published):**
- `engine/py-314.0.8-<12 hex>/` holds the 14 manifest files and `fmea-lock.json`. `<12 hex>` is
  the start of the sha256 of the canonical manifest (sorted keys, no spaces, UTF-8) followed by
  the bytes of `fmea-lock.json`. A change to either, including a change to the lock generator,
  gives a new folder.
- `engine/fmea-core-<12 hex>.json` holds the Python files and `engine/fmea-assets-<12 hex>.json`
  the PDF fonts and logo. Each `<12 hex>` is the start of the sha256 of that file itself.

**Core and assets as text, not an archive.** Both ship as JSON, not a `.zip`, so a deploy never
publishes a brand-new archive file (network filters may hold unfamiliar archives back). Both use
one shape: `files` holds UTF-8 text, `binary` holds base64.

```json
{ "v": 1, "files": { "backend/__init__.py": "<utf-8 text>", "...": "..." },
  "binary": { "backend/assets/fonts/LiberationSans-Regular.ttf": "<base64>", "...": "..." } }
```

The fonts and logo are kept apart from the Python. The four Liberation fonts are 1,649,980 bytes
(about 2.2 MB as base64), against about 0.23 MB of Python. Kept apart, a Python change makes
users download only the small core again, and the fonts are not added to the `gh-pages` history
on every change.

**Contents: an explicit allowlist of committed files.** `build_core_bundle.py` lists files with
`git ls-tree -r --name-only HEAD` and reads each one with `git show HEAD:<path>`, never from the
working tree:
- An untracked or ignored file is never seen: an engineer's workbook in the project folder, or the
  `__pycache__/` folders that the pytest steps create.
- Uncommitted edits never ship, and a bundle built on the PC equals CI's for the same commit.

| JSON | Files |
|---|---|
| Core (`files` only) | `backend/__init__.py` and `backend/settings.py`<br>`backend/api/__init__.py`, `services.py`, `upload_rules.py`, `report_rules.py`<br>`backend/browser/__init__.py`, `dispatch.py`<br>`backend/sessions/__init__.py`, `store.py`<br>every committed `*.py` directly in `backend/config/`, `backend/excel/`, `backend/report/`, `backend/pdf/` |
| Assets | `binary`: `backend/assets/fonts/LiberationSans-{Regular,Bold,Italic,BoldItalic}.ttf` and `backend/assets/tnb-genco-logo.png`<br>`files`: `backend/assets/fonts/LICENSE-LiberationFonts.txt` |

The builder refuses to run if:
- any other committed file is in `backend/config/`, `backend/excel/`, `backend/report/`,
  `backend/pdf/` or `backend/assets/` (a new data file must be added to the allowlist on
  purpose);
- an allowlisted file is missing from the commit.

It never includes `backend/main.py`, `backend/auth/`, `backend/mail/`,
`backend/api/routes_*.py`, `backend/api/upload.py` or `backend/tests/`.

**Other outputs of the builder.** It also writes `fmea-lock.json` (from the Pyodide lock in the
engine cache named by `--cache`) and `engine-paths.json`, which the Pages build reads (4.6):

```json
{ "py": "engine/py-314.0.8-<12 hex>/", "core": "engine/fmea-core-<12 hex>.json",
  "assets": "engine/fmea-assets-<12 hex>.json",
  "packages": ["pydantic", "pillow", "charset-normalizer", "openpyxl", "et-xmlfile", "reportlab"] }
```

All of its outputs go to its `--out` folder, by the rules in 7.2 ("Where tools write").

**Start-up sequence** (on `init`, which the host sends after `loaded`):
1. `import(indexURL + 'pyodide.mjs')`.
2. `loadPyodide({...})` with these options:
   - `indexURL`, `lockFileURL` (= `indexURL + 'fmea-lock.json'`), `packageBaseUrl` (= `indexURL`)
     and `stdLibURL` (= `indexURL + 'python_stdlib.zip'`), all absolute same-origin URLs passed
     in by the page (`engine`, above). `self.location` in a blob worker is the blob URL, so it is
     never used.
   - `packages`: `engine.packages`
     (`['pydantic', 'pillow', 'charset-normalizer', 'openpyxl', 'et-xmlfile', 'reportlab']`);
     their dependencies come from the lock.
   - `stdout`/`stderr`: functions that drop the text, so no workbook text reaches the console.
   - `env: {PYDANTIC_DISABLE_PLUGINS: '__all__'}`. This skips plugin scanning; no plugins are
     shipped.
   - Package integrity checking stays on (the loader's default), so every wheel is checked against
     `fmea-lock.json`.
3. `fetch(coreURL)` and `fetch(assetsURL)`. The SHA-256 of each response (`crypto.subtle.digest`)
   must start with the 12 hex characters in its name; otherwise start-up fails.
4. `installCore(pyodide, [core, assets])`:
   - writes every file of both into Pyodide's in-memory filesystem under `/fmea/` with the same
     layout (`binary` entries decoded from base64), so `ASSETS_DIR` resolves
     (`settings.py:14-16`);
   - puts `/fmea` first on `sys.path`;
   - runs `from backend.browser.dispatch import BrowserEngine`, creates the one instance
     `BrowserEngine(max_upload_mb=maxUploadMb)` (20) and calls its `warm_up()`.
5. Post `{type: 'ready'}`. Any failure posts `{type: 'failed'}`.

The parity harness (10.3) runs the same `loadPyodide` options and `installCore.js` under Node. It
passes every path with forward slashes (`C:/...`), because backslash paths broke `loadPackage` on
Windows in the feasibility run.

Nothing is mounted from IndexedDB (no IDBFS), and nothing is written outside the in-memory
filesystem.

**Message protocol.**

| Direction | Message |
|---|---|
| worker → page | `{type: 'loaded'}`: the module has run and its message handler is installed. If the module cannot be imported, the bootstrap posts `{type: 'failed'}` instead. |
| page → worker | `{type: 'init', config: {indexURL, lockFileURL, packageBaseUrl, stdLibURL, coreURL, assetsURL, packages, maxUploadMb}}`, sent only after `loaded` |
| worker → page | `{type: 'ready'}` or `{type: 'failed'}` (start-up) |
| page → worker | `{type: 'call', id, op, args}`, where `op` is one of `load`, `report`, `accept`, `pdf`, `email`, `discard`. For `load`, `args = {filename, data}`, and `data` is the workbook's `ArrayBuffer`, **transferred** (the page keeps no copy). For `pdf`, `args = {haveVersion}`. For `accept` and `email`, `args = {body}` (the JSON text). |
| worker → page | `{type: 'reply', id, status, detail?, errorCount?, json?, pdf?, pdfVersion?, restart?}`. `pdf` is an `ArrayBuffer`, **transferred**. |
| worker → page | `{type: 'csp', directive}`: a CSP violation inside the worker (the directive name only) |
| worker → page | `{type: 'fatal'}` after a Pyodide fatal error or a JS exception in the worker glue |

The worker handles one call at a time, in arrival order. Python cannot be interrupted, because
GitHub Pages cannot send the COOP/COEP headers that `SharedArrayBuffer` needs. Long jobs are
therefore ended by replacing the worker.

**Lifecycle**, owned by `engineHost.js` in the main thread.

The host keeps:
- `state`: `starting`, `ready`, `failed` or `stopped`;
- `epoch`: the number of the current worker;
- `dirty`: true once any workbook bytes were sent to the current worker;
- `generation`: +1 on every upload start and every reset;
- `crashed`: true after a crash that had no pending call (below);
- the pending calls, and a restart queued by a reset.

Every worker start sets `epoch += 1`, `dirty = false` and `state = starting`. Every reset sets
`dirty = false`. While a restart is queued, the state counts as `starting`, so calls wait for it.
`discardNow()` cancels it and sets `stopped`.

*Engine calls* are the calls that need Python: the upload (`load`), `report`, `accept`, `pdf`,
`email`, and `DELETE /api/workbook` when not `dirty` (4.3, engine rule).

**Starting, and failing to start:**

| Event | What the host does |
|---|---|
| Page load: the first transport call (App's `getMe`, `App.jsx:28`) | Starts the worker at once, **while the sign-in page shows** (D10). |
| `getMe` while `stopped` or `failed` | Starts a new worker in the background and answers without waiting, so the engine loads while the sign-in page shows (D10, 4.4). |
| An engine call while `stopped` or `failed` | Starts a new worker and waits for it. |
| An engine call while `starting` | Waits for `ready`. |
| Start-up fails: `{type: 'failed'}`, `new Worker` throwing (the browser refuses the worker; no timer is set), the worker's `error` event before `ready`, or no `ready` within `ENGINE_START_TIMEOUT_MS = 180000` of `new Worker` | `terminate()`, `state = failed`. Only the calls waiting for this start answer 503 (section 8). The next call starts a new worker (rows above), so Try again, a new upload or a new sign-in all retry. |

**Resets, crashes and leaving:**

| Event | What the host does |
|---|---|
| `reset({restart})`.<br>**Always** on: sign-out (in this tab, or announced by another tab while this tab holds a marker, 4.4); Cancel after bytes were sent; a new upload while a call of an older generation runs; a crash.<br>**Only when `dirty`** on: Remove, Upload another and Finish (`DELETE /api/workbook`); sign-in; idle expiry (found at a call or at `getMe`, or by the idle timer, 4.4). A worker that never received workbook bytes holds nothing to release. | `generation += 1`; `terminate()` (frees the WebAssembly memory); `dirty = false`; drops the page's PDF cache and revokes its object URL; clears `crashed`. Pending calls are answered: an upload whose signal was aborted rejects with `AbortError`; any other upload gets 409 `MSG_UPLOAD_SUPERSEDED`; any other call gets 404 `MSG_NO_REPORT`, as if it arrived after a discard. With `restart: true`, `state = starting` at once, and the new worker is started from a task queued right after the reset, so a `discardNow()` in the same task can cancel it; a call that arrives meanwhile waits for `ready`. With `restart: false`, `state = stopped`. |
| Crash: the worker's `error` event after `ready`, `{type: 'fatal'}`, or a reply with `restart: true` (`MemoryError`, `RecursionError`) | Pending calls answer 500: the PDF call `MSG_PDF_FAILED`, the others `MSG_SERVER_ERROR` (a reply with `restart` is itself the answer to its call). Then `reset({restart: true})`. If no call was pending, `crashed = true`, set after that reset. |
| A report call (`report`, `accept`, `pdf`, `email`) while `crashed` | Answers 500 in the same way without calling the worker, and clears `crashed`. The new worker holds no report, so later report calls get 404 ("Workbook closed") and the user uploads again. An upload, `DELETE /api/workbook` (4.3) or any later reset also clears `crashed`. |
| `discardNow()`: `pagehide` through `discardWorkbookOnExit` (`Workspace.jsx:128-132`), or the page-level ErrorBoundary (`App.jsx:99`) | As `reset({restart: false})`, synchronous. It also cancels a restart queued by an earlier reset and terminates a worker that is still `starting`; calls waiting for that start are answered as pending calls of a reset. On `pagehide` during an upload, `Workspace.jsx:130-131` first aborts the upload, whose reset queues a restart, and then calls `discardWorkbookOnExit`; that restart never runs. `state = stopped`; the next call starts a new worker. |
| A reply whose call's `generation` is not current | Dropped: the reset that moved the generation on has already answered that call. |

`restart` is `false` for the idle timer and for a sign-out announced by another tab. The screen
of such a tab is not changed: it keeps showing what it showed, as today, until the user's next
action. That action gets 401 (4.4), and the `getMe` that follows starts a new worker while the
sign-in page shows (rows above). Every other reset, apart from `discardNow()`, uses
`restart: true`.

### 4.3 Browser transport in `client.js`

**Build guard:** `import.meta.env.MODE === 'pages'`. The Pages build runs with `--mode pages`
(4.6); no `.env` file or extra variable is needed.

The existing mock guards (`import.meta.env.DEV && import.meta.env.VITE_MOCK === '1'`) stay as
they are. `DEV` is false in a `vite build` whatever the mode, so the mocks stay out of the Pages
build too. Each browser branch is a second inline guard, `import.meta.env.MODE === 'pages'`.
- The default build (`frontend/dist`) replaces `import.meta.env.MODE` with the literal
  `'production'`. The condition is then constant-false, and the branch and its dynamic-import
  chunks are dropped, as the mock already is (`client.js:8-10`). This does not rest on Vite
  alone: `tools/pages/check_default_build.py` fails the run if any browser-edition code is left
  in `frontend/dist` (section 7).
- A small helper in `client.js`, inside that guard, loads the browser edition once. It imports
  `../engine/buildInputs.js` (the Vite-only inputs: the worker URL and `__FMEA_ENGINE__`, 4.2)
  and `../engine/browserServer.js`, then calls
  `createBrowserServer({workerUrl, engine, markerKey, WorkerImpl: Worker, maxUploadMb: MAX_UPLOAD_MB, storage: sessionStorage, Channel: BroadcastChannel, now: Date.now, fetchGate})`,
  where `markerKey` names both the `sessionStorage` key and the `BroadcastChannel` (4.4),
  `fetchGate` fetches `<base>gate.json` and `MAX_UPLOAD_MB` is `client.js:13`. It keeps
  the result in `let browserEngine = null`, so the synchronous `pagehide` path can use it. It calls `browserEngine.checkIdle()` every 60 s
  and on `visibilitychange` (4.4).
- Node unit tests call `createBrowserServer` with fakes; `client.js` itself is never loaded in
  Node (10.4).

| `client.js` function (lines) | Today | Browser edition | Change |
|---|---|---|---|
| `transport` (68-74) | `fetch(path, {credentials: 'same-origin', ...init})` (73) | `browserEngine.engineFetch(path, init)` returns a `Response` built in the page; never calls `fetch`. If the browser-edition chunks cannot be loaded, it throws and `request` shows `MESSAGES.network`, as for a network failure today (96-98) | New branch after the mock branch (72) |
| `request`, `requestJson`, `readJson`, `plainMessage` (58-113) | Map statuses to `ApiError`; 401 → `notifyUnauthorized` (104) | Unchanged: they receive real `Response` objects with the server's statuses and `{"detail": ...}` bodies | None |
| `getMe`, `login`, `logout` (120-130) | `/api/auth/*` | Through `transport` (4.4) | None |
| `discardWorkbook` (150-157) | `DELETE /api/workbook`, 404 fine | Through `transport` (4.4) | None |
| `discardWorkbookOnExit` (163-176) | `fetch(..., {keepalive: true})` (167-172): this would send a real DELETE to github.io | `browserEngine?.discardNow()`, synchronous, no request. It also cancels any pending restart, such as the one started by the upload that `pagehide` aborts just before (`Workspace.jsx:129-131`), and leaves the engine `stopped` (4.2) | New branch after the mock line (165) |
| `setIssueAcceptance` (183-188) | `POST /api/report/issues/acceptance` | Through `transport` | None |
| `uploadWorkbook` (194-239) | XHR multipart, `upload.onprogress` (204-207), `onload` mapping (209-223), `onerror` (224), abort (225-233) | `browserEngine.engineUpload(file, {onProgress, signal})` resolves with a `Response` or rejects. The branch applies exactly the `onload` mapping: 2xx with a JSON object → resolve; other 2xx → `ApiError(MESSAGES.badResponse, {status})`; 401 → `notifyUnauthorized()`; any error status → `ApiError(plainMessage(detail, status), {status, data})`. An `AbortError` is passed on as `onabort` does. Any other rejection, including chunks that cannot be loaded, becomes `ApiError(MESSAGES.network, {network: true})`, as `onerror` does. No `XMLHttpRequest` is created. | New branch after the mock branch (195-198) |
| `pdfPath` (245-247) | URL | Route key only | None |
| `preparePdf` (255-260) | GET, body abandoned | Through `transport`; the abort after the headers is harmless | None |
| `previewSource` (263-269) | Returns `/api/report/pdf?download=0` (268) | `await request(pdfPath(false))`, so the export gate runs again on every call; then returns `browserEngine.pdfUrl()`, the object URL of the PDF that request confirmed | New branch after the mock branch (264-267) |
| `downloadPdf` (272-292) | `response.blob()`, `link.download = filename` (285), revoke after 30 s (291) | Unchanged: the `Response` body is the cached PDF `Blob`, so the file name still comes from `link.download` | None |
| `emailPdf` (303-305) | `POST /api/report/email` | Through `transport` → 501, never called on this path | None |
| `MAX_UPLOAD_MB`, `ACCEPTED_EXTENSIONS`, `MESSAGES`, `ApiError`, `onUnauthorized`, `WORKBOOK_CLOSED_MESSAGE`, `isWorkbookClosed` | — | Unchanged | None |

**`engineFetch` routes** (`frontend/src/engine/browserServer.js`). The `init.signal` is honoured:
if it is aborted before the reply, the promise rejects with `AbortError`.

| Method and path | Signed in? | Answer |
|---|---|---|
| `POST /api/auth/login` | no | 4.4 |
| `GET /api/auth/me` | checks | 4.4 |
| `POST /api/auth/logout` | yes | 4.4 |
| `DELETE /api/workbook` | yes | Clears `crashed`. If `dirty`: `reset({restart: true})`, then 204 at once. Otherwise get a ready worker (engine rule below), then 204. This is how the opening "Preparing your workspace…" waits for the engine (D10). |
| `GET /api/report` | yes | worker `report` |
| `POST /api/report/issues/acceptance` | yes | worker `accept` with the JSON body |
| `GET /api/report/pdf?download=0` or `?download=1` | yes | worker `pdf` with the cached `pdfVersion` (or null). 200 → `new Response(blob, {headers: {'Content-Type': 'application/pdf'}})`. The `Blob` is created once per (`epoch`, `pdfVersion`), and one object URL is created on first use and kept until the cache is dropped. Any other `download` value → 422 `MSG_BAD_REQUEST_FORMAT` (see "Dropped" below). |
| `POST /api/report/email` | yes | worker `email` |
| Anything else (any other method or path, `POST /api/workbook` through `transport`, `/api/health`) | — | 404 `{"detail": "Not found."}` (`main.py:75`, `:457-461`). Never a network request. |

- **Sign-in first.** Signed-in routes check the marker first (4.4). If the tab is not signed in,
  they answer 401 `MSG_NOT_SIGNED_IN` "Please sign in to continue." (`auth/service.py:45`)
  before the body, the query or the engine is looked at.
- **Engine rule.** A route that needs the engine (DELETE when not `dirty`, and the four report
  routes):
  - if the host's `crashed` flag is set, a report route answers 500 at once (`MSG_PDF_FAILED`
    for the PDF, `MSG_SERVER_ERROR` for the others) and clears the flag (section 8);
  - `starting` → wait for `ready`;
  - `stopped` or `failed` → start a new worker and wait for it;
  - only a start that fails during this call answers 503 with no detail (section 8).
- **Dropped, unreachable differences.** On the server, FastAPI parses a JSON body before
  `require_user` runs. So a signed-out call with syntactically invalid JSON gets 422, not 401.
  The PDF route also accepts FastAPI's other bool spellings of `download` (`true`, `on`, …) and a
  missing `download` (`routes_report.py:208-213`). Here a signed-out call always gets 401, and a
  `download` other than `0` or `1` gets 422. Neither difference can occur: `client.js` always
  sends `JSON.stringify` output (`client.js:93`), and `pdfPath` only `0` or `1` (`:245-247`).
- JSON replies are `new Response(text, {status, headers: {'Content-Type': 'application/json'}})`:
  `{"detail": …}` (plus `error_count` for the PDF 409, `routes_report.py:224-228`) or the
  report JSON text exactly as the worker returned it.
- 204 is `new Response(null, {status: 204})`.

**`engineUpload(file, {onProgress, signal})`**, in the server's order (`routes_report.py:110-144`):
1. If `signal` is already aborted, reject with `AbortError`.
2. Check the marker as every signed-in route does (4.4): if the tab is not signed in, answer 401.
3. If a call is still running, `reset({restart: true})`. Then `generation += 1`, and this upload
   keeps that value. This mirrors `store.begin_upload` (`routes_report.py:116`), which runs
   before the file is read.
4. Read the file with `FileReader.readAsArrayBuffer`. The UI has already refused files over
   20 MB (`lib/upload.js:18-20`). Each `progress` event calls `onProgress(loaded / total)` while
   it is below 1, so the existing "Uploading workbook… N% sent" bar shows (`UploadView.jsx:176`,
   `:192-194`).
   - `signal` abort calls `reader.abort()` and rejects with `AbortError`. Nothing was sent, so no
     reset is needed.
   - A read error (for example a cloud-only file the browser cannot read) answers 400
     `MSG_INCOMPLETE` "The upload did not finish. Please try again." (`upload.py:53`, moving to
     `upload_rules` in 4.1; the server's mapping is at `upload.py:191-192`).
5. `onProgress(1)`: the screen switches to "Reading sheets and checking the data…"
   (`Workspace.jsx:231-235`).
6. If the generation moved on during the read (a reset by another route), answer 409
   `MSG_UPLOAD_SUPERSEDED` and send nothing. Otherwise get a ready worker by the engine rule
   above. A first-visit or post-reset start shows as this "Reading sheets…" phase, and a failed
   start answers 503. An abort while waiting rejects with `AbortError`; nothing was sent. Then set
   `dirty = true` and post `load`, transferring the buffer.
7. If `signal` aborts now (Cancel, `pagehide`, sign-out unmount at `Workspace.jsx:122`):
   `reset({restart: true})` and reject with `AbortError`. This is D10's "Cancel while busy". It never
   loses a report: an upload can only start while no report is held, because the Upload step
   shows the file card instead of the drop area and refuses drops with "Remove the current
   workbook first…" (`UploadView.jsx:19`, `:84-90`, `:200-246`).
8. Otherwise, resolve with the worker's reply as a `Response`. If a reset by another route
   overtakes the call, the reset answers it with 409 `MSG_UPLOAD_SUPERSEDED` (4.2).

### 4.4 Sign-in gate

**Hash.** It comes from the repository variable **`FMEA_PAGES_PASSWORD_HASH`**: the `scrypt$…`
string printed by `tools/hash_password.py` (`tools/hash_password.py:51`), without the
`ADMIN_PASSWORD_HASH=` prefix. The publish step writes it into **`gate.json`** at the site root as
`{"v": 1, "hash": "scrypt$…"}`.

The hash lives in this small file rather than inside the JS bundle. That way the bundle that was
tested is byte-for-byte the bundle that is published: CI tests with a throwaway hash, and only
`gate.json` differs (section 7). The page fetches `gate.json` (same origin) in the background at
start-up, and again at sign-in if that first fetch failed. A failed fetch, a non-200 answer, no
answer within 30 s, or a body other than `{"v": 1, "hash": <string>}` counts as "cannot be
loaded". A malformed hash string loads but never matches, as `verify_password` returns False
(`passwords.py:83-85`).

**Check** (`frontend/src/engine/gate.js`):
- Parse the hash exactly as `passwords.py:50-68` does: the string is stripped (`:54`), then split
  on `$` into `scrypt$n$r$p$salt$key`; strict base64; `n` a power of two with 1 < n ≤ 2^17 (`:63`), `1 ≤ r ≤ 16`, `1 ≤ p ≤ 4`, salt not empty, key 16–64 bytes. Malformed
  → no match.
- Derive with `scryptAsync` from **`@noble/hashes` 2.5.0**, pinned exactly (it reproduces the
  repo's format, as tested). It yields to the event loop, so "Signing in…" (`SignIn.jsx:104`)
  keeps animating.
- Compare in constant time.
- As `credentials_match` (`auth/service.py:214-227`):
  - Either field longer than 1024 characters is a failure, without running scrypt (`:220-221`).
    Length is counted in code points, as Python's `len` does (`[...s].length`), not in UTF-16
    units (`.length`).
  - Otherwise the password is always derived and checked, then the username is compared. A
    password that is not well-formed UTF-16 (`isWellFormed()` false) is a failure, as Python's
    strict UTF-8 encoding makes it (`passwords.py:37`, `:87-90`). Where `isWellFormed` is
    missing (Chrome and Edge before 111, Firefox before 119), `/\p{Cs}/u` finds a lone surrogate.
  - The username must equal `admin` after trimming with the whitespace set of Python's
    `str.strip()`, which differs slightly from JS `trim()` (Render's `ADMIN_USERNAME`,
    `render.yaml:26-27`).

**Lockout, per tab** (in memory, lost on refresh). Same numbers and order as the server
(`auth/service.py:53-54`, `:182-198`; `routes_auth.py:51-66`):
1. Wait for `gate.json`. If it cannot be loaded → 503 (section 8). The attempt is not counted, so
   a network fault never locks anyone out.
2. The key is the username normalised as on the server (`strip().lower()`,
   `auth/service.py:173-176`). With 5 failures for that key in the last 5 minutes → 429
   `MSG_LOGIN_RATE_LIMITED` "Too many sign-in attempts. Please wait a few minutes and try again."
   (`auth/service.py:50`), and nothing is recorded.
3. Otherwise the attempt is recorded as a failure first, then checked.
4. Wrong credentials → 401. A success clears that key's failures.

So five wrong passwords each give "Incorrect username or password.", and the sixth attempt,
even with the right password, gives the 429 text.

The server's second limit, 50 failures per client across all usernames (`auth/service.py:55-58`),
is dropped. It stops a client from cycling usernames until a blocked one falls out of the
server's size-limited table, and the per-tab table has no size limit. The lockout can no longer
lock other people out. A new tab starts with no failures; that is acceptable for a gate that is
not a lock (9.1).

**Marker** (the only stored item, D11):
- Key: `markerKey`, passed to `createBrowserServer` from `buildInputs.js`, which derives it from
  `import.meta.env.BASE_URL`: `fmea-genco.signin` (root, `/FMEA-Genco/`) or
  `fmea-genco-try.signin` (test copy, `/FMEA-Genco/try/`), in **`sessionStorage`**. It belongs
  to the tab: it survives a refresh and is gone when the tab closes. It is not in
  `localStorage`, for two reasons. The sign-in page says "Nothing is
  saved — cleared when you leave." (`SignIn.jsx:50`). And today's session cookie has no expiry,
  so it ends with the browser (`auth/service.py:245-259`).
- Value: `{"v": 1, "at": <epoch ms of last activity>}`. Its presence is the signed-in flag. No
  workbook, report, name or password data.
- **Valid** means well-formed and `Date.now() - at ≤ 60 min` (`SESSION_IDLE_MINUTES=60`,
  `render.yaml:40-41`).
- Written at sign-in. `getMe` and every signed-in call set `at` to now. Removed at sign-out (in
  every tab) and when found expired.

**Sharing between open tabs** (D4: one sign-in covers all tabs). A `BroadcastChannel` named
`markerKey` carries only these messages:

| Message | Sent | What every other tab does |
|---|---|---|
| `{type: 'ask'}` | By a tab whose marker is missing or expired, before it treats itself as signed out (at `getMe`, a signed-in call or the idle check). It then waits 200 ms. | If its marker is valid, answers `{type: 'at', at}`. |
| `{type: 'at', at}` | At sign-in, in answer to `ask`, and on activity. Activity sends at most one message a minute per tab, sent at once and never delayed. | If this `at` is valid, and newer than its own or it has no marker: writes `{"v": 1, "at"}`. Its screen and workbook are untouched. |
| `{type: 'out'}` | At sign-out | If it holds a marker: removes it and does `reset({restart: false})`, which releases the engine's memory. Its screen stays as it is until its next action, which gets 401 "Session ended", as today. |

- An asking tab adopts the newest valid `at` it receives and carries on signed in. With no
  answer, it answers 401.
- Messages of any other shape are ignored, and so is an `at` in the future or older than
  60 minutes.
- A tab that signed out, or heard `out`, also ignores an `at` that is not newer than that moment
  plus `OUT_GRACE_MS = 400` (twice the ask wait): another tab sent it just before it heard the
  `out`, and it must not sign this tab in again. A sign-in in this tab ends the rule.
- Signing in in one tab never closes another tab's workbook (D4). On the server it did (section
  6, row 5).
- In practice:
  - a refresh keeps you signed in, as today;
  - a tab opened while a signed-in tab is open is signed in, as today;
  - after closing every FMEA tab, a new tab asks you to sign in again. Today the cookie lasts
    until the browser closes (section 6, row 3);
  - a tab whose marker was removed (by `out` or the idle check) adopts a later sign-in in another
    tab. Its engine was already reset, so its next report action gets 404 "Workbook closed", as
    today when the shared cookie names a new session.
- Activity messages are limited to one a minute. So the 60-minute limit can be reached up to a
  minute early, and only after the most recently used tab was closed.

**Idle check** (`checkIdle`, every 60 s and on `visibilitychange`, 4.3):
- It does nothing when the tab has no marker (for example on the sign-in page, or after `out`),
  so only a tab whose marker has expired sends `ask` from here.
- It applies when the marker is older than 60 minutes and no other tab answers `ask` with a newer
  `at`. The tab then removes the marker and, if `dirty`, does `reset({restart: false})`. The worker
  and the workbook in it are released within about a minute of the limit.
- Nothing on screen changes. The report already on screen stays in the page until the next
  action, as today. That action shows "Your session has ended. Please sign in again." and returns
  to sign-in (`App.jsx:31-36`, `:49`).

| Route | Behaviour |
|---|---|
| `GET /api/auth/me` | Marker valid (after asking, if needed) → `at = now`; answer 200 `{"user": {"name": "admin"}, "auth_mode": "local", "features": {"outlook_email": false}}` (shape of `routes_auth.py:41-42`). Otherwise `reset({restart: true})` if `dirty`, remove an expired marker and answer 401 `MSG_NOT_SIGNED_IN`. Either way, if no worker is running (`stopped` or `failed`), one starts in the background, so the engine downloads while the sign-in page shows (D10). |
| `POST /api/auth/login` | The lockout steps above: 503, 429, then 401 `MSG_LOGIN_FAILED` "Incorrect username or password." (`auth/service.py:49`). Success → clear the failures, `reset({restart: true})` if `dirty` (mirrors `routes_auth.py:69-70`), write `{"v": 1, "at": now}`, send `at`, answer 200 with the payload above. |
| `POST /api/auth/logout` | Always `reset({restart: true})`, remove the marker and send `out`. Answer 204 if the marker was valid, else 401 `MSG_NOT_SIGNED_IN`. The UI ignores the result either way (`Workspace.jsx:303-310`). |
| Any signed-in route | Marker valid (after asking, if needed) → `at = now` and continue. Otherwise `reset({restart: true})` if `dirty`, remove an expired marker, and answer 401 `MSG_NOT_SIGNED_IN` before anything else. Moving between steps sends no call, so it does not count as activity, as today (`store.py:115-130`). |

`auth_mode` is always `local`; the Databricks branches of the UI are never taken in this build.
The JS copies of the server's auth and error messages live in
`frontend/src/engine/serverMessages.js`. A pytest checks they equal the Python constants (section
10).

### 4.5 Fonts (D6)

- The 9 `woff2` files behind the existing Google Fonts link (`frontend/index.html:15`) are
  downloaded once by the implementer from the URLs in that link's CSS response (approved with
  D6; open licence). They go into `frontend/src/assets/fonts/` with the two OFL licence texts.
- `frontend/src/styles/fonts.css` repeats Google's 27 `@font-face` blocks: the same families,
  weights, `unicode-range` and `font-display: swap`. Pointing at the local files reproduces
  exactly what the browser downloads from Google today.
- `main.jsx` imports `fonts.css` before `login-blueprint.css`.
- `frontend/index.html:11-15` (the comment, the two preconnects and the stylesheet link) is
  removed.
- **Every build, one code path:** the local run, Databricks, the committed `frontend/dist` and
  the Pages build. One `index.html` and one `main.jsx` serve all of them, and the local server
  already serves `.woff2` as `font/woff2` (`main.py:99`). No build depends on Google any more.
- **No visual change** from the designed page. Where Google Fonts cannot be reached today, the
  page falls back to system fonts (`frontend/index.html:11-12`); there it now shows the designed
  fonts.
- This and the move-only refactor of `upload.py`, `routes_report.py` and `main.py` (4.1) are the
  only deliberate changes to the local run, Databricks and `frontend/dist`; 1.4, D6 and D12
  record both. `frontend/dist` is rebuilt and committed as usual (4.6).

### 4.6 Build

**Config.** A separate `frontend/vite.pages.config.js` is used, so `frontend/vite.config.js`
stays byte-for-byte unchanged (D12).

| Setting | Pages build |
|---|---|
| `base` | From env `FMEA_PAGES_BASE`: exactly `/FMEA-Genco/` (root) or `/FMEA-Genco/try/` (test copy); anything else fails the build |
| Mode | `--mode pages`, which sets `import.meta.env.MODE` to `'pages'` (4.3). Any other mode fails the build: without it the browser branches would be dropped and the site would send real `/api` requests. |
| `build.outDir` | `dist-pages` (i.e. `frontend/dist-pages/`, ignored by git), `emptyOutDir: true`, `sourcemap: false` |
| `build.assetsInlineLimit` | `0`: no `data:` URIs, which the CSP would block |
| `worker.format` | `'es'`. The blob bootstrap loads the worker chunk with `import()`, and the worker imports `pyodide.mjs`, so the chunk must be an ES module (Vite's default is `'iife'`). |
| `define` | `__FMEA_ENGINE__` = the JSON in the file named by the environment variable **`FMEA_ENGINE_PATHS`**: the paths of the engine folder, the core JSON and the assets JSON, and the package list (4.2). `build_core_bundle.py` writes it as `engine-paths.json` into its output folder, outside the work tree (7.2). The build fails if the variable is unset or the file is missing or malformed. Only `buildInputs.js` refers to it, and only the `MODE === 'pages'` branch imports that file, so the default build never needs it. |
| HTML plugin (`transformIndexHtml`) | Inserts, right after `<meta charset>`: the CSP meta below, `<meta name="referrer" content="same-origin">` (as `main.py:42`), and `<meta name="robots" content="noindex">` |

**Content-Security-Policy** (meta), the exact policy to validate:

```
default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src blob:; connect-src 'self';
style-src 'self'; font-src 'self'; img-src 'self'; frame-src blob:; object-src 'self' blob:;
base-uri 'none'; form-action 'none'
```

- `'wasm-unsafe-eval'` lets Pyodide compile WebAssembly. `'unsafe-eval'` is deliberately absent.
  If any test shows Pyodide needs it, work stops and the user decides.
- `worker-src blob:` allows the bootstrap only. The real worker module is loaded by the
  bootstrap's dynamic `import()` under `script-src 'self'`. A static `import` there would be
  checked against `worker-src` and refused (4.2). Pyodide and the wheels load under `script-src`
  and `connect-src 'self'`.
- A violation inside the worker is reported only inside the worker. `engine.worker.js` forwards
  it to the page, which logs `[fmea-engine] CSP blocked: <directive>` with no URL and no data
  (4.2, 10.4).
- `font-src 'self'` covers the self-hosted fonts (4.5).
- `frame-src blob:` allows the preview frame. `object-src 'self' blob:` allows the browser's PDF
  viewer for a `blob:` document, which inherits this policy.
- React's `style` props use the CSSOM, which `style-src 'self'` allows. Vite emits CSS as `<link>`
  files.
- `frame-ancestors` cannot be set in a meta tag and is not used.

**Engine files** (the engine folder, the core JSON and the assets JSON, 4.2). They are copied into
`dist-pages/engine/` after the Vite build by `tools/pages/assemble_site.py`, never through
`frontend/public/`. Vite copies `public/` into every build, including the committed
`frontend/dist`.

**StrategyPie.** `main.jsx` adds `if (import.meta.env.MODE === 'pages') import('./components/StrategyPie.jsx');`.
The lazy chunk (`SummaryPanel.jsx:8`) is then loaded at start, so an open tab never needs it
after an update.

**Default build.** `frontend/vite.config.js` stays byte-for-byte unchanged, and the Pages build
never writes to `frontend/dist`. `frontend/dist` is rebuilt with the normal build and committed
as usual, because `client.js`, `main.jsx`, `index.html` and the fonts change.
`tools/pages/check_default_build.py` proves it contains no browser-edition code (section 7).

**Commands** (in `frontend/`, with `FMEA_PAGES_BASE` and `FMEA_ENGINE_PATHS` set):
- Local:
  `node -e "import('vite').then((vite) => vite.build({configFile: 'vite.pages.config.js', mode: 'pages'})).then(() => process.exit(0), (err) => { console.error(err); process.exit(1); })"`.
  This is the same pattern as `start-app.bat:53`, because `npm run build` can stay open for
  minutes after the build on some Windows PCs (`start-app.bat:49-51`).
- CI: `npx vite build --config vite.pages.config.js --mode pages` (7.1).

---

## 5. Data flow, end to end

1. **Open the link.** The page loads `index.html`, `assets/*` and the self-hosted fonts. `getMe`
   is answered from this tab's sign-in marker. A tab without one asks the other open tabs of the
   site once over the `BroadcastChannel`, waits about 200 ms, and adopts the `at` of any signed-in
   tab (4.4). The engine worker starts downloading and starting Pyodide in the background, and
   `gate.json` is fetched.
2. **Sign in.** The password is checked in the page (scrypt). On success the marker
   `{"v": 1, "at": <now>}` is written to this tab's `sessionStorage` and the time is broadcast.
   The other open tabs only take the new time; their workbooks are untouched (D4). The password
   stays in the sign-in form's state, which goes away when the screen unmounts.
3. **Workspace opens.** `startFresh` → `DELETE /api/workbook` waits for the engine (`ready`),
   under "Preparing your workspace…" (`Workspace.jsx:104-115`, `:348-353`).
4. **Upload.** The `File` is read in the page and the `ArrayBuffer` is **transferred** to the
   worker (the page keeps no copy). Python builds the report. The report JSON comes back as text
   and becomes React state, as today.
5. **Checks, Accept/Undo.** Each change runs `SessionStore.update_issue_acceptance` in the worker
   and returns the updated report.
6. **Preview.** The worker renders the PDF once per report version and transfers the bytes. The
   page wraps them in one `Blob` and one object URL, which the frame and "Open in new tab" use
   with `#toolbar=0&navpanes=0` (`PreviewView.jsx:11-21`). Every later request re-runs the export
   gate in the worker.
7. **Export.** The download saves the cached `Blob` under `report.pdf_filename`. The mail-app
   path opens `mailto:` first, then downloads (`ExportView.jsx:64-80`).
8. **Finish, Remove, Upload another, sign-out, leaving.** The engine is reset: the worker is
   terminated and the PDF URL is revoked. Finish, Remove and Upload another do this only if the
   worker ever received workbook bytes. A fresh worker starts at once, except on `pagehide`. A
   sign-out is broadcast: every other open tab removes its marker and resets its engine without
   changing its screen, and its next action gets 401 "Session ended", as today.
9. **Idle.** Every signed-in call refreshes `at`, and the new time is broadcast (throttled), so
   the open tabs share one idle clock. The idle check in each tab (every 60 s and on
   `visibilitychange`) removes the marker and resets the engine once `at` is more than 60 minutes
   old, which releases the workbook from memory (4.4). The screen is not changed: the report on
   screen stays in the page until the next action, as today. The action finds no valid marker
   (the idle check already removed it; if the check has not run yet, for example in a throttled
   background tab, the action finds the expired marker and removes it) and answers 401, so the tab
   returns to sign-in with "Your session has ended. Please sign in again." (`App.jsx:31-36`).

| Data | Lives in | Wiped |
|---|---|---|
| Typed password | `SignIn` state; the derivation in page memory | When the sign-in screen unmounts |
| Sign-in marker `{"v": 1, "at": <epoch ms>}` | This tab's `sessionStorage`, key `fmea-genco.signin` (`fmea-genco-try.signin` on the test copy) | Sign-out in any open tab; found expired; tab closed. Rewritten at sign-in |
| Workbook bytes | The `File` (a handle to the file on disk), then the transferred buffer and Python `bytes` in the worker | When the worker is terminated: a reset (step 8, Cancel after the hand-over, a crash), the idle timer (step 9), the tab closed |
| Report | Worker (`Session.report`) and React state | Worker: with the workbook bytes; replaced by a new upload. Page: when the Workspace drops it (Remove, Finish, Upload another, sign-out, "Workbook closed", "Session ended") or the tab closes. After the idle timer, a sign-out in another tab or a crash, it stays on screen until the next action, as today |
| PDF | Worker cache, one page `Blob` plus one object URL, and a 30-second download URL (`client.js:291`) | With the workbook bytes (cache dropped, object URL revoked); the download URL after 30 s |
| Downloaded PDF | The Downloads folder | By the user (as today) |
| Program files | The browser's HTTP cache | By the browser's cache policy; public files only |

Never stored: nothing goes to `localStorage`, IndexedDB, Cache Storage, cookies, OPFS, a service
worker or Pyodide IDBFS, and `sessionStorage` holds only the marker. The `BroadcastChannel`
messages hold only a message type and an `at` time and are not stored (9.2). No request ever
carries workbook, report, PDF, password or marker data.

---

## 6. Behaviour map

| # | Today (server; on Render) | Browser edition | Verdict | Will users notice? |
|---|---|---|---|---|
| 1 | Password checked on the server with scrypt (`auth/service.py:214-227`) | Checked in the page against `gate.json`: same hash format, same 1024-character limit (counted in code points, as Python does), same messages | Emulate | No. It is a gate, not a lock (9.1). |
| 2 | Lockout after 5 failures in 5 minutes per normalised username and client, plus at most 50 failures per client (`auth/service.py:53-58`, `:173-198`); on Render all visitors look like one client, so it locks out everyone (`README.md:1387-1388`) | Per tab, in memory, keyed by the normalised username (trimmed, lower-case). The 50-per-client cap is dropped: one tab is one client. `gate.json` is loaded before an attempt is counted. Same 429 message | Emulate | No. Nobody else can be locked out, and a refresh clears it. |
| 3 | Session cookie shared by all tabs, ending when the browser closes | A sign-in marker in each tab's `sessionStorage`, shared between the open tabs over a `BroadcastChannel` (4.4); 60-minute idle | Emulate | Barely. A refresh keeps you signed in, and a new tab opened while another tab of the site is signed in is signed in too, as today. Closing every tab of the site and then opening a new one asks you to sign in again; today the cookie lasts until the browser closes. |
| 4 | Idle 60 min → 401 "Session ended" at the next action; the server keeps the workbook until the session is next touched or another sign-in purges it (`store.py:96-130`); Render also signs people out when it sleeps (15 min) or redeploys | The same 60-minute rule and 401. In addition, a timer (every 60 s and on `visibilitychange`) resets the engine once the marker is older than 60 minutes, releasing the workbook from memory without changing the screen. No sleep or redeploy sign-outs | Emulate | No, apart from fewer surprise sign-outs. The report stays on screen until the next action, as today. |
| 5 | Signing in again ends the old session: another tab's next report action finds no report (404, "Workbook closed") (`routes_auth.py:68-72`). Signing out in one tab gives the other tabs 401 "Session ended" at their next action | Signing in in one tab leaves the other tabs' workbooks alone (D4). Signing out in any tab is broadcast: every open tab removes its marker and resets its engine, so its next action gets 401 "Session ended", as today | Emulate (D4) | Only with two tabs: a sign-in in another tab no longer closes this tab's workbook. |
| 6 | Session cap (`MAX_SESSIONS`, `settings.py:72`) | None: one engine per tab | Drop | No |
| 7 | `getMe` behind "Opening your workspace…"; the "service is not responding" screen on failure (`App.jsx:59-90`) | Answered from the tab's marker at once; a tab without one waits about 200 ms for the other open tabs. That screen is only reachable if the transport's own program file fails to load (section 8). | Emulate | No |
| 8 | Mount discard behind "Preparing your workspace…" (`Workspace.jsx:104-115`, `:348-353`) | Also waits for the engine to start | Keep | Yes, once per new version: on a first visit the spinner can show for up to about a minute. |
| 9 | Opening the app in another tab closes this tab's workbook (`docs/CONTRACT.md:729-730`) | Tabs are independent (D4) | Drop | Only with two tabs: the first keeps its workbook. Open item 13a. |
| 10 | `pagehide` sends a `keepalive` DELETE (`client.js:163-176`, `Workspace.jsx:128-132`) | The worker is terminated in the page, with no request; a restart pending from an aborted upload is cancelled | Emulate | No |
| 11 | Restore from the back/forward cache reloads (`Workspace.jsx:133-135`) | Same | Keep | No |
| 12 | Remove, Upload another, Finish await the DELETE | The engine is replaced if it ever received workbook bytes, the PDF URL is revoked, and the answer comes at once (after an engine crash, when the engine was already replaced, the answer waits for the restarted engine, 4.3) | Keep | No. An upload started straight after may wait a few seconds in "Reading sheets…" while the new engine starts. |
| 13 | Upload streamed to the server; 20 MB; `.xlsx`/`.xlsm`; server messages | Read in the page, then checked in the worker with the same order and messages | Emulate | The progress bar fills faster. Open item 13b. |
| 14 | Cancel aborts the XHR; the server drops the result | Cancel answers at once; once the workbook was handed to the engine, the engine is replaced | Keep | No |
| 15 | Superseded upload → 409 | Same, by generation | Keep | No (unreachable in one tab, as today) |
| 16 | Parsing in the server threadpool | In the worker | Keep | Speed differs: about 1.5–2.5× the native time, with no cold start |
| 17 | Accept/Undo with 6 refusals, copy-on-write (`store.py:203-244`) | Same Python code | Keep | No |
| 18 | Export gate 409 with `error_count`, checked before the cache (`routes_report.py:191-228`) | Same code, on every request | Keep | No |
| 19 | PDF rendered once per report version and cached | Same, in the worker; the page holds one `Blob` | Keep | Speed differs |
| 20 | Preview from `/api/report/pdf?download=0#toolbar=0&navpanes=0` | One `blob:` URL with the same fragment | Emulate | "Open in new tab" shows a `blob:` address. Ctrl+S in that tab may suggest a different file name. Firefox ignores `toolbar=0`, as today. |
| 21 | Download via `link.download` (`client.js:282-291`) | Same | Keep | No |
| 22 | Send via Outlook (off on Render, `render.yaml:37-39`) | Not offered (`outlook_email: false`); "Download PDF & open email" (`ExportView.jsx:186`) | Cannot | No: same as Render |
| 23 | `POST /api/report/email` → 501 on Render | 501 from the dispatcher | Keep | No |
| 24 | `GET /api/report` (unused by the UI) | Dispatcher answers | Keep | No |
| 25 | `GET /api/health` (`main.py:450-452`) | 404 "Not found." | Drop | No |
| 26 | Unknown `/api` routes → 404 "Not found." (`main.py:457-461`) | Same, answered in the page | Keep | No |
| 27 | 64 KB body limit (`main.py:60`); 422 for a malformed body (`main.py:266-268`) | 422 kept for the acceptance and email bodies; the size limit is dropped. Two FastAPI-only forms are dropped too, both unreachable from `client.js`: the server answers a syntactically invalid JSON body with 422 even when signed out (here 401 comes first), and it accepts `download` as `true`, `on` and similar or left out (here anything but `0` or `1` is 422) | Partly | No |
| 28 | Local-only (DNS-rebinding) check; proxy headers | Not applicable (local run unchanged) | Drop | No |
| 29 | `nosniff`, `Referrer-Policy`, `X-Frame-Options` (`main.py:40-44`); `no-store` on API replies (`main.py:129-130`) | Referrer meta; a new CSP meta; `nosniff` and frame options cannot be sent | Partly | No |
| 30 | Server logs | None; errors only in the browser console | Drop | The operator loses usage logs |
| 31 | Render cold start (up to about a minute) | First visit downloads about 12.4 MB and starts in about 8 s (measured in Node); later visits use the browser cache | Replaced | Yes, once per new version |
| 32 | A redeploy wipes all sessions | Open tabs keep working; old program files are kept 7 days (7.4). A tab left open longer across an update gets the 503 text when its engine next starts (section 8); a refresh loads the current version | Replaced | Rarely |
| 33 | Start-up checks of settings (`ValueError`) | Build- and publish-time checks (base path, hash) | Replaced | No |
| 34 | The workbook travels to Render's servers (`README.md:1361-1363`) | Never leaves the user's computer | Changed for the better | Only through the README |
| 35 | Generic 500 "Something went wrong on the server…" | Same text. An engine crash also restarts the engine: pending calls get the generic 500; with none pending, the next report call gets it (section 8) | Keep | Only after a crash: the step shows the generic error, the next report action shows "Workbook closed" (open item 13a), and you upload again. |

---

## 7. Publishing and data safety (D7)

### 7.1 Workflow `.github/workflows/pages.yml` ("Publish browser edition")

**Triggers.**
- `push` to `main` publishes the **root**.
- `push` to `feature/browser-edition` publishes **`/try/`** (rollout only; the trigger is removed
  at switch-over).
- No other trigger.

**Settings.**
- Concurrency: `concurrency: {group: fmea-pages, cancel-in-progress: false}` at workflow level.
  Two publishes never interleave; GitHub keeps only the newest queued run.
- Only GitHub-owned actions (`checkout`, `setup-python`, `setup-node`, `upload-artifact`,
  `download-artifact`), each pinned to the full commit SHA of its current major release. No
  third-party action; publishing is plain `git`.
- `<temp>` below means `${{ runner.temp }}`. Actions expands it before the shell runs, so it also
  works in the default PowerShell of `windows-latest` (`$RUNNER_TEMP` would not).
- **Public CI.** Logs and artifacts of a public repository are public. CI only ever sees SYNTHETIC
  workbooks. Never put a real workbook, report or password in a secret, variable, input, cache or
  artifact, and never upload `test-results/`, traces or downloads.

**Job 1: `verify`** (`windows-latest`, `permissions: contents: read`). It runs on Windows because
the suite has only ever run there. Steps, in order:

1. Check out the commit with `fetch-depth: 0` and `persist-credentials: false`.
2. `python tools/pages/check_data_guard.py git --range ${{ github.event.before }}..${{ github.sha }}`:
   the data guard (7.2) over the tracked tree and over **every commit in the push**, since a file
   added and deleted within one push is still in the public history. When `before` is all zeros
   (a new branch) or not an ancestor (a force push), every commit reachable from `github.sha` is
   checked.
3. Python 3.14.6 (`render.yaml:18-19`). Make a **clean** virtual environment `.venv-server` (no
   globally installed packages, such as lxml), `pip install -r requirements-dev.txt`, and run
   `python -m pytest -q --durations=25 -o faulthandler_timeout=600`. All tests must pass. With `PYTHONUNBUFFERED: '1'` in the
   `verify` job's `env`, the live log shows progress and the 25 slowest tests. A test over 10
   minutes prints its stack, and each test step stops at 2 hours (`timeout-minutes: 120`) (Task 30
   ruling, 2026-12-19).
4. Make a second clean environment, `.venv-browser`: `requirements-dev.txt`, then
   `pip install pydantic==2.12.5 pydantic-core==2.41.5 pillow==12.2.0`. Run
   `python -m pytest -q --durations=25 -o faulthandler_timeout=600` again: the whole suite on the browser's library versions.
5. Node 24. `npm ci` in `frontend/` and in `tools/pages/e2e/`. In `tools/pages/e2e/`:
   `npx playwright install firefox` (Playwright's own Firefox build; Google Chrome and Microsoft
   Edge are preinstalled on `windows-latest`). Then `node --test "tools/pages/unit/*.test.mjs"`
   (a bare folder argument fails on Node 24): unit tests of the transport and host with a fake
   worker (10.4).
6. `python tools/pages/fetch_engine.py --cache "<temp>/engine-cache"`: downloads every file in
   `engine-manifest.json` and fails on any checksum mismatch.
7. `python tools/pages/build_core_bundle.py --cache "<temp>/engine-cache" --out "<temp>/core"`:
   lists files with `git ls-tree -r --name-only HEAD` and reads each allowlisted one with
   `git show HEAD:<path>` (4.2), never from the working tree. It takes Pyodide's
   `pyodide-lock.json` from the cached npm tarball and writes `fmea-core-<12 hex>.json`,
   `fmea-assets-<12 hex>.json` (fonts and logo), `fmea-lock.json` and `engine-paths.json` to
   `<temp>/core`.
8. Vite Pages build, `npx vite build --config vite.pages.config.js --mode pages` (4.6), with
   `FMEA_PAGES_BASE` from the branch (`main` → `/FMEA-Genco/`; the feature branch →
   `/FMEA-Genco/try/`) and `FMEA_ENGINE_PATHS=<temp>/core/engine-paths.json`.
9. `python tools/pages/assemble_site.py --target root|try --gate-test --cache "<temp>/engine-cache" --core "<temp>/core" --meta "<temp>"`,
   with `--target` from the branch as in step 8:
   - completes `frontend/dist-pages/` from its allowlist (7.2): copies in the engine files, writes
     `404.html` (a copy of `index.html`, root target only) and writes an empty `.nojekyll` (both
     targets; Vite does not emit it, and `frontend/public/` holds only `favicon.svg`). GitHub
     Pages reads only the root's `.nojekyll`; the copy inside `try/` is harmless and keeps one
     site tree for both targets;
   - writes a **test** `gate.json` made from a throwaway password (`secrets.token_urlsafe(18)`).
     The password is masked with `::add-mask::` and written only to
     `<temp>/gate-test-password.txt`; the e2e step reads it through `FMEA_TEST_PASSWORD_FILE`;
   - writes `<temp>/site-files.sha256`: every path of the assembled tree with its sha256.
10. `python tools/pages/check_default_build.py`. `frontend/dist` (the committed default build):
    - contains none of `pyodide`, `fmea-lock`, `fmea-core`, `fmea-assets`, `engine.worker`,
      `gate.json`, `fmea-genco.signin`, `scrypt` or `__FMEA_ENGINE__`;
    - has no CSP meta in its `index.html`;
    - holds only `index.html`, `favicon.svg` and `assets/*.{js,css,png,woff2,svg}`.

    The browser branches are guarded by `import.meta.env.MODE === 'pages'` (4.3), which the
    default build removes; this step fails the run if it did not. Today's `frontend/dist` passes.
11. **Parity** (10.3): native outputs from `.venv-server`, the Pyodide outputs from the
    `dist-pages` engine files under Node, then the comparison. Pyodide keeps its default
    `packageCacheDir` (the engine folder, which already holds every wheel), so it neither
    downloads nor writes anything. Outputs go to `<temp>/parity`.
12. **End-to-end** (10.4): Playwright projects `chrome` (`channel: 'chrome'`), `msedge`
    (`channel: 'msedge'`), `firefox` and `firefox-pdf` (10.4; Task 30 ruling, 2026-12-19), headed, against `tools/pages/serve_site.py` serving
    `dist-pages` under the base path. Results, traces, downloads and logs go to `<temp>`.
13. `python tools/pages/check_data_guard.py site frontend/dist-pages --files "<temp>/site-files.sha256"`.
    It also fails if the tree differs from the step 9 list, which proves that parity and e2e wrote
    nothing into the tree to be published.
14. Upload `frontend/dist-pages/` as the artifact `site` (`retention-days: 1`,
    `include-hidden-files: true`, so `.nojekyll` is included). It is the exact tree that was
    tested.

**Job 2: `publish`** (`ubuntu-latest`, `needs: verify`, `permissions: contents: write`). Only this
job holds a write token, and it runs only stdlib Python and `git`:

1. Check out the commit with `persist-credentials: false` (for `tools/` only). Download the
   artifact `site` into `<temp>/site`, never inside `pages/`.
2. `python tools/pages/check_password_hash.py` with `FMEA_PAGES_PASSWORD_HASH: ${{ vars.FMEA_PAGES_PASSWORD_HASH }}`.
   It **fails** (nothing is published) when the value:
   - is missing or empty ("Not published: FMEA_PAGES_PASSWORD_HASH is not set");
   - is not a valid hash (`is_password_hash`, `passwords.py:71-73`);
   - equals `DEFAULT_ADMIN_PASSWORD_HASH` (`settings.py:21-23`);
   - or `verify_password(DEV_PASSWORD, value)` is true. `DEV_PASSWORD` is a constant in the tool
     holding the development password of `README.md:411`. A test checks that it verifies against
     `DEFAULT_ADMIN_PASSWORD_HASH`, so the constant cannot drift.
3. Overwrite `gate.json` in `<temp>/site` with `{"v": 1, "hash": <the variable>}`. It is the only
   file that differs from the tested tree.
4. Check out `gh-pages` into `pages/`. This is the only checkout that keeps the write token. Run
   `python tools/pages/publish_gh_pages.py --site "<temp>/site" --pages pages --target root|try --keep-days 7`
   (7.4).
5. `git -C pages add -A`, then
   `python tools/pages/check_data_guard.py gh-pages pages --index --target root|try --site "<temp>/site"`.
   It checks every path in `git -C pages ls-files` (the whole tree to be pushed, every folder)
   from the staged content.
6. If `git -C pages diff --cached --quiet` reports no change, stop ("nothing to publish").
   Otherwise commit "Publish <root|try> from <short sha>" as `github-actions[bot]` (noreply
   address) and `git push origin gh-pages`. The push is atomic; a failed push publishes nothing.
7. Post-publish check (informational, does not undo): poll the live URL for up to 10 minutes until
   it serves the new `index.html`, then HEAD every engine file. Results go to the job summary. A
   live site that never updated, or a missing file, also raises a `::warning::` annotation on the
   run.

**On any failure** before step 6 of `publish`, nothing is pushed and the site stays on the last
good version. Nothing reaches the root until the feature branch is merged into `main` with the
user's approval (D7, 11.4).

### 7.2 Data guard: `tools/pages/check_data_guard.py` (stdlib only)

**What it can and cannot do.** The `git` mode runs in CI after a push, so it can only stop the
publish. It cannot take back a file that has already reached the public repository. Prevention on
the PC is `.gitignore` (7.3), which works by name only, so a sensitive file renamed to another
extension gets past it; and, if the user approves item 13d, the `staged` check before every
commit (7.5), which also reads content.

**Forbidden types** (`FORBIDDEN_EXTENSIONS`; a test checks that `.gitignore` lists the same
extensions):
- By extension: `.xlsx .xlsm .xlsb .xls .xltx .xltm .ods .csv .tsv .pdf .doc .docx .docm .ppt .pptx .odt .odp .rtf .zip .7z .rar .tar .gz .tgz .bz2 .xz .whl .eml .msg .har`.
- By content, so a renamed file is caught too:
  - PDF: `%PDF-` anywhere in the first 1024 bytes (PDF readers accept a prefix);
  - zip (xlsx, docx, whl): `PK\x03\x04` at the start, or `PK\x05\x06` in the last 65,557 bytes;
  - OLE2 (old Office and Outlook files): `D0 CF 11 E0 A1 B1 1A E1` at the start;
  - at the start: gzip `1F 8B`, 7z `37 7A BC AF 27 1C`, RAR `52 61 72 21 1A 07`,
    xz `FD 37 7A 58 5A 00`, bzip2 `42 5A 68`, RTF `{\rtf`.

  Of the 172 files tracked at `fcebf11`, only the two design PDFs below match.

**Repository allowlist** (`staged` and `git` modes): exactly
`design-preview/front-page-preview-rev4.pdf` and `design-preview/front-page-preview-rev5-liberation.pdf`,
each pinned to the sha256 of its content at `fcebf11`, so another file saved under that name
fails. There is no pattern. No test fixture is committed: `backend/tests/conftest.py` builds the
SYNTHETIC workbooks at run time with `tools/make_synthetic_workbook.py`. A fixture needed later
is allowlisted by exact path plus sha256.

**Path rules** (`staged` and `git` modes). They fail loudly rather than silently ignoring a file,
so a real build asset can never be dropped from the committed `frontend/dist`. A path fails when
it is:
- in `frontend/public/`, other than `favicon.svg` (Vite copies `public/` into every build);
- in `frontend/dist/`, other than `index.html`, `favicon.svg` and `assets/*.{js,css,png,woff2,svg}`;
- an image (`.png .jpg .jpeg .gif .webp .bmp`) outside `frontend/src/assets/`,
  `frontend/dist/assets/`, `backend/assets/` and `design-preview/`. This catches a screenshot taken
  during 10.5 with a real workbook.

Today's tracked tree passes these rules.

| Mode | Checks | Fails when |
|---|---|---|
| `staged` | Every staged file (`git diff --cached --name-only -z --diff-filter=ACMRT`, content read with `git show :<path>`). Run before every commit by the safety net (7.5), if approved. | A file is of a forbidden type and not on the repository allowlist, or breaks a path rule |
| `git [--range A..B]` | Every path in `git ls-files`, and every file added or changed by each commit in the range (content from that commit). Run in CI (7.1, step 2). | As `staged` |
| `site <dir> [--files <list>]` | Every file under `<dir>` | See **Site rules** below |
| `gh-pages <dir> [--index] [--target root\|try --site <dir>]` | Every path in `git -C <dir> ls-files`; with `--index`, from the staged content | See **gh-pages rules** below |

**Site rules.** A file outside the **site allowlist** fails:
- `index.html`, `404.html` (root target only), `.nojekyll`, `favicon.svg`, `gate.json`,
  `retention.json`;
- `assets/*.js`, `assets/*.css`, `assets/*.png`, `assets/*.woff2`;
- `engine/fmea-core-<12 hex>.json` and `engine/fmea-assets-<12 hex>.json`;
- `engine/py-314.0.8-<12 hex>/`, holding exactly the manifest's 14 files (the 4 runtime files and
  the 10 wheels) plus the generated `fmea-lock.json`.

The `site` mode also fails when:
- an engine file's sha256 differs from `engine-manifest.json`;
- a content-addressed name does not match its content: for `fmea-core-*` and `fmea-assets-*`, the
  first 12 hex characters of the file's own sha256; for `py-314.0.8-*`, those of the sha256 of the
  canonical manifest followed by the `fmea-lock.json` bytes;
- the core JSON lists any path outside the core allowlist (4.2), or the assets JSON any path
  outside the asset allowlist (the four Liberation fonts, their licence text and the logo);
- `gate.json` is anything other than `{"v": 1, "hash": <string>}`, or `.nojekyll` is missing or
  not empty;
- a file of a forbidden type is not a manifest-pinned engine file (only `python_stdlib.zip` and
  the 10 wheels are);
- with `--files`, the tree differs in any path or sha256 from that list.

**gh-pages rules.**
- The root holds either the forwarder (exactly `index.html`, `404.html` and `.nojekyll`) or a
  site; during rollout, it also holds the folder `try/`, which is checked as a site. No other path
  is allowed anywhere.
- In a site folder, `retention.json` itself is neither current nor retained: it is checked only
  for the shape given in 7.4 and is left out of the `--site` comparison. Every other file not
  listed in it is **current**. Current files are checked as in `site`. With `--site`, the current
  files of the `--target` folder must also equal that tree, file for file and byte for byte.
- A **retained** file (listed in `retention.json`) must match its recorded sha256 and the site
  allowlist patterns. A retained file of a forbidden type is allowed only inside a retained
  `engine/py-314.0.8-<12 hex>/` folder.

The site is **assembled** from the allowlist (`assemble_site.py` copies only these names). Then it
is checked again by this guard, so two independent steps must both go wrong for anything else to
be published.

**Where tools write.** Every `tools/pages/` tool that writes files writes to `--out` (or the
named folders in 7.1), which defaults to a new `tempfile.mkdtemp(prefix="fmea-pages-")` folder
(`<temp>` in CI). A tool refuses an output path inside the git work tree unless
`git check-ignore -q <path>` confirms that the path is ignored. The only exceptions are
`assemble_site.py` and the Vite Pages build, which write `frontend/dist-pages/`. The parity
harness takes no workbook path: it runs only on the workbooks it generates. E2E downloads use
Playwright's `testInfo.outputPath()`, under its `outputDir` (`<temp>` in CI; the ignored
`tools/pages/e2e/test-results/` on the PC). The logs of `serve_site.py` and `logging_proxy.py` go
to the temp folder, never into `frontend/dist-pages/`.

### 7.3 `.gitignore` changes (landed on `main` first, 11.1)

- Delete line 22, `!backend/tests/fixtures/SYNTHETIC_*.xlsx`. It let any workbook through under
  that name, and no such fixture exists (7.2).
- Keep every other existing line (`.gitignore:1-21`, `:24-25`).
- Append this block:

```
# Never committed: reports, office files, archives, mail files and browser-edition outputs.
# Keep the extension list in step with FORBIDDEN_EXTENSIONS in
# tools/pages/check_data_guard.py (test_pages_tools.py checks they match).
*.pdf
!design-preview/front-page-preview-rev4.pdf
!design-preview/front-page-preview-rev5-liberation.pdf
*.ods
*.tsv
*.xltx
*.xltm
*.doc
*.docx
*.docm
*.ppt
*.pptx
*.odt
*.odp
*.rtf
*.zip
*.7z
*.rar
*.tar
*.gz
*.tgz
*.bz2
*.xz
*.whl
*.eml
*.msg
*.har
# Local env files of any Vite mode, in any folder (Vite bakes VITE_* values into bundles)
.env.local
.env.*.local
# Virtual environments, including CI's .venv-server and .venv-browser
.venv*/
# Browser-edition build and test outputs
frontend/dist-pages/
.engine-cache/
.parity-out/
fmea-core-*.json
fmea-assets-*.json
engine-paths.json
fmea-lock.json
tools/pages/e2e/test-results/
tools/pages/e2e/playwright-report/
tools/pages/e2e/blob-report/
# The project root is an allowlist: anything else dropped into it is never committed.
# A new top-level file or folder needs its own "!/name" line here.
/*
!/.claude/
!/.env.example
!/.github/
!/.gitignore
!/README.md
!/app.py
!/app.yaml
!/backend/
!/design-preview/
!/docs/
!/frontend/
!/pytest.ini
!/render.yaml
!/requirements.txt
!/requirements-dev.txt
!/start-app.bat
!/tools/
```

What it closes:
- forbidden types that were not ignored before, such as `.docx`, `.whl` and `.tgz` (an engine
  tarball downloaded by hand);
- CI's `.venv-server/` and `.venv-browser/`, and `.env.local` / `.env.<mode>.local` in any folder;
- every local tool output (7.2, "Where tools write"), including `.har` files saved from DevTools
  during 10.5;
- any screenshot, JSON, HTML or other file dropped into the project root, where engineer workbooks
  already sit. `.claude/hooks/` and `.claude/settings.local.json` stay ignored inside the allowed
  `.claude/`.

`node_modules/` (line 6) already covers `tools/pages/e2e/node_modules/`.

**Checked in a throwaway copy** (empty placeholder files with every path of `git ls-files`, never
in the repository), with `git check-ignore --no-index`: none of the 172 files tracked at
`fcebf11` becomes ignored. Every path listed above becomes ignored, while
`.github/workflows/pages.yml`, `tools/pages/engine-manifest.json` and the other new files of
section 14 stay addable.

`.gitignore` only stops **untracked** files from being added, by name. It does not read content,
and the CI guard runs after the push. Section 7.5 adds a content check before every commit,
subject to the user's approval.

### 7.4 Keeping old program files: N = 7 days

**What is kept.** Hashed and content-addressed files (`assets/*`, `engine/*`) of earlier versions
stay on `gh-pages` for **7 days** after they stop being current. The fixed-name files
(`index.html`, `404.html`, `.nojekyll`, `favicon.svg`, `gate.json`, `retention.json`) are always
replaced.

**Why 7 days.**
- Pages caches `index.html` for up to 10 minutes (`max-age=600`).
- An open tab starts every new worker (after each reset, 4.2) from its own, older engine paths:
  the engine folder, the core JSON and the assets JSON.
- 7 days covers a tab left open over a week. After that, its next engine start fails with the
  existing 503 path (section 8), and a refresh fixes it.

**How pruning works.** `publish_gh_pages.py` always writes `retention.json` in the target folder
(`{}` when nothing is retained), so the file always exists and the 11.6 `git rm` always finds it.
`assemble_site.py` never writes it. It maps
each retained path to `{"superseded": "YYYY-MM-DD", "sha256": "<hex>"}`, recorded from the tree
that passed the guard while it was current. On each publish:
1. the files of the new build are written and dropped from the map;
2. files that were current (not in the map) and are absent from the new build are added with
   today's UTC date and their sha256. A file the guard would reject is deleted at once instead:
   it is never kept;
3. mapped files superseded more than 7 days ago are deleted, with their entries.

`--purge <path>` deletes a file at once and drops its entry. It is run by hand in a temporary
worktree, as in 11.6. Deleting a file from `gh-pages` does not remove it from the public history:
a real leak needs a history rewrite and a GitHub support request.

**At switch-over** (target `root`), the `try/` folder is deleted as a whole. Unchanged builds
produce identical files, so a documentation-only push changes nothing apart from pruning.

### 7.5 Local safety net before every commit (needs the user's approval: item 13d)

**Status: recommended, not decided.** It changes the user's local git setup and the local
auto-commit hook, which are not part of the repository. Until the user approves it, nothing here
is installed, and prevention on the PC is `.gitignore` alone (7.3).

**Why.**
- `.gitignore` only stops untracked files from being added, and only by name.
- The CI guard (7.1, step 2) runs after the push, when a commit is already public.
- The auto-commit hook's leak guard reads each staged file as text. It cannot see inside
  compressed formats (xlsx, docx, zip and PDF content streams), so for those it checks only the
  file name. A PDF saved with Ctrl+S from a `blob:` tab gets a random name.

**What is installed.**
1. `python tools/pages/install_git_hooks.py` (once on the PC, and again after any change to the
   guard) copies the guard to `.git/hooks/fmea_data_guard.py` and writes `.git/hooks/pre-commit`:
   `exec python -I "$(git rev-parse --git-common-dir)/hooks/fmea_data_guard.py" staged`.
   The hooks folder is shared by every branch and worktree, `gh-pages` included.
2. The same installer adds these lines to `.git/info/exclude` (local, never committed, shared by
   every worktree and branch). They keep local secrets and data files ignored even on a branch
   with no `.gitignore` (`gh-pages`), while `index.html` and the engine `.zip`/`.whl` files stay
   addable:
   ```
   /.env
   /.env.*
   !/.env.example
   .env.local
   .env.*.local
   /.claude/hooks/
   /.claude/settings.local.json
   /.superpowers/
   /.venv*/
   node_modules/
   __pycache__/
   *.xlsx
   *.xlsm
   *.xlsb
   *.xls
   *.csv
   *.tsv
   *.ods
   *.pdf
   *.doc
   *.docx
   *.ppt
   *.pptx
   *.eml
   *.msg
   *.har
   ```
   On `main`, the tracked `.gitignore` takes precedence, so its `!design-preview/…pdf` lines still
   apply. Both cases were checked in the throwaway copy of 7.3: with no `.gitignore`, the env
   file, local hooks, workbooks and PDFs are ignored while `index.html`, `gate.json` and the engine
   files are not; on `main`, no tracked file and no new source file becomes ignored.
3. The local auto-commit hook (`.claude/hooks/auto_commit_push.py`, ignored by `.gitignore:24-25`)
   runs the same `staged` check right after its `git add -A`. The check goes after the leak-guard
   block, which ends at its line 100. Without it, a failing pre-commit would make the hook's
   `git commit` (`check=True`) raise and leave the files staged.
   ```python
           guard = REPO / "tools" / "pages" / "check_data_guard.py"
           if guard.is_file():
               g = subprocess.run([sys.executable, "-I", str(guard), "staged"], cwd=REPO, capture_output=True)
               if g.returncode != 0:
                   git("reset", "-q")
                   say("Auto-commit BLOCKED by the data guard (spreadsheet, PDF, office, archive or mail file staged). Nothing was committed or pushed.")
                   return 0
   ```

---

## 8. Error handling (D10)

All texts are existing ones. `MESSAGES` is in `client.js:16-31`.

| Situation | Answer | What the user sees (existing screen) |
|---|---|---|
| Engine cannot start: download blocked, checksum mismatch, WebAssembly refused, or not ready in 180 s | The mount `DELETE /api/workbook` waits for the start, then gets 503 with no detail → `MESSAGES[503]` | `Workspace` heading "Workspace not ready" (`Workspace.jsx:320`), alert "Not ready" / "The workspace could not be prepared" with "The FMEA service is not available right now. Please try again in a moment." and **Try again** (`Workspace.jsx:355-371`). Try again → `startFresh` (`:104-115`) → a new worker. |
| A call needs the engine while it is `failed` or `stopped` (for example a restart after Remove, Finish, Upload another or a crash failed) | That call starts a new worker and waits for it. It answers 503 only if that start also fails | For an upload: "Upload failed" (`UploadView.jsx:139-152`) with the 503 text; each new try starts the engine again. Example: a tab left open for more than 7 days across an update, whose old engine files have been pruned (7.4); a refresh loads the current version. |
| `gate.json` cannot be loaded | Login answers 503 before the attempt is counted, so it never adds to the lockout | "Sign-in failed" alert (`SignIn.jsx:60`) with the 503 text |
| Workbook cannot be opened | 400 with the `WorkbookOpenError` message (`services.py:26-52`) | "Upload failed" |
| Unexpected Python error while reading | 500 `MSG_SERVER_ERROR` | "Upload failed" with "Something went wrong on the server. Please try again or contact support." |
| PDF rendering raises | 500 `MSG_PDF_FAILED` | "Preview failed" + Try again (`PreviewView.jsx:122-134`), or "Download failed" (`ExportView.jsx:476`) |
| Engine crash or out-of-memory: worker `error` event, `{type: 'fatal'}`, or a reply with `restart` (`MemoryError`, `RecursionError`) | Pending calls answer 500 (the PDF call `MSG_PDF_FAILED`, the others `MSG_SERVER_ERROR`), then `reset({restart: true})`. If no call was pending, the host then sets `crashed = true` (cleared by the next upload, `DELETE /api/workbook` or reset). The next report call (`report`, `accept`, `pdf`, `email`) answers 500 in the same way and clears the flag. Later calls get 404. | The step's generic error, for example "Preview failed" with "The PDF could not be created. Please try again or contact support.". The next report action shows "Workbook closed" (`UploadView.jsx:123-137`), and the user uploads again. |
| File cannot be read in the page | 400 `MSG_INCOMPLETE` | "Upload failed" with "The upload did not finish. Please try again." |
| The engine upload rejects for any other reason than an abort | `ApiError(MESSAGES.network, {network: true})`, as `xhr.onerror` does today (`client.js:224`) | "Upload failed" with "The FMEA service could not be reached. Check your connection and try again." |
| Cancel during an upload | Before the workbook reached the engine, the read stops and nothing is reset; after it, `reset({restart: true})`. Either way the upload rejects with `AbortError` | Back to the empty Upload card (`Workspace.jsx:241-242`) |
| Remove, Finish or Upload another while an accept or PDF call runs | `reset({restart: true})`; the pending call answers 404 `MSG_NO_REPORT`, as when the server discards the report first | Nothing new: the page has moved on, and a page no longer shown ignores the late "Workbook closed" (`ExportView.jsx:411-416`) |
| Idle 60 minutes, then any action | The idle check (every 60 s and on `visibilitychange`) has normally already reset the engine without changing the screen (4.4). The action finds no valid marker (the idle check already removed it; if the check has not run yet, for example in a throttled background tab, the action finds the expired marker and removes it) and answers 401. In that late case the action also resets a `dirty` engine first | Sign-in with "Session ended" / "Your session has ended. Please sign in again." (`App.jsx:31-36`) |
| Signed out in another tab, then any action here | The broadcast sign-out already removed this tab's marker and reset its engine; the action answers 401 | The same "Session ended" sign-in screen, as today |
| The transport's own program file fails to load (for example the corporate web proxy delays or blocks it on a first visit) | `transport` throws → `MESSAGES.network` | "The FMEA service is not responding" with **Try again** (`App.jsx:74-90`) |
| Unknown route | 404 "Not found." (`main.py:457-461`) | That plain message, where shown |

---

## 9. Security and privacy

### 9.1 Gate, not lock

The hash in `gate.json` is public, like everything on the site. Anyone can try passwords offline
against it, or skip the check in the browser's developer tools. That is acceptable only because
nothing sits behind the gate:
- no workbook, report or PDF is stored or sent anywhere;
- skipping the sign-in lets someone run the tool on **their own** file in **their own** tab;
- the program itself is already public (the repository is public).

**Rules:**
- The public-site password is new and used nowhere else: not Render's, not Databricks', not the
  development password, and not any personal password. Publishing Render's hash would expose that
  service to offline guessing while it still runs.
- It is long and random (for example five or more random words). The hash uses scrypt with
  N=16384 (`passwords.py:16-18`) and is public, so a short password can be guessed offline.
- Every published `gate.json` stays in the public `gh-pages` history. Changing the password does
  not remove an old hash, so a retired password is never used again.
- The publish step refuses a missing or invalid hash, the default development hash and the
  development password (7.1).
- The username stays `admin`, as on Render (`render.yaml:26-27`); it is already public.

### 9.2 Storage APIs

| API | Use in the browser edition |
|---|---|
| `sessionStorage` | Only the sign-in marker (4.4): key `fmea-genco.signin` (root) or `fmea-genco-try.signin` (test copy), value `{"v": 1, "at": <epoch ms of last activity>}`. Per tab: it survives a refresh and is gone when the tab closes, at sign-out, or when found expired. (The dev-only mock's key `fmea-mock-session`, `frontend/src/mocks/mockServer.js:32`, is not in production builds, `client.js:8-10`.) |
| `localStorage` | Unused, so nothing of the sign-in outlives the tab. |
| `BroadcastChannel` | One channel with the same name as the marker key, linking the open tabs of the same site copy (root or `/try/`). Messages hold only a message type and an `at` time (a request for the marker, a sign-in or activity time, a sign-out). Nothing is stored, and nothing leaves the browser. |
| Cookies (`document.cookie`) | Unused |
| IndexedDB | Unused; Pyodide's IDBFS is never mounted |
| Cache Storage / service worker | Unused; none is registered |
| OPFS / File System Access | Unused |
| HTTP cache | Program files only; the workbook and PDF never travel over HTTP |
| Blob URLs | In memory; the PDF URL is revoked at every reset, and the download URL after 30 s |

What this means for the user, compared with today's session cookie (which ends when the browser
closes):
- a refresh keeps the tab signed in, as today;
- a tab opened while another tab of the site is signed in is signed in too, as today: at its
  first `getMe` it asks the channel once (waiting about 200 ms) and adopts the `at` of any
  signed-in tab;
- activity in any tab refreshes `at` and is broadcast (throttled), so the open tabs share one idle
  clock, as today's shared session does;
- signing in in one tab never closes another tab's workbook (D4). Today the other tab's next
  report action shows "Workbook closed";
- signing out in any tab removes the marker in every open tab and resets their engines, so their
  next action gets 401 "Session ended", as today;
- after 60 minutes without activity, a timer (every 60 s and on `visibilitychange`) resets the
  engine silently, which releases the workbook from memory. The screen does not change: the
  report on screen stays in the page until the next action, which shows "Your session has ended.
  Please sign in again." and returns to sign-in, as today (4.4);
- closing every tab of the site, then opening a new one, asks for the password again. Today the
  cookie lasts until the browser closes. This difference is minor and is stated in the README
  (9.6).

### 9.3 CSP and the worker

- The meta CSP (4.6) applies to the page.
- The worker inherits it through the `blob:` bootstrap (4.2). That is where the workbook is
  processed, so `connect-src 'self'` binds there too.
- The bootstrap loads the real worker module with a dynamic `import()`, which is checked against
  `script-src 'self'`. A static `import` would be fetched as a worker script, checked against
  `worker-src blob:` and refused. The worker posts `{type: 'loaded'}` once its message handler is
  installed, and the host sends `init` only after that.
- A violation inside the worker fires only on the worker's own global, never on the page's
  `document`. The worker therefore forwards each one as `{type: 'csp', directive}`, and the host
  logs `[fmea-engine] CSP blocked: <directive>` with no URL and no data. The e2e tests collect
  these together with the page's own violations (10.4).
- The preview's `blob:` document inherits the policy as well.
- An e2e test proves the inheritance in each browser, with the blocked `fetch` probe run inside
  the engine worker itself (10.4, test 9).
- `'self'` is the whole `easa-26.github.io` origin. CSP paths cannot be used, because the same
  tested files must work on the local test server.

### 9.4 The shared `easa-26.github.io` origin

Other Pages apps of the same account already live on this origin. They share the origin's
storage, `BroadcastChannel` names and same-origin scripting with this app.

**Mitigations:**
- the namespaced marker and the channel messages hold no workbook data;
- the app uses no other storage;
- **governance:** publish only trusted apps under the account, and never create a user-site
  repository named `easa-26.github.io`. Its root could register a service worker that controls
  `/FMEA-Genco/`.

A sibling app could write a marker (in the same tab, since `sessionStorage` belongs to the tab), or
post a sign-in or a sign-out on the channel. A forged
sign-in only bypasses a gate that is not a lock anyway; a forged sign-out only signs the open tabs
out.

### 9.5 What the network sees

Treat everything between the browser and GitHub, including the corporate web proxy, as able to
see every request the page makes and its contents. The page only makes GET requests for the
public program files: `index.html`, `assets/*`, `engine/*`, `gate.json`.

The workbook, report, PDF, typed password and marker are never in any request. The `mailto:`
link is handed to the local mail app, and the download is saved locally from memory.

Manual acceptance (10.5) confirms that the engine runs in the browser on the PC itself, so the
workbook is read on the PC and not on another machine.

### 9.6 README wording to add (section "Public site (browser edition)")

> The public link runs the whole app inside your browser. GitHub only hands out the program
> files: about 12 MB on your first visit, which your browser then keeps. Your workbook is read,
> checked and turned into a PDF on your own computer, inside the browser tab. It is never
> uploaded, not to GitHub and not to any server, and nothing from it is stored. The workbook,
> report and PDF disappear when you press Remove or Finish, sign out, refresh, or close the tab.
>
> The only thing the site keeps in your browser is a small sign-in marker for your open tabs (the
> time of your last action, no workbook data). It is gone when you close the tab or sign out.
> After 60 minutes without any action, the workbook is released from the browser's memory; what
> is on screen stays until your next action, which asks you to sign in again.
>
> **The sign-in page is a gate, not a lock.** Sign in with the username `admin` and the site's
> password. The password check runs in the page, and the password's hash is part of the public
> files, so anyone who knows how can get past it or try passwords against the hash on their own
> computer. That is acceptable only because there is nothing behind it: nobody's workbook is
> stored anywhere, so getting past the sign-in only lets someone run the tool on their own file in
> their own browser. Use a long random password made only for this site (for example five or more
> random words), never one you use anywhere else. Every hash that was ever published stays in the
> public history of the `gh-pages` branch, so never go back to an old password.
>
> **Change the password:**
> 1. Run `python tools/hash_password.py`, type the new password twice, and copy the part after
>    `ADMIN_PASSWORD_HASH=`, starting with `scrypt$`.
> 2. On GitHub, open the repository's **Settings → Secrets and variables → Actions → Variables**,
>    edit `FMEA_PAGES_PASSWORD_HASH`, paste the new value and click **Update variable**.
> 3. Open **Actions → Publish browser edition**, open the latest run on `main` and click
>    **Re-run all jobs**. If GitHub no longer offers **Re-run all jobs** (a run can be re-run only
>    within 30 days), push any small commit to `main` instead; that run publishes the new hash.
>
> The new password works about 10 minutes after the run finishes.
>
> **Differences from the app on your own computer:**
> - "Send via Outlook" is not offered; use **Download PDF & open email**.
> - Each browser tab has its own workbook.
> - If you close every tab of the site, the next visit asks for the password again.
> - "Uploading workbook…" means the file is being read inside your browser.
> - If start-up is very slow in Edge, check Edge's enhanced security mode: it can make the engine
>   much slower.
>
> **Publishing:** every push to `main` publishes the site, but only after the tests, the parity
> check and the data-safety check pass. If any fails, nothing is published and the site stays on
> the last good version.

---

## 10. Testing

### 10.1 Existing suite

The existing tests run unchanged, twice: in a clean environment with the server pins, and again
on the browser's library versions (7.1, `verify`). The moved helpers keep their old import names,
so no test changes. That covers `test_api_report.py:10-19`, `test_api_email.py:17-24`,
`test_api_upload_discard.py:16` and `test_api_app.py:18`, which imports `MSG_SERVER_ERROR` from
`backend.main`.

### 10.2 New Python tests (in `backend/tests/`, part of both runs)

- `test_browser_dispatch.py`. Each scenario runs through the FastAPI app (`TestClient`, real
  services) and through `BrowserEngine`, and status, `detail`, `error_count` and the report JSON
  (minus `report_id` and `generated_at`) must be equal. Scenarios:
  - an upload of each synthetic variant;
  - wrong extension, empty name and the size limit;
  - an unreadable workbook;
  - an unexpected exception (via `FakeServices`, `test_api_support.py:117`);
  - superseded (generation moved);
  - every acceptance refusal in order, and a 422 body;
  - the PDF 404, 409 with `error_count`, 200, then Undo → 409 again with a cached PDF;
  - a PDF render failure → 500, not cached;
  - email 501, and email 422 (`EmailRequest`, now in `report_rules`);
  - discard → 404 afterwards;
  - `have_version` omitting the bytes.
- `test_browser_dispatch.py` also proves the module is FastAPI-free. Other tests in the same
  session have already imported FastAPI, so the check runs in a fresh interpreter, as
  `test_importing_app_does_not_import_parser_or_pdf` does (`test_api_app.py:327-336`):
  `subprocess.run([sys.executable, '-c', …])` sets `fastapi`, `starlette`, `multipart` and
  `python_multipart` to `None` in `sys.modules`, then imports
  `backend.browser.dispatch` and builds a `BrowserEngine`.
- `test_browser_messages.py`: every constant in `frontend/src/engine/serverMessages.js` equals the
  Python constant it copies:
  - `MSG_NOT_SIGNED_IN`, `MSG_LOGIN_FAILED`, `MSG_LOGIN_RATE_LIMITED` (`auth/service.py:45,49-50`);
  - the 404 text "Not found." (`_DEFAULT_ERROR_MESSAGES`, `main.py:75`);
  - `MSG_NO_REPORT` (`store.py:29`), used in the reset answers;
  - every message in `report_rules` (including `MSG_SERVER_ERROR` and `MSG_BAD_REQUEST_FORMAT`,
    today `main.py:46-47`) and in `upload_rules` (including `MSG_INCOMPLETE`, today
    `upload.py:53`).
- `test_pages_tools.py`. Every tool that writes runs on `tmp_path` copies and throwaway git
  repositories; nothing is written into the project folder.
  - **Data guard**, in every mode of 7.2:
    - each forbidden extension, and each content signature of 7.2 in a file renamed to `.txt`;
    - the two allowlisted design PDFs pass, but another file saved under one of their names fails
      (sha256 pin); any other path fails, including `backend/tests/fixtures/SYNTHETIC_x.xlsx`;
    - the path rules of 7.2 (`frontend/public/`, `frontend/dist/`, images outside the asset
      folders);
    - `git --range`: a workbook added and then deleted inside the range fails; a range starting at
      all zeros checks every reachable commit;
    - `site --files`: a file added or changed after assembly fails;
    - `gh-pages`: the root holds the forwarder or a site, plus `try/` during rollout, and any other
      path fails.
  - **`.gitignore` in step with the guard:** for each extension in `FORBIDDEN_EXTENSIONS`,
    `git check-ignore --no-index -q backend/probe.<ext>` succeeds against the checked-out
    `.gitignore` (read-only), and each `*.<ext>` line of the 7.3 block names an extension in
    `FORBIDDEN_EXTENSIONS`.
  - **Retention** (`publish_gh_pages.py`, dates injected): `retention.json` entries are
    `{"superseded": "YYYY-MM-DD", "sha256": "<hex>"}`; files of the new build leave the map;
    superseded files join it with today's date and their sha256; entries older than 7 days are
    deleted with their files; `--purge <path>` deletes at once; switch-over deletes `try/`. In
    `gh-pages` mode, a retained file whose bytes changed fails, an older engine folder whose files
    match `retention.json` passes, and a file in neither the current build nor `retention.json`
    fails.
  - **`check_password_hash.py`:** a missing, empty or malformed value fails, and so do the default
    hash and a hash of the development password. The tool holds that password as a constant; the
    test checks it against `DEFAULT_ADMIN_PASSWORD_HASH` (`settings.py:21-23`), so the tool never
    depends on README text. A hash of a random password passes.
  - **Core builder** (`build_core_bundle.py`, in a throwaway repository):
    - files are read with `git show HEAD:<path>`, so an uncommitted edit is not included;
    - a tracked non-`.py` file in the core folders is refused, while untracked files and
      `__pycache__/` are ignored; a missing allowlisted file is refused;
    - `main.py`, `auth/`, `mail/`, `routes_*.py`, `upload.py` and `tests/` are never included;
    - the fonts and the logo go only into `fmea-assets-<12 hex>.json`;
    - each JSON's name starts with the first 12 hex characters of its own sha256;
    - `fmea-lock.json` holds the 10 packages, each with every field Pyodide's own entries carry;
    - the engine folder name is the first 12 hex characters of the sha256 of the canonical
      manifest plus `fmea-lock.json` (4.2).
  - **`check_default_build.py`:** the committed `frontend/dist` passes. A copy fails when it holds
    a planted browser-edition string, a CSP meta tag or a file outside the `frontend/dist`
    allowlist (7.2).
  - **Where tools write:** each tool that writes files defaults to a new temporary folder and
    refuses an `--out` inside the work tree unless `git check-ignore` confirms it is ignored (7.2).
  - **Gate vectors:** every vector in `tools/pages/unit/gate-vectors.json` gives the stated result
    with `passwords.py`, so the Node tests of `gate.js` check against the Python code.
  - **`install_git_hooks.py`** (only if item 13d is approved): in a throwaway repository it writes
    the `pre-commit` hook and the `info/exclude` lines once, even when run twice, and a commit of a
    renamed workbook is then refused.

### 10.3 Parity harness under Node (gating)

**Files.** `tools/pages/parity/native_outputs.py`, `run_parity.mjs` and `compare.py`. They use the
`dist-pages` engine files themselves (the runtime folder, the core JSON and the assets JSON) and
`installCore.js`. `run_parity.mjs` passes every path to Pyodide with forward slashes: in the
feasibility run, Windows backslash paths broke `loadPackage`.

**Inputs and outputs.** The harness takes no workbook path; it only runs on the workbooks it
generates. Its outputs go to `--out`, a new temporary folder by default (`<temp>/parity` in CI,
7.1), never into the repository or `frontend/dist-pages/` (7.2).

**Fixtures:**
- all workbook variants of `tools/make_synthetic_workbook.py` (`VARIANTS`: sample, edge, clean,
  `make_synthetic_workbook.py:521`);
- a large generated workbook (`tools/pages/make_large_workbook.py`: 3 analysis tabs × 1,500 rows,
  the extreme case measured natively);
- the PDF report fixtures `normal_report()`, `stress_report()` and `adversarial_report()`
  (`backend/tests/test_pdf_fixtures.py:275,327,406`). Each is serialised natively with
  `model_dump_json()`, and both sides render from `Report.model_validate_json` of that same text,
  so both start from the same round-tripped model.

**Comparisons:**
- **Report JSON:** `json.loads(model_dump_json())` from both sides, without `report_id` and
  `generated_at`, must be deep-equal.
- **Dispatcher:** on the edge workbook, the sequence PDF (409) → accept all acceptable → PDF (200)
  → Undo → PDF (409) must give equal status, `detail`, `error_count` and JSON on both sides.
- **PDF:** PyMuPDF (`requirements-dev.txt`, test-only), object by object. Both PDFs must have the
  same xref count and page count. Each object's dictionary must be equal after normalising
  `/Length <n>` and dropping the `/CreationDate` and `/ModDate` values of the Info dictionary.
  Every stream must be byte-equal after decompression: content streams, embedded font subsets and
  images. The trailer `/ID` is not compared, since it is derived from the creation time.
- **Integrity:** a core or assets JSON whose sha256 does not start with the 12 hex characters in
  its name must make start-up fail. The wheel fingerprint check is not tested here: only in a
  browser does Pyodide fetch each wheel with `fetch(url, {integrity})` built from the lock
  file's sha256; under Node it reads the file without that check (Pyodide 314.0.8,
  `node_getBinaryResponse`). End-to-end test 12 (10.4) proves it in all three browsers.
- **Memory:** the wasm heap (`HEAP8.length`) after the large workbook's read and PDF is recorded,
  and must be ≤ 1 GB and gates publishing (10.6).

### 10.4 End-to-end tests with Playwright (gating)

**Setup** (`tools/pages/e2e/`):
- Projects (D9): `chrome` (`channel: 'chrome'`, the Google Chrome preinstalled on
  `windows-latest`), `msedge` (`channel: 'msedge'`), and `firefox` and `firefox-pdf` (both
  Playwright's own Firefox build, not release Firefox; they differ only in the PDF preference
  below). After `npm ci`, `npx playwright install firefox` runs (7.1); Chrome and Edge are not
  downloaded. All run **headed**, so the built-in PDF viewers of Chrome, Edge and `firefox-pdf`
  are active. `chrome` and `msedge` run every test, `firefox` every test except 13, and
  `firefox-pdf` only the positive control and test 13: 43 tests (14, 14, 13 and 2; Task 30
  ruling, 2026-12-19).
- `workers: 1`, so each test reads only the log lines written since it started. `trace`,
  `screenshot` and `video` are `off`, the reporter is `list`, and `outputDir` is under `<temp>` in
  CI (the ignored `tools/pages/e2e/test-results/` on the PC, 7.2); downloads are saved with
  `testInfo.outputPath()`. Nothing from Playwright is uploaded, because the logs and artifacts of
  a public repository are public (7.1).
- The throwaway test password is read from the file named by `FMEA_TEST_PASSWORD_FILE`
  (`<temp>/gate-test-password.txt`, written by `assemble_site.py --gate-test`, 7.1). It is never
  printed.
- The site is served by `tools/pages/serve_site.py` on `127.0.0.1`, under the base path of the
  build (`/FMEA-Genco/` or `/FMEA-Genco/try/`); the tests use the matching marker key. It sends
  explicit MIME types, including `application/wasm`, `Cache-Control: max-age=600` and no CSP
  header (like Pages), and logs every request into `<temp>`. Paths listed in its
  `--faults <file>` answer 404 with `Cache-Control: no-store`, so a browser never keeps the
  injected 404 (test 8).
  A faults line `corrupt <name>` instead serves that file with status 200, the byte at offset 10
  XORed with `0xff` (in a wheel, part of its first file's modification time, which unpacking
  never reads; a file of 10 bytes or fewer is served unchanged), its usual MIME type and
  `Cache-Control: no-store` (test 12).
- Each browser is launched with a proxy: `server` is `tools/pages/e2e/logging_proxy.py`, which
  refuses and logs every request, and `bypass` is `'127.0.0.1,localhost'`. Firefox also gets the
  preference `network.proxy.allow_hijacking_localhost: false`, so its loopback requests never go
  through the proxy. A default Firefox shows a PDF in a tab and still saves downloads, but
  Playwright's Firefox build does only one at a time: it forces PDFs into downloads
  (`pdfjs.disabled: true`), and with its viewer on it opens a downloaded PDF in the viewer, so
  Playwright sees no download. So each behaviour is tested with the setting that makes it
  observable: `firefox` keeps the build default, which the download tests need, and
  `firefox-pdf` also gets `pdfjs.disabled: false`, for test 13 (Task 30 ruling, 2026-12-19).
- **Positive control**, first in each project: a blank page (`about:blank`, no CSP) fetches
  `http://fmea-leak-check.invalid/`, which must appear in the proxy log. This proves the proxy is
  in use in that browser.
- Every test ends with three checks:
  - the **site log** holds only `GET`s of allowlisted files: no `/api/`, no `POST`, `PUT` or
    `DELETE`. This is the decisive check;
  - the **proxy log** holds only hosts on that browser's documented background list
    (`tools/pages/e2e/background-hosts.json`, one entry per host with its browser and reason,
    such as the browser's own safe-browsing lookups on a download; `firefox-pdf` uses exactly
    Firefox's entries);
  - **no CSP violation** was reported. Violations are collected from a page
    `securitypolicyviolation` listener, from the engine's forwarded `{type: 'csp'}` messages
    (console text `[fmea-engine] CSP blocked`), and from console messages.

  The only exceptions are the positive control's own host and test 9's expected violations.

**Tests:**
1. **Sign-in.**
   - Five wrong passwords each give "Incorrect username or password."; the sixth attempt, even
     with the right password, gives the 429 text.
   - In a new tab, the right password opens the workspace (the lockout is per tab).
   - A refresh stays signed in.
   - A second tab opened while the first is signed in is signed in too.
   - After every tab of the site is closed, a new tab shows the sign-in page.
2. **Full flow, sample workbook:**
   - upload, with the progress panel showing;
   - report and data checks;
   - Preview: the frame `src` is `blob:…#toolbar=0&navpanes=0`, and it loads;
   - Download: the saved name equals `report.pdf_filename`, and the bytes pass the 10.3 PDF
     comparison against the native PDF;
   - mail-app path: the `mailto:` href (captured by an init script) has the recipients, subject
     and body from `lib/email.js:123-128`;
   - Finish → "Report complete" → start again.
3. **Edge workbook:** Accept one, Accept all, Undo; Preview blocked, then allowed, then blocked
   again.
4. **Remove and Cancel.** Cancel during "Reading sheets…" of the large workbook (10.3), which
   reads long enough to click Cancel in every browser, returns to an empty card; an immediate
   re-upload of the sample succeeds. Remove, then upload again, succeeds (Task 30 ruling,
   2026-12-19).
5. **Idle.** `page.clock` is installed before the page loads. After the upload, the test
   fast-forwards 61 minutes. The 60-second check resets the engine (the engine worker closes),
   and the report stays on screen. The next action (Preview) returns to sign-in with "Session
   ended" / "Your session has ended. Please sign in again.".
6. **Sign-out.** Tabs A and B each hold a report. Signing out in A shows "Signed out" / "You have
   signed out.". B's engine worker closes at once and its screen does not change; B's next action
   shows "Session ended".
7. **Two tabs.** Tab A holds the sample report. Tab B, opened earlier and still on the sign-in
   page, signs in and uploads the edge workbook. Each tab shows its own workbook, and A's
   Preview and Download still work (D4).
8. **Engine failure.** With `--faults` naming `pyodide.asm.wasm`, the workspace shows "The
   workspace could not be prepared", and **Try again** shows it again. Once the fault is cleared,
   **Try again** opens the workspace and an upload works.
9. **CSP inheritance.**
   - In the page, a `blob:` module worker tries `fetch('https://example.invalid/')`.
   - The same probe runs inside the engine worker itself (`worker.evaluate` on the worker whose
     `self.name` is `fmea-engine`).
   - Both fail with a `connect-src` violation (the engine's arrives as `[fmea-engine] CSP blocked:
     connect-src`), and `example.invalid` never appears in the proxy log.
10. **Crash.** With a report open and no call pending,
    `worker.evaluate('setTimeout(() => { throw new Error("simulated") })')` on the engine worker.
    The next Preview shows "Preview failed" with "The PDF could not be created. Please try again or
    contact support." (`MSG_PDF_FAILED`, `routes_report.py:45`). Its **Try again** shows "Workbook
    closed" on the Upload step, and a new upload works.
11. **Storage**, after the flows, in a signed-in tab:
    - `sessionStorage` holds only the marker key, with a value of exactly `{"v": 1, "at": <number>}`;
    - `localStorage` is empty;
    - `document.cookie` is empty;
    - `caches.keys()` is empty;
    - `indexedDB.databases()` is empty;
    - `navigator.serviceWorker.getRegistrations()` is empty.

    After sign-out, `sessionStorage` is empty as well.
12. **Changed engine file.** With the faults line `corrupt <reportlab wheel>` (its file name
    from the site's `fmea-lock.json`), the site log shows that wheel served with 200, the
    workspace shows "The workspace could not be prepared", and **Try again** shows it again.
    Once the line is removed, **Try again** opens the workspace and an upload works.
13. **Open in new tab**, sample workbook, in `chrome`, `msedge` and `firefox-pdf` (not `firefox`;
    Task 30 ruling, 2026-12-19):
    - upload; Preview: the frame `src` is `blob:…#toolbar=0&navpanes=0`, and it loads;
    - "Open in new tab": the popup's URL is that blob URL and it shows the PDF, with no error page.

**Unit tests (gating):** `node --test "tools/pages/unit/*.test.mjs"` (on Node 24 a folder argument
fails), with no dependency. They import `createBrowserServer` and `createEngineHost` (4.2, 4.3)
with a fake `WorkerImpl`, a fake storage, an injected clock and a fake `fetchGate`; the 180 s
start-up timeout runs under `node:test`'s `mock.timers`. Two server instances in one process stand
for two tabs and talk over Node's built-in `BroadcastChannel`, passed as `Channel`. Each test
passes a new `markerKey`, which names both the fake storage key and the channel, so tests never
hear each other; the channels are closed at the end. `client.js` and `buildInputs.js` are never loaded in Node. The
tests cover:
- **Routes:** the route table, statuses and bodies, including 404 "Not found." for an unknown
  route and 422 for a `download` value other than `0` or `1`.
- **Marker:** the stored value is exactly `{"v": 1, "at": …}`; it expires after 60 minutes;
  `at` is refreshed by signed-in calls and `getMe`; it is removed at sign-out and when found
  expired.
- **Open tabs** (the `ask`, `at` and `out` messages of 4.4):
  - a tab without a marker asks once, waits 200 ms and adopts the newest valid `at`, or answers
    401 when no tab replies;
  - a sign-in sends `at`, and the other tabs adopt it with their workbooks untouched; a sign-in in
    one tab never resets another tab's engine (D4);
  - activity sends at most one `at` a minute per tab;
  - `out` removes every other tab's marker and resets its engine, so its next call gets 401;
  - a message of any other shape, and an `at` in the future or older than 60 minutes, is ignored;
  - after a sign-out, in the tab that signed out and in a tab that heard `out`, an `at` up to
    400 ms newer than that moment is ignored and a later one is adopted.
- **Idle check:** `checkIdle()` with a marker older than 60 minutes, and no newer `at` from another
  tab, removes the marker and resets a `dirty` engine, with no call; the next call gets 401. The
  60-second timer and the `visibilitychange` hook live in `client.js` and are covered by e2e
  test 5.
- **Sign-in and lockout:**
  - `gate.json` is loaded before an attempt is counted: while it cannot be loaded (a failed
    fetch, a non-200 answer, no answer within 30 s, or a body of the wrong shape), sign-in answers
    503 and nothing is counted;
  - five failures for one username, then the sixth attempt gets 429, even with the right
    password; a success clears the count;
  - the count is per normalised username (`strip().lower()`, `auth/service.py:173-176`), so
    `" Admin "` shares the count of `admin` and another username does not; there is no
    per-client cap (4.4);
  - the username must equal `admin` after Python's `str.strip()` (`auth/service.py:223-226`):
    `" admin "` and `"\x1fadmin"` sign in; `"Admin"` and `"\ufeffadmin"` do not (JS `trim()`
    would get both escaped cases wrong);
  - a field longer than 1024 code points fails without running scrypt; one of exactly 1024 code
    points is checked (`auth/service.py:220-221`); a password that is not well-formed UTF-16
    fails.
- **`gate.js`:** parsing and verification against `tools/pages/unit/gate-vectors.json`: hashes of
  throwaway passwords made with `passwords.py`, plus one malformed hash per parse rule of
  `passwords.py:50-68` (including `n = 1`, and a valid hash with surrounding spaces, which must
  match).
- **`engineHost.js`** with a fake `Worker`:
  - `init` is posted only after `{type: 'loaded'}`;
  - generation, and the reset answers (`AbortError`, 409, 404);
  - the reset rules (4.2): always on sign-out, Cancel after bytes were sent, a new upload over an
    older call, and a crash; on Remove, Upload another, Finish, sign-in and idle expiry only when
    `dirty`;
  - every worker start and every reset clears `dirty`, so a sign-in never resets the engine that
    started during sign-in; after `reset({restart: true})` the state is `starting` at once, so a
    call made before the queued start runs waits for the new worker;
  - start-up timeout (180 s) → `failed`; the next engine call on any route, an upload included,
    starts a new worker and waits for it; it answers 503 only if that start fails too;
  - a crash with calls pending answers them 500; a crash with none pending makes the next report
    call answer 500 and the one after it 404 (section 8);
  - `discardNow()` cancels a pending restart and leaves the state `stopped`;
  - a `{type: 'csp', directive}` message is logged as `[fmea-engine] CSP blocked: <directive>`.

### 10.5 Manual acceptance by the user (on the test copy)

On the PC, in Chrome and in Edge, with a real workbook that stays on the PC:
- sign in;
- upload;
- check the data;
- accept or undo one item if there is one;
- preview, including "Open in new tab";
- download;
- use the email button;
- Finish;
- sign out;
- confirm the engine runs in this browser on the PC (DevTools → Network lists the engine files
  loading in this browser).

Screenshots, saved network logs and the downloaded PDF are kept outside the project folder.

Record the timings of 10.6. The timings are reported to the user next to the budgets of 10.6;
they do not gate the switch-over (item 13e, decided 2026-12-18: memory only).

### 10.6 Performance budgets (item 13e: memory only)

Decided 2026-12-18: the heap limit gates publishing as part of the parity check (10.3); the
manual budgets are recorded and reported only, and nothing else gates on them. 300 s stays the
large workbook's CI test timeout.

| Measure | Budget (manual, on the PC and company network) | CI (recorded in the job summary; only the heap gates) |
|---|---|---|
| First visit, empty cache: opening the link to the Upload area ready (after sign-in) | ≤ 60 s | — |
| Repeat visit, warm cache: same span | ≤ 15 s | Engine ready ≤ 20 s |
| Real workbook: "Reading sheets…" | ≤ 10 s | Sample ≤ 3 s; large ≤ 60 s |
| PDF preview ready | ≤ 15 s | Sample ≤ 10 s; large ≤ 300 s (test timeout) |
| Memory | Tab ≤ 1 GB in the browser's task manager after preview | wasm heap ≤ 1 GB for the large workbook (gates publishing) |

---

## 11. Rollout and switch-over (D8, D3)

### 11.1 Before any code

1. A first commit on `main`, approved by the user, with the 7.3 `.gitignore` changes and
   `tools/pages/check_data_guard.py` (all modes of 7.2) with its tests. It lands first, so the
   auto-commit hook on `main` can never pick up a generated folder.
   **Only if the user approves item 13d**, the same commit also adds
   `tools/pages/install_git_hooks.py`, and the safety net of 7.5 is set up right after it, before
   any browser-edition file is generated: the installer is run (pre-commit hook and
   `.git/info/exclude` lines), and the local auto-commit hook gets the `staged` check. Without that
   approval none of these three local changes is made.
2. Create the worktree for `feature/browser-edition` in a folder outside the project folder. The
   untracked engineer workbooks in the project folder do not exist there, and generated files stay
   out of the synced project folder.

### 11.2 Build phase (test copy)

1. Implement on the feature branch and push it. The `verify` job runs. The `publish` job fails on
   purpose with "Not published: FMEA_PAGES_PASSWORD_HASH is not set", so nothing is published yet.
2. **Ask the user** whether to publish the test copy at `/FMEA-Genco/try/`.
3. On yes, the user does these GitHub steps (guided, in the GitHub web pages):
   1. On the PC: `python tools/hash_password.py`. Type a **new** password twice and copy the part
      after `ADMIN_PASSWORD_HASH=`, starting with `scrypt$`. The password (D2):
      - is not the Render password, not the development password, and not a password used
        anywhere else;
      - is long and random, for example five or more random words. The hash is public and can be
        guessed offline (scrypt N=16384, `passwords.py:16`).

      Every published `gate.json` stays in the public `gh-pages` history, so changing the
      password later does not remove the old hashes (9.1).
   2. GitHub → repository → **Settings → Secrets and variables → Actions → Variables** tab →
      **New repository variable**. Name `FMEA_PAGES_PASSWORD_HASH`; paste the value;
      **Add variable**.
   3. **Settings → Branches** and **Settings → Rules → Rulesets**: check that no branch protection
      rule or ruleset blocks pushes to `gh-pages`. If one does, stop and tell the implementer. The
      repository's default workflow permissions stay as they are: the `publish` job's own
      `permissions: contents: write` already grants the push, and widening the default would give
      every workflow a write token.
   4. **Actions →** the failed "Publish browser edition" run → **Re-run all jobs**.
   5. Only if the run says an action is not allowed: **Settings → Actions → General → Actions
      permissions** → allow actions created by GitHub, then re-run.
4. The root keeps forwarding to Render: the root `index.html`, `404.html` and `.nojekyll` are
   untouched in this phase.

### 11.3 User acceptance

10.5 on `https://easa-26.github.io/FMEA-Genco/try/` in Chrome and Edge, with a real workbook that
stays on the PC. The timings are recorded against the budgets of 10.6, reported, and the user decides
(item 13e: memory only).

### 11.4 Switch-over

1. With the user's approval (the timings are reported and the user decides, 11.3; item 13e: memory only), merge
   `feature/browser-edition` into `main` (no fast-forward). The `/try/` trigger is removed in
   the same merge.
2. The push runs the workflow. `publish` replaces the root forwarder with the app and deletes
   `try/`.
3. Check `https://easa-26.github.io/FMEA-Genco/` (allow about 10 minutes for caches).

From the switch-over on, re-run only runs on `main`. Re-running an older run of
`feature/browser-edition` (one stays re-runnable for 30 days) would publish its old build at
`/try/` again: the guard accepts a root site plus `try/`.

This merge also ships the README public-site section (9.6), the README's first lines
(`README.md:3-5`: the clause about the first visit taking up to a minute "while it wakes up" is
dropped) and the `docs/CONTRACT.md` changes. 11.5 removes only the remaining Render references.

### 11.5 Render off (D3)

Once the user is satisfied:
1. They delete the service in the Render dashboard: **fmea-genco → Settings → Delete Web Service**.
2. Then a commit on `main` removes only the Render references:
   - `render.yaml`;
   - the README section "Deploying to Render (public link)" (`README.md:1354-1391`), its Contents
     entry (`README.md:45`; the later entries are renumbered) and the structure line
     (`README.md:284`);
   - the `render.yaml` line of the layout in `docs/CONTRACT.md:50`.

### 11.6 Rollback

**While Render still exists** (full rollback to the forwarder):
1. GitHub → **Actions → Publish browser edition → ⋯ → Disable workflow**, so later pushes do not
   republish, and cancel any queued or running "Publish browser edition" run (open it →
   **Cancel workflow**): disabling does not stop a run that has already started, and its publish
   could land after the rollback.
2. With the user's approval, one commit on `gh-pages` restores `index.html` and `404.html` from
   `eb05aa5` and removes the app files. Visitors reach Render again within about 10 minutes.
   - Make it in a temporary worktree outside the project folder:
     `git fetch origin gh-pages`, then `git worktree add --detach <temp folder> origin/gh-pages`.
     Never check out `gh-pages` in the project folder: there the tracked `.gitignore` disappears
     and ignored local files become stageable.
   - Stage by explicit path only, never `git add -A`:
     `git -C <temp folder> checkout eb05aa5 -- index.html 404.html`, then
     `git -C <temp folder> rm -r -q assets engine favicon.svg gate.json retention.json`.
   - From the project folder, run `python tools/pages/check_data_guard.py gh-pages <temp folder> --index`
     (the root must now be exactly the forwarder) and read `git -C <temp folder> status`. Then
     commit, and push with `git -C <temp folder> push origin HEAD:gh-pages`.
   - Remove the worktree afterwards: `git worktree remove <temp folder>`.

**After Render is gone** (version rollback):
- revert the bad commit on `main`, which publishes normally, **or**
- **Actions →** the last good run on `main` → **Re-run all jobs** (it rebuilds and republishes
  that commit). GitHub re-runs a run only within 30 days of it; for an older run, revert.

---

## 12. Risks and mitigations (most serious first)

1. **The corporate web proxy in a real browser.**
   - Risk: the corporate web proxy could delay or block brand-new files (the core JSON on each
     change, engine files at new URLs), or later change how it treats `github.io`.
   - Mitigation: the core ships as text, not an archive, and the fonts and logo sit in a separate
     assets file that rarely changes (4.2). The engine files are byte-identical to public
     Pyodide/PyPI releases. Acceptance on `/try/` in Chrome and Edge comes first, Render stays as
     a spare, and a rollback path exists (11.6).
2. **First-visit download (about 12.4 MB compressed) and start-up on the company network.**
   - Risk: Edge's enhanced security mode turns off the JIT for unfamiliar sites, and WebAssembly
     can then be far slower or fail.
   - Mitigation: the engine starts during sign-in; the budgets in 10.6 (item 13e: memory only; timings reported only); a
     README note telling users to check that mode (9.6). A per-site exception is a
     browser setting, outside this design.
3. **Large or unusual workbooks: time and memory; a single-threaded worker.**
   - Risk: a long PDF build delays an Accept/Undo started meanwhile (the server ran these in
     parallel).
   - Mitigation: Cancel, Remove and new uploads replace a worker that holds a workbook (4.2); the
     crash path (section 8); the large-workbook parity run and the heap budget (gates publishing) (10.6);
     an idle tab releases its engine after 60 minutes (9.2).
4. **Library version drift.**
   - Risk: the browser runs pydantic 2.12.5 and Pillow 12.2.0; the server pins 2.13.4 and 12.3.0.
   - Mitigation: the whole suite runs on the browser versions, and the parity check runs on every
     push. Stay on Pyodide 314.0.8 and upgrade deliberately (Pyodide 315 raises the minimum browser
     versions).
5. **PDF viewer quirks with `blob:` URLs.**
   - Risk: `#toolbar=0`, "Open in new tab", the Ctrl+S file name, a policy that forces PDFs to
     download, PDF viewing under the inherited CSP (`object-src`), and Firefox's viewer under that
     CSP.
   - Mitigation: e2e in all three browsers plus manual checks. If a viewer needs a looser CSP, the
     violation report (from the page, or forwarded by the worker, 9.3) names the directive, and
     the user decides.
6. **A missed code path sends a request to github.io.**
   - Mitigation: the transport never calls `fetch` for `/api` and answers unknown routes itself
     (404, no request); the e2e site log (only `GET`s of allowlisted files, the decisive check)
     and the proxy log with its positive control (10.4); the CSP.
7. **The CSP does not reach the worker in some browser, or Pyodide needs `'unsafe-eval'`.**
   - Mitigation: the dynamic-`import()` bootstrap with the `loaded` handshake (4.2, 9.3); e2e
     test 9, which probes inside the engine worker itself; the page's violation listener plus the
     violations the worker forwards. If either problem appears, work stops and the user decides.
8. **Shared origin.** Mitigation: 9.4.
9. **The sign-in is mistaken for security, or a password is weak or reused.**
   - Risk: every published hash stays in the public `gh-pages` history and can be attacked
     offline.
   - Mitigation: README wording (9.6); a new, long random password, used nowhere else and never
     reused after a change (9.1); the publish check refuses a missing, invalid or default hash and
     the development password (7.1).
10. **A sensitive file reaches the repo or the site.**
    - Risk: the `git` mode runs in CI after a push, so it can only stop the publish. It cannot
      remove a file that has already reached the public repository, and deleting the file later
      does not remove it from the public history (a real leak needs a history rewrite and a
      GitHub support request, 7.4).
    - Prevention on the PC is `.gitignore` (7.3): the forbidden extensions anywhere, plus an
      allowlist for the project root. It works by file name only, so a sensitive file renamed to
      another extension inside a tracked folder is caught only after the push, unless the local
      `staged` check, which also reads content, runs before every commit. That check changes the
      user's own hook and needs the user's approval (item 13d; recommended).
    - Mitigation after the push: CI's `git` mode checks every commit in the push range; the site
      is assembled from an allowlist and checked again (`site`, `gh-pages`); `gh-pages` is changed
      only by CI or, for a rollback (11.6) or a `--purge` (7.4), in a temporary worktree outside
      the project folder with explicit-path staging; the write token exists only in `publish`; tools write outside
      the work tree (7.2).
11. **Open tabs after an update** (a stale `index.html`, missing chunks).
    - Mitigation: 7-day retention, each retained file checked against its recorded sha256 (7.4);
      content-addressed engine folders (named by the sha256 of the manifest and `fmea-lock.json`)
      and content-addressed core and assets files; StrategyPie preloaded. After 7 days, the tab's
      next engine start answers 503 and a refresh fixes it.
12. **Supply chain.**
    - Risk: `@noble/hashes` 2.5.0 is a recent release; npm and Actions dependencies.
    - Mitigation: exact pins with lockfile integrity; GitHub-owned actions pinned by SHA;
      checksum-pinned engine files.

---

## 13. Open items for the user

Everything else in this design is decided.

Items a–c are wording. They stay as they are unless the user says otherwise (D1, no UI change).
One string serves every build, so a change would also reach the local app unless it is made
build-specific. Items d and e are recommended, but each applies only after the user says yes.

- **a. "Workbook closed" text.** `WORKBOOK_CLOSED_MESSAGE` (`client.js:141-142`) ends "…or open
  the app in another tab. Upload it again to continue." On the public site another tab never
  closes a workbook (D4). The text still appears after a stale step, and after an engine crash at
  the report call that follows the generic error (section 8). **Default: unchanged.**
- **b. Upload wording.** "Uploading workbook…" and "N% sent" (`UploadView.jsx:176`, `:192-194`)
  suggest the file is sent; on the public site it is only read inside the browser. The README
  explains this (9.6). **Default: unchanged.**
- **c. "Server" and "service" in the general messages**, for example "Something went wrong on
  the server…" and "The FMEA service is not available right now…" (`client.js:17-18`, `:26`,
  `:28-30`; `main.py:46`). No server is involved on the public site. **Default: unchanged.**
- **d. Local safety net before every commit.** The CI data guard runs only after a push, when a
  commit is already public. The safety net stops a spreadsheet, PDF, office, archive or mail file
  on the PC, before it is committed: `python tools/pages/install_git_hooks.py` adds a git
  pre-commit check and local-only ignore lines in `.git/info/exclude`, and the local auto-commit
  hook runs the same check after its `git add -A` and commits nothing if it fails (7.5, using the
  `staged` mode of 7.2). It changes the user's own hook and local git settings, so it needs the
  user's OK; part of 11.1 step 1 depends on it. **Recommended: yes.** Without it, protection
  before a push rests on `.gitignore`, which matches file names, not contents.
- **e. Performance budgets and the switch-over gate.** 10.6 proposes time and memory budgets, a
  rule that the root is not switched over while any manual budget is missed (10.5, 11.3), and a
  CI limit of 1 GB of WebAssembly heap for the large workbook that stops a publish (10.3).
  **Recommended: yes.** Without it, the timings and the heap size are recorded for information
  only, and the switch-over follows the user's acceptance test (11.3).
  Decided 2026-12-18: memory only — the heap limit gates publishing; the manual budgets are reported only.

---

## 14. Files to add or change

**Backend.** The server's behaviour does not change. The three server modules below only move code
into the two new FastAPI-free modules and import it back under the same names (4.1).
- `backend/api/upload_rules.py` — new: `wrong_type_message`, `too_large_message`, `MSG_NO_FILE`,
  `MSG_INCOMPLETE`, `clean_filename`, `has_accepted_extension`, moved from `upload.py:41-65`.
- `backend/api/upload.py` — imports those names back (move only).
- `backend/api/report_rules.py` — new: `MSG_UPLOAD_SUPERSEDED`, `MSG_EXPORT_BLOCKED`,
  `MSG_PDF_FAILED`, `MSG_EMAIL_UNAVAILABLE`, `MSG_SERVER_ERROR`, `MSG_BAD_REQUEST_FORMAT`,
  `AcceptanceRequest`, `EmailRequest` and `pdf_for_session`.
- `backend/api/routes_report.py` — imports them back; `_pdf_for_session = pdf_for_session` (move
  only).
- `backend/main.py` — imports `MSG_SERVER_ERROR` and `MSG_BAD_REQUEST_FORMAT` from `report_rules`
  (move only; `test_api_app.py:18` still imports `MSG_SERVER_ERROR` from `backend.main`).
- `backend/browser/__init__.py` — new, empty.
- `backend/browser/dispatch.py` — new: `BrowserEngine` (4.1).
- `backend/tests/test_browser_dispatch.py` — new: server-vs-dispatcher equality, and the
  FastAPI-free import in a fresh interpreter (10.2).
- `backend/tests/test_browser_messages.py` — new: the JS message constants equal the Python ones.
- `backend/tests/test_pages_tools.py` — new: the `tools/pages/` tools and the gate vectors (10.2).

**Frontend.**
- `frontend/src/api/client.js` — four browser branches guarded by `import.meta.env.MODE === 'pages'`
  (`transport`, `discardWorkbookOnExit`, `uploadWorkbook`, `previewSource`), the helper that loads
  the browser edition once, and the idle check every 60 s and on `visibilitychange` (4.3).
- `frontend/src/main.jsx` — imports `fonts.css`; the Pages-only StrategyPie preload (4.5, 4.6).
- `frontend/index.html` — the Google Fonts comment and links (lines 11-15) removed. Self-hosted
  fonts in every build and the move-only backend refactor above are the only deliberate changes
  to the local run, Databricks and `frontend/dist` (1.4, 4.5).
- `frontend/src/styles/fonts.css` — new: the 27 `@font-face` blocks.
- `frontend/src/assets/fonts/` — new: 9 `woff2` files and 2 OFL licence texts.
- `frontend/src/engine/browserServer.js` — new: `createBrowserServer`: routes, sign-in gate,
  marker in `sessionStorage`, sharing over `BroadcastChannel`, `checkIdle`, lockout, PDF cache
  (4.3, 4.4).
- `frontend/src/engine/engineHost.js` — new: `createEngineHost`: blob bootstrap with a dynamic
  `import()`, the `loaded` handshake, the CSP log line, worker lifecycle, generation, epoch and
  the `crashed` flag (4.2).
- `frontend/src/engine/engine.worker.js` — new: Pyodide start-up and calls; posts `loaded` and
  forwards CSP violations.
- `frontend/src/engine/buildInputs.js` — new: the only module with Vite-only inputs
  (`?worker&url`, `__FMEA_ENGINE__`, and `markerKey` from `import.meta.env.BASE_URL`) (4.2).
- `frontend/src/engine/installCore.js` — new: the core and assets JSON into Pyodide's memory
  filesystem (shared with the parity harness).
- `frontend/src/engine/gate.js` — new: hash parsing and the scrypt check.
- `frontend/src/engine/serverMessages.js` — new: JS copies of the server messages.
- `frontend/vite.pages.config.js` — new: the Pages build (4.6); reads `FMEA_PAGES_BASE` and
  `FMEA_ENGINE_PATHS`. No `.env` file is added: `--mode pages` selects the browser edition.
- `frontend/package.json`, `frontend/package-lock.json` — `@noble/hashes` exactly 2.5.0. No npm
  script is added: the Pages build runs with the commands in 4.6.
- `frontend/dist/` — rebuilt with the default build and committed, as usual.

**Tools** (`tools/pages/`). Each writes only to its `--out` or the folders named in 7.1 (7.2,
"Where tools write").
- `engine-manifest.json` — new: every engine file with its source URL and checksum.
- `fetch_engine.py` — new: downloads and verifies the engine files (CI only).
- `build_core_bundle.py` — new: lists files with `git ls-tree -r --name-only HEAD`, reads the
  allowlisted ones with `git show HEAD:<path>` and writes `fmea-core-<12 hex>.json`,
  `fmea-assets-<12 hex>.json` (fonts and logo), `fmea-lock.json` (from the Pyodide lock in
  `--cache`) and `engine-paths.json` (4.2).
- `assemble_site.py` — new: completes `frontend/dist-pages/` from the allowlist (the engine
  files, `404.html` for the root target only, and an empty `.nojekyll` for both targets) and
  writes `site-files.sha256` to `--meta`; with `--gate-test`, the test `gate.json` and
  `gate-test-password.txt` (7.1).
- `check_data_guard.py` — new: `FORBIDDEN_EXTENSIONS`; modes `staged`, `git [--range]`,
  `site [--files]` and `gh-pages [--index]` (7.2).
- `check_password_hash.py` — new: a missing, invalid or default hash, or one that matches the
  development password (constant `DEV_PASSWORD`), fails.
- `publish_gh_pages.py` — new: writes the target folder; keeps `retention.json` (7 days,
  `--purge`); removes `try/` at switch-over (7.4).
- `check_default_build.py` — new: `frontend/dist` holds no browser-edition code, no CSP meta and
  only allowlisted files.
- `install_git_hooks.py` — new, **only if item 13d is approved**: the local safety net (7.5).
- `serve_site.py` — new: a local static server like Pages, with a request log and `--faults`.
- `make_large_workbook.py` — new: the SYNTHETIC 3 × 1,500-row workbook.
- `parity/native_outputs.py`, `parity/run_parity.mjs`, `parity/compare.py` — new: the parity
  harness (10.3).
- `unit/*.test.mjs` — new: the Node unit tests (10.4).
- `unit/gate-vectors.json` — new: `gate.js` vectors made with `passwords.py` from throwaway
  passwords used nowhere else, plus malformed hashes.
- `e2e/package.json`, `e2e/package-lock.json` (Playwright pinned exactly),
  `e2e/playwright.config.js`, `e2e/logging_proxy.py`, `e2e/background-hosts.json`,
  `e2e/tests/*.spec.js` — new: the Playwright suite (10.4).

**Repository.**
- `.github/workflows/pages.yml` — new: the workflow in 7.1.
- `.gitignore` — line 22 deleted and the 7.3 block appended, in the first commit on `main` (11.1).
- `README.md`, in the switch-over merge (11.4):
  - the "Public site (browser edition)" section (9.6);
  - the top lines (`README.md:3-5`) drop the "while it wakes up" clause, which describes Render's
    cold start;
  - the one-time-use and "Use one tab at a time" notes (`README.md:179`, `:1505`) are scoped to
    the local app;
  - a bullet in "Security notes" (`README.md:1395`).
- `docs/CONTRACT.md`, in the same merge:
  - §1 layout and §2 interfaces (`BrowserEngine`, `upload_rules`, `report_rules`);
  - a new §4.3 on the browser edition, and a §4.1 note on independent tabs on the public site;
  - §6: the Pages build, CSP and self-hosted fonts;
  - §7: the "tie the report to the page" request is resolved on the public site;
  - a Change log entry.
- `docs/superpowers/specs/2026-12-15-browser-edition-design.md` — this document, and only this
  file: the working notes behind it are never copied into the repository.

**Local only, never committed** (only if item 13d is approved, 7.5):
- `.git/hooks/pre-commit`, `.git/hooks/fmea_data_guard.py` and lines in `.git/info/exclude`,
  written by `install_git_hooks.py`.
- The local auto-commit hook (`.claude/hooks/auto_commit_push.py`, ignored by `.gitignore:24-25`)
  runs the `staged` check after its `git add -A`.

**Branch `gh-pages`** (written by the `publish` job; by hand only for a rollback (11.6) or a
`--purge` (7.4), always in a temporary worktree outside the project folder with explicit-path
staging): the site of 7.2 at the root, or in
`try/` during rollout, with the real `gate.json` and one `retention.json` per site folder (7.4).

**Later (11.5, after the user deletes the Render service):**
- delete `render.yaml`;
- `README.md`: remove the Render references only: the section "Deploying to Render (public link)"
  (`README.md:1354-1391`), its Contents entry (`:45`) and the structure line (`:284`);
- `docs/CONTRACT.md:50`: remove the `render.yaml` line.
