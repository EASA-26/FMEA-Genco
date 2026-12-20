"""Tests for the browser-edition tools in ``tools/pages/`` (spec 10.2).

This file also holds the shared helpers later tasks reuse: ``REPO_ROOT``,
``load_tool``, ``git``, ``make_repo``, ``GUARD``, ``guard``, ``run_guard`` and
``ignored_paths``. Workbooks are SYNTHETIC only (``clean_workbook_bytes``).
"""

from __future__ import annotations

import contextlib
import hashlib
import http.client
import threading
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

from backend.settings import PROJECT_ROOT

REPO_ROOT = PROJECT_ROOT


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=check)


def make_repo(tmp_path: Path) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.name", "SYNTHETIC")
    git(tmp_path, "config", "user.email", "synthetic@example.invalid")
    git(tmp_path, "config", "core.autocrlf", "false")
    return tmp_path


def load_tool(relpath: str) -> types.ModuleType:
    name = "pages_tool_" + Path(relpath).stem
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "tools" / "pages" / relpath)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


GUARD = REPO_ROOT / "tools" / "pages" / "check_data_guard.py"
guard = load_tool("check_data_guard.py")


def run_guard(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", str(GUARD), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
    )


def ignored_paths(paths: list[str]) -> set[str]:
    """Batch form of ``git check-ignore --no-index -q <path>`` (read-only)."""
    result = subprocess.run(
        ["git", "check-ignore", "--no-index", "--stdin", "-z"],
        cwd=REPO_ROOT,
        input="\0".join(paths).encode("utf-8"),
        capture_output=True,
        check=False,
    )
    return {p for p in result.stdout.decode("utf-8").split("\0") if p}


PLAIN = b"plain text\n"

SIGNATURE_SAMPLES: dict[str, bytes] = {
    "pdf-at-500": b"x" * 500 + bytes.fromhex("255044462d") + b"1.7\n",
    "zip-start": bytes.fromhex("504b0304") + bytes(26),
    "zip-end-record": b"y" * 100 + bytes.fromhex("504b0506") + bytes(18),
    **{
        kind: bytes.fromhex(h) + bytes(8)
        for kind, h in {
            "ole2": "d0cf11e0a1b11ae1",
            "gzip": "1f8b",
            "7z": "377abcaf271c",
            "rar": "526172211a07",
            "xz": "fd377a585a00",
            "bzip2": "425a68",
            "rtf": "7b5c727466",
        }.items()
    },
}


@pytest.mark.parametrize("ext", guard.FORBIDDEN_EXTENSIONS)
def test_each_forbidden_extension_is_refused(ext):
    assert len(guard.FORBIDDEN_EXTENSIONS) == 30
    assert guard.forbidden_type(f"backend/probe{ext}", PLAIN) is not None


def test_extension_check_ignores_case():
    for path in ("notes/REPORT.PDF", "Data.XLSX", "Plan.Xlsm"):
        assert guard.forbidden_type(path, PLAIN) is not None
    assert guard.forbidden_type("notes.txt", PLAIN) is None


@pytest.mark.parametrize("kind", sorted(SIGNATURE_SAMPLES))
def test_each_content_signature_is_caught_in_a_txt_file(kind):
    assert guard.forbidden_type("notes.txt", SIGNATURE_SAMPLES[kind]) is not None


def test_design_pdfs_pass_only_with_their_pinned_content():
    assert len(guard.REPO_ALLOWLIST) == 2
    for rel in guard.REPO_ALLOWLIST:
        assert guard.check_repo_file(rel, (REPO_ROOT / rel).read_bytes()) == []
        assert guard.check_repo_file(rel, b"%" + b"PDF-1.7 SYNTHETIC\n") != []


def test_synthetic_fixture_name_is_not_allowlisted(clean_workbook_bytes):
    path = "backend/tests/fixtures/SYNTHETIC_x.xlsx"
    assert guard.check_repo_file(path, clean_workbook_bytes) != []


@pytest.mark.parametrize(
    "path,allowed",
    [
        ("frontend/public/robots.txt", False),
        ("frontend/public/favicon.svg", True),
        ("frontend/dist/assets/a.js", True),
        ("frontend/dist/assets/a.map", False),
        ("frontend/dist/other.html", False),
        ("docs/shot.png", False),
        ("frontend/src/assets/a.png", True),
    ],
)
def test_path_rules(path, allowed):
    assert (guard.path_rule(path) is None) == allowed


def test_tracked_tree_passes():
    assert guard.check_git(REPO_ROOT, None) == []


def test_staged_mode_refuses_a_renamed_workbook(tmp_path, clean_workbook_bytes):
    repo = make_repo(tmp_path / "repo")
    (repo / "readme.txt").write_bytes(b"SYNTHETIC\n")
    git(repo, "add", "readme.txt")
    ok = run_guard(repo, "staged")
    assert ok.returncode == 0
    assert ok.stdout.strip().splitlines()[-1] == "Data guard: OK (staged)"

    (repo / "notes.txt").write_bytes(clean_workbook_bytes)
    git(repo, "add", "notes.txt")
    bad = run_guard(repo, "staged")
    lines = bad.stdout.strip().splitlines()
    assert bad.returncode == 1
    assert any(line.startswith("notes.txt: ") for line in lines)
    assert lines[-1] == "Data guard: 1 problem(s). Nothing may be committed or published."


def _commit(repo: Path, name: str, data: bytes, message: str) -> None:
    (repo / name).write_bytes(data)
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", message)


def _delete_commit(repo: Path, name: str, message: str) -> None:
    git(repo, "rm", "-q", name)
    git(repo, "commit", "-q", "-m", message)


def test_git_range_catches_a_workbook_added_and_deleted(tmp_path, clean_workbook_bytes):
    repo = make_repo(tmp_path / "repo")
    _commit(repo, "readme.txt", b"SYNTHETIC\n", "base")
    base = git(repo, "rev-parse", "HEAD").stdout.decode().strip()
    _commit(repo, "data.txt", clean_workbook_bytes, "add")
    _delete_commit(repo, "data.txt", "remove")

    assert guard.check_git(repo, None) == []
    found = guard.check_git(repo, f"{base}..HEAD")
    assert len(found) == 1
    assert found[0].startswith("data.txt: ")
    assert run_guard(repo, "git", "--range", f"{base}..HEAD").returncode == 1


def test_git_range_from_zeros_checks_every_reachable_commit(tmp_path, clean_workbook_bytes):
    repo = make_repo(tmp_path / "repo")
    _commit(repo, "data.txt", clean_workbook_bytes, "add")
    _delete_commit(repo, "data.txt", "remove")
    _commit(repo, "readme.txt", b"SYNTHETIC\n", "readme")

    assert guard.check_git(repo, "0" * 40 + "..HEAD") != []
    assert guard.check_git(repo, "1" * 40 + "..HEAD") != []
    assert guard.check_git(repo, "HEAD~1..HEAD") == []


def test_gitignore_ignores_every_forbidden_extension():
    probes = [f"backend/probe{ext}" for ext in guard.FORBIDDEN_EXTENSIONS]
    assert ignored_paths(probes) == set(probes)


def test_gitignore_block_lists_only_forbidden_extensions():
    text = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").replace("\r\n", "\n")
    marker = "# Never committed: reports, office files, archives, mail files and browser-edition outputs."
    assert marker in text
    block = text.split(marker, 1)[1]
    exts = re.findall(r"^\*(\.[0-9a-z]+)$", block, re.M)
    assert exts
    assert set(exts) <= set(guard.FORBIDDEN_EXTENSIONS)


@pytest.mark.parametrize(
    "path",
    [
        ".env.local",
        "frontend/.env.pages.local",
        ".venv-server/x",
        ".venv-browser/x",
        "frontend/dist-pages/index.html",
        ".engine-cache/x",
        ".parity-out/x",
        "fmea-core-0.json",
        "fmea-assets-0.json",
        "engine-paths.json",
        "fmea-lock.json",
        "tools/pages/e2e/test-results/x",
        "tools/pages/e2e/playwright-report/x",
        "tools/pages/e2e/blob-report/x",
        "notes.json",
        "shot.png",
        ".claude/hooks/x",
        ".claude/settings.local.json",
    ],
)
def test_gitignore_ignores_outputs_and_root_drops(path):
    assert ignored_paths([path]) == {path}


NEW_FILES = [
    ".github/workflows/pages.yml",
    "backend/api/upload_rules.py",
    "backend/api/report_rules.py",
    "backend/browser/__init__.py",
    "backend/browser/dispatch.py",
    "backend/tests/test_browser_dispatch.py",
    "backend/tests/test_browser_messages.py",
    "backend/tests/test_pages_tools.py",
    "frontend/src/engine/browserServer.js",
    "frontend/src/engine/engineHost.js",
    "frontend/src/engine/engine.worker.js",
    "frontend/src/engine/buildInputs.js",
    "frontend/src/engine/installCore.js",
    "frontend/src/engine/gate.js",
    "frontend/src/engine/serverMessages.js",
    "frontend/src/styles/fonts.css",
    "frontend/src/assets/fonts/x.woff2",
    "frontend/src/assets/fonts/OFL-BarlowCondensed.txt",
    "frontend/vite.pages.config.js",
    "tools/pages/fetch_engine.py",
    "tools/pages/build_core_bundle.py",
    "tools/pages/assemble_site.py",
    "tools/pages/check_data_guard.py",
    "tools/pages/check_password_hash.py",
    "tools/pages/publish_gh_pages.py",
    "tools/pages/check_default_build.py",
    "tools/pages/install_git_hooks.py",
    "tools/pages/serve_site.py",
    "tools/pages/make_large_workbook.py",
    "tools/pages/engine-manifest.json",
    "tools/pages/parity/native_outputs.py",
    "tools/pages/parity/run_parity.mjs",
    "tools/pages/parity/compare.py",
    "tools/pages/unit/gate.test.mjs",
    "tools/pages/unit/fakes.mjs",
    "tools/pages/unit/gate-vectors.json",
    "tools/pages/e2e/package.json",
    "tools/pages/e2e/package-lock.json",
    "tools/pages/e2e/playwright.config.js",
    "tools/pages/e2e/logging_proxy.py",
    "tools/pages/e2e/background-hosts.json",
    "tools/pages/e2e/tests/01-signin.spec.js",
    "tools/pages/e2e/tests/fixtures.js",
    "tools/pages/e2e/tests/global-setup.js",
]


def test_gitignore_keeps_tracked_and_new_files_addable():
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPO_ROOT, capture_output=True, check=True
    ).stdout.decode("utf-8")
    tracked = [p for p in out.split("\0") if p]
    assert ignored_paths(tracked + NEW_FILES) == set()


def test_new_tool_and_test_files_pass_the_guard():
    out = subprocess.run(
        ["git", "ls-files", "--others", "--exclude-standard", "-z"],
        cwd=REPO_ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    untracked = [p for p in out.split("\0") if p]
    if not untracked:
        pytest.skip("no untracked files to check")
    problems: dict[str, list[str]] = {}
    for path in untracked:
        data = (REPO_ROOT / path).read_bytes()
        if b"\0" not in data:
            data = data.replace(b"\r\n", b"\n")
        found = guard.check_repo_file(path, data)
        if found:
            problems[path] = found
    assert problems == {}


# ---------------------------------------------------------------- Task 2: site and gh-pages modes

ENGINE_NAMES = (
    "pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip",
    "synthetic_a-1.0-py3-none-any.whl", "synthetic_b-1.0-py3-none-any.whl",
    *(f"synthetic-{i}.txt" for i in range(8)),
)
LOCK = b'{"info":{},"packages":{}}'
FAKE_PDF = b"%" + b"PDF-1.7 SYNTHETIC"


def write_named(site: Path, stem: str, obj: dict) -> Path:
    data = guard.canonical_json(obj)
    path = site / "engine" / f"{stem}-{hashlib.sha256(data).hexdigest()[:12]}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def make_site(tmp_path: Path) -> tuple[Path, dict]:
    site = tmp_path / "site"
    contents = {n: f"SYNTHETIC engine file {n}\n".encode() for n in ENGINE_NAMES}
    manifest = {
        "v": 1,
        "pyodide": "314.0.8",
        "files": [
            {"name": n, "source": "synthetic", "sha256": hashlib.sha256(contents[n]).hexdigest()}
            for n in sorted(contents)
        ],
    }
    site.mkdir(parents=True)
    (site / "index.html").write_bytes(b"<!doctype html><title>SYNTHETIC</title>\n")
    (site / "favicon.svg").write_bytes(b"<svg xmlns='http://www.w3.org/2000/svg'/>\n")
    (site / ".nojekyll").write_bytes(b"")
    (site / "gate.json").write_bytes(b'{"v": 1, "hash": "SYNTHETIC-not-a-hash"}')
    (site / "assets").mkdir()
    (site / "assets" / "index-SYNTHETIC.js").write_bytes(b"// SYNTHETIC\n")
    write_named(site, "fmea-core", {"v": 1, "files": {"backend/__init__.py": ""}, "binary": {}})
    write_named(site, "fmea-assets", {
        "v": 1, "files": {"backend/assets/fonts/LICENSE-LiberationFonts.txt": "SYNTHETIC"}, "binary": {},
    })
    folder = site / "engine" / guard.engine_folder_name(manifest, LOCK)
    folder.mkdir()
    for name, data in contents.items():
        (folder / name).write_bytes(data)
    (folder / "fmea-lock.json").write_bytes(LOCK)
    return site, manifest


_PAGES_TEMPLATES: dict[str, Path] = {}


def _build_pages_with_try(repo_dir: Path, site: Path) -> Path:
    repo = make_repo(repo_dir)
    forwarder = b"<!-- SYNTHETIC forwarder -->\n"
    (repo / "index.html").write_bytes(forwarder)
    (repo / "404.html").write_bytes(forwarder)
    (repo / ".nojekyll").write_bytes(b"")
    shutil.copytree(site, repo / "try")
    (repo / "try" / "retention.json").write_bytes(b"{}\n")
    paths = [p.relative_to(repo).as_posix() for p in repo.rglob("*") if p.is_file() and ".git" not in p.relative_to(repo).parts[:1]]
    git(repo, "add", "--", *paths)
    return repo


def pages_with_try(tmp_path: Path, site: Path) -> Path:
    """The forwarder root with a try/ site, every file staged.

    The repository is built once per site content and copied (.git included) for
    each test, because every git process costs seconds on this PC.
    """
    key = hashlib.sha256(json.dumps(guard.tree_hashes(site), sort_keys=True).encode()).hexdigest()
    template = _PAGES_TEMPLATES.get(key)
    if template is None:
        import atexit
        import tempfile

        holder = Path(tempfile.mkdtemp(prefix="fmea-test-template-"))
        atexit.register(shutil.rmtree, holder, True)
        template = _build_pages_with_try(holder / "gh", site)
        # Fewer files make each copy cheaper: pack the loose objects, drop the sample hooks.
        git(template, "gc", "-q", "--prune=now")
        shutil.rmtree(template / ".git" / "hooks", ignore_errors=True)
        _PAGES_TEMPLATES[key] = template
    return shutil.copytree(template, tmp_path / "gh")


def stage(repo: Path, relpath: str, data: bytes) -> None:
    path = repo / relpath
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    git(repo, "add", "--", relpath)


def fails(problems: list[str], path: str) -> bool:
    return any(line.startswith(path + ": ") for line in problems)


def manifest_file(tmp_path: Path, manifest: dict) -> Path:
    mf = tmp_path / "m.json"
    mf.write_text(json.dumps(manifest), encoding="utf-8")
    return mf


def engine_of(site: Path) -> str:
    return next(p.name for p in (site / "engine").iterdir() if p.is_dir())


def test_site_accepts_an_assembled_tree(tmp_path):
    site, m = make_site(tmp_path)
    assert guard.check_site(site, m) == []
    done = run_guard(tmp_path, "site", str(site), "--manifest", str(manifest_file(tmp_path, m)))
    assert done.returncode == 0, done.stdout
    assert done.stdout.splitlines()[-1] == "Data guard: OK (site)"


@pytest.mark.parametrize(
    "rel", ["notes.txt", "assets/a.map", "engine/extra.json",
            "engine/{engine}/micropip-0.0.0-py3-none-any.whl"],
)
def test_site_refuses_unlisted_paths(tmp_path, rel):
    site, m = make_site(tmp_path)
    rel = rel.format(engine=engine_of(site))
    (site / rel).parent.mkdir(parents=True, exist_ok=True)
    (site / rel).write_bytes(b"SYNTHETIC\n")
    assert fails(guard.check_site(site, m), rel)


def test_site_refuses_engine_file_with_wrong_sha256(tmp_path):
    site, m = make_site(tmp_path)
    rel = f"engine/{engine_of(site)}/pyodide.mjs"
    (site / rel).write_bytes(b"SYNTHETIC other\n")
    assert fails(guard.check_site(site, m), rel)


def test_site_refuses_names_not_matching_content(tmp_path):
    site, m = make_site(tmp_path)
    core = next((site / "engine").glob("fmea-core-*.json"))
    core.rename(site / "engine" / "fmea-core-000000000000.json")
    assert fails(guard.check_site(site, m), "engine/fmea-core-000000000000.json")
    site2, m2 = make_site(tmp_path / "two")
    (site2 / "engine" / engine_of(site2)).rename(site2 / "engine" / "py-314.0.8-000000000000")
    assert fails(guard.check_site(site2, m2), "engine/py-314.0.8-000000000000")


@pytest.mark.parametrize("mod", ["backend/main.py", "backend/api/upload.py", "backend/auth/service.py"])
def test_site_refuses_core_json_listing_a_server_module(tmp_path, mod):
    site, m = make_site(tmp_path)
    next((site / "engine").glob("fmea-core-*.json")).unlink()
    new = write_named(site, "fmea-core", {"v": 1, "files": {mod: ""}, "binary": {}})
    assert fails(guard.check_site(site, m), new.relative_to(site).as_posix())


@pytest.mark.parametrize("how", ["v2", "hash5", "extra", "delete", "nonempty"])
def test_site_refuses_bad_gate_json_and_nojekyll(tmp_path, how):
    site, m = make_site(tmp_path)
    gate = {
        "v2": b'{"v": 2, "hash": "x"}',
        "hash5": b'{"v": 1, "hash": 5}',
        "extra": b'{"v": 1, "hash": "x", "extra": 1}',
    }
    if how in gate:
        (site / "gate.json").write_bytes(gate[how])
    elif how == "delete":
        (site / ".nojekyll").unlink()
    else:
        (site / ".nojekyll").write_bytes(b"x")
    assert guard.check_site(site, m) != []


def test_site_refuses_forbidden_content_outside_the_engine(tmp_path):
    site, m = make_site(tmp_path)
    (site / "assets" / "a.png").write_bytes(FAKE_PDF)
    assert fails(guard.check_site(site, m), "assets/a.png")


def test_site_files_list_detects_changes_after_assembly(tmp_path):
    site, m = make_site(tmp_path)
    lst = tmp_path / "files.txt"
    guard.write_hash_list(lst, guard.tree_hashes(site))
    assert guard.read_hash_list(lst) == guard.tree_hashes(site)
    assert guard.check_site(site, m, lst) == []
    (site / "assets" / "extra.js").write_bytes(b"// SYNTHETIC\n")
    assert fails(guard.check_site(site, m, lst), "assets/extra.js")
    (site / "assets" / "extra.js").unlink()
    (site / "index.html").write_bytes(b"<!doctype html><title>SYNTHETIC!</title>\n")
    assert fails(guard.check_site(site, m, lst), "index.html")


def test_gh_pages_forwarder_root_with_try_site_passes(tmp_path):
    site, m = make_site(tmp_path)
    pages = pages_with_try(tmp_path, site)
    assert guard.check_gh_pages(pages, m) == []
    assert guard.check_gh_pages(pages, m, index=True, target="try", site=site) == []
    done = run_guard(
        tmp_path, "gh-pages", str(pages), "--index", "--target", "try",
        "--site", str(site), "--manifest", str(manifest_file(tmp_path, m)),
    )
    assert done.returncode == 0, done.stdout
    assert done.stdout.splitlines()[-1] == "Data guard: OK (gh-pages)"


def test_gh_pages_root_site_passes(tmp_path):
    site, m = make_site(tmp_path)
    pages = make_repo(tmp_path / "gh-root")
    shutil.copytree(site, pages, dirs_exist_ok=True)
    (pages / "retention.json").write_bytes(b"{}\n")
    paths = [p.relative_to(pages).as_posix() for p in pages.rglob("*")
             if p.is_file() and p.relative_to(pages).parts[0] != ".git"]
    git(pages, "add", "--", *paths)
    assert guard.check_gh_pages(pages, m) == []
    assert guard.check_gh_pages(pages, m, index=True, target="root", site=site) == []
    stage(pages, "try/index.html", b"<!doctype html><title>SYNTHETIC</title>\n")
    assert guard.check_gh_pages(pages, m, index=True, target="root", site=site) != []


@pytest.mark.parametrize(
    "extra,target",
    [("notes.md", None), ("try/404.html", None), ("other/index.html", None), (None, "root")],
)
def test_gh_pages_refuses_other_paths(tmp_path, extra, target):
    site, m = make_site(tmp_path)
    pages = pages_with_try(tmp_path, site)
    if extra:
        stage(pages, extra, b"SYNTHETIC\n")
    assert guard.check_gh_pages(pages, m, target=target) != []


def test_gh_pages_target_folder_must_equal_site(tmp_path):
    site, m = make_site(tmp_path)
    pages = pages_with_try(tmp_path, site)
    stage(pages, "try/index.html", b"<!doctype html><title>SYNTHETIC?</title>\n")
    assert guard.check_gh_pages(pages, m) == []
    assert guard.check_gh_pages(pages, m, target="try", site=site) != []


OLD_ENGINE = "try/engine/py-314.0.8-aaaaaaaaaaaa/"


def retained_setup(tmp_path: Path):
    site, m = make_site(tmp_path)
    pages = pages_with_try(tmp_path, site)
    stdlib = b"SYNTHETIC old stdlib\n"
    oldjs = b"// SYNTHETIC old\n"
    stage(pages, OLD_ENGINE + "python_stdlib.zip", stdlib)
    stage(pages, "try/assets/index-OLD.js", oldjs)
    entries = {
        "engine/py-314.0.8-aaaaaaaaaaaa/python_stdlib.zip": hashlib.sha256(stdlib).hexdigest(),
        "assets/index-OLD.js": hashlib.sha256(oldjs).hexdigest(),
    }
    return site, m, pages, entries


def write_retention(pages: Path, entries: dict, date: str = "2026-12-10") -> None:
    obj = {k: {"superseded": date, "sha256": v} for k, v in entries.items()}
    stage(pages, "try/retention.json", json.dumps(obj).encode())


def test_gh_pages_retained_files(tmp_path):
    site, m, pages, entries = retained_setup(tmp_path)
    write_retention(pages, entries)
    assert guard.check_gh_pages(pages, m, target="try", site=site) == []


@pytest.mark.parametrize(
    "case", ["zip-changed", "entry-removed", "not-a-map", "bad-date", "retained-pdf", "retained-png"]
)
def test_gh_pages_retained_files_refused(tmp_path, case):
    site, m, pages, entries = retained_setup(tmp_path)
    if case == "zip-changed":
        write_retention(pages, entries)
        stage(pages, OLD_ENGINE + "python_stdlib.zip", b"SYNTHETIC changed\n")
    elif case == "entry-removed":
        del entries["engine/py-314.0.8-aaaaaaaaaaaa/python_stdlib.zip"]
        write_retention(pages, entries)
    elif case == "not-a-map":
        stage(pages, "try/retention.json", b"[]")
    elif case == "bad-date":
        write_retention(pages, entries, date="2026-13-40")
    elif case == "retained-png":
        stage(pages, "try/assets/index-OLD.png", FAKE_PDF)
        entries["assets/index-OLD.png"] = hashlib.sha256(FAKE_PDF).hexdigest()
        write_retention(pages, entries)
        problems = guard.check_gh_pages(pages, m, target="try", site=site)
        assert (
            "try/assets/index-OLD.png: retained file of a forbidden type outside an engine folder"
            in problems
        )
        return
    else:
        stage(pages, OLD_ENGINE + "report.pdf", FAKE_PDF)
        entries["engine/py-314.0.8-aaaaaaaaaaaa/report.pdf"] = hashlib.sha256(FAKE_PDF).hexdigest()
        write_retention(pages, entries)
    assert guard.check_gh_pages(pages, m, target="try", site=site) != []


def test_gh_pages_index_mode_reads_staged_content(tmp_path):
    site, m = make_site(tmp_path)
    pages = pages_with_try(tmp_path, site)
    stage(pages, "try/assets/a.png", FAKE_PDF)
    (pages / "try" / "assets" / "a.png").write_bytes(b"SYNTHETIC png\n")
    assert guard.check_gh_pages(pages, m) == []
    assert guard.check_gh_pages(pages, m, index=True) != []


def test_output_dir_defaults_to_a_new_temp_folder():
    one, two = guard.output_dir(None), guard.output_dir(None)
    other = guard.output_dir(None, prefix="fmea-x-")
    try:
        assert one != two and one.is_dir() and two.is_dir()
        assert one.name.startswith("fmea-pages-") and two.name.startswith("fmea-pages-")
        assert not any(one.iterdir()) and not any(two.iterdir())
        assert other.name.startswith("fmea-x-")
    finally:
        for folder in (one, two, other):
            shutil.rmtree(folder, ignore_errors=True)


def test_output_dir_refuses_an_unignored_path_in_the_work_tree(tmp_path, capsys):
    repo = make_repo(tmp_path / "repo")
    (repo / ".gitignore").write_text(".parity-out/\n", encoding="utf-8")
    with pytest.raises(SystemExit) as info:
        guard.output_dir(str(repo / "out"))
    assert info.value.code == 2
    assert "Refusing to write inside the work tree: " in capsys.readouterr().err
    assert not (repo / "out").exists()
    assert guard.output_dir(str(repo / ".parity-out")).is_dir()
    assert guard.output_dir(str(tmp_path / "free")).is_dir()


def test_site_refuses_a_symlink(tmp_path):
    site, m = make_site(tmp_path)
    try:
        (site / "assets" / "linked.js").symlink_to(site / "index.html")
        (site / "assets" / "linked-dir").symlink_to(site / "engine", target_is_directory=True)
        (site / "assets" / "broken.js").symlink_to(site / "nowhere")
    except (OSError, NotImplementedError):
        pytest.skip("this OS or account cannot create symbolic links")
    problems = guard.check_site(site, m)
    for rel in ("assets/linked.js", "assets/linked-dir", "assets/broken.js"):
        assert f"{rel}: not a regular file" in problems


def test_gh_pages_refuses_a_symlink_entry(tmp_path):
    site, m = make_site(tmp_path)
    pages = pages_with_try(tmp_path, site)
    blob = subprocess.run(
        ["git", "-C", str(pages), "hash-object", "-w", "--stdin"],
        input=b"index.html", capture_output=True, check=True,
    ).stdout.decode().strip()
    git(pages, "update-index", "--add", "--cacheinfo", f"120000,{blob},try/assets/link.js")
    for index in (True, False):
        assert "try/assets/link.js: not a regular file" in guard.check_gh_pages(pages, m, index=index)


def test_gh_pages_empty_root_is_not_accepted(tmp_path):
    site, m = make_site(tmp_path)
    pages = make_repo(tmp_path / "gh-empty-root")
    shutil.copytree(site, pages / "try")
    (pages / "try" / "retention.json").write_bytes(b"{}\n")
    paths = [p.relative_to(pages).as_posix() for p in pages.rglob("*")
             if p.is_file() and p.relative_to(pages).parts[0] != ".git"]
    git(pages, "add", "--", *paths)
    assert fails(guard.check_gh_pages(pages, m), ".nojekyll")


# --- install_git_hooks.py (local safety net, item 13d) ---

hooks = load_tool("install_git_hooks.py")
INSTALLER = REPO_ROOT / "tools" / "pages" / "install_git_hooks.py"


def test_installer_writes_hook_and_exclude_once(tmp_path):
    repo = make_repo(tmp_path / "repo")
    common = repo / ".git"
    assert len(hooks.EXCLUDE_LINES) == 26
    assert hooks.EXCLUDE_LINES[0] == "/.env"
    assert hooks.EXCLUDE_LINES[-1] == "*.har"
    assert hooks.install(repo) == ["hooks/fmea_data_guard.py", "hooks/pre-commit", "info/exclude"]
    assert hooks.install(repo) == []
    assert (common / "hooks" / "pre-commit").read_bytes() == hooks.PRE_COMMIT.encode()
    assert (common / "hooks" / "fmea_data_guard.py").read_bytes() == GUARD.read_bytes()
    lines = (common / "info" / "exclude").read_text(encoding="utf-8").splitlines()
    for line in hooks.EXCLUDE_LINES:
        assert lines.count(line) == 1


def test_installed_hook_refuses_a_renamed_workbook(tmp_path, clean_workbook_bytes):
    repo = make_repo(tmp_path / "repo")
    (repo / "readme.txt").write_bytes(b"SYNTHETIC\n")
    git(repo, "add", "readme.txt")
    git(repo, "commit", "-q", "-m", "SYNTHETIC")
    hooks.install(repo)
    (repo / "ok.txt").write_bytes(b"SYNTHETIC ok\n")
    git(repo, "add", "ok.txt")
    git(repo, "commit", "-q", "-m", "SYNTHETIC")
    before = git(repo, "rev-list", "--count", "HEAD").stdout
    (repo / "notes.txt").write_bytes(clean_workbook_bytes)
    git(repo, "add", "notes.txt")
    r = git(repo, "commit", "-q", "-m", "SYNTHETIC", check=False)
    assert r.returncode != 0
    assert "notes.txt: " in (r.stdout + r.stderr).decode()
    assert git(repo, "rev-list", "--count", "HEAD").stdout == before


def test_installer_refuses_to_replace_a_foreign_pre_commit(tmp_path):
    repo = make_repo(tmp_path / "repo")
    common = repo / ".git"
    foreign = common / "hooks" / "pre-commit"
    foreign.parent.mkdir(parents=True, exist_ok=True)
    foreign.write_bytes(b"#!/bin/sh\nexit 0\n")
    exclude = common / "info" / "exclude"
    exclude_before = exclude.read_bytes() if exclude.exists() else None
    with pytest.raises(RuntimeError):
        hooks.install(repo)
    r = subprocess.run([sys.executable, str(INSTALLER)], cwd=repo, capture_output=True, text=True)
    assert r.returncode == 1
    assert "A different pre-commit hook already exists; nothing was changed." in r.stdout + r.stderr
    assert foreign.read_bytes() == b"#!/bin/sh\nexit 0\n"
    assert (exclude.read_bytes() if exclude.exists() else None) == exclude_before
    assert not (common / "hooks" / "fmea_data_guard.py").exists()


def test_exclude_lines_keep_site_files_addable_without_gitignore(tmp_path):
    repo = make_repo(tmp_path / "repo")
    hooks.install(repo)
    for p in (".env", "a.xlsx", "a.pdf"):
        assert git(repo, "check-ignore", "-q", p, check=False).returncode == 0, p
    for p in ("index.html", "gate.json", "engine/py-314.0.8-000000000000/python_stdlib.zip",
              "x-1.0-py3-none-any.whl"):
        assert git(repo, "check-ignore", "-q", p, check=False).returncode == 1, p


# ---------------------------------------------------------------- Task 10: engine pin and download

import base64  # noqa: E402
import io  # noqa: E402
import tarfile  # noqa: E402
from collections import Counter  # noqa: E402


def fetch_tool():
    return load_tool("fetch_engine.py")


@pytest.fixture
def fe():
    return fetch_tool()


def synthetic_wheel(file_name: str) -> bytes:
    return b"SYNTHETIC wheel " + file_name.encode()


def synthetic_lock(**versions: str) -> dict:
    fe = fetch_tool()
    depends = {
        "pydantic": ["pydantic-core", "annotated-types", "typing-extensions", "typing-inspection"],
        "pydantic-core": ["typing-extensions"],
        "typing-inspection": ["typing-extensions"],
    }
    packages: dict[str, dict] = {}
    for name, default in fe.LOCK_WHEELS.items():
        version = versions.get(name.replace("-", "_"), default)
        file_name = f"{name.replace('-', '_')}-{version}-py3-none-any.whl"
        key = "typing_extensions" if name == "typing-extensions" else name
        packages[key] = {
            "name": name, "version": version, "file_name": file_name,
            "sha256": hashlib.sha256(synthetic_wheel(file_name)).hexdigest(),
            "imports": [name.replace("-", "_")], "depends": depends.get(name, []),
            "install_dir": "site", "package_type": "package", "unvendored_tests": False,
            "tool": "synthetic",
        }
    packages["micropip"] = {
        "name": "micropip", "version": "0.0.0", "file_name": "micropip-0.0.0-py3-none-any.whl",
        "sha256": hashlib.sha256(synthetic_wheel("micropip-0.0.0-py3-none-any.whl")).hexdigest(),
        "imports": ["micropip"], "depends": ["packaging"], "install_dir": "site",
        "package_type": "package", "unvendored_tests": False, "tool": "synthetic",
    }
    return {"info": {"arch": "wasm32", "python": "3.14.2", "version": "314.0.8"}, "packages": packages}


def synthetic_sources(lock: dict | None = None) -> dict[str, bytes]:
    fe = fetch_tool()
    lock = synthetic_lock() if lock is None else lock
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        members = {f"package/{n}": b"SYNTHETIC " + n.encode() for n in fe.RUNTIME_FILES}
        members["package/pyodide-lock.json"] = json.dumps(lock).encode()
        for member, data in members.items():
            info = tarfile.TarInfo(member)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    tarball = buffer.getvalue()
    integrity = "sha512-" + base64.b64encode(hashlib.sha512(tarball).digest()).decode()
    sources: dict[str, bytes] = {
        fe.NPM_TARBALL: tarball,
        fe.NPM_METADATA: json.dumps({"dist": {"tarball": fe.NPM_TARBALL, "integrity": integrity}}).encode(),
    }
    for entry in lock["packages"].values():
        sources[fe.PYODIDE_CDN + entry["file_name"]] = synthetic_wheel(entry["file_name"])
    for name, version in fe.PYPI_WHEELS.items():
        f = f"{name.replace('-', '_')}-{version}-py3-none-any.whl"
        w = "https://files.pythonhosted.org/packages/00/" + f
        sources[f"https://pypi.org/pypi/{name}/{version}/json"] = json.dumps({"urls": [
            {"packagetype": "sdist"},
            {"packagetype": "bdist_wheel", "filename": f, "url": w,
             "digests": {"sha256": hashlib.sha256(synthetic_wheel(f)).hexdigest()}},
        ]}).encode()
        sources[w] = synthetic_wheel(f)
    return sources


def fake_opener(sources, calls: list[str]):
    def opener(url: str) -> bytes:
        calls.append(url)
        if url not in sources:
            raise OSError(url)
        return sources[url]
    return opener


def _wheel_urls(fe, m: dict) -> list[str]:
    return [e["url"] for e in m["files"] if e["source"] != "npm"]


def test_fetch_downloads_and_verifies_every_file(fe, tmp_path):
    sources = synthetic_sources()
    m = fe.pin(tmp_path / "pin", fake_opener(sources, []))
    cache, calls = tmp_path / "cache", []
    assert fe.fetch(m, cache, fake_opener(sources, calls)) == []
    assert len(m["files"]) == 14
    for entry in m["files"]:
        data = (cache / "files" / entry["name"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["sha256"]
    assert (cache / "pyodide-314.0.8.tgz").read_bytes() == sources[fe.NPM_TARBALL]
    assert sorted(calls) == sorted([fe.NPM_TARBALL, *_wheel_urls(fe, m)])
    assert len(calls) == 11


def test_fetch_names_a_file_whose_checksum_differs(fe, tmp_path, monkeypatch, capsys):
    sources = synthetic_sources()
    m = fe.pin(tmp_path / "pin", fake_opener(sources, []))
    victim = next(e for e in m["files"] if e["source"] == "pyodide")
    sources[victim["url"]] = b"changed"
    path = tmp_path / "m.json"
    path.write_text(json.dumps(m), encoding="utf-8")
    monkeypatch.setattr(fe, "download", fake_opener(sources, []))
    cache = tmp_path / "cache"
    assert fe.main(["--cache", str(cache), "--manifest", str(path)]) == 1
    out = capsys.readouterr().out
    assert f"{victim['name']}: sha256 differs from engine-manifest.json" in out
    assert out.rstrip("\n").endswith("Engine files: 1 problem(s). Nothing may be published.")
    assert not (cache / "files" / victim["name"]).exists()


def test_fetch_checks_npm_integrity(fe, tmp_path):
    sources = synthetic_sources()
    m = fe.pin(tmp_path / "pin", fake_opener(sources, []))
    other = dict(sources)
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for n in fe.RUNTIME_FILES:
            data = b"DIFFERENT " + n.encode()
            info = tarfile.TarInfo("package/" + n)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    other[fe.NPM_TARBALL] = buffer.getvalue()
    cache = tmp_path / "cache"
    problems = fe.fetch(m, cache, fake_opener(other, []))
    assert problems == ["pyodide-314.0.8.tgz: npm integrity differs from engine-manifest.json"]
    assert not (cache / "pyodide-314.0.8.tgz").exists()
    for n in fe.RUNTIME_FILES:
        assert not (cache / "files" / n).exists()


def test_fetch_reuses_a_verified_cache(fe, tmp_path):
    sources = synthetic_sources()
    m = fe.pin(tmp_path / "pin", fake_opener(sources, []))
    cache = tmp_path / "cache"
    assert fe.fetch(m, cache, fake_opener(sources, [])) == []
    calls: list[str] = []
    assert fe.fetch(m, cache, fake_opener(sources, calls)) == []
    assert calls == []
    victim = next(e for e in m["files"] if e["source"] == "pypi")
    target = cache / "files" / victim["name"]
    target.write_bytes(target.read_bytes() + b"x")
    assert fe.fetch(m, cache, fake_opener(sources, calls)) == []
    assert calls == [victim["url"]]


def test_pin_builds_the_manifest_from_metadata(fe, tmp_path):
    sources = synthetic_sources()
    m = fe.pin(tmp_path / "pin", fake_opener(sources, []))
    tarball = sources[fe.NPM_TARBALL]
    assert m["v"] == 1 and m["pyodide"] == "314.0.8"
    assert m["npm"] == {
        "tarball": fe.NPM_TARBALL,
        "integrity": "sha512-" + base64.b64encode(hashlib.sha512(tarball).digest()).decode(),
    }
    names = [e["name"] for e in m["files"]]
    assert len(names) == 14 and names == sorted(names)
    assert Counter(e["source"] for e in m["files"]) == {"npm": 4, "pyodide": 7, "pypi": 3}
    for e in m["files"]:
        if e["source"] == "npm":
            assert e["member"] == "package/" + e["name"]
        if e["source"] == "pyodide":
            assert e["url"] == fe.PYODIDE_CDN + e["name"]
    assert not any("micropip" in n for n in names)
    assert (tmp_path / "pin" / "pyodide-314.0.8.tgz").read_bytes() == tarball
    with pytest.raises(ValueError, match="pillow"):
        fe.pin(tmp_path / "pin2", fake_opener(synthetic_sources(synthetic_lock(pillow="12.1.0")), []))


def test_pin_write_refuses_a_tracked_path(fe, capsys):
    assert fe._write_target_ok(REPO_ROOT / "README.md") is False
    assert fe._write_target_ok(REPO_ROOT / "tools/pages/engine-manifest.json") is True


def test_committed_manifest_pins_14_files(fe):
    text = (REPO_ROOT / "tools/pages/engine-manifest.json").read_text(encoding="utf-8")
    m = json.loads(text)
    assert text == json.dumps(m, indent=2, sort_keys=True) + "\n"
    assert m["v"] == 1 and m["pyodide"] == "314.0.8"
    names = [e["name"] for e in m["files"]]
    assert len(names) == 14 == len(set(names))
    assert Counter(e["source"] for e in m["files"]) == {"npm": 4, "pyodide": 7, "pypi": 3}
    for e in m["files"]:
        assert re.fullmatch(r"[0-9a-f]{64}", e["sha256"])
    assert m["npm"]["integrity"].startswith("sha512-")
    assert m["npm"]["tarball"] == fe.NPM_TARBALL
    for e in m["files"]:
        if e["source"] == "pyodide":
            assert e["url"].startswith(fe.PYODIDE_CDN)
        if e["source"] == "pypi":
            assert e["url"].startswith("https://files.pythonhosted.org/")
    pyodide = {fe.normalise(e["package"]): e["version"] for e in m["files"] if e["source"] == "pyodide"}
    pypi = {fe.normalise(e["package"]): e["version"] for e in m["files"] if e["source"] == "pypi"}
    assert pyodide == fe.LOCK_WHEELS and pypi == fe.PYPI_WHEELS


# ---------------------------------------------------------------- core and assets bundles (Task 11)


@pytest.fixture
def bcb():
    return load_tool("build_core_bundle.py")


def make_bundle_repo(tmp_path: Path) -> Path:
    repo = make_repo(tmp_path / "repo")
    listed = git(REPO_ROOT, "ls-files", "-z").stdout.decode("utf-8").split("\0")
    wanted = [
        p for p in listed
        if p and (guard.core_path_allowed(p) or p in guard.ASSET_BINARY or p in guard.ASSET_TEXT)
    ]
    for p in wanted:
        target = repo / p
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(git(REPO_ROOT, "show", "HEAD:" + p).stdout)
    git(repo, "add", "--", *wanted)
    git(repo, "commit", "-q", "-m", "bundle sources")
    return repo


def engine_inputs(tmp_path: Path):
    fe = fetch_tool()
    cache = tmp_path / "cache"
    manifest = fe.pin(cache, fake_opener(synthetic_sources(), []))
    manifest_path = tmp_path / "engine-manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return cache, manifest_path, manifest


def run_bundle(bcb, tmp_path: Path, repo: Path, out: Path, manifest_path: Path) -> int:
    return bcb.main([
        "--cache", str(tmp_path / "cache"), "--out", str(out),
        "--repo", str(repo), "--manifest", str(manifest_path),
    ])


def test_bundle_reads_committed_content_only(bcb, tmp_path):
    repo = make_bundle_repo(tmp_path)
    with (repo / "backend/pdf/styles.py").open("a", encoding="utf-8") as handle:
        handle.write("# UNCOMMITTED\n")
    (repo / "backend/pdf/notes.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "backend/pdf/__pycache__").mkdir()
    (repo / "backend/pdf/__pycache__/x.pyc").write_bytes(b"\0")
    core, _binary, _text = bcb.list_bundle_files(repo)
    assert "backend/pdf/notes.py" not in core
    assert "backend/pdf/__pycache__/x.pyc" not in core
    bundle = json.loads(bcb.build_bundle(repo, core, []))
    assert "# UNCOMMITTED" not in bundle["files"]["backend/pdf/styles.py"]


@pytest.mark.parametrize("path", ["backend/report/data.json", "backend/assets/extra.png", "backend/excel/sub/helper.py"])
def test_bundle_refuses_an_unlisted_committed_file(bcb, tmp_path, path):
    repo = make_bundle_repo(tmp_path)
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_bytes(b"x = 1\n")
    git(repo, "add", "--", path)
    git(repo, "commit", "-q", "-m", "extra")
    with pytest.raises(bcb.BundleError, match=re.escape(path)):
        bcb.list_bundle_files(repo)


def test_bundle_refuses_a_missing_allowlisted_file(bcb, tmp_path):
    repo = make_bundle_repo(tmp_path)
    git(repo, "rm", "-q", "backend/browser/dispatch.py")
    git(repo, "commit", "-q", "-m", "drop")
    with pytest.raises(bcb.BundleError, match=re.escape("backend/browser/dispatch.py")):
        bcb.list_bundle_files(repo)


def test_bundle_never_includes_server_modules(bcb):
    core, binary, text = bcb.list_bundle_files(REPO_ROOT)
    for path in core + binary + text:
        assert path not in ("backend/main.py", "backend/api/upload.py")
        assert not re.fullmatch(r"backend/api/routes_[^/]*\.py", path)
        assert not path.startswith(("backend/auth/", "backend/mail/", "backend/tests/"))
    assert set(guard.CORE_FILES) <= set(core)


def test_fonts_and_logo_only_in_the_assets_json(bcb, tmp_path):
    repo = make_bundle_repo(tmp_path)
    cache, manifest_path, _manifest = engine_inputs(tmp_path)
    out = tmp_path / "out"
    assert run_bundle(bcb, tmp_path, repo, out, manifest_path) == 0
    core = json.loads(next(out.glob("fmea-core-*.json")).read_bytes())
    assets = json.loads(next(out.glob("fmea-assets-*.json")).read_bytes())
    assert core["binary"] == {}
    assert not any(key.startswith("backend/assets/") for key in core["files"])
    assert set(assets["binary"]) == set(guard.ASSET_BINARY)
    assert set(assets["files"]) == set(guard.ASSET_TEXT)
    regular = "backend/assets/fonts/LiberationSans-Regular.ttf"
    blob = git(repo, "show", "HEAD:" + regular).stdout
    assert base64.b64decode(assets["binary"][regular]) == blob


def test_json_names_start_with_their_own_sha256(bcb, tmp_path):
    repo = make_bundle_repo(tmp_path)
    cache, manifest_path, _manifest = engine_inputs(tmp_path)
    out = tmp_path / "out"
    assert run_bundle(bcb, tmp_path, repo, out, manifest_path) == 0
    names = sorted(p.name for p in out.iterdir())
    assert len(names) == 4
    assert "fmea-lock.json" in names and "engine-paths.json" in names
    core = next(n for n in names if n.startswith("fmea-core-"))
    assets = next(n for n in names if n.startswith("fmea-assets-"))
    assert guard.named_hash_ok(core, (out / core).read_bytes())
    assert guard.named_hash_ok(assets, (out / assets).read_bytes())
    paths = json.loads((out / "engine-paths.json").read_bytes())
    assert paths["core"] == "engine/" + core
    assert paths["assets"] == "engine/" + assets
    assert paths["packages"] == bcb.PACKAGES


def test_fmea_lock_holds_ten_packages_with_pyodide_fields(bcb, tmp_path):
    _cache, _path, manifest = engine_inputs(tmp_path)
    lock = synthetic_lock()
    out = bcb.build_fmea_lock(lock, manifest)
    parsed = json.loads(out)
    assert out == guard.canonical_json(parsed)
    assert parsed["info"] == lock["info"]
    assert len(parsed["packages"]) == 10
    assert "micropip" not in parsed["packages"]
    pyodide_keys = set(next(iter(lock["packages"].values())))
    by_package = {e["package"]: e for e in manifest["files"] if e["source"] == "pypi"}
    for key, entry in parsed["packages"].items():
        assert set(entry) == pyodide_keys
    for key, (imports, depends) in bcb.PYPI_LOCK.items():
        entry = parsed["packages"][key]
        assert entry["imports"] == imports and entry["depends"] == depends
        assert entry["sha256"] == by_package[key]["sha256"]
        assert entry["file_name"] == by_package[key]["name"]
    broken = synthetic_lock()
    broken["packages"]["pillow"]["shared_library"] = False
    with pytest.raises(bcb.BundleError, match="pillow"):
        bcb.build_fmea_lock(broken, manifest)


def test_fmea_lock_is_closed_under_depends(bcb, tmp_path):
    _cache, _path, manifest = engine_inputs(tmp_path)
    bcb.build_fmea_lock(synthetic_lock(), manifest)
    lock = synthetic_lock()
    lock["packages"]["pydantic"]["depends"] = lock["packages"]["pydantic"]["depends"] + ["packaging"]
    with pytest.raises(bcb.BundleError, match="pydantic"):
        bcb.build_fmea_lock(lock, manifest)


def test_engine_folder_name_comes_from_manifest_and_lock(bcb, tmp_path):
    repo = make_bundle_repo(tmp_path)
    cache, manifest_path, manifest = engine_inputs(tmp_path)
    out = tmp_path / "out"
    assert run_bundle(bcb, tmp_path, repo, out, manifest_path) == 0
    paths = json.loads((out / "engine-paths.json").read_bytes())
    lock_bytes = (out / "fmea-lock.json").read_bytes()
    assert paths["py"] == "engine/" + guard.engine_folder_name(manifest, lock_bytes) + "/"
    changed = json.loads(json.dumps(manifest))
    changed["files"][0]["sha256"] = "0" * 64
    assert guard.engine_folder_name(changed, lock_bytes) != guard.engine_folder_name(manifest, lock_bytes)
    changed_path = tmp_path / "changed.json"
    changed_path.write_text(json.dumps(changed), encoding="utf-8")
    out2 = tmp_path / "out2"
    assert run_bundle(bcb, tmp_path, repo, out2, changed_path) == 0
    assert json.loads((out2 / "engine-paths.json").read_bytes())["py"] != paths["py"]


def test_same_commit_gives_the_same_bytes(bcb, tmp_path):
    repo = make_bundle_repo(tmp_path)
    cache, manifest_path, _manifest = engine_inputs(tmp_path)
    one, two = tmp_path / "one", tmp_path / "two"
    assert run_bundle(bcb, tmp_path, repo, one, manifest_path) == 0
    assert run_bundle(bcb, tmp_path, repo, two, manifest_path) == 0
    names = sorted(p.name for p in one.iterdir())
    assert names == sorted(p.name for p in two.iterdir()) and len(names) == 4
    for name in names:
        assert (one / name).read_bytes() == (two / name).read_bytes()


def test_bundle_out_inside_the_work_tree_is_refused(bcb, tmp_path, capsys):
    repo = make_bundle_repo(tmp_path)
    with pytest.raises(SystemExit) as info:
        bcb.main([
            "--cache", str(tmp_path / "no-cache"), "--out", str(repo / "out"),
            "--repo", str(repo), "--manifest", str(tmp_path / "no-manifest.json"),
        ])
    assert info.value.code == 2
    assert f"Refusing to write inside the work tree: {repo / 'out'} is not ignored by git" in capsys.readouterr().err


# --- Task 13: in-page password check (gate.js) and its vectors ---------------

GATE_VECTORS = REPO_ROOT / "tools" / "pages" / "unit" / "gate-vectors.json"
GATE_JS = REPO_ROOT / "frontend" / "src" / "engine" / "gate.js"
GATE_VECTOR_NAMES = [
    "match-basic",
    "wrong-password",
    "match-hash-with-surrounding-spaces",
    "match-spaced-multiword-password",
    "no-match-trailing-space-added",
    "match-accented-password",
    "match-emoji-password",
    "match-1024-emoji-code-points",
    "lone-surrogate-fails",
    "match-int-with-underscore",
    "malformed-five-parts",
    "malformed-seven-parts",
    "malformed-algorithm",
    "malformed-n-not-int",
    "malformed-r-not-int",
    "malformed-p-not-int",
    "malformed-salt-not-base64",
    "malformed-key-not-base64",
    "malformed-salt-missing-padding",
    "malformed-key-inner-space",
    "malformed-salt-urlsafe-chars",
    "malformed-n-1",
    "malformed-n-3",
    "malformed-n-2-pow-18",
    "malformed-r-0",
    "malformed-r-17",
    "malformed-p-0",
    "malformed-p-5",
    "malformed-empty-salt",
    "malformed-key-15-bytes",
    "malformed-key-65-bytes",
]


def test_gate_vectors_agree_with_passwords_py():
    from backend.auth.passwords import is_password_hash, verify_password

    data = json.loads(GATE_VECTORS.read_text(encoding="utf-8"))
    assert data["v"] == 1
    for v in data["vectors"]:
        assert verify_password(v["password"], v["hash"]) is v["match"], v["name"]
        assert is_password_hash(v["hash"]) is not v["name"].startswith("malformed-"), v["name"]


def test_gate_vectors_cover_every_rule():
    data = json.loads(GATE_VECTORS.read_text(encoding="utf-8"))
    names = [v["name"] for v in data["vectors"]]
    assert len(names) == len(set(names))
    assert set(GATE_VECTOR_NAMES) <= set(names)
    for v in data["vectors"]:
        assert v["match"] is v["name"].startswith("match-"), v["name"]


def test_gate_whitespace_matches_python():
    m = re.search(
        r'^export const PY_WHITESPACE = ("(?:[^"\\]|\\.)*");$',
        GATE_JS.read_text(encoding="utf-8"),
        re.M,
    )
    assert m
    expected = "".join(chr(c) for c in range(0x110000) if chr(c).isspace())
    assert json.loads(m.group(1)) == expected


FONTS_CSS = REPO_ROOT / "frontend/src/styles/fonts.css"
FONTS_DIR = REPO_ROOT / "frontend/src/assets/fonts"


def test_fonts_css_has_googles_27_blocks():
    from collections import Counter

    css = FONTS_CSS.read_text(encoding="utf-8")
    blocks = re.findall(r"@font-face\s*\{([^}]*)\}", css)
    assert len(blocks) == 27
    pairs = Counter(
        (re.search(r"font-family:\s*'([^']+)'", b)[1], re.search(r"font-weight:\s*(\d+)", b)[1])
        for b in blocks
    )
    assert pairs == {
        ("Barlow Condensed", "700"): 3,
        **{("JetBrains Mono", w): 6 for w in ("400", "500", "600", "700")},
    }
    assert all("font-display: swap;" in b and "unicode-range:" in b for b in blocks)


def test_font_files_are_local_and_complete():
    css = FONTS_CSS.read_text(encoding="utf-8")
    urls = re.findall(r"url\('([^']+)'\)", css)
    assert len(urls) == 27
    for url in urls:
        assert url.startswith("../assets/fonts/")
        assert (FONTS_DIR / url[len("../assets/fonts/"):]).is_file()
    woffs = sorted(p.name for p in FONTS_DIR.glob("*.woff2"))
    assert sorted({u.rsplit("/", 1)[1] for u in urls}) == woffs
    assert len(woffs) == 9
    assert sum(n.startswith("barlow-condensed-700-") for n in woffs) == 3
    assert sum(n.startswith("jetbrains-mono-") for n in woffs) == 6
    for n in woffs:
        assert (FONTS_DIR / n).read_bytes().startswith(b"wOF2")
    others = sorted(p.name for p in FONTS_DIR.iterdir() if p.suffix != ".woff2")
    assert others == ["OFL-BarlowCondensed.txt", "OFL-JetBrainsMono.txt"]
    for n in others:
        assert "SIL OPEN FONT LICENSE" in (FONTS_DIR / n).read_text(encoding="utf-8", errors="replace")


def test_index_html_has_no_google_fonts():
    html = (REPO_ROOT / "frontend/index.html").read_text(encoding="utf-8")
    for needle in ("fonts.googleapis.com", "fonts.gstatic.com", "preconnect"):
        assert needle not in html


def test_main_imports_fonts_before_login_css():
    lines = (REPO_ROOT / "frontend/src/main.jsx").read_text(encoding="utf-8").splitlines()
    assert lines.index("import './styles/fonts.css';") < lines.index("import './styles/login-blueprint.css';")


# ---- Task 19: default-build guard ------------------------------------------

DEFAULT_BUILD_STRINGS = (
    "pyodide", "fmea-lock", "fmea-core", "fmea-assets", "engine.worker",
    "gate.json", "fmea-genco.signin", "scrypt", "__FMEA_ENGINE__",
)


@pytest.fixture
def dist_copy(tmp_path):
    return shutil.copytree(REPO_ROOT / "frontend" / "dist", tmp_path / "dist")


def test_committed_default_build_passes(tmp_path):
    cdb = load_tool("check_default_build.py")
    assert cdb.FORBIDDEN_STRINGS == DEFAULT_BUILD_STRINGS
    assert cdb.check_default_build(REPO_ROOT / "frontend" / "dist") == []
    run = subprocess.run([sys.executable, "-I", str(REPO_ROOT / "tools/pages/check_default_build.py")],
                         cwd=REPO_ROOT, capture_output=True, text=True)
    assert run.returncode == 0 and run.stdout.splitlines()[-1] == "Default build: OK"
    assert cdb.main(["--dist", str(tmp_path / "missing")]) == 2


@pytest.mark.parametrize("s", DEFAULT_BUILD_STRINGS)
def test_a_planted_string_fails(dist_copy, s):
    cdb = load_tool("check_default_build.py")
    js = sorted((dist_copy / "assets").glob("*.js"))[0]
    with js.open("a", encoding="utf-8") as fh:
        fh.write("\n// " + s.upper() + "\n")
    assert cdb.check_default_build(dist_copy) == [f"assets/{js.name}: holds browser-edition code ({s})"]


def test_a_csp_meta_fails(dist_copy, capsys):
    cdb = load_tool("check_default_build.py")
    index = dist_copy / "index.html"
    html = index.read_text(encoding="utf-8")
    meta = '<meta http-equiv="Content-Security-Policy" content="default-src \'self\'">'
    index.write_text(html.replace("<head>", "<head>" + meta, 1), encoding="utf-8")
    assert cdb.check_default_build(dist_copy) == ["index.html: has a Content-Security-Policy meta tag"]
    assert cdb.main(["--dist", str(dist_copy)]) == 1
    last = capsys.readouterr().out.splitlines()[-1]
    assert last == "Default build: 1 problem(s). The default build must not hold browser-edition code."


@pytest.mark.parametrize("rel", ["assets/a.map", "robots.txt"])
def test_an_unlisted_file_fails(dist_copy, rel):
    cdb = load_tool("check_default_build.py")
    (dist_copy / rel).write_bytes(b"SYNTHETIC")
    assert cdb.check_default_build(dist_copy) == [f"{rel}: not allowed in the default build"]


def test_default_vite_config_is_unchanged():
    a = git(REPO_ROOT, "rev-parse", "fcebf11:frontend/vite.config.js").stdout
    b = git(REPO_ROOT, "rev-parse", "HEAD:frontend/vite.config.js").stdout
    assert a == b
    assert git(REPO_ROOT, "diff", "--quiet", "fcebf11", "--", "frontend/vite.config.js", check=False).returncode == 0


# --- Task 20: assemble_site.py ---------------------------------------------------------------
import os  # noqa: E402


def clean_env(**extra: str) -> dict[str, str]:
    env = {
        k: v for k, v in os.environ.items()
        if k not in ("GITHUB_ACTIONS", "GITHUB_STEP_SUMMARY", "FMEA_PAGES_PASSWORD_HASH")
    }
    env.update(extra)
    return env


def run_tool(relpath: str, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(REPO_ROOT / "tools" / "pages" / relpath), *args],
        capture_output=True, text=True, encoding="utf-8", env=env or clean_env(), cwd=REPO_ROOT,
    )


def make_assembly_inputs(tmp_path: Path) -> tuple[Path, Path, Path, dict]:
    site, manifest = make_site(tmp_path)
    vite, cache, core = tmp_path / "asm-vite", tmp_path / "asm-cache", tmp_path / "asm-core"
    vite.mkdir()
    shutil.copy2(site / "index.html", vite / "index.html")
    if (site / "favicon.svg").exists():
        shutil.copy2(site / "favicon.svg", vite / "favicon.svg")
    shutil.copytree(site / "assets", vite / "assets")
    (cache / "files").mkdir(parents=True)
    core.mkdir()
    folder = next(p for p in (site / "engine").iterdir() if p.is_dir())
    for f in folder.iterdir():
        if f.name == "fmea-lock.json":
            shutil.copy2(f, core / f.name)
        else:
            shutil.copy2(f, cache / "files" / f.name)
    named = {}
    for stem in ("core", "assets"):
        src = next((site / "engine").glob(f"fmea-{stem}-*.json"))
        shutil.copy2(src, core / src.name)
        named[stem] = f"engine/{src.name}"
    paths = {"py": f"engine/{folder.name}/", "core": named["core"], "assets": named["assets"], "packages": []}
    (core / "engine-paths.json").write_bytes(guard.canonical_json(paths))
    (tmp_path / "asm-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return vite, cache, core, manifest


def _asm_cli(tmp_path, vite, cache, core, *extra, env=None, target="try", gate=True):
    meta = tmp_path / "asm-meta"
    args = ["--target", target, "--site", str(vite), "--cache", str(cache), "--core", str(core),
            "--meta", str(meta), "--manifest", str(tmp_path / "asm-manifest.json"), *extra]
    if gate:
        args.insert(2, "--gate-test")
    return run_tool("assemble_site.py", *args, env=env), meta


def _ci_off(monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)


def test_assemble_root_completes_the_site_and_the_guard_passes(tmp_path, monkeypatch, capsys):
    _ci_off(monkeypatch)
    asm = load_tool("assemble_site.py")
    vite, cache, core, manifest = make_assembly_inputs(tmp_path)
    meta = tmp_path / "asm-meta"
    meta.mkdir()
    asm.assemble(vite, "root", cache, core, meta, True, manifest)
    assert (vite / "404.html").read_bytes() == (vite / "index.html").read_bytes()
    folder = next(p for p in (vite / "engine").iterdir() if p.is_dir())
    assert sorted(p.name for p in folder.iterdir()) == sorted([e["name"] for e in manifest["files"]] + ["fmea-lock.json"])
    assert guard.check_site(vite, manifest, meta / "site-files.sha256") == []
    assert "::add-mask::" not in capsys.readouterr().out


def test_assemble_try_writes_no_404(tmp_path, monkeypatch):
    _ci_off(monkeypatch)
    asm = load_tool("assemble_site.py")
    vite, cache, core, manifest = make_assembly_inputs(tmp_path)
    (vite / "404.html").write_bytes(b"stale")
    meta = tmp_path / "asm-meta"
    meta.mkdir()
    asm.assemble(vite, "try", cache, core, meta, True, manifest)
    assert not (vite / "404.html").exists()
    assert guard.check_site(vite, manifest) == []


@pytest.mark.parametrize("target", ["root", "try"])
def test_nojekyll_is_empty_for_both_targets(tmp_path, monkeypatch, target):
    _ci_off(monkeypatch)
    asm = load_tool("assemble_site.py")
    vite, cache, core, manifest = make_assembly_inputs(tmp_path)
    meta = tmp_path / "asm-meta"
    meta.mkdir()
    asm.assemble(vite, target, cache, core, meta, True, manifest)
    assert (vite / ".nojekyll").read_bytes() == b""


def test_gate_test_password_goes_only_to_meta(tmp_path):
    from backend.auth.passwords import verify_password

    vite, cache, core, _ = make_assembly_inputs(tmp_path)
    r, meta = _asm_cli(tmp_path, vite, cache, core, env=clean_env())
    assert r.returncode == 0, r.stdout + r.stderr
    pw = (meta / "gate-test-password.txt").read_text(encoding="utf-8")
    assert len(pw) == 24 and "\n" not in pw
    assert pw not in r.stdout + r.stderr
    for f in vite.rglob("*"):
        if f.is_file():
            assert pw.encode() not in f.read_bytes()
    gate = json.loads((vite / "gate.json").read_text(encoding="utf-8"))
    assert set(gate) == {"v", "hash"} and gate["v"] == 1 and isinstance(gate["hash"], str)
    assert verify_password(pw, gate["hash"]) is True


@pytest.mark.parametrize("in_ci", [True, False])
def test_add_mask_only_in_github_actions(tmp_path, in_ci):
    vite, cache, core, _ = make_assembly_inputs(tmp_path)
    env = clean_env(GITHUB_ACTIONS="true", GITHUB_STEP_SUMMARY=str(tmp_path / "summary.md")) if in_ci else clean_env()
    r, meta = _asm_cli(tmp_path, vite, cache, core, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    pw = (meta / "gate-test-password.txt").read_text(encoding="utf-8")
    if in_ci:
        assert r.stdout.count("::add-mask::") == 1
        assert ("::add-mask::" + pw) in r.stdout.splitlines()
    else:
        assert "::add-mask::" not in r.stdout
        assert pw not in r.stdout + r.stderr


def test_assemble_refuses_a_missing_vite_build(tmp_path):
    vite, cache, core, _ = make_assembly_inputs(tmp_path)
    (vite / "index.html").unlink()
    r, meta = _asm_cli(tmp_path, vite, cache, core, env=clean_env())
    assert r.returncode == 1
    assert "Not assembled: index.html is missing. Run the Pages build first." in r.stdout
    assert not (vite / "engine").exists()
    assert not (meta / "site-files.sha256").exists()


def test_site_files_list_matches_the_tree(tmp_path, monkeypatch):
    _ci_off(monkeypatch)
    asm = load_tool("assemble_site.py")
    vite, cache, core, manifest = make_assembly_inputs(tmp_path)
    meta = tmp_path / "asm-meta"
    meta.mkdir()
    asm.assemble(vite, "root", cache, core, meta, True, manifest)
    listed = guard.read_hash_list(meta / "site-files.sha256")
    assert listed == guard.tree_hashes(vite)
    assert {".nojekyll", "404.html", "gate.json"} <= set(listed)


@pytest.mark.parametrize("case", ["cache", "paths"])
def test_assemble_refuses_engine_inputs_that_do_not_match(tmp_path, monkeypatch, case):
    _ci_off(monkeypatch)
    asm = load_tool("assemble_site.py")
    vite, cache, core, manifest = make_assembly_inputs(tmp_path)
    meta = tmp_path / "asm-meta"
    meta.mkdir()
    if case == "cache":
        f = cache / "files" / "python_stdlib.zip"
        data = bytearray(f.read_bytes())
        data[0] ^= 1
        f.write_bytes(bytes(data))
        message = "Not assembled: python_stdlib.zip in the engine cache does not match engine-manifest.json."
    else:
        p = core / "engine-paths.json"
        paths = json.loads(p.read_text(encoding="utf-8"))
        paths["py"] = "engine/py-314.0.8-000000000000/"
        p.write_bytes(guard.canonical_json(paths))
        message = "Not assembled: engine-paths.json does not match the core folder."
    with pytest.raises(asm.AssembleError) as exc:
        asm.assemble(vite, "try", cache, core, meta, True, manifest)
    assert str(exc.value) == message
    assert not (vite / "engine").exists()


# --- check_password_hash.py (Task 21) ---------------------------------------

_NOT_SET = "Not published: FMEA_PAGES_PASSWORD_HASH is not set"
_INVALID = (
    "Not published: FMEA_PAGES_PASSWORD_HASH is not a valid password hash. "
    "Copy only the part after ADMIN_PASSWORD_HASH=, starting with scrypt$."
)
_DEV_HASH = (
    "Not published: FMEA_PAGES_PASSWORD_HASH is the development hash. "
    "Make a new password with tools/hash_password.py."
)
_DEV_PASSWORD = (
    "Not published: FMEA_PAGES_PASSWORD_HASH matches the development password. "
    "Choose a new password."
)


def _throwaway_hash() -> str:
    import secrets
    from backend.auth.passwords import hash_password

    return hash_password(secrets.token_urlsafe(18))


def test_dev_password_constant_matches_the_default_hash():
    from backend.auth.passwords import verify_password
    from backend.settings import DEFAULT_ADMIN_PASSWORD_HASH

    cph = load_tool("check_password_hash.py")
    assert verify_password(cph.DEV_PASSWORD, DEFAULT_ADMIN_PASSWORD_HASH) is True


@pytest.mark.parametrize("value", [None, "", "   ", "\r\n"])
def test_missing_or_empty_fails(value):
    cph = load_tool("check_password_hash.py")
    assert cph.check(value) == _NOT_SET


@pytest.mark.parametrize("kind", ["not-a-hash", "short", "cut"])
def test_malformed_fails(kind):
    cph = load_tool("check_password_hash.py")
    h = _throwaway_hash()
    value = {"not-a-hash": "not-a-hash", "short": "scrypt$16384$8$1", "cut": h[:-1]}[kind]
    assert cph.check(value) == _INVALID


def test_default_hash_fails():
    from backend.settings import DEFAULT_ADMIN_PASSWORD_HASH

    cph = load_tool("check_password_hash.py")
    assert cph.check(DEFAULT_ADMIN_PASSWORD_HASH) == _DEV_HASH
    assert cph.check(" " + DEFAULT_ADMIN_PASSWORD_HASH + "\n") == _DEV_HASH


def test_hash_of_the_dev_password_fails():
    from backend.auth.passwords import hash_password

    cph = load_tool("check_password_hash.py")
    assert cph.check(hash_password(cph.DEV_PASSWORD)) == _DEV_PASSWORD


def test_random_password_hash_passes():
    cph = load_tool("check_password_hash.py")
    assert cph.check(_throwaway_hash()) is None


def _prefixed_or_quoted(h: str) -> list[str]:
    return ["ADMIN_PASSWORD_HASH=" + h, '"' + h + '"', "'" + h + "'"]


def test_prefixed_or_quoted_value_is_refused(tmp_path):
    cph = load_tool("check_password_hash.py")
    h = _throwaway_hash()
    for i, v in enumerate(_prefixed_or_quoted(h)):
        assert cph.check(v) == _INVALID
        out = tmp_path / f"site{i}" / "gate.json"
        r = run_tool(
            "check_password_hash.py", "--gate-out", str(out),
            env=clean_env(FMEA_PAGES_PASSWORD_HASH=v),
        )
        assert r.returncode == 1
        assert r.stdout == _INVALID + "\n"
        assert not out.exists()


def test_whitespace_around_the_value_is_trimmed(tmp_path):
    cph = load_tool("check_password_hash.py")
    h = _throwaway_hash()
    v = "  " + h + "\r\n"
    assert cph.check(v) is None
    out = tmp_path / "site" / "gate.json"
    r = run_tool(
        "check_password_hash.py", "--gate-out", str(out),
        env=clean_env(FMEA_PAGES_PASSWORD_HASH=v),
    )
    assert r.returncode == 0
    assert out.read_text(encoding="utf-8") == json.dumps({"v": 1, "hash": h})


def test_non_ascii_value_is_refused():
    from backend.auth.passwords import is_password_hash

    cph = load_tool("check_password_hash.py")
    h = _throwaway_hash()
    parts = h.split("$")
    parts[1] = "".join(chr(0xFF10 + int(d)) for d in parts[1])
    v = "$".join(parts)
    assert is_password_hash(v) is True
    assert cph.check(v) == _INVALID


@pytest.mark.parametrize("field", [1, 2, 3])
@pytest.mark.parametrize("decorate", [lambda s: "+" + s, lambda s: s[0] + "_" + s[1:] if len(s) > 1 else s + "_"])
def test_parameter_fields_must_be_plain_ascii_digits(field, decorate):
    from backend.auth.passwords import is_password_hash

    cph = load_tool("check_password_hash.py")
    parts = _throwaway_hash().split("$")
    parts[field] = decorate(parts[field])
    v = "$".join(parts)
    if is_password_hash(v):  # Python still accepts it: the tool must refuse it for gate.js
        assert cph.check(v) == _INVALID


def test_the_value_is_never_printed(tmp_path):
    from backend.settings import DEFAULT_ADMIN_PASSWORD_HASH

    h = _throwaway_hash()
    cases = [(h, 0), ("ADMIN_PASSWORD_HASH=" + h, 1), (DEFAULT_ADMIN_PASSWORD_HASH, 1)]
    for i, (v, code) in enumerate(cases):
        r = run_tool(
            "check_password_hash.py", "--gate-out", str(tmp_path / f"s{i}" / "gate.json"),
            env=clean_env(FMEA_PAGES_PASSWORD_HASH=v),
        )
        assert r.returncode == code
        if code == 0:
            assert r.stdout == "Password hash: OK\n"
        text = r.stdout + r.stderr
        for secret in v.split("$")[4:]:
            assert secret.strip("'\"") not in text


# ---------------------------------------------------------------- Task 22: publish to gh-pages

from datetime import date  # noqa: E402


def D(n: int) -> date:
    return date(2026, 1, n)


def make_two_builds(tmp_path: Path) -> tuple[Path, Path, dict]:
    site, m = make_site(tmp_path)
    a = tmp_path / "build-a"
    b = tmp_path / "build-b"
    shutil.copytree(site, a)
    shutil.copytree(site, b)
    (a / "assets" / "old-0001.js").write_bytes(b"// SYNTHETIC old\n")
    (b / "assets" / "new-0002.js").write_bytes(b"// SYNTHETIC new\n")
    return a, b, m


def make_pages(tmp_path: Path) -> Path:
    pages = make_repo(tmp_path / "pages")
    forwarder = b"<!-- SYNTHETIC forwarder -->\n"
    (pages / "index.html").write_bytes(forwarder)
    (pages / "404.html").write_bytes(forwarder)
    (pages / ".nojekyll").write_bytes(b"")
    git(pages, "add", "--", "index.html", "404.html", ".nojekyll")
    git(pages, "commit", "-q", "-m", "SYNTHETIC forwarder")
    return pages


def retained(pages: Path, sub: str = "try") -> dict:
    return json.loads((pages / sub / "retention.json").read_bytes())


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_first_publish_writes_the_site_and_an_empty_retention(tmp_path):
    pub = load_tool("publish_gh_pages.py")
    a, _b, _m = make_two_builds(tmp_path)
    pages = make_pages(tmp_path)
    pub.publish(a, pages, "try", today=D(10))
    tree = guard.tree_hashes(pages / "try")
    assert (pages / "try" / "retention.json").read_bytes() == b"{}\n"
    del tree["retention.json"]
    assert tree == guard.tree_hashes(a)


def test_superseded_files_join_retention_with_date_and_sha256(tmp_path):
    pub = load_tool("publish_gh_pages.py")
    a, b, _m = make_two_builds(tmp_path)
    pages = make_pages(tmp_path)
    pub.publish(a, pages, "try", today=D(10))
    pub.publish(b, pages, "try", today=D(12))
    assert retained(pages) == {
        "assets/old-0001.js": {"superseded": "2026-01-12", "sha256": _sha(b"// SYNTHETIC old\n")}
    }
    assert (pages / "try" / "assets" / "old-0001.js").is_file()
    assert guard.check_retention((pages / "try" / "retention.json").read_bytes()) == []


def test_files_of_the_new_build_leave_the_map(tmp_path):
    pub = load_tool("publish_gh_pages.py")
    a, b, _m = make_two_builds(tmp_path)
    pages = make_pages(tmp_path)
    pub.publish(a, pages, "try", today=D(10))
    pub.publish(b, pages, "try", today=D(12))
    pub.publish(a, pages, "try", today=D(13))
    assert retained(pages) == {
        "assets/new-0002.js": {"superseded": "2026-01-13", "sha256": _sha(b"// SYNTHETIC new\n")}
    }


def test_entries_older_than_keep_days_are_deleted(tmp_path):
    pub = load_tool("publish_gh_pages.py")
    a, b, _m = make_two_builds(tmp_path)
    pages = make_pages(tmp_path)
    pub.publish(a, pages, "try", today=D(1))
    pub.publish(b, pages, "try", today=D(2))
    pub.publish(b, pages, "try", today=D(9))
    assert (pages / "try" / "assets" / "old-0001.js").is_file()
    assert "assets/old-0001.js" in retained(pages)
    pub.publish(b, pages, "try", today=D(10))
    assert not (pages / "try" / "assets" / "old-0001.js").exists()
    assert retained(pages) == {}


def test_a_rejected_file_is_deleted_not_kept(tmp_path):
    pub = load_tool("publish_gh_pages.py")
    a, b, _m = make_two_builds(tmp_path)
    pages = make_pages(tmp_path)
    pub.publish(a, pages, "try", today=D(10))
    (pages / "try" / "notes.txt").write_bytes(b"SYNTHETIC")
    (pages / "try" / "assets" / "fake.png").write_bytes(b"%" + b"PDF-1.4 SYNTHETIC")
    pub.publish(b, pages, "try", today=D(12))
    assert not (pages / "try" / "notes.txt").exists()
    assert not (pages / "try" / "assets" / "fake.png").exists()
    assert set(retained(pages)) == {"assets/old-0001.js"}


def test_an_older_engine_folder_is_kept_after_a_pin_change(tmp_path):
    pub = load_tool("publish_gh_pages.py")
    a, b, m = make_two_builds(tmp_path)
    old_name = "synthetic_b-1.0-py3-none-any.whl"
    new_name = "synthetic_b-1.1-py3-none-any.whl"
    names = sorted([n for n in ENGINE_NAMES if n != old_name] + [new_name])
    contents = {n: f"SYNTHETIC engine file {n}\n".encode() for n in names}
    m2 = {
        "v": 1,
        "pyodide": "314.0.8",
        "files": [{"name": n, "source": "synthetic", "sha256": _sha(contents[n])} for n in names],
    }
    old_folder = a / "engine" / engine_of(a)
    lock = (b / "engine" / engine_of(b) / "fmea-lock.json").read_bytes()
    b2 = tmp_path / "build-b2"
    shutil.copytree(b, b2)
    shutil.rmtree(b2 / "engine" / engine_of(b2))
    new_folder = b2 / "engine" / guard.engine_folder_name(m2, lock)
    new_folder.mkdir()
    for n, data in contents.items():
        (new_folder / n).write_bytes(data)
    (new_folder / "fmea-lock.json").write_bytes(lock)
    assert new_folder.name != old_folder.name
    pages = make_pages(tmp_path)
    pub.publish(a, pages, "try", today=D(10))
    pub.publish(b2, pages, "try", today=D(12))
    kept = sorted(
        f"engine/{old_folder.name}/{p.name}" for p in old_folder.iterdir()
        if guard.RETAINED_ENGINE_NAME.fullmatch(p.name)
    )
    assert len(kept) == 7
    assert old_name in "".join(kept)
    held = retained(pages)
    for rel in kept:
        assert (pages / "try" / rel).is_file()
        assert held[rel]["superseded"] == "2026-01-12"
    for i in range(8):
        rel = f"engine/{old_folder.name}/synthetic-{i}.txt"
        assert not (pages / "try" / rel).exists()
        assert rel not in held
    git(pages, "add", "-A")
    done = run_tool(
        "check_data_guard.py", "gh-pages", str(pages), "--index", "--target", "try",
        "--site", str(b2), "--manifest", str(manifest_file(tmp_path, m2)),
    )
    assert done.returncode == 0, done.stdout


def test_purge_deletes_at_once(tmp_path):
    pub = load_tool("publish_gh_pages.py")
    a, b, _m = make_two_builds(tmp_path)
    pages = make_pages(tmp_path)
    pub.publish(a, pages, "try", today=D(10))
    pub.publish(b, pages, "try", today=D(12))
    pub.purge(pages, "try", "assets/old-0001.js")
    assert not (pages / "try" / "assets" / "old-0001.js").exists()
    assert retained(pages) == {}
    done = run_tool(
        "publish_gh_pages.py", "--pages", str(pages), "--target", "try", "--purge", "assets/missing.js"
    )
    assert done.returncode == 1
    assert "Not purged: assets/missing.js is not a published file in the try folder." in done.stdout


@pytest.mark.parametrize("typed", ["./assets/old-0001.js", "assets//old-0001.js", "assets/./old-0001.js"])
def test_purge_of_a_non_canonical_path_drops_its_retention_entry(tmp_path, typed):
    # Final review A1/C4: the entry is dropped under the path that was deleted.
    pub = load_tool("publish_gh_pages.py")
    a, b, _m = make_two_builds(tmp_path)
    pages = make_pages(tmp_path)
    pub.publish(a, pages, "try", today=D(10))
    pub.publish(b, pages, "try", today=D(12))
    pub.purge(pages, "try", typed)
    assert not (pages / "try" / "assets" / "old-0001.js").exists()
    assert retained(pages) == {}


def test_purge_refuses_a_path_spelled_with_other_case(tmp_path):
    # Windows ignores case: the file would go, but its retention entry would stay.
    pub = load_tool("publish_gh_pages.py")
    a, b, _m = make_two_builds(tmp_path)
    pages = make_pages(tmp_path)
    pub.publish(a, pages, "try", today=D(10))
    pub.publish(b, pages, "try", today=D(12))
    with pytest.raises(pub.PublishError) as refused:
        pub.purge(pages, "try", "Assets/old-0001.js")
    assert str(refused.value) == "Not purged: Assets/old-0001.js is not a published file in the try folder."
    assert (pages / "try" / "assets" / "old-0001.js").is_file()
    assert set(retained(pages)) == {"assets/old-0001.js"}


@pytest.mark.parametrize("target, relpath", [
    ("root", ".GIT/config"), ("root", ".Git/config"), ("try", ".Git/SYNTHETIC.txt"),
    ("try", "assets/.git/SYNTHETIC.txt"), ("try", "assets/.GIT/SYNTHETIC.txt"),
])
def test_purge_refuses_a_git_folder_in_any_case(tmp_path, target, relpath):
    # Final review A2: a .git part is refused whatever its case and wherever it is.
    pub = load_tool("publish_gh_pages.py")
    a, _b, _m = make_two_builds(tmp_path)
    pages = make_pages(tmp_path)
    pub.publish(a, pages, "try", today=D(10))
    git_config = (pages / ".git" / "config").read_bytes()
    planted = None
    if target == "try":
        planted = pages / "try" / relpath
        planted.parent.mkdir(parents=True, exist_ok=True)
        planted.write_bytes(b"SYNTHETIC")
    with pytest.raises(pub.PublishError) as refused:
        pub.purge(pages, target, relpath)
    assert str(refused.value) == f"Not purged: {relpath} is not a published file in the {target} folder."
    assert (pages / ".git" / "config").read_bytes() == git_config
    if planted is not None:
        assert planted.read_bytes() == b"SYNTHETIC"


@pytest.mark.parametrize("key", [
    ".git/config", ".GIT/config", "assets/.Git/config", "assets\\old-0001.js", "c:/old-0001.js",
    "assets/old-0001.js:stream",
])
def test_publish_refuses_a_retention_key_that_is_not_a_plain_site_path(tmp_path, key):
    # Final review A3: step 3 deletes old entries, so a key may never reach .git, a drive or a stream.
    pub = load_tool("publish_gh_pages.py")
    a, _b, _m = make_two_builds(tmp_path)
    pages = make_pages(tmp_path)
    pub.publish(a, pages, "root", today=D(10))
    entry = {"superseded": "2026-01-01", "sha256": _sha(b"SYNTHETIC")}
    planted = json.dumps({key: entry}, indent=2, sort_keys=True) + "\n"
    (pages / "retention.json").write_bytes(planted.encode("utf-8"))
    git_config = (pages / ".git" / "config").read_bytes()
    index = (pages / "index.html").read_bytes()
    with pytest.raises(pub.PublishError) as refused:
        pub.publish(a, pages, "root", today=D(20))
    assert str(refused.value) == "Not published: retention.json in the root folder is not valid."
    assert (pages / ".git" / "config").read_bytes() == git_config
    assert (pages / "index.html").read_bytes() == index
    assert (pages / "retention.json").read_bytes() == planted.encode("utf-8")


def test_root_publish_deletes_try(tmp_path):
    pub = load_tool("publish_gh_pages.py")
    a, _b, _m = make_two_builds(tmp_path)
    pages = make_pages(tmp_path)
    pub.publish(a, pages, "try", today=D(10))
    assert (pages / "try").is_dir()
    pub.publish(a, pages, "root", today=D(11))
    assert not (pages / "try").exists()
    assert (pages / "index.html").read_bytes() == (a / "index.html").read_bytes()
    assert (pages / "retention.json").read_bytes() == b"{}\n"


def test_try_publish_keeps_the_root_forwarder(tmp_path):
    pub = load_tool("publish_gh_pages.py")
    a, _b, _m = make_two_builds(tmp_path)
    pages = make_pages(tmp_path)
    head = git(pages, "rev-parse", "HEAD").stdout
    pub.publish(a, pages, "try", today=D(10))
    forwarder = b"<!-- SYNTHETIC forwarder -->\n"
    assert (pages / "index.html").read_bytes() == forwarder
    assert (pages / "404.html").read_bytes() == forwarder
    assert (pages / ".nojekyll").read_bytes() == b""
    assert not (pages / "retention.json").exists()
    assert git(pages, "rev-parse", "HEAD").stdout == head
    status = git(pages, "status", "--porcelain", "--untracked-files=all").stdout.decode().splitlines()
    assert status and all(line.startswith("?? try/") for line in status)


@pytest.mark.parametrize("target", ["try", "root"])
def test_published_tree_passes_the_gh_pages_guard(tmp_path, target):
    pub = load_tool("publish_gh_pages.py")
    a, b, m = make_two_builds(tmp_path)
    pages = make_pages(tmp_path)
    for build, day in ((a, 10), (b, 12)):
        pub.publish(build, pages, target, today=D(day))
        git(pages, "add", "-A")
        done = run_tool(
            "check_data_guard.py", "gh-pages", str(pages), "--index", "--target", target,
            "--site", str(build), "--manifest", str(manifest_file(tmp_path, m)),
        )
        assert done.returncode == 0, done.stdout
        assert done.stdout.splitlines()[-1] == "Data guard: OK (gh-pages)"
    sub = "" if target == "root" else "try"
    assert "assets/old-0001.js" in retained(pages, sub)


def test_an_unchanged_build_changes_nothing(tmp_path):
    pub = load_tool("publish_gh_pages.py")
    a, _b, _m = make_two_builds(tmp_path)
    pages = make_pages(tmp_path)
    pub.publish(a, pages, "try", today=D(10))
    git(pages, "add", "-A")
    git(pages, "commit", "-q", "-m", "SYNTHETIC publish")
    done = run_tool(
        "publish_gh_pages.py", "--site", str(a), "--pages", str(pages), "--target", "try",
        "--keep-days", "7", "--today", "2026-01-11",
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.strip() == "Published try: retention.json lists 0 file(s)"
    assert git(pages, "status", "--porcelain").stdout == b""


@pytest.mark.parametrize("which", ["plain", "subfolder", "repo-root"])
def test_pages_must_be_a_separate_checkout(tmp_path, monkeypatch, capsys, which):
    pub = load_tool("publish_gh_pages.py")
    a, _b, _m = make_two_builds(tmp_path)
    pages = make_pages(tmp_path)
    if which == "plain":
        target = tmp_path / "plain"
        target.mkdir()
    elif which == "subfolder":
        target = pages / "sub"
        target.mkdir()
    else:
        target = pages
        monkeypatch.setattr(pub, "REPO_ROOT", pages)
    assert pub.main(["--site", str(a), "--pages", str(target), "--target", "try"]) == 2
    assert capsys.readouterr().out.startswith("Refusing to publish:")
    assert not (target / "try").exists()


# --------------------------------------------------------------------------- #
# Parity harness, native side (spec 10.3, 10.6)
# --------------------------------------------------------------------------- #
PDF_MAGIC = b"%" + b"PDF-"


def _fixtures_module():
    spec = importlib.util.spec_from_file_location(
        "pages_tool_pdf_fixtures", REPO_ROOT / "backend" / "tests" / "test_pdf_fixtures.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _render(report) -> bytes:
    from backend.api.services import ReportServices

    return ReportServices().render_pdf(report)


def test_large_workbook_has_three_tabs_of_1500_rows():
    from backend.api.services import ReportServices

    mlw = load_tool("make_large_workbook.py")
    report = ReportServices().build_report(mlw.build_large_workbook(), "large.xlsx")
    assert len(report.analyses) == 3
    assert all(len(s.analysis.rows) == 1500 for s in report.analyses)
    assert report.can_export is True


def test_native_outputs_writes_every_requested_case(tmp_path):
    no = load_tool("parity/native_outputs.py")
    done = subprocess.run(
        [sys.executable, str(REPO_ROOT / "tools/pages/parity/native_outputs.py"),
         "--out", str(tmp_path), "--only", "clean,edge"],
        capture_output=True, timeout=600,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    written = {p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()}
    assert written == {
        "workbooks/clean.xlsx", "workbooks/edge.xlsx", "native/clean.json", "native/clean.pdf",
        "native/edge.json", "native/dispatch-edge.json",
    }
    assert (tmp_path / "native/clean.pdf").read_bytes().startswith(PDF_MAGIC)
    d = json.loads((tmp_path / "native/dispatch-edge.json").read_text(encoding="utf-8"))
    assert [e["step"] for e in d] == list(no.DISPATCH_STEPS)
    assert [e["status"] for e in d] == [409, 200, 200, 200, 409]
    assert d[0]["error_count"] == 3
    assert d[4]["error_count"] == 1
    assert d[2]["json"] is None
    assert all(set(e) == {"step", "status", "detail", "error_count", "json"} for e in d)


def test_compare_pdfs_equal_for_two_renders_of_one_report():
    cmp = load_tool("parity/compare.py")
    report = _fixtures_module().normal_report()
    assert cmp.compare_pdfs(_render(report), _render(report)) == []


def test_compare_pdfs_detects_changed_content():
    cmp = load_tool("parity/compare.py")
    report = _fixtures_module().normal_report()
    other = report.model_copy(update={"station": "SYNTHETIC Changed Station"})
    assert cmp.compare_pdfs(_render(report), _render(other)) != []


def test_normalise_report_drops_ids(synthetic_tool):
    from backend.api.services import ReportServices

    cmp = load_tool("parity/compare.py")
    data = synthetic_tool.build_clean_workbook()
    texts = [ReportServices().build_report(data, "clean.xlsx").model_dump_json() for _ in range(2)]
    assert texts[0] != texts[1]
    a, b = (cmp.normalise_report(t) for t in texts)
    assert a == b
    assert "report_id" not in a and "generated_at" not in a


def test_compare_dispatch_detects_a_status_difference():
    import copy

    no = load_tool("parity/native_outputs.py")
    cmp = load_tool("parity/compare.py")
    native = [
        {"step": s, "status": 200, "detail": None, "error_count": None, "json": None}
        for s in no.DISPATCH_STEPS
    ]
    other = copy.deepcopy(native)
    assert cmp.compare_dispatch(native, other) == []
    next(e for e in other if e["step"] == "undo-one")["status"] = 500
    lines = cmp.compare_dispatch(native, other)
    assert len(lines) == 1 and "undo-one" in lines[0]


def test_summary_lists_each_figure_next_to_its_ci_budget(tmp_path, monkeypatch):
    cmp = load_tool("parity/compare.py")
    (tmp_path / "pyodide").mkdir()
    (tmp_path / "pyodide" / "metrics.json").write_text(json.dumps({
        "engine_ready_ms": 1234,
        "cases": {
            "sample": {"read_ms": 50, "pdf_ms": 60},
            "clean": {"read_ms": 7, "pdf_ms": 8},
            "large": {"read_ms": 900, "pdf_ms": 1900},
        },
        "heap_bytes_large": 5,
    }), encoding="utf-8")
    target = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(target))
    table = cmp.summary(tmp_path)
    lines = table.splitlines()
    for row in (
        "| engine_ready_ms | 1234 | 20000 |", "| sample.read_ms | 50 | 3000 |",
        "| sample.pdf_ms | 60 | 10000 |", "| large.pdf_ms | 1900 | 300000 |",
        "| clean.read_ms | 7 | — |", "| heap_bytes_large | 5 | 1073741824 |",
    ):
        assert row in lines
    written = target.read_text(encoding="utf-8")
    assert table in written
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    assert cmp.summary(tmp_path) == table
    assert target.read_text(encoding="utf-8") == written


def test_run_parity_refuses_an_unignored_out(tmp_path):
    repo = make_repo(tmp_path)
    done = subprocess.run(
        ["node", str(REPO_ROOT / "tools/pages/parity/run_parity.mjs"),
         "--site", "x", "--engine-paths", "y", "--out", str(repo / "out")],
        cwd=repo, capture_output=True, text=True, timeout=60,
    )
    assert done.returncode == 2, done.stdout + done.stderr
    assert "Refusing to write inside the work tree: " in done.stderr
    assert "is not ignored by git" in done.stderr
    assert not (repo / "out").exists()


INTEGRITY_LINE = 'integrity: pyodide/integrity.json must be {"core_name_mismatch_failed": true}'


@pytest.mark.parametrize("text, ok", [
    ('{"core_name_mismatch_failed": true}', True),
    ('{"core_name_mismatch_failed": false}', False),
    ('{"core_name_mismatch_failed": true, "wheel_tamper_failed": true}', False),
    ('{}', False),
    ('[true]', False),
    ('not json', False),
])
def test_compare_all_integrity_is_exactly_the_core_name_check(tmp_path, text, ok):
    cmp = load_tool("parity/compare.py")
    (tmp_path / "pyodide").mkdir()
    (tmp_path / "pyodide" / "integrity.json").write_text(text, encoding="utf-8")
    lines = [x for x in cmp.compare_all(tmp_path) if x.startswith("integrity")]
    assert lines == ([] if ok else [INTEGRITY_LINE])


def test_compare_all_reports_a_missing_integrity_file(tmp_path):
    cmp = load_tool("parity/compare.py")
    assert "missing: pyodide/integrity.json" in cmp.compare_all(tmp_path)


# ---- Task 25: local Pages server, logging proxy, writing tools -----------------------------------

BASE = "/FMEA-Genco/try/"


@contextlib.contextmanager
def run_server(server):
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)


def fetch(port: int, method: str, path: str):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request(method, path)
        resp = conn.getresponse()
        return resp.status, {k.lower(): v for k, v in resp.getheaders()}, resp.read()
    finally:
        conn.close()


def make_site_server(tmp_path: Path, files: dict[str, bytes], faults_text: str | None = None):
    serve = load_tool("serve_site.py")
    root = tmp_path / "site"
    root.mkdir()
    for name, data in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    log = tmp_path / "logs" / "site.jsonl"
    log.parent.mkdir(exist_ok=True)
    faults = tmp_path / "logs" / "faults.txt"
    if faults_text is not None:
        faults.write_text(faults_text, encoding="utf-8")
    return serve.make_server(root, BASE, 0, log, faults), log, faults


MIME_CASES = [
    ("index.html", "text/html; charset=utf-8"),
    ("a.js", "text/javascript; charset=utf-8"),
    ("a.mjs", "text/javascript; charset=utf-8"),
    ("a.css", "text/css; charset=utf-8"),
    ("a.json", "application/json"),
    ("a.wasm", "application/wasm"),
    ("a.zip", "application/zip"),
    ("a.whl", "application/octet-stream"),
    ("a.png", "image/png"),
    ("a.svg", "image/svg+xml"),
    ("a.woff2", "font/woff2"),
    ("a.txt", "text/plain; charset=utf-8"),
    ("a.bin", "application/octet-stream"),
]


@pytest.mark.parametrize("name, mime", MIME_CASES)
def test_serve_site_mime_types_and_cache_header(tmp_path, name, mime):
    server, _, _ = make_site_server(tmp_path, {name: b"x"})
    with run_server(server) as port:
        status, headers, body = fetch(port, "GET", BASE + name)
    assert status == 200 and body == b"x"
    assert headers["content-type"] == mime
    assert headers["cache-control"] == "max-age=600"
    assert "content-security-policy" not in headers


def test_serve_site_base_path_and_folder_index(tmp_path):
    (tmp_path / "secret.txt").write_text("s", encoding="utf-8")
    server, _, _ = make_site_server(
        tmp_path, {"index.html": b"<html>i</html>", "engine/readme.txt": b"r"}
    )
    with run_server(server) as port:
        _, _, a = fetch(port, "GET", BASE)
        _, _, b = fetch(port, "GET", BASE + "index.html")
        assert a == b == b"<html>i</html>"
        for path in ("/", "/FMEA-Genco/other.txt", BASE + "missing.js", BASE + "engine/",
                     "/FMEA-Genco/try/../secret.txt", BASE + "%2e%2e/secret.txt"):
            assert fetch(port, "GET", path)[0] == 404, path
        assert fetch(port, "POST", BASE)[0] == 405
        assert fetch(port, "PUT", BASE)[0] == 405
        status, _, body = fetch(port, "HEAD", BASE)
        assert status == 200 and body == b""


def test_serve_site_faults_answer_404_no_store_and_clear(tmp_path):
    path = BASE + "engine/py-x/pyodide.asm.wasm"
    server, _, faults = make_site_server(
        tmp_path, {"engine/py-x/pyodide.asm.wasm": b"w"}, "pyodide.asm.wasm\n"
    )
    with run_server(server) as port:
        status, headers, _ = fetch(port, "GET", path)
        assert status == 404 and headers["cache-control"] == "no-store"
        faults.write_text("", encoding="utf-8")
        status, headers, _ = fetch(port, "GET", path)
        assert status == 200 and headers["cache-control"] == "max-age=600"
        faults.unlink()
        assert fetch(port, "GET", path)[0] == 200


def test_serve_site_corrupt_fault_changes_one_byte(tmp_path):
    data = bytes(range(256)) * 4
    small = bytes(range(10))
    server, log, faults = make_site_server(
        tmp_path, {"a.whl": data, "s.whl": small}, "corrupt a.whl\ncorrupt s.whl\n"
    )
    with run_server(server) as port:
        status, headers, body = fetch(port, "GET", BASE + "a.whl")
        assert status == 200
        assert headers["content-type"] == "application/octet-stream"
        assert headers["cache-control"] == "no-store"
        assert len(body) == len(data)
        diff = [i for i in range(len(data)) if body[i] != data[i]]
        assert diff == [10] and body[10] == data[10] ^ 0xFF
        # A file of 10 bytes or fewer has no byte at offset 10: served unchanged, still no-store.
        status, headers, body = fetch(port, "GET", BASE + "s.whl")
        assert status == 200 and body == small and headers["cache-control"] == "no-store"
        faults.write_text("", encoding="utf-8")
        status, headers, body = fetch(port, "GET", BASE + "a.whl")
        assert status == 200 and body == data and headers["cache-control"] == "max-age=600"
    assert json.loads(log.read_text(encoding="utf-8").splitlines()[0])["status"] == 200


def test_serve_site_logs_every_request(tmp_path):
    server, log, _ = make_site_server(tmp_path, {"a.txt": b"x"})
    with run_server(server) as port:
        fetch(port, "GET", BASE + "a.txt?q=1")
        fetch(port, "HEAD", BASE + "a.txt")
        fetch(port, "POST", BASE + "a.txt")
        fetch(port, "GET", BASE + "nope.txt")
    lines = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    assert lines == [
        {"method": "GET", "path": BASE + "a.txt?q=1", "status": 200},
        {"method": "HEAD", "path": BASE + "a.txt", "status": 200},
        {"method": "POST", "path": BASE + "a.txt", "status": 405},
        {"method": "GET", "path": BASE + "nope.txt", "status": 404},
    ]
    serve = load_tool("serve_site.py")
    site = tmp_path / "site"
    assert serve.main(["--root", str(site), "--base", BASE, "--port", "0",
                       "--log", str(site / "log.jsonl")]) == 2


def test_serve_site_custom_methods_give_405_and_a_log_line(tmp_path):
    server, log, _ = make_site_server(tmp_path, {"a.txt": b"x"})
    with run_server(server) as port:
        for method in ("FOO", "PROPFIND", "TRACE"):
            assert fetch(port, method, BASE + "a.txt")[0] == 405, method
        # a 405 to a POST with a body must not leave the body to be read as the next request
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("POST", BASE + "a.txt", body=b"GET /FMEA-Genco/try/a.txt HTTP/1.1\r\n\r\n" * 3)
        resp = conn.getresponse()
        resp.read()
        assert resp.status == 405
        conn.close()
        assert fetch(port, "GET", BASE + "a.txt")[0] == 200
    lines = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    assert [(x["method"], x["status"]) for x in lines] == [
        ("FOO", 405), ("PROPFIND", 405), ("TRACE", 405), ("POST", 405), ("GET", 200),
    ]


def test_logging_proxy_refuses_and_logs_connect_and_get(tmp_path):
    proxy = load_tool("e2e/logging_proxy.py")
    log = tmp_path / "proxy.jsonl"
    with run_server(proxy.make_proxy(0, log)) as port:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("CONNECT", "example.invalid:443")
        assert conn.getresponse().status == 403
        conn.close()
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("GET", "http://fmea-leak-check.invalid/")
        assert conn.getresponse().status == 403
        conn.close()
    lines = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    assert lines == [
        {"method": "CONNECT", "host": "example.invalid"},
        {"method": "GET", "host": "fmea-leak-check.invalid"},
    ]


WRITING_TOOLS = [
    ("fetch_engine.py", ["--cache", "{out}"]),
    ("build_core_bundle.py", ["--cache", "{d}", "--out", "{out}"]),
    ("assemble_site.py", ["--target", "try", "--cache", "{d}", "--core", "{d}", "--meta", "{out}"]),
    ("make_large_workbook.py", ["--out", "{out}"]),
    ("parity/native_outputs.py", ["--out", "{out}"]),
    ("serve_site.py", ["--root", "{d}", "--base", BASE, "--port", "0", "--log", "{out}/log.jsonl"]),
    ("e2e/logging_proxy.py", ["--port", "0", "--log", "{out}/log.jsonl"]),
]


@pytest.mark.parametrize("tool, args", WRITING_TOOLS, ids=[t for t, _ in WRITING_TOOLS])
def test_every_writing_tool_refuses_an_unignored_path_in_the_work_tree(tmp_path, tool, args):
    repo = make_repo(tmp_path / "repo")
    out, d = repo / "out", tmp_path / "dummy"
    env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_ACTIONS", "GITHUB_STEP_SUMMARY")}
    done = subprocess.run(
        [sys.executable, str(REPO_ROOT / "tools/pages" / tool),
         *[a.format(out=out, d=d) for a in args]],
        cwd=repo, capture_output=True, text=True, timeout=60, env=env,
    )
    assert done.returncode == 2, done.stdout + done.stderr
    assert "Refusing to write inside the work tree: " in done.stderr
    assert "is not ignored by git" in done.stderr
    assert not out.exists()


# ---------------------------------------------------------------- Task 28: .github/workflows/pages.yml

from collections.abc import Iterable  # noqa: E402

WORKFLOW = REPO_ROOT / ".github" / "workflows" / "pages.yml"
TEMP = "${{ runner.temp }}"
BASE_EXPR = "${{ github.ref_name == 'main' && '/FMEA-Genco/' || '/FMEA-Genco/try/' }}"
TARGET_EXPR = "${{ github.ref_name == 'main' && 'root' || 'try' }}"

# Placeholders, as in spec 7.1: <temp> = TEMP, <B> = the base, <T> = the target (root|try).
E2E_ENV = (
    "FMEA_PAGES_BASE: <B>",
    "FMEA_TEST_PASSWORD_FILE: <temp>/gate-test-password.txt",
    "FMEA_E2E_OUTPUT: <temp>/e2e-results",
    "FMEA_E2E_LOG_DIR: <temp>/e2e-logs",
    "FMEA_PYTHON: ${{ github.workspace }}/.venv-server/Scripts/python.exe",
    "MSYS2_ENV_CONV_EXCL: FMEA_PAGES_BASE",
)

VERIFY_ORDER = (
    "fetch-depth: 0",
    "python tools/pages/check_data_guard.py git --range ${{ github.event.before }}..${{ github.sha }}",
    "python -m venv .venv-server",
    ".venv-server/Scripts/python.exe -m pip install -r requirements-dev.txt",
    ".venv-server/Scripts/python.exe -m pytest -q",
    "python -m venv .venv-browser",
    ".venv-browser/Scripts/python.exe -m pip install -r requirements-dev.txt",
    ".venv-browser/Scripts/python.exe -m pip install pydantic==2.12.5 pydantic-core==2.41.5 pillow==12.2.0",
    ".venv-browser/Scripts/python.exe -m pytest -q",
    r'echo "${{ github.workspace }}\.venv-server\Scripts" >> "$GITHUB_PATH"',
    "npm ci",
    "npm ci",
    "npx playwright install firefox",
    'node --test "tools/pages/unit/*.test.mjs"',
    'python tools/pages/fetch_engine.py --cache "<temp>/engine-cache"',
    'python tools/pages/build_core_bundle.py --cache "<temp>/engine-cache" --out "<temp>/core"',
    "npx vite build --config vite.pages.config.js --mode pages",
    'python tools/pages/assemble_site.py --target <T> --gate-test --cache "<temp>/engine-cache"'
    ' --core "<temp>/core" --meta "<temp>"',
    "python tools/pages/check_default_build.py",
    'python tools/pages/parity/native_outputs.py --out "<temp>/parity"',
    "node tools/pages/parity/run_parity.mjs --site frontend/dist-pages"
    ' --engine-paths "<temp>/core/engine-paths.json" --out "<temp>/parity"',
    'python tools/pages/parity/compare.py all --out "<temp>/parity"',
    "npx playwright test",
    'python tools/pages/check_data_guard.py site frontend/dist-pages --files "<temp>/site-files.sha256"',
    "actions/upload-artifact@",
)

PUBLISH_ORDER = (
    "persist-credentials: false",
    "actions/download-artifact@",
    'python tools/pages/check_password_hash.py --gate-out "<temp>/site/gate.json"',
    "ref: gh-pages",
    'python tools/pages/publish_gh_pages.py --site "<temp>/site" --pages pages --target <T> --keep-days 7',
    "git -C pages add -A",
    'python tools/pages/check_data_guard.py gh-pages pages --index --target <T> --site "<temp>/site"',
    "git diff --cached --quiet",
    "git push origin gh-pages",
    "curl -fsI",
)


def expand(s: str) -> str:
    return s.replace("<temp>", TEMP).replace("<B>", BASE_EXPR).replace("<T>", TARGET_EXPR)


def workflow_text() -> str:
    text = WORKFLOW.read_text(encoding="utf-8").replace("\r\n", "\n")
    assert "\t" not in text
    return text


def job_text(name: str) -> str:
    lines = workflow_text().split("\n")
    start = lines.index(f"  {name}:")
    end = next(
        (i for i in range(start + 1, len(lines)) if re.match(r"^  \S", lines[i])), len(lines)
    )
    return "\n".join(lines[start:end])


def steps_of(job: str) -> list[str]:
    steps: list[list[str]] = []
    for line in job_text(job).split("\n"):
        if line.startswith("      - name: "):
            steps.append([line])
        elif steps:
            steps[-1].append(line)
    return ["\n".join(step) for step in steps]


def _first_missing(text: str, markers: Iterable[str]) -> str | None:
    start = 0
    for marker in markers:
        found = text.find(expand(marker), start)
        if found < 0:
            return marker
        start = found + len(expand(marker))
    return None


def in_order(text: str, markers: Iterable[str]) -> bool:
    return _first_missing(text, markers) is None


def test_workflow_triggers_only_main_push():
    text = workflow_text()
    assert text.count("\non:") == 1
    assert "\non:\n  push:\n    branches:\n      - main\n\n" in text
    assert "feature/browser-edition" not in text
    for trigger in ("pull_request", "workflow_dispatch", "schedule:", "workflow_run", "repository_dispatch"):
        assert trigger not in text, trigger


def test_workflow_actions_are_github_owned_and_pinned_by_sha():
    uses = re.findall(r"uses: (\S+)", workflow_text())
    assert len(uses) == 8, uses
    pinned = re.compile(
        r"^actions/(checkout|setup-python|setup-node|upload-artifact|download-artifact)@[0-9a-f]{40}$"
    )
    for ref in uses:
        assert pinned.match(ref), ref


def test_workflow_concurrency_group():
    text = workflow_text()
    assert text.count("concurrency:") == 1
    assert "\nconcurrency:\n  group: fmea-pages\n  cancel-in-progress: false\n" in text


def test_only_publish_has_write_permission():
    text, verify, publish = workflow_text(), job_text("verify"), job_text("publish")
    assert "    permissions:\n      contents: read\n" in verify
    assert "    permissions:\n      contents: write\n" in publish
    assert text.count(": write") == 1
    assert "vars." not in verify
    assert "secrets." not in text


def test_verify_steps_run_in_spec_order():
    verify = job_text("verify")
    for item in ("runs-on: windows-latest", "shell: bash", "python-version: '3.14.6'", "node-version: '24'"):
        assert item in verify, item
    assert in_order(verify, VERIFY_ORDER), _first_missing(verify, VERIFY_ORDER)
    build = [s for s in steps_of("verify") if "npx vite build --config vite.pages.config.js --mode pages" in s]
    assert len(build) == 1
    assert expand("FMEA_PAGES_BASE: <B>") in build[0]
    assert "MSYS2_ENV_CONV_EXCL: FMEA_PAGES_BASE" in build[0]


def test_publish_checks_hash_and_guard_before_push():
    text, publish = workflow_text(), job_text("publish")
    assert "runs-on: ubuntu-latest" in publish
    assert "needs: verify" in publish
    assert in_order(publish, PUBLISH_ORDER), _first_missing(publish, PUBLISH_ORDER)
    assert text.count("vars.FMEA_PAGES_PASSWORD_HASH") == 1
    holders = [s for s in steps_of("publish") if "vars.FMEA_PAGES_PASSWORD_HASH" in s]
    assert len(holders) == 1
    assert "check_password_hash.py" in holders[0]


def test_workflow_uploads_only_the_site():
    text, verify, publish = workflow_text(), steps_of("verify"), steps_of("publish")
    uploads = [s for s in verify + publish if "actions/upload-artifact@" in s]
    assert len(uploads) == 1
    for item in ("name: site", "path: frontend/dist-pages/", "retention-days: 1", "include-hidden-files: true"):
        assert item in uploads[0], item
    downloads = [s for s in verify + publish if "actions/download-artifact@" in s]
    assert len(downloads) == 1
    assert downloads[0] in publish
    assert "name: site" in downloads[0]
    assert expand("path: <temp>/site") in downloads[0]
    for item in ("test-results", "playwright-report", "actions/cache"):
        assert item not in text, item


def test_only_the_gh_pages_checkout_keeps_credentials():
    verify, publish = steps_of("verify"), steps_of("publish")
    checkouts = [s for s in verify + publish if "actions/checkout@" in s]
    assert len(checkouts) == 3
    pages = [s for s in checkouts if "ref: gh-pages" in s]
    assert len(pages) == 1
    assert pages[0] in publish
    assert "path: pages" in pages[0]
    assert "persist-credentials" not in pages[0]
    others = [s for s in checkouts if "ref: gh-pages" not in s]
    assert len(others) == 2
    for step in others:
        assert "persist-credentials: false" in step


def test_e2e_step_sets_the_ci_environment():
    e2e = [s for s in steps_of("verify") if "npx playwright test" in s]
    assert len(e2e) == 1
    assert "working-directory: tools/pages/e2e" in e2e[0]
    for line in E2E_ENV:
        assert expand(line) in e2e[0], line


def test_publish_post_check_only_warns():
    steps = steps_of("publish")
    pushes = [i for i, s in enumerate(steps) if "git push origin gh-pages" in s]
    assert pushes == [len(steps) - 2]
    last = steps[-1]
    for item in ("continue-on-error: true", "curl -fsI", "GITHUB_STEP_SUMMARY", "::warning::"):
        assert item in last, item
    for item in ("git push", "git revert", "git reset"):
        assert item not in last, item


def test_workflow_comments_stay_in_their_step():
    for chunk in steps_of("verify") + steps_of("publish"):
        lines = [line for line in chunk.split("\n") if line.strip()]
        assert not lines[-1].strip().startswith("#"), lines[0]


def run_compare(out: Path, heap: int, gate: bool) -> subprocess.CompletedProcess[str]:
    (out / "pyodide").mkdir(parents=True)
    metrics = {
        "engine_ready_ms": 1000,
        "cases": {c: {"read_ms": 1, "pdf_ms": 1} for c in ("sample", "edge", "clean", "large")},
        "heap_bytes_large": heap,
    }
    (out / "pyodide" / "metrics.json").write_text(json.dumps(metrics), encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "GITHUB_ACTIONS"}
    env["GITHUB_STEP_SUMMARY"] = str(out / "summary.md")
    args = [sys.executable, str(REPO_ROOT / "tools/pages/parity/compare.py"), "all", "--out", str(out)]
    if gate:
        args.append("--heap-gate")
    return subprocess.run(args, cwd=REPO_ROOT, capture_output=True, text=True, env=env)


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
        assert "| heap_bytes_large | " in result.stdout
        assert "unrecognized arguments" not in result.stderr


def test_workflow_parity_uses_the_heap_gate():
    assert expand('python tools/pages/parity/compare.py all --out "<temp>/parity" --heap-gate') in job_text("verify")


# ---------------------------------------------------------------- Task 30: CI fix 1

# Runs in a fresh interpreter with lxml blocked before openpyxl is imported, as in CI's
# clean venv (no lxml): openpyxl then writes every sheet through et_xmlfile.
_EDGE_WITHOUT_LXML = r"""
import importlib.util, io, json, sys, zipfile
sys.modules["lxml"] = None
root = sys.argv[1]
sys.path.insert(0, root)
import openpyxl
spec = importlib.util.spec_from_file_location("no_lxml_synthetic", root + "/tools/make_synthetic_workbook.py")
synthetic = importlib.util.module_from_spec(spec)
spec.loader.exec_module(synthetic)
data = synthetic.build_edge_case_workbook()
package = zipfile.ZipFile(io.BytesIO(data))
from backend.report.builder import build_report
print(json.dumps({
    "lxml": openpyxl.LXML,
    "doubled_cr": [n for n in package.namelist() if n.startswith("xl/") and b"\r\r\n" in package.read(n)],
    "cell": openpyxl.load_workbook(io.BytesIO(data))["UOIR"]["F7"].value,
    "corrective_action": build_report(data, "SYNTHETIC_edge.xlsx").failure_details[2].corrective_action,
}))
"""


def test_edge_workbook_keeps_its_cr_lf_cell_without_lxml():
    done = subprocess.run(
        [sys.executable, "-I", "-c", _EDGE_WITHOUT_LXML, str(REPO_ROOT)],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=300,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert json.loads(done.stdout.strip().splitlines()[-1]) == {
        "lxml": False,
        "doubled_cr": [],
        "cell": "Replace actuator diaphragm.\r\nRecalibrate positioner.",
        "corrective_action": "Replace actuator diaphragm.\nRecalibrate positioner.",
    }


def test_verify_pytest_shows_progress_and_the_slowest_tests():
    verify = job_text("verify")
    assert "\n    env:\n      PYTHONUNBUFFERED: '1'\n" in verify
    runs = [line.strip() for line in verify.split("\n") if " -m pytest" in line]
    assert runs == [
        ".venv-server/Scripts/python.exe -m pytest -q --durations=25 -o faulthandler_timeout=600",
        ".venv-browser/Scripts/python.exe -m pytest -q --durations=25 -o faulthandler_timeout=600",
    ]
    # A stuck test prints its stack at 10 minutes; a stuck step ends itself at 2 hours.
    for name in ("Tests on the server pins", "Tests on the browser's library versions"):
        step = verify.split("      - name: " + name + "\n", 1)[1].split("\n      - name: ", 1)[0]
        assert "\n        timeout-minutes: 120\n" in "\n" + step + "\n"


def test_e2e_firefox_projects_split_the_pdf_preference():
    # Playwright's Firefox build forces PDFs into downloads: firefox keeps that for the
    # download tests; firefox-pdf turns the viewer on for test 13 (Task 30 ruling, 2026-12-19).
    text = (REPO_ROOT / "tools/pages/e2e/playwright.config.js").read_text(encoding="utf-8")

    def project(name: str) -> str:
        return text.split(f"name: '{name}'", 1)[1].split("\n    },\n", 1)[0]

    def prefs(block: str) -> str:
        return re.search(r"firefoxUserPrefs:\s*\{(.*?)\}", block, re.S).group(1)

    firefox, firefox_pdf = project("firefox"), project("firefox-pdf")
    for block in (firefox, firefox_pdf):
        assert "browserName: 'firefox'" in block
        assert "'network.proxy.allow_hijacking_localhost': false" in prefs(block)
    assert "pdfjs" not in prefs(firefox)
    assert "'pdfjs.disabled'" not in firefox
    assert "'pdfjs.disabled': false" in prefs(firefox_pdf)
    assert "testIgnore: '13-open-in-new-tab.spec.js'," in firefox
    assert "testMatch" not in firefox
    assert "testMatch: ['00-positive-control.spec.js', '13-open-in-new-tab.spec.js']," in firefox_pdf
    assert "testIgnore" not in firefox_pdf


# --- Task 33: README and CONTRACT for the browser edition ---------------------------------

README = REPO_ROOT / "README.md"
CONTRACT = REPO_ROOT / "docs/CONTRACT.md"
SPEC = REPO_ROOT / "docs/superpowers/specs/2026-12-15-browser-edition-design.md"


def _doc_text(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def spec_readme_block() -> str:
    lines = _doc_text(SPEC).split("\n")
    start = next(i for i, ln in enumerate(lines) if ln.startswith("### 9.6 README wording to add"))
    i = start + 1
    while not lines[i].startswith(">"):
        i += 1
    out = []
    while i < len(lines) and lines[i].startswith(">"):
        out.append(lines[i][2:] if lines[i].startswith("> ") else "")
        i += 1
    return "\n".join(out)


def readme_section(title: str) -> str:
    lines = _doc_text(README).split("\n")
    start = lines.index(f"## {title}")
    body = []
    for ln in lines[start + 1 :]:
        if ln == "---":
            break
        body.append(ln)
    return "\n".join(body).strip("\n")


def test_readme_public_site_section_is_the_spec_text():
    text = _doc_text(README)
    assert readme_section("Public site (browser edition)") == spec_readme_block()
    assert text.count("\n## Public site (browser edition)\n") == 1
    assert "15. [Public site (browser edition)](#public-site-browser-edition)" in text


def test_readme_top_lines_drop_the_wake_up_clause():
    lines = _doc_text(README).split("\n")
    assert "wakes up" not in "\n".join(lines[:8])
    assert lines[3] == "(sign in with the account your administrator gave you)."


def test_contract_names_the_browser_edition_interfaces():
    text = _doc_text(CONTRACT)
    for needle in ("class BrowserEngine", "backend/browser/dispatch.py", "upload_rules", "report_rules"):
        assert needle in text
    m = re.search(r"^### 4\.3 ", text, re.M)
    assert m is not None
    assert m.start() < text.index("\n## 5. PDF")
