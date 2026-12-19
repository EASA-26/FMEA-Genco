# FMEA Report Browser Edition Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the public link `https://easa-26.github.io/FMEA-Genco/` into the app itself: the
unchanged Python core runs inside the visitor's browser tab, so the workbook, the report and the
PDF never leave the PC and are never stored.

**Architecture:**
- **Same core, in the browser.** Pyodide 314.0.8 runs the existing Python core in a module Web
  Worker. `backend/browser/dispatch.py` (`BrowserEngine`) answers the server's report routes with
  the same statuses and messages.
- **An in-page "server".** `frontend/src/engine/browserServer.js` answers `client.js`'s `/api`
  calls as real `Response` objects: sign-in gate, per-tab marker shared over a
  `BroadcastChannel`, idle check, PDF cache. `engineHost.js` owns the worker's lifecycle.
- **Static publishing with gates.** `.github/workflows/pages.yml` tests, checks parity, guards
  the data and publishes to `gh-pages`. Only GitHub Pages serves files; nothing is ever posted.

**Tech Stack:**
- Backend: Python 3.11 syntax (FastAPI server unchanged; pydantic, openpyxl, reportlab), pytest.
- Browser: Pyodide 314.0.8 (CPython 3.14.2), `@noble/hashes` 2.5.0, React 19 + Vite 8.
- Tools and CI: stdlib Python tools in `tools/pages/`, Node 24 `node:test`, Playwright (pinned),
  GitHub Actions, PyMuPDF (test only).

**Spec:** `docs/superpowers/specs/2026-12-15-browser-edition-design.md` (read it before any task;
"spec 4.2" means its section 4.2).

## Global Constraints

- **Places.** `<project>` = the project folder on `main`, with no uncommitted tracked changes. If
  `git -C <project> symbolic-ref --short HEAD` does not print `main`, or
  `git -C <project> status --porcelain --untracked-files=no` prints anything, stop and ask the
  user to finish, merge or park the current branch first (the user decides).
  `<common-dir>` = the output of `git -C <project> rev-parse --path-format=absolute --git-common-dir`.
  `<prep>` = a temporary worktree on `prep/main-first` (T01–T04). `<worktree>` = the feature
  worktree on `feature/browser-edition`. `<tmpwt>` = a temporary worktree on `chore/render-off`
  (T35). `<scratch>` = a new temporary folder outside every repository. `<prep>`, `<worktree>` and `<tmpwt>` sit outside the project
  folder and outside any cloud-synced folder (spec 11.1).
- **Never change tracked files in `<project>`** except in T04, T34 and T35: a local hook
  auto-commits and pushes anything changed there on `main` at the end of every reply, and pushes
  unpushed commits too. All feature work happens in `<worktree>`.
- **Where commands run.** Every shell call starts in `<project>` and forgets any `cd`. From T05 to
  T33 (and T34 Steps 2–5) begin every command with `cd "<worktree>" &&` or use
  `git -C "<worktree>"`, and create or edit files only by `<worktree>/…` paths. The same holds
  for `<prep>` in T01–T03 and for `<tmpwt>` in T35. If `git rev-parse --show-toplevel` prints the
  project folder during feature work, stop.
- **gh-pages.** Only CI's `publish` job writes `gh-pages`. By hand only for the spec 11.6 rollback
  or a spec 7.4 `--purge`, after the user's yes, in a temporary worktree outside the project
  folder (`git fetch origin gh-pages`, then `git worktree add --detach <temp folder> origin/gh-pages`),
  staging explicit paths and running `python tools/pages/check_data_guard.py gh-pages <temp folder> --index`
  (from the project folder, as spec 11.6) before the commit and push. Never check out `gh-pages`
  in `<project>`: there `.gitignore` disappears and ignored workbooks become stageable.
- **Work in `<project>` is one uninterrupted sequence inside a single reply** (checkout or merge,
  scan, commit, push back to back). Tests run before it in `<prep>`, `<worktree>` or `<tmpwt>`,
  and only read-only after it. On any failure, `<project>` is restored to `HEAD` before the reply
  ends: `git -C <project> merge --abort` for a merge, or
  `git -C <project> restore --source=HEAD --staged --worktree -- <the same paths>` for checked-out
  paths (this also removes newly added files from the index and the disk).
- **Main first.** The first commit on `main` holds only the spec 7.3 `.gitignore` changes,
  `tools/pages/check_data_guard.py` and its tests (plus `tools/pages/install_git_hooks.py` if
  13d is yes). It is made in T04, only after the user approves it. With 13d, T04's last step
  installs the safety net right after that commit (spec 11.1 step 1); T03 changes no local
  setting.
- **Approval points stay with the user.** Every step written "Ask the user" stops until the user
  answers. Never merge, publish or switch anything without that answer.
- **Downloads.** The font files (D6) are approved once. The engine files (T10), `@noble/hashes`
  (T13) and Playwright with its Firefox build (T25) are asked for first. A no in T10 or T13 stops
  the plan (the pins need them). A no in T25 leads to a smaller question: the npm version
  information alone, to write `tools/pages/e2e/package-lock.json`; then e2e runs only in CI. Any
  other download on the PC is an "Ask the user" step. CI downloads only what spec 7.1 lists.
- **Pins.** Pyodide 314.0.8 and its 7 lock wheels; PyPI openpyxl 3.1.5, et_xmlfile 2.0.0,
  reportlab 4.5.1 (spec 4.2); `@noble/hashes` exactly 2.5.0; `@playwright/test` exactly the
  version chosen in T25; Python 3.14.6 and Node 24 in CI; GitHub-owned actions by full commit SHA.
- **CSP (exact):** `default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src blob:; connect-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; frame-src blob:; object-src 'self' blob:; base-uri 'none'; form-action 'none'`.
  If Pyodide needs `'unsafe-eval'` or a PDF viewer needs a looser CSP, stop: the user decides.
- **Numbers.** Engine start timeout 180000 ms; idle limit 60 min; ask wait 200 ms; one activity
  message a minute; `gate.json` timeout 30 s; lockout 5 failures in 5 min per normalised
  username; 1024 code points; upload limit 20 MB; retention 7 days; parity case timeout 300 s.
- **Exact copy.** Every UI and API message comes from the server modules or the spec, never
  retyped by hand (`serverMessages.js` is checked by a test). Tool and CI messages are fixed,
  word for word, in the task that defines them. Items 13a, 13b and 13c stay at their defaults:
  no wording changes.
- **Conditional work.** 13d is T03, plus T04 Step 5 (install) and T34 Step 10 (refresh), which
  run only when T03 was done. 13e is T29. Each starts
  with its own "Ask the user" step. With 13e memory only (user, 2026-12-18), the 1 GiB heap limit gates publishing (T29) and the manual budgets never gate:
  every timing is recorded and reported only (T30 reports the CI figures, T32 the manual ones).
- **Server builds (D12).** `frontend/vite.config.js` stays unchanged (the same blob as at
  `fcebf11`, checked by T19). Browser-edition code
  sits only behind `import.meta.env.MODE === 'pages'` or in files reached by a dynamic import from
  inside that guard. Existing tests are never edited. No npm script is added.
- **Build commands** (from `frontend/`):
  - default-build check (never writes `frontend/dist`):
    `node -e "import('vite').then(v => v.build({ build: { outDir: '<scratch>/dist-check', emptyOutDir: true } })).then(() => process.exit(0))"`;
  - `frontend/dist` is rebuilt first in T19:
    `node -e "import('vite').then((vite) => vite.build()).then(() => process.exit(0), (err) => { console.error(err); process.exit(1); })"`;
    any later commit that touches `frontend/src/**` or `frontend/index.html` (an e2e or CI fix)
    repeats it, commits `frontend/dist` with it and runs `python tools/pages/check_default_build.py`
    (D12, spec 4.6); T34 checks this before the merge;
  - Pages build, local (with `FMEA_PAGES_BASE` and `FMEA_ENGINE_PATHS` set — in PowerShell as in
    T17 Step 7 (`$env:FMEA_PAGES_BASE = '/FMEA-Genco/try/'`), or in Git Bash only together with
    `MSYS2_ENV_CONV_EXCL=FMEA_PAGES_BASE`, because Git Bash otherwise rewrites a value that starts
    with `/` into a Windows path; the same applies to `npx playwright test` in `tools/pages/e2e/`
    and to every other local step that sets `FMEA_PAGES_BASE`):
    `node -e "import('vite').then((vite) => vite.build({configFile: 'vite.pages.config.js', mode: 'pages'})).then(() => process.exit(0), (err) => { console.error(err); process.exit(1); })"`;
    in CI `npx vite build --config vite.pages.config.js --mode pages`. Never `npm run build`.
- **Test commands.** Python: `python -m pytest backend/tests -q` from the checkout root, always
  with `FMEA_SAMPLE_WORKBOOK` unset (Git Bash: `env -u FMEA_SAMPLE_WORKBOOK python -m pytest backend/tests -q`);
  never set it. This matters most in `<project>` (T04 Step 4, T34 Step 7). Node
  units: `node --test "tools/pages/unit/*.test.mjs"`. E2E: `npx playwright test` in
  `tools/pages/e2e/` with the environment of T25.
- **Tests that run in CI too.** CI's pytest steps run with `GITHUB_ACTIONS=true` and
  `GITHUB_STEP_SUMMARY` set: a test of a tool that reads either sets or clears both
  (`monkeypatch.setenv`/`delenv`, an explicit `env` for subprocesses) and points a summary at a
  `tmp_path` file. This PC and `windows-latest` set `core.autocrlf=true`: tests compare blobs
  (`git rev-parse <rev>:<path>`) or normalise `\r\n` to `\n`, never working-tree bytes against
  `git show` output.
- **Tools** (`tools/pages/`). A tool that imports `backend` first inserts the repository root at
  `sys.path[0]` (`Path(__file__).resolve().parents[2]`; `parents[3]` in `tools/pages/parity/`),
  and loads `tools/make_synthetic_workbook.py` by path as `conftest._load_synthetic_module` does.
  A tool that writes checks its output option with `check_data_guard.output_dir` before reading
  any input.
- **No committed file looks like a forbidden type** (spec 7.2). No committed file may hold
  `%PDF-` in its first 1024 bytes or start with a spec 7.2 signature, or CI's `git` mode fails.
  Write signature constants as `bytes.fromhex(...)` or split literals (`b"%" + b"PDF-"`), and
  build fake PDF and zip bytes at run time. T01's `test_new_tool_and_test_files_pass_the_guard`
  checks every untracked, not-ignored file before its first commit.
- **Where tools write (spec 7.2).** Default output is a new temp folder; a path inside the work
  tree is refused unless git ignores it. Only `assemble_site.py` and the Pages build write
  `frontend/dist-pages/`.
- **SYNTHETIC data only.** Tests use `tools/make_synthetic_workbook.py`,
  `tools/pages/make_large_workbook.py` and the PDF fixtures. Never open or name the workbooks in
  the project root. Hashes in tests are made at test time from throwaway passwords. The one
  exception is `tools/pages/unit/gate-vectors.json`, made once in T13 from throwaway passwords
  used nowhere else (spec 14). The plan text never holds a password or a hash.
- **Public repository.** Never write a password, a password hash, a person's name or email, a
  staff number, a real workbook, station or plant name, a user-profile or cloud path, or the name
  of the web-filter product (say "the corporate web proxy"). Never upload test results, traces
  or downloads from CI.
- **Commits.** One commit per task, explicit paths only (never `git add -A` or `git add .`). A
  step written **Commit:** `<paths>` — `<subject>` means, in the task's checkout:
  1. `git add -- <paths>`;
  2. `python -I tools/pages/check_data_guard.py staged` → last line `Data guard: OK (staged)`
     (every commit, with or without item 13d; it installs nothing);
  3. write `<scratch>/msg.txt` = the subject, a blank line, the step's body text if it gives one
     (then another blank line), and `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`;
  4. the forbidden-terms scan written out in T01 Step 8, against
     `<project>/.claude/hooks/forbidden-terms.txt` (a local, ignored file): it counts terms in
     the staged contents, the staged paths and the message and prints only that count, which
     must be `0`; never print the terms;
  5. `git commit -F <scratch>/msg.txt`.

  T01, T04, T34 and T35 write their commit steps out in full; the T34 Step 6 merge, committed by
  `git merge -F`, relies on its task's `git` mode checks instead of step 2.
- **Task conventions.** T05–T33 run in `<worktree>` as "Where commands run" says; a task names
  its place only when it differs. **Consumes** lists every earlier name a task uses, test helpers
  included; **Produces** every name and exact text later tasks or tests rely on.

## Review Focus

1. **A multi-word, accented or emoji site password** (the README advises five random words):
   it must match exactly as `passwords.py` does, is never trimmed, and 1024 code points are
   counted as Python counts them (test: T13 `every vector gives the stated result`,
   `credentialsMatch never trims the password`).
2. **A workbook the browser cannot read** (an online-only file in a cloud-synced folder): the
   upload answers 400 "The upload did not finish. Please try again.", nothing reaches the engine
   and nothing is reset (test: T16 `engineUpload: a read error answers 400 MSG_INCOMPLETE and posts nothing`).
3. **The hash pasted into GitHub with its `ADMIN_PASSWORD_HASH=` prefix, quotes or a trailing
   newline:** prefix and quotes are refused with a hint and nothing is published; surrounding
   whitespace is trimmed in `gate.json` (test: T21 `test_prefixed_or_quoted_value_is_refused`,
   `test_whitespace_around_the_value_is_trimmed`).
4. **Preview and Download pressed together, or Preview again after Accept/Undo:** one Blob and
   one object URL per (epoch, pdfVersion), the export gate re-runs each time, and the URL is
   revoked at every reset (test: T16 `two pdf calls of one version share one Blob and one object URL`).
5. **`pagehide` during an upload:** the abort's reset queues a restart, then `discardNow()` must
   cancel it, and no worker restarts after the page is hidden. No test loads `client.js` and no
   e2e test covers `pagehide`, so review the `client.js` branch order: every new line sits inside
   the MODE guard (owner: T17, review; test: T14 `discardNow cancels a queued restart, stops a starting worker, answers waiting calls and leaves stopped`).

## File Structure

**Repository and safety (main first)**
- `.gitignore` — line 22 removed; the spec 7.3 block (forbidden types, outputs, root allowlist).
- `tools/pages/check_data_guard.py` — forbidden types, allowlists, modes `staged`, `git`,
  `site`, `gh-pages`; shared helpers (`FIXED_NAMES`, `canonical_json`, `engine_folder_name`,
  `output_dir`).
- `tools/pages/install_git_hooks.py` — only with 13d: local pre-commit hook and exclude lines
  (built in T03, run on the PC by T04's last step).

**Backend** (move-only refactor plus the dispatcher)
- `backend/api/upload_rules.py`, `backend/api/report_rules.py` — FastAPI-free helpers moved out
  of `upload.py`, `routes_report.py` and `main.py`, which import them back.
- `backend/browser/__init__.py`, `backend/browser/dispatch.py` — `BrowserEngine`.
- `backend/tests/test_browser_dispatch.py`, `test_browser_messages.py`, `test_pages_tools.py`.

**Frontend**
- `frontend/src/engine/` — `serverMessages.js` (message copies), `gate.js` (scrypt check),
  `installCore.js` (core into Pyodide), `engine.worker.js` (the worker), `engineHost.js`
  (lifecycle), `browserServer.js` (routes, sign-in, marker, PDF cache), `buildInputs.js`
  (Vite-only inputs).
- `frontend/src/api/client.js` — four guarded browser branches, the loader and the idle timer.
- `frontend/src/main.jsx` — `fonts.css` import; Pages-only StrategyPie preload.
- `frontend/index.html` — Google Fonts links removed; `frontend/src/styles/fonts.css` and
  `frontend/src/assets/fonts/` — self-hosted fonts and licences.
- `frontend/vite.pages.config.js` — Pages build (base, mode, CSP meta, ES worker, engine paths).
- `frontend/package.json`, `package-lock.json` — `@noble/hashes` 2.5.0; `frontend/dist/` rebuilt.

**Engine and site tools** (`tools/pages/`)
- `engine-manifest.json`, `fetch_engine.py` — the pin and the verified download (CI).
- `build_core_bundle.py` — core and assets JSON, `fmea-lock.json`, `engine-paths.json`.
- `assemble_site.py`, `check_default_build.py`, `check_password_hash.py`, `publish_gh_pages.py`.
- `serve_site.py`, `make_large_workbook.py`.
- `parity/native_outputs.py`, `parity/run_parity.mjs`, `parity/compare.py` — parity harness.
- `unit/*.test.mjs`, `unit/fakes.mjs`, `unit/gate-vectors.json` — Node unit tests.
- `e2e/` — `package.json`, `package-lock.json`, `playwright.config.js`, `logging_proxy.py`,
  `background-hosts.json`, `tests/*.spec.js`, `tests/fixtures.js`, `tests/global-setup.js`.

**CI and docs**
- `.github/workflows/pages.yml` — `verify` and `publish` jobs (spec 7.1).
- `README.md`, `docs/CONTRACT.md` — public-site section and contract changes, shipped in the
  switch-over merge; Render references removed later (T35).

**Order of work and approval points**
1. T01–T02 in `<prep>`: data guard and `.gitignore`.
2. **Ask: item 13d** (T03). On yes, the installer is built and tested in `<prep>`; nothing on the
   PC changes yet.
3. **Ask: the first commit on `main`** (T04): tests in `<prep>`, then checkout, scan, commit and
   push in `<project>` in one sequence; with 13d, the safety net is installed right after the push.
4. T05: create `<worktree>`. T06–T09: refactor, dispatcher, message copies.
5. **Ask: engine download on the PC** (T10). T11–T12: bundles and worker.
6. **Ask: `@noble/hashes` download** (T13). T14–T17: host, in-page server, wiring.
7. T18–T19: fonts (approved D6 download), default-build guard, rebuilt `frontend/dist`.
8. T20–T24: site tools and parity. **Ask: Playwright download** (T25; on no, the smaller
   lock-file question). T26–T27: e2e tests.
9. T28: workflow. **Ask: item 13e** (T29).
10. **Ask: push the feature branch** (T30); `verify` green, `publish` stops on purpose; the CI
    timings and heap are reported to the user.
11. **Ask: publish the test copy `/try/`** (T31); the user does the GitHub steps, guided.
12. **User acceptance** in Chrome and Edge (T32). T33: README and CONTRACT.
13. **Ask: switch-over** (T34): `main` is merged into the feature branch and tested in
    `<worktree>`; then merge and push in `<project>` in one sequence; the root becomes the app;
    `/try/` removed.
14. **Later, ask: Render off** (T35): the user deletes the service; the Render references are
    removed and tested in `<tmpwt>`, then fast-forwarded onto `main` and pushed.
15. Rollback is the runbook of spec 11.6 (no task); a single bad file is removed with
    `publish_gh_pages.py --purge` in the same kind of temporary worktree (spec 7.4).

---

## Phase 1 — Safety first on main

Delivers the data guard (`tools/pages/check_data_guard.py`), the spec 7.3 `.gitignore` block and, only if the user said yes to item 13d, the local safety net, all built in the `<prep>` worktree and then landed on `main` in one approved commit; with 13d the safety net is installed right after that commit.
Done when `python -m pytest backend/tests -q` passes on `main`, `python -I tools/pages/check_data_guard.py git` prints `Data guard: OK (git)`, the commit is pushed, `<project>` has no tracked changes, and `<prep>` is removed.

### Task 1: Data guard: repository modes and the .gitignore safety block

**Files:**
- Create: `tools/pages/check_data_guard.py`
- Modify: `.gitignore:22` (delete the line); append the spec 7.3 block after `.gitignore:25`
- Test: `backend/tests/test_pages_tools.py` (create)

**Interfaces:**
- Consumes: `tools/make_synthetic_workbook.py` (`build_clean_workbook() -> bytes`) for real
  workbook bytes in tests (the `clean_workbook_bytes` fixture of `backend/tests/conftest.py`).
- Produces (`tools/pages/check_data_guard.py`, one self-contained stdlib file, runnable as
  `python -I tools/pages/check_data_guard.py <mode> …` with the repository root as cwd):
  - `FORBIDDEN_EXTENSIONS: tuple[str, ...]` = the 30 extensions of spec 7.2 in spec order,
    lower-case with the dot (`.xlsx` … `.har`).
  - Content signatures (spec 7.2 exact bytes): `%PDF-` anywhere in the first 1024 bytes;
    `PK\x03\x04` at the start or `PK\x05\x06` in the last 65,557 bytes; OLE2
    `D0 CF 11 E0 A1 B1 1A E1`; gzip `1F 8B`; 7z `37 7A BC AF 27 1C`; RAR `52 61 72 21 1A 07`;
    xz `FD 37 7A 58 5A 00`; bzip2 `42 5A 68`; RTF `{\rtf` (all "at the start" except PDF and
    the zip end record). In the source every signature is written as `bytes.fromhex("…")`,
    so the guard file itself never holds `%PDF-` near its start.
  - `REPO_ALLOWLIST: dict[str, str]` = exactly `design-preview/front-page-preview-rev4.pdf` and
    `design-preview/front-page-preview-rev5-liberation.pdf` → the 64-hex sha256 of each file's
    content at `fcebf11` (computed with `git show fcebf11:<path>`; written as literals).
  - `IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")`;
    `IMAGE_FOLDERS = ("frontend/src/assets/", "frontend/dist/assets/", "backend/assets/", "design-preview/")`.
  - `forbidden_type(path: str, data: bytes) -> str | None` (reason text or None; extension test
    is case-insensitive).
  - `path_rule(path: str) -> str | None` (spec 7.2 path rules: `frontend/public/` only
    `favicon.svg`; `frontend/dist/` only `index.html`, `favicon.svg`,
    `assets/*.{js,css,png,woff2,svg}`; images only inside `IMAGE_FOLDERS`).
  - `check_repo_file(path: str, data: bytes) -> list[str]` (an allowlisted path passes only
    with its pinned sha256; otherwise forbidden type and path rules apply).
  - `check_staged(repo: Path) -> list[str]`: paths from
    `git diff --cached --name-only -z --diff-filter=ACMRT`, content from `git show :<path>`.
  - `check_git(repo: Path, rev_range: str | None) -> list[str]`: every path of `git ls-files`
    (content `git show :<path>`), plus, with a range `A..B`, every file added or changed by each
    commit of `git rev-list A..B` (per commit
    `git diff-tree -r -z --no-commit-id --name-only --root -m --first-parent --diff-filter=ACMRT <sha>`,
    content `git show <sha>:<path>`). When `A` is all zeros, unknown, or not an ancestor of `B`
    (`git merge-base --is-ancestor A B` fails), every commit of `git rev-list B` is checked.
  - CLI: `staged`; `git [--range A..B]`. Output: one line per problem `<path>: <reason>` (never
    content); last line `Data guard: <n> problem(s). Nothing may be committed or published.`
    or `Data guard: OK (<mode>)`. Exit 0 / 1 / 2.
- Produces (`.gitignore`): line 22 removed; the spec 7.3 block appended verbatim (its first
  line is `# Never committed: reports, office files, archives, mail files and browser-edition outputs.`).
- Produces (`backend/tests/test_pages_tools.py`, the shared test helpers every later task reuses):
  `REPO_ROOT = backend.settings.PROJECT_ROOT`; `load_tool(relpath: str) -> types.ModuleType`;
  `git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess` (bytes
  output); `make_repo(tmp_path: Path) -> Path`; and `GUARD`, `guard`, `run_guard`,
  `ignored_paths` (Step 2).

- [ ] **Step 1: Create `<prep>` and check the baseline.** The project folder is on `main`, where
  a local hook commits and pushes every change at the end of each reply. Half-done work must
  never sit there, so Tasks 1–3 run in a separate worktree. Choose `<prep>`: a new folder
  outside the project folder and outside any cloud-synced folder (for example
  `"$(mktemp -d)/prep"` in Git Bash). The engineer workbooks of the project root do not exist there.
  ```bash
  git -C <project> branch --list prep/main-first      # prints nothing
  git -C <project> worktree add -b prep/main-first <prep> main
  cd <prep> && python -m pytest backend/tests -q       # baseline: all pass
  ```

- [ ] **Step 2: Write the failing tests** in the new `backend/tests/test_pages_tools.py`
  (`from __future__ import annotations`, Python 3.11 syntax). Module-level helpers:
  - `git(repo, *args, check=True)`: `subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=check)`.
  - `make_repo(tmp_path)`: creates the folder it is given (`mkdir(parents=True, exist_ok=True)`),
    runs `git init -q -b main` in it, sets `user.name SYNTHETIC`,
    `user.email synthetic@example.invalid` and `core.autocrlf false`, and returns it. Tests that
    need other folders beside the repository pass a subfolder, for example `tmp_path / "repo"`.
  - `load_tool(relpath)`: `importlib.util.spec_from_file_location("pages_tool_" + Path(relpath).stem, REPO_ROOT / "tools" / "pages" / relpath)`;
    the module goes into `sys.modules` under that name before `exec_module` (dataclasses need it).
  - `GUARD = REPO_ROOT / "tools" / "pages" / "check_data_guard.py"`; `guard = load_tool("check_data_guard.py")`.
  - `run_guard(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]`:
    `[sys.executable, "-I", str(GUARD), *args]`, `cwd=cwd`, `capture_output=True`, `text=True`.
  - `ignored_paths(paths: list[str]) -> set[str]`: `git check-ignore --no-index --stdin -z`, cwd
    `REPO_ROOT` (read-only), the paths NUL-joined on stdin, `check=False`; returns the NUL-split
    stdout. It is the batch form of `git check-ignore --no-index -q <path>`.
  - `SIGNATURE_SAMPLES: dict[str, bytes]`, built only with `bytes.fromhex` (never a literal
    signature): `"pdf-at-500": b"x" * 500 + bytes.fromhex("255044462d") + b"1.7\n"`,
    `"zip-start": bytes.fromhex("504b0304") + bytes(26)`,
    `"zip-end-record": b"y" * 100 + bytes.fromhex("504b0506") + bytes(18)`, and
    `bytes.fromhex(h) + bytes(8)` for `"ole2"` `d0cf11e0a1b11ae1`, `"gzip"` `1f8b`, `"7z"`
    `377abcaf271c`, `"rar"` `526172211a07`, `"xz"` `fd377a585a00`, `"bzip2"` `425a68`, `"rtf"` `7b5c727466`.

  Tests (`PLAIN = b"plain text\n"`):
  - `test_each_forbidden_extension_is_refused` (parametrized over `guard.FORBIDDEN_EXTENSIONS`):
    `len(guard.FORBIDDEN_EXTENSIONS) == 30`; `guard.forbidden_type(f"backend/probe{ext}", PLAIN) is not None`.
  - `test_extension_check_ignores_case`: `notes/REPORT.PDF`, `Data.XLSX`, `Plan.Xlsm` are each
    refused with `PLAIN`; `guard.forbidden_type("notes.txt", PLAIN) is None`.
  - `test_each_content_signature_is_caught_in_a_txt_file` (parametrized over `SIGNATURE_SAMPLES`):
    `guard.forbidden_type("notes.txt", data) is not None`.
  - `test_design_pdfs_pass_only_with_their_pinned_content`: `len(guard.REPO_ALLOWLIST) == 2`; for
    each `rel`, `guard.check_repo_file(rel, (REPO_ROOT / rel).read_bytes()) == []` and
    `guard.check_repo_file(rel, b"%" + b"PDF-1.7 SYNTHETIC\n") != []`.
  - `test_synthetic_fixture_name_is_not_allowlisted(clean_workbook_bytes)`:
    `guard.check_repo_file("backend/tests/fixtures/SYNTHETIC_x.xlsx", clean_workbook_bytes) != []`.
  - `test_path_rules` (parametrized `(path, allowed)`; `(guard.path_rule(path) is None) == allowed`):
    `frontend/public/robots.txt` False, `frontend/public/favicon.svg` True,
    `frontend/dist/assets/a.js` True, `frontend/dist/assets/a.map` False,
    `frontend/dist/other.html` False, `docs/shot.png` False, `frontend/src/assets/a.png` True.
  - `test_tracked_tree_passes`: `guard.check_git(REPO_ROOT, None) == []`.
  - `test_staged_mode_refuses_a_renamed_workbook(tmp_path, clean_workbook_bytes)`: in
    `make_repo(tmp_path / "repo")` stage `readme.txt` (`b"SYNTHETIC\n"`): `run_guard(repo, "staged")`
    exits 0, last line `Data guard: OK (staged)`. Stage the workbook bytes as `notes.txt`: exit 1,
    one line starts with `notes.txt: `, last line
    `Data guard: 1 problem(s). Nothing may be committed or published.`
  - `test_git_range_catches_a_workbook_added_and_deleted(tmp_path, clean_workbook_bytes)`: commit
    `readme.txt` (`base` = `git rev-parse HEAD`), commit the workbook bytes as `data.txt`, commit
    its deletion. `guard.check_git(repo, None) == []`; `guard.check_git(repo, f"{base}..HEAD")`
    has exactly one entry, starting `data.txt: `; `run_guard(repo, "git", "--range", f"{base}..HEAD").returncode == 1`.
  - `test_git_range_from_zeros_checks_every_reachable_commit(tmp_path, clean_workbook_bytes)`:
    commit the workbook as `data.txt`, commit its deletion, commit `readme.txt`.
    `guard.check_git(repo, "0" * 40 + "..HEAD") != []`; the same for `"1" * 40 + "..HEAD"`
    (unknown base); `guard.check_git(repo, "HEAD~1..HEAD") == []`.
  - `test_gitignore_ignores_every_forbidden_extension`: with
    `probes = [f"backend/probe{ext}" for ext in guard.FORBIDDEN_EXTENSIONS]`, `ignored_paths(probes) == set(probes)`.
  - `test_gitignore_block_lists_only_forbidden_extensions`: `.gitignore` read with `read_text`
    (CRLF normalised), cut after its line `# Never committed: reports, office files, archives, mail files and browser-edition outputs.`;
    `exts = re.findall(r"^\*(\.[0-9a-z]+)$", block, re.M)`; `exts` is not empty and
    `set(exts) <= set(guard.FORBIDDEN_EXTENSIONS)`.
  - `test_gitignore_ignores_outputs_and_root_drops` (parametrized; `ignored_paths([path]) == {path}`):
    `.env.local`, `frontend/.env.pages.local`, `.venv-server/x`, `.venv-browser/x`,
    `frontend/dist-pages/index.html`, `.engine-cache/x`, `.parity-out/x`, `fmea-core-0.json`,
    `fmea-assets-0.json`, `engine-paths.json`, `fmea-lock.json`, `tools/pages/e2e/test-results/x`,
    `tools/pages/e2e/playwright-report/x`, `tools/pages/e2e/blob-report/x`, `notes.json`,
    `shot.png`, `.claude/hooks/x`, `.claude/settings.local.json`.
  - `test_gitignore_keeps_tracked_and_new_files_addable`: `ignored_paths(tracked + NEW_FILES) == set()`.
    `tracked` = `git ls-files -z` of `REPO_ROOT`. `NEW_FILES` = every new file that spec 14
    names, as full paths (`.github/workflows/pages.yml`, the backend and test files, the seven
    `frontend/src/engine/*.js`, `frontend/src/styles/fonts.css`, `frontend/vite.pages.config.js`,
    the ten `tools/pages/*.py`, `tools/pages/engine-manifest.json`, the parity, unit and e2e
    files), with `frontend/src/assets/fonts/x.woff2`, `frontend/src/assets/fonts/OFL-BarlowCondensed.txt`,
    `tools/pages/unit/gate.test.mjs`, `tools/pages/unit/fakes.mjs`,
    `tools/pages/e2e/tests/01-signin.spec.js`, `tools/pages/e2e/tests/fixtures.js` and
    `tools/pages/e2e/tests/global-setup.js` standing for the globbed folders.
  - `test_new_tool_and_test_files_pass_the_guard`: for every path of
    `git ls-files --others --exclude-standard -z` (cwd `REPO_ROOT`): read its working-tree bytes;
    when they hold no NUL, replace `\r\n` with `\n` (as git stores them); collect
    `{path: problems}` where `guard.check_repo_file(path, data)` is not empty; assert it is `{}`.

- [ ] **Step 3: Run the tests and see them fail.**
  Run: `python -m pytest backend/tests/test_pages_tools.py -q`
  Expected: collection ERROR, `FileNotFoundError` for `tools/pages/check_data_guard.py`.

- [ ] **Step 4: Implement `tools/pages/check_data_guard.py`** (stdlib only;
  `main(argv: list[str] | None = None) -> int`; `sys.exit(main())` under `__main__`):
  - `REPO_ALLOWLIST` literals (sha256 of the blobs at `fcebf11`; re-check each with
    `git show fcebf11:<path> | sha256sum`):
    `design-preview/front-page-preview-rev4.pdf` →
    `d094e2dd414848416aa1cd7c8160693bcf38d0321e818ffca367a9b128762da4`;
    `design-preview/front-page-preview-rev5-liberation.pdf` →
    `c64ae7b5c6b8fa22da5b4dd8b10bd91769cbc1dbcfbaad6a2336cd11ef6bbff9`.
  - Extension test: `path.lower().endswith(ext)`, so a bare `.pdf` name counts too. Content: the
    first matching signature only, so a file gives at most one type reason. `path_rule` works on
    the posix path; its suffix tests are case-insensitive.
  - Reason texts, exact: `forbidden file type (<ext>)`; `content looks like <kind>` with kind
    `a PDF`, `a zip archive`, `an OLE2 office or mail file`, `a gzip archive`, `a 7z archive`,
    `a RAR archive`, `an xz archive`, `a bzip2 archive` or `an RTF document`;
    `allowlisted name with other content (sha256 differs from the pin)`;
    `only favicon.svg may be committed in frontend/public/`;
    `not an allowed build file in frontend/dist/`; `image outside the asset folders`.
  - Problem lines are `<path>: <reason>`; a file found through a range commit gets
    ` (commit <first 12 hex of the sha>)` appended. Git output is read with `-z`, decoded as UTF-8.
  - Range: `A..B` with both parts non-empty, else an argparse error (exit 2). `A` is "unknown"
    when `git cat-file -e <A>^{commit}` fails, "all zeros" when it holds only `0`. A git
    command that fails prints `Data guard: cannot read <what>` and returns 2.

- [ ] **Step 5: Run the guard tests.**
  Run: `python -m pytest backend/tests/test_pages_tools.py -q -k "not gitignore"` → PASS.
  Run: `python -m pytest backend/tests/test_pages_tools.py -q -k gitignore` → FAIL for the first
  three `.gitignore` tests (for example `.docx` and `frontend/dist-pages/` are not ignored yet).

- [ ] **Step 6: Change `.gitignore`.** Delete line 22 (`!backend/tests/fixtures/SYNTHETIC_*.xlsx`).
  After line 25 (`.claude/hooks/`) add one blank line, then the spec 7.3 block verbatim, from
  `# Never committed: reports, office files, archives, mail files and browser-edition outputs.`
  to `!/tools/`. Keep every other line.

- [ ] **Step 7: Run everything.**
  Run: `python -m pytest backend/tests -q` → all pass, existing tests unchanged.
  Run: `python -I tools/pages/check_data_guard.py git` → exit 0, last line `Data guard: OK (git)`.

- [ ] **Step 8: Commit on `prep/main-first`** (cwd `<prep>`).
  ```bash
  git add .gitignore tools/pages/check_data_guard.py backend/tests/test_pages_tools.py
  python -I tools/pages/check_data_guard.py staged    # Data guard: OK (staged)
  ```
  Write `<scratch>/msg.txt`:
  ```
  feat(pages): data guard repository modes and .gitignore safety block

  Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
  ```
  Forbidden-terms scan, used before every commit of this plan. Run it in the committing
  checkout after staging; `<terms>` is `<project>/.claude/hooks/forbidden-terms.txt`. It prints
  only a count, which must be `0`; never print the terms.
  ```bash
  python -I -c "import pathlib,subprocess,sys; norm=lambda s: ' '.join(s.split()).lower(); terms=[norm(l) for l in pathlib.Path(sys.argv[1]).read_text(encoding='utf-8').splitlines() if l.strip() and not l.startswith('#')]; names=[n for n in subprocess.run(['git','diff','--cached','--name-only','-z','--diff-filter=ACMRT'],capture_output=True,check=True).stdout.decode('utf-8').split(chr(0)) if n]; blobs=[subprocess.run(['git','show',':'+n],capture_output=True,check=True).stdout for n in names]; texts=[norm(b.decode('utf-8','replace')) for b in blobs if b'\x00' not in b]+[norm(n) for n in names]+[norm(pathlib.Path(p).read_text(encoding='utf-8')) for p in sys.argv[2:]]; print(sum(t in x for x in texts for t in terms))" "<terms>" "<scratch>/msg.txt"
  ```
  Then `git commit -F <scratch>/msg.txt`.

### Task 2: Data guard: site and gh-pages modes, shared allowlists, output folders

**Files:**
- Modify: `tools/pages/check_data_guard.py` (Task 1)
- Test: `backend/tests/test_pages_tools.py` (append)

**Interfaces:**
- Consumes: T01 `check_repo_file`, `forbidden_type`, `FORBIDDEN_EXTENSIONS`, CLI framework; T01
  test helpers `REPO_ROOT`, `git`, `make_repo`, `guard`, `run_guard`.
- Produces (`tools/pages/check_data_guard.py`):
  - `PYODIDE_VERSION = "314.0.8"`
  - `CORE_FILES: tuple[str, ...]` = `backend/__init__.py`, `backend/settings.py`,
    `backend/api/__init__.py`, `backend/api/services.py`, `backend/api/upload_rules.py`,
    `backend/api/report_rules.py`, `backend/browser/__init__.py`, `backend/browser/dispatch.py`,
    `backend/sessions/__init__.py`, `backend/sessions/store.py`.
  - `CORE_DIRS = ("backend/config/", "backend/excel/", "backend/report/", "backend/pdf/")`
  - `ASSET_BINARY = ("backend/assets/fonts/LiberationSans-Regular.ttf", "backend/assets/fonts/LiberationSans-Bold.ttf", "backend/assets/fonts/LiberationSans-Italic.ttf", "backend/assets/fonts/LiberationSans-BoldItalic.ttf", "backend/assets/tnb-genco-logo.png")`
  - `ASSET_TEXT = ("backend/assets/fonts/LICENSE-LiberationFonts.txt",)`
  - `core_path_allowed(path: str) -> bool` (in `CORE_FILES`, or a `*.py` directly inside one of
    `CORE_DIRS`); `asset_path_allowed(path: str) -> bool`.
  - `canonical_json(obj: object) -> bytes` =
    `json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")`.
  - `engine_folder_name(manifest: dict, lock_bytes: bytes) -> str` =
    `"py-314.0.8-" + sha256(canonical_json(manifest) + lock_bytes).hexdigest()[:12]`.
  - `named_hash_ok(name: str, data: bytes) -> bool` (for `fmea-core-<12 hex>.json` /
    `fmea-assets-<12 hex>.json`: the 12 hex equal `sha256(data).hexdigest()[:12]`).
  - `FIXED_NAMES = ("index.html", "404.html", ".nojekyll", "favicon.svg", "gate.json", "retention.json")`
    (spec 7.4; the only definition, T22 uses `guard.FIXED_NAMES`).
  - `site_path_kind(relpath: str, engine_names: frozenset[str]) -> str | None` → `"fixed"` (a
    name in `FIXED_NAMES`), `"asset"` (`assets/*.js|css|png|woff2`), `"core"`, `"assets-json"`,
    `"engine"` (`engine/py-314.0.8-<12 hex>/<one of engine_names or fmea-lock.json>`), else None.
  - `RETAINED_ENGINE_NAME = re.compile(r"pyodide\.mjs|pyodide\.asm\.mjs|pyodide\.asm\.wasm|python_stdlib\.zip|fmea-lock\.json|[A-Za-z0-9_.!+-]+\.whl")`;
    `retained_engine_names(relpath: str) -> frozenset[str]` → `{name}` when the file name
    fullmatches `RETAINED_ENGINE_NAME`, else an empty frozenset.
  - `DEFAULT_MANIFEST = Path(__file__).with_name("engine-manifest.json")`;
    `load_manifest(path: Path) -> dict`.
  - `tree_hashes(root: Path) -> dict[str, str]` (posix relpath → sha256 hex, every file
    including dotfiles); `write_hash_list(path: Path, tree: dict[str, str]) -> None` and
    `read_hash_list(path: Path) -> dict[str, str]`, format one line per file
    `"<sha256 hex>  <relpath>\n"`, sorted by relpath.
  - `check_site(site: Path, manifest: dict, files_list: Path | None = None) -> list[str]` (spec
    7.2 site rules; `404.html` allowed here; `.nojekyll` must exist and be empty; `gate.json`
    exactly `{"v": 1, "hash": <str>}`; forbidden types only as manifest-pinned engine files
    `python_stdlib.zip` and the 10 wheels; core JSON `files` keys must pass `core_path_allowed`
    and `binary` must be empty; assets JSON keys must pass `asset_path_allowed`).
  - `check_retention(data: bytes) -> list[str]` (shape
    `{"<relpath>": {"superseded": "YYYY-MM-DD", "sha256": "<64 hex>"}}`).
  - `check_gh_pages(pages: Path, manifest: dict, *, index: bool = False, target: str | None = None, site: Path | None = None) -> list[str]`
    (paths from `git -C <pages> ls-files`; content from the index with `index=True`, else the
    working tree; root = forwarder exactly `index.html`, `404.html`, `.nojekyll`, or a site;
    `try/` checked as a site; `try/404.html` refused; with `target == "root"` any `try/` path
    refused; retained vs current per `retention.json`; with `site`, the current files of the
    target folder (without `retention.json`) equal `tree_hashes(site)`).
  - `output_dir(arg: str | None, *, prefix: str = "fmea-pages-") -> Path`: None → new
    `tempfile.mkdtemp(prefix=prefix)`; a path inside a git work tree is refused
    (`SystemExit(2)`, message `Refusing to write inside the work tree: <path> is not ignored by git`)
    unless `git check-ignore -q <path>` succeeds; creates the folder.
  - CLI added: `site <dir> [--files LIST] [--manifest PATH]`;
    `gh-pages <dir> [--index] [--target root|try --site DIR] [--manifest PATH]`
    (`--manifest` defaults to `DEFAULT_MANIFEST`).
- Produces (test helpers in `backend/tests/test_pages_tools.py`, reused by T20 and T22):
  `make_site(tmp_path: Path) -> tuple[Path, dict]`, `write_named(site: Path, stem: str, obj: dict) -> Path`
  and `pages_with_try(tmp_path: Path, site: Path) -> Path` (Step 1).

- [ ] **Step 1: Write the failing tests** (append; all in `tmp_path`, SYNTHETIC bytes only).
  Helpers:
  - `write_named(site, stem, obj)`: writes `guard.canonical_json(obj)` to
    `site / "engine" / f"{stem}-{sha256(data).hexdigest()[:12]}.json"` and returns that path.
  - `make_site(tmp_path)` → `(tmp_path / "site", manifest)`. Engine names: `pyodide.mjs`,
    `pyodide.asm.mjs`, `pyodide.asm.wasm`, `python_stdlib.zip`, `synthetic_a-1.0-py3-none-any.whl`,
    `synthetic_b-1.0-py3-none-any.whl` and `synthetic-0.txt` … `synthetic-7.txt` (14), each
    holding `f"SYNTHETIC engine file {name}\n".encode()`. `manifest = {"v": 1, "pyodide": "314.0.8", "files": [{"name": n, "source": "synthetic", "sha256": <hex>} …]}`
    sorted by name. Site files: `index.html` (`b"<!doctype html><title>SYNTHETIC</title>\n"`),
    `favicon.svg`, empty `.nojekyll`, `gate.json` (`b'{"v": 1, "hash": "SYNTHETIC-not-a-hash"}'`),
    `assets/index-SYNTHETIC.js`, `write_named(site, "fmea-core", {"v": 1, "files": {"backend/__init__.py": ""}, "binary": {}})`,
    `write_named(site, "fmea-assets", {"v": 1, "files": {"backend/assets/fonts/LICENSE-LiberationFonts.txt": "SYNTHETIC"}, "binary": {}})`,
    and `engine/<guard.engine_folder_name(manifest, lock)>/` with the 14 files plus
    `fmea-lock.json` = `lock = b'{"info":{},"packages":{}}'`. No `404.html`.
  - `pages_with_try(tmp_path, site)`: `make_repo(tmp_path / "gh")` holding the forwarder
    (`index.html` and `404.html` = `b"<!-- SYNTHETIC forwarder -->\n"`, empty `.nojekyll`),
    `try/` = a copy of `site` and `try/retention.json` = `b"{}\n"`; every file staged by
    explicit path (`git add -- <paths>`); returns the repository.
  - `mf` in a test = `tmp_path / "m.json"` holding `json.dumps(manifest)`, for CLI runs.

  Tests (`site, m = make_site(tmp_path)`; "fails" = the list is not empty and a line starts with
  the named path and `": "`):
  - `test_site_accepts_an_assembled_tree`: `guard.check_site(site, m) == []`;
    `run_guard(tmp_path, "site", str(site), "--manifest", str(mf))` exits 0, last line `Data guard: OK (site)`.
  - `test_site_refuses_unlisted_paths` (parametrized): `notes.txt`, `assets/a.map`,
    `engine/extra.json`, `engine/{engine}/micropip-0.0.0-py3-none-any.whl` (`{engine}` = the
    site's engine folder name, filled in at run time), each written with `b"SYNTHETIC\n"`: fails.
  - `test_site_refuses_engine_file_with_wrong_sha256`: other bytes in `engine/{engine}/pyodide.mjs` → fails.
  - `test_site_refuses_names_not_matching_content`: core JSON renamed to
    `engine/fmea-core-000000000000.json` → fails; in a fresh site the engine folder renamed to
    `engine/py-314.0.8-000000000000` → fails.
  - `test_site_refuses_core_json_listing_a_server_module` (parametrized: `backend/main.py`,
    `backend/api/upload.py`, `backend/auth/service.py`): the core JSON replaced by
    `write_named(site, "fmea-core", {"v": 1, "files": {mod: ""}, "binary": {}})` → fails.
  - `test_site_refuses_bad_gate_json_and_nojekyll` (parametrized): `gate.json` =
    `b'{"v": 2, "hash": "x"}'`, `b'{"v": 1, "hash": 5}'`, `b'{"v": 1, "hash": "x", "extra": 1}'`;
    `.nojekyll` deleted; `.nojekyll` = `b"x"` → each `check_site(site, m) != []`.
  - `test_site_refuses_forbidden_content_outside_the_engine`: `assets/a.png` =
    `b"%" + b"PDF-1.7 SYNTHETIC"` → fails.
  - `test_site_files_list_detects_changes_after_assembly`: `guard.write_hash_list(lst, guard.tree_hashes(site))`;
    `guard.read_hash_list(lst) == guard.tree_hashes(site)`; `check_site(site, m, lst) == []`;
    an added `assets/extra.js` fails; after removing it, one changed byte in `index.html` fails.
  - `test_gh_pages_forwarder_root_with_try_site_passes`: `pages = pages_with_try(tmp_path, site)`;
    `guard.check_gh_pages(pages, m) == []`; `guard.check_gh_pages(pages, m, index=True, target="try", site=site) == []`;
    CLI `gh-pages <pages> --index --target try --site <site> --manifest <mf>` exits 0, last
    line `Data guard: OK (gh-pages)`.
  - `test_gh_pages_root_site_passes` (spec 10.2: the root may hold a site): `pages =
    make_repo(tmp_path / "gh-root")`; copy `site` into it, write `retention.json` = `b"{}\n"`,
    stage every file by explicit path → `guard.check_gh_pages(pages, m) == []` and
    `guard.check_gh_pages(pages, m, index=True, target="root", site=site) == []`; then write and
    stage `try/index.html` (`b"<!doctype html><title>SYNTHETIC</title>\n"`) →
    `guard.check_gh_pages(pages, m, index=True, target="root", site=site) != []`.
  - `test_gh_pages_refuses_other_paths` (parametrized `(extra, target)`): `("notes.md", None)`,
    `("try/404.html", None)`, `("other/index.html", None)`, `(None, "root")`; the extra file
    written and staged → `check_gh_pages(pages, m, target=target) != []`.
  - `test_gh_pages_target_folder_must_equal_site`: one changed byte in `try/index.html` (staged)
    → `check_gh_pages(pages, m) == []` but `check_gh_pages(pages, m, target="try", site=site) != []`.
  - `test_gh_pages_retained_files`: add `try/engine/py-314.0.8-aaaaaaaaaaaa/python_stdlib.zip`
    (`b"SYNTHETIC old stdlib\n"`) and `try/assets/index-OLD.js` (`b"// SYNTHETIC old\n"`), and
    list both in `try/retention.json` with `"superseded": "2026-12-10"` and their sha256; staged
    → `check_gh_pages(pages, m, target="try", site=site) == []`. Each of these then fails on
    its own: changed bytes of the retained `.zip`; its entry removed from `retention.json`;
    `retention.json` = `b"[]"`; an entry with `"superseded": "2026-13-40"`; a retained
    `try/engine/py-314.0.8-aaaaaaaaaaaa/report.pdf` holding `b"%" + b"PDF-1.7 SYNTHETIC"`,
    listed in `retention.json` with its sha256.
  - `test_gh_pages_index_mode_reads_staged_content`: stage `try/assets/a.png` holding
    `b"%" + b"PDF-1.7 SYNTHETIC"`, then overwrite the working-tree file with `b"SYNTHETIC png\n"`
    → `check_gh_pages(pages, m) == []` and `check_gh_pages(pages, m, index=True) != []`.
  - `test_output_dir_defaults_to_a_new_temp_folder`: two calls of `guard.output_dir(None)` give
    two different, existing, empty folders whose names start with `fmea-pages-`;
    `guard.output_dir(None, prefix="fmea-x-").name.startswith("fmea-x-")`; all removed after.
  - `test_output_dir_refuses_an_unignored_path_in_the_work_tree(tmp_path, capsys)`:
    `repo = make_repo(tmp_path / "repo")` with `.gitignore` = `.parity-out/\n`.
    `guard.output_dir(str(repo / "out"))` raises `SystemExit` with code 2, stderr holds
    `Refusing to write inside the work tree: `, and `repo / "out"` does not exist.
    `guard.output_dir(str(repo / ".parity-out")).is_dir()` and
    `guard.output_dir(str(tmp_path / "free")).is_dir()`.

- [ ] **Step 2: Run the tests and see them fail.**
  Run: `python -m pytest backend/tests/test_pages_tools.py -q -k "site or gh_pages or output_dir"`
  Expected: FAIL, `AttributeError` (`engine_folder_name`, `check_site`, … are not defined yet).

- [ ] **Step 3: Implement** in `tools/pages/check_data_guard.py`:
  - One private helper applies the site rules to a `{relpath: bytes}` map, so `check_site`
    (every file under `site`) and `check_gh_pages` (the current files of one folder) share it:
    1. `site_path_kind(rel, names)` is None → problem (`names` = the manifest's file names);
    2. `.nojekyll` missing or not empty; `gate.json`, when present, not exactly
       `{"v": 1, "hash": <str>}` (`v` an `int`, not `bool`; no other key);
    3. per engine folder: its name equals `engine_folder_name(manifest, <its fmea-lock.json>)`,
       it holds every manifest file and `fmea-lock.json`, and each sha256 equals the manifest;
    4. core and assets JSON: `named_hash_ok`; shape `{"v": 1, "files": {str: str}, "binary": {str: str}}`;
       core `binary` empty and keys pass `core_path_allowed`; assets keys pass `asset_path_allowed`;
    5. `forbidden_type(rel, data)` is not None and the file is not a manifest-named engine file.
  - `check_site`: a `retention.json` in the tree is checked only with `check_retention`; with
    `files_list`, `read_hash_list(files_list)` must equal `tree_hashes(site)` path by path.
  - `check_gh_pages`: the root (paths outside `try/`) is the forwarder when it is exactly the 3
    names (each also passes `forbidden_type`), else a site. A site folder (root or `try/`):
    `retention.json` is popped and checked; files it lists are retained, the rest current.
    Current files go through the helper; with `site` and the folder of `target`, they must equal
    `tree_hashes(site)`. A retained file must exist, match its recorded sha256, and have
    `site_path_kind(rel, retained_engine_names(rel))` in `asset`, `core`, `assets-json`, `engine`
    (an older engine folder's wheels have other names); a forbidden type only when that kind is `engine`.
  - `check_retention`: a JSON object; each key a relative posix path (no leading `/`, no `..`);
    each value exactly `{"superseded", "sha256"}`, the date `YYYY-MM-DD` that
    `date.fromisoformat` accepts, the sha256 64 lower-case hex.
  - `load_manifest`: `json.loads`; `v == 1`, `pyodide == PYODIDE_VERSION`, `files` a list of
    objects with a unique `name` and a 64-hex `sha256`, else `ValueError`; `OSError` propagates.
  - `tree_hashes` skips a top-level `.git`; hash lists are written with `newline="\n"`.
  - `output_dir`: resolve the path; find the work tree with `git -C <nearest existing parent> rev-parse --show-toplevel`.
    Inside it, run `git check-ignore -q -- <relpath>/` with a trailing `/`: a folder pattern
    such as `.parity-out/` does not match a missing path without it. Refused: print the
    message to stderr, then `raise SystemExit(2)`, before creating anything.
  - Reason texts, exact (after `<path>: `): `not on the site allowlist`;
    `must exist and be empty`; `must be exactly {"v": 1, "hash": <string>}`;
    `sha256 differs from engine-manifest.json`; `missing engine file`;
    `name does not match its content`; `not a valid core or assets JSON`;
    `lists a path outside the core allowlist: <p>`; `lists a path outside the asset allowlist: <p>`;
    `<forbidden_type reason> outside the pinned engine files`; `not in the files list`;
    `differs from the files list`; `in the files list but missing`; `not allowed in try/`;
    `not allowed with --target root`; `not in the site folder`; `differs from the site folder`;
    `in the site folder but missing`; `not a valid retention map: <detail>`;
    `retained file changed (sha256 differs from retention.json)`;
    `retained file outside the site allowlist`; `retained file of a forbidden type outside an engine folder`;
    `listed in retention.json but missing`.
  - CLI: `--site` without `--target` is a usage error (exit 2). A manifest that cannot be read
    prints `Data guard: cannot read the manifest <path>` and returns 2.

- [ ] **Step 4: Run the tests.**
  Run: `python -m pytest backend/tests/test_pages_tools.py -q` → all PASS.
  Run: `python -m pytest backend/tests -q` → all pass.

- [ ] **Step 5: Commit** (in `<prep>`): `tools/pages/check_data_guard.py backend/tests/test_pages_tools.py`
  — `feat(pages): data guard site and gh-pages modes`.

### Task 3: Local safety net before every commit (item 13d)
**Conditional on item 13d — do this task only if the user has said yes.**

**Files:**
- Create: `tools/pages/install_git_hooks.py`
- Test: `backend/tests/test_pages_tools.py` (append)

**Interfaces:**
- Consumes: T02 `tools/pages/check_data_guard.py` (copied as is), its `staged` mode; T01 test
  helpers `make_repo`, `git`, `load_tool`, `GUARD`.
- Produces (`tools/pages/install_git_hooks.py`):
  - `EXCLUDE_LINES: tuple[str, ...]` = the 26 lines of spec 7.5 item 2, in order (`/.env`
    through `*.har`).
  - `PRE_COMMIT = '#!/bin/sh\nexec python -I "$(git rev-parse --git-common-dir)/hooks/fmea_data_guard.py" staged\n'`
  - `install(cwd: Path) -> list[str]` (what changed): copies the sibling `check_data_guard.py`
    to `<common-dir>/hooks/fmea_data_guard.py`; writes `pre-commit` (an existing pre-commit
    with other content is refused: exit 1, `A different pre-commit hook already exists; nothing was changed.`);
    appends each missing `EXCLUDE_LINES` line once to `<common-dir>/info/exclude`.
  - CLI: `python tools/pages/install_git_hooks.py` (cwd = any worktree of the repository).
    Run on the PC only by T04's last step.

This task runs in `<prep>` and changes no setting on this PC. Never run the installer's CLI in
`<prep>` or `<project>` here: `<prep>` shares the project's `.git`, so that would install the
safety net now. Every test uses a throwaway repository.

- [ ] **Step 1: Ask the user** — "Item 13d: may I install the local safety net? It adds a check
  that runs before every git commit on this PC and stops a spreadsheet, PDF, office, archive or
  mail file from being committed, adds local-only ignore lines to this PC's git settings, and
  makes your auto-commit hook run the same check. Nothing of it is published. I would build and
  test it now and install it right after the first commit on main. Yes or no?" Stop until they
  answer. On no: skip the rest of this task; Task 4 then leaves `install_git_hooks.py` out and
  installs nothing.

- [ ] **Step 2: Write the failing tests** (append; `hooks = load_tool("install_git_hooks.py")`;
  `INSTALLER = REPO_ROOT / "tools" / "pages" / "install_git_hooks.py"`; `common = repo / ".git"`):
  - `test_installer_writes_hook_and_exclude_once(tmp_path)`: `repo = make_repo(tmp_path / "repo")`.
    `len(hooks.EXCLUDE_LINES) == 26`; `hooks.EXCLUDE_LINES[0] == "/.env"`;
    `hooks.EXCLUDE_LINES[-1] == "*.har"`. `hooks.install(repo) == ["hooks/fmea_data_guard.py", "hooks/pre-commit", "info/exclude"]`,
    then a second `hooks.install(repo) == []`.
    `(common / "hooks" / "pre-commit").read_bytes() == hooks.PRE_COMMIT.encode()`;
    `(common / "hooks" / "fmea_data_guard.py").read_bytes() == GUARD.read_bytes()`; each
    `EXCLUDE_LINES` line occurs exactly once in
    `(common / "info" / "exclude").read_text(encoding="utf-8").splitlines()`.
  - `test_installed_hook_refuses_a_renamed_workbook(tmp_path, clean_workbook_bytes)`: commit
    `readme.txt` (`b"SYNTHETIC\n"`); `hooks.install(repo)`; stage and commit `ok.txt`
    (`b"SYNTHETIC ok\n"`): exit 0 (proves the hook itself runs). `before = git(repo, "rev-list", "--count", "HEAD").stdout`.
    Stage the workbook bytes as `notes.txt`: `r = git(repo, "commit", "-q", "-m", "SYNTHETIC", check=False)`
    → `r.returncode != 0`; `"notes.txt: "` in `(r.stdout + r.stderr).decode()`;
    `git(repo, "rev-list", "--count", "HEAD").stdout == before`.
  - `test_installer_refuses_to_replace_a_foreign_pre_commit(tmp_path)`: write
    `common / "hooks" / "pre-commit"` = `b"#!/bin/sh\nexit 0\n"`; keep the bytes of
    `info/exclude`. `hooks.install(repo)` raises `RuntimeError`;
    `subprocess.run([sys.executable, str(INSTALLER)], cwd=repo, capture_output=True, text=True)`
    exits 1 and its output holds `A different pre-commit hook already exists; nothing was changed.`
    The foreign hook and `info/exclude` are byte-identical, and `hooks/fmea_data_guard.py` does not exist.
  - `test_exclude_lines_keep_site_files_addable_without_gitignore(tmp_path)`: a repo with no
    `.gitignore`; `hooks.install(repo)`. `git(repo, "check-ignore", "-q", p, check=False).returncode`
    is 0 for `.env`, `a.xlsx`, `a.pdf`, and 1 for `index.html`, `gate.json`,
    `engine/py-314.0.8-000000000000/python_stdlib.zip`, `x-1.0-py3-none-any.whl`.

- [ ] **Step 3: Run the tests and see them fail.**
  Run: `python -m pytest backend/tests/test_pages_tools.py -q`
  Expected: collection ERROR, `FileNotFoundError` for `tools/pages/install_git_hooks.py`.

- [ ] **Step 4: Implement `tools/pages/install_git_hooks.py`** (stdlib only;
  `main(argv: list[str] | None = None) -> int`):
  - Common dir: `git rev-parse --git-common-dir` with `cwd`; a relative answer is joined to `cwd`.
  - Order: check `hooks/pre-commit` first. If it exists with other bytes, raise
    `RuntimeError("A different pre-commit hook already exists; nothing was changed.")` before
    any write. Copy `Path(__file__).with_name("check_data_guard.py")` only when the bytes
    differ. Write `PRE_COMMIT` as bytes (LF only; a CR breaks `sh`), then `os.chmod(path, 0o755)`
    (needed on Linux CI, harmless on Windows). Read `info/exclude` (created with its folder if
    missing; lines compared without `\r`). Make sure it ends with `\n`, then append the missing
    lines in `EXCLUDE_LINES` order.
  - Returns the changed items in the order `hooks/fmea_data_guard.py`, `hooks/pre-commit`, `info/exclude`.
  - CLI output, exact: `Safety net installed: <items joined with ", ">` or
    `Safety net already installed; nothing changed.` (exit 0); the `RuntimeError` text on
    stderr (exit 1).

- [ ] **Step 5: Run the tests.**
  Run: `python -m pytest backend/tests/test_pages_tools.py -q` → all PASS.
  Run: `python -m pytest backend/tests -q` → all pass.

- [ ] **Step 6: Commit** (in `<prep>`): `tools/pages/install_git_hooks.py backend/tests/test_pages_tools.py`
  — `feat(pages): local safety-net installer (item 13d)`.

### Task 4: Land the first commit on main

**Files:**
- Bring from `prep/main-first` to `main` in `<project>`: `.gitignore`,
  `tools/pages/check_data_guard.py`, `backend/tests/test_pages_tools.py`, and
  `tools/pages/install_git_hooks.py` only if Task 3 was done. These are `<paths>` below.
- Local only, never committed, and only if Task 3 was done: `.git/hooks/pre-commit`,
  `.git/hooks/fmea_data_guard.py`, `.git/info/exclude` (under `git rev-parse --git-common-dir`);
  Modify: `<project>/.claude/hooks/auto_commit_push.py:100` (insert after it, the end of the
  leak-guard block).

**Interfaces:**
- Consumes: T01 and T02 `tools/pages/check_data_guard.py` (`git` and `staged` modes) and
  `backend/tests/test_pages_tools.py`; with 13d, T03 `install_git_hooks.py` (CLI, `PRE_COMMIT`).
- Produces: the `main` commit every later task builds on (the guard, the `.gitignore` block,
  `test_pages_tools.py` with the shared helpers); with T03, the installed safety net.

- [ ] **Step 1: Ask the user** — "May I now make the first commit on main? It changes
  .gitignore and adds the data-safety check (tools/pages/check_data_guard.py) with its tests,
  and the safety-net installer, which I then install on this PC. I push it straight away, so it
  reaches the public GitHub repository at once. The website does not change." Leave out
  ", and the safety-net installer, which I then install on this PC" when Task 3 was not done.
  Stop until they answer. On no: change nothing; `<prep>` stays for later.

- [ ] **Step 2: Final checks in `<prep>`** (cwd `<prep>`):
  - `git -C <project> merge-base --is-ancestor main prep/main-first` exits 0. If not (`main`
    moved), run `git rebase main` in `<prep>` first.
  - `git status --short` prints nothing (every change of Tasks 1–3 is committed).
  - `python -m pytest backend/tests -q` → all pass.
  - `python -I tools/pages/check_data_guard.py git` → last line `Data guard: OK (git)`.

- [ ] **Step 3: Commit and push in `<project>`: one uninterrupted sequence in a single reply.**
  The local hook commits and pushes anything left changed on `main` at the end of the reply,
  so nothing may stop halfway. Run these back to back, cwd `<project>`:
  1. `git symbolic-ref --short HEAD` prints `main`;
     `git status --porcelain` (untracked files included) prints nothing. If it lists any
     path, run nothing more and **Ask the user** — "The project folder has <n> new files that
     are neither committed nor ignored (<paths>). Your auto-commit hook would commit and
     publish them right after my commit. Please move or delete them, or tell me they may be
     published." Stop until they answer.
  2. `git checkout prep/main-first -- <paths>` (this writes and stages them).
  3. `python -I tools/pages/check_data_guard.py staged` → `Data guard: OK (staged)`.
  4. Write `<scratch>/msg.txt`:
     ```
     chore(safety): data guard and .gitignore safety block before the browser edition

     Adds tools/pages/check_data_guard.py (spec 7.2) and its tests, drops the
     SYNTHETIC_*.xlsx exception from .gitignore and appends the spec 7.3 block.

     Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
     ```
     With Task 3, add `Adds tools/pages/install_git_hooks.py (spec 7.5).` to the body.
  5. The Task 1 forbidden-terms scan (cwd `<project>`) prints `0`.
  6. `git commit -F <scratch>/msg.txt`, then `git push origin main`.

  On any other failure in 1–5: `git -C <project> restore --source=HEAD --staged --worktree -- <paths>`,
  check that `git status --porcelain --untracked-files=no` prints nothing, then stop and report.
  If the push in 6 fails, stop and show the git message to the user; never force-push.

- [ ] **Step 4: Read-only checks in `<project>`.**
  - `python -m pytest backend/tests -q` → all pass.
  - `python -I tools/pages/check_data_guard.py git` → last line `Data guard: OK (git)`.
  - `git -C <project> status --porcelain --untracked-files=no` prints nothing.
  - `git -C <project> rev-parse main` equals `git -C <project> rev-parse origin/main`.
  - `git -C <project> diff --quiet prep/main-first HEAD -- <paths>` exits 0 (the tested content).

- [ ] **Step 5: Install the safety net (only if Task 3 was done).**
  **Conditional on item 13d — do this step only if the user has said yes (Task 3 was done).**
  Spec 11.1 step 1: right
  after the push, before Task 5 and before any browser-edition file is generated.
  1. cwd `<project>`: `python tools/pages/install_git_hooks.py` prints
     `Safety net installed: hooks/fmea_data_guard.py, hooks/pre-commit, info/exclude`.
  2. Check that lines 96–100 of `<project>/.claude/hooks/auto_commit_push.py` are still the
     leak-guard block (`if bad:` … `return 0`). If not, stop and ask the user.
  3. Insert the spec 7.5 item 3 snippet verbatim, 7 lines at 8-space indent, after line 100:
     between the leak guard's `return 0` and `if dry_run:`.
  4. Checks:
     - `python -I -c "import ast,sys; ast.parse(open(sys.argv[1], encoding='utf-8').read())" "<project>/.claude/hooks/auto_commit_push.py"`
       prints nothing;
     - a second `python tools/pages/install_git_hooks.py` prints
       `Safety net already installed; nothing changed.` (the hook equals `PRE_COMMIT`);
     - `git -C <project> status --porcelain --untracked-files=no` prints nothing.

     Never run the auto-commit hook itself.

- [ ] **Step 6: Remove `<prep>`.**
  `git -C <prep> status --short` prints nothing; then
  `git -C <project> worktree remove <prep>` and `git -C <project> branch -D prep/main-first`
  (its commits reached `main` as one commit, so `-D` is needed). `git -C <project> worktree list`
  no longer shows `<prep>`.

## Phase 2 — Feature worktree and the Python dispatcher

Delivers `<worktree>` on `feature/browser-edition`, the move-only refactor (`upload_rules.py`, `report_rules.py`), `BrowserEngine` in `backend/browser/dispatch.py` and the checked JS copies of the server messages.
Done when every dispatcher reply matches the FastAPI server for the same requests and the full existing suite passes unchanged.

### Task 5: Feature worktree

**Files:**
- Create: `<worktree>`, a git worktree on the new branch `feature/browser-edition` (no tracked file
  changes anywhere)
- Test: none (baseline runs only)

**Interfaces:**
- Consumes: T04, the `main` commit with `tools/pages/check_data_guard.py`, the spec 7.3
  `.gitignore` block and `backend/tests/test_pages_tools.py`.
- Produces: `<worktree>` on `feature/browser-edition` at the T04 commit.

Spec 11.1 step 2. The engineer workbooks in the project folder are untracked, so they do not
exist in `<worktree>`, and generated files stay out of the synced project folder.

- [ ] **Step 1: Check the starting point** (read-only in `<project>`):
  - `git -C <project> status --porcelain --untracked-files=no` prints nothing.
  - `git -C <project> cat-file -e main:tools/pages/check_data_guard.py` exits 0 (T04 landed).
  - `git -C <project> branch --list feature/browser-edition` prints nothing.
- [ ] **Step 2: Choose `<worktree>`.** A new folder with a short path on a local disk, outside
  `<project>` and outside every cloud-synced folder (for example `C:/work/fmea-browser-edition`;
  `node_modules` paths are deep). `test ! -e "<worktree>"` must exit 0. If the disk refuses a new
  folder there, pick another local folder that is not synced. Tell the user which folder holds the
  work.
- [ ] **Step 3: Create the worktree.** This is the only command of the task that runs in
  `<project>`. It adds a branch and git's own worktree record, and changes no tracked file:
  `git -C <project> worktree add -b feature/browser-edition "<worktree>" main`
  Expected: `Preparing worktree (new branch 'feature/browser-edition')`, then `HEAD is now at …`.
- [ ] **Step 4: Copy the frontend packages.** This is a local copy with no download; the
  lockfile is the same on both sides (Step 1 found no change in `<project>`). Never run
  `npm install` or `npm ci` here:
  `cp -r "<project>/frontend/node_modules" "<worktree>/frontend/"`
- [ ] **Step 5: Run the baseline in `<worktree>`.**
  - `python -c "import backend; print(backend.__file__)"`, run from `<worktree>`, prints a path
    inside `<worktree>`. This proves the tests run the worktree's code.
  - From `<worktree>`, with `FMEA_SAMPLE_WORKBOOK` unset (the opt-in smoke test stays skipped;
    never point it at a workbook), run `python -m pytest backend/tests -q`. Expected: the last
    line reports `passed` tests (`skipped` allowed), with no `failed` and no `error`. Note the
    count: T06 compares against it.
  - In Git Bash, make `<scratch>` with `SCRATCH=$(cygpath -m "$(mktemp -d)")`. This gives the
    `node -e` string a `C:/…` path. From `<worktree>/frontend`, run the default-build check
    (Global Constraints) with `outDir` `$SCRATCH/dist-check`. Expected: it exits 0 after `✓ built in`.
  - `git -C "<worktree>" status --short` prints nothing (`node_modules/` is ignored, and
    `frontend/dist` is untouched).
- [ ] **Step 6: No commit.** Every later task works in `<worktree>`. Until T34, `<project>` is
  only read.

### Task 6: Move-only refactor: upload_rules.py and report_rules.py

**Files:**
- Create: `backend/api/upload_rules.py`, `backend/api/report_rules.py`
- Modify: `backend/api/upload.py:13-20` (imports) and `:41-65` (moved out, imported back)
- Modify: `backend/api/routes_report.py:13-16` and `:32` (imports), `:40-49`, `:164-168`,
  `:191-205`, `:244-246` (moved out, imported back; `_pdf_for_session = pdf_for_session`)
- Modify: `backend/main.py:46-47` (imported back from `report_rules`)
- Test: create `backend/tests/test_browser_dispatch.py`

**Interfaces:**
- Consumes: none (only the existing server modules).
- Produces (`backend/api/upload_rules.py`, bodies moved verbatim):
  `wrong_type_message(extensions: Iterable[str]) -> str`,
  `too_large_message(max_bytes: int) -> str`, `MSG_NO_FILE: str`, `MSG_INCOMPLETE: str`,
  `clean_filename(raw: str) -> str`,
  `has_accepted_extension(filename: str, extensions: Iterable[str]) -> bool`.
- Produces (`backend/api/report_rules.py`, imports only pydantic, `backend.report.models`,
  `backend.sessions.store`): `MSG_UPLOAD_SUPERSEDED`, `MSG_EXPORT_BLOCKED`, `MSG_PDF_FAILED`,
  `MSG_EMAIL_UNAVAILABLE`, `MSG_SERVER_ERROR`, `MSG_BAD_REQUEST_FORMAT`,
  `class AcceptanceRequest(BaseModel)` (`report_id: str`, `ids: list[str]`, `accepted: bool`),
  `class EmailRequest(BaseModel)` (`to: str = ""`),
  `pdf_for_session(store: SessionStore, session: Session, services) -> tuple[Report | None, bytes | None]`.
- Old names stay importable from `backend.api.upload`, `backend.api.routes_report` (including
  `_pdf_for_session`) and `backend.main` (`MSG_SERVER_ERROR`, `MSG_BAD_REQUEST_FORMAT`).
  `MSG_OUTLOOK_FAILED` and `MSG_OUTLOOK_BUSY` stay in `routes_report.py`.

Spec 4.1 ("Server modules touched by a move-only refactor"), 1.4 item 2, D12, 10.1. The server's
responses do not change, and no existing test is edited.

- [ ] **Step 1: Write the failing tests** in the new `backend/tests/test_browser_dispatch.py`.
  Start it with a docstring ("Browser-edition dispatcher: server-vs-dispatcher equality and
  FastAPI-free imports (design spec 4.1, 10.2). SYNTHETIC data only.") and this helper:
  - `BLOCKED = ("fastapi", "starlette", "multipart", "python_multipart")`.
  - `run_without_fastapi(code: str) -> subprocess.CompletedProcess`: runs
    `subprocess.run([sys.executable, "-c", prelude + code], cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=120)`.
    `prelude` is `import sys` plus `sys.modules[name] = None` for each name in `BLOCKED`. Other
    tests in the same run have already imported FastAPI, so the check needs a fresh interpreter,
    as `test_importing_app_does_not_import_parser_or_pdf` does (`test_api_app.py:327-336`).

  Tests:
  - `test_moved_names_are_the_same_objects`:
    - `getattr(upload, n) is getattr(upload_rules, n)` for the six `upload_rules` names above;
    - `getattr(routes_report, n) is getattr(report_rules, n)` for `MSG_UPLOAD_SUPERSEDED`,
      `MSG_EXPORT_BLOCKED`, `MSG_PDF_FAILED`, `MSG_EMAIL_UNAVAILABLE`, `AcceptanceRequest`,
      `EmailRequest`, and `routes_report._pdf_for_session is report_rules.pdf_for_session`;
    - `getattr(backend.main, n) is getattr(report_rules, n)` for `MSG_SERVER_ERROR` and
      `MSG_BAD_REQUEST_FORMAT`;
    - `MSG_OUTLOOK_FAILED` and `MSG_OUTLOOK_BUSY` are in `vars(routes_report)` and are not in
      `vars(report_rules)`.
  - `test_rules_modules_import_without_fastapi`:
    `run_without_fastapi("import backend.api.upload_rules, backend.api.report_rules; print('ok')")`
    has `returncode == 0` (assert message: its `stderr`) and `stdout.strip() == "ok"`.
- [ ] **Step 2: Run it and check that it fails.**
  Run: `python -m pytest backend/tests/test_browser_dispatch.py -q`
  Expected: a collection ERROR with `ModuleNotFoundError: No module named 'backend.api.upload_rules'`.
- [ ] **Step 3: Move the code.** Cut and paste only. Every moved line stays byte-for-byte the same.
  - `upload_rules.py`: a one-line docstring ("Upload checks shared by the server and the browser
    edition, moved unchanged from upload.py (browser-edition design spec 4.1)."), then
    `from __future__ import annotations`, `from collections.abc import Iterable`, then
    `upload.py:41-65`.
  - `upload.py`: line 15 becomes `from collections.abc import AsyncIterator, Mapping`. After line 20,
    add `from backend.api.upload_rules import (MSG_INCOMPLETE, MSG_NO_FILE, clean_filename, has_accepted_extension, too_large_message, wrong_type_message)`.
    Delete lines 41-65.
  - `report_rules.py`: a one-line docstring in the same style, `from __future__ import annotations`,
    `from pydantic import BaseModel`, `from backend.report.models import Report`,
    `from backend.sessions.store import Session, SessionStore`. Then, unchanged: `main.py:46-47`,
    `routes_report.py:40-49`, `:164-168`, `:191-205` (renamed `pdf_for_session`; body and
    docstring unchanged) and `:244-246`.
  - `routes_report.py`:
    - delete line 15 (`from pydantic import BaseModel`);
    - line 32 becomes `from backend.sessions.store import MSG_NO_REPORT, AcceptanceError`;
    - before line 18, import back `MSG_EMAIL_UNAVAILABLE`, `MSG_EXPORT_BLOCKED`,
      `MSG_PDF_FAILED`, `MSG_UPLOAD_SUPERSEDED`, `AcceptanceRequest`, `EmailRequest` and
      `pdf_for_session` from `backend.api.report_rules`;
    - where `_pdf_for_session` was defined, leave the single line
      `_pdf_for_session = pdf_for_session`, so both call sites stay unchanged;
    - the comment at `:38-39`, both Outlook messages and everything else stay.
  - `main.py`: delete lines 46-47. After line 23, add
    `from backend.api.report_rules import MSG_BAD_REQUEST_FORMAT, MSG_SERVER_ERROR`.
- [ ] **Step 4: Run the tests and check that they pass.**
  Run: `python -m pytest backend/tests/test_browser_dispatch.py -q`, then
  `python -m pytest backend/tests -q`.
  Expected: 2 passed. The full suite passes with the T05 count plus 2, and no `failed`.
- [ ] **Step 5: Commit:** `backend/api/upload_rules.py backend/api/report_rules.py backend/api/upload.py backend/api/routes_report.py backend/main.py backend/tests/test_browser_dispatch.py`
  — `refactor(api): move upload and report rules into FastAPI-free modules (move only)`. Before
  the commit, review `git diff --cached --color-moved=zebra`: every removed line, apart from the
  imports and the renamed `def` line, reappears unchanged in the two new modules.
- [ ] **Step 6: Check that the existing tests are unchanged.**
  Run: `git -C "<worktree>" diff --name-only main...HEAD -- backend/tests`
  Expected: only `backend/tests/test_browser_dispatch.py`.

### Task 7: BrowserEngine: upload, report and discard

**Files:**
- Create: `backend/browser/__init__.py` (empty), `backend/browser/dispatch.py`
- Test: `backend/tests/test_browser_dispatch.py` (append)

**Interfaces:**
- Consumes: T06 `upload_rules`, `report_rules`; `backend.api.services.ReportServices`;
  `backend.sessions.store.SessionStore`, `MSG_NO_REPORT`; `backend.config.mapping.ACCEPTED_EXTENSIONS`.
- Produces (`backend/browser/dispatch.py`):
  ```python
  class BrowserEngine:
      def __init__(self, *, max_upload_mb: int = 20, services: ReportServices | None = None) -> None
      store: SessionStore    # SessionStore(idle_minutes=60, max_sessions=1); public for tests
      session: Session       # store.create("admin"); store.get is never called
      def warm_up(self) -> None              # imports backend.report.builder and backend.pdf.render
      def load_workbook(self, filename: str, data: bytes) -> dict
      def get_report(self) -> dict
      def discard(self) -> dict              # store.clear_report(session) → {"status": 204}
  ```
  Reply dict keys: `status: int`; `detail: str` (errors); `json: str`
  (`report.model_dump_json()`); `restart: True` only after `MemoryError` or `RecursionError`
  (then `status` 500, `detail` `MSG_SERVER_ERROR`). Methods never raise. `load_workbook` order
  and statuses exactly spec 4.1 table (413 detail `too_large_message(max_upload_mb * 1024 * 1024)`).

Spec 4.1 (Where, Interface, `load_workbook`, `get_report`, `discard`, the dropped differences),
10.2. Each scenario runs through the FastAPI app and through `BrowserEngine`, and must answer the
same.

- [ ] **Step 1: Add the shared helpers** to `test_browser_dispatch.py`, below T06's. The helpers
  from `backend/tests/test_api_support.py` are `FakeServices`, `cookie_value`, `login`,
  `make_client`, `make_settings` and `multipart_body`:
  - `MB = 1024 * 1024`; `PDF_MAGIC = b"%" + b"PDF-"` (a split literal, spec 7.2);
    `REPLY_KEYS = frozenset({"status", "detail", "error_count", "json", "pdf", "pdf_version", "restart"})`.
  - `server_client(services, **settings) -> TestClient`:
    `make_client(make_settings(**settings), services, raise_server_exceptions=False)`, then
    `login(client).status_code == 200`.
  - `post_file(client, name: str, data: bytes)`: posts `multipart_body([("file", name, data)])` to
    `/api/workbook` with its `Content-Type` (as `test_api_report.py:71-72` does). Empty and unusual
    names reach the server unchanged.
  - `strip_ids(text: str) -> dict`: `json.loads(text)` without `report_id` and `generated_at`.
  - `assert_same(response, reply: dict) -> None`:
    - `set(reply) <= REPLY_KEYS` and `reply["status"] == response.status_code`;
    - if the status is 400 or more: `reply.get("detail") == response.json()["detail"]` and
      `reply.get("error_count") == response.json().get("error_count")`;
    - if the reply has `json`: `strip_ids(reply["json"]) == strip_ids(response.text)`;
    - if it has `pdf`: `reply["pdf"][:5] == response.content[:5] == PDF_MAGIC`.
- [ ] **Step 2: Write the failing tests.**
  - `test_upload_each_synthetic_variant_matches_server`: parametrize over the conftest fixture
    names `sample_workbook_bytes`, `edge_workbook_bytes` and `clean_workbook_bytes`, read with
    `request.getfixturevalue`. Use real `ReportServices()` on both sides and the name
    `"SYNTHETIC.xlsx"`. Status 200 and `assert_same`.
  - `test_upload_refusals_match_server`: parametrize `(name, data, max_upload_mb, status, detail)`
    over:
    - `("", b"SYNTHETIC", 20, 400, MSG_NO_FILE)`;
    - `("SYNTHETIC.txt", b"SYNTHETIC", 20, 400, "Please upload an Excel workbook (.xlsx or .xlsm).")`;
    - `("SYNTHETIC.xlsx", b"x" * (MB + 1), 1, 413, "The file is larger than 1 MB. Please upload a smaller workbook.")`;
    - `("SYNTHETIC.xlsx", b"x" * MB, 1, 200, None)` (exactly at the limit).

    A `FakeServices` on each side. Check `assert_same`, the status and the detail; for the
    refusals, `build_calls == []` on both sides.
  - `test_unusual_file_names_match_server`: parametrize the name over
    `"SYNTHETIC Café Wörkbook.XLSX"`, `"SYNTHETIC\x07bell.xlsx"` and `"  SYNTHETIC spaced.xlsx  "`.
    Expect 200 and `assert_same`. Both sides' `build_calls` must be equal (names
    `"SYNTHETIC Café Wörkbook.XLSX"`, `"SYNTHETICbell.xlsx"` and `"SYNTHETIC spaced.xlsx"`).
  - `test_unreadable_workbook_matches_server`: `b"NOT A WORKBOOK"` with real `ReportServices()`.
    Expect 400 with a non-empty `detail`, and `assert_same`.
  - `test_unexpected_error_is_500`: `FakeServices.build_error = RuntimeError("SYNTHETIC")` on
    both sides. The reply equals `{"status": 500, "detail": MSG_SERVER_ERROR}` exactly (no
    `restart`), and `assert_same`.
  - `test_superseded_upload_is_409`:
    - Write `class SupersedingServices(FakeServices)`. Its attribute `clear: Callable[[], None]`
      is called first in `build_report`.
    - Dispatcher: `services.clear = lambda: engine.store.clear_report(engine.session)`.
    - Server: `client = make_client(make_settings(), services, raise_server_exceptions=False)`;
      `session = client.app.state.sessions.get(cookie_value(login(client)))`;
      `services.clear = lambda: client.app.state.sessions.clear_report(session)`.
    - Both answer 409 `MSG_UPLOAD_SUPERSEDED`. Then `get_report()` and `GET /api/report` both
      answer 404.
  - `test_memory_and_recursion_errors_ask_for_restart`: parametrize over `MemoryError()` and
    `RecursionError()` as `FakeServices.build_error`.
    `load_workbook("SYNTHETIC.xlsx", b"SYNTHETIC") == {"status": 500, "detail": MSG_SERVER_ERROR, "restart": True}`.
  - `test_discard_then_report_is_404`: use `FakeServices`, with `assert_same` at each step: load;
    `get_report()` 200 (`GET /api/report`); `discard() == {"status": 204}`
    (`DELETE /api/workbook`); `get_report() == {"status": 404, "detail": MSG_NO_REPORT}`.
  - `test_dispatch_imports_without_fastapi`:
    `run_without_fastapi("import backend.browser.dispatch as d; d.BrowserEngine().warm_up(); print('backend.main' in sys.modules, 'backend.report.builder' in sys.modules, 'backend.pdf.render' in sys.modules)")`
    returns 0 and prints `False True True`.
  - `test_server_never_imports_dispatch`: a plain fresh interpreter (nothing blocked, same
    `subprocess.run` form) runs `import sys, backend.main; print('backend.browser.dispatch' in sys.modules)`
    and prints `False`. This test already passes, and guards later changes.
- [ ] **Step 3: Run them and check that they fail.**
  Run: `python -m pytest backend/tests/test_browser_dispatch.py -q`
  Expected: a collection ERROR with `ModuleNotFoundError: No module named 'backend.browser'`.
- [ ] **Step 4: Implement** `backend/browser/__init__.py` (empty) and `backend/browser/dispatch.py`.
  - The docstring says three things: the module is FastAPI-free, the server never imports it,
    and it uses Python 3.11 syntax. Import only from `backend.api.report_rules`,
    `backend.api.upload_rules`, `backend.api.services`, `backend.config.mapping`,
    `backend.sessions.store`, `backend.report.models` and `pydantic`.
  - `__init__`: `self.store` and `self.session` as above. Keep the services
    (`ReportServices()` when `services is None`) and `max_upload_mb * 1024 * 1024` in private
    attributes. Never call `store.get`: sign-in and idle live in the page (spec 4.4).
  - `warm_up`: `importlib.import_module` for both modules. It may raise; the worker counts that as
    a failed start (T12).
  - `load_workbook`, in this order (spec 4.1 table):
    1. `upload = store.begin_upload(session)`;
    2. `name = clean_filename(filename)`; if it is empty, answer 400 `MSG_NO_FILE`;
    3. `has_accepted_extension(name, ACCEPTED_EXTENSIONS)` is false → 400
       `wrong_type_message(ACCEPTED_EXTENSIONS)`;
    4. `len(data)` is above the byte limit → 413 `too_large_message(limit)`;
    5. `services.build_report(data, name)`. On `MemoryError` or `RecursionError`, see the last
       bullet. On any other exception, `services.open_error_message(exc)`: a string → 400 with it;
       `None` → 500 `MSG_SERVER_ERROR`;
    6. `store.set_report(session, report, upload=upload)` is false → 409 `MSG_UPLOAD_SUPERSEDED`;
    7. 200 with `json`.
  - `get_report`: no report → 404 `MSG_NO_REPORT`; otherwise 200 with `json`. `discard`: as in
    Interfaces.
  - **Never raise.** A private `_answer(detail: str, call: Callable[[], dict]) -> dict` wraps every
    public method body. `MemoryError` or `RecursionError` → `{"status": 500, "detail": detail, "restart": True}`;
    any other `Exception` → `{"status": 500, "detail": detail}`. `detail` is `MSG_SERVER_ERROR`
    here; T08 passes `MSG_PDF_FAILED` for `get_pdf`.
  - Not reproduced, as spec 4.1 says: the server's `request.is_disconnected()` check, and the
    unreachable 413 for a file that is both the wrong type and far too large.
- [ ] **Step 5: Run the tests and check that they pass.**
  Run: `python -m pytest backend/tests/test_browser_dispatch.py -q`, then `python -m pytest backend/tests -q`.
  Expected: all pass, with no `failed`.
- [ ] **Step 6: Commit:** `backend/browser/__init__.py backend/browser/dispatch.py backend/tests/test_browser_dispatch.py`
  — `feat(browser): BrowserEngine upload, report and discard`.

### Task 8: BrowserEngine: acceptance, PDF and email

**Files:**
- Modify: `backend/browser/dispatch.py`
- Test: `backend/tests/test_browser_dispatch.py` (append)

**Interfaces:**
- Consumes: T07 `BrowserEngine`, T06 `AcceptanceRequest`, `EmailRequest`, `pdf_for_session`,
  messages; `store.update_issue_acceptance`, `AcceptanceError`, `store.snapshot`.
- Produces:
  - `def set_acceptance(self, body: str) -> dict` (422 `MSG_BAD_REQUEST_FORMAT` for invalid JSON
    or `AcceptanceRequest.model_validate_json` failure; `AcceptanceError` → its status and
    detail; 200 `json`)
  - `def get_pdf(self, have_version: int | None) -> dict` (500 `MSG_PDF_FAILED` when rendering
    raised, nothing cached; 404 `MSG_NO_REPORT`; 409 `detail` `MSG_EXPORT_BLOCKED` +
    `error_count`; 200 `pdf_version` = the store's `report_version` and `pdf: bytes` unless
    `have_version == pdf_version`; `MemoryError`/`RecursionError` → 500 `MSG_PDF_FAILED`,
    `restart: True`)
  - `def email(self, body: str) -> dict` (422 for a body failing `EmailRequest`; else 501
    `MSG_EMAIL_UNAVAILABLE`)

Spec 4.1 (`set_acceptance`, `get_pdf`, `email`), section 8 (restart), 10.2. The T07 helpers
(`server_client`, `post_file`, `strip_ids`, `assert_same`, `PDF_MAGIC`) are reused. On the
server, JSON bodies go as `client.post(path, content=body, headers={"Content-Type": "application/json"})`.
The synthetic edge workbook (`edge_workbook_bytes`) has 16 issues: 3 errors (all acceptable),
9 warnings and 4 infos.

- [ ] **Step 1: Write the failing tests.** Add the helper
  `acceptance(report_id: str, ids: list[str], accepted: bool = True) -> str` (`json.dumps` of the
  three fields). Each side uses the `report_id` from its own report JSON.
  - `test_acceptance_refusals_in_store_order_match_server`: use real `ReportServices()` on both
    sides, and check `assert_same` and the status at every step:
    1. Before any upload: 404 `MSG_NO_REPORT`.
    2. Upload the edge workbook on both sides.
    3. `report_id` `"0" * 16` → 409 `MSG_REPORT_NOT_OPEN`.
    4. `ids: []` → 400 `MSG_NO_ITEMS`.
    5. `["1"] * 17` → 400 `MSG_TOO_MANY_ITEMS`.
    6. `["9999"]` → 400 `MSG_UNKNOWN_ITEMS`.
    7. The id of the first `info` issue → 400 `MSG_NOT_ACCEPTABLE`.
    8. The id of the first `warning` → 200, and the stripped JSON is equal on both sides.
  - `test_acceptance_bad_body_is_422`: parametrize the body over `"not json"`,
    `'{"report_id": 1}'` and `"{}"`, with nothing uploaded. Both sides answer 422
    `MSG_BAD_REQUEST_FORMAT`, which shows that the body is checked before the store.
  - `test_pdf_gate_sequence_matches_server`: real `ReportServices()`. Run `get_pdf(None)` against
    `GET /api/report/pdf`, with `assert_same` at every step:
    1. 404 before any upload.
    2. After the edge upload: 409 with `error_count` 3.
    3. Accept the 3 error ids, then: 200.
    4. Undo one error (`accepted=False`), then: 409 with `error_count` 1.
    5. Finally, `engine.store.snapshot(engine.session).pdf_bytes is not None`: the PDF is still
       cached, and the gate still blocks it.
  - `test_pdf_have_version_omits_bytes`: use `FakeServices`. `first = get_pdf(None)` has `pdf`
    and an int `pdf_version`. Then
    `get_pdf(first["pdf_version"]) == {"status": 200, "pdf_version": first["pdf_version"]}`, with
    `render_calls == 1`. After a second upload, `get_pdf(first["pdf_version"])` holds `pdf`, and
    its `pdf_version` is greater.
  - `test_pdf_render_failure_is_500_and_not_cached`: `FakeServices` on both sides with
    `render_error = RuntimeError("SYNTHETIC")`. The reply is `{"status": 500, "detail": MSG_PDF_FAILED}`
    (`assert_same`), and the snapshot's `pdf_bytes is None`. After `render_error` is cleared, both
    sides answer 200, with `render_calls == 2` on both.
  - `test_pdf_memory_error_asks_for_restart`: parametrize `MemoryError()` and `RecursionError()`
    as `render_error`. Expect
    `get_pdf(None) == {"status": 500, "detail": MSG_PDF_FAILED, "restart": True}`.
  - `test_acceptance_keeps_pdf_version_and_cache`: `FakeServices`, whose default report has one
    warning with id `"1"`. `first = get_pdf(None)`; accepting `["1"]` answers 200; then
    `get_pdf(first["pdf_version"]) == {"status": 200, "pdf_version": first["pdf_version"]}`, with
    `render_calls == 1`.
  - `test_email_is_501_or_422_like_render`: the server is
    `server_client(FakeServices(), outlook_email="off")`. Parametrize `(body, status, detail)`
    over:
    - `('{"to": ""}', 501, MSG_EMAIL_UNAVAILABLE)`;
    - `("not json", 422, MSG_BAD_REQUEST_FORMAT)`;
    - `('{"to": 5}', 422, MSG_BAD_REQUEST_FORMAT)`.

    Compare `engine.email(body)` with `POST /api/report/email` using `assert_same`.
  - `test_methods_never_raise`: use `FakeServices`.
    - `build_error = ValueError("SYNTHETIC")` → `load_workbook` returns
      `{"status": 500, "detail": MSG_SERVER_ERROR}`.
    - Clear it and load again. `render_error = ValueError("SYNTHETIC")` → `get_pdf(None)` returns
      `{"status": 500, "detail": MSG_PDF_FAILED}`.
    - `monkeypatch.setattr(engine.store, "update_issue_acceptance", <raises RecursionError>)` →
      `set_acceptance` of a valid body returns
      `{"status": 500, "detail": MSG_SERVER_ERROR, "restart": True}`.
- [ ] **Step 2: Run them and check that they fail.**
  Run: `python -m pytest backend/tests/test_browser_dispatch.py -q`
  Expected: the new tests FAIL with `AttributeError: 'BrowserEngine' object has no attribute`
  (`set_acceptance`, `get_pdf` or `email`). T06's and T07's tests still pass.
- [ ] **Step 3: Implement** the three methods in `dispatch.py`. Each one is wrapped by T07's
  `_answer`.
  - `set_acceptance(body)`, wrapped with `_answer(MSG_SERVER_ERROR, …)`:
    - `AcceptanceRequest.model_validate_json(body)` raises `pydantic.ValidationError` (invalid
      JSON too) → 422 `MSG_BAD_REQUEST_FORMAT`, before the store is touched;
    - `store.update_issue_acceptance(session, req.report_id, req.ids, req.accepted)` raises
      `AcceptanceError` → `{"status": e.status, "detail": e.detail}`;
    - otherwise 200 with the returned report's `json`. The PDF cache and `report_version` stay
      (`store.py:203-244`).
  - `get_pdf(have_version)`, wrapped with `_answer(MSG_PDF_FAILED, …)`. It runs `pdf_for_session`
    on every call, so the export gate runs before the cache every time (spec 4.1):
    - `report is None` → 404 `MSG_NO_REPORT`;
    - `pdf is None` → 409 with `detail` `MSG_EXPORT_BLOCKED` and
      `error_count = open_error_count(report.issues)`;
    - otherwise `pdf_version = store.snapshot(session).version`, read right after the call →
      200 with `pdf_version`, plus `pdf` unless `have_version == pdf_version`;
    - a render failure caches nothing, because `pdf_for_session` caches only after a
      successful render.
  - `email(body)`, wrapped with `_answer(MSG_SERVER_ERROR, …)`: `EmailRequest.model_validate_json(body)`
    raises `ValidationError` → 422 `MSG_BAD_REQUEST_FORMAT`; otherwise 501
    `MSG_EMAIL_UNAVAILABLE`. It never reads the store and never renders: Outlook is never
    available in a browser, which matches the server on Render (D5).
- [ ] **Step 4: Run the tests and check that they pass.**
  Run: `python -m pytest backend/tests/test_browser_dispatch.py -q`, then `python -m pytest backend/tests -q`.
  Expected: all pass, with no `failed`.
- [ ] **Step 5: Commit:** `backend/browser/dispatch.py backend/tests/test_browser_dispatch.py`
  — `feat(browser): BrowserEngine acceptance, PDF and email`.

### Task 9: JS copies of the server messages

**Files:**
- Create: `frontend/src/engine/serverMessages.js`
- Test: create `backend/tests/test_browser_messages.py`

**Interfaces:**
- Consumes: T06 `report_rules`, `upload_rules`; `backend.auth.service`,
  `backend.main._DEFAULT_ERROR_MESSAGES`, `backend.sessions.store.MSG_NO_REPORT`.
- Produces (`frontend/src/engine/serverMessages.js`): one line per constant, exactly
  `export const NAME = "<JSON string>";` for `MSG_NOT_SIGNED_IN`, `MSG_LOGIN_FAILED`,
  `MSG_LOGIN_RATE_LIMITED`, `MSG_NOT_FOUND` (= "Not found."), `MSG_NO_REPORT`,
  `MSG_UPLOAD_SUPERSEDED`, `MSG_EXPORT_BLOCKED`, `MSG_PDF_FAILED`, `MSG_EMAIL_UNAVAILABLE`,
  `MSG_SERVER_ERROR`, `MSG_BAD_REQUEST_FORMAT`, `MSG_NO_FILE`, `MSG_INCOMPLETE`. A leading
  `//` comment block is allowed.

Spec 4.1 (messages are never retyped), 4.4 (`serverMessages.js`), 10.2. The file is generated
from the Python constants, never typed by hand. T15 and T16 import it. Nothing imports it yet, so
the default build does not change.

- [ ] **Step 1: Write the failing tests** in the new `backend/tests/test_browser_messages.py`. Its
  docstring holds the regeneration command of Step 3.
  - `JS_PATH = PROJECT_ROOT / "frontend" / "src" / "engine" / "serverMessages.js"`;
    `LINE = re.compile(r'^export const (MSG_[A-Z_]+) = ("(?:[^"\\]|\\.)*");$')`.
  - `EXPECTED_NAMES`: a frozenset of the 13 names in Interfaces.
  - `HEADER = "// Copies of the server's messages, generated from the Python constants.\n// Do not edit by hand: backend/tests/test_browser_messages.py checks every line.\n"`.
  - `python_messages() -> dict[str, str]`:
    - `MSG_NOT_SIGNED_IN`, `MSG_LOGIN_FAILED` and `MSG_LOGIN_RATE_LIMITED` from
      `backend.auth.service`;
    - `MSG_NOT_FOUND` = `backend.main._DEFAULT_ERROR_MESSAGES[404]`;
    - `MSG_NO_REPORT` from `backend.sessions.store`;
    - then every `MSG_*` name in `vars(report_rules)`, then in `vars(upload_rules)`, in
      definition order.
  - `js_messages() -> dict[str, str]`: read `JS_PATH` (`encoding="utf-8"`, `splitlines()`, so
    CRLF checkouts parse too). Match `LINE` on each line, and `json.loads` the second group.
  - Tests:
    - `test_js_messages_equal_python_constants`: `js_messages()[n] == python_messages()[n]`
      for every name in `python_messages()`.
    - `test_js_has_exactly_the_expected_messages`:
      `set(js_messages()) == set(python_messages()) == EXPECTED_NAMES`. There are no extras, and
      a new `MSG_*` in either rules module fails until it is copied.
    - `test_js_message_lines_are_plain_json_strings`: every line that is not blank and does not
      start with `//` matches `LINE`.
- [ ] **Step 2: Run them and check that they fail.**
  Run: `python -m pytest backend/tests/test_browser_messages.py -q`
  Expected: 3 FAIL with `FileNotFoundError` for `serverMessages.js`.
- [ ] **Step 3: Generate the file** from `<worktree>` (Git Bash; the single quotes stop the shell
  from expanding anything):
  ```bash
  python -c 'import json, pathlib; from backend.tests.test_browser_messages import HEADER, python_messages; pathlib.Path("frontend/src/engine/serverMessages.js").write_text(HEADER + "".join(f"export const {n} = {json.dumps(v)};\n" for n, v in python_messages().items()), encoding="utf-8", newline="\n")'
  ```
  Check: the file has 15 lines (2 comment lines and 13 `export const` lines), and
  `MSG_NOT_FOUND` reads `"Not found."`.
- [ ] **Step 4: Run the tests and check that they pass.**
  Run: `python -m pytest backend/tests/test_browser_messages.py -q`, then `python -m pytest backend/tests -q`.
  Expected: 3 passed. The full suite passes, including T01's
  `test_new_tool_and_test_files_pass_the_guard` on the two new files.
- [ ] **Step 5: Commit:** `frontend/src/engine/serverMessages.js backend/tests/test_browser_messages.py`
  — `feat(browser): JS copies of the server messages, checked against Python`.

## Phase 3 — Engine files and the worker

Delivers the engine pin (`engine-manifest.json`) with its verified download, the core and assets bundles with `fmea-lock.json`, and the engine worker with its core installer.
Done when the pytest tools tests and `node --test "tools/pages/unit/*.test.mjs"` pass, and a changed byte in any engine file or bundle is refused.

### Task 10: Engine pin and verified download: engine-manifest.json and fetch_engine.py

**Files:**
- Create: `tools/pages/fetch_engine.py`, `tools/pages/engine-manifest.json`
- Test: `backend/tests/test_pages_tools.py` (append)

**Interfaces:**
- Consumes: T02 `PYODIDE_VERSION`, `output_dir`, `DEFAULT_MANIFEST`, `load_manifest`; T01 test
  helpers `load_tool`, `REPO_ROOT`.
- Produces (test helpers in `backend/tests/test_pages_tools.py`, reused by T11): `fetch_tool()`,
  `synthetic_wheel`, `synthetic_lock`, `synthetic_sources`, `fake_opener` (Step 1).
- Produces (`tools/pages/fetch_engine.py`):
  - `NPM_METADATA = "https://registry.npmjs.org/pyodide/314.0.8"`,
    `NPM_TARBALL = "https://registry.npmjs.org/pyodide/-/pyodide-314.0.8.tgz"`,
    `PYODIDE_CDN = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/"`,
    `RUNTIME_FILES = ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip")`,
    `LOCK_WHEELS = {"pillow": "12.2.0", "pydantic": "2.12.5", "pydantic-core": "2.41.5", "annotated-types": "0.7.0", "typing-extensions": "4.15.0", "typing-inspection": "0.4.2", "charset-normalizer": "3.4.7"}`,
    `PYPI_WHEELS = {"openpyxl": "3.1.5", "et-xmlfile": "2.0.0", "reportlab": "4.5.1"}`,
    `normalise(name: str) -> str` (PEP 503: lower-case, runs of `-_.` → `-`).
  - Manifest shape (written `json.dumps(m, indent=2, sort_keys=True) + "\n"`; `files` sorted by
    `name`, exactly 14: 4 `npm`, 7 `pyodide`, 3 `pypi`):
    ```json
    {"v": 1, "pyodide": "314.0.8",
     "npm": {"tarball": "<NPM_TARBALL>", "integrity": "sha512-<base64>"},
     "files": [
       {"name": "pyodide.mjs", "source": "npm", "member": "package/pyodide.mjs", "sha256": "<hex>"},
       {"name": "<file_name from the lock>", "source": "pyodide", "url": "<PYODIDE_CDN><file_name>",
        "package": "<lock key>", "version": "<version>", "sha256": "<hex>"},
       {"name": "<wheel filename>", "source": "pypi", "url": "https://files.pythonhosted.org/…",
        "package": "openpyxl", "version": "3.1.5", "sha256": "<hex>"}]}
    ```
  - Cache layout: `<cache>/pyodide-314.0.8.tgz` and `<cache>/files/<name>` for the 14 files.
  - `download(url: str) -> bytes` (https only, `urllib.request`, timeout 120 s).
  - `fetch(manifest: dict, cache: Path, opener: Callable[[str], bytes] = download) -> list[str]`
    (checks npm `integrity` (sha512), extracts the 4 runtime members, checks every file's
    sha256, reuses a cached file whose sha256 matches without calling `opener`).
  - `pin(cache: Path, opener: Callable[[str], bytes] = download) -> dict` (npm metadata
    `dist.tarball`/`dist.integrity`; the tarball's `package/pyodide-lock.json` entries whose
    normalised key is in `LOCK_WHEELS`, versions must match; PyPI JSON
    `https://pypi.org/pypi/<name>/<version>/json`, the one `bdist_wheel` file and its
    `digests.sha256`; the 4 runtime sha256 from the tarball members).
  - CLI: `python tools/pages/fetch_engine.py --cache DIR [--manifest PATH]` (exit 1 naming each
    mismatch); `python tools/pages/fetch_engine.py --pin --cache DIR --write PATH` (PC only,
    after the Ask). `--cache` goes through `output_dir`.

Spec 4.2 ("What it loads", the manifest), 7.1 step 6, 7.2 ("Where tools
write"), 12 item 12. The spec downloads engine files in CI only. The pin needs their checksums,
so this task makes one download onto the PC (Steps 5–8), asked for first.

- [ ] **Step 1: Write the failing tests** (append to `backend/tests/test_pages_tools.py`; no
  network). Module-level `fetch_tool()` returns `load_tool("fetch_engine.py")`; fixture `fe`
  returns `fetch_tool()`. A helper that needs fetch_engine's names runs `fe = fetch_tool()`
  inside its own body (never at module level), so the file still collects while the tool is
  missing. Module-level helpers, reused by Task 11:
  - `synthetic_wheel(file_name: str) -> bytes` = `b"SYNTHETIC wheel " + file_name.encode()`.
  - `synthetic_lock(**versions: str) -> dict`: `info` `{"arch": "wasm32", "python": "3.14.2", "version": "314.0.8"}`;
    `packages` = the 7 `LOCK_WHEELS` entries (versions overridable; key `typing_extensions`
    written with an underscore, to exercise `normalise`) plus `micropip` (depends `["packaging"]`).
    Each entry has exactly `name`, `version`, `file_name` (`<name>-<version>-py3-none-any.whl`),
    `sha256` (of `synthetic_wheel`), `imports`, `depends`, `install_dir`, `package_type`,
    `unvendored_tests`, `tool`. Depends: pydantic → pydantic-core, annotated-types,
    typing-extensions, typing-inspection; pydantic-core and typing-inspection → typing-extensions.
  - `synthetic_sources(lock: dict | None = None) -> dict[str, bytes]` (default `synthetic_lock()`),
    URL → bytes: `NPM_TARBALL` → an in-memory `tarfile` "w:gz" of `package/<each RUNTIME_FILES name>`
    (`b"SYNTHETIC " + name`) and `package/pyodide-lock.json`; `NPM_METADATA` →
    `{"dist": {"tarball": NPM_TARBALL, "integrity": "sha512-" + base64 of its sha512}}`;
    `PYODIDE_CDN + file_name` → its wheel; per `PYPI_WHEELS` item, with
    `f = <name, "-" → "_">-<version>-py3-none-any.whl` and `W = "https://files.pythonhosted.org/packages/00/" + f`,
    the PyPI JSON URL → `{"urls": [{"packagetype": "sdist"}, {"packagetype": "bdist_wheel", "filename": f, "url": W, "digests": {"sha256": …}}]}`
    and `W` → `synthetic_wheel(f)`.
  - `fake_opener(sources, calls: list[str])`: appends the URL to `calls`, returns
    `sources[url]`, raises `OSError` for an unknown URL.

  Tests (`m = fe.pin(tmp_path / "pin", fake_opener(sources, []))` unless stated):
  - `test_fetch_downloads_and_verifies_every_file`: `fe.fetch(m, cache, opener) == []`; each of
    the 14 `cache / "files" / name` has the manifest sha256; `cache / "pyodide-314.0.8.tgz"`
    equals the tarball; `sorted(calls)` = the tarball URL plus the 10 wheel URLs.
  - `test_fetch_names_a_file_whose_checksum_differs`: one pyodide wheel's bytes changed in
    `sources`; `m` written to `tmp_path / "m.json"`; `monkeypatch.setattr(fe, "download", fake_opener(sources, []))`;
    `fe.main(["--cache", str(cache), "--manifest", str(path)]) == 1`; output holds
    `"<name>: sha256 differs from engine-manifest.json"` and ends with
    `"Engine files: 1 problem(s). Nothing may be published."`; that file is not in the cache.
  - `test_fetch_checks_npm_integrity`: the tarball in `sources` replaced by one whose
    `pyodide.mjs` differs; `fe.fetch(...) == ["pyodide-314.0.8.tgz: npm integrity differs from engine-manifest.json"]`;
    neither the tarball nor any runtime file is in the cache.
  - `test_fetch_reuses_a_verified_cache`: a second `fetch` into the same cache leaves
    `calls == []`; after one byte of a cached wheel changes, the next `fetch` requests only that
    wheel's URL and returns `[]`.
  - `test_pin_builds_the_manifest_from_metadata`: `v` 1; `pyodide` "314.0.8"; `m["npm"]` =
    `{"tarball": NPM_TARBALL, "integrity": "sha512-<b64 of the tarball>"}`; 14 names, sorted;
    `Counter` of sources `{"npm": 4, "pyodide": 7, "pypi": 3}`; runtime `member == "package/" + name`;
    pyodide `url == PYODIDE_CDN + name`; no `micropip`; the tarball is in `tmp_path / "pin"`.
    `synthetic_lock(pillow="12.1.0")` → `pytest.raises(ValueError, match="pillow")`.
  - `test_committed_manifest_pins_14_files`: `text` = `read_text()` of
    `REPO_ROOT / "tools/pages/engine-manifest.json"` (CRLF becomes LF), `m = json.loads(text)`;
    `text == json.dumps(m, indent=2, sort_keys=True) + "\n"`; `v` 1, `pyodide` "314.0.8", 14
    unique names, sources 4/7/3, each `sha256` matches `^[0-9a-f]{64}$`, `npm.integrity` starts
    `sha512-`; tarball host `registry.npmjs.org`, pyodide URLs start with `PYODIDE_CDN`, pypi host
    `files.pythonhosted.org`; `{normalise(package): version}` equals `LOCK_WHEELS` (pyodide) and
    `PYPI_WHEELS` (pypi).
- [ ] **Step 2: Run them and check that they fail.**
  Run: `python -m pytest backend/tests/test_pages_tools.py -q -k "test_fetch_ or test_pin_builds or test_committed_manifest"`
  Expected: FAIL. `load_tool` cannot find `tools/pages/fetch_engine.py`.
- [ ] **Step 3: Implement `tools/pages/fetch_engine.py`** (stdlib; the Global Constraints rules for tools).
  - `download`: `ValueError` unless the scheme is `https`; `urllib.request.urlopen(url, timeout=120)`.
  - `fetch` writes only verified bytes (`write_bytes`). Tarball: reuse the cached one when its
    `sha512-<base64>` equals `npm.integrity`, else `opener(npm.tarball)` and check. Runtime
    files: `tarfile` `extractfile(member)`, never `extractall`. Other files: reuse when the
    cached sha256 matches, else `opener(url)`.
  - Problem lines, exact: `<name>: sha256 differs from engine-manifest.json`,
    `<name>: download failed (<exception class name>)` (`OSError`, `ValueError`),
    `<name>: missing from the npm tarball`, and
    `pyodide-314.0.8.tgz: npm integrity differs from engine-manifest.json` (the 4 runtime files
    are then skipped).
  - `pin` raises `ValueError` naming the package or URL when npm `dist.tarball` is not
    `NPM_TARBALL`, the tarball fails `dist.integrity`, a `LOCK_WHEELS` entry is missing or has
    another version, or PyPI lists other than one `bdist_wheel` on `files.pythonhosted.org`. It
    saves the verified tarball in the cache; lock entries keep their own key as `package`.
  - `main`: `cache = guard.output_dir(args.cache)` before any input is read. Without `--pin`,
    it reads `--manifest` (default `guard.DEFAULT_MANIFEST`) with `guard.load_manifest` (T02);
    with `--pin` it reads no manifest (none exists yet) and writes it to `--write`. It passes
    `opener=download` at call time, so tests can replace `fe.download`. Output, exact: the
    problem lines, then `Engine files: <n> problem(s). Nothing may be published.` (exit 1) or
    `Engine files: OK (14 files in <cache>)` (exit 0). `--pin` without `--write` is an argparse
    error (exit 2); `--pin` writes the manifest with `write_bytes` (LF) and prints
    `Engine pin: wrote <PATH> (14 files)`, or `Engine pin failed: <message>` (exit 1).
- [ ] **Step 4: Run the tests.** Same command. Expected: 5 passed;
  `test_committed_manifest_pins_14_files` still fails (`FileNotFoundError`: no manifest yet).
- [ ] **Step 5: Ask the user** — "To pin the engine I need to download, once, onto this PC: the
  Pyodide 314.0.8 package from registry.npmjs.org (I will measure it before downloading; at
  most about 60 MB), the 10 Python wheel files it uses from cdn.jsdelivr.net and
  files.pythonhosted.org, plus small version-information files from registry.npmjs.org and
  pypi.org: about 12 MB more for the wheels. They go into a temporary folder outside the
  project and are never committed. The same files let the engine tests run on this PC. May I?"
  Stop until they answer. On no: stop and report that the pin cannot be written without these
  checksums, so the plan cannot go on. No network use on the PC for this task before a yes.
- [ ] **Step 6: Measure the tarball without downloading it** (only after the yes).
  `python -I -c "import urllib.request as u; r = u.urlopen(u.Request('https://registry.npmjs.org/pyodide/-/pyodide-314.0.8.tgz', method='HEAD'), timeout=60); print(r.headers['Content-Length'])"`
  Tell the user that number in MB (one decimal). Above 60 MB: stop and ask again before Step 7
  — "The Pyodide package is <n> MB, more than the 60 MB I said. May I still download it?"
- [ ] **Step 7: Write the pin** (`<engine-cache>` = `<scratch>/engine-cache`).
  Run: `python tools/pages/fetch_engine.py --pin --cache <engine-cache> --write tools/pages/engine-manifest.json`
  Expected: `Engine pin: wrote tools/pages/engine-manifest.json (14 files)`. If a host does not
  answer or is blocked (the corporate web proxy may hold it back), stop and tell the user which
  host; never try another source.
- [ ] **Step 8: Download and verify the 14 files.**
  Run: `python tools/pages/fetch_engine.py --cache <engine-cache>`
  Expected: last line `Engine files: OK (14 files in <engine-cache>)`. Keep `<engine-cache>`
  until Task 27 (Tasks 11, 20 and 24–27 use it); if it is lost, ask the user before downloading again.
- [ ] **Step 9: Run the tests.** `python -m pytest backend/tests -q`. Expected: all pass,
  including `test_committed_manifest_pins_14_files` and `test_new_tool_and_test_files_pass_the_guard`.
- [ ] **Step 10: Commit:** `tools/pages/fetch_engine.py tools/pages/engine-manifest.json backend/tests/test_pages_tools.py`
  — `feat(pages): engine pin and verified download`.

### Task 11: Core and assets bundles: build_core_bundle.py

**Files:**
- Create: `tools/pages/build_core_bundle.py`
- Test: `backend/tests/test_pages_tools.py` (append)

**Interfaces:**
- Consumes: T02 `CORE_FILES`, `CORE_DIRS`, `ASSET_BINARY`, `ASSET_TEXT`, `core_path_allowed`,
  `canonical_json`, `engine_folder_name`, `load_manifest`, `output_dir`; T10 manifest and cache
  layout; T10 `LOCK_WHEELS`, `normalise` (as `fe.LOCK_WHEELS`, `fe.normalise`); T10 test helpers `fetch_tool`, `synthetic_lock`, `synthetic_sources`, `fake_opener`;
  T01 test helpers `load_tool`, `git`, `make_repo`, `REPO_ROOT` and the module-level `guard`.
- Produces (`tools/pages/build_core_bundle.py`):
  - `PACKAGES = ["pydantic", "pillow", "charset-normalizer", "openpyxl", "et-xmlfile", "reportlab"]`
  - `PYPI_LOCK = {"openpyxl": (["openpyxl"], ["et-xmlfile"]), "et-xmlfile": (["et_xmlfile"], []), "reportlab": (["reportlab"], ["pillow", "charset-normalizer"])}` (imports, depends)
  - `class BundleError(Exception)`
  - `list_bundle_files(repo: Path) -> tuple[list[str], list[str], list[str]]` (core, asset
    binary, asset text) from `git ls-tree -r --name-only HEAD`; `BundleError` for any other
    committed file in `CORE_DIRS` (including subfolders and non-`.py` files) or `backend/assets/`,
    and for a missing allowlisted file.
  - `read_committed(repo: Path, path: str) -> bytes` (`git show HEAD:<path>`).
  - `build_bundle(repo: Path, text: list[str], binary: list[str]) -> bytes` =
    `canonical_json({"v": 1, "files": {path: utf-8 text}, "binary": {path: base64}})`.
  - `build_fmea_lock(pyodide_lock: dict, manifest: dict) -> bytes`: `info` kept; `packages` =
    the 7 lock entries (normalised key in `LOCK_WHEELS`) copied unchanged under their own keys,
    plus 3 entries keyed `openpyxl`, `et-xmlfile`, `reportlab` with `name`, `version`,
    `file_name`, `sha256` (from the manifest), `imports`, `depends` (from `PYPI_LOCK`),
    `install_dir: "site"`, `package_type: "package"`, `unvendored_tests: false`, `tool: {}`;
    `BundleError` if Pyodide's entries carry any field the PyPI entries lack; `BundleError`
    naming the package when any `depends` entry of the 10 (normalised with T10 `normalise`) is
    not a key of the cut lock, so the lock is closed under `depends`; bytes =
    `canonical_json(...)`.
  - CLI `python tools/pages/build_core_bundle.py --cache DIR --out DIR [--repo DIR] [--manifest PATH]`
    writes to `--out` (via `output_dir`): `fmea-core-<12 hex>.json`, `fmea-assets-<12 hex>.json`,
    `fmea-lock.json`, `engine-paths.json` =
    `{"py": "engine/<engine_folder_name>/", "core": "engine/fmea-core-<12 hex>.json", "assets": "engine/fmea-assets-<12 hex>.json", "packages": PACKAGES}`.

Spec 4.2 ("Core and assets as text", "Contents", "`fmea-lock.json`",
"Files and folders", "Other outputs"), 7.1 step 7, 10.2 (core builder).

- [ ] **Step 1: Write the failing tests** (append to `backend/tests/test_pages_tools.py`).
  Fixture `bcb` = `load_tool("build_core_bundle.py")`. Use T01's module-level `guard`; never
  define a fixture or another variable named `guard`. Module-level helpers:
  `make_bundle_repo(tmp_path) -> Path`: makes `tmp_path / "repo"`, runs T01 `make_repo` on it,
  writes there the `HEAD` blob (`git(REPO_ROOT, "show", "HEAD:" + p).stdout`) of every
  `git ls-files` path of `REPO_ROOT` that passes `guard.core_path_allowed` or is in
  `ASSET_BINARY`/`ASSET_TEXT`, stages those paths and commits; `engine_inputs(tmp_path)` →
  `(cache, manifest_path, manifest)`: inside its body `fe = fetch_tool()`, then
  `manifest = fe.pin(cache, fake_opener(synthetic_sources(), []))` (Task 10 helpers), written
  to `tmp_path / "engine-manifest.json"`. Outputs go to
  `tmp_path / "out"`, outside the throwaway repo.
  - `test_bundle_reads_committed_content_only`: append `# UNCOMMITTED` to
    `backend/pdf/styles.py` in the work tree, add untracked `backend/pdf/notes.py` and
    `backend/pdf/__pycache__/x.pyc`; `list_bundle_files` lists neither new file and the core
    bundle's `files["backend/pdf/styles.py"]` has no `# UNCOMMITTED`.
  - `test_bundle_refuses_an_unlisted_committed_file` (parametrized `backend/report/data.json`,
    `backend/assets/extra.png`, `backend/excel/sub/helper.py`): commit it;
    `pytest.raises(bcb.BundleError, match=re.escape(path))`.
  - `test_bundle_refuses_a_missing_allowlisted_file`: `git rm -q backend/browser/dispatch.py`,
    commit; `BundleError` naming that path.
  - `test_bundle_never_includes_server_modules`: `list_bundle_files(REPO_ROOT)`: no path is
    `backend/main.py`, `backend/api/upload.py`, matches `backend/api/routes_*.py` or starts with
    `backend/auth/`, `backend/mail/`, `backend/tests/`; every `CORE_FILES` path is in the core list.
  - `test_fonts_and_logo_only_in_the_assets_json`: core JSON `binary == {}` and no key under
    `backend/assets/`; assets JSON `binary` keys `== set(ASSET_BINARY)`, `files` keys
    `== set(ASSET_TEXT)`; `b64decode` of the Regular font equals its committed blob.
  - `test_json_names_start_with_their_own_sha256`: `bcb.main(["--cache", …, "--out", …, "--repo", …, "--manifest", …]) == 0`;
    `--out` holds exactly the 4 names; `guard.named_hash_ok(name, data)` for the core and
    assets JSON; `engine-paths.json` `core`/`assets` are `engine/<those names>` and
    `packages == PACKAGES`.
  - `test_fmea_lock_holds_ten_packages_with_pyodide_fields`: `out = build_fmea_lock(synthetic_lock(), manifest)`;
    `out == guard.canonical_json(json.loads(out))`; `info` unchanged; 10 packages, no `micropip`;
    every entry's key set equals a Pyodide entry's; PyPI `imports`/`depends` as `PYPI_LOCK` and
    `sha256`/`file_name` as the manifest. A Pyodide entry with an extra `"shared_library": False`
    raises `BundleError`.
  - `test_fmea_lock_is_closed_under_depends`: `pydantic` depends plus `"packaging"` →
    `BundleError` matching `pydantic`; `synthetic_lock()` unchanged passes.
  - `test_engine_folder_name_comes_from_manifest_and_lock`: `py` of `engine-paths.json` equals
    `"engine/" + guard.engine_folder_name(manifest, <out>/fmea-lock.json bytes) + "/"`; with one
    manifest `sha256` changed the folder name differs.
  - `test_same_commit_gives_the_same_bytes`: two runs into two `--out` folders give equal bytes
    for all 4 files.
  - `test_bundle_out_inside_the_work_tree_is_refused`: `--out <repo>/out` with a `--cache` and
    `--manifest` that do not exist: `SystemExit` code 2 and output
    `Refusing to write inside the work tree: <path> is not ignored by git` (the output folder is
    checked before any input is read).
- [ ] **Step 2: Run them and check that they fail.**
  Run: `python -m pytest backend/tests/test_pages_tools.py -q -k "bundle or fmea_lock or engine_folder or same_commit or fonts_and_logo or json_names"`
  Expected: FAIL. `load_tool` cannot find `tools/pages/build_core_bundle.py`.
- [ ] **Step 3: Implement `tools/pages/build_core_bundle.py`** (stdlib; sibling imports
  `check_data_guard as guard` and `fetch_engine as fe` for `LOCK_WHEELS` and `normalise`).
  - `list_bundle_files`: `git -C <repo> ls-tree -r --name-only -z HEAD`. A path under a
    `CORE_DIRS` folder that fails `core_path_allowed`, or under `backend/assets/` and not in
    `ASSET_BINARY`/`ASSET_TEXT`, raises `BundleError("Not on the bundle allowlist: <path>")`; a
    missing `CORE_FILES`/`ASSET_*` path raises `BundleError("Missing from the commit: <path>")`.
    Every other path is ignored. Lists are sorted.
  - `build_bundle`: text decoded strictly as UTF-8; `base64.b64encode(...).decode("ascii")`.
  - `build_fmea_lock`: the PyPI field set is the 10 fields above. The extra-field error names
    the package and the fields; the closure error is
    `BundleError("<package> depends on <dep>, which is not in fmea-lock.json")`. A missing or
    second entry for a `LOCK_WHEELS` name also raises `BundleError`.
  - `main`: `out = guard.output_dir(args.out)` first (`--out` optional: spec 7.2 gives a new
    temp folder by default); `--repo` defaults to `Path(__file__).resolve().parents[2]`,
    `--manifest` to `guard.DEFAULT_MANIFEST`. The Pyodide lock is the member
    `package/pyodide-lock.json` of `<cache>/pyodide-314.0.8.tgz` (read with `extractfile`).
    All four files are written with `write_bytes`; `engine-paths.json` = `canonical_json(...)`.
    Output, exact: `Core bundle: OK (<core name>, <assets name>) in <out>` (exit 0), or the
    `BundleError` text then `Core bundle: not built.` (exit 1).
- [ ] **Step 4: Run the tests.** Same command as Step 2. Expected: `13 passed` (11 tests, one
  of them parametrized three ways).
- [ ] **Step 5: Build from the real engine cache** (Task 10 `<engine-cache>`).
  Run: `python tools/pages/build_core_bundle.py --cache <engine-cache> --out <scratch>/core`
  Expected: `Core bundle: OK (…) in <scratch>/core`; the core JSON is about 0.23 MB and the
  assets JSON about 2.2 MB (spec 4.2). A `BundleError` about lock fields or `depends` means the
  real Pyodide lock differs from spec 4.2: stop and tell the user.
- [ ] **Step 6: Run the whole suite.** `python -m pytest backend/tests -q`. Expected: all pass,
  including `test_new_tool_and_test_files_pass_the_guard`.
- [ ] **Step 7: Commit:** `tools/pages/build_core_bundle.py backend/tests/test_pages_tools.py`
  — `feat(pages): core and assets bundles from committed files only`.

### Task 12: Engine worker and core installer

**Files:**
- Create: `frontend/src/engine/installCore.js`, `frontend/src/engine/engine.worker.js`
- Create: `tools/pages/unit/fakes.mjs`
- Test: `tools/pages/unit/install-core.test.mjs`, `tools/pages/unit/engine-worker.test.mjs`

**Interfaces:**
- Consumes: T11 bundle shape `{"v": 1, "files": {}, "binary": {}}`; T07/T08 `BrowserEngine`
  methods.
- Produces (`frontend/src/engine/installCore.js`, no Vite-only inputs):
  - `export function loadOptions({indexURL, lockFileURL, packageBaseUrl, stdLibURL, packages})`
    → those five plus `stdout: () => {}`, `stderr: () => {}`,
    `env: {PYDANTIC_DISABLE_PLUGINS: '__all__'}` (integrity checking left at its default).
  - `export async function checkNamedDigest(name, bytes)` (throws
    `Error('digest mismatch: ' + name)` unless the SHA-256 hex of `bytes` starts with the 12 hex
    in `name`).
  - `export function parseBundle(bytes)` → `{v, files, binary}` (throws unless `v === 1`).
  - `export async function installCore(pyodide, bundles, {maxUploadMb, root = '/fmea'})` →
    the `BrowserEngine` PyProxy (files written under `root` with `FS.mkdirTree`/`FS.writeFile`,
    `binary` base64-decoded; `root` first on `sys.path`; `BrowserEngine(max_upload_mb=maxUploadMb)`;
    `warm_up()` called).
- Produces (`frontend/src/engine/engine.worker.js`):
  - `export function createEngineWorker({post, importModule = (url) => import(url), fetchImpl = fetch})`
    → `{onMessage(event): Promise<void>}`. `init` → `importModule(config.indexURL + 'pyodide.mjs')`,
    `loadPyodide(loadOptions(config))`, fetch `coreURL` and `assetsURL`, `checkNamedDigest`
    (name = last path segment), `parseBundle`, `installCore` → `post({type: 'ready'})`; any
    failure → `post({type: 'failed'})`. `call` → one at a time in arrival order; ops `load`
    (`load_workbook(filename, data as Python bytes)`), `report`, `accept` (`set_acceptance(body)`),
    `pdf` (`get_pdf(haveVersion ?? null)`), `email`, `discard`; reply
    `{type: 'reply', id, status, detail?, errorCount?, json?, pdf?, pdfVersion?, restart?}`
    (`error_count` → `errorCount`, `pdf_version` → `pdfVersion`; `pdf` a fresh `ArrayBuffer`
    posted in the transfer list); a JS exception in the glue → `post({type: 'fatal'})`.
  - Bottom of the module, only when `typeof WorkerGlobalScope !== 'undefined' && self instanceof WorkerGlobalScope`:
    install the handler, `self.addEventListener('securitypolicyviolation', (e) => self.postMessage({type: 'csp', directive: e.effectiveDirective}))`,
    and as the last statement `self.postMessage({type: 'loaded'})`.
- Produces (`tools/pages/unit/fakes.mjs`): `class FakePyodide` (records `FS.mkdirTree`,
  `FS.writeFile`, `runPython`, `pyimport`; returns a fake `BrowserEngine` whose methods return
  scripted dicts), `fakeLoadPyodide(fake)`, `fakePdfBytes(): Uint8Array` (built at run time from
  `'%' + 'PDF-'`, never a literal; see "No committed file looks like a forbidden type").

Spec 4.2 (Files, start-up sequence, message protocol, CSP forwarding),
9.3, 10.4 (unit tests). Node loads `frontend/src/engine/*.js` as ES modules because
`frontend/package.json` has `"type": "module"`; tests import them by relative URL
(`new URL('../../../frontend/src/engine/<file>', import.meta.url)`).

- [ ] **Step 1: Write `tools/pages/unit/fakes.mjs`** (test helpers, no `node:test` import).
  - `new FakePyodide({replies = {}, log = []} = {})`, fields: `dirs` (Set), `files` (Map path →
    string or `Uint8Array`), `ran` (code strings), `events` (`'mkdirTree'`, `'writeFile'`,
    `'runPython'`, `'pyimport'` in call order), `loadOptions`, `engineKwargs`, `engine`.
  - `runPython(code)` returns `(x) => x` (stands in for the bytes helper).
    `pyimport('backend.browser.dispatch')` returns
    `{BrowserEngine: {callKwargs(kw) {fake.engineKwargs = kw; return fake.engine;}}, destroy() {}}`.
  - `engine` has `calls` and the methods `warm_up`, `load_workbook`, `get_report`,
    `set_acceptance`, `get_pdf`, `email`, `discard`. Each pushes `[method, ...args]` to `calls`
    and `'call ' + method` to `log`, then returns `{toJs: () => ({...dict}), destroy() {}}`, where
    `dict` = `replies[method]` (a function of the args is called; it may throw), default `{status: 200}`.
  - `fakeLoadPyodide(fake)` → `async (options) => { fake.loadOptions = options; return fake; }`.
  - `fakePdfBytes()` → `new TextEncoder().encode('%' + 'PDF-1.7\n% SYNTHETIC\n%%EOF\n')`.
- [ ] **Step 2: Write the failing tests** (`node:test`, `node:assert/strict`; hashes with
  `node:crypto` `createHash('sha256')`). `install-core.test.mjs`:
  - `loadOptions keeps the four URLs and silences output`: called with the five keys plus
    `coreURL`; sorted keys equal `env, indexURL, lockFileURL, packageBaseUrl, packages, stdLibURL, stderr, stdout`;
    `stdout('x') === undefined`; `env` deep-equals `{PYDANTIC_DISABLE_PLUGINS: '__all__'}`.
  - `checkNamedDigest accepts a matching prefix and rejects another`: bytes `SYNTHETIC`; the name
    `fmea-core-<first 12 hex>.json` resolves; `fmea-core-000000000000.json` and `fmea-core.json`
    reject, the first with message `digest mismatch: fmea-core-000000000000.json`.
  - `parseBundle refuses a version other than 1`: `{"v": 2, …}` throws; `{"v": 1, "files": {}, "binary": {}}`
    parses.
  - `installCore writes text and base64 files under /fmea and builds the engine with max_upload_mb`:
    core `{v: 1, files: {'backend/__init__.py': '', 'backend/browser/dispatch.py': '# SYNTHETIC\n'}, binary: {}}`,
    assets `{v: 1, files: {}, binary: {'backend/assets/tnb-genco-logo.png': <base64 of [0, 1, 2, 254, 255]>}}`,
    `{maxUploadMb: 20}`: `files.get('/fmea/backend/browser/dispatch.py') === '# SYNTHETIC\n'`;
    the logo bytes equal `[0, 1, 2, 254, 255]`; `dirs` has `/fmea/backend/browser`; `ran[0]`
    contains `sys.path.insert(0, "/fmea")`; `engineKwargs` deep-equals `{max_upload_mb: 20}`;
    the result is `fake.engine`; `engine.calls` is `[['warm_up']]`; every `writeFile` event comes
    before the `pyimport` event.

  `engine-worker.test.mjs` (`config` = absolute `http://127.0.0.1:8000/FMEA-Genco/try/engine/…`
  URLs with `maxUploadMb: 20`; core and assets JSON served under names made from their own
  sha256; `fetchImpl` answers `new Response(bytes)` from a Map, else 404; `post` records
  `{message, transfer}` and pushes `'reply ' + message.id` for a reply to the fake's `log`; a
  helper starts a worker and awaits `init`):
  - `init posts ready after installing the core`: `importModule` got `indexURL + 'pyodide.mjs'`;
    `fake.loadOptions` has the four URLs and `packages`; fetched `[coreURL, assetsURL]`;
    `files` holds `/fmea/backend/__init__.py`; posted exactly `[{type: 'ready'}]`.
  - `a failed pyodide import posts failed`: `importModule` rejects → posted `[{type: 'failed'}]`; no fetch.
  - `a core JSON whose sha256 does not match its name posts failed`: core served as
    `fmea-core-000000000000.json` → `[{type: 'failed'}]`; `files.size === 0`.
  - `calls run one at a time in arrival order`: `load` (id 1, `filename: 'SYNTHETIC.xlsx'`,
    `data` an `ArrayBuffer` of `[1, 2, 3]`) and `report` (id 2) sent without awaiting; the
    shared `log` is `['call load_workbook', 'reply 1', 'call get_report', 'reply 2']`;
    `load_workbook` got `'SYNTHETIC.xlsx'` and bytes `[1, 2, 3]`.
  - `a pdf reply transfers its buffer`: `get_pdf` returns `{status: 200, pdf: fakePdfBytes(), pdf_version: 1}`;
    `message.pdf` is an `ArrayBuffer` equal to `fakePdfBytes()`, `transfer` is `[message.pdf]`,
    `message.pdfVersion === 1`.
  - `reply keys become errorCount and pdfVersion`: `{status: 409, detail: 'SYNTHETIC', error_count: 3}`
    → exactly `{type: 'reply', id, status: 409, detail: 'SYNTHETIC', errorCount: 3}`;
    `haveVersion: 2` → `get_pdf` got `2`, and `{status: 200, pdf_version: 2}` → exactly
    `{type: 'reply', id, status: 200, pdfVersion: 2}`; no `haveVersion` → `get_pdf` got `null`;
    `restart: true` is passed on.
  - `an exception in the glue posts fatal`: `get_report` throws → posted `{type: 'fatal'}` and no reply.
  - `importing the module outside a worker posts nothing`: set `globalThis.self` to an object
    with `mock.fn()` `postMessage` and `addEventListener`; import `engine.worker.js?outside`
    (a fresh module instance); neither was called; delete `globalThis.self`.
- [ ] **Step 3: Run them and check that they fail.**
  Run: `node --test "tools/pages/unit/*.test.mjs"`
  Expected: FAIL with `ERR_MODULE_NOT_FOUND` for `installCore.js` and `engine.worker.js`.
- [ ] **Step 4: Implement `frontend/src/engine/installCore.js`.** `checkNamedDigest` takes the
  12 hex from `/-([0-9a-f]{12})\.json$/` (no match throws the same error) and hashes with
  `crypto.subtle.digest('SHA-256', bytes)`. `parseBundle` decodes with
  `new TextDecoder('utf-8', {fatal: true})`. `installCore` creates each folder with
  `FS.mkdirTree`, writes text as a string and `binary` as
  `Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))`, then
  `runPython('import sys\nsys.path.insert(0, ' + JSON.stringify(root) + ')')`,
  `pyimport('backend.browser.dispatch')`, `BrowserEngine.callKwargs({max_upload_mb: maxUploadMb})`
  and `warm_up()`. Spec 4.2 step 4.
- [ ] **Step 5: Implement `frontend/src/engine/engine.worker.js`.**
  - `importModule` default is written `(url) => import(/* @vite-ignore */ url)`, so Vite leaves
    the runtime URL alone; the dynamic `import()` is checked against `script-src` (spec 9.3).
  - `init`: the spec 4.2 start-up order; a fetch that is not `ok` fails the start. After
    `installCore`, keep the engine and `toBytes = pyodide.runPython('lambda b: b.to_bytes()')`
    (a `Uint8Array` becomes Python `bytes`). Post nothing but `ready` or `failed`; log nothing.
  - `call`: chain every call on one promise (`queue = queue.then(() => run(msg))`). Convert the
    result with `toJs({dict_converter: Object.fromEntries})`; copy only the keys present, renamed
    as in Interfaces; `pdf` becomes `bytes.slice().buffer` and goes in the transfer list. Destroy
    every PyProxy the call made (bytes argument, result) in a `finally` with `x?.destroy?.()`
    (the fakes hand back plain values). An unknown op, a call before `ready` or any thrown error
    posts `{type: 'fatal'}`.
  - Bottom block exactly as Interfaces, with `post: (message, transfer = []) => self.postMessage(message, transfer)`
    and `self.addEventListener('message', (event) => { worker.onMessage(event); })`.
- [ ] **Step 6: Run the tests.** `node --test "tools/pages/unit/*.test.mjs"`, then
  `python -m pytest backend/tests/test_pages_tools.py -q -k new_tool_and_test_files`.
  Expected: 12 Node tests pass; the guard test passes (`fakes.mjs` builds its PDF bytes at run time).
- [ ] **Step 7: Commit:** `frontend/src/engine/installCore.js frontend/src/engine/engine.worker.js tools/pages/unit/fakes.mjs tools/pages/unit/install-core.test.mjs tools/pages/unit/engine-worker.test.mjs`
  — `feat(engine): worker start-up and core installer`.

## Phase 4 — The in-page engine and server

Delivers the password check (`gate.js`), the worker host (`engineHost.js`), the in-page server (`browserServer.js`: sign-in, marker, idle, routes, upload, PDF cache) and the guarded wiring in `client.js` plus `vite.pages.config.js`.
Done when all Node unit tests pass, a Pages build for `/FMEA-Genco/try/` succeeds with the exact CSP, and the default build contains no browser-edition string.

### Task 13: Password check in the page: gate.js and its vectors

**Files:**
- Create: `frontend/src/engine/gate.js`, `tools/pages/unit/gate-vectors.json`,
  `tools/pages/unit/gate.test.mjs`
- Modify: `frontend/package.json:13-18` (dependency `"@noble/hashes": "2.5.0"`),
  `frontend/package-lock.json`
- Test: `backend/tests/test_pages_tools.py` (append), `tools/pages/unit/gate.test.mjs`

**Interfaces:**
- Consumes: `backend.auth.passwords` (`hash_password`, `_scrypt`, `verify_password`,
  `is_password_hash`); T01 `REPO_ROOT` in `backend/tests/test_pages_tools.py`.
- Produces (`frontend/src/engine/gate.js`, imports `scryptAsync` from `@noble/hashes/scrypt.js`):
  - `export const MAX_CREDENTIAL_LENGTH = 1024;`
  - `export const PY_WHITESPACE = "<JSON string>";` (one line; every character `c` with Python
    `c.isspace()`)
  - `export function pyStrip(text)` (Python `str.strip()`), `export function codePointLength(text)`
    (`[...text].length`)
  - `export function parseHash(encoded)` → `{n, r, p, salt, key}` or `null` (spec 4.4 parse
    rules = `passwords.py:50-68`; integers parsed as Python `int()` does for ASCII digits:
    optional Python whitespace, optional sign, single underscores between digits; a non-ASCII
    digit gives `null`, and T21 refuses such a value before publishing, so the page and
    `check_password_hash.py` never disagree; strict base64 as Python's
    `b64decode(validate=True)`: only `A-Z a-z 0-9 + /`, length divisible by 4, `=` padding only
    at the end (at most two); anything else, including whitespace, gives `null`)
  - `export async function verifyPassword(password, encoded)` → boolean (`isWellFormed()` false
    → false; `scryptAsync(utf8(password), salt, {N: n, r, p, dkLen: key.length})`;
    constant-time compare)
  - `export async function credentialsMatch(username, password, encoded)` → boolean (either
    field over 1024 code points → false without scrypt; else the password is always derived,
    then `pyStrip(username) === 'admin'`; the password is never trimmed)
  - `export function lockoutKey(username)` = `pyStrip(username).toLowerCase()`
- Produces (`tools/pages/unit/gate-vectors.json`): `{"v": 1, "vectors": [{"name", "password", "hash", "match"}]}`,
  made once by a snippet that is not committed (throwaway passwords from `secrets`; one
  full-cost `hash_password` vector, the rest with small scrypt parameters via
  `backend.auth.passwords._scrypt`). Required names: `match-basic`, `wrong-password`,
  `match-hash-with-surrounding-spaces`, `match-spaced-multiword-password`,
  `no-match-trailing-space-added`, `match-accented-password`, `match-emoji-password`,
  `match-1024-emoji-code-points`, `lone-surrogate-fails`, `match-int-with-underscore`,
  `malformed-five-parts`, `malformed-seven-parts`, `malformed-algorithm`, `malformed-n-not-int`,
  `malformed-r-not-int`, `malformed-p-not-int`, `malformed-salt-not-base64`,
  `malformed-key-not-base64`, `malformed-salt-missing-padding`, `malformed-key-inner-space`,
  `malformed-salt-urlsafe-chars`, `malformed-n-1`, `malformed-n-3`, `malformed-n-2-pow-18`,
  `malformed-r-0`, `malformed-r-17`, `malformed-p-0`, `malformed-p-5`, `malformed-empty-salt`,
  `malformed-key-15-bytes`, `malformed-key-65-bytes`.

Spec 4.4 ("Check"), 9.1, 10.2 (gate vectors), 10.4 (`gate.js`), 12 item 12.

- [ ] **Step 1: Ask the user** — "May I download the small @noble/hashes 2.5.0 package (a few MB at most) from the npm registry onto this PC? It performs the password check inside the page. It is pinned to exactly this version." Stop until they answer.
  - The size is an upper estimate; nothing is fetched before the answer. Step 2 reports the
    exact size.
  - On no: stop and tell the user the plan cannot go on, because spec 4.4 pins
    `@noble/hashes` 2.5.0 for the check.

- [ ] **Step 2: Pin the package.** In `<worktree>/frontend`:
  `npm install --save-exact --no-audit --no-fund @noble/hashes@2.5.0`.
  Verify, from the same folder:
  `node -e "const p=require('./package.json'), e=require('./package-lock.json').packages['node_modules/@noble/hashes']; console.log(p.dependencies['@noble/hashes'], e.version, e.integrity.startsWith('sha512-'))"`
  prints `2.5.0 2.5.0 true`, and `git -C <worktree> status --short` lists only
  `frontend/package.json` and `frontend/package-lock.json`.
  Tell the user the exact installed size: `du -sh node_modules/@noble/hashes` (same folder).

- [ ] **Step 3: Write the failing tests.**
  - Append to `backend/tests/test_pages_tools.py`:
    `GATE_VECTORS = REPO_ROOT / "tools" / "pages" / "unit" / "gate-vectors.json"`,
    `GATE_JS = REPO_ROOT / "frontend" / "src" / "engine" / "gate.js"` and
    `GATE_VECTOR_NAMES` = the 31 required names above, in that order.
    - `test_gate_vectors_agree_with_passwords_py`: `data["v"] == 1`; for every vector
      `verify_password(v["password"], v["hash"]) is v["match"]` and
      `is_password_hash(v["hash"]) is not v["name"].startswith("malformed-")`.
    - `test_gate_vectors_cover_every_rule`: names are unique; `set(GATE_VECTOR_NAMES) <= names`;
      `v["match"] is v["name"].startswith("match-")` for every vector.
    - `test_gate_whitespace_matches_python`: `re.search(r'^export const PY_WHITESPACE = ("(?:[^"\\]|\\.)*");$', GATE_JS.read_text(encoding="utf-8"), re.M)`
      matches, and `json.loads(m.group(1)) == "".join(chr(c) for c in range(0x110000) if chr(c).isspace())`.
  - Create `tools/pages/unit/gate.test.mjs` (`node:test`, `node:assert/strict`; imports
    `../../../frontend/src/engine/gate.js`; reads `./gate-vectors.json` with `readFileSync(new URL(…, import.meta.url))`;
    `vec(name)` finds a vector; `V = vec('match-accented-password')`):
    - `every vector gives the stated result` — **Review Focus 1**: for each vector
      `assert.equal(await verifyPassword(v.password, v.hash), v.match, v.name)` and
      `assert.equal(parseHash(v.hash) === null, v.name.startsWith('malformed-'), v.name)`.
    - `pyStrip follows Python str.strip`: for every character `c` of `PY_WHITESPACE`,
      `pyStrip(c + 'a' + c) === 'a'`; `pyStrip('\x1c\x1d\x1e\x1f admin \u3000\u2029') === 'admin'`;
      `pyStrip('\ufeffadmin\u200b')` is unchanged; `pyStrip(' a b ') === 'a b'`.
    - `credentialsMatch accepts " admin " and "\x1fadmin" but not "Admin" or "\ufeffadmin"`:
      with `V.password` and `V.hash`, `' admin '` and `'\x1fadmin'` give true; `'Admin'` and
      `'\ufeffadmin'` give false.
    - `1024 code points are checked and 1025 fail`: `E = vec('match-1024-emoji-code-points')`;
      `E.password.length === 2048` and `codePointLength(E.password) === 1024`;
      `credentialsMatch('admin', E.password, E.hash)` is true and with one more `'\u{1F600}'` false;
      username `' '.repeat(1019) + 'admin'` with `V` is true, `' '.repeat(1020) + 'admin'` false.
    - `credentialsMatch never trims the password`: `S = vec('match-spaced-multiword-password')`
      is true as given and false with `S.password.trim()` or `pyStrip(S.password)`;
      `vec('no-match-trailing-space-added')` is false.
    - `lockoutKey normalises like the server`: `' Admin '` → `'admin'`; `'\x1fADMIN\u3000'` →
      `'admin'`; `'\ufeffAdmin'` → `'\ufeffadmin'`; `'Other'` → `'other'`.

- [ ] **Step 4: Run them and check that they fail.**
  `python -m pytest backend/tests/test_pages_tools.py -q -k "gate_vectors or gate_whitespace"` → FAIL (`FileNotFoundError`:
  no `gate-vectors.json`). `node --test tools/pages/unit/gate.test.mjs` → FAIL
  (`ERR_MODULE_NOT_FOUND`: no `gate.js`).

- [ ] **Step 5: Make the vectors.** Write `<scratch>/make_gate_vectors.py` (never committed). It
  inserts the current folder at `sys.path[0]`, imports `hash_password` and `_scrypt`, and writes
  its argument with `Path(arg).write_bytes((json.dumps({"v": 1, "vectors": vs}, indent=2) + "\n").encode("ascii"))`
  (default `ensure_ascii=True`, so accents, emoji and the lone surrogate are `\u` escapes). It
  prints only `31 vectors written`. Run from `<worktree>`:
  `python -I <scratch>/make_gate_vectors.py tools/pages/unit/gate-vectors.json`.
  Notation: `P` = a new `secrets.token_urlsafe(12)` each time; `S` = `secrets.token_bytes(16)`;
  `b64` = `base64.b64encode(x).decode()`;
  `small(pw)` = `"scrypt$1024$8$1$" + b64(S) + "$" + b64(_scrypt(pw, S, 1024, 8, 1, 32))`.

  | Name | `password` | `hash` | `match` |
  |---|---|---|---|
  | `match-basic` | `P` | `hash_password(P)` (the one full-cost vector) | true |
  | `wrong-password` | another `P` | the `match-basic` hash | false |
  | `match-hash-with-surrounding-spaces` | `P` | `"\u3000\t" + small(P) + "\n\x1f"` | true |
  | `match-spaced-multiword-password` | `" " + " ".join(secrets.token_hex(3) for _ in range(5)) + " "` | `small(password)` | true |
  | `no-match-trailing-space-added` | `P + " "` | `small(P)` | false |
  | `match-accented-password` | `"\u00e9\u00e8\u00fc\u00f1-" + P` | `small(password)` | true |
  | `match-emoji-password` | `P + "\U0001F600\U0001F680"` | `small(password)` | true |
  | `match-1024-emoji-code-points` | `"\U0001F600" * 1024` | `small(password)` | true |
  | `lone-surrogate-fails` | `"a\ud800b"` | `small(P)` of another `P` | false |
  | `match-int-with-underscore` | `P` | `small(P)` with `n` written `1_024` | true |

  Every `malformed-*` vector has password `P`, match false, and hash `small(P)` with one part
  changed: five-parts drops `$<key>`; seven-parts appends `"$" + b64(secrets.token_bytes(4))`;
  algorithm `Scrypt`; n-not-int `1024.0`; r-not-int `8x`; p-not-int empty; salt-not-base64 the
  salt's first 4 characters `####`; key-not-base64 the key's first character `*`;
  salt-missing-padding the salt without `=`; key-inner-space a space after the key's 4th
  character; salt-urlsafe-chars the salt's first 2 characters `-_`; `n` 1, 3 and `262144`; `r` 0
  and 17; `p` 0 and 5; empty-salt an empty salt; key-15-bytes and key-65-bytes the key
  `b64(secrets.token_bytes(15))` and `b64(secrets.token_bytes(65))`.

- [ ] **Step 6: Implement `frontend/src/engine/gate.js`** with the Interfaces above.
  - `PY_WHITESPACE`: paste the output of
    `python -I -c "import json; print(json.dumps(''.join(chr(c) for c in range(0x110000) if chr(c).isspace())))"`.
  - `pyStrip` removes leading and trailing characters found in `PY_WHITESPACE` (all are single
    UTF-16 units).
  - `parseHash` follows `passwords.py:50-68` in order: not a string → `null`;
    `pyStrip(encoded).split('$')` must give 6 parts with `parts[0] === 'scrypt'`; `n`, `r`, `p`
    must match `^[ws]*[+-]?[0-9](?:_?[0-9])*[ws]*$`, where `[ws]` is a character class built
    from `PY_WHITESPACE`, and are read as `BigInt` of the digits with the sign (leading zeros
    allowed, as `int()` allows); salt and key must match `^[A-Za-z0-9+/]*={0,2}$` with
    `length % 4 === 0`, then are decoded with `atob`; then the range rules of
    `passwords.py:63-67` (`n` a power of two, `1 < n <= 2**17`; `1 <= r <= 16`; `1 <= p <= 4`;
    salt not empty; key 16–64 bytes).
  - `verifyPassword` and `credentialsMatch`: a non-string argument → false; `utf8` is
    `new TextEncoder().encode`; the compare ORs the XOR of every byte; any thrown error → false.
    No Node-only API: the file runs in the browser.

- [ ] **Step 7: Run the tests and check that they pass.**
  `python -m pytest backend/tests/test_pages_tools.py -q -k "gate_vectors or gate_whitespace"` → 3 passed.
  `node --test tools/pages/unit/gate.test.mjs` → `# fail 0`.
  `node --test "tools/pages/unit/*.test.mjs"` → `# fail 0`.
  `python -m pytest backend/tests -q` → all pass (T01's `test_new_tool_and_test_files_pass_the_guard`
  checks the new files).

- [ ] **Step 8: Commit:** `frontend/package.json frontend/package-lock.json frontend/src/engine/gate.js tools/pages/unit/gate-vectors.json tools/pages/unit/gate.test.mjs backend/tests/test_pages_tools.py`
  — `feat(engine): in-page password check with vectors from passwords.py`.

### Task 14: Engine host: worker lifecycle

**Files:**
- Create: `frontend/src/engine/engineHost.js`, `tools/pages/unit/engine-host.test.mjs`
- Modify: `tools/pages/unit/fakes.mjs` (append; T12 created it)
- Test: `tools/pages/unit/engine-host.test.mjs`

**Interfaces:**
- Consumes: T09 `MSG_UPLOAD_SUPERSEDED`, `MSG_NO_REPORT`, `MSG_PDF_FAILED`, `MSG_SERVER_ERROR`;
  T12 message protocol.
- Produces (`frontend/src/engine/engineHost.js`):
  - `export const ENGINE_START_TIMEOUT_MS = 180000;`
  - `export class EngineStartError extends Error` (`name = 'EngineStartError'`)
  - `export function createEngineHost({workerUrl, engine, WorkerImpl, now, maxUploadMb, onReset = () => {}, log = (line) => console.error(line)})`
    → `host` with getters `state` (`'starting'|'ready'|'failed'|'stopped'`), `epoch`, `dirty`,
    `generation`, `crashed`, `busy`, and methods `ensureStarted(): void` (starts a worker only
    when `state` is `'stopped'` or `'failed'`), `whenReady({signal} = {}): Promise<void>` (spec
    4.3 engine rule: when `state` is `'stopped'` or `'failed'` it calls `ensureStarted()` first,
    then resolves at `'ready'`; rejects `EngineStartError` only when that start fails, and
    `AbortError` on abort; `call` uses it, so every route starts a worker when none runs),
    `call(op, args = {}, {signal, transfer, onPosted} = {}): Promise<Reply>`
    (`Reply = {status, detail?, errorCount?, json?, pdf?, pdfVersion?}`; `load` sets
    `dirty = true` before posting; `onPosted` runs synchronously right after the post), `beginUpload(): number`, `takeCrashed(): boolean`,
    `clearCrashed(): void`, `reset({restart}): void`, `discardNow(): void`.
  - Worker start: the spec 4.2 bootstrap source exactly;
    `new WorkerImpl(bootUrl, {type: 'module', name: 'fmea-engine'})`; listeners via
    `worker.addEventListener('message' | 'error', …)`; blob URL revoked at `loaded`, `failed` or
    `error`; `init` config `{indexURL, lockFileURL: indexURL + 'fmea-lock.json', packageBaseUrl: indexURL, stdLibURL: indexURL + 'python_stdlib.zip', coreURL, assetsURL, packages, maxUploadMb}`;
    `{type: 'csp', directive}` → `log('[fmea-engine] CSP blocked: ' + directive)`; a queued
    restart runs from `setTimeout(start, 0)`.
- Produces (`tools/pages/unit/fakes.mjs`): `class FakeWorker` (static `instances`; fields `url`,
  `options`, `posted` (`{message, transfer}`), `terminated`; `postMessage`, `addEventListener`,
  `terminate`, `emit(data)`, `fail(error)`), `autoEngine(handler)` (a `WorkerImpl` class that
  answers `loaded` → `init` → `ready` and each `call` with `handler(op, args)`),
  `makeClock(start)` → `{now, advance(ms)}`.

Spec 4.2 (bootstrap, `loaded` handshake, Lifecycle tables), section 8,
10.4 (`engineHost.js`).

- [ ] **Step 1: Add the fakes** to `tools/pages/unit/fakes.mjs`:
  - `FakeWorker`: the constructor stores `url` and `options` and pushes the instance to
    `FakeWorker.instances`; `postMessage(message, transfer = [])` pushes `{message, transfer}`;
    `emit(data)` calls every `message` listener with `{data}`; `fail(error)` calls every `error`
    listener with `{error, message: String(error)}`; `terminate()` sets `terminated = true`. A
    terminated fake still delivers `emit`, so tests can prove the host drops late messages.
  - `autoEngine(handler)`: a `FakeWorker` subclass that emits `{type: 'loaded'}` in a microtask
    after construction, answers `init` with `{type: 'ready'}` in a microtask, and answers each
    `call` with `{type: 'reply', id, ...(await handler(op, args))}`. A handler may return a
    promise that the test resolves later.
  - `makeClock(start)` → `{now: () => t, advance(ms) { t += ms; }}`.

- [ ] **Step 2: Write the failing tests** in `tools/pages/unit/engine-host.test.mjs`. Each test
  runs `t.mock.timers.enable({apis: ['setTimeout']})`, empties `FakeWorker.instances` and ends
  with `host.discardNow()`. `flush()` = `new Promise((r) => setImmediate(r))` (not mocked) lets
  fake messages run; `tick(ms)` = `t.mock.timers.tick(ms)`. Host options:
  `workerUrl = 'https://site.invalid/assets/engine.worker-0.js'`, `engine` = `indexURL`
  `'https://site.invalid/engine/py-314.0.8-000000000000/'`, `coreURL` and `assetsURL` under
  `'https://site.invalid/engine/'`, `packages: ['pydantic']`; `maxUploadMb: 20`; `log` collects
  lines; `onReset` counts calls. `URL.createObjectURL` and `URL.revokeObjectURL` are replaced
  with `t.mock.method`, recording the Blob and returning `'blob:test/<n>'`.
  - `bootstrap imports the worker URL and names the worker fmea-engine`: the Blob's `type` is
    `'text/javascript'` and `await blob.text()` equals
    `'import(' + JSON.stringify(workerUrl) + ').catch(() => postMessage({type: "failed"}));'`;
    the worker's `url` is the returned blob URL; `options` deep-equals `{type: 'module', name: 'fmea-engine'}`.
  - `init is posted only after loaded, with the full config`: after `ensureStarted()` nothing
    is posted; after `emit({type: 'loaded'})`, `posted[0].message` deep-equals `{type: 'init', config}`
    with the eight keys of the Interfaces.
  - `the blob URL is revoked at loaded, failed and error`: three hosts; `revokeObjectURL` is
    called once with the boot URL after `loaded`, after `{type: 'failed'}`, after `fail(new Error('x'))`.
  - `no ready within 180 s fails the start; waiting calls get EngineStartError; the next call starts a new worker`:
    `p = host.call('report')`; `tick(179999)` → `state === 'starting'`; `tick(1)` → `p` rejects
    `EngineStartError`, `state === 'failed'`, instance 0 terminated; the next `call` makes
    instance 1.
  - `whenReady on a stopped or failed host starts a new worker and waits for it`: a new host is
    `'stopped'`; `await host.whenReady()` → one instance, `state === 'ready'`, `epoch === 1`;
    after a start that posts `failed`, `whenReady()` makes a second instance.
  - `a failed message or an error event before ready fails the start`: both → `whenReady()`
    rejects `EngineStartError`, worker terminated, `state === 'failed'`.
  - `generation moves on upload start and on reset; a stale reply is dropped`:
    `beginUpload() === g + 1`; after `reset({restart: true})` it is `g + 2`; a held `report`
    call gets 404 from the reset, and the old worker's late reply for it changes nothing.
  - `reset answers: aborted upload AbortError, other upload 409 MSG_UPLOAD_SUPERSEDED, other calls 404 MSG_NO_REPORT`:
    held calls `load` (its signal aborted after posting), `load`, `report`; `reset({restart: true})`
    → `AbortError`, `{status: 409, detail: MSG_UPLOAD_SUPERSEDED}`, `{status: 404, detail: MSG_NO_REPORT}`.
  - `reset clears dirty and crashed, terminates, calls onReset; restart true is starting at once and an early call waits for the new worker`:
    after a `load`, `dirty` is true; `reset({restart: true})` → `dirty` false, old worker
    terminated, `onReset` called once, `state === 'starting'` before any tick; a `report` call
    made now is posted to instance 1 after `tick(0)`; a crash with nothing pending then
    `reset({restart: false})` → `crashed` false, `state === 'stopped'`.
  - `every worker start clears dirty`: `load` → crash → after `tick(0)` and `flush()`,
    `dirty === false` and `epoch === 2`.
  - `a crash with calls pending answers 500 (pdf MSG_PDF_FAILED, others MSG_SERVER_ERROR) and restarts`:
    held `pdf` and `report`; `fail(new Error('x'))` → `{status: 500, detail: MSG_PDF_FAILED}` and
    `{status: 500, detail: MSG_SERVER_ERROR}`; `crashed === false`; a new instance after
    `tick(0)`. The same with `emit({type: 'fatal'})`.
  - `a crash with nothing pending sets crashed; takeCrashed returns true once`: `takeCrashed()`
    true, then false; after another crash, `clearCrashed()` makes `crashed` false.
  - `a reply with restart answers its own call and restarts the worker`: the handler answers
    `load` with `{status: 500, detail: MSG_SERVER_ERROR, restart: true}` → the call resolves
    `{status: 500, detail: MSG_SERVER_ERROR}` (no `restart` key); old worker terminated;
    `crashed === false`; a new instance after `tick(0)`.
  - `discardNow cancels a queued restart, stops a starting worker, answers waiting calls and leaves stopped`
    — **Review Focus 5**: `reset({restart: true}); discardNow()` → no new instance after
    `tick(0)`, `state === 'stopped'`. With a worker still starting, a waiting `report` call and
    a bare `whenReady()`: `discardNow()` terminates it, the call resolves
    `{status: 404, detail: MSG_NO_REPORT}`, `whenReady` rejects `EngineStartError`,
    `tick(180000)` changes nothing, and the next `call` makes a new instance.
  - `onPosted runs once, right after the post, and never for a call answered before it`: a
    `report` call with `onPosted` on a starting host → not called before `ready`; after `ready`
    and `flush()` called once, when the worker's `posted.length` is already 2 (`init`, `call`);
    a second call with `onPosted`, answered by `reset({restart: true})` while it waits → never called.
  - `a csp message is logged as [fmea-engine] CSP blocked: <directive>`:
    `emit({type: 'csp', directive: 'connect-src'})` → `log` got exactly
    `['[fmea-engine] CSP blocked: connect-src']`.

- [ ] **Step 3: Run them and check that they fail.**
  `node --test tools/pages/unit/engine-host.test.mjs` → FAIL (`ERR_MODULE_NOT_FOUND`: no `engineHost.js`).

- [ ] **Step 4: Implement `frontend/src/engine/engineHost.js`.** The rules of spec 4.2, as
  events. A *call record* is `{id, op, signal, generation, resolve, reject}`; `id` counts up from 1.

  | Event | What the host does |
  |---|---|
  | start (internal) | `epoch += 1`, `dirty = false`, `state = 'starting'`; boot Blob and worker as in the Interfaces; `setTimeout(startFailed, ENGINE_START_TIMEOUT_MS)` |
  | `loaded` | revoke the boot URL; post `{type: 'init', config}` |
  | `ready` | clear the timer; `state = 'ready'`; resolve the `whenReady` waiters in order |
  | `failed`; `error` or `fatal` before `ready`; the timer | revoke the boot URL if not yet; `terminate()`; `state = 'failed'`; reject the waiters with `EngineStartError` |
  | `reply` | used only if its record is unanswered and its `generation` is current, else dropped; resolve with the reply's `status` and those of `detail`, `errorCount`, `json`, `pdf`, `pdfVersion` it has; with `restart`, then the crash row |
  | crash: `error` or `fatal` after `ready` | posted records answer `{status: 500, detail}` (`pdf` → `MSG_PDF_FAILED`, else `MSG_SERVER_ERROR`); `reset({restart: true})`; then `crashed = true` if no record was posted (a call answered by a `restart` reply counts as posted) |
  | `csp` | `log('[fmea-engine] CSP blocked: ' + directive)` |
  | `reset({restart})` | `generation += 1`; clear the start timer and a queued restart; `terminate()`; `dirty = false`; `crashed = false`; every unanswered record, posted or still waiting for a start, is answered: `load` with an aborted signal → reject `AbortError`, other `load` → `{status: 409, detail: MSG_UPLOAD_SUPERSEDED}`, others → `{status: 404, detail: MSG_NO_REPORT}`; `onReset()`; `restart` true → `state = 'starting'` and `setTimeout(start, 0)` (bare waiters keep waiting); false → `state = 'stopped'` and bare waiters reject `EngineStartError` |
  | `discardNow()` | `reset({restart: false})` |

  - `call` makes its record, awaits `whenReady({signal})` (a start failure rejects the call with
    `EngineStartError`, an abort with `AbortError`), stops if a reset already answered the
    record; for `load` only, it sets `dirty = true`; then, for every op, it stamps the current
    `generation` and posts `{type: 'call', id, op, args}` with `transfer ?? []`, then calls
    `onPosted?.()`.
  - `busy` is true while a posted record is unanswered. `beginUpload()` does
    `generation += 1` and returns it. `takeCrashed()` returns `crashed` and clears it.
  - `AbortError` is `new DOMException('The operation was aborted.', 'AbortError')`. `now` is
    accepted for the spec 4.2 signature; the rules above do not read it (the timeout is a
    `setTimeout`).
  - Messages and events from a worker other than the current one are ignored.

- [ ] **Step 5: Run the tests and check that they pass.**
  `node --test tools/pages/unit/engine-host.test.mjs` → `# fail 0`;
  `node --test "tools/pages/unit/*.test.mjs"` → `# fail 0`; `python -m pytest backend/tests -q` → all pass.

- [ ] **Step 6: Commit:** `frontend/src/engine/engineHost.js tools/pages/unit/engine-host.test.mjs tools/pages/unit/fakes.mjs`
  — `feat(engine): worker host with generation, epoch and crash handling`.

### Task 15: In-page server, part 1: sign-in, marker, open tabs, idle

**Files:**
- Create: `frontend/src/engine/browserServer.js`, `tools/pages/unit/signin.test.mjs`
- Modify: `tools/pages/unit/fakes.mjs` (append)
- Test: `tools/pages/unit/signin.test.mjs`

**Interfaces:**
- Consumes: T13 `credentialsMatch`, `lockoutKey`; T14 `createEngineHost`, `host` API; T09
  `MSG_NOT_SIGNED_IN`, `MSG_LOGIN_FAILED`, `MSG_LOGIN_RATE_LIMITED`, `MSG_NOT_FOUND`,
  `MSG_BAD_REQUEST_FORMAT`.
- Produces (`frontend/src/engine/browserServer.js`):
  - Constants `IDLE_LIMIT_MS = 3600000`, `ASK_WAIT_MS = 200`, `ACTIVITY_SEND_MS = 60000`,
    `GATE_TIMEOUT_MS = 30000`, `LOGIN_MAX_FAILURES = 5`, `LOGIN_WINDOW_MS = 300000`,
    `ME_PAYLOAD = {user: {name: 'admin'}, auth_mode: 'local', features: {outlook_email: false}}`.
  - `export function createBrowserServer({workerUrl, engine, markerKey, WorkerImpl, maxUploadMb, storage, Channel, now, fetchGate, FileReaderImpl = globalThis.FileReader})`
    → `{engineFetch(path, init = {}): Promise<Response>, engineUpload(file, {onProgress, signal} = {}): Promise<Response>, pdfUrl(): string | null, discardNow(): void, checkIdle(): Promise<void>, close(): void, host}`.
  - `fetchGate({signal}) → Promise<Response>`; fetched at creation, again at sign-in if that
    failed; "cannot be loaded" = rejected, non-200, no answer within 30 s, or a body other than
    `{"v": 1, "hash": <string>}`.
  - Marker in `storage` under `markerKey`: `JSON.stringify({v: 1, at})`; channel
    `new Channel(markerKey)` carrying only `{type: 'ask'}`, `{type: 'at', at}`, `{type: 'out'}`.
  - Routes in this task: `GET /api/auth/me`, `POST /api/auth/login` (a body that is not a JSON
    object, or a `username` or `password` that is present but not a string → 422
    `MSG_BAD_REQUEST_FORMAT`, counted nowhere; a missing field counts as `""`, as the server's
    `LoginRequest` defaults do, `routes_auth.py:31-33`), `POST /api/auth/logout`,
    the signed-in check (401 `MSG_NOT_SIGNED_IN` before body, query or engine) for every other
    `/api/` route; signed-in routes not yet implemented answer 404 `MSG_NOT_FOUND` (T16
    replaces them).
- Produces (`tools/pages/unit/fakes.mjs`): `class FakeStorage` (Storage API on a Map),
  `gateFetch({body, status = 200, fail = false, hang = false})` → a `fetchGate` function.

Spec 4.4 (Lockout, Marker, Sharing, Idle check, route table), 4.3
("Sign-in first"), 9.2, 10.4 (Marker, Open tabs, Idle check, Sign-in and lockout).

- [ ] **Step 1: Add the fakes** to `tools/pages/unit/fakes.mjs`:
  - `FakeStorage`: `getItem` (`null` when absent), `setItem` (stores `String(value)`),
    `removeItem`, `clear`, `key(i)`, `length`.
  - `gateFetch(...)` returns `({signal}) => …`: `fail` → rejects a `TypeError`; `hang` → settles
    only when `signal` aborts (rejects `signal.reason`); otherwise
    `new Response(typeof body === 'string' ? body : JSON.stringify(body), {status})`. The
    returned function counts its calls in `.calls`.

- [ ] **Step 2: Write the failing tests** in `tools/pages/unit/signin.test.mjs`. Setup: a new
  `key = 'test-' + crypto.randomUUID()` per test; `clock = makeClock(1700000000000)`;
  `V` = the `match-accented-password` vector of `gate-vectors.json`; `tab(t, over)` builds a
  server with the T14 test URLs, `markerKey: key`,
  `WorkerImpl: autoEngine(() => ({status: 404, detail: MSG_NO_REPORT}))`, `maxUploadMb: 20`,
  `storage: new FakeStorage()`, `Channel: BroadcastChannel`, `now: clock.now`,
  `fetchGate: gateFetch({body: {v: 1, hash: V.hash}})`, then `over`, and registers
  `t.after(() => s.close())`; `login(s, username = 'admin', password = V.password)` posts
  `JSON.stringify({username, password})`; `listen(t)` opens a raw `BroadcastChannel(key)` that
  collects `data` (closed in `t.after`); `dirty(s)` = `s.host.call('load', {filename: 'SYNTHETIC.xlsx', data: new ArrayBuffer(8)})`;
  `delay(ms)` is a real timer; `FakeWorker.instances` is emptied before each test. Real timers,
  except where stated.
  - `the marker is exactly {"v":1,"at":now} after sign-in`: 200 with JSON deep-equal to
    `ME_PAYLOAD`; `storage.getItem(key) === JSON.stringify({v: 1, at: clock.now()})`.
  - `the marker expires after 60 minutes; getMe answers 401 and removes it`:
    `advance(IDLE_LIMIT_MS)` → getMe 200; `advance(IDLE_LIMIT_MS + 1)` → 401
    `{detail: MSG_NOT_SIGNED_IN}` and `getItem(key) === null`.
  - `getMe and signed-in calls refresh at`: after `advance(600000)`, getMe makes the stored `at`
    equal `clock.now()`; the same with `GET /api/report`.
  - `logout resets the engine, removes the marker and sends out; 204 when valid, 401 otherwise`:
    after `dirty(s)`, logout → 204; marker gone; the raw channel got `{type: 'out'}`;
    `host.dirty === false`, `host.state === 'starting'`; a second logout → 401.
  - `a tab without a marker asks once, waits 200 ms and adopts the newest valid at`: A signed
    in; B (own storage) getMe → exactly one `{type: 'ask'}`, 200 no sooner than `ASK_WAIT_MS`
    after the call, and B's next getMe sends no `ask`. B holding `at = t` keeps it on
    `{type: 'at', at: t - 60000}` and, after `advance(120000)`, adopts `t + 60000`.
  - `with no answer the asking tab answers 401`: one tab without a marker; one `ask`; 401.
  - `a sign-in sends at; other tabs adopt it and keep their engines (D4)`: A signed in and dirty;
    `advance(60000)`; B signs in → raw channel got `{type: 'at', at: clock.now()}`; after
    `delay(20)` A's marker holds that `at`, A's worker is not terminated, `A.host.dirty === true`.
  - `activity sends at most one at a minute per tab`: after sign-in, three getMe 10 s apart send
    no `at`; a getMe 60 s after sign-in sends exactly one.
  - `out removes every other tab's marker and resets its engine without restart; its next call gets 401`:
    A and B signed in, B dirty; A logs out → after `delay(20)`, B's marker is gone,
    `B.host.state === 'stopped'`, B's worker terminated and no new instance; B's
    `GET /api/report` → 401.
  - `other message shapes, a future at and an at older than 60 minutes are ignored`: the raw
    channel posts `{type: 'at', at: now + 1}`, `{type: 'at', at: now - IDLE_LIMIT_MS - 1}`,
    `{type: 'at', at: '5'}`, `{type: 'at', at: now, x: 1}`, `{type: 'out', x: 1}`,
    `{type: 'ask', x: 1}`, `'out'`, `null` → C (no marker) adopts nothing; B (signed in) keeps
    its marker and engine and posts nothing back.
  - `checkIdle with an expired marker and no newer at removes it and resets a dirty engine`: A
    signed in and dirty; `advance(IDLE_LIMIT_MS + 1)`; `await checkIdle()` → marker gone,
    `state === 'stopped'`, no new instance. When the raw channel answers the `ask` with
    `{type: 'at', at: clock.now()}`, the marker stays and the engine is untouched.
    With A signed in but NOT dirty at expiry, `checkIdle()` removes the marker, does not call
    `reset` and leaves the generation unchanged.
  - `checkIdle without a marker sends nothing`: the raw channel got no message.
  - `gate.json that cannot be loaded answers 503 and counts nothing` (fetch error, 404, 30 s,
    wrong shape): `fetchGate: (o) => current(o)`; for `fail`, `status: 404`, `hang` (with
    `t.mock.timers.enable({apis: ['setTimeout']})`; the first load and the sign-in's second load
    each need `tick(GATE_TIMEOUT_MS)`) and the bodies `{v: 2, hash: V.hash}`, `{v: 1, hash: 5}`,
    `{v: 1, hash: V.hash, x: 1}`, `'not json'`: login → 503 with an empty body, and `calls`
    grew (the sign-in fetched again). Then, with the good gate, the right password → 200.
  - `five failures then 429 even with the right password; a success clears the count`: five
    wrong → 401 `MSG_LOGIN_FAILED`; right → 429 `MSG_LOGIN_RATE_LIMITED`;
    `advance(LOGIN_WINDOW_MS)` → right → 200; then 4 wrong, right (200), 5 wrong → all 401.
  - `the count is per normalised username: " Admin " shares admin's count, another name does not`:
    3 wrong as `'admin'`, 2 as `' Admin '`; `'ADMIN'` with the right password → 429; `'other'`
    wrong → 401.
  - `sign-in resets only a dirty engine; getMe starts a stopped or failed worker in the background`:
    with plain `FakeWorker`, getMe answers 401 while `state === 'starting'` (one instance). With
    `autoEngine`: getMe starts instance 0; a sign-in while clean leaves it running; after
    `dirty(s)`, a sign-in terminates it and, after `delay(20)`, instance 1 exists. With a
    `FakeWorker` subclass that emits `{type: 'failed'}` in a microtask, the next getMe makes a
    new instance.
  - `getMe answers ME_PAYLOAD`: signed in → 200, `Content-Type` `application/json`.
  - `a signed-in route without a marker answers 401 before reading the body`:
    `POST /api/report/issues/acceptance` with `init = {method: 'POST', get body() { throw new Error('read'); }}`
    → 401 `MSG_NOT_SIGNED_IN`; no fake worker has a posted `call`.
  - `an expired marker found at a call or at getMe resets a dirty engine with restart true, removes the marker and answers 401`:
    signed in and dirty, `advance(IDLE_LIMIT_MS + 1)` → `GET /api/report` → 401, marker gone,
    `dirty === false`, `state === 'starting'`; the same through getMe.
  - `login body rules: {} is a counted failure answering 401; "x", [] and {"username": 5} answer 422 and count nothing`:
    `'"x"'`, `'[]'`, `'{"username": 5}'`, `'{"password": null}'`, `'not json'` → 422
    `MSG_BAD_REQUEST_FORMAT`; then `'{}'` five times → 401 each, and the sixth → 429.

- [ ] **Step 3: Run them and check that they fail.**
  `node --test tools/pages/unit/signin.test.mjs` → FAIL (`ERR_MODULE_NOT_FOUND`: no `browserServer.js`).

- [ ] **Step 4: Implement part 1 of `frontend/src/engine/browserServer.js`.** Imports from
  `./gate.js`, `./engineHost.js` and `./serverMessages.js` only. At creation:
  `host = createEngineHost({workerUrl, engine, WorkerImpl, now, maxUploadMb})` (T16 adds
  `onReset`), `channel = new Channel(markerKey)` with a `message` listener, `gate = loadGate()`.
  - `loadGate()`: `fetchGate({signal})`, aborted by a `GATE_TIMEOUT_MS` timer that covers the
    answer and its body and is cleared when done; resolves the hash, or `null` when it cannot be
    loaded (the body must be a plain object with exactly the keys `v` (`=== 1`) and `hash` (a string)).
  - Marker: it exists when the key is set; it is well-formed when it parses to exactly
    `{v: 1, at: <finite number>}`; valid = well-formed and `now() - at <= IDLE_LIMIT_MS`. A
    present marker that is not valid counts as expired.
  - Channel: only `{type: 'ask'}`, `{type: 'at', at: <finite number>}` and `{type: 'out'}` with
    exactly those keys are handled. `ask` → if the marker is valid, post `{type: 'at', at}` with
    its own `at`. `at` → ignored when `at > now()` or `now() - at > IDLE_LIMIT_MS`; else written
    when there is no marker or it is newer than the marker's `at`; nothing else changes. `out` →
    if a marker exists: remove it and `host.reset({restart: false})`.
  - `signedIn()`: valid → true. Else post one `{type: 'ask'}`, wait `ASK_WAIT_MS` with
    `setTimeout` (concurrent checks share the wait), and return whether the marker is now valid
    (answers arrive through the `at` rule).
  - `touch()`: write `at = now()`; post `{type: 'at', at}` unless one was sent less than
    `ACTIVITY_SEND_MS` ago (sign-in also sets that time). `refuse()`: `host.dirty` →
    `host.reset({restart: true})`; remove a present marker; 401 `{"detail": MSG_NOT_SIGNED_IN}`.
  - `GET /api/auth/me`: `host.ensureStarted()` first (D10); `signedIn()` → `touch()`, 200
    `ME_PAYLOAD`; else `refuse()`.
  - `POST /api/auth/login`, in this order: the body rules of the Interfaces (422); `await gate`,
    and if `null`, `gate = loadGate()` once more; still `null` → 503 with no body; key
    `lockoutKey(username)`; its failures in the window (one counts while
    `now() - t < LOGIN_WINDOW_MS`, as `_FailureLog._prune` in `auth/service.py`) reach
    `LOGIN_MAX_FAILURES` → 429 `MSG_LOGIN_RATE_LIMITED`, nothing recorded; else record `now()`,
    then `credentialsMatch(username, password, hash)`; false → 401 `MSG_LOGIN_FAILED`; true →
    clear the key's failures, `host.dirty` → `host.reset({restart: true})`, write
    `{v: 1, at: now()}`, post `{type: 'at', at}`, 200 `ME_PAYLOAD`.
  - `POST /api/auth/logout`: note whether the marker is valid (no `ask`);
    `host.reset({restart: true})`; remove the marker; post `{type: 'out'}`; 204 if it was valid,
    else 401 `MSG_NOT_SIGNED_IN`.
  - Any other path: `signedIn()` false → `refuse()` before `init.body`, the query or the engine
    is touched; true → `touch()`, then 404 `{"detail": MSG_NOT_FOUND}` (T16 replaces this line).
  - JSON answers: `new Response(JSON.stringify(obj), {status, headers: {'Content-Type': 'application/json'}})`;
    204 and 503: `new Response(null, {status})`.
  - `checkIdle()`: no marker → return at once (no message); valid → return; else `signedIn()`;
    still not valid → remove the marker and, if `host.dirty`, `host.reset({restart: false})`.
  - `discardNow()` → `host.discardNow()`. `close()` → `channel.close()` and `host.discardNow()`
    (which clears the host's timers). `engineUpload` and `pdfUrl` come in T16.

- [ ] **Step 5: Run the tests and check that they pass.**
  `node --test tools/pages/unit/signin.test.mjs` → `# fail 0`;
  `node --test "tools/pages/unit/*.test.mjs"` → `# fail 0`; `python -m pytest backend/tests -q` → all pass.

- [ ] **Step 6: Commit:** `frontend/src/engine/browserServer.js tools/pages/unit/signin.test.mjs tools/pages/unit/fakes.mjs`
  — `feat(engine): in-page sign-in, shared marker and idle check`.

### Task 16: In-page server, part 2: report routes, upload and PDF cache

**Files:**
- Modify: `frontend/src/engine/browserServer.js`, `tools/pages/unit/fakes.mjs` (append)
- Create: `tools/pages/unit/routes.test.mjs`
- Test: `tools/pages/unit/routes.test.mjs`

**Interfaces:**
- Consumes: T15 `createBrowserServer` and its signed-in check; T14 `host.whenReady`,
  `host.call` (with `onPosted`), `host.beginUpload`, `host.busy`, `host.takeCrashed`, `host.clearCrashed`,
  `host.reset`, `host.epoch`, `host.dirty`, `host.generation`, `onReset`; T09 messages.
- Produces (in `createBrowserServer`): the full spec 4.3 route table —
  `DELETE /api/workbook` (clears `crashed`; `dirty` → `reset({restart: true})` then 204 at once;
  else `whenReady` then 204; a failed start → 503 with no detail), `GET /api/report` (`report`),
  `POST /api/report/issues/acceptance` (`accept`, `{body}`), `GET /api/report/pdf?download=0|1`
  (`pdf`, `{haveVersion}`; 200 → `new Response(blob, {headers: {'Content-Type': 'application/pdf'}})`;
  other `download` → 422 `MSG_BAD_REQUEST_FORMAT`), `POST /api/report/email` (`email`), anything
  else → 404 `{"detail": "Not found."}`. JSON replies
  `new Response(text, {status, headers: {'Content-Type': 'application/json'}})`; 204
  `new Response(null, {status: 204})`. `init.signal` aborted before the reply → `AbortError`.
  PDF cache `{epoch, pdfVersion, blob, url}`: one `Blob` per (`epoch`, `pdfVersion`); one object
  URL created at the first `pdfUrl()`; dropped and revoked in `onReset`. A reply with a new
  (`epoch`, `pdfVersion`) replaces the cache and revokes the previous object URL, so at most one
  object URL exists at a time.
  `engineUpload` steps 1–8 of spec 4.3 (progress `onProgress(loaded / total)` while below 1,
  then `onProgress(1)`; read error → 400 `MSG_INCOMPLETE`; buffer transferred).
- Produces (`tools/pages/unit/fakes.mjs`): `class FakeFileReader` (scripted `progress`, `load`,
  `error`, `abort` events), `fakeFile(bytes, name)`. PDF bytes in `routes.test.mjs` come from
  T12 `fakePdfBytes()`.

Spec 4.3 (`engineFetch` routes, engine rule, dropped differences,
`engineUpload`), section 8, 10.4 (Routes).

- [ ] **Step 1: Add the fakes** to `tools/pages/unit/fakes.mjs`:
  - `fakeFile(bytes, name)` → `{name, size: bytes.length, bytes}`.
  - `FakeFileReader`: static `instances`; `readAsArrayBuffer(file)`; `addEventListener`;
    `abort()` sets `aborted = true` and fires `abort`; drivers `progress(loaded, total)`,
    `load()` (sets `result` to a new `ArrayBuffer` copy of `file.bytes`, fires `load`) and
    `error()`. `FakeFileReader.scripted({progress = [], outcome = 'load'})` returns a subclass
    that, after `readAsArrayBuffer`, fires each `[loaded, total]` and then `outcome` (`'load'`,
    `'error'`, or `'hold'` = nothing, the test drives it) in microtasks.

- [ ] **Step 2: Write the failing tests** in `tools/pages/unit/routes.test.mjs`. Setup: copy the
  `tab`, `login`, `dirty`, `delay`, `clock`, `V` and new-key helpers of `signin.test.mjs`; `tab`
  also passes `FileReaderImpl: FakeFileReader.scripted({progress: [[4, 8]]})` and
  `WorkerImpl: autoEngine(handler)`, where each test sets `handler(op, args)` (default: 404
  `MSG_NO_REPORT`); `upload(s, opts)` = `s.engineUpload(fakeFile(new Uint8Array(8), 'SYNTHETIC.xlsx'), opts)`;
  `URL.createObjectURL`/`revokeObjectURL` are `t.mock.method` spies that record the Blob and
  return `'blob:test/<n>'`; `pdf = fakePdfBytes()`. The T14 engine host also passes its boot
  Blob (type `text/javascript`) through these spies and revokes that URL at `loaded`, so every
  count below looks only at calls whose Blob type is `application/pdf` (the PDF URLs).
  - `unknown routes answer 404 Not found. without a request`: signed out, `POST /api/workbook`,
    `GET /api/health` and `PUT /api/report` → 404 `{detail: MSG_NOT_FOUND}`; a
    `t.mock.method(globalThis, 'fetch')` spy is never called; no `call` is posted.
  - `a download other than 0 or 1 answers 422`: signed in, `?download=true`, `?download=2` and
    no query → 422 `MSG_BAD_REQUEST_FORMAT`; no `pdf` call is posted.
  - `report, accept and email forward to the worker and wrap the reply`: `report` →
    `{status: 200, json: '{"report_id":"r1"}'}` comes back as exactly that text with
    `application/json`; `accept` receives `args.body` equal to the sent body; `email` →
    `{status: 501, detail: MSG_EMAIL_UNAVAILABLE}`; `pdf` → `{status: 409, detail: MSG_EXPORT_BLOCKED, errorCount: 3}`
    gives JSON `{detail: MSG_EXPORT_BLOCKED, error_count: 3}`.
  - `pdf 200 is an application/pdf Blob; the next call sends haveVersion and reuses the Blob`:
    the handler answers `{status: 200, pdf: pdf.slice().buffer, pdfVersion: 1}` and later
    `{status: 200, pdfVersion: 1}`; `Content-Type` is `application/pdf` and both bodies equal
    `pdf`; the posted `haveVersion` values are `null`, then `1`.
  - `two pdf calls of one version share one Blob and one object URL` — **Review Focus 4**: two
    calls sent together (both `haveVersion: null`); the handler answers the second only after the
    test called `pdfUrl()`; `pdfUrl()` is the same URL before and after; `createObjectURL` was
    called exactly once with a Blob whose type is `application/pdf`, and `revokeObjectURL` was
    never called with that PDF URL.
  - `a reset revokes the PDF object URL`: after a 200 and `pdfUrl()`, `dirty(s)` and
    `DELETE /api/workbook` → `revokeObjectURL` got that URL; `pdfUrl() === null`.
  - `a new pdf version replaces the Blob and revokes the old URL`: version 1 then version 2 with
    bytes → the first PDF URL is revoked; `pdfUrl()` returns a new URL, made from a second
    `application/pdf` Blob.
  - `DELETE when dirty resets and answers 204 at once; when clean waits for ready; a failed start answers 503`:
    dirty → 204 while `host.state === 'starting'`; clean with plain `FakeWorker` → still pending
    after `delay(20)`, 204 after `emit({type: 'loaded'})` and `emit({type: 'ready'})`; a worker
    that posts `failed` → 503 with an empty body.
  - `after a crash the next report call answers 500 at once and the one after it 404; DELETE clears crashed`:
    with no call pending, `fail(new Error('x'))` → `GET /api/report` → 500 `MSG_SERVER_ERROR`
    and no new `call` posted; the next → 404 from the worker; after another crash the PDF route
    → 500 `MSG_PDF_FAILED`; after another crash, `DELETE /api/workbook` → 204 and then
    `GET /api/report` → 404 from the worker.
  - `engineUpload rejects AbortError when the signal is already aborted`: no reader is made.
  - `engineUpload answers 401 when not signed in`: 401 `MSG_NOT_SIGNED_IN`; no reader is made.
  - `engineUpload reports progress below 1, then 1`: progress `[[4, 8], [8, 8]]` → `onProgress`
    got `[0.5, 1]`.
  - `engineUpload: a read error answers 400 MSG_INCOMPLETE and posts nothing` — **Review Focus 2**:
    outcome `'error'` → 400 `{detail: MSG_INCOMPLETE}`; `host.dirty === false`; no worker is
    terminated; no `load` is posted.
  - `an abort during the read rejects AbortError without a reset`: outcome `'hold'`; abort →
    `AbortError`; the reader's `aborted === true`; no worker is terminated.
  - `an abort after the hand-over resets and rejects AbortError`: the handler holds `load`; abort
    once it is posted → `AbortError`; that worker is terminated; `host.state === 'starting'`.
  - `a generation moved during the read answers 409 MSG_UPLOAD_SUPERSEDED and sends nothing`:
    outcome `'hold'`; `host.reset({restart: true})` during the read; then `load()` → 409
    `MSG_UPLOAD_SUPERSEDED`; no `load` is posted.
  - `an upload while a call runs resets first`: a held `pdf` call answers 404 `MSG_NO_REPORT`
    when the upload starts; instance 0 is terminated; the `load` goes to instance 1 and its 200
    reply resolves the upload.
  - `the workbook buffer is transferred, not copied`: the posted `load` has
    `args.data === reader.result`, `transfer[0] === args.data` and `args.filename === 'SYNTHETIC.xlsx'`.
  - `a failed engine start during an upload answers 503`: a worker that posts `failed` → 503
    with an empty body.
  - `an aborted init.signal rejects AbortError`: `GET /api/report` with a held reply, then abort →
    `AbortError`; a signal aborted before the call → `AbortError`.

- [ ] **Step 3: Run them and check that they fail.**
  `node --test tools/pages/unit/routes.test.mjs` → FAIL (`engineUpload` is not a function; the
  report routes still answer T15's 404).

- [ ] **Step 4: Implement part 2 in `frontend/src/engine/browserServer.js`.**
  - Pass `onReset` to `createEngineHost`: drop the PDF cache and revoke its URL if one was made.
  - `engineFetch` first matches method and path against the spec 4.3 table. An unmatched
    request → 404 `{"detail": MSG_NOT_FOUND}` with no sign-in check (this replaces T15's
    placeholder line). A matched signed-in route runs T15's check first. If `init.signal`
    aborts before the answer, the promise rejects `AbortError` (the route's work goes on; its
    answer is dropped).
  - `DELETE /api/workbook`: `host.clearCrashed()`; `host.dirty` → `host.reset({restart: true})`,
    204; else `await host.whenReady({signal})`, 204; `EngineStartError` → 503 with no body.
  - Report routes, through one helper: `host.takeCrashed()` → 500 (`pdf` → `MSG_PDF_FAILED`, else
    `MSG_SERVER_ERROR`) with no call; else `await host.call(op, args, {signal})`;
    `EngineStartError` → 503 with no body; a reply with `json` → that text as JSON; otherwise
    `{"detail": detail}` plus `"error_count": errorCount` when present. `accept` and `email` send
    `{body: init.body ?? ''}`.
  - PDF: `download` must be `'0'` or `'1'`, checked before the engine. Send
    `{haveVersion: cache && cache.epoch === host.epoch ? cache.pdfVersion : null}`. On a 200
    whose (`host.epoch`, `pdfVersion`) differs from the cache: revoke the old URL and cache
    `{epoch, pdfVersion, blob: new Blob([reply.pdf], {type: 'application/pdf'}), url: null}`; the
    same pair keeps the cached Blob, even when the reply carries bytes. Answer with the cached Blob.
  - `pdfUrl()`: `cache ? (cache.url ??= URL.createObjectURL(cache.blob)) : null`.
  - `engineUpload`, spec 4.3 steps 1–8: (1) aborted → reject `AbortError`; (2) T15's check →
    401; (3) `host.busy` → `host.reset({restart: true})`; `host.clearCrashed()`;
    `gen = host.beginUpload()`; (4) `new FileReaderImpl()`: `progress` → `onProgress?.(loaded / total)`
    while below 1; `error` → 400 `{"detail": MSG_INCOMPLETE}`; a signal abort → `reader.abort()`
    and reject `AbortError`; (5) `onProgress?.(1)`; (6) `host.generation !== gen` → 409
    `MSG_UPLOAD_SUPERSEDED`; else `let posted = false`, add a signal `abort` listener, removed
    when the call settles, that runs `host.reset({restart: true})` only when `posted && host.dirty`
    (bytes were handed over; the reset answers the posted `load` with `AbortError`; an abort
    before the post sends nothing and resets nothing, spec 4.3 step 6, even when an earlier
    upload left `dirty` set), then
    `host.call('load', {filename: file.name, data: buffer}, {signal, transfer: [buffer], onPosted: () => { posted = true; }})`;
    `EngineStartError` → 503 with no body; `AbortError` → reject; (7–8) wrap the reply as the
    report routes do.

- [ ] **Step 5: Run the tests and check that they pass.**
  `node --test tools/pages/unit/routes.test.mjs` → `# fail 0`;
  `node --test "tools/pages/unit/*.test.mjs"` → `# fail 0` (T15's tests still pass);
  `python -m pytest backend/tests -q` → all pass.

- [ ] **Step 6: Commit:** `frontend/src/engine/browserServer.js tools/pages/unit/routes.test.mjs tools/pages/unit/fakes.mjs`
  — `feat(engine): in-page report routes, upload and PDF cache`.

### Task 17: Wire the browser edition into the app and the Pages build

**Files:**
- Create: `frontend/src/engine/buildInputs.js`, `frontend/vite.pages.config.js`,
  `tools/pages/unit/pages-config.test.mjs`
- Modify: `frontend/src/api/client.js:68-74` (`transport`; the loader goes just above it),
  `:163-176` (`discardWorkbookOnExit`), `:194-239` (`uploadWorkbook`), `:263-269`
  (`previewSource`); `frontend/src/main.jsx:13` (StrategyPie preload after the imports)
- Test: `tools/pages/unit/pages-config.test.mjs`

**Interfaces:**
- Consumes: T15/T16 `createBrowserServer` and the returned object; T11 `engine-paths.json` shape.
- Produces (`frontend/src/engine/buildInputs.js`): exactly the spec 4.2 snippet (`workerUrl`,
  `engine` = `{indexURL, coreURL, assetsURL, packages}`, `markerKey`).
- Produces (`frontend/src/api/client.js`, every new line inside an
  `import.meta.env.MODE === 'pages'` guard or reached only by dynamic import from one):
  `let browserEngine = null;` and `loadBrowserEdition()` (once: dynamic imports of
  `../engine/buildInputs.js` and `../engine/browserServer.js`;
  `createBrowserServer({workerUrl, engine, markerKey, WorkerImpl: Worker, maxUploadMb: MAX_UPLOAD_MB, storage: sessionStorage, Channel: BroadcastChannel, now: Date.now, fetchGate: ({signal}) => fetch(new URL('gate.json', new URL(import.meta.env.BASE_URL, location.href)), {signal})})`;
  then `setInterval(() => browserEngine.checkIdle(), 60000)` and a `visibilitychange` listener
  calling `checkIdle()`); the four branches of the spec 4.3 table. **Review Focus 5:** the
  `discardWorkbookOnExit` branch calls `browserEngine?.discardNow()` synchronously and returns
  before the `keepalive` fetch, so on `pagehide` during an upload the restart queued by the
  abort's reset is cancelled; no Node or e2e test loads `client.js`, so the review checks the
  branch order and that every new line sits inside the MODE guard.
- Produces (`frontend/vite.pages.config.js`): `export const PAGES_BASES = ['/FMEA-Genco/', '/FMEA-Genco/try/'];`
  `export const CSP = "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src blob:; connect-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; frame-src blob:; object-src 'self' blob:; base-uri 'none'; form-action 'none'";`
  `export function loadEnginePaths(file)` (throws when unset, missing or malformed: `py` matches
  `^engine/py-314\.0\.8-[0-9a-f]{12}/$`, `core`/`assets` match their `<12 hex>` patterns,
  `packages` an array of strings); `export function pagesHtml()` (Vite plugin inserting right
  after `<meta charset="UTF-8" />`:
  `<meta http-equiv="Content-Security-Policy" content="<CSP>">`,
  `<meta name="referrer" content="same-origin">`, `<meta name="robots" content="noindex">`);
  default export `defineConfig(({mode}) => …)` that throws unless `mode === 'pages'` and
  `FMEA_PAGES_BASE` is in `PAGES_BASES`; `base`, `plugins: [react(), pagesHtml()]`,
  `define: {__FMEA_ENGINE__: JSON.stringify(paths)}`,
  `build: {outDir: 'dist-pages', emptyOutDir: true, sourcemap: false, assetsInlineLimit: 0}`,
  `worker: {format: 'es'}`.
- Produces (`frontend/src/main.jsx`): `if (import.meta.env.MODE === 'pages') import('./components/StrategyPie.jsx');`

Spec 4.2 ("Vite-only inputs"), 4.3 (build guard, `client.js` table), 4.6
(Config, CSP, StrategyPie, Commands), 9.3, D11, D12. `frontend/vite.config.js` is not touched.

- [ ] **Step 1: Write the failing tests** in `tools/pages/unit/pages-config.test.mjs`. It imports
  `../../../frontend/vite.pages.config.js` (default and named exports). Engine-paths files go in
  `mkdtempSync(join(tmpdir(), 'fmea-pages-'))`; `t.after` restores `FMEA_PAGES_BASE` and
  `FMEA_ENGINE_PATHS` in `process.env`. `valid` = `{py: 'engine/py-314.0.8-000000000000/', core: 'engine/fmea-core-000000000000.json', assets: 'engine/fmea-assets-000000000000.json', packages: [the six names of spec 4.2]}`.
  - `only the two bases are accepted`: with a valid file, for each of `PAGES_BASES`,
    `config({mode: 'pages', command: 'build'})` has that `base`, `build` deep-equal
    `{outDir: 'dist-pages', emptyOutDir: true, sourcemap: false, assetsInlineLimit: 0}`, `worker`
    deep-equal `{format: 'es'}`, `define.__FMEA_ENGINE__ === JSON.stringify(valid)`, and a plugin
    named `fmea-pages-html` in `plugins.flat(Infinity)`. `'/'`, `'/FMEA-Genco'`,
    `'/FMEA-Genco/try'`, `'/other/'` and unset throw `FMEA_PAGES_BASE must be /FMEA-Genco/ or /FMEA-Genco/try/`.
  - `a mode other than pages throws`: `'production'`, `'development'` and `'mock'` throw
    `vite.pages.config.js builds only with --mode pages`, even with a valid base and file.
  - `engine paths: unset, missing and malformed throw; a valid file parses`: `undefined`, `''`, a
    missing file, `'{'`, and `valid` with one change each (`py` `engine/py-314.0.7-000000000000/`,
    `py` without the last `/`, `core` `engine/fmea-core-00000000000g.json`, `assets`
    `engine/fmea-assets-0.json`, `packages` `'pydantic'`, `packages` `[1]`, an extra key) throw
    `FMEA_ENGINE_PATHS must name an engine-paths.json written by build_core_bundle.py`; the valid
    file deep-equals `valid`.
  - `the html plugin inserts CSP, referrer and robots right after meta charset`:
    `pagesHtml().transformIndexHtml(<frontend/index.html text>)` matches
    `/<meta charset="UTF-8" \/>\s*<meta http-equiv="Content-Security-Policy" content="([^"]*)">\s*<meta name="referrer" content="same-origin">\s*<meta name="robots" content="noindex">/`
    with group 1 equal to `CSP`, and each tag occurs once; HTML without that charset tag throws.
  - `the CSP is exactly the spec 4.6 policy`: the lines of the fenced block after the line
    starting `**Content-Security-Policy** (meta)` in
    `docs/superpowers/specs/2026-12-15-browser-edition-design.md`, joined with one space, equal
    `CSP`; `CSP` holds neither `'unsafe-eval'` nor `'unsafe-inline'`.

- [ ] **Step 2: Run them and check that they fail.**
  `node --test tools/pages/unit/pages-config.test.mjs` → FAIL (`ERR_MODULE_NOT_FOUND`: no
  `vite.pages.config.js`).

- [ ] **Step 3: Implement `frontend/vite.pages.config.js`** with the Interfaces and the three
  messages of Step 1 (they are exact). `loadEnginePaths` reads the file with `readFileSync`,
  requires exactly the keys `py`, `core`, `assets`, `packages`, and checks `core` against
  `^engine/fmea-core-[0-9a-f]{12}\.json$` and `assets` against
  `^engine/fmea-assets-[0-9a-f]{12}\.json$`. `pagesHtml()` returns
  `{name: 'fmea-pages-html', transformIndexHtml(html)}`, which throws
  `index.html has no <meta charset="UTF-8" />` when that tag is missing.

- [ ] **Step 4: Add `buildInputs.js` and the StrategyPie preload.** Create
  `frontend/src/engine/buildInputs.js` with exactly the spec 4.2 snippet. Insert in
  `frontend/src/main.jsx` after line 12 the Interfaces line, with the comment
  `// Pages build: load the chart chunk at start, so an open tab never needs it after an update (spec 4.6).`

- [ ] **Step 5: Add the four guarded branches to `frontend/src/api/client.js`** (mapping: the
  spec 4.3 `client.js` table, exactly; nothing else changes). Each branch is
  `if (import.meta.env.MODE === 'pages') { … }`, placed right after the existing mock branch.
  - Above `transport` (after line 66): `let browserEngine = null;`, `let browserEditionLoad = null;`
    and `function loadBrowserEdition()`. Inside the guard: `browserEditionLoad ??=` the two
    dynamic imports (`Promise.all`), then the Interfaces `createBrowserServer` call, the 60 s
    `checkIdle` interval and the `visibilitychange` listener; on rejection it sets
    `browserEditionLoad = null` and rethrows, so "Try again" loads the chunks again. Outside the
    guard it returns `null`.
  - `transport` (after line 72): `return (await loadBrowserEdition()).engineFetch(path, init);`
  - `discardWorkbookOnExit` (after line 165, before the `keepalive` fetch):
    `browserEngine?.discardNow(); return;` (Review Focus 5).
  - `uploadWorkbook` (after line 198): `await (await loadBrowserEdition()).engineUpload(file, {onProgress, signal})`;
    an `AbortError` rejection → throw `new DOMException('Upload cancelled', 'AbortError')` (as
    `xhr.onabort`, line 225); any other rejection → `ApiError(MESSAGES.network, {network: true})`;
    a `Response` → `readJson(response)`, then exactly the `xhr.onload` mapping of lines 209-223.
  - `previewSource` (after line 267): `await request(pdfPath(false)); return browserEngine.pdfUrl();`
    (the export gate runs on every call).

- [ ] **Step 6: Run the unit tests and check that they pass.**
  `node --test tools/pages/unit/pages-config.test.mjs` → `# fail 0`;
  `node --test "tools/pages/unit/*.test.mjs"` → `# fail 0`;
  `grep -lE "api/client|buildInputs" tools/pages/unit/*.mjs` prints nothing (Node never loads them).

- [ ] **Step 7: Pages build smoke test.** In PowerShell (Git Bash would rewrite a value that
  starts with `/` into a Windows path), in `<worktree>/frontend`: write the stub
  `<scratch>/engine-paths.json` = `valid` of Step 1 (it names no real file; nothing is
  downloaded); set `$env:FMEA_PAGES_BASE = '/FMEA-Genco/try/'` and
  `$env:FMEA_ENGINE_PATHS = '<scratch>/engine-paths.json'`; run the local Pages build
  command of the Global Constraints. Expected: exit 0. Then write `<scratch>/check_pages_build.mjs`
  (not committed): given the `dist-pages` folder as its argument, it prints
  `pages build: OK` only when `index.html` holds the CSP meta tag exactly once, every `src="…"`
  and `href="…"` value starts with `/FMEA-Genco/try/`, and exactly one
  `assets/engine.worker-*.js` exists and does not begin with `(function` or `(()=>` (an IIFE
  chunk; the bootstrap needs an ES module). Run
  `node <scratch>/check_pages_build.mjs <worktree>/frontend/dist-pages` → `pages build: OK`.
  `git -C <worktree> status --short` shows no `dist-pages` path (ignored by T01's `.gitignore`).
  If the build needs `'unsafe-eval'` or any looser CSP, stop: the user decides (spec 4.6).

- [ ] **Step 8: Default-build check** (never writes `frontend/dist`). In `<worktree>/frontend`,
  run the default-build check command of the Global Constraints to `<scratch>/dist-check`, then:
  - `grep -rlE "pyodide|fmea-lock|fmea-core|fmea-assets|engine\.worker|gate\.json|fmea-genco\.signin|scrypt|__FMEA_ENGINE__" <scratch>/dist-check`
    prints nothing;
  - `grep -c "Content-Security-Policy" <scratch>/dist-check/index.html` prints `0`;
  - `ls <scratch>/dist-check/assets/*.js` lists exactly two files, `index-*.js` and
    `StrategyPie-*.js` (no browser-edition chunk).

- [ ] **Step 9: Review the `client.js` change** (Review Focus 5).
  `git -C <worktree> diff main -- frontend/src/api/client.js`: every added line is inside an
  `import.meta.env.MODE === 'pages'` block, apart from the two `let` lines and the
  `loadBrowserEdition` declaration lines; the `discardWorkbookOnExit` branch comes after the mock
  line and returns before the `keepalive` fetch; no existing line changed.
  `git -C <worktree> diff --stat main -- frontend/vite.config.js` prints nothing.

- [ ] **Step 10: Commit** (after `python -m pytest backend/tests -q` passes; `frontend/dist` is
  rebuilt first in T19): `frontend/src/engine/buildInputs.js frontend/vite.pages.config.js tools/pages/unit/pages-config.test.mjs frontend/src/api/client.js frontend/src/main.jsx`
  — `feat(frontend): browser-edition transport and Pages build config`.

## Phase 5 — Self-hosted fonts and the committed default build

Delivers the sign-in fonts served from the app itself (D6), `check_default_build.py` and the one rebuild of `frontend/dist`.
Done when `index.html` has no Google Fonts link and `python tools/pages/check_default_build.py` passes on the committed `frontend/dist`.

### Task 18: Self-hosted sign-in fonts (D6)

**Files:**
- Create: `frontend/src/styles/fonts.css`
- Create: `frontend/src/assets/fonts/` — 9 `.woff2` (`barlow-condensed-700-<subset>.woff2` ×3,
  `jetbrains-mono-<subset>.woff2` ×6) and the licences `OFL-BarlowCondensed.txt`, `OFL-JetBrainsMono.txt`
- Modify: `frontend/index.html:11-15` (removed)
- Modify: `frontend/src/main.jsx:12` (`import './styles/fonts.css';` before `import './styles/login-blueprint.css';`)
- Modify: `frontend/src/styles/login-blueprint.css:8` (comment only)
- Test: `backend/tests/test_pages_tools.py`

**Interfaces:**
- Produces `fonts.css` = Google's 27 `@font-face` blocks in Google's order, with its
  `/* <subset> */` comments, `src: url('../assets/fonts/<file>') format('woff2');`, same families,
  weights, `unicode-range` and `font-display: swap`. Source: the CSS of the link at
  `frontend/index.html:15`, fetched with a current desktop Chrome `User-Agent` so Google answers
  woff2 blocks; licences from the google/fonts repository (`ofl/barlowcondensed/OFL.txt`,
  `ofl/jetbrainsmono/OFL.txt`). Downloads go to `<scratch>` first.

- [ ] **Step 1: Write the failing tests.** Append to `backend/tests/test_pages_tools.py` (T01's
  `REPO_ROOT`). Constants `FONTS_CSS = REPO_ROOT / "frontend/src/styles/fonts.css"` and
  `FONTS_DIR = REPO_ROOT / "frontend/src/assets/fonts"`; read files inside each test, never at
  import time; `blocks = re.findall(r"@font-face\s*\{([^}]*)\}", css)`.
  - `test_fonts_css_has_googles_27_blocks`:
    ```python
    assert len(blocks) == 27
    pairs = Counter((re.search(r"font-family:\s*'([^']+)'", b)[1],
                     re.search(r"font-weight:\s*(\d+)", b)[1]) for b in blocks)
    assert pairs == {("Barlow Condensed", "700"): 3,
                     **{("JetBrains Mono", w): 6 for w in ("400", "500", "600", "700")}}
    assert all("font-display: swap;" in b and "unicode-range:" in b for b in blocks)
    ```
  - `test_font_files_are_local_and_complete`: the 27 `re.findall(r"url\('([^']+)'\)", css)` each
    start `../assets/fonts/` and resolve to an existing file directly in `FONTS_DIR`; their names
    equal the names of `FONTS_DIR.glob("*.woff2")`: 9 files, 3 starting `barlow-condensed-700-`,
    6 starting `jetbrains-mono-`, each beginning `b"wOF2"`. The other files are exactly
    `OFL-BarlowCondensed.txt` and `OFL-JetBrainsMono.txt`, each containing `"SIL OPEN FONT LICENSE"`.
  - `test_index_html_has_no_google_fonts`: `frontend/index.html` holds none of
    `"fonts.googleapis.com"`, `"fonts.gstatic.com"`, `"preconnect"`.
  - `test_main_imports_fonts_before_login_css`: in `main.jsx` `splitlines()`,
    `lines.index("import './styles/fonts.css';") < lines.index("import './styles/login-blueprint.css';")`.

- [ ] **Step 2: Run them and check that they fail.**
  Run: `python -m pytest backend/tests/test_pages_tools.py -q -k "fonts_css or font_files or google_fonts or imports_fonts"`
  Expected: 4 failed (`fonts.css` and the font folder are missing; `index.html` still holds
  `fonts.googleapis.com`; `ValueError` because `main.jsx` has no `fonts.css` import).

- [ ] **Step 3: Download the fonts once (approved with D6; no question needed).** A throwaway
  script, `python -I <scratch>/get_fonts.py <scratch>/fonts` (stdlib `urllib.request`, which uses
  the Windows proxy settings and certificate store):
  - fetch the `href` of `frontend/index.html:15` with
    `User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36`
    into `google.css`; check 27 `@font-face` blocks, each after a `/* <subset> */` comment, each
    `src` a `https://fonts.gstatic.com/…woff2` URL, and exactly 9 distinct URLs (JetBrains Mono's
    4 weights share one file per subset);
  - save each URL as `barlow-condensed-700-<subset>.woff2` or `jetbrains-mono-<subset>.woff2`
    (each starts with `wOF2`), and
    `https://raw.githubusercontent.com/google/fonts/main/ofl/barlowcondensed/OFL.txt` /
    `.../ofl/jetbrainsmono/OFL.txt` as `OFL-BarlowCondensed.txt` / `OFL-JetBrainsMono.txt`.

  If the corporate web proxy blocks a URL, or a count is not 27 or 9, stop and tell the user what
  happened. Never take the files from another source and never adapt the counts.

- [ ] **Step 4: Add the fonts and stop loading Google Fonts.**
  - Copy the 9 `.woff2` and the 2 licences into `frontend/src/assets/fonts/`.
  - Write `frontend/src/styles/fonts.css` (UTF-8, LF): first line
    `/* Sign-in fonts (spec 4.5): Google Fonts' rules, served from ../assets/fonts/ (SIL Open Font License, texts in the same folder). */`,
    then `google.css` unchanged except each `url(https://fonts.gstatic.com/…)` becomes
    `url('../assets/fonts/<file>')` for that block's family and subset.
  - Delete `frontend/index.html:11-15` (the comment, both `preconnect` links, the stylesheet).
  - In `main.jsx`, add `import './styles/fonts.css';` on its own line directly above
    `import './styles/login-blueprint.css';` (T17's StrategyPie line stays).
  - In `login-blueprint.css:8`, `(loaded in index.html, with system fallbacks).` becomes
    `(self-hosted, styles/fonts.css, with system fallbacks).`
  - Do not rebuild `frontend/dist` here (T19 does).

- [ ] **Step 5: Run the tests and check that they pass.** The Step 2 command → 4 passed. Then
  `python -m pytest backend/tests -q` → all pass (T01's
  `test_new_tool_and_test_files_pass_the_guard` now checks the new font files too).

- [ ] **Step 6: Check the default build.** From `frontend/`, the default-build check to
  `<scratch>/dist-check` exits 0; `grep -rlE "fonts\.googleapis|fonts\.gstatic" <scratch>/dist-check`
  prints nothing; `grep -l "woff2" <scratch>/dist-check/assets/*.css` prints the CSS file.

- [ ] **Step 7: Commit:** `frontend/src/styles/fonts.css frontend/src/assets/fonts frontend/index.html frontend/src/main.jsx frontend/src/styles/login-blueprint.css backend/tests/test_pages_tools.py`
  — `feat(frontend): self-host the sign-in fonts (D6)`; body: `The sign-in fonts and their
  @font-face rules, as Google serves them, now ship with the app. index.html no longer loads
  Google Fonts (spec 4.5).` After staging, `git diff --cached --name-only` lists these 16 paths
  and nothing else.

### Task 19: Default-build guard and the rebuilt frontend/dist

**Files:**
- Create: `tools/pages/check_default_build.py`
- Modify: `frontend/dist/` (rebuilt here first; later only under the rebuild rule of Global
  Constraints, "Build commands")
- Test: `backend/tests/test_pages_tools.py`

**Interfaces:**
- Produces (`tools/pages/check_default_build.py`):
  `FORBIDDEN_STRINGS = ("pyodide", "fmea-lock", "fmea-core", "fmea-assets", "engine.worker", "gate.json", "fmea-genco.signin", "scrypt", "__FMEA_ENGINE__")`
  (matched case-insensitively in every file); `check_default_build(dist: Path) -> list[str]`
  (no forbidden string; no `http-equiv="Content-Security-Policy"` in `index.html`; only
  `index.html`, `favicon.svg`, `assets/*.{js,css,png,woff2,svg}`); CLI
  `python tools/pages/check_default_build.py [--dist DIR]` (default `frontend/dist` of the
  repository root).

- [ ] **Step 1: Write the failing tests.** Append to `backend/tests/test_pages_tools.py` (T01's
  `REPO_ROOT`, `load_tool`, `git`). Call `cdb = load_tool("check_default_build.py")` inside each
  test, never at import time, so the file still runs while the tool is missing; for the same
  reason the parametrization uses `DEFAULT_BUILD_STRINGS`, a test-side copy of the 9 strings
  above. Fixture `dist_copy(tmp_path)` returns
  `shutil.copytree(REPO_ROOT / "frontend" / "dist", tmp_path / "dist")`.
  - `test_committed_default_build_passes`:
    ```python
    assert cdb.FORBIDDEN_STRINGS == DEFAULT_BUILD_STRINGS
    assert cdb.check_default_build(REPO_ROOT / "frontend" / "dist") == []
    run = subprocess.run([sys.executable, "-I", str(REPO_ROOT / "tools/pages/check_default_build.py")],
                         cwd=REPO_ROOT, capture_output=True, text=True)
    assert run.returncode == 0 and run.stdout.splitlines()[-1] == "Default build: OK"
    assert cdb.main(["--dist", str(tmp_path / "missing")]) == 2
    ```
  - `test_a_planted_string_fails` (parametrized over `DEFAULT_BUILD_STRINGS`): append
    `"\n// " + s.upper() + "\n"` to `js = sorted((dist_copy / "assets").glob("*.js"))[0]`; result
    `[f"assets/{js.name}: holds browser-edition code ({s})"]`.
  - `test_a_csp_meta_fails`: insert `<meta http-equiv="Content-Security-Policy" content="default-src 'self'">`
    right after `<head>` in the copy's `index.html`; result
    `["index.html: has a Content-Security-Policy meta tag"]`; `cdb.main(["--dist", str(dist_copy)]) == 1`
    and the last `capsys` line is `Default build: 1 problem(s). The default build must not hold browser-edition code.`
  - `test_an_unlisted_file_fails` (parametrized `assets/a.map`, `robots.txt`): write `b"SYNTHETIC"`
    there; result `[f"{rel}: not allowed in the default build"]`.
  - `test_default_vite_config_is_unchanged`: `git(REPO_ROOT, "rev-parse", "fcebf11:frontend/vite.config.js").stdout`
    equals the same for `HEAD:frontend/vite.config.js`, and
    `git(REPO_ROOT, "diff", "--quiet", "fcebf11", "--", "frontend/vite.config.js", check=False).returncode == 0`.

- [ ] **Step 2: Run them and check that they fail.**
  Run: `python -m pytest backend/tests/test_pages_tools.py -q -k "committed_default_build or planted_string or csp_meta_fails or unlisted_file_fails or default_vite_config"`
  Expected: 13 failed (`FileNotFoundError` from `load_tool`), 1 passed
  (`test_default_vite_config_is_unchanged` guards the work of T17 and earlier).

- [ ] **Step 3: Implement `tools/pages/check_default_build.py`** (stdlib only, no sibling import).
  - `FORBIDDEN_STRINGS` as in Interfaces;
    `DIST_FILE = re.compile(r"index\.html|favicon\.svg|assets/[^/]+\.(?:js|css|png|woff2|svg)")`
    with `fullmatch` on the posix relpath (the spec 7.2 `frontend/dist/` rule).
  - `check_default_build(dist: Path) -> list[str]`: every file under `dist`, dotfiles included,
    in sorted relpath order; per file, in this order and wording:
    `"<relpath>: not allowed in the default build"` when `DIST_FILE` does not match;
    `"<relpath>: holds browser-edition code (<s>)"` for each `s` whose `s.lower().encode()` is in
    `data.lower()`; for `index.html` only, `"index.html: has a Content-Security-Policy meta tag"`
    when `re.search(rb"http-equiv\s*=\s*[\"']?content-security-policy", data, re.I)` matches.
  - `main(argv: list[str] | None = None) -> int`, `--dist` default
    `Path(__file__).resolve().parents[2] / "frontend" / "dist"`. Not a folder: print
    `Default build: <dist> is not a folder.`, return 2. Else print each problem on its own line,
    then `Default build: <n> problem(s). The default build must not hold browser-edition code.`
    (return 1) or `Default build: OK` (return 0). Never print file contents.

- [ ] **Step 4: Run the tests and check that they pass.** The Step 2 command → 14 passed (the
  committed `frontend/dist`, not yet rebuilt, passes, as spec 7.1 step 10 says).

- [ ] **Step 5: Rebuild `frontend/dist`** (the first time; spec 4.6 "Default build"). From
  `<worktree>/frontend`, the rebuild command of Global Constraints. Then, from `<worktree>`:
  - `python tools/pages/check_default_build.py` → exit 0, last line `Default build: OK`;
  - `grep -rlE "fonts\.googleapis|fonts\.gstatic" frontend/dist` prints nothing;
    `grep -c "preconnect" frontend/dist/index.html` prints `0` (the React bundle holds the word);
  - `ls frontend/dist/assets/*.woff2 | wc -l` prints `9` (fewer only if Vite inlined a font under
    4096 bytes as a `data:font/woff2` URI in the CSS, its default for this unchanged config);
  - the local run serves the fonts:
    `python -c "import pathlib; from backend.tests.test_api_support import make_client; d = pathlib.Path('frontend/dist'); n = sorted((d / 'assets').glob('*.woff2'))[0].name; r = make_client(frontend_dist=d).get('/assets/' + n); print(r.status_code, r.headers['content-type'])"`
    prints `200 font/woff2`;
  - `git status --short` lists only `frontend/dist/` paths and this task's two files.

- [ ] **Step 6: Run the full suite.** `python -m pytest backend/tests -q` → all pass.

- [ ] **Step 7: Commit:** `tools/pages/check_default_build.py backend/tests/test_pages_tools.py frontend/dist`
  (this also stages the deletion of the old hashed files) — `build(frontend): rebuild
  frontend/dist with self-hosted fonts; default-build guard`; body: `check_default_build.py fails
  when the committed default build holds browser-edition code, a CSP meta tag or an unlisted
  file (spec 7.1 step 10).`

- [ ] **Step 8: Check that the rebuild repeats exactly** (T34's pre-merge check relies on it).
  Run the rebuild command again from `<worktree>/frontend`; then
  `git -C <worktree> status --porcelain frontend/dist` prints nothing. If it prints anything,
  stop and tell the user: the build is not repeatable, so T34's check could never pass.

## Phase 6 — Site assembly and publishing tools

Delivers `assemble_site.py`, `check_password_hash.py` and `publish_gh_pages.py` with 7-day retention.
Done when an assembled site passes `check_data_guard.py site`, a published throwaway `gh-pages` tree passes `check_data_guard.py gh-pages`, and a bad or development hash is refused with the exact messages.

### Task 20: Assemble the site: assemble_site.py

Step 5 runs in PowerShell and starts with `Set-Location "<worktree>"`.

**Files:**
- Create: `tools/pages/assemble_site.py`
- Test: `backend/tests/test_pages_tools.py` (append at the end; created by T01)

**Interfaces:**
- Consumes: T02 `check_site`, `tree_hashes`, `write_hash_list`, `read_hash_list`,
  `load_manifest`, `output_dir`, `engine_folder_name`, `named_hash_ok`, `DEFAULT_MANIFEST`, test
  helper `make_site(tmp_path)`; T01 test helpers `REPO_ROOT`, `load_tool`, `guard`; T10 cache
  layout; T11 `--out` folder (`engine-paths.json`, bundles, `fmea-lock.json`);
  `backend.auth.passwords.hash_password`.
- Produces: CLI `python tools/pages/assemble_site.py --target root|try --cache DIR --core DIR --meta DIR [--gate-test] [--site DIR] [--manifest PATH]`
  (`--site` defaults to `frontend/dist-pages` of the repository root, the only allowed write
  inside the work tree); `assemble(site: Path, target: str, cache: Path, core: Path, meta: Path, gate_test: bool, manifest: dict) -> None`.
  Writes `engine/<py folder>/` (the 14 files from `<cache>/files/`, re-verified, plus
  `<core>/fmea-lock.json`), `engine/fmea-core-*.json`, `engine/fmea-assets-*.json`, `404.html` =
  copy of `index.html` (root only), empty `.nojekyll` (both). With `--gate-test`: password
  `secrets.token_urlsafe(18)`, `gate.json` = `{"v": 1, "hash": hash_password(pw)}`,
  `<meta>/gate-test-password.txt` (the password, no newline), `::add-mask::<pw>` printed only
  when `GITHUB_ACTIONS == "true"`. Always writes `<meta>/site-files.sha256`. Exit 1 when
  `index.html` (the Vite output) is missing.
- Also produces: `class AssembleError(Exception)`; exact texts
  `Not assembled: index.html is missing. Run the Pages build first.`,
  `Not assembled: engine-paths.json does not match the core folder.`,
  `Not assembled: <name> in the engine cache does not match engine-manifest.json.`; success line
  `Site assembled (<target>): <n> files`. Test helpers reused by T21 and T22:
  - `clean_env(**extra: str) -> dict[str, str]`: `os.environ` without `GITHUB_ACTIONS`,
    `GITHUB_STEP_SUMMARY` and `FMEA_PAGES_PASSWORD_HASH`, plus `extra`.
  - `run_tool(relpath: str, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]`:
    `[sys.executable, str(REPO_ROOT / "tools" / "pages" / relpath), *args]`, `capture_output=True`,
    `text=True`, `encoding="utf-8"`, `env=env or clean_env()`, `cwd=REPO_ROOT`.
  - `make_assembly_inputs(tmp_path: Path) -> tuple[Path, Path, Path, dict]` → `(vite, cache, core, manifest)`:
    splits `site, manifest = make_site(tmp_path)` into `tmp_path / "asm-vite"` (copies of
    `index.html`, `favicon.svg` when present, and `assets/`), `tmp_path / "asm-cache"`
    (`files/<name>` from the site's `engine/py-*` folder) and `tmp_path / "asm-core"` (that
    folder's `fmea-lock.json`, the site's two `engine/fmea-*.json`, and `engine-paths.json` in the
    T11 shape naming them); also writes `tmp_path / "asm-manifest.json"` for CLI runs.

- [ ] **Step 1: Write the failing tests.** Load the tool inside each test as a local (as T19
  does), never at module level: `asm = load_tool("assemble_site.py")`. A module-level name would
  be rebound by T21 and T22, and a missing tool would break collection of the whole file. `guard`
  is T01's module-level loader. `meta = tmp_path / "asm-meta"`; in-process tests run
  `meta.mkdir()` first (`assemble` writes into an existing folder; the CLI makes it). CI environment rule:
  in-process tests first `monkeypatch.delenv(..., raising=False)` both CI variables; subprocesses
  get `env=clean_env(...)`. In-process runs use `gate_test=True` unless stated. CLI runs use
  `--target try --gate-test --site <vite> --cache <cache> --core <core> --meta <meta> --manifest <asm-manifest.json>`.
  - `test_assemble_root_completes_the_site_and_the_guard_passes`:
    `asm.assemble(vite, "root", cache, core, meta, True, manifest)`; `404.html` bytes equal
    `index.html` bytes; the `engine/py-*` folder holds exactly the 14 manifest names plus
    `fmea-lock.json`; `guard.check_site(vite, manifest, meta / "site-files.sha256") == []`;
    `"::add-mask::" not in capsys.readouterr().out`.
  - `test_assemble_try_writes_no_404`: target `"try"` → no `404.html`; `guard.check_site(vite, manifest) == []`.
  - `test_nojekyll_is_empty_for_both_targets` (parametrized `root`, `try`): `.nojekyll` bytes `b""`.
  - `test_gate_test_password_goes_only_to_meta`: CLI with `env=clean_env()` → exit 0;
    `pw` = `gate-test-password.txt` text: `len(pw) == 24`, no `"\n"`, not in `r.stdout + r.stderr`,
    in no file under `vite`; `gate.json` parses to exactly `{"v": 1, "hash": <str>}` and
    `verify_password(pw, gate["hash"]) is True`.
  - `test_add_mask_only_in_github_actions` (parametrized `in_ci`): True →
    `env=clean_env(GITHUB_ACTIONS="true", GITHUB_STEP_SUMMARY=str(tmp_path / "summary.md"))`,
    `r.stdout.count("::add-mask::") == 1` and that line equals `"::add-mask::" + pw`; False →
    `env=clean_env()`, `"::add-mask::" not in r.stdout` and `pw not in r.stdout + r.stderr`.
  - `test_assemble_refuses_a_missing_vite_build`: delete `vite / "index.html"`; CLI exit 1;
    stdout holds the index message; neither `vite / "engine"` nor `meta / "site-files.sha256"` exists.
  - `test_site_files_list_matches_the_tree`: after a root assembly with the gate test,
    `guard.read_hash_list(meta / "site-files.sha256") == guard.tree_hashes(vite)`; its keys include
    `.nojekyll`, `404.html` and `gate.json`.
  - `test_assemble_refuses_engine_inputs_that_do_not_match` (parametrized):
    one changed byte in `cache/files/python_stdlib.zip` → `asm.AssembleError` with the cache
    message for `python_stdlib.zip`; `engine-paths.json` `py` = `engine/py-314.0.8-000000000000/`
    → the engine-paths message. Both: `vite / "engine"` does not exist.

- [ ] **Step 2: Run them and check that they fail.**
  Run: `python -m pytest backend/tests/test_pages_tools.py -q -k "assemble or nojekyll or gate_test_password or add_mask or site_files_list"`
  Expected: the new tests FAIL (`tools/pages/assemble_site.py` does not exist yet).

- [ ] **Step 3: Implement `tools/pages/assemble_site.py`** (stdlib plus `backend.auth.passwords`;
  the tool-convention `sys.path` inserts, then `import check_data_guard as guard`;
  `REPO_ROOT = Path(__file__).resolve().parents[2]`, `DEFAULT_SITE = REPO_ROOT / "frontend" / "dist-pages"`).
  - `assemble` expects an existing `meta` and never creates it (`main` does, through
    `guard.output_dir`). It runs every check before its first write, so a refusal writes nothing: (1) no
    `site / "index.html"` → index message; (2) `paths` = `<core>/engine-paths.json`: `paths["py"]`
    must equal `"engine/" + guard.engine_folder_name(manifest, <core>/fmea-lock.json bytes) + "/"`,
    and the files named by the last segment of `paths["core"]` and `paths["assets"]` must exist in
    `core` and pass `guard.named_hash_ok` → else the engine-paths message; (3) each
    `manifest["files"]` entry: `cache / "files" / name` exists with sha256 `entry["sha256"]` → else
    the cache message for the first bad name.
  - Then it removes an existing `site / "engine"`, copies the 14 files and `fmea-lock.json` into
    `engine/<folder>/` and the two JSON files into `engine/`; root: `404.html` = copy of
    `index.html`; try: deletes a `404.html` if present; `.nojekyll` = `b""`. With `gate_test`:
    `pw = secrets.token_urlsafe(18)`; when `os.environ.get("GITHUB_ACTIONS") == "true"`,
    `print("::add-mask::" + pw, flush=True)` first; `gate.json` = `json.dumps({"v": 1, "hash": hash_password(pw)})`
    (the same form as T21's `--gate-out`); `gate-test-password.txt` = `pw`, UTF-8, no newline; the
    password is never printed otherwise. Last: `guard.write_hash_list(meta / "site-files.sha256", guard.tree_hashes(site))`.
  - `main(argv: list[str] | None = None) -> int`: argparse (`--target` choices `root`/`try`;
    `--cache`, `--core`, `--meta` required; `--site` default `DEFAULT_SITE`; `--manifest` default
    `guard.DEFAULT_MANIFEST`). Before any input is read: `meta = guard.output_dir(args.meta)`, then
    `site = guard.output_dir(str(args.site))` (the ignored `frontend/dist-pages/` passes; the
    tracked `frontend/dist/` is refused, exit 2). `AssembleError` → print its text, return 1;
    success → print `Site assembled (<target>): <len(guard.tree_hashes(site))> files`, return 0.

- [ ] **Step 4: Run the tests and the suite.** `python -m pytest backend/tests/test_pages_tools.py -q`,
  then `python -m pytest backend/tests -q`. Expected: all PASS, including T01's
  `test_new_tool_and_test_files_pass_the_guard`.

- [ ] **Step 5: Assemble a real `/try/` site on the PC** (T10's `<scratch>/engine-cache`; no
  download). In PowerShell, as T17 Step 7 (Git Bash would rewrite a value that starts with `/`
  into a Windows path). From `<worktree>`: `python tools/pages/build_core_bundle.py --cache "<scratch>/engine-cache" --out "<scratch>/core"`;
  then set `$env:FMEA_PAGES_BASE = '/FMEA-Genco/try/'` and
  `$env:FMEA_ENGINE_PATHS = '<scratch>/core/engine-paths.json'` and run the local Pages build
  command of the Global Constraints from `<worktree>/frontend`; back in `<worktree>`:
  `python tools/pages/assemble_site.py --target try --gate-test --cache "<scratch>/engine-cache" --core "<scratch>/core" --meta "<scratch>/meta"`
  → `Site assembled (try): <n> files`, no password; then
  `python tools/pages/check_data_guard.py site frontend/dist-pages --files "<scratch>/meta/site-files.sha256"`
  → last line `Data guard: OK (site)`. `git status --short` lists only this task's two files.

- [ ] **Step 6: Commit:** `tools/pages/assemble_site.py backend/tests/test_pages_tools.py`
  — `feat(pages): assemble the site from the allowlist`.

### Task 21: Refuse a bad site password hash: check_password_hash.py

**Files:**
- Create: `tools/pages/check_password_hash.py`
- Test: `backend/tests/test_pages_tools.py` (append at the end)

**Interfaces:**
- Consumes: `backend.auth.passwords.is_password_hash`, `verify_password`, `hash_password`
  (tests); `backend.settings.DEFAULT_ADMIN_PASSWORD_HASH`; T02 `output_dir` (parent folder of
  `--gate-out`); T20 test helpers `clean_env`, `run_tool`.
- Produces: `DEV_PASSWORD: str` (the development password documented at `README.md:411`;
  never printed; never written in the plan); `check(value: str | None) -> str | None` (refusal
  message or None), messages exactly:
  - `Not published: FMEA_PAGES_PASSWORD_HASH is not set` (missing, empty or only whitespace)
  - `Not published: FMEA_PAGES_PASSWORD_HASH is not a valid password hash. Copy only the part after ADMIN_PASSWORD_HASH=, starting with scrypt$.`
    (also for a value that `is_password_hash` accepts but that holds a non-ASCII character
    after `strip()`, such as full-width digits: `gate.js` parses ASCII digits only, T13)
  - `Not published: FMEA_PAGES_PASSWORD_HASH is the development hash. Make a new password with tools/hash_password.py.`
  - `Not published: FMEA_PAGES_PASSWORD_HASH matches the development password. Choose a new password.`
  CLI `python tools/pages/check_password_hash.py [--gate-out PATH]` reads env
  `FMEA_PAGES_PASSWORD_HASH`; after passing, `--gate-out` writes
  `json.dumps({"v": 1, "hash": value.strip()})`; exit 0/1; never prints the value. The four
  texts are `MSG_NOT_SET`, `MSG_INVALID`, `MSG_DEV_HASH`, `MSG_DEV_PASSWORD`; success line
  `Password hash: OK`.

- [ ] **Step 1: Write the failing tests.** Load the tool inside each test as a local (as T19
  does), never at module level: `cph = load_tool("check_password_hash.py")`. A module-level name
  would be rebound by T22, and a missing tool would break collection of the whole file; `check`
  below means `cph.check`. Every
  hash is made at test time: `h = hash_password(secrets.token_urlsafe(18))` (a throwaway password).
  Assertions compare with the literal texts in Interfaces, not with the constants. CLI runs use
  `run_tool("check_password_hash.py", ..., env=clean_env(FMEA_PAGES_PASSWORD_HASH=v))` and
  `--gate-out <tmp_path>/site/gate.json`.
  - `test_dev_password_constant_matches_the_default_hash`:
    `verify_password(cph.DEV_PASSWORD, DEFAULT_ADMIN_PASSWORD_HASH) is True`.
  - `test_missing_or_empty_fails` (parametrized `None`, `""`, `"   "`, `"\r\n"`) → the "is not set" text.
  - `test_malformed_fails` (parametrized `"not-a-hash"`, `"scrypt$16384$8$1"`, `h[:-1]`) → the
    "not a valid password hash" text.
  - `test_default_hash_fails`: `DEFAULT_ADMIN_PASSWORD_HASH` and `" " + DEFAULT_ADMIN_PASSWORD_HASH + "\n"`
    → the "development hash" text (this check runs before the development-password check).
  - `test_hash_of_the_dev_password_fails`: `check(hash_password(cph.DEV_PASSWORD))` → the
    "matches the development password" text.
  - `test_random_password_hash_passes`: `check(h) is None`.
  - `test_prefixed_or_quoted_value_is_refused` (**Review Focus 3**): for
    `"ADMIN_PASSWORD_HASH=" + h`, `'"' + h + '"'` and `"'" + h + "'"`: `check(v)` is the "not a
    valid password hash" text; the CLI exits 1 and the `--gate-out` file does not exist.
  - `test_whitespace_around_the_value_is_trimmed` (**Review Focus 3**): `v = "  " + h + "\r\n"`;
    `check(v) is None`; the CLI exits 0 and the `--gate-out` file text equals
    `json.dumps({"v": 1, "hash": h})`.
  - `test_non_ascii_value_is_refused`: `parts = h.split("$")`; `parts[1]` rewritten digit by digit
    as `chr(0xFF10 + int(d))`; `v = "$".join(parts)`; `is_password_hash(v) is True`; `check(v)` is
    the "not a valid password hash" text.
  - `test_the_value_is_never_printed`: CLI for `h` (exit 0, stdout exactly `Password hash: OK\n`),
    `"ADMIN_PASSWORD_HASH=" + h` (exit 1) and `DEFAULT_ADMIN_PASSWORD_HASH` (exit 1); for each,
    the salt and key parts (`split("$")[4:]`) of the value appear nowhere in `r.stdout + r.stderr`.

- [ ] **Step 2: Run them and check that they fail.**
  Run: `python -m pytest backend/tests/test_pages_tools.py -q -k "dev_password or empty_fails or malformed_fails or default_hash or random_password or prefixed or whitespace_around or non_ascii or never_printed"`
  Expected: the new tests FAIL (`tools/pages/check_password_hash.py` does not exist yet).

- [ ] **Step 3: Implement `tools/pages/check_password_hash.py`** (stdlib plus `backend.auth.passwords`
  and `backend.settings`, both stdlib-only, so the `publish` job needs no `pip install`; the
  tool-convention `sys.path` inserts, then `import check_data_guard as guard`).
  - `DEV_PASSWORD`: copy the value from `README.md:411`. Write it only in this file.
  - `check(value)`: `None` or `value.strip() == ""` → `MSG_NOT_SET`. Else `v = value.strip()`, then
    in this order: `not is_password_hash(v) or not v.isascii()` → `MSG_INVALID`;
    `v == DEFAULT_ADMIN_PASSWORD_HASH` → `MSG_DEV_HASH`; `verify_password(DEV_PASSWORD, v)` →
    `MSG_DEV_PASSWORD`; else `None`.
  - `main(argv: list[str] | None = None) -> int`: argparse `--gate-out PATH`. With `--gate-out`,
    first `guard.output_dir(str(Path(args.gate_out).parent))`. Read
    `os.environ.get("FMEA_PAGES_PASSWORD_HASH")`; a refusal → print the message, return 1. Pass →
    with `--gate-out`, write `json.dumps({"v": 1, "hash": value.strip()})` as UTF-8 bytes (no
    newline); print `Password hash: OK`; return 0. Nothing else is printed.

- [ ] **Step 4: Run the tests and the suite.** `python -m pytest backend/tests/test_pages_tools.py -q`,
  then `python -m pytest backend/tests -q`. Expected: all PASS.

- [ ] **Step 5: Commit:** `tools/pages/check_password_hash.py backend/tests/test_pages_tools.py`
  — `feat(pages): refuse a missing, invalid or development password hash`.

### Task 22: Publish to gh-pages with 7-day retention: publish_gh_pages.py

**Files:**
- Create: `tools/pages/publish_gh_pages.py`
- Test: `backend/tests/test_pages_tools.py` (append at the end)

**Interfaces:**
- Consumes: T02 `FIXED_NAMES` (as `guard.FIXED_NAMES`), `site_path_kind`,
  `retained_engine_names`, `RETAINED_ENGINE_NAME`, `tree_hashes`, `check_retention`,
  `check_gh_pages` (tests only, through the guard CLI), test helper `make_site(tmp_path)`; T01
  `forbidden_type`, test helpers `load_tool`, `guard`, `make_repo`, `git`; T20 test helper `run_tool`.
- Produces: `publish(site: Path, pages: Path, target: str, keep_days: int = 7, today: date | None = None) -> None`;
  `purge(pages: Path, target: str, relpath: str) -> None`; CLI
  `python tools/pages/publish_gh_pages.py --site DIR --pages DIR --target root|try --keep-days 7 [--today YYYY-MM-DD]`
  and `python tools/pages/publish_gh_pages.py --pages DIR --target root|try --purge RELPATH`.
  Target folder: `pages/` (root) or `pages/try/`; never touches `pages/.git`; a root publish
  deletes `pages/try/` as a whole; always writes `retention.json`
  (`json.dumps(map, indent=2, sort_keys=True) + "\n"`, `{}` when empty) with the spec 7.4 steps
  1–3 (UTC dates; a file the guard would reject is deleted at once). No `manifest` parameter:
  Step 3 judges old files by their own names, as T02 does.
- Also produces: `class PublishError(Exception)`; exact texts
  `Not published: retention.json in the <target> folder is not valid.`,
  `Not purged: <relpath> is not a published file in the <target> folder.`,
  `Refusing to publish: <pages> is not a separate gh-pages checkout` (exit 2); success lines
  `Published <target>: retention.json lists <k> file(s)` and `Purged <relpath> (<target>)`.

- [ ] **Step 1: Write the failing tests.** Load the tool inside each test as a local (as T19
  does), never at module level: `pub = load_tool("publish_gh_pages.py")`. A missing tool at module
  level would break collection of the whole file. `guard` is T01's module-level loader. Test helpers:
  - `make_two_builds(tmp_path) -> tuple[Path, Path, dict]`: from `site, m = make_site(tmp_path)`,
    `a` = a copy plus `assets/old-0001.js` (`b"// SYNTHETIC old\n"`), `b` = a copy plus
    `assets/new-0002.js` (`b"// SYNTHETIC new\n"`); returns `(a, b, m)`.
  - `make_pages(tmp_path) -> Path`: `make_repo` in a new `tmp_path / "pages"` with the forwarder
    committed: `index.html` and `404.html` = `b"<!-- SYNTHETIC forwarder -->\n"`, empty `.nojekyll`.
  - `retained(pages, sub="try") -> dict`: the parsed `retention.json` of that folder (`""` = root).
  Each publish passes `today=Dn`, where `Dn` means `date(2026, 1, n)`.
  - `test_first_publish_writes_the_site_and_an_empty_retention`: `a` to `try` (D10) → `pages/try`
    without `retention.json` equals `guard.tree_hashes(a)`; `retention.json` is exactly `b"{}\n"`.
  - `test_superseded_files_join_retention_with_date_and_sha256`: `a` (D10), `b` (D12) →
    `retained(pages) == {"assets/old-0001.js": {"superseded": "2026-01-12", "sha256": sha256(b"// SYNTHETIC old\n").hexdigest()}}`;
    the file still exists; `guard.check_retention(<its bytes>) == []`.
  - `test_files_of_the_new_build_leave_the_map`: `a` (D10), `b` (D12), `a` (D13) → the map holds
    only `assets/new-0002.js` with `"superseded": "2026-01-13"`.
  - `test_entries_older_than_keep_days_are_deleted`: `a` (D1), `b` (D2), `b` (D9) → `old-0001.js`
    kept (7 days is not more than 7); `b` (D10) → the file is gone and the map is `{}`.
  - `test_a_rejected_file_is_deleted_not_kept`: `a`; plant `pages/try/notes.txt` (`b"SYNTHETIC"`)
    and `pages/try/assets/fake.png` (`b"%" + b"PDF-1.4 SYNTHETIC"`); `b` → both deleted, neither in
    the map; `assets/old-0001.js` is in the map.
  - `test_an_older_engine_folder_is_kept_after_a_pin_change` (spec 7.4: an open tab restarts
    workers from its older engine folder): `m2` = `m` with `synthetic_b-1.0-py3-none-any.whl`
    replaced by `synthetic_b-1.1-py3-none-any.whl` (bytes `f"SYNTHETIC engine file {name}\n".encode()`,
    its sha256; sorted by name); `b2` = a copy of `b` whose `engine/py-*` folder is replaced by
    `engine/<guard.engine_folder_name(m2, lock)>/` holding the 14 files of `m2` and the same
    `fmea-lock.json` (`lock` = its bytes in `b`). Publish `a` (D10), then `b2` (D12) → the 7
    files of `a`'s engine folder whose names fullmatch `guard.RETAINED_ENGINE_NAME` (the 4
    Pyodide files, both wheels, `fmea-lock.json`), `synthetic_b-1.0-py3-none-any.whl` included,
    still exist and have `"superseded": "2026-01-12"` in the map; its 8 `synthetic-<n>.txt`
    placeholders (not engine file names) are deleted and not in the map; after
    `git(pages, "add", "-A")` the guard CLI
    `gh-pages <pages> --index --target try --site <b2> --manifest <m2 as JSON file>` exits 0.
  - `test_purge_deletes_at_once`: `a`, `b`; `pub.purge(pages, "try", "assets/old-0001.js")` → the
    file is gone and the map is `{}`; CLI `--pages <pages> --target try --purge assets/missing.js`
    → exit 1, stdout holds `Not purged: assets/missing.js is not a published file in the try folder.`
  - `test_root_publish_deletes_try`: `a` to `try`, then to `root` → no `pages/try`; root
    `index.html` equals `a`'s; root `retention.json` is `b"{}\n"` (fixed names are never retained).
  - `test_try_publish_keeps_the_root_forwarder`: `a` to `try` → the three forwarder files are
    byte-identical; no root `retention.json`; `HEAD` is unchanged; every line of
    `git status --porcelain --untracked-files=all` starts with `?? try/`.
  - `test_published_tree_passes_the_gh_pages_guard`: for `(a, D10)` then `(b, D12)`: publish to
    `try`; `git(pages, "add", "-A")`; `run_tool("check_data_guard.py", "gh-pages", str(pages), "--index", "--target", "try", "--site", str(build), "--manifest", <m as JSON file>)`
    → exit 0, last line `Data guard: OK (gh-pages)`.
  - `test_root_publish_passes_the_gh_pages_guard` (spec 10.2: the root holds a site after
    switch-over): for `(a, D10)` then `(b, D12)`: publish to `root`; `git(pages, "add", "-A")`;
    `run_tool("check_data_guard.py", "gh-pages", str(pages), "--index", "--target", "root", "--site", str(build), "--manifest", <m as JSON file>)`
    → exit 0, last line `Data guard: OK (gh-pages)`. The second run proves that the root-retained
    `assets/old-0001.js`, listed in the root `retention.json`, passes.
  - `test_an_unchanged_build_changes_nothing`: `a` (D10); `git add -A` and commit in `pages`; then
    the CLI `--site <a> --pages <pages> --target try --keep-days 7 --today 2026-01-11` → exit 0,
    stdout `Published try: retention.json lists 0 file(s)`; `git status --porcelain` prints nothing.
  - `test_pages_must_be_a_separate_checkout` (parametrized): a plain folder;
    a subfolder of `pages`; `pages` itself with `monkeypatch.setattr(pub, "REPO_ROOT", pages)` →
    `pub.main(["--site", str(a), "--pages", str(p), "--target", "try"]) == 2`, the output starts
    with `Refusing to publish:` and no `try/` folder was written.

- [ ] **Step 2: Run them and check that they fail.**
  Run: `python -m pytest backend/tests/test_pages_tools.py -q -k "publish or retention or superseded or leave_the_map or keep_days or rejected_file or pin_change or purge or forwarder or unchanged_build or separate_checkout"`
  Expected: the new tests FAIL (`tools/pages/publish_gh_pages.py` does not exist yet).

- [ ] **Step 3: Implement `tools/pages/publish_gh_pages.py`** (stdlib only; it runs in the
  `publish` job, which installs nothing; own-folder `sys.path` insert, then
  `import check_data_guard as guard`; `REPO_ROOT = Path(__file__).resolve().parents[2]`).
  - Folder walk: posix relpath → sha256 of every file under the target folder; it never enters
    `.git` and leaves out `retention.json`. `retention.json` is read with `guard.check_retention`
    (problems → `PublishError`) and always written as UTF-8 **bytes** (no CRLF on Windows).
  - `publish`: `today` defaults to `datetime.now(timezone.utc).date()`.
    Root target: delete `pages/try` first. `old` = the walk minus the map's paths. Then spec 7.4:
    1. copy every file of `site` in (overwriting); drop those paths from the map;
    2. each path of `old` not in the new build:
       `kind = guard.site_path_kind(p, guard.retained_engine_names(p))` (T02's rule for
       retained files, so an older engine folder's Pyodide files, wheels and `fmea-lock.json`
       stay for 7 days even when the new manifest names other wheels, and publish never keeps a
       file the guard refuses); delete it when `kind` is `None` or `"fixed"`, or when `kind`
       is not `"engine"` and `guard.forbidden_type(p, data)` is not `None`; otherwise map it to
       `{"superseded": today.isoformat(), "sha256": <its sha256>}`;
    3. delete each mapped file with `(today - date.fromisoformat(superseded)).days > keep_days`,
       with its entry (an entry whose file is missing is dropped too).
    Remove folders left empty (never `.git`), then write `retention.json`.
  - `purge`: `relpath` must be a relative path without `..`, not under `.git/`, not
    `retention.json`, and an existing file in the target folder → else `PublishError` (purge
    text). Delete it, drop its entry, remove empty folders, rewrite `retention.json`.
  - `main(argv: list[str] | None = None) -> int`: argparse (`--pages`, `--target` required;
    `--site` and `--purge` mutually exclusive, one required; `--keep-days` int default 7;
    `--today` parsed with `date.fromisoformat`). First, before reading anything:
    `git -C <pages> rev-parse --show-toplevel` must succeed and resolve to `pages`, and `pages`
    must not resolve to `REPO_ROOT` → else print the refusing text, return 2. `PublishError` →
    print it, return 1. Success → print the success line, return 0.

- [ ] **Step 4: Run the tests and the suite.** `python -m pytest backend/tests/test_pages_tools.py -q`,
  then `python -m pytest backend/tests -q`. Expected: all PASS.

- [ ] **Step 5: Commit:** `tools/pages/publish_gh_pages.py backend/tests/test_pages_tools.py`
  — `feat(pages): publish to gh-pages with 7-day retention`.

## Phase 7 — Parity and end-to-end tests

Delivers the parity harness (native outputs, the Pyodide run under Node, the comparison) and the Playwright end-to-end tests 1–12 with the local Pages server and the logging proxy.
Done when `compare.py all` prints `Parity: OK` and the e2e tests pass in Chrome and Edge (locally if the Playwright download was approved, otherwise only on GitHub in Phase 8), and every writing tool refuses an unignored output path inside the work tree.

### Task 23: Parity harness, native side: make_large_workbook, native_outputs, compare

**Files:**
- Create: `tools/pages/make_large_workbook.py`
- Create: `tools/pages/parity/native_outputs.py`
- Create: `tools/pages/parity/compare.py`
- Test: `backend/tests/test_pages_tools.py` (append)

**Interfaces:**
- Consumes: `tools/make_synthetic_workbook.py` (`VARIANTS`, `make_clean_workbook`,
  `add_uoir_row`, `analysis_row`, `analysis_tab_name`, `to_bytes`);
  `backend/tests/test_pdf_fixtures.py` (`normal_report`, `stress_report`, `adversarial_report`,
  loaded by path); T07/T08 `BrowserEngine`; T02 `output_dir`.
- Produces:
  - `make_large_workbook.build_large_workbook(tabs: int = 3, rows_per_tab: int = 1500) -> bytes`
    (SYNTHETIC only); CLI `python tools/pages/make_large_workbook.py [--out DIR]` writes
    `large.xlsx`.
  - `native_outputs.py`: `CASES = ("sample", "edge", "clean", "large")`,
    `FIXTURES = ("normal", "stress", "adversarial")`,
    `DISPATCH_STEPS = ("pdf-blocked", "accept-all", "pdf-allowed", "undo-one", "pdf-blocked-again")`;
    CLI `python tools/pages/parity/native_outputs.py [--out DIR] [--only NAMES]` writes
    `<out>/workbooks/<case>.xlsx`, `<out>/native/<case>.json`, `<out>/native/<case>.pdf`,
    `<out>/fixtures/<fixture>.json`, `<out>/native/fixture-<fixture>.pdf`,
    `<out>/native/dispatch-edge.json` = list of
    `{"step", "status", "detail", "error_count", "json"}` (nulls when absent).
    Pinned calls, the same on both sides (T24 uses them in Pyodide): fixtures
    `ReportServices().render_pdf(Report.model_validate_json(text))`, where `text` is the
    fixture's `model_dump_json()` written to `<out>/fixtures/<fixture>.json` and read back;
    cases `BrowserEngine().load_workbook(f"{case}.xlsx", data)` for the JSON (`json` of the
    reply), then `get_pdf(None)` for the PDF (`<case>.pdf` written only when its status is 200;
    the edge case's 409 is covered by `dispatch-edge.json`).
  - `compare.py`: `normalise_report(text: str) -> dict` (without `report_id`, `generated_at`);
    `compare_pdfs(a: bytes, b: bytes) -> list[str]` (spec 10.3 PDF rules with PyMuPDF);
    `compare_dispatch(native: list, pyodide: list) -> list[str]`;
    `HEAP_LIMIT_BYTES = 1024 ** 3`;
    `CI_BUDGETS = {"engine_ready_ms": 20000, "sample.read_ms": 3000, "large.read_ms": 60000, "sample.pdf_ms": 10000, "large.pdf_ms": 300000, "heap_bytes_large": HEAP_LIMIT_BYTES}`
    (spec 10.6 CI column);
    `summary(out: Path) -> str` (Markdown table: measure, recorded value, CI budget from
    `CI_BUDGETS` or `—`; appended to `$GITHUB_STEP_SUMMARY` when set; it never gates); CLI
    `python tools/pages/parity/compare.py all --out DIR` (reports, dispatch, PDFs of cases and
    fixtures, `integrity.json` both true; heap and timings only recorded; prints the `summary`
    table to stdout as well) and
    `python tools/pages/parity/compare.py pdf A B`; exit 0/1; last line `Parity: OK` on success.

Spec 10.3 (Files, Inputs, Fixtures, Comparisons), 10.6 (recorded figures),
7.2 ("Where tools write").

- [ ] **Step 1: Write the failing tests.** Append to `backend/tests/test_pages_tools.py`. Load the
  tools as `mlw = load_tool("make_large_workbook.py")`, `no = load_tool("parity/native_outputs.py")`
  and `cmp = load_tool("parity/compare.py")`; build reports with `backend.api.services.ReportServices`;
  take fixtures from `backend.tests.test_pdf_fixtures`. Write the PDF signature only as
  `b"%" + b"PDF-"` (Global Constraints).
  - `test_large_workbook_has_three_tabs_of_1500_rows`:
    `report = ReportServices().build_report(mlw.build_large_workbook(), "large.xlsx")`;
    `len(report.analyses) == 3`; `all(len(s.analysis.rows) == 1500 for s in report.analyses)`;
    `report.can_export is True` (the large PDF must render; a 409 would leave no heap figure).
  - `test_native_outputs_writes_every_requested_case`: run
    `[sys.executable, str(REPO_ROOT / "tools/pages/parity/native_outputs.py"), "--out", str(tmp_path), "--only", "clean,edge"]`
    (`capture_output=True`, `timeout=600`); exit 0. The written files (posix relpaths of
    `tmp_path.rglob("*")` files) are exactly `workbooks/clean.xlsx`, `workbooks/edge.xlsx`,
    `native/clean.json`, `native/clean.pdf`, `native/edge.json`, `native/dispatch-edge.json`.
    `native/clean.pdf` starts with `b"%" + b"PDF-"`. For `d` = the dispatch list:
    `[e["step"] for e in d] == list(no.DISPATCH_STEPS)`;
    `[e["status"] for e in d] == [409, 200, 200, 200, 409]`; `d[0]["error_count"] == 3`;
    `d[4]["error_count"] == 1`; `d[2]["json"] is None`; every entry has exactly the five keys.
  - `test_compare_pdfs_equal_for_two_renders_of_one_report`: `report = normal_report()`;
    `compare_pdfs(render(report), render(report)) == []`.
  - `test_compare_pdfs_detects_changed_content`: the second render uses
    `report.model_copy(update={"station": "SYNTHETIC Changed Station"})`; the list is not empty.
  - `test_normalise_report_drops_ids`: two builds of `clean_workbook_bytes` give different
    `model_dump_json()` texts but equal `normalise_report(...)`; neither dict has `report_id`
    or `generated_at`.
  - `test_compare_dispatch_detects_a_status_difference`: five hand-made entries (one per
    `DISPATCH_STEPS`, `json` None) compared with a deep copy → `[]`; set the copy's
    `"undo-one"` status to 500 → exactly one line, and it contains `undo-one`.
  - `test_summary_lists_each_figure_next_to_its_ci_budget`: write
    `tmp_path / "pyodide" / "metrics.json"` = `{"engine_ready_ms": 1234, "cases": {"sample":
    {"read_ms": 50, "pdf_ms": 60}, "clean": {"read_ms": 7, "pdf_ms": 8}, "large": {"read_ms": 900,
    "pdf_ms": 1900}}, "heap_bytes_large": 5}`. With `monkeypatch.setenv("GITHUB_ACTIONS", "true")`
    and `GITHUB_STEP_SUMMARY` set to `tmp_path / "summary.md"`: the returned table holds the lines
    `| engine_ready_ms | 1234 | 20000 |`, `| sample.read_ms | 50 | 3000 |`,
    `| sample.pdf_ms | 60 | 10000 |`, `| large.pdf_ms | 1900 | 300000 |`,
    `| clean.read_ms | 7 | — |` and `| heap_bytes_large | 5 | 1073741824 |`, and `summary.md`
    holds the same table. Then with both variables removed (`monkeypatch.delenv(..., raising=False)`)
    a second call returns the same table and `summary.md` is unchanged.

- [ ] **Step 2: Run the tests and see them fail.**
  `python -m pytest backend/tests/test_pages_tools.py -q -k "large_workbook or native_outputs or compare_ or normalise_report or summary_lists"`
  Expected: 7 failed (`load_tool` and the subprocess find no tool files).

- [ ] **Step 3: Write `tools/pages/make_large_workbook.py`** (tool conventions of the Global
  Constraints; `guard.output_dir(args.out)` before anything else). `build_large_workbook` starts
  from `make_clean_workbook()`, keeps the six data rows (row 3 on) of its two analysis tabs, then
  deletes those tabs (`CLEAN_TAB_601`, `CLEAN_TAB_602`) and their UOIR rows
  (`wb["UOIR"].delete_rows(5, 2)`). For `t` in `1..tabs`:
  `add_uoir_row(wb, 900 + t, f"SYNTHETIC Large Case {t}", f"SYNTHETIC Large Equipment {t}")`;
  a sheet `analysis_tab_name(900 + t, f"Large Case {t}")` with `B1` = the title,
  `ANALYSIS_HEADERS` on row 2, and `rows_per_tab` rows from row 3. Row `n` copies kept row
  `n % 6` (strategy, frequency, trade, KKS, new task, flags) with `No.` = `n`, failure mode
  `f"SYNTHETIC failure mode {t}-{n}"` and task `f"SYNTHETIC task {t}-{n}"`. Return
  `to_bytes(wb)`. CLI last line: `Wrote SYNTHETIC large workbook (<n> bytes) to <path>`.

- [ ] **Step 4: Write `tools/pages/parity/native_outputs.py`** (tool conventions; also imports
  the sibling `make_large_workbook`; `out = guard.output_dir(args.out)` before anything else). `--only` is a
  comma list of names from `CASES + FIXTURES` (default: all); an unknown name exits 2 with
  `Unknown case or fixture: <name>`. Workbook bytes: `VARIANTS[case]()` for sample, edge and
  clean, `build_large_workbook()` for large; written to `<out>/workbooks/<case>.xlsx` first, and
  the engine reads those same bytes. A fresh `BrowserEngine()` per case; a load status other
  than 200 exits 1 with `Native load failed: <case> (<status>)`. When `edge` is selected, a fresh
  `BrowserEngine()` loads the edge bytes and runs `DISPATCH_STEPS`. **Acceptance bodies (T24
  uses the same rule):**
  - `accept-all`: `json.dumps({"report_id": r, "ids": ids, "accepted": True})`, where `r` is the
    `report_id` of the load reply's `json` and `ids` every issue id with `acceptable` true and
    `accepted` false, in report order;
  - `undo-one`: `{"report_id": r2, "ids": [first], "accepted": False}`, where `r2` comes from the
    `accept-all` reply's `json` and `first` is the first issue in report order with
    `severity == "error"` and `acceptable` true.

  The three PDF steps call `get_pdf(None)`. Each entry keeps `status`, `detail`, `error_count`
  and `json` of its reply (None when absent; the PDF bytes are not stored). Fixtures: write
  `<fixture>_report().model_dump_json()` to `<out>/fixtures/<fixture>.json`, read it back as
  UTF-8 and render with the pinned call. JSON files are written with `json.dumps(x, indent=2)`.
  Last line: `Native outputs written to <out>`.

- [ ] **Step 5: Write `tools/pages/parity/compare.py`.** Stdlib plus PyMuPDF (`import pymupdf`;
  test-only, `requirements-dev.txt`). It reads only; it writes nothing but the job summary.
  - `normalise_report`: `json.loads`, then drop the two keys.
  - `compare_pdfs` (spec 10.3): open both with `pymupdf.open(stream=..., filetype="pdf")`.
    Lines, in this order: `xref count: <a> != <b>`, `page count: <a> != <b>` (stop after either);
    then for each xref `1..n-1`: `object <i>: dictionary differs` when the `xref_object(i)` texts
    differ after `/Length <n>` → `/Length` and, in the Info object (`xref_get_key(-1, "Info")`),
    the removal of the `/CreationDate` and `/ModDate` values; `object <i>: stream differs` when
    `xref_is_stream(i)` and the decompressed `xref_stream(i)` bytes differ. The trailer, and so
    `/ID`, is not compared.
  - `compare_dispatch`: `dispatch length: <a> != <b>`; per step,
    `dispatch <step>: <field> differs` for `status`, `detail`, `error_count`, and for `json`
    (both None, or equal after `normalise_report`).
  - `all --out DIR`: for each case, `native/<case>.json` vs `pyodide/<case>.json`
    (`report <case>: differs in <top-level keys>`); `<case>.pdf` on both sides or on neither
    (`pdf <case>: only one side`), compared with `compare_pdfs` (lines prefixed `pdf <case>: `);
    each fixture PDF (`pdf fixture-<f>: `); the two `dispatch-edge.json`; `pyodide/integrity.json`
    exactly `{"core_name_mismatch_failed": true}` (anything else, including extra keys, a
    non-object or unparsable text, gives the one line
    `integrity: pyodide/integrity.json must be {"core_name_mismatch_failed": true}`; never a
    traceback; Ruling W1 (2026-12-18)). A missing file is `missing: <relpath>`. Then it prints
    `summary(out)`. Last line `Parity: OK`, or `Parity: <n> problem(s).` with exit 1.
  - `pdf A B`: the `compare_pdfs` lines, then the same last line and exit code.
  - `summary`: header `| Measure | Recorded | CI budget |`, then `|---|---|---|`, then rows
    `engine_ready_ms`; `<case>.read_ms` and `<case>.pdf_ms` for each case of `CASES` present in
    `metrics["cases"]`, in `CASES` order; `heap_bytes_large`. Values and budgets are plain
    integers; no budget → `—`. Append the table plus `\n` to `GITHUB_STEP_SUMMARY` when that
    variable is set and not empty. Never prints file contents.

- [ ] **Step 6: Run the tests and see them pass.** Same command as Step 2. Expected: `7 passed`.

- [ ] **Step 7: Run the whole suite.** `python -m pytest backend/tests -q`. Expected: all pass,
  including T01's `test_new_tool_and_test_files_pass_the_guard` over the three new files.

- [ ] **Step 8: Commit:** the three tools and `backend/tests/test_pages_tools.py` —
  `feat(pages): parity harness native side and comparison`.

### Task 24: Parity harness, Pyodide side: run_parity.mjs

**Files:**
- Create: `tools/pages/parity/run_parity.mjs`
- Test: `backend/tests/test_pages_tools.py` (append)

**Interfaces:**
- Consumes: T12 `loadOptions`, `checkNamedDigest`, `parseBundle`, `installCore`; T20 assembled
  `frontend/dist-pages`; T11 `engine-paths.json`; T23 `<out>` layout, `DISPATCH_STEPS` and the
  pinned calls (fixtures through `pyodide.runPython` after `installCore`:
  `ReportServices().render_pdf(Report.model_validate_json(text))`; cases through the engine
  proxy's `load_workbook(f"{case}.xlsx", data)` and `get_pdf(None)`).
- Produces: CLI
  `node tools/pages/parity/run_parity.mjs --site frontend/dist-pages --engine-paths FILE --out DIR`
  (same `--out` as `native_outputs.py`; refused inside the work tree unless
  `git check-ignore -q` confirms it is ignored; every path given to Pyodide uses forward
  slashes). Writes `<out>/pyodide/<case>.json`, `<out>/pyodide/<case>.pdf`,
  `<out>/pyodide/fixture-<fixture>.pdf`, `<out>/pyodide/dispatch-edge.json`,
  `<out>/pyodide/integrity.json` = `{"core_name_mismatch_failed": true}`
  (a core JSON copy under a wrong name in `<out>/tamper/` must fail `checkNamedDigest`; the
  wheel fingerprint is proven by e2e test 12 in real browsers, Ruling W1 (2026-12-18)),
  `<out>/pyodide/metrics.json` =
  `{"engine_ready_ms": n, "cases": {"<case>": {"read_ms": n, "pdf_ms": n}}, "heap_bytes_large": n}`
  (`HEAP8.length` after the large workbook's read and PDF); per-case timeout 300000 ms.

Uses the engine files T10 downloaded into `<scratch>/engine-cache`. Spec 10.3, 4.2 (start-up under Node, forward slashes), 10.6.

- [ ] **Step 1: Write the failing test.** Append to `backend/tests/test_pages_tools.py`:
  `test_run_parity_refuses_an_unignored_out`: `repo = make_repo(tmp_path)`; run
  `["node", str(REPO_ROOT / "tools/pages/parity/run_parity.mjs"), "--site", "x", "--engine-paths", "y", "--out", str(repo / "out")]`
  with `cwd=repo`, `capture_output=True`, `text=True`, `timeout=60`. Assert `returncode == 2`;
  stderr contains `Refusing to write inside the work tree: ` and `is not ignored by git`;
  `not (repo / "out").exists()`. `x` and `y` do not exist, so a tool that read its inputs first
  would fail differently (spec 7.2: the check comes before any input is read).

- [ ] **Step 2: Run it and see it fail.**
  `python -m pytest backend/tests/test_pages_tools.py -q -k run_parity_refuses`
  Expected: FAIL, `returncode == 1` (Node cannot find the module).

- [ ] **Step 3: Write `tools/pages/parity/run_parity.mjs`** (Node 24, no dependency), in this
  order:
  1. Options with `node:util` `parseArgs`: `--site`, `--engine-paths` and `--out`, all required
     (`--out` has no default: it must be the folder `native_outputs.py` filled). A missing one
     exits 2 with
     `Usage: node tools/pages/parity/run_parity.mjs --site DIR --engine-paths FILE --out DIR`.
  2. The `--out` check, before any other file is read (same rule as T02 `output_dir`):
     `out = path.resolve(args.out)`; take its nearest existing ancestor; if
     `git -C <ancestor> rev-parse --show-toplevel` succeeds (prints `<top>`) and
     `git -C <top> check-ignore -q -- <rel>/` exits non-zero (`<rel>` = `out` relative to
     `<top>`, `/` separators; the trailing `/` as in T02: a folder pattern such as
     `.parity-out/` does not match a missing path without it), write
     `Refusing to write inside the work tree: <out> is not ignored by git` to stderr and exit 2.
  3. `fwd(p) = path.resolve(p).replaceAll('\\', '/')` for every path handed to Pyodide; folder
     paths end with `/`; modules are imported with `pathToFileURL(...).href`. Then import
     `../../../frontend/src/engine/installCore.js` dynamically (after the check).
  4. Start, timed as `engine_ready_ms` (`performance.now()`): `paths` = the `--engine-paths`
     JSON; `indexURL = fwd(site) + '/' + paths.py`; `loadPyodide` from `indexURL + 'pyodide.mjs'`
     with `loadOptions({indexURL, lockFileURL: indexURL + 'fmea-lock.json', packageBaseUrl: indexURL, stdLibURL: indexURL + 'python_stdlib.zip', packages: paths.packages})`;
     read `<site>/<paths.core>` and `<site>/<paths.assets>`; `checkNamedDigest(<file name>, bytes)`
     and `parseBundle(bytes)` for each; `engine = await installCore(pyodide, [core, assets], {maxUploadMb: 20})`.
  5. Cases, in T23 `CASES` order, on the one `engine`: bytes from `<out>/workbooks/<case>.xlsx`;
     `load_workbook` through a Python helper made once with
     `pyodide.runPython('lambda engine, name, data: engine.load_workbook(name, data.to_bytes())')`
     (`read_ms`); each reply PyProxy becomes a plain object with
     `toJs({dict_converter: Object.fromEntries})`, then `destroy()`. A status other than 200
     exits 1 with `Pyodide load failed: <case> (<status>)`. Write `<case>.json` = the reply's
     `json`. `get_pdf(null)` (`pdf_ms`); write `<case>.pdf` only on 200. After the `large` case:
     `heap_bytes_large = pyodide._module.HEAP8.length`. Python cannot be interrupted in-process,
     so the 300 s limit is checked when the calls return: `read_ms + pdf_ms > 300000` exits 1
     with `Case over 300 s: <case>`.
  6. Dispatch: load the edge bytes again, then `DISPATCH_STEPS` with the acceptance bodies of
     T23 Step 4 (same rule, built from each reply's `json`); write `dispatch-edge.json` in the T23
     shape (nulls when absent, no PDF bytes).
  7. Fixtures: for each of T23 `FIXTURES`, read `<out>/fixtures/<f>.json` as text and run the
     pinned call with `pyodide.runPython` (the text passed in through `{globals}`); write
     `fixture-<f>.pdf` from the returned bytes (`toJs()`, then `destroy()`).
  8. Integrity: no wheel-tamper step (Pyodide under Node does not check wheel fingerprints; e2e
     test 12 proves it in browsers, Ruling W1 (2026-12-18)). Copy the core JSON bytes as `<out>/tamper/fmea-core-<x>.json`, where `<x>` is its real
     12 hex with the first character changed (`'0'` → `'1'`, else `'0'`);
     `checkNamedDigest` on that name must throw → `core_name_mismatch_failed: true`
     (`false` when it did not throw); `integrity.json` holds exactly that one key.
  9. Write `metrics.json` (integers, keys as in Interfaces; `cases` holds every case run).
     Print only case names and timings, never file contents. Last line:
     `Pyodide outputs written to <out>/pyodide`; exit 0. `compare.py` gives the verdict.

- [ ] **Step 4: Run the test and see it pass.** Same command as Step 2. Expected: `1 passed`.

- [ ] **Step 5: Ask the user** (only if `<scratch>/engine-cache` from T10 no longer exists) —
  "The engine files I downloaded earlier for the tests are gone from the temporary folder. May I
  download the same pinned files again (the same size as before) into a temporary folder
  outside the project?" Stop until they answer. On yes:
  `python tools/pages/fetch_engine.py --cache <scratch>/engine-cache`. On no: stop and report.

- [ ] **Step 6: Run the whole chain locally.** From `<worktree>`:
  1. `python tools/pages/parity/native_outputs.py --out <scratch>/parity`
  2. `python tools/pages/build_core_bundle.py --cache <scratch>/engine-cache --out <scratch>/core`
  3. From `frontend/`, the local Pages build of the Global Constraints with
     `FMEA_PAGES_BASE=/FMEA-Genco/try/` and `FMEA_ENGINE_PATHS=<scratch>/core/engine-paths.json`.
  4. `python tools/pages/assemble_site.py --target try --gate-test --cache <scratch>/engine-cache --core <scratch>/core --meta <scratch>/meta`
  5. `node tools/pages/parity/run_parity.mjs --site frontend/dist-pages --engine-paths <scratch>/core/engine-paths.json --out <scratch>/parity`
  6. `python tools/pages/parity/compare.py all --out <scratch>/parity`

  Expected: the T23 summary table, then the last line `Parity: OK`; `<scratch>/parity/pyodide/integrity.json`
  holds exactly `{"core_name_mismatch_failed": true}`. A report, dispatch or PDF difference is a real parity bug: find it with
  superpowers:systematic-debugging; never loosen a `compare.py` rule. Keep `<scratch>/core`,
  `<scratch>/meta` and `frontend/dist-pages` for T25.

- [ ] **Step 7: Check what changed.** `git status --short` lists only
  `tools/pages/parity/run_parity.mjs` and `backend/tests/test_pages_tools.py`
  (`frontend/dist-pages/` is ignored). `python -m pytest backend/tests -q` passes.

- [ ] **Step 8: Commit:** `tools/pages/parity/run_parity.mjs backend/tests/test_pages_tools.py`
  — `feat(pages): parity harness Pyodide side`.

### Task 25: End-to-end harness: local Pages server, logging proxy, Playwright setup

**Files:**
- Create: `tools/pages/serve_site.py`, `tools/pages/e2e/logging_proxy.py`
- Create: `tools/pages/e2e/package.json`, `tools/pages/e2e/package-lock.json`
- Create: `tools/pages/e2e/playwright.config.js`, `tools/pages/e2e/background-hosts.json`
- Create: `tools/pages/e2e/tests/fixtures.js`, `tools/pages/e2e/tests/global-setup.js`,
  `tools/pages/e2e/tests/00-positive-control.spec.js`
- Test: `backend/tests/test_pages_tools.py` (append)

**Interfaces:**
- Consumes: T20 assembled site and `gate-test-password.txt`; T23 `native_outputs.py`.
- Produces:
  - `serve_site.make_server(root: Path, base: str, port: int, log: Path, faults: Path | None) -> ThreadingHTTPServer`;
    CLI `python tools/pages/serve_site.py --root DIR --base /FMEA-Genco/try/ --port 8765 --log FILE [--faults FILE]`.
    MIME: `.html` `text/html; charset=utf-8`, `.js`/`.mjs` `text/javascript; charset=utf-8`,
    `.css` `text/css; charset=utf-8`, `.json` `application/json`, `.wasm` `application/wasm`,
    `.zip` `application/zip`, `.whl` `application/octet-stream`, `.png` `image/png`, `.svg`
    `image/svg+xml`, `.woff2` `font/woff2`, `.txt` `text/plain; charset=utf-8`, else
    `application/octet-stream`. `Cache-Control: max-age=600`; no CSP header; only GET/HEAD
    (others 405); outside the base 404; a folder serves its `index.html`; the faults file is
    re-read on every request, a line matches when the path ends with `/` + line → 404 with
    `Cache-Control: no-store`; log one JSON line per request `{"method", "path", "status"}`.
    A line `corrupt <name>` serves that file with 200 and `no-store`, the byte at offset 10 XORed with `0xff` (Ruling W1; Ruling T27-b (2026-12-18): the corrupt fault changes offset 10).
  - `logging_proxy.make_proxy(port: int, log: Path) -> ThreadingHTTPServer`; CLI
    `python tools/pages/e2e/logging_proxy.py --port 8766 --log FILE`; every request (CONNECT
    or absolute URI) answered 403 and logged `{"method", "host"}`.
  - `package.json`: `{"private": true, "type": "module", "devDependencies": {"@playwright/test": "<exact version>"}}`
    (the current release on the day, pinned with `--save-exact`).
  - `playwright.config.js` env: `FMEA_PAGES_BASE` (required, one of the two bases),
    `FMEA_TEST_PASSWORD_FILE` (required), `FMEA_E2E_LOG_DIR` (default a new temp folder),
    `FMEA_E2E_OUTPUT` (default `test-results`), `FMEA_PYTHON` (default `python`). Settings:
    `testDir: 'tests'`, `globalSetup: './tests/global-setup.js'`, `workers: 1`,
    `reporter: 'list'`, `outputDir: FMEA_E2E_OUTPUT`, `use: {headless: false, trace: 'off', screenshot: 'off', video: 'off', acceptDownloads: true, baseURL: 'http://127.0.0.1:8765' + base, proxy: {server: 'http://127.0.0.1:8766', bypass: '127.0.0.1,localhost'}}`;
    projects `chrome` (`channel: 'chrome'`), `msedge` (`channel: 'msedge'`), `firefox`
    (`firefoxUserPrefs: {'network.proxy.allow_hijacking_localhost': false}`, `testIgnore` test 13)
    and `firefox-pdf` (`firefoxUserPrefs: {'network.proxy.allow_hijacking_localhost': false, 'pdfjs.disabled': false}`,
    `testMatch` tests 00 and 13 only; Task 30 ruling, 2026-12-19, spec 10.4); `webServer` starts
    both servers with logs and `faults.txt` in `FMEA_E2E_LOG_DIR`.
  - `tests/fixtures.js` exports `test` (auto fixture: log offsets at start; at the end the three
    checks of spec 10.4), `expect`, `markerKey` (`fmea-genco.signin` or `fmea-genco-try.signin`
    by base), `password()` (reads the file; never logs it), `signIn(page)`,
    `uploadWorkbook(page, caseName)`, `engineWorker(page)` (the worker whose `self.name` is
    `fmea-engine`), `setFaults(lines)`, `expectViolations(pattern)` (test 9 only),
    `SITE_PATH_RE` (allowlisted GET paths under the base).
  - `tests/global-setup.js`: runs `FMEA_PYTHON tools/pages/parity/native_outputs.py --out <FMEA_E2E_LOG_DIR>/native --only sample,edge,large` (large since the Task 30 ruling, 2026-12-19, for test 04).
  - `background-hosts.json`: `[{"host", "browser", "reason"}]`, starts as `[]`; entries only
    from observed runs, each with a reason.
  - `tests/00-positive-control.spec.js`: on `about:blank`, `fetch('http://fmea-leak-check.invalid/')`
    appears in the proxy log.

One approved npm and browser download. Spec 10.4 (Setup), 7.1 step 12,
7.2 ("Where tools write"), 9.5.

- [ ] **Step 1: Ask the user** — "May I download Playwright (its current release, about 10 MB)
  from the npm registry and Playwright's own Firefox build (about 100 MB) onto this PC for the
  browser tests? Your installed Chrome and Edge are used as they are. If not, these tests run
  only on GitHub." Stop until they answer. The sizes are upper estimates; report the exact
  version and sizes after the install.

- [ ] **Step 2: Ask the user** (only after a no in Step 1) — "Then may I fetch only the version
  information for the current Playwright release from the npm registry (a few small files, no
  program), so I can write the lock file that GitHub needs to install it?" Stop until they
  answer. A no to both: stop and report (CI's `npm ci` needs `tools/pages/e2e/package-lock.json`).

- [ ] **Step 3: Write the failing Python tests** (append to `backend/tests/test_pages_tools.py`).
  Add a helper `run_server(server) -> Iterator[int]` (a `contextlib.contextmanager`: starts
  `server.serve_forever` in a daemon thread, yields `server.server_address[1]`, then
  `shutdown()` and `server_close()`). Servers bind `127.0.0.1` with port `0`. Requests use
  `http.client.HTTPConnection`. Base `/FMEA-Genco/try/`.
  - `test_serve_site_mime_types_and_cache_header` (parametrized over `index.html`, `a.js`, `a.mjs`,
    `a.css`, `a.json`, `a.wasm`, `a.zip`, `a.whl`, `a.png`, `a.svg`, `a.woff2`, `a.txt`, `a.bin`
    with their table types; each file holds `b"x"`): 200; `Content-Type` exactly the table value;
    `Cache-Control == "max-age=600"`; no `Content-Security-Policy` header.
  - `test_serve_site_base_path_and_folder_index`: `/FMEA-Genco/try/` and `.../index.html` give the
    same bytes; `/`, `/FMEA-Genco/other.txt`, `.../missing.js`, `.../engine/` (no `index.html`)
    and `/FMEA-Genco/try/../secret.txt` (a file next to the root) give 404; `POST` and `PUT` give
    405; `HEAD` gives 200 and an empty body.
  - `test_serve_site_faults_answer_404_no_store_and_clear`: faults file `pyodide.asm.wasm\n`;
    `GET .../engine/py-x/pyodide.asm.wasm` → 404 with `Cache-Control: no-store`; the file
    rewritten empty → 200 with `max-age=600`; a faults path that does not exist → no faults.
  - `test_serve_site_logs_every_request`: GET, HEAD, POST and a 404 give four lines, in order,
    each `json.loads` to exactly `{"method", "path", "status"}` (the path as requested, query
    included). Also `serve_site.main(["--root", str(site), "--base", "/FMEA-Genco/try/", "--port", "0", "--log", str(site / "log.jsonl")])`
    returns 2 (spec 7.2: logs never go into the served tree; message
    `Refusing to write the log inside the served folder: <path>`).
  - `test_logging_proxy_refuses_and_logs_connect_and_get`: `CONNECT example.invalid:443` and
    `GET http://fmea-leak-check.invalid/` (absolute URI) both give 403; the log holds
    `{"method": "CONNECT", "host": "example.invalid"}` and
    `{"method": "GET", "host": "fmea-leak-check.invalid"}` (host without port).
  - `test_every_writing_tool_refuses_an_unignored_path_in_the_work_tree`, parametrized
    (`out = repo / "out"`, `d = tmp_path / "dummy"`, never created):
    `fetch_engine.py --cache {out}`; `build_core_bundle.py --cache {d} --out {out}`;
    `assemble_site.py --target try --cache {d} --core {d} --meta {out}`;
    `make_large_workbook.py --out {out}`; `parity/native_outputs.py --out {out}`;
    `serve_site.py --root {d} --base /FMEA-Genco/try/ --port 0 --log {out}/log.jsonl`;
    `e2e/logging_proxy.py --port 0 --log {out}/log.jsonl`. Each runs as
    `[sys.executable, str(REPO_ROOT / "tools/pages" / tool), *args]` with `cwd=repo`
    (`repo = make_repo(tmp_path)`), `timeout=60`, and an explicit `env` without
    `GITHUB_ACTIONS` and `GITHUB_STEP_SUMMARY`. Expected: exit 2; stderr holds
    `Refusing to write inside the work tree: ` and `is not ignored by git`; `out` does not exist.
    (`run_parity.mjs` is covered by T24.)

- [ ] **Step 4: Run them and see them fail.**
  `python -m pytest backend/tests/test_pages_tools.py -q -k "serve_site or logging_proxy or every_writing_tool"`
  Expected: the serve_site and proxy tests fail (no files); of the parametrized test, only the
  `serve_site.py` and `logging_proxy.py` cases fail (the other tools exist since T10–T23).

- [ ] **Step 5: Write `tools/pages/serve_site.py`.** Stdlib (`http.server.ThreadingHTTPServer`,
  `BaseHTTPRequestHandler`). `main` runs `guard.output_dir` on the parent folder of `--log`
  first, then refuses a `--log` inside `--root` (exit 2, message above), then binds. A request
  path that resolves outside `root` answers 404. Every response, 404 and 405 included, writes
  its log line before returning; the log file is opened in append mode and flushed per line.
  Blank lines of the faults file are ignored. Never logs request bodies or headers.

- [ ] **Step 6: Write `tools/pages/e2e/logging_proxy.py`.** Same style; one handler answers
  every method (`CONNECT`, `GET`, `HEAD`, `POST`, `PUT`, `DELETE`, `OPTIONS`) with 403 and an
  empty body. `host` = the part before `:` of a CONNECT target, else
  `urllib.parse.urlsplit(path).hostname`. `guard.output_dir` on the parent of `--log` first.

- [ ] **Step 7: Run the tests and see them pass.** Same command as Step 4. Expected:
  `24 passed` (13 MIME cases, 3 more server tests, the proxy test, 7 tool cases).

- [ ] **Step 8: Install Playwright** (from `tools/pages/e2e/`, after writing `package.json` =
  `{"private": true, "type": "module"}`):
  - Step 1 yes: `npm install --save-dev --save-exact @playwright/test@latest`, then
    `npx playwright install firefox` (into Playwright's own browser folder, outside the project).
  - Step 2 yes: `npm install --package-lock-only --save-dev --save-exact @playwright/test@latest`;
    no local e2e run in this task or in T26–T27 (they run in CI, T30).

  Check: `package.json` equals the Interfaces shape, its version has no `^` or `~`, and
  `package-lock.json` exists. `--save-dev` puts it under `devDependencies`, as the shape requires.

- [ ] **Step 9: Write the Playwright files.**
  - `playwright.config.js`: the Interfaces settings, plus `timeout: 600000` per test (an engine
    start may take up to 180 s, spec 4.2). It throws
    `FMEA_PAGES_BASE must be /FMEA-Genco/ or /FMEA-Genco/try/` and
    `FMEA_TEST_PASSWORD_FILE is not set`. When `FMEA_E2E_LOG_DIR` is unset, it creates
    `fs.mkdtempSync(path.join(os.tmpdir(), 'fmea-e2e-'))` and stores it in
    `process.env.FMEA_E2E_LOG_DIR`, so the worker processes, which load the config again, use
    the same folder. Firefox prefs go in `use.launchOptions.firefoxUserPrefs`. `webServer` is
    two entries with `cwd` = the repository root (`fileURLToPath(new URL('../../../', import.meta.url))`)
    and `reuseExistingServer: false`: `"<FMEA_PYTHON>" tools/pages/serve_site.py --root frontend/dist-pages --base <base> --port 8765 --log "<dir>/site-requests.jsonl" --faults "<dir>/faults.txt"`
    with `url: 'http://127.0.0.1:8765' + base`, and
    `"<FMEA_PYTHON>" tools/pages/e2e/logging_proxy.py --port 8766 --log "<dir>/proxy-requests.jsonl"`
    with `port: 8766`.
  - `tests/global-setup.js`: default export; `execFileSync` with `stdio: 'inherit'` and
    `cwd` = the repository root.
  - `tests/fixtures.js`: `markerKey` from `FMEA_PAGES_BASE`. `SITE_PATH_RE` = `^` + escaped base +
    `(|index\.html|404\.html|favicon\.svg|gate\.json|assets/[^/?#]+\.(js|css|png|woff2)|engine/fmea-(core|assets)-[0-9a-f]{12}\.json|engine/py-314\.0\.8-[0-9a-f]{12}/(pyodide\.mjs|pyodide\.asm\.mjs|pyodide\.asm\.wasm|python_stdlib\.zip|fmea-lock\.json|[A-Za-z0-9_.+-]+\.whl))$`.
    `password()` reads `FMEA_TEST_PASSWORD_FILE` as UTF-8, untrimmed. `signIn(page)`: goes to
    `./` when the page is blank, fills **Username** `admin` and **Password** `password()`,
    clicks **Sign in**, waits up to 180000 ms for **Browse files**.
    `uploadWorkbook(page, caseName, {wait = true} = {})`: `setInputFiles` on `input[type=file]`
    with `<FMEA_E2E_LOG_DIR>/native/workbooks/<caseName>.xlsx`; with `wait`, waits up to 180000 ms
    for **Workbook uploaded**. `engineWorker(page)`: polls `page.workers()` up to 180000 ms for
    the one whose `evaluate(() => self.name)` is `fmea-engine`. `setFaults(lines)` writes
    `lines.join('\n')` to `<dir>/faults.txt`. `expectViolations(pattern)` stores a RegExp for
    the current test.
    The auto fixture: before `use`, records the byte sizes of both logs (0 when missing),
    `context.addInitScript` adds a `document` `securitypolicyviolation` listener that calls
    `console.error('[csp] ' + e.effectiveDirective)`, and `context.on('console')` collects every
    text matching `/Content[ -]Security[ -]Policy|\[csp\]|\[fmea-engine\] CSP blocked/i`. After
    `use`, it waits 500 ms, writes an empty faults file, and checks the lines past the offsets:
    (1) every site line has `method === 'GET'` and a path matching `SITE_PATH_RE`; (2) every proxy
    `host` is `fmea-leak-check.invalid` or in `background-hosts.json` for
    `testInfo.project.name` (`firefox` for `firefox-pdf`, Task 30 ruling, 2026-12-19); (3) no
    collected violation, except those matching the `expectViolations` pattern; when that pattern
    was set, at least one violation matches it.
  - `background-hosts.json`: `[]`.
  - `tests/00-positive-control.spec.js`: `positive control: the proxy sees a request from a page without CSP`:
    `page.goto('about:blank')`; `page.evaluate` of the fetch with its rejection caught;
    `expect.poll` (10 s) until the proxy log holds a line with host `fmea-leak-check.invalid`.

- [ ] **Step 10: Run the positive control** (only after a yes in Step 1). Use the site and
  `<scratch>/meta` of T24 Step 6 (if they are gone, repeat its items 2–4, after T24 Step 5 when
  the engine cache is gone too). From
  `tools/pages/e2e/` with `FMEA_PAGES_BASE=/FMEA-Genco/try/` and
  `FMEA_TEST_PASSWORD_FILE=<scratch>/meta/gate-test-password.txt`:
  `npx playwright test tests/00-positive-control.spec.js`. Expected: `3 passed` (chrome, msedge,
  firefox; `4 passed` with `firefox-pdf`, added by the Task 30 ruling, 2026-12-19). If Chrome
  is not installed, run with `--project=msedge --project=firefox --project=firefox-pdf` (firefox-pdf since the Task 30 ruling, 2026-12-19) and report it. If the control
  fails (a company policy can override a browser's proxy setting), stop and report: e2e then
  runs only in CI. A browser's own background host in the proxy log goes into
  `background-hosts.json` with its browser and reason; any other host: stop and report.

- [ ] **Step 11: Prove the end checks can fail** (local runs only). Add
  `await page.evaluate(() => fetch('api/probe', {method: 'POST'}).catch(() => null))` after a
  `page.goto('./')` in a temporary copy of the control; run it: the site-log check fails on the
  `POST`. Delete the copy. `git status --short` shows no trace of it.

- [ ] **Step 12: Run the whole suite.** `python -m pytest backend/tests -q`. Expected: all pass.

- [ ] **Step 13: Commit:** the nine created files of **Files** and `backend/tests/test_pages_tools.py`
  (never `node_modules/` or `test-results/`, both ignored) — `test(e2e): Playwright harness,
  local Pages server and logging proxy`.

### Task 26: End-to-end tests 1–6

**Files:**
- Create: `tools/pages/e2e/tests/01-signin.spec.js`, `tools/pages/e2e/tests/02-full-flow.spec.js`,
  `tools/pages/e2e/tests/03-edge-workbook.spec.js`, `tools/pages/e2e/tests/04-remove-cancel.spec.js`,
  `tools/pages/e2e/tests/05-idle.spec.js`, `tools/pages/e2e/tests/06-signout.spec.js`

**Interfaces:**
- Consumes: T25 `fixtures.js` exports; `tools/pages/parity/compare.py pdf A B`;
  `frontend/src/lib/email.js:123-128` (`mailtoLink`).
- Produces: nothing other tasks import.

Locally only if T25's Playwright download was approved; otherwise these tests run only in CI
(T30). Spec 10.4 tests 1–6, D4, D9, D10, section 8.

Shared facts for every step:
- Each file imports from `./fixtures.js`; the repository root is
  `fileURLToPath(new URL('../../../../', import.meta.url))`; native outputs of T25's global
  setup are under `<FMEA_E2E_LOG_DIR>/native/` (`workbooks/<case>.xlsx`, `native/sample.json`,
  `native/sample.pdf`).
- Screen names (existing UI): sidebar items **Upload Excel**, **Review Data**, **Preview Report**,
  **Export PDF**, **Data Checks** (`frontend/src/components/Sidebar.jsx:21-30`); upload texts
  **Workbook uploaded**, **Browse files**, **Remove**, **Cancel**, progress bar
  **Upload progress**, "Reading sheets and checking the data…" (`views/UploadView.jsx:120-290`);
  sign-in alerts **Sign-in failed** and the notices of `App.jsx:31-56`; top bar **Sign out**.
- Exact texts come from the spec and the server modules (Global Constraints, "Exact copy").
- Throwaway wrong passwords are `'wrong-' + n`; the recipient is `qa@example.invalid`.

- [ ] **Step 1: Write `01-signin.spec.js`** — test
  `01 sign-in: lockout per tab, shared sign-in, gone after the last tab closes`:
  - `page.goto('./')`; five times: **Username** `admin`, **Password** `'wrong-' + n`, **Sign in**
    → the **Sign-in failed** alert contains "Incorrect username or password.";
  - a sixth try with `password()` → the alert contains
    "Too many sign-in attempts. Please wait a few minutes and try again.";
  - `tab2 = await context.newPage()`; `signIn(tab2)` reaches **Browse files** (the lockout is per
    tab); `tab2.reload()` → **Browse files**, no `Sign in` heading;
  - `tab3 = await context.newPage()`; `tab3.goto('./')` → **Browse files** without signing in;
  - close `page`, `tab2` and `tab3`; `tab4 = await context.newPage()`; `goto('./')` → the
    heading `Sign in` is visible.

- [ ] **Step 2: Write `02-full-flow.spec.js`** — test
  `02 full flow: sample workbook from upload to Report complete`:
  - before `goto`, `page.addInitScript` replaces `HTMLAnchorElement.prototype.click` with a
    function that stores `this.href` in `window.__fmeaMailto` when it starts with `mailto:` and
    otherwise calls the original (downloads still work);
  - `report` = the parsed `native/sample.json`;
  - `signIn`; `uploadWorkbook(page, 'sample', {wait: false})`; the **Upload progress** bar becomes
    visible; then **Workbook uploaded** and `report.source_filename`;
  - **Proceed to Review Data**; **Data Checks** shows "Ready to export · no problems found";
  - **Preview Report**: the iframe titled `PDF preview of <report.pdf_filename>` has a `src`
    matching `/^blob:.*#toolbar=0&navpanes=0$/`, and `page.frames()` gets a frame with that URL;
  - **Open in new tab**: the `popup` event's page has `url()` equal to that `src` after
    `waitForLoadState()` (an error page would change the URL); close it;
  - **Export PDF** → **Download PDF**: `download.suggestedFilename() === report.pdf_filename`;
    `saveAs(testInfo.outputPath(report.pdf_filename))`; `execFileSync(process.env.FMEA_PYTHON || 'python',
    ['tools/pages/parity/compare.py', 'pdf', <saved>, <native/sample.pdf>], {cwd: <root>})` does
    not throw (exit 0; the same default as T25's config);
  - **Recipients** (`#email-to`) = `qa@example.invalid`; **Download PDF & open email** (take its
    `download` event); `expect.poll(() => page.evaluate(() => window.__fmeaMailto))` equals
    `mailtoLink(['qa@example.invalid'], report.station, report.analysis_date_text)`;
  - **Finish** → the top-bar heading "Report complete"; **Start a new report** → **Browse files**.

- [ ] **Step 3: Write `03-edge-workbook.spec.js`** — test
  `03 edge workbook: accept one, accept all, undo; preview blocked, allowed, blocked`:
  - `signIn`; `uploadWorkbook(page, 'edge')`;
  - **Preview Report**: `#blocked-title` is visible and contains `3 errors`; no PDF iframe;
  - **Data Checks**: in `.issue-group-error`, click the first button whose name starts with
    `Accept:`, then **Accept all** there; the `Ready` alert shows;
  - **Preview Report**: the iframe `src` matches the blob pattern of Step 2;
  - **Data Checks**: open the **Accepted** group, click its first `Undo:` button;
  - **Preview Report**: `#blocked-title` contains `1 error` (the export gate runs again).

- [ ] **Step 4: Write `04-remove-cancel.spec.js`** — test
  `04 cancel while reading, then remove: uploads still work`:
  - `signIn`; `uploadWorkbook(page, 'sample', {wait: false})`; when
    "Reading sheets and checking the data…" is visible (the spec's "Reading sheets…"), click
    **Cancel** → **Browse files** visible, **Workbook uploaded** not visible;
  - `uploadWorkbook(page, 'sample')` at once succeeds;
  - **Remove** → **Browse files**; `uploadWorkbook(page, 'edge')` succeeds.
  - No sleeps. If the read finishes before the click on some runs, report it; do not add a wait.

- [ ] **Step 5: Write `05-idle.spec.js`** — test
  `05 idle: after 61 minutes the engine closes and the next action asks to sign in`:
  - `await page.clock.install()` before `page.goto('./')` (so `Date.now` and the 60 s interval
    of `client.js` are the fake clock's);
  - `signIn`; `uploadWorkbook(page, 'sample')`; `w = await engineWorker(page)`;
    `closed = new Promise((r) => w.once('close', r))`;
  - `await page.clock.fastForward('61:00')`; `closed` resolves within 30 s;
  - **Workbook uploaded** is still visible (the screen does not change);
  - **Preview Report** → the notice `Session ended` with "Your session has ended. Please sign in again.".

- [ ] **Step 6: Write `06-signout.spec.js`** — test
  `06 sign-out in one tab closes the engine of the other`:
  - tab A (`page`): `signIn`, `uploadWorkbook(page, 'sample')`; tab B
    (`await context.newPage()`, `goto('./')`): **Browse files** without signing in,
    `uploadWorkbook(B, 'edge')`; `wB = await engineWorker(B)` and its `close` promise;
  - A: **Sign out** → the notice `Signed out` with "You have signed out.";
  - `wB` closes within 10 s; B still shows **Workbook uploaded** and `edge.xlsx`;
  - B: **Preview Report** → `Session ended` with "Your session has ended. Please sign in again.".

- [ ] **Step 7: Run the tests** (skip after T25's lock-file-only answer: they first run in CI,
  T30). From `tools/pages/e2e/`, with the site and environment of T25 Step 10:
  `npx playwright test`. Expected: `21 passed` (tests 0–6 in chrome, msedge and firefox;
  `14 passed` with the projects T25 Step 10 used when Chrome is missing; one more with
  `firefox-pdf`, which runs only tests 0 and 13, Task 30 ruling, 2026-12-19). These tests check
  behaviour built in T13–T17, so they should pass at once. A failure is a defect: find it with
  superpowers:systematic-debugging and fix the code, never an end check, `SITE_PATH_RE` or a
  timeout of the spec. A fix in `frontend/src/**` or `frontend/index.html` follows the rebuild
  rule of the Global Constraints (rebuild `frontend/dist`, commit it with the fix, run
  `python tools/pages/check_default_build.py`). A fix that needs `'unsafe-eval'` or a looser
  CSP: stop, the user decides. A browser's own background host goes into
  `background-hosts.json` with its reason; any other host: stop and report.

- [ ] **Step 8: Run the Python suite.** `python -m pytest backend/tests -q`. Expected: all pass
  (T01's `test_new_tool_and_test_files_pass_the_guard` also checks the six new spec files).

- [ ] **Step 9: Commit:** the six spec files (plus any fix with its own files) — `test(e2e):
  sign-in, full flow, accept and undo, cancel, idle and sign-out`.

### Task 27: End-to-end tests 7–11

**Files:**
- Create: `tools/pages/e2e/tests/07-two-tabs.spec.js`, `tools/pages/e2e/tests/08-engine-failure.spec.js`,
  `tools/pages/e2e/tests/09-csp.spec.js`, `tools/pages/e2e/tests/10-crash.spec.js`,
  `tools/pages/e2e/tests/11-storage.spec.js`

**Interfaces:**
- Consumes: T25 `fixtures.js` (`setFaults`, `engineWorker`, `expectViolations`).
- Produces: nothing other tasks import.

Runs as Task 26. Spec 10.4 tests 7–11, 9.2, 9.3, section 8, D4. The other `fixtures.js` exports
and the shared facts of Task 26 apply here too.

- [ ] **Step 1: Write `07-two-tabs.spec.js`** — test `07 two tabs keep their own workbooks (D4)`:
  - tab B first: `B = await context.newPage()`; `B.goto('./')` → heading `Sign in`;
  - tab A (`page`): `signIn`, `uploadWorkbook(page, 'sample')`;
  - B, still on the sign-in page: `signIn(B)`, `uploadWorkbook(B, 'edge')`;
  - A shows `sample.xlsx` and B shows `edge.xlsx` under **Workbook uploaded**;
  - A: **Preview Report** → the iframe `src` matches `/^blob:.*#toolbar=0&navpanes=0$/`;
    **Export PDF** → **Download PDF** → `download.suggestedFilename()` equals `pdf_filename` of
    `native/sample.json` (B's sign-in reset nothing in A).

- [ ] **Step 2: Write `08-engine-failure.spec.js`** — test
  `08 engine failure shows Not ready until the files load`:
  - `setFaults(['pyodide.asm.wasm'])` before `page.goto('./')`;
  - sign in by hand (**Username** `admin`, **Password** `password()`, **Sign in**; not `signIn`,
    which waits for **Browse files**) → within 180000 ms the heading `Workspace not ready` and
    the `Not ready` alert "The workspace could not be prepared" with
    "The FMEA service is not available right now. Please try again in a moment."
    (`screens/Workspace.jsx:355-371`);
  - **Try again** → the same alert again;
  - `setFaults([])`; **Try again** → **Browse files** within 180000 ms;
    `uploadWorkbook(page, 'sample')` succeeds.
  - The faulted file answers 404 with `no-store` (T25), so no browser keeps it; the site-log
    check passes because the path is allowlisted.

- [ ] **Step 3: Write `09-csp.spec.js`** — test `09 CSP binds a page blob worker and the engine worker`:
  - `expectViolations(/connect-src/)` first; `signIn(page)`;
  - page probe: `page.evaluate` creates a module worker from a `blob:` URL whose source adds a
    `securitypolicyviolation` listener posting `'violation:' + e.effectiveDirective`, then runs
    `fetch('https://example.invalid/')` and posts `'blocked'` when it rejects; the evaluate
    resolves with the messages received within 10 s → they include `blocked` and
    `violation:connect-src`;
  - engine probe: start `page.waitForEvent('console', {predicate: (m) => m.text().includes('[fmea-engine] CSP blocked: connect-src')})`;
    `w = await engineWorker(page)`;
    `await w.evaluate(() => fetch('https://example.invalid/').then(() => 'fetched', () => 'blocked'))`
    is `'blocked'`; the console event arrives;
  - the proxy-log lines written since the test started hold no host `example.invalid`.

- [ ] **Step 4: Write `10-crash.spec.js`** — test `10 a crash answers Preview failed, then Workbook closed`:
  - `signIn`; `uploadWorkbook(page, 'sample')`; no call pending;
    `w = await engineWorker(page)`; its `close` promise;
    `await w.evaluate('setTimeout(() => { throw new Error("simulated") })')`; `w` closes within
    30 s (the host's crash reset);
  - **Preview Report** → the `Preview failed` alert with
    "The PDF could not be created. Please try again or contact support." (`MSG_PDF_FAILED`);
  - its **Try again** → the `Workbook closed` alert on the Upload step
    (`views/UploadView.jsx:123-137`);
  - `uploadWorkbook(page, 'sample')` succeeds.

- [ ] **Step 5: Write `11-storage.spec.js`** — test `11 storage holds only the sign-in marker`:
  - `signIn`; `uploadWorkbook(page, 'sample')`; **Preview Report** until the iframe `src` is a
    `blob:` URL;
  - one `page.evaluate` returns the facts, then: `Object.keys(sessionStorage)` equals
    `[markerKey]`; its value `raw` parses to an object whose keys are exactly `['v', 'at']`,
    `v === 1`, `Number.isFinite(at)`, and `raw === JSON.stringify({v: 1, at})`;
    `localStorage.length === 0`; `document.cookie === ''`; `(await caches.keys()).length === 0`;
    `(await indexedDB.databases()).length === 0`;
    `navigator.serviceWorker ? (await navigator.serviceWorker.getRegistrations()).length : 0`
    is `0`;
  - **Sign out** → `sessionStorage.length === 0`.

- [ ] **Step 6: Run the whole e2e suite** (skip after T25's lock-file-only answer: it first runs
  in CI, T30). From `tools/pages/e2e/`, with the site and environment of T25 Step 10:
  `npx playwright test`. Expected: `39 passed` (tests 0–12 in three projects; `24 passed` with
  two). Since the Task 30 ruling (2026-12-19) the suite is tests 0–13 in four projects:
  `43 passed` (14 in `chrome`, 14 in `msedge`, 13 in `firefox`, which skips 13, and 2 in
  `firefox-pdf`, which runs only 0 and 13; `29 passed` without `chrome`). Failures are handled
  as in Task 26 Step 7. Test 9 in particular: a missing violation in any browser means the CSP
  does not reach the worker there; stop and report (spec 12 item 7), the user decides.

- [ ] **Step 7: Run the Python suite.** `python -m pytest backend/tests -q`. Expected: all pass
  (T01's guard test also checks the new spec files).

- [ ] **Step 8: Commit:** the five spec files (plus any fix with its own files) — `test(e2e):
  two tabs, engine failure, CSP inheritance, crash and storage`.

## Phase 8 — Workflow and the first CI run

Delivers `.github/workflows/pages.yml`, the item 13e heap gate (13e memory only: the manual budgets never gate), and the first approved push of `feature/browser-edition`.
Done when the `verify` job is green and the `publish` job stops on purpose with "Not published: FMEA_PAGES_PASSWORD_HASH is not set", with `gh-pages` unchanged, and the CI timings and heap size have been reported to the user next to their spec 10.6 figures.

### Task 28: Workflow: .github/workflows/pages.yml

**Files:**
- Create: `.github/workflows/pages.yml`
- Test: `backend/tests/test_pages_tools.py` (append at the end)

**Interfaces:**
- Consumes: every tool CLI above, exactly as named: `check_data_guard.py git --range`,
  `fetch_engine.py --cache`, `build_core_bundle.py --cache --out`, Pages build (CI form),
  `assemble_site.py --target --gate-test --cache --core --meta`, `check_default_build.py`,
  `native_outputs.py`, `run_parity.mjs`, `compare.py all`, Playwright with
  `FMEA_TEST_PASSWORD_FILE`, `check_data_guard.py site --files`, `check_password_hash.py --gate-out`,
  `publish_gh_pages.py`, `check_data_guard.py gh-pages --index --target --site`.
- Produces: workflow `name: Publish browser edition`; triggers only `push` to `main` and
  `feature/browser-edition`; `concurrency: {group: fmea-pages, cancel-in-progress: false}`;
  job `verify` (`windows-latest`, `permissions: contents: read`, steps 1–14 of spec 7.1,
  Python 3.14.6, Node 24, `.venv-server` and `.venv-browser`, `<temp>` = `${{ runner.temp }}`,
  base and target from the branch, artifact `site` with `retention-days: 1` and
  `include-hidden-files: true`); job `publish` (`ubuntu-latest`, `needs: verify`,
  `permissions: contents: write`, steps 1–7 of spec 7.1; commit "Publish <root|try> from
  <short sha>" as `github-actions[bot]` with GitHub's noreply address). Actions pinned to full
  SHAs found with `git ls-remote --tags https://github.com/actions/<name>` (newest `vN` tag,
  peeled commit).
- The verify e2e step's `env` (spec 10.4, 7.2): `FMEA_PAGES_BASE` from the branch (as step 8);
  `FMEA_TEST_PASSWORD_FILE: ${{ runner.temp }}/gate-test-password.txt`;
  `FMEA_E2E_OUTPUT: ${{ runner.temp }}/e2e-results`; `FMEA_E2E_LOG_DIR: ${{ runner.temp }}/e2e-logs`;
  `FMEA_PYTHON: ${{ github.workspace }}/.venv-server/Scripts/python.exe` (native outputs come
  from `.venv-server`); `MSYS2_ENV_CONV_EXCL: FMEA_PAGES_BASE` (also in the Pages build step;
  Step 5 says why).
- Publish step 7 (spec 7.1; spec 14 names no tool for it): the last step of `publish`, an
  inline `bash` step with `continue-on-error: true`. Every 30 s for up to 10 minutes,
  `curl -fsS` the target URL (`https://easa-26.github.io` + the base from the branch) until the
  body equals `<temp>/site/index.html`; then `curl -fsI` every `engine/` path of `<temp>/site`.
  It appends the results to `$GITHUB_STEP_SUMMARY` and prints `::warning::` on a timeout or a
  missing file; it never undoes the push.
- Produces (test helpers in `backend/tests/test_pages_tools.py`, reused by T29 and T34):
  `WORKFLOW`, `TEMP`, `BASE_EXPR`, `TARGET_EXPR`, `E2E_ENV`, `VERIFY_ORDER`, `PUBLISH_ORDER`,
  `expand(s: str) -> str`, `workflow_text() -> str`, `job_text(name: str) -> str`,
  `steps_of(job: str) -> list[str]`, `in_order(text: str, markers: Iterable[str]) -> bool`.

- [ ] **Step 1: Ask the user** — "To lock GitHub's own five workflow helpers (checkout,
  setup-python, setup-node, upload-artifact, download-artifact) to exact versions, may I read
  their current version numbers from github.com? Only version names and commit numbers are read
  (a few kilobytes); nothing is installed or run." Stop until they answer. On no: stop and
  report (spec 7.1 pins every action to a full commit SHA).

- [ ] **Step 2: Find the five pins.** Per `<name>`: `git ls-remote --tags https://github.com/actions/<name>`;
  take the highest `refs/tags/vN` (N digits only) and the SHA of its `^{}` line if present
  (annotated tag), else of the tag line. Write `actions/<name>@<40 hex> # vN.M.P` (the `vN.M.P`
  tag on that commit). Both artifact actions must be v4 or later (`include-hidden-files`).

- [ ] **Step 3: Write the failing tests** (append; `REPO_ROOT` from T01). Placeholders in the
  constants: `<temp>`, `<B>` (base) and `<T>` (target; spec 7.1's `root|try`).
  - `WORKFLOW = REPO_ROOT / ".github" / "workflows" / "pages.yml"`; `TEMP = "${{ runner.temp }}"`;
    `BASE_EXPR = "${{ github.ref_name == 'main' && '/FMEA-Genco/' || '/FMEA-Genco/try/' }}"`;
    `TARGET_EXPR = "${{ github.ref_name == 'main' && 'root' || 'try' }}"`.
  - `E2E_ENV`: the six `KEY: value` lines of the e2e `env` in the Interfaces, with `<B>` and `<temp>`.
  - `VERIFY_ORDER`, 25 markers in this order (spec 7.1 verify step in brackets; "exact" = the
    command line as spec 7.1 writes it): `fetch-depth: 0` [1]; exact [2];
    `python -m venv .venv-server`, `.venv-server/Scripts/python.exe -m pip install -r requirements-dev.txt`,
    `.venv-server/Scripts/python.exe -m pytest -q` [3]; the same three for `.venv-browser`, with
    `.venv-browser/Scripts/python.exe -m pip install pydantic==2.12.5 pydantic-core==2.41.5 pillow==12.2.0`
    before its pytest [4]; the raw string `echo "${{ github.workspace }}\.venv-server\Scripts" >> "$GITHUB_PATH"`;
    `npm ci`, `npm ci`, `npx playwright install firefox`, `node --test "tools/pages/unit/*.test.mjs"` [5];
    exact [6], [7], [8], [9], [10]; the T23/T24 lines `python tools/pages/parity/native_outputs.py --out "<temp>/parity"`,
    `node tools/pages/parity/run_parity.mjs --site frontend/dist-pages --engine-paths "<temp>/core/engine-paths.json" --out "<temp>/parity"`,
    `python tools/pages/parity/compare.py all --out "<temp>/parity"` [11]; `npx playwright test` [12];
    exact [13]; `actions/upload-artifact@` [14].
  - `PUBLISH_ORDER`, 10 markers: `persist-credentials: false`, `actions/download-artifact@`,
    `python tools/pages/check_password_hash.py --gate-out "<temp>/site/gate.json"`, `ref: gh-pages`,
    exact [publish 4], `git -C pages add -A`, exact guard line [publish 5],
    `git diff --cached --quiet`, `git push origin gh-pages`, `curl -fsI`.
  - Helpers: `expand(s)` (`"<temp>"` → `TEMP`, `"<B>"` → `BASE_EXPR`, `"<T>"` → `TARGET_EXPR`);
    `workflow_text()` (UTF-8, `\r\n` → `\n`, asserts no tab); `job_text(name)` (from the line
    `f"  {name}:"` to the next line matching `r"^  \S"`, or the end); `steps_of(job)` (one chunk
    per line starting `"      - name: "`, text before the first dropped); `in_order(text, markers)`
    (each `expand(m)` found by `text.index(m, start)` after the previous).
  Tests (`text = workflow_text()`, `verify = job_text("verify")`, `publish = job_text("publish")`):
  - `test_workflow_triggers_only_main_and_feature_push`: `text.count("\non:") == 1` and
    `"\non:\n  push:\n    branches:\n      - main\n      - feature/browser-edition\n\n" in text`;
    no `pull_request`, `workflow_dispatch`, `schedule:`, `workflow_run`, `repository_dispatch`.
  - `test_workflow_actions_are_github_owned_and_pinned_by_sha`: `re.findall(r"uses: (\S+)", text)`
    has 8 items, each matching
    `^actions/(checkout|setup-python|setup-node|upload-artifact|download-artifact)@[0-9a-f]{40}$`.
  - `test_workflow_concurrency_group`: `text.count("concurrency:") == 1` and
    `"\nconcurrency:\n  group: fmea-pages\n  cancel-in-progress: false\n" in text`.
  - `test_only_publish_has_write_permission`: `"    permissions:\n      contents: read\n" in verify`;
    `"    permissions:\n      contents: write\n" in publish`; `text.count(": write") == 1`;
    `"vars." not in verify`; `"secrets." not in text`.
  - `test_verify_steps_run_in_spec_order`: `runs-on: windows-latest`, `shell: bash`,
    `python-version: '3.14.6'`, `node-version: '24'` in `verify`; `in_order(verify, VERIFY_ORDER)`;
    the one `steps_of("verify")` step holding `npx vite build --config vite.pages.config.js --mode pages`
    also holds `expand("FMEA_PAGES_BASE: <B>")` and `MSYS2_ENV_CONV_EXCL: FMEA_PAGES_BASE`.
  - `test_publish_checks_hash_and_guard_before_push`: `runs-on: ubuntu-latest`, `needs: verify`
    in `publish`; `in_order(publish, PUBLISH_ORDER)`; `vars.FMEA_PAGES_PASSWORD_HASH` occurs once
    in `text`, in the step holding `check_password_hash.py`.
  - `test_workflow_uploads_only_the_site`: one `actions/upload-artifact@` step, holding
    `name: site`, `path: frontend/dist-pages/`, `retention-days: 1`, `include-hidden-files: true`;
    one `actions/download-artifact@` step, in `publish`, holding `name: site` and
    `expand("path: <temp>/site")`; no `test-results`, `playwright-report`, `actions/cache`.
  - `test_only_the_gh_pages_checkout_keeps_credentials`: 3 `actions/checkout@` steps; the one
    with `ref: gh-pages` is in `publish`, holds `path: pages` and no `persist-credentials`; the
    other two hold `persist-credentials: false`.
  - `test_e2e_step_sets_the_ci_environment`: the one `verify` step holding `npx playwright test`
    holds `working-directory: tools/pages/e2e` and every `expand(line)` of `E2E_ENV`.
  - `test_publish_post_check_only_warns`: in `steps_of(publish)` the `git push origin gh-pages`
    step is second to last; the last holds `continue-on-error: true`, `curl -fsI`,
    `GITHUB_STEP_SUMMARY`, `::warning::`, and no `git push`, `git revert`, `git reset`.

- [ ] **Step 4: Run the tests and check that they fail.**
  Run: `python -m pytest backend/tests/test_pages_tools.py -q -k "workflow or verify_steps or publish_checks or only_publish or gh_pages_checkout or e2e_step or post_check"`
  Expected: 10 FAIL with `FileNotFoundError` (no `pages.yml` yet).

- [ ] **Step 5: Write `.github/workflows/pages.yml`.** The `run` lines are the `VERIFY_ORDER` and
  `PUBLISH_ORDER` strings; everywhere in the file `<temp>`, `<B>` and `<T>` are written out in
  full, as `expand` does. Layout (the helpers rely on it): 2-space indents, no
  tabs; top-level `name`, `on`, `concurrency`, `jobs` in this order, one blank line apart; jobs
  `verify` then `publish`; every step starts `      - name: `; every `run` is a `|` block;
  versions single-quoted. Both
  jobs set `defaults: run: shell: bash` (`-eo pipefail` stops a step at its first failing line;
  a PowerShell step reports only its last command's exit code). On `windows-latest` that bash is
  Git Bash, which rewrites a value that starts with `/` for native programs (`/FMEA-Genco/try/`
  reaches `node` as a Windows path, the T17 Step 7 reason); `MSYS2_ENV_CONV_EXCL: FMEA_PAGES_BASE`
  keeps `FMEA_PAGES_BASE` as written. No `cache:` input (spec 7.1).
  - **`verify`** (`runs-on: windows-latest`, `permissions: contents: read`), in order:
    `Check out` (spec step 1; `fetch-depth: 0`, `persist-credentials: false`); `Set up Python`
    (`python-version: '3.14.6'`) and `Set up Node` (`node-version: '24'`): the tool installs of
    steps 3 and 5 come first, as step 2 needs Python and the pytest suite runs `node` once (T24);
    `Data guard over the push` (2); `Tests on the server pins` (3); `Tests on the browser's
    library versions` (4); `Use .venv-server for the tools` (the `$GITHUB_PATH` line: every later
    `python` is `.venv-server`'s, step 11); `Frontend packages` (`working-directory: frontend`);
    `E2E packages and Firefox` (`working-directory: tools/pages/e2e`); `Unit tests` (5); `Fetch
    the engine` (6); `Core and assets bundles` (7); `Pages build` (8; `working-directory:
    frontend`; `env:` `FMEA_PAGES_BASE: <B>`, `FMEA_ENGINE_PATHS: <temp>/core/engine-paths.json`,
    `MSYS2_ENV_CONV_EXCL: FMEA_PAGES_BASE`);
    `Assemble the site` (9); `Default build has no browser edition` (10); `Parity` (11);
    `End-to-end` (12; `working-directory: tools/pages/e2e`; `env:` the `E2E_ENV` lines); `Data
    guard over the site` (13); `Upload the tested site` (14; `name: site`,
    `path: frontend/dist-pages/`, `retention-days: 1`, `include-hidden-files: true`,
    `if-no-files-found: error`).
  - **`publish`** (`runs-on: ubuntu-latest`, `needs: verify`, `permissions: contents: write`):
    `Check out the tools` (`persist-credentials: false`); `Set up Python` (`'3.14.6'`, nothing
    installed); `Download the tested site` (`name: site`, `path: <temp>/site`); `Check the site
    password hash` (spec steps 2–3; `env: FMEA_PAGES_PASSWORD_HASH: ${{ vars.FMEA_PAGES_PASSWORD_HASH }}`;
    `--gate-out` writes the real `gate.json`); `Check out gh-pages` (`ref: gh-pages`,
    `path: pages`, no `persist-credentials` line: the only checkout keeping the write token);
    `Write the site into gh-pages`; `Data guard over gh-pages`; `Commit and push` (`id: push`,
    `working-directory: pages`):
    ```bash
    if git diff --cached --quiet; then
      echo "nothing to publish"; echo "pushed=false" >> "$GITHUB_OUTPUT"; exit 0
    fi
    git -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" commit -q -m "Publish <T> from ${GITHUB_SHA::7}"
    git push origin gh-pages
    echo "pushed=true" >> "$GITHUB_OUTPUT"
    ```
    Last, `Post-publish check` (`if: steps.push.outputs.pushed == 'true'`,
    `continue-on-error: true`, `env: BASE: <B>`). The query string only bypasses the CDN cache
    (`max-age=600`). The two warning texts are fixed copy (T31 and T34 look for warnings):
    ```bash
    url="https://easa-26.github.io${BASE}"; site="<temp>/site"; live="<temp>/live-index.html"
    updated=no; checked=0; missing=0
    for i in $(seq 1 20); do
      if curl -fsS "${url}?check=${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}-${i}" -o "$live" && cmp -s "$live" "$site/index.html"; then updated=yes; break; fi
      sleep 30
    done
    while IFS= read -r rel; do
      checked=$((checked + 1))
      curl -fsI "${url}${rel}" > /dev/null || { missing=$((missing + 1)); echo "::warning::Missing on the live site: ${rel}"; }
    done < <(cd "$site" && find engine -type f | sort)
    [ "$updated" = yes ] || echo "::warning::The live site did not serve the new index.html within 10 minutes."
    { echo "### Post-publish check"; echo "- Live index.html updated: ${updated}"; echo "- Engine files checked: ${checked}, missing: ${missing}"; } >> "$GITHUB_STEP_SUMMARY"
    ```
  GitHub first reads this file at T30's push; a YAML error shows there as a run without jobs.

- [ ] **Step 6: Run the tests and check that they pass.** The Step 4 command: `10 passed`. Then
  `python -m pytest backend/tests -q`: all pass (T01's guard test reads the untracked `pages.yml`).

- [ ] **Step 7: Commit:** `.github/workflows/pages.yml backend/tests/test_pages_tools.py`
  — `ci(pages): verify and publish workflow for the browser edition`.

### Task 29: Performance budgets as gates (item 13e)
User decision 13e (2026-12-18): memory only — see Ruling in Step 7.
**Conditional on item 13e — do this task only if the user has said yes.**

**Files:**
- Modify: `tools/pages/parity/compare.py` (the `all` subcommand and `main`; new `heap_gate`)
- Modify: `.github/workflows/pages.yml` (the `compare.py all` line of the `Parity` step)
- Test: `backend/tests/test_pages_tools.py` (append at the end)

**Interfaces:**
- Consumes: T23 `HEAP_LIMIT_BYTES`, `summary`. Also T24 `<out>/pyodide/metrics.json`
  (`{"engine_ready_ms": n, "cases": {...}, "heap_bytes_large": n}`); T28 `expand`, `job_text`;
  T01 `REPO_ROOT`, `load_tool`.
- Produces: `compare.py all --heap-gate`: exits 1 with `Heap budget missed: <n> bytes > 1 GiB`
  when `heap_bytes_large > HEAP_LIMIT_BYTES`. 13e memory only: the manual budgets of spec 10.6 never gate; T32 reports them and T34 does not wait on them.
- Produces: `heap_gate(metrics: dict) -> str | None` in `tools/pages/parity/compare.py`.

- [ ] **Step 1: Ask the user** — "Item 13e: should the performance budgets become gates? If yes:
  (1) a publish stops when the large test workbook needs more than 1 GB of WebAssembly memory,
  and (2) the public link is not switched over while any timing you measure on your PC misses
  its budget (60 s first visit, 15 s repeat visit, 10 s reading a real workbook, 15 s to the PDF
  preview, 1 GB per tab). If no, the figures are only recorded and reported to you. Yes or no?"
  Stop until they answer. On no: skip the rest of this task. T30 then reports the CI figures
  only, and T32 and T34 gate on no budget (spec 10.6, 13e).

- [ ] **Step 2: Write the failing tests** (append). Helper
  `run_compare(out: Path, heap: int, gate: bool) -> subprocess.CompletedProcess` writes only
  `out/pyodide/metrics.json` = `{"engine_ready_ms": 1000, "cases": {c: {"read_ms": 1, "pdf_ms": 1} for c in ("sample", "edge", "clean", "large")}, "heap_bytes_large": heap}`
  and runs `compare.py all --out <out>` (plus `--heap-gate` when `gate`) with `sys.executable`,
  `cwd=REPO_ROOT`, `capture_output=True`, `text=True` and an explicit `env`: `os.environ` without
  `GITHUB_ACTIONS`, `GITHUB_STEP_SUMMARY` = `str(out / "summary.md")` (CI environment rule).
  ```python
  def test_heap_gate_fails_over_one_gib(tmp_path):
      compare = load_tool("parity/compare.py")
      assert compare.heap_gate({"heap_bytes_large": compare.HEAP_LIMIT_BYTES}) is None
      assert compare.heap_gate({"heap_bytes_large": 1024 ** 3 + 1}) == "Heap budget missed: 1073741825 bytes > 1 GiB"
      assert compare.heap_gate({}) == "Heap budget missed: no heap figure recorded"
      result = run_compare(tmp_path / "out", 2 * 1024 ** 3, gate=True)
      assert result.returncode == 1
      assert "Heap budget missed: 2147483648 bytes > 1 GiB" in result.stdout

  def test_heap_is_only_reported_without_the_gate(tmp_path):
      for result in (run_compare(tmp_path / "a", 2 * 1024 ** 3, gate=False),
                     run_compare(tmp_path / "b", 512 * 1024 ** 2, gate=True)):
          assert "Heap budget missed" not in result.stdout
          assert "unrecognized arguments" not in result.stderr

  def test_workflow_parity_uses_the_heap_gate():
      assert expand('python tools/pages/parity/compare.py all --out "<temp>/parity" --heap-gate') in job_text("verify")
  ```
  The folders hold no other parity outputs, so these runs still exit 1 on the missing
  comparisons; the tests check only the heap lines and the option.

- [ ] **Step 3: Run the tests and check that they fail.**
  Run: `python -m pytest backend/tests/test_pages_tools.py -q -k heap`
  Expected: 3 FAIL: `AttributeError` (no `heap_gate`); argparse
  `unrecognized arguments: --heap-gate` on stderr; the workflow line is missing.

- [ ] **Step 4: Implement.**
  - `heap_gate(metrics)`: `value = metrics.get("heap_bytes_large")`. Not an `int`, or a `bool`:
    `Heap budget missed: no heap figure recorded`. `value > HEAP_LIMIT_BYTES`:
    `f"Heap budget missed: {value} bytes > 1 GiB"`. Otherwise `None` (exactly 1 GiB passes:
    spec 10.6 says ≤ 1 GB).
  - `main`: `all` gets `--heap-gate` (`action="store_true"`). With it, right after parsing and
    before any comparison, read `<out>/pyodide/metrics.json` (missing or not JSON: `heap_gate({})`),
    print a returned message at once (`flush=True`) and count it as a problem, so the run exits 1
    like any other parity problem. Without the option nothing changes: `summary` still records
    the heap and never gates.
  - `.github/workflows/pages.yml`: append ` --heap-gate` to the `compare.py all` line. T28's
    `VERIFY_ORDER` marker is a prefix of the new line, so `test_verify_steps_run_in_spec_order`
    still passes.

- [ ] **Step 5: Run the tests and check that they pass.**
  The Step 3 command: `3 passed`. Then `python -m pytest backend/tests -q`: all pass.

- [ ] **Step 6: Commit:** `tools/pages/parity/compare.py .github/workflows/pages.yml backend/tests/test_pages_tools.py`
  — `ci(pages): heap budget gates publishing (item 13e: memory only)`.

- [ ] **Step 7: Ruling (item 13e: memory only).** The commit "(item 13e: memory only)" records
  that the heap gate is on and the manual budgets never gate (spec 10.5, 11.3, 11.4). Tell the
  user: "Done. From now on a publish stops if the large test workbook needs more than 1 GB of
  memory. The timings you measure are reported to you and do not block the switch-over."

### Task 30: First push and a green verify job

**Files:**
- Modify (only for a CI fix): the files the failure points to;
  `tools/pages/e2e/background-hosts.json` for a browser background host seen in CI.
- Test: the GitHub Actions run of "Publish browser edition" on `feature/browser-edition`.

**Interfaces:**
- Consumes: T28 workflow (jobs `verify` and `publish`, the job summary); T21 message
  `Not published: FMEA_PAGES_PASSWORD_HASH is not set`; T23 `summary` table and `CI_BUDGETS`;
  T25 `background-hosts.json` (`[{"host", "browser", "reason"}]`); T29 `--heap-gate` when 13e is
  yes; the rebuild rule of the Global Constraints.
- Produces: `origin/feature/browser-edition`; the run whose `verify` passed and whose `publish`
  stopped on purpose (its `databaseId`, which the user re-runs in T31); the CI figures reported
  to the user.

- [ ] **Step 1: Ask the user** — "May I push the branch feature/browser-edition to the public
  GitHub repository? GitHub then runs all the checks. Nothing is published yet: the publish step
  stops on purpose because the site password is not set. Later pushes of this branch re-run the
  checks the same way." Stop until they answer.

- [ ] **Step 2: Check before the push** (cwd `<worktree>`):
  - `git status --porcelain` prints nothing;
  - `python -m pytest backend/tests -q` and `node --test "tools/pages/unit/*.test.mjs"` pass;
  - `python -I tools/pages/check_data_guard.py git --range origin/main..HEAD` prints
    `Data guard: OK (git)`;
  - the forbidden-terms scan over the push prints `0`. It covers the branch's final files and
    every commit message; each commit's staged content was already scanned when it was made:
    `python -I -c "import pathlib,subprocess,sys; norm=lambda s: ' '.join(s.split()).lower(); terms=[norm(l) for l in pathlib.Path(sys.argv[1]).read_text(encoding='utf-8').splitlines() if l.strip() and not l.startswith('#')]; git=lambda *a: subprocess.run(['git',*a],capture_output=True,check=True).stdout; names=[n for n in git('diff','--name-only','-z','--diff-filter=ACMRT','origin/main...HEAD').decode('utf-8').split(chr(0)) if n]; blobs=[git('show','HEAD:'+n) for n in names]; texts=[norm(b.decode('utf-8','replace')) for b in blobs if b'\x00' not in b]+[norm(n) for n in names]+[norm(git('log','--format=%B','origin/main..HEAD').decode('utf-8','replace'))]; print(sum(t in x for x in texts for t in terms))" "<terms>"`
  - `gh auth status` succeeds. If not, do Step 3.

- [ ] **Step 3: Ask the user** (only if `gh auth status` failed in Step 2) — "The GitHub
  command-line tool on this PC is not signed in. Please run gh auth login in your own terminal
  and tell me when it is done." Stop until they answer. Then `gh auth status` must succeed.

- [ ] **Step 4: Push.** `git -C <worktree> ls-remote origin gh-pages > <scratch>/gh-pages-before.txt`,
  then `git -C <worktree> push -u origin feature/browser-edition`.

- [ ] **Step 5: Follow the run** (cwd `<worktree>`).
  `gh run list --branch feature/browser-edition --limit 1 --json databaseId,status,conclusion,headSha`
  until `headSha` equals `git rev-parse HEAD`. Then `gh run watch <databaseId> --interval 60`
  in the background (the e2e tests and the large parity case take long), then
  `gh run view <databaseId> --json jobs --jq '.jobs[] | [.name, .conclusion, .databaseId] | @tsv'`.
  Read a failure with `gh run view <databaseId> --log-failed`. Logs go to the screen or to
  `<scratch>`, never into a repository.
  - If GitHub says an action is not allowed: do Step 6.

- [ ] **Step 6: Ask the user** (only if GitHub said an action is not allowed in Step 5) —
  "GitHub blocks the workflow's helper steps. Please open the repository on GitHub, then
  Settings → Actions → General → Actions permissions, allow actions created by GitHub, save,
  and tell me." (spec 11.2 step 3, sub-step 5). Stop until they answer. Then
  `gh run rerun <databaseId>` and follow it as in Step 5.

- [ ] **Step 7: Fix each failure** (a failed `verify`, a run without jobs, or a `publish` that
  failed with any other message). Find the cause (superpowers:systematic-debugging), reproduce
  it locally where possible (a missing test is written first and seen to fail), fix it in
  `<worktree>`, run the Step 2 checks, commit (explicit paths, staged guard, scan `0`, own
  message with the trailer), `git -C <worktree> push`, and follow the new run as in Step 5.
  These pushes fall under the Step 1 approval.
  - A fix in `frontend/src/**` or `frontend/index.html` follows the rebuild rule.
  - The e2e proxy check names a host: if it belongs to that browser's maker (Google for
    `chrome`, Microsoft for `msedge`, Mozilla for `firefox`), add `{"host", "browser", "reason"}`
    to `tools/pages/e2e/background-hosts.json` (what the browser uses it for). Any other host:
    stop and report to the user.
  - A fix that needs `'unsafe-eval'` or any looser CSP: do Step 8 before making it.
  - With T29 done, `Heap budget missed`: stop and report the figure; never raise the limit.
    The same failure after three fixes: stop and report to the user.

- [ ] **Step 8: Ask the user** (only if a fix in Step 7 needs `'unsafe-eval'` or any looser
  CSP) — "<the failing check, in plain words>. Fixing it needs a weaker browser safety rule:
  <the CSP change>. Shall I make that change, or stop here?" Stop until they answer. On yes:
  make it as a Step 7 fix. On no: stop and report.

- [ ] **Step 9: Check the run.** Done when all of these hold:
  - `verify` concluded `success`; `publish` concluded `failure`;
  - `gh run view <databaseId> --log --job <publish job id> | grep -c "Not published: FMEA_PAGES_PASSWORD_HASH is not set"`
    prints `1` or more;
  - `git -C <worktree> ls-remote origin gh-pages | diff - <scratch>/gh-pages-before.txt` prints
    nothing (`gh-pages` unchanged);
  - `gh api "repos/{owner}/{repo}/actions/runs/<databaseId>/artifacts" --jq '[.artifacts[].name]'`
    prints `["site"]` (spec 7.1: nothing else is uploaded).

- [ ] **Step 10: Report the CI figures.**
  `gh run view <databaseId> --log --job <verify job id> > <scratch>/verify.log`, then read the
  `summary` table that `compare.py all` printed (the same table is on the run's summary page).
  Tell the user in plain words, one row per figure, each next to its spec 10.6 CI figure:
  engine ready (≤ 20 s); the read and PDF time of `sample`, `edge`, `clean` and `large`
  (sample read ≤ 3 s, large read ≤ 60 s, sample PDF ≤ 10 s, large PDF ≤ 300 s; edge and clean
  have no figure); `heap_bytes_large` in GB (≤ 1 GB). Say that GitHub's computer measured these,
  not the user's PC (T32 measures the PC). Without T29: "These are recorded for information
  only; nothing stops on them." With T29: "The memory limit is a gate, and it passed."
  No commit in this step.

## Phase 9 — Test copy, acceptance and switch-over

Delivers the approved test copy at `/FMEA-Genco/try/`, the user's acceptance in Chrome and Edge, the README and CONTRACT changes, the approved switch-over merge and, later and only on request, the removal of Render.
Done when the public link serves the browser edition, `/try/` is gone, and every step was approved by the user.

### Task 31: Test copy at /FMEA-Genco/try/ (D8)

**Files:**
- None in the repository. On GitHub the user sets the repository variable
  `FMEA_PAGES_PASSWORD_HASH` (spec 11.2 step 3). Runs: GitHub web pages by the user, guided one
  step at a time; the checks run from `<worktree>`.

**Interfaces:**
- Consumes: T30 (job `verify` green; job `publish` failed with
  `Not published: FMEA_PAGES_PASSWORD_HASH is not set`; the `gh-pages` commit it recorded with
  `git ls-remote origin gh-pages`); T21's refusal messages, which never contain the value; T28's
  jobs `verify` and `publish` and publish step 7's `::warning::`.
- Produces: `https://easa-26.github.io/FMEA-Genco/try/` serves the browser edition with the real
  `try/gate.json`. The root forwarder (`index.html`, `404.html`, `.nojekyll`) stays unchanged
  (spec 11.2 step 4). From now on, every push of `feature/browser-edition` republishes `/try/`
  once `verify` passes.

- [ ] **Step 1: Ask the user** — "The checks pass on GitHub. Shall we publish the test copy at
  https://easa-26.github.io/FMEA-Genco/try/? It holds no data and is behind the sign-in; the main
  link keeps going to Render. You will make a new site password on this PC and paste its hash
  into GitHub; I will guide you step by step. After that, each new push of the branch updates the
  test copy in the same way." Stop until they answer. On no, stop the plan and report.

- [ ] **Step 2: Ask the user** — "Step 1 of 5, on this PC. Open a terminal in the project folder
  and run: python tools/hash_password.py. Type a new password twice. It must be new: not the
  Render password, not the development password, and not one you use anywhere else. Make it long
  and random, for example five or more random words. Keep it in your password manager. Never
  type it, or the hash, into this chat. The program prints one line that starts with
  ADMIN_PASSWORD_HASH=. Copy only the part after the = sign; it starts with scrypt$. Every hash
  that is published stays in the site's public history, so never go back to this password
  after you change it. Tell me 'done' when you have copied it." Stop until they answer.

- [ ] **Step 3: Ask the user** — "Step 2 of 5, on GitHub. Open the repository, then Settings →
  Secrets and variables → Actions → the Variables tab → New repository variable. Name:
  FMEA_PAGES_PASSWORD_HASH. Value: paste the part you copied, with no ADMIN_PASSWORD_HASH= in
  front and no quotes. Click Add variable. Tell me 'done'." Stop until they answer.

- [ ] **Step 4: Ask the user** — "Step 3 of 5, on GitHub. Open Settings → Branches, then
  Settings → Rules → Rulesets. Is there any rule or ruleset that covers the branch gh-pages?
  Please change nothing there, and leave the default workflow permissions as they are. Answer
  'none', or tell me what you see." Stop until they answer. If a rule or ruleset blocks pushes
  to `gh-pages`, stop and report (spec 11.2 step 3.3). Never suggest wider default workflow
  permissions: the `publish` job's own `permissions: contents: write` grants the push.

- [ ] **Step 5: Ask the user** — "Step 4 of 5, on GitHub. Open Actions, click the failed run
  named 'Publish browser edition' on the branch feature/browser-edition, and click Re-run all
  jobs. Tell me 'done'." Stop until they answer.

- [ ] **Step 6: Watch the run** (from `<worktree>`).
  Run: `gh run list --branch feature/browser-edition --limit 1 --json databaseId,status,conclusion,attempt`
  every few minutes until `status` is `completed`. Then run
  `gh run view <databaseId> --json jobs --jq '.jobs[] | [.name, .conclusion] | @tsv'`.
  Expected: `verify	success` and `publish	success`, with `attempt` 2 or more.
  - `publish` failed: run `gh run view <databaseId> --log-failed` and find the `Not published: …`
    line. Explain it to the user in plain words. Then repeat Step 3, asking them to edit the
    variable (pencil icon → paste → Update variable) instead of adding it, and repeat Step 5.
  - The log says an action is not allowed: do Step 7.

- [ ] **Step 7: Ask the user** (only after the case in Step 6) — "Step 5 of 5, on GitHub.
  GitHub says an action is not allowed. Open Settings → Actions → General → Actions
  permissions, choose the option that allows actions created by GitHub, save, and click Re-run
  all jobs on the run as before. Tell me 'done'." Stop until they answer. Then repeat Step 6.

- [ ] **Step 8: Check the live test copy.** Allow about 10 minutes for caches, and retry each
  check once a minute until then.
  - `curl -s -o /dev/null -w "%{http_code}\n" https://easa-26.github.io/FMEA-Genco/try/`
    prints `200`.
  - `curl -s https://easa-26.github.io/FMEA-Genco/try/gate.json | python -I -c "import json,sys; d=json.load(sys.stdin); print('shape OK' if sorted(d) == ['hash', 'v'] and d['v'] == 1 and isinstance(d['hash'], str) else 'shape BAD')"`
    prints `shape OK`. Never print the file itself.
  - `curl -s https://easa-26.github.io/FMEA-Genco/ | grep -c "onrender.com"` prints a number of
    1 or more: the root still forwards to Render.
  - `git -C <worktree> fetch origin gh-pages`, then
    `git -C <worktree> diff --quiet <the gh-pages commit T30 recorded> origin/gh-pages -- index.html 404.html .nojekyll`
    exits 0 (spec 11.2 step 4).
  - No warning on the publish job. Get the job id with
    `gh run view <databaseId> --json jobs --jq '.jobs[] | select(.name == "publish") | .databaseId'`.
    Then `gh api "repos/{owner}/{repo}/check-runs/<job id>/annotations" --jq 'map(select(.annotation_level == "warning")) | length'`
    prints `0`. If it prints more, read the messages (`--jq '.[].message'`) and report them to
    the user before T32.

- [ ] **Step 9: Report to the user.** Tell them that the test copy is live at the link above,
  that they sign in with the username `admin` and the new password, and that the main link still
  goes to Render. Give them the spec 9.4 advice in these words: "Other apps you publish under the
  easa-26 account share this site's address space, so publish only apps you trust there. Never
  create a repository named easa-26.github.io: its pages could take control of the FMEA site."
  No commit in this task.

### Task 32: User acceptance on the test copy (10.5)

**Files:**
- None in the repository. The user keeps screenshots, saved network logs and the downloaded PDF
  in a folder outside the project folder (spec 10.5). Runs: the user's PC, in Chrome and Edge,
  with a real workbook that stays on the PC. The manual budgets never gate (13e memory only).

**Interfaces:**
- Consumes: T31 (the live `/try/` copy and the site password the user made); T29 (13e memory only:
  the manual budgets of spec 10.6 never gate the switch-over).
- Produces: the user's acceptance result for Chrome and Edge, and the five measured figures for
  each browser, reported in chat. T34 starts only after this result.

- [ ] **Step 1: Give the user the checklist and the budget table** in chat, in these plain words:
  - "Please test https://easa-26.github.io/FMEA-Genco/try/ first in Chrome, then in Edge, with a
    real workbook. It stays on your PC. In each browser:
    1. sign in; 2. upload the workbook; 3. check the data; 4. accept or undo one item, if there is
    one; 5. preview, including Open in new tab; 6. download; 7. use the email button (you need
    not send the email); 8. Finish; 9. sign out;
    10. press F12, open Network and reload: the list shows the engine files (under `engine/`)
    loading in this browser. Every address in it starts with https://easa-26.github.io/ (or
    with blob: and then that address), and every method is GET.
  - Please time these with a stopwatch (the limits are the budgets; they are reported to you and do not block anything):
    - first visit, empty cache: close every Incognito (Chrome) or InPrivate (Edge) window, then
      open a new one, open the link and sign in at once. Time from pressing Enter until the Upload area is ready.
      The limit is 60 s;
    - repeat visit: close that tab, open the link again in the same window and sign in. Same
      span, limit 15 s;
    - reading your workbook: from choosing the file until 'Reading sheets…' ends. Limit 10 s;
    - PDF preview: from pressing Preview until the PDF shows. Limit 15 s;
    - memory: after the preview, open the browser's task manager (Shift+Esc). Read the tab's
      Memory footprint. Limit 1 GB.
  - Keep screenshots, the saved network log (Network → Export HAR) and the downloaded PDF in a
    folder outside the project folder. Please do not send me the workbook or anything from it."
- [ ] **Step 2: Ask the user** — "Did every step work in Chrome and in Edge? Please tell me the
  four timings and the tab memory you saw." Stop until they answer.
- [ ] **Step 3: If a step failed.** Stop, and do not start T34. Reproduce the failure in
  `<worktree>` with SYNTHETIC workbooks only (`tools/make_synthetic_workbook.py`, or
  `tools/pages/make_large_workbook.py` for size). Never ask for the real workbook or its values.
  Fix it with superpowers:systematic-debugging and a failing test first. Commit with its own
  message. A fix in `frontend/src/**` or `frontend/index.html` follows the rebuild rule of the
  Global Constraints. Run the T30 Step 2 checks (clean status, `python -m pytest backend/tests -q`,
  `node --test "tools/pages/unit/*.test.mjs"`,
  `python -I tools/pages/check_data_guard.py git --range origin/main..HEAD` and the push scan
  printing `0`). Push only when all pass, with
  `git -C <worktree> push origin feature/browser-edition` (covered by T30's approval).
  Then repeat T31 Step 6 and Step 8 on the new run, and ask the user to repeat the failed steps
  (Step 2 again). If the fix would need `'unsafe-eval'` or a looser CSP, stop: the user decides.
- [ ] **Step 4: Apply or report the budgets.**
  - The manual budgets never gate (13e memory only), so a missed limit does not stop T34 by
    itself: report which figure missed and by how much.
  - Report each figure next to its limit, in a table per browser. The user
    decides whether to go on (spec 11.3).
  - If Edge start-up is much slower than Chrome, mention Edge's enhanced security
    mode (spec 9.6).
- [ ] **Step 5: Record the outcome in chat:** accepted, or not, per browser, with the figures. No
  file is written and nothing is committed in this task.

### Task 33: Documentation for the switch-over: README and CONTRACT

**Files:**
- Modify: `README.md:3-5`, `README.md:31-47`, `README.md:179-185`, `README.md:1354` (insert
  before), `README.md:1397-1401`, `README.md:1505`
- Modify: `docs/CONTRACT.md:44-108`, `:110-179`, `:729-730`, `:879` (insert before), `:976-979`,
  `:1030-1032`, `:1353`, `:1355-1357`
- Test: `backend/tests/test_pages_tools.py`

The line numbers are those of `main` at `51b67d5`. If main has moved since 51b67d5, find each
README/CONTRACT spot by its heading or text, not by line number.

**Interfaces:**
- Consumes: T01 `REPO_ROOT`; T06 moved names; T07 and T08 `BrowserEngine` signatures and reply
  keys; T17 the four `client.js` branches; T28 workflow name `Publish browser edition`.
- Produces: the README section text = the spec 9.6 block verbatim (without the `> ` quote
  marks), under `## Public site (browser edition)` (anchor `#public-site-browser-edition`,
  Contents entry 15; Render 16, Security notes 17, Known limitations 18). It also produces
  `docs/CONTRACT.md` `### 4.3 Browser edition (public site)`. T35 renumbers the Contents.
  Nothing new mentions `onrender` or `render.yaml`.

Spec: 9.6, 11.4 (README first lines), 14 (README and CONTRACT items), D8.

- [ ] **Step 1: Write the failing tests** at the end of `backend/tests/test_pages_tools.py`.
  Constants: `README = REPO_ROOT / "README.md"`, `CONTRACT = REPO_ROOT / "docs/CONTRACT.md"`,
  `SPEC = REPO_ROOT / "docs/superpowers/specs/2026-12-15-browser-edition-design.md"`. Read every
  file with `.read_text(encoding="utf-8").replace("\r\n", "\n")`.
  - Helper `spec_readme_block() -> str`: the lines after the line that starts with
    `### 9.6 README wording to add`, skipping the one blank line. Take the run of lines that start
    with `>`, then stop. Map `>` to `""` and `> x` to `x`. Join with `"\n"`.
  - Helper `readme_section(title: str) -> str`: the lines after `## {title}` up to the next line
    equal to `---`. Join them and `.strip("\n")`.
  - `test_readme_public_site_section_is_the_spec_text`:
    `readme_section("Public site (browser edition)") == spec_readme_block()`;
    `text.count("\n## Public site (browser edition)\n") == 1`;
    `"15. [Public site (browser edition)](#public-site-browser-edition)" in text`.
  - `test_readme_top_lines_drop_the_wake_up_clause`: `lines = text.split("\n")`;
    `"wakes up" not in "\n".join(lines[:8])`;
    `lines[3] == "(sign in with the account your administrator gave you)."`.
  - `test_contract_names_the_browser_edition_interfaces`: each of `class BrowserEngine`,
    `backend/browser/dispatch.py`, `upload_rules`, `report_rules` is in the text;
    `m = re.search(r"^### 4\.3 ", text, re.M)` is not None, and
    `m.start() < text.index("\n## 5. PDF")`.
- [ ] **Step 2: Run them and check that they fail.**
  Run: `python -m pytest backend/tests/test_pages_tools.py -q -k "readme or contract"`
  Expected: 3 FAIL (the section, the new line 4 and `### 4.3` do not exist yet).
- [ ] **Step 3: Edit `README.md`.**
  - `:3-5`: keep line 3. Lines 4-5 become one line:
    `(sign in with the account your administrator gave you).`
  - `:31-47` (Contents): insert `15. [Public site (browser edition)](#public-site-browser-edition)`
    before the Render entry, and renumber Render 16, Security notes 17, Known limitations 18.
  - `:179-185` (One-time use, scoped to the local app): after the first paragraph, add this
    paragraph: `This section describes the app run by a server (on your own computer or on
    Databricks). On the public site the workbook is read inside your browser tab instead, and
    each tab keeps its own workbook: see [Public site (browser edition)](#public-site-browser-edition).`
  - Before `:1354` (`## Deploying to Render (public link)`): insert
    `## Public site (browser edition)`, a blank line, the spec 9.6 block without the quote marks,
    a blank line, `---` and a blank line.
  - After the **Password.** bullet (`:1397-1401`), add this bullet:
    `- **Public site (browser edition).** There the sign-in page is a gate, not a lock: the
    password check runs in the page and the password's hash is public, so use a password made only
    for that site. Nothing is behind the gate, because the workbook is read inside the browser tab
    and never sent anywhere. Sign-in limits apply per tab (5 failed sign-ins in 5 minutes for a
    username), and a sign-in lasts while a tab of the site stays open, with the same 60-minute
    idle sign-out. See [Public site (browser edition)](#public-site-browser-edition).`
  - `:1505` (scoped to the local app): `- **Use one tab at a time.**` becomes
    `- **Use one tab at a time** (app run by a server; on the public site each tab keeps its own
    workbook).` The rest of the bullet is unchanged.
- [ ] **Step 4: Edit `docs/CONTRACT.md`.** Keep its style. Mention nothing about Render.
  - §1 layout (`:44-108`), one line each, with the owner tag in brackets. [API]:
    `.github/workflows/pages.yml`, `backend/api/upload_rules.py`, `backend/api/report_rules.py`,
    `backend/browser/dispatch.py` (public site only), `tools/pages/`, and in `tests/` the files
    `test_browser_dispatch.py`, `test_browser_messages.py`, `test_pages_tools.py`. [FRONTEND]:
    `frontend/src/engine/`, `frontend/vite.pages.config.js`, `frontend/src/styles/fonts.css` with
    `src/assets/fonts/` (self-hosted sign-in fonts, OFL).
  - §1, the sentence that lists what `.gitignore` excludes (just before `## 2. Module
    interfaces`): it becomes "Reports, office files, archives, mail files and browser-edition
    outputs are never committed; see `.gitignore`."
  - §2 (`:110-179`): after the `backend/api/services.py` entry, add a `# backend/api/upload_rules.py`
    and `# backend/api/report_rules.py` comment that lists the moved names of T06 and says
    "move only; re-exported under the same names". Add the `class BrowserEngine` block of the T07
    and T08 Interfaces: signatures, the reply-dict keys, and "never raises; never imported by the
    server".
  - §4.1 (`:729-730`): after the "session cookie belongs to the browser" bullet, add: `On the
    public site (4.3) tabs are independent: each tab has its own engine and workbook, and opening
    another tab never closes one.`
  - Directly before `:879` (`## 5. PDF (PDF owner)`), insert
    `### 4.3 Browser edition (public site)`, its bullets and one blank line. Use one bullet per
    point, each citing the design spec section:
    - where it runs (spec 3, 4.1, 4.2): Pyodide 314.0.8, a module worker from a `blob:` bootstrap,
      and the unchanged core;
    - the transport (spec 4.3): the four `client.js` branches behind
      `import.meta.env.MODE === 'pages'`. `browserServer.js` answers every `/api` call as a
      `Response` with the server's statuses and messages, copied in `serverMessages.js` and
      checked by `test_browser_messages.py`;
    - sign-in (spec 4.4, 9.1): `gate.json` `{"v": 1, "hash": <scrypt hash>}`, username `admin`,
      a per-tab lockout of 5 failures in 5 minutes per normalised username. It is a gate, not a
      lock;
    - the marker and tabs (spec 4.4, 9.2): `sessionStorage` key `fmea-genco.signin` (root) or
      `fmea-genco-try.signin` (test copy), value `{"v": 1, "at": <epoch ms>}`, and a
      `BroadcastChannel` of the same name. A 60-minute idle limit, checked every 60 s and on
      `visibilitychange`. No other storage;
    - the engine's lifecycle (spec 4.2, 8): the worker is replaced after Remove, Finish, Upload
      another, sign-out and the idle wipe if it received workbook bytes. A crash restarts it with
      the generic 500. A start slower than 180 s shows "The workspace could not be prepared";
    - the PDF and email (spec 4.3, 6 rows 20–25): one Blob and one object URL per (epoch,
      pdfVersion), revoked at every reset; the download URL is revoked after 30 s. Email answers
      501 with `outlook_email: false`. `/api/health` answers 404 "Not found.";
    - the differences from the server: design spec section 6;
    - the shared origin (spec 9.4): publish only trusted apps under the account, and never
      create a user-site repository named `easa-26.github.io` (its root could register a service
      worker that controls `/FMEA-Genco/`);
    - publishing (spec 7.1, 7.2, 7.4): `pages.yml` publishes to `gh-pages` only after the tests,
      the parity check and the data guard pass. Old program files are kept for 7 days.
  - §6 (`:976-979`): add a bullet after the first one. The Pages build uses
    `vite.pages.config.js` with `--mode pages` and writes `frontend/dist-pages/` (ignored by git).
    The base `/FMEA-Genco/` or `/FMEA-Genco/try/` comes from `FMEA_PAGES_BASE`. It uses an ES
    worker and `assetsInlineLimit: 0`, and adds the exact CSP meta of the Global Constraints,
    referrer `same-origin` and robots `noindex`. Browser-edition code exists only behind
    `import.meta.env.MODE === 'pages'`. `check_default_build.py` keeps it out of `frontend/dist`,
    and `vite.config.js` is unchanged.
  - §6 (`:1030-1032`): "loaded from Google Fonts in index.html" becomes "self-hosted
    (`src/styles/fonts.css`, `src/assets/fonts/`, imported by `main.jsx` before
    `login-blueprint.css`) in every build".
  - §7 (`:1353`, the "Tie the report to the page" row): add to the "Current behaviour" cell: `On the public site (4.3) each tab has its
    own engine and report, so this cannot happen there.`
  - Change log (`:1355-1357`): a new first entry, dated the day of this commit:
    `**<YYYY-MM-DD> — Browser edition on the public link.**` It says this was a user request, names
    the design spec file and lists the changes above by section (1, 2, 4.1, 4.3, 6, 7).
- [ ] **Step 5: Run the tests and check that they pass.**
  Run: `python -m pytest backend/tests/test_pages_tools.py -q -k "readme or contract"`, then
  `python -m pytest backend/tests -q`
  Expected: all PASS.
- [ ] **Step 6: Commit:** `README.md docs/CONTRACT.md backend/tests/test_pages_tools.py` —
  `docs: public site (browser edition) in README and CONTRACT`. Do not push: T34 pushes.

### Task 34: Switch-over (D8, 11.4)

**Files:**
- Modify: `.github/workflows/pages.yml` (the `on: push: branches` list becomes `main` only)
- Test: `backend/tests/test_pages_tools.py` (`test_workflow_triggers_only_main_and_feature_push`
  becomes `test_workflow_triggers_only_main_push`)
- `<project>`: the merge commit on `main` (one uninterrupted sequence). Local only, and only if T03
  was done: `<common-dir>/hooks/fmea_data_guard.py` is refreshed.

**Interfaces:**
- Consumes: T28's workflow and its trigger test; T19 `check_default_build.py`; T01
  `check_data_guard.py git`; T22 (a root publish deletes `try/` as a whole); T31 Step 6 and
  Step 8 (the `gh` and `curl` checks); T32's accepted result; T33's commit; T03
  `install_git_hooks.py` (only if done).
- Produces: `main` at the merge commit
  `Merge feature/browser-edition: browser edition on the public link`. The root
  `https://easa-26.github.io/FMEA-Genco/` serves the app, and `/try/` is gone. The workflow runs
  only on pushes to `main`. `<worktree>` is removed; the branch stays.

Runs: `<worktree>` (trigger removal, merge of `main`, tests), then `<project>` on `main` (merge
and push only), then GitHub. Spec: 11.4, 7.4 ("At switch-over"), D7, D8.

- [ ] **Step 1: Ask the user** (only after T32 passed in both browsers and T33 is committed; 13e
  memory only: the manual budgets never gate) — "Acceptance passed. May I switch the
  public link to the browser edition now? I merge feature/browser-edition into main; GitHub then
  publishes the app at https://easa-26.github.io/FMEA-Genco/ and removes the /try/ copy. Render
  stays as a spare until you decide to switch it off." Stop until they answer.
- [ ] **Step 2: Write the failing test.** In `backend/tests/test_pages_tools.py`, rename
  `test_workflow_triggers_only_main_and_feature_push` to `test_workflow_triggers_only_main_push`.
  Keep `text.count("\non:") == 1` and the checks for the forbidden triggers. Replace the expected
  string with `"\non:\n  push:\n    branches:\n      - main\n\n" in text`, and add
  `assert "feature/browser-edition" not in text` (`BASE_EXPR` and `TARGET_EXPR` test only
  `github.ref_name == 'main'`, so no other workflow line names the branch).
  Run: `python -m pytest backend/tests/test_pages_tools.py -q -k workflow`
  Expected: FAIL in `test_workflow_triggers_only_main_push` (the feature trigger is still there).
- [ ] **Step 3: Remove the trigger.** In `.github/workflows/pages.yml`, remove
  `feature/browser-edition` from `on: push: branches`. Change nothing else; the branch-to-base
  mapping stays (spec 11.4 step 1).
  Run: `python -m pytest backend/tests/test_pages_tools.py -q -k workflow`
  Expected: PASS. Commit: stage the two files, scan = `0`, then
  `ci(pages): publish only from main after the switch-over` + trailer.
- [ ] **Step 4: Merge `main` into the branch, in `<worktree>`.**
  Run `git -C <worktree> merge --no-ff --no-commit main`. If it prints `Already up to date.`, skip
  to Step 5. Otherwise resolve any conflict here, never in `<project>`. Write `<scratch>/msg.txt`
  (`Merge main into feature/browser-edition before the switch-over` + trailer), run the scan in
  `<worktree>` (it must print `0`) and `git -C <worktree> commit -F <scratch>/msg.txt`.
- [ ] **Step 5: Pre-merge checks in `<worktree>`.**
  - From `frontend/`, run the rebuild command of the Global Constraints. Then
    `git -C <worktree> status --porcelain frontend/dist` prints nothing. If it prints anything:
    stage `frontend/dist`, scan, commit
    `build(frontend): rebuild frontend/dist after merging main` + trailer, and repeat this check.
    A current `frontend/dist` also means `start-app.bat` in `<project>` finds nothing to rebuild
    that the auto-commit hook could pick up.
  - `python tools/pages/check_default_build.py` exits 0.
  - `python -I tools/pages/check_data_guard.py git` prints `Data guard: OK (git)`.
  - `python -m pytest backend/tests -q` and `node --test "tools/pages/unit/*.test.mjs"` pass.
  - `git -C <worktree> push origin feature/browser-edition`. With the trigger removed, this push
    runs no workflow: the `headSha` of
    `gh run list --branch feature/browser-edition --limit 1 --json headSha` differs from
    `git -C <worktree> rev-parse HEAD`.
- [ ] **Step 6: Merge and push in `<project>`: one uninterrupted sequence in a single reply** (one
  Bash call, chained with `&&`). Every check is a command that fails, so the merge and the push
  run only when every earlier check passed:
  1. `git -C <project> fetch origin main`, then
     `test "$(git -C <project> rev-parse main)" = "$(git -C <project> rev-parse origin/main)"`;
  2. `test -z "$(git -C <project> status --porcelain)"` (untracked files count too: the hook's
     `git add -A` would sweep them into a commit after the merge, and `git merge` refuses to
     overwrite them);
  3. `git -C <project> merge-base --is-ancestor main feature/browser-edition` (if it fails:
     stop and go back to Step 4);
  4. write `<scratch>/msg.txt`
     (`Merge feature/browser-edition: browser edition on the public link` + trailer), then
     `test "$(cd <project> && python -I -c "<T01 scan>" "<terms>" "<scratch>/msg.txt")" = 0`
     (`<T01 scan>` is the `-c` code of the scan in T01's commit step; nothing is staged, so it
     counts the message);
  5. `git -C <project> merge --no-ff -F <scratch>/msg.txt feature/browser-edition`;
  6. `git -C <project> push origin main`.
  If check 2 fails: change nothing, show the user the list from
  `git -C <project> status --porcelain`, and **Ask the user** — "The project folder has changed
  or new files that are not committed (the list above). I stopped before the merge and changed
  nothing. Please move them out of the project folder, or tell me what to do with them, and tell
  me when it is done." Stop until they answer, then run this step again.
  If the merge fails, run `git -C <project> merge --abort`, then stop and report. If the push
  fails, stop and report; never force.
- [ ] **Step 7: Read-only checks in `<project>`.**
  - `python -m pytest backend/tests -q` passes.
  - `python -I tools/pages/check_data_guard.py git` prints `Data guard: OK (git)`.
  - `git -C <project> status --porcelain --untracked-files=no` prints nothing.
- [ ] **Step 8: Watch the run on `main` and check the live root** (as T31 Step 6 and Step 8).
  - `gh run list --branch main --limit 1 --json databaseId,headSha,status,conclusion` shows the
    run whose `headSha` equals `git -C <project> rev-parse main`. Once it is `completed`, the jobs
    query prints `verify	success` and `publish	success`, and the publish job has `0` warning
    annotations.
  - After about 10 minutes:
    `curl -s https://easa-26.github.io/FMEA-Genco/ | grep -c "Content-Security-Policy"` prints
    `1` or more, and the same page with `grep -c "onrender.com"` prints `0`.
  - `curl -s -o /dev/null -w "%{http_code}\n" https://easa-26.github.io/FMEA-Genco/try/` prints
    `404`.
  - The T31 `gate.json` check against `https://easa-26.github.io/FMEA-Genco/gate.json` prints
    `shape OK`.
- [ ] **Step 9: Ask the user** — "The public link now runs the browser edition. Please open
  https://easa-26.github.io/FMEA-Genco/ in Chrome, sign in with the site password, upload a
  workbook and open the preview. Does it work?" Stop until they answer. If it does not, report
  the symptom and offer the spec 11.6 rollback ("While Render still exists"). Do it only with
  the user's yes.
- [ ] **Step 10: Refresh the safety net (only if T03 was done).**
  **Conditional on item 13d — do this step only if the user has said yes (Task 3 was done).**
  Find the T04 commit with
  `git -C <project> log --format=%H --diff-filter=A -1 -- tools/pages/check_data_guard.py`. If
  `git -C <project> diff --quiet <that commit> HEAD -- tools/pages/check_data_guard.py` exits
  1, run `python tools/pages/install_git_hooks.py` with cwd `<project>`. Then
  `python -I -c "import filecmp,sys; print(filecmp.cmp(sys.argv[1], sys.argv[2], shallow=False))" "<common-dir>/hooks/fmea_data_guard.py" "<project>/tools/pages/check_data_guard.py"`
  prints `True`.
- [ ] **Step 11: Remove the feature worktree.** Run `git -C <project> worktree remove <worktree>`;
  the branch stays. If git refuses because of untracked files, show
  `git -C <worktree> status --short` to the user and ask before using `--force`.

### Task 35: Render off (D3, 11.5)

**Files:**
- Delete: `render.yaml`
- Modify: `README.md`: the section `## Deploying to Render (public link)` with the `---` line after
  it, its Contents entry, and the `render.yaml` line of "Project structure". Find each one by its
  text, because T33 moved the line numbers.
- Modify: `docs/CONTRACT.md:50` (the `render.yaml` layout line)
- The `.gitignore` line `!/render.yaml` stays (the spec lists no change there).
- Test: the existing suite and a grep check, run in `<tmpwt>`

**Interfaces:**
- Consumes: T34 (`main` holds the browser edition); T33's Contents numbering (15 Public site,
  16 Render, 17 Security notes, 18 Known limitations).
- Produces: `main` with no Render references. The Contents read 15 Public site, 16 Security
  notes, 17 Known limitations.

Runs: the Render dashboard (the user), `<tmpwt>` on `chore/render-off` (change and tests), then
`<project>` on `main` (fast-forward and push only). Start only after T34, when the user raises it
or after they have used the browser edition for a while. Spec: 11.5, D3, 14 ("Later").

- [ ] **Step 1: Ask the user** — "Are you satisfied with the browser edition? If yes, please
  delete the Render service yourself: Render dashboard → fmea-genco → Settings → Delete Web
  Service. Tell me when it is done, and I will remove the Render references from the
  repository." Stop until they answer. On no, stop: Render stays as the spare.
- [ ] **Step 2: Create `<tmpwt>`** with
  `git -C <project> worktree add -b chore/render-off <tmpwt> main`. `<tmpwt>` is a new folder
  outside the project folder and outside any cloud-synced folder.
- [ ] **Step 3: Run the check that must fail first.**
  Run: `grep -n "onrender\|render.yaml" README.md docs/CONTRACT.md` (cwd `<tmpwt>`)
  Expected: it prints the README structure line, the lines of the Render section and
  `docs/CONTRACT.md:50`.
- [ ] **Step 4: Remove the references.**
  - `git -C <tmpwt> rm -q render.yaml`.
  - `README.md`: delete everything from `## Deploying to Render (public link)` to the blank line
    after its closing `---` (spec 11.5). Then delete the Contents entry
    `16. [Deploying to Render (public link)](#deploying-to-render-public-link)` and renumber
    `16. [Security notes]` and `17. [Known limitations]`. Delete the "Project structure" line
    that starts with `render.yaml`.
  - `docs/CONTRACT.md`: delete the layout line that starts with `render.yaml`.
- [ ] **Step 5: Run the checks and check that they pass** (cwd `<tmpwt>`).
  - `grep -n "onrender\|render.yaml" README.md docs/CONTRACT.md` prints nothing.
  - `grep -n "^1[5-8]\. \[" README.md` prints exactly `15. [Public site (browser edition)]…`,
    `16. [Security notes]…` and `17. [Known limitations]…`.
  - `python -m pytest backend/tests -q` passes; T33's README tests still pass.
  - `python -I tools/pages/check_data_guard.py git` prints `Data guard: OK (git)`.
- [ ] **Step 6: Commit in `<tmpwt>`.** `render.yaml` is already staged by `git rm`; stage
  `README.md` and `docs/CONTRACT.md`. Write the message and run the scan (it must print `0`).
  Commit: `chore: remove Render references after the service was deleted` + trailer.
- [ ] **Step 7: Fast-forward and push in `<project>`: one uninterrupted sequence in a single
  reply** (one Bash call, chained with `&&`, so the push runs only when the earlier commands
  passed):
  `test -z "$(git -C <project> status --porcelain)" &&`
  `git -C <project> merge --ff-only chore/render-off &&`
  `git -C <project> push origin main`.
  If the `test` fails (changed or untracked files in `<project>`), change nothing and do what
  T34 Step 6 says for a failed check 2.
  If the fast-forward is refused because `main` moved, change nothing in `<project>`. Run
  `git -C <tmpwt> rebase main` instead, repeat Step 5, and retry this step. If the push fails,
  stop and report; never force.
- [ ] **Step 8: Check the run and the site.**
  - `gh run list --branch main --limit 1 --json databaseId,headSha,status,conclusion`: the run
    whose `headSha` equals `git -C <project> rev-parse main` ends `completed` with `conclusion`
    `success`. A documentation-only push publishes nothing new, apart from pruning (spec 7.4).
  - `curl -s https://easa-26.github.io/FMEA-Genco/ | grep -c "Content-Security-Policy"` prints
    `1` or more.
- [ ] **Step 9: Clean up.** Run `git -C <project> worktree remove <tmpwt>`, then
  `git -C <project> branch -d chore/render-off`. Report to the user that Render is no longer
  mentioned in the repository.
