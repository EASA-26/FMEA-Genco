"""Data guard for the repository (spec 7.2, stdlib only).

Refuses files that look like workbooks, reports, archives or mail files, by
extension and by content, so a renamed file is caught too. It never prints file
content, only ``<path>: <reason>`` lines.

Modes (run from the repository root: ``python -I tools/pages/check_data_guard.py``):
  staged                   every staged file (content from the index)
  git [--range A..B]       every tracked file, plus every file added or changed
                           by each commit of the range (content from that commit)
  site <dir> [--files LIST] [--manifest PATH]
                           an assembled site folder (spec 7.2 site rules)
  gh-pages <dir> [--index] [--target root|try --site DIR] [--manifest PATH]
                           a gh-pages checkout (spec 7.2 gh-pages rules)

Exit codes: 0 = OK, 1 = problems found, 2 = usage error or git failure.

Signatures are written with bytes.fromhex so this file never holds one itself.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path, PurePosixPath

FORBIDDEN_EXTENSIONS: tuple[str, ...] = (
    ".xlsx", ".xlsm", ".xlsb", ".xls", ".xltx", ".xltm", ".ods", ".csv", ".tsv", ".pdf",
    ".doc", ".docx", ".docm", ".ppt", ".pptx", ".odt", ".odp", ".rtf", ".zip", ".7z",
    ".rar", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".whl", ".eml", ".msg", ".har",
)

_PDF = bytes.fromhex("255044462d")  # searched in the first 1024 bytes
_ZIP_START = bytes.fromhex("504b0304")
_ZIP_END = bytes.fromhex("504b0506")  # searched in the last 65,557 bytes
_ZIP_END_WINDOW = 65557
_PDF_WINDOW = 1024

# (kind, signature) tested at the start of the file, in this order.
_START_SIGNATURES: tuple[tuple[str, bytes], ...] = (
    ("an OLE2 office or mail file", bytes.fromhex("d0cf11e0a1b11ae1")),
    ("a gzip archive", bytes.fromhex("1f8b")),
    ("a 7z archive", bytes.fromhex("377abcaf271c")),
    ("a RAR archive", bytes.fromhex("526172211a07")),
    ("an xz archive", bytes.fromhex("fd377a585a00")),
    ("a bzip2 archive", bytes.fromhex("425a68")),
    ("an RTF document", bytes.fromhex("7b5c727466")),
)

REPO_ALLOWLIST: dict[str, str] = {
    "design-preview/front-page-preview-rev4.pdf":
        "d094e2dd414848416aa1cd7c8160693bcf38d0321e818ffca367a9b128762da4",
    "design-preview/front-page-preview-rev5-liberation.pdf":
        "c64ae7b5c6b8fa22da5b4dd8b10bd91769cbc1dbcfbaad6a2336cd11ef6bbff9",
}

IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")
IMAGE_FOLDERS = (
    "frontend/src/assets/",
    "frontend/dist/assets/",
    "backend/assets/",
    "design-preview/",
)

_DIST_ASSET_SUFFIXES = (".js", ".css", ".png", ".woff2", ".svg")

SUMMARY_TAIL = "Nothing may be committed or published."


class GitError(Exception):
    """A git command failed; the message names what could not be read."""


def forbidden_type(path: str, data: bytes) -> str | None:
    """Reason text if the path or content looks like a forbidden type, else None."""
    lowered = path.lower()
    for ext in FORBIDDEN_EXTENSIONS:
        if lowered.endswith(ext):
            return f"forbidden file type ({ext})"
    if _PDF in data[:_PDF_WINDOW]:
        return "content looks like a PDF"
    if data.startswith(_ZIP_START) or _ZIP_END in data[-_ZIP_END_WINDOW:]:
        return "content looks like a zip archive"
    for kind, signature in _START_SIGNATURES:
        if data.startswith(signature):
            return f"content looks like {kind}"
    return None


def path_rule(path: str) -> str | None:
    """Reason text if the path breaks a spec 7.2 path rule, else None."""
    posix = PurePosixPath(path).as_posix()
    lowered = posix.lower()
    if posix.startswith("frontend/public/") and posix != "frontend/public/favicon.svg":
        return "only favicon.svg may be committed in frontend/public/"
    if posix.startswith("frontend/dist/"):
        rest = posix[len("frontend/dist/"):]
        if rest in ("index.html", "favicon.svg"):
            return None
        if (
            rest.startswith("assets/")
            and "/" not in rest[len("assets/"):]
            and lowered.endswith(_DIST_ASSET_SUFFIXES)
        ):
            return None
        return "not an allowed build file in frontend/dist/"
    if lowered.endswith(IMAGE_EXTENSIONS) and not posix.startswith(IMAGE_FOLDERS):
        return "image outside the asset folders"
    return None


def check_repo_file(path: str, data: bytes) -> list[str]:
    """Reasons a repository file is refused (empty list = fine)."""
    pinned = REPO_ALLOWLIST.get(path)
    if pinned is not None:
        if hashlib.sha256(data).hexdigest() == pinned:
            return []
        return ["allowlisted name with other content (sha256 differs from the pin)"]
    reasons: list[str] = []
    reason = forbidden_type(path, data)
    if reason:
        reasons.append(reason)
    reason = path_rule(path)
    if reason:
        reasons.append(reason)
    return reasons


def _run(repo: Path, what: str, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args], capture_output=True, check=False
        )
    except OSError as exc:
        raise GitError(what) from exc
    if check and result.returncode != 0:
        raise GitError(what)
    return result


def _decode(raw: bytes, what: str) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise GitError(what) from exc


def _problems(path: str, data: bytes, suffix: str = "") -> list[str]:
    return [f"{path}: {reason}{suffix}" for reason in check_repo_file(path, data)]


def _raw_entries(output: bytes, what: str) -> list[tuple[str, str, str]]:
    """Parse ``--raw -z --no-abbrev`` output into (path, destination oid, destination mode).

    A rename or copy (R/C) carries two paths; the destination path is checked.
    """
    tokens = output.split(b"\0")
    entries: list[tuple[str, str, str]] = []
    i = 0
    while i < len(tokens):
        meta = tokens[i]
        if not meta:
            i += 1
            continue
        fields = _decode(meta, what).split(" ")
        if not fields[0].startswith(":") or len(fields) < 5:
            raise GitError(what)
        status = fields[4]
        take = 2 if status[:1] in ("R", "C") else 1
        if i + take >= len(tokens):
            raise GitError(what)
        path = _decode(tokens[i + take], what)
        entries.append((path, fields[3], fields[1]))
        i += 1 + take
    return entries


def _read_blobs(repo: Path, oids: list[str], what: str) -> list[bytes]:
    """Read every blob through one ``git cat-file --batch`` process, in order."""
    if not oids:
        return []
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), "cat-file", "--batch"],
            input="".join(f"{oid}\n" for oid in oids).encode("ascii"),
            capture_output=True,
            check=False,
        )
    except (OSError, UnicodeEncodeError) as exc:
        raise GitError(what) from exc
    if result.returncode != 0:
        raise GitError(what)
    out = result.stdout
    pos = 0
    blobs: list[bytes] = []
    for oid in oids:
        newline = out.find(b"\n", pos)
        if newline < 0:
            raise GitError(what)
        header = out[pos:newline].split(b" ")
        if len(header) != 3 or header[1] != b"blob" or not header[2].isdigit():
            raise GitError(what)
        size = int(header[2])
        start = newline + 1
        if start + size > len(out):
            raise GitError(what)
        blobs.append(out[start:start + size])
        pos = start + size + 1
    return blobs


def _check_entries(
    repo: Path, entries: list[tuple[str, str, str]], what: str, suffix: str = ""
) -> list[str]:
    for path, _oid, mode in entries:
        if mode == "160000":
            raise GitError(f"{path} ({what})")
    blobs = _read_blobs(repo, [oid for _p, oid, _m in entries], what)
    problems: list[str] = []
    for (path, _oid, _mode), data in zip(entries, blobs):
        problems.extend(_problems(path, data, suffix))
    return problems


def check_staged(repo: Path) -> list[str]:
    what = "the staged files"
    out = _run(
        repo, what,
        "diff", "--cached", "--raw", "-z", "--no-abbrev", "--diff-filter=ACMRT",
    ).stdout
    return _check_entries(repo, _raw_entries(out, what), what)


def _commits_for(repo: Path, rev_range: str) -> list[str]:
    base, _, tip = rev_range.partition("..")
    if set(base) == {"0"}:
        scan_all = True
    elif _run(repo, "the range base", "cat-file", "-e", f"{base}^{{commit}}", check=False).returncode != 0:
        scan_all = True
    else:
        ancestor = _run(
            repo, "the range ancestry", "merge-base", "--is-ancestor", base, tip, check=False
        )
        scan_all = ancestor.returncode != 0
    spec = tip if scan_all else f"{base}..{tip}"
    out = _run(repo, "the commit list", "rev-list", spec).stdout.decode("utf-8")
    return out.split()


def check_git(repo: Path, rev_range: str | None) -> list[str]:
    what = "the tracked files"
    out = _run(repo, what, "ls-files", "-s", "-z").stdout
    entries: list[tuple[str, str, str]] = []
    for item in out.split(b"\0"):
        if not item:
            continue
        meta, tab, raw_path = item.partition(b"\t")
        fields = _decode(meta, what).split(" ")
        if not tab or len(fields) != 3 or fields[2] != "0":
            raise GitError(what)
        entries.append((_decode(raw_path, what), fields[1], fields[0]))
    problems = _check_entries(repo, entries, what)
    if rev_range:
        for sha in _commits_for(repo, rev_range):
            what = f"commit {sha[:12]}"
            out = _run(
                repo, what,
                "diff-tree", "-r", "-z", "--raw", "--no-abbrev", "--no-commit-id", "--root",
                "-m", "--first-parent", "--diff-filter=ACMRT", sha,
            ).stdout
            problems.extend(
                _check_entries(repo, _raw_entries(out, what), what, f" (commit {sha[:12]})")
            )
    return problems


# ---------------------------------------------------------------- site and gh-pages (spec 7.2, 7.4)

PYODIDE_VERSION = "314.0.8"

CORE_FILES: tuple[str, ...] = (
    "backend/__init__.py", "backend/settings.py",
    "backend/api/__init__.py", "backend/api/services.py", "backend/api/upload_rules.py",
    "backend/api/report_rules.py",
    "backend/browser/__init__.py", "backend/browser/dispatch.py",
    "backend/sessions/__init__.py", "backend/sessions/store.py",
)
CORE_DIRS: tuple[str, ...] = ("backend/config/", "backend/excel/", "backend/report/", "backend/pdf/")
ASSET_BINARY: tuple[str, ...] = (
    "backend/assets/fonts/LiberationSans-Regular.ttf",
    "backend/assets/fonts/LiberationSans-Bold.ttf",
    "backend/assets/fonts/LiberationSans-Italic.ttf",
    "backend/assets/fonts/LiberationSans-BoldItalic.ttf",
    "backend/assets/tnb-genco-logo.png",
)
ASSET_TEXT: tuple[str, ...] = ("backend/assets/fonts/LICENSE-LiberationFonts.txt",)
FIXED_NAMES: tuple[str, ...] = (
    "index.html", "404.html", ".nojekyll", "favicon.svg", "gate.json", "retention.json",
)
RETAINED_ENGINE_NAME = re.compile(
    r"pyodide\.mjs|pyodide\.asm\.mjs|pyodide\.asm\.wasm|python_stdlib\.zip|fmea-lock\.json"
    r"|[A-Za-z0-9_.!+-]+\.whl"
)
DEFAULT_MANIFEST = Path(__file__).with_name("engine-manifest.json")

_ASSET_FILE = re.compile(r"assets/[^/]+\.(?:js|css|png|woff2)")
_NAMED_JSON = re.compile(r"engine/(fmea-core|fmea-assets)-([0-9a-f]{12})\.json")
_ENGINE_FOLDER = re.compile(r"engine/(py-" + re.escape(PYODIDE_VERSION) + r"-[0-9a-f]{12})/([^/]+)")
_SHA256 = re.compile(r"[0-9a-f]{64}")
LOCK_NAME = "fmea-lock.json"


def core_path_allowed(path: str) -> bool:
    if path in CORE_FILES:
        return True
    for folder in CORE_DIRS:
        if path.startswith(folder) and path.endswith(".py") and "/" not in path[len(folder):]:
            return True
    return False


def asset_path_allowed(path: str) -> bool:
    return path in ASSET_BINARY or path in ASSET_TEXT


def canonical_json(obj: object) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def engine_folder_name(manifest: dict, lock_bytes: bytes) -> str:
    digest = hashlib.sha256(canonical_json(manifest) + lock_bytes).hexdigest()[:12]
    return f"py-{PYODIDE_VERSION}-{digest}"


def named_hash_ok(name: str, data: bytes) -> bool:
    match = re.fullmatch(r"(?:fmea-core|fmea-assets)-([0-9a-f]{12})\.json", name)
    return bool(match) and match.group(1) == hashlib.sha256(data).hexdigest()[:12]


def site_path_kind(relpath: str, engine_names: frozenset[str]) -> str | None:
    if relpath in FIXED_NAMES:
        return "fixed"
    if _ASSET_FILE.fullmatch(relpath):
        return "asset"
    named = _NAMED_JSON.fullmatch(relpath)
    if named:
        return "core" if named.group(1) == "fmea-core" else "assets-json"
    folder = _ENGINE_FOLDER.fullmatch(relpath)
    if folder and (folder.group(2) in engine_names or folder.group(2) == LOCK_NAME):
        return "engine"
    return None


def retained_engine_names(relpath: str) -> frozenset[str]:
    name = relpath.rpartition("/")[2]
    return frozenset({name}) if RETAINED_ENGINE_NAME.fullmatch(name) else frozenset()


def load_manifest(path: Path) -> dict:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("v") != 1 or isinstance(manifest.get("v"), bool):
        raise ValueError("manifest: v must be 1")
    if manifest.get("pyodide") != PYODIDE_VERSION:
        raise ValueError("manifest: pyodide version differs")
    files = manifest.get("files")
    if not isinstance(files, list):
        raise ValueError("manifest: files must be a list")
    seen: set[str] = set()
    for entry in files:
        if (
            not isinstance(entry, dict)
            or not isinstance(entry.get("name"), str)
            or not isinstance(entry.get("sha256"), str)
            or not _SHA256.fullmatch(entry["sha256"])
            or entry["name"] in seen
        ):
            raise ValueError("manifest: bad or duplicate file entry")
        seen.add(entry["name"])
    return manifest


def _walk(root: Path) -> tuple[dict[str, str], list[str]]:
    """(regular files -> sha256, non-regular entries) under root; links are never followed."""
    hashes: dict[str, str] = {}
    irregular: list[str] = []

    def visit(folder: Path, prefix: str) -> None:
        with os.scandir(folder) as scan:
            entries = sorted(scan, key=lambda e: e.name)
        for entry in entries:
            rel = prefix + entry.name
            if not prefix and entry.name == ".git":
                continue
            junction = getattr(entry, "is_junction", lambda: False)()
            if entry.is_symlink() or junction:
                irregular.append(rel)
            elif entry.is_dir(follow_symlinks=False):
                visit(Path(entry.path), rel + "/")
            elif entry.is_file(follow_symlinks=False):
                hashes[rel] = hashlib.sha256(Path(entry.path).read_bytes()).hexdigest()
            else:
                irregular.append(rel)

    visit(root, "")
    return hashes, irregular


def tree_hashes(root: Path) -> dict[str, str]:
    return _walk(root)[0]


def irregular_paths(root: Path) -> list[str]:
    """Symlinks, junctions and other entries that are neither a regular file nor a folder."""
    return _walk(root)[1]


def write_hash_list(path: Path, tree: dict[str, str]) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        for rel in sorted(tree):
            handle.write(f"{tree[rel]}  {rel}\n")


def read_hash_list(path: Path) -> dict[str, str]:
    tree: dict[str, str] = {}
    with open(path, encoding="utf-8", newline="") as handle:
        for line in handle.read().split("\n"):
            if not line:
                continue
            digest, sep, rel = line.partition("  ")
            if not sep or not _SHA256.fullmatch(digest) or not rel:
                raise ValueError(f"bad hash list line in {path}")
            tree[rel] = digest
    return tree


def _manifest_names(manifest: dict) -> frozenset[str]:
    return frozenset(entry["name"] for entry in manifest["files"])


def _plain_object(data: bytes) -> object:
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None


def _is_str_map(value: object) -> bool:
    return isinstance(value, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in value.items())


def _bundle_problems(rel: str, kind: str, data: bytes, prefix: str) -> list[str]:
    """Rules 4 of the site checks: a core or assets JSON."""
    path = prefix + rel
    if not named_hash_ok(rel.rpartition("/")[2], data):
        return [f"{path}: name does not match its content"]
    obj = _plain_object(data)
    if (
        not isinstance(obj, dict)
        or set(obj) != {"v", "files", "binary"}
        or obj["v"] != 1 or isinstance(obj["v"], bool)
        or not _is_str_map(obj["files"]) or not _is_str_map(obj["binary"])
        or (kind == "core" and obj["binary"])
    ):
        return [f"{path}: not a valid core or assets JSON"]
    problems: list[str] = []
    if kind == "core":
        for key in obj["files"]:
            if not core_path_allowed(key):
                problems.append(f"{path}: lists a path outside the core allowlist: {key}")
    else:
        for key in (*obj["files"], *obj["binary"]):
            if not asset_path_allowed(key):
                problems.append(f"{path}: lists a path outside the asset allowlist: {key}")
    return problems


def _site_problems(files: dict[str, bytes], manifest: dict, prefix: str = "") -> list[str]:
    """Spec 7.2 site rules over {relpath: bytes}; paths are reported as prefix + relpath."""
    names = _manifest_names(manifest)
    pinned = {entry["name"]: entry["sha256"] for entry in manifest["files"]}
    problems: list[str] = []
    folders: dict[str, dict[str, bytes]] = {}
    for rel in sorted(files):
        data = files[rel]
        path = prefix + rel
        kind = site_path_kind(rel, names)
        if kind is None:
            problems.append(f"{path}: not on the site allowlist")
        elif kind == "engine":
            match = _ENGINE_FOLDER.fullmatch(rel)
            folders.setdefault(match.group(1), {})[match.group(2)] = data
        elif kind in ("core", "assets-json"):
            problems.extend(_bundle_problems(rel, "core" if kind == "core" else "assets", data, prefix))
        if rel == "gate.json":
            obj = _plain_object(data)
            if not (
                isinstance(obj, dict) and set(obj) == {"v", "hash"}
                and isinstance(obj["v"], int) and not isinstance(obj["v"], bool) and obj["v"] == 1
                and isinstance(obj["hash"], str)
            ):
                problems.append(f'{path}: must be exactly {{"v": 1, "hash": <string>}}')
        pinned_engine_file = kind == "engine" and _ENGINE_FOLDER.fullmatch(rel).group(2) in names
        reason = forbidden_type(rel, data)
        if reason and not pinned_engine_file:
            problems.append(f"{path}: {reason} outside the pinned engine files")
    nojekyll = files.get(".nojekyll")
    if nojekyll is None or nojekyll != b"":
        problems.append(f"{prefix}.nojekyll: must exist and be empty")
    for folder, held in sorted(folders.items()):
        base = f"{prefix}engine/{folder}"
        lock = held.get(LOCK_NAME)
        if lock is None:
            problems.append(f"{base}/{LOCK_NAME}: missing engine file")
        elif engine_folder_name(manifest, lock) != folder:
            problems.append(f"{base}: name does not match its content")
        for name in sorted(names):
            data = held.get(name)
            if data is None:
                problems.append(f"{base}/{name}: missing engine file")
            elif hashlib.sha256(data).hexdigest() != pinned[name]:
                problems.append(f"{base}/{name}: sha256 differs from engine-manifest.json")
    return problems


def _compare_hashes(
    actual: dict[str, str], expected: dict[str, str], prefix: str,
    extra: str, differs: str, missing: str,
) -> list[str]:
    problems: list[str] = []
    for rel in sorted(set(actual) | set(expected)):
        if rel not in expected:
            problems.append(f"{prefix}{rel}: {extra}")
        elif rel not in actual:
            problems.append(f"{prefix}{rel}: {missing}")
        elif actual[rel] != expected[rel]:
            problems.append(f"{prefix}{rel}: {differs}")
    return problems


def _retention_map(data: bytes) -> tuple[dict[str, dict], list[str]]:
    """The parsed retention map and the details why it is invalid (empty list = valid)."""
    obj = _plain_object(data)
    if not isinstance(obj, dict):
        return {}, ["not a JSON object"]
    details: list[str] = []
    for key, entry in obj.items():
        if key.startswith("/") or ".." in key.split("/") or not key:
            details.append(f"bad path {key!r}")
            continue
        if not isinstance(entry, dict) or set(entry) != {"superseded", "sha256"}:
            details.append(f"bad entry for {key!r}")
            continue
        when, digest = entry["superseded"], entry["sha256"]
        ok_date = isinstance(when, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", when) is not None
        if ok_date:
            try:
                date.fromisoformat(when)
            except ValueError:
                ok_date = False
        if not ok_date:
            details.append(f"bad date for {key!r}")
        elif not isinstance(digest, str) or not _SHA256.fullmatch(digest):
            details.append(f"bad sha256 for {key!r}")
    return (obj if not details else {}), details


def check_retention(data: bytes) -> list[str]:
    _map, details = _retention_map(data)
    return [f"retention.json: not a valid retention map: {d}" for d in details]


def check_site(site: Path, manifest: dict, files_list: Path | None = None) -> list[str]:
    hashes, irregular = _walk(site)
    files = {rel: (site / rel).read_bytes() for rel in hashes}
    retention = files.pop("retention.json", None)
    problems = [f"{rel}: not a regular file" for rel in irregular]
    problems.extend(_site_problems(files, manifest))
    if retention is not None:
        problems.extend(check_retention(retention))
    if files_list is not None:
        expected = read_hash_list(files_list)
        problems.extend(_compare_hashes(
            hashes, expected, "",
            "not in the files list", "differs from the files list", "in the files list but missing",
        ))
    return problems


def _gh_entries(pages: Path, index: bool) -> tuple[dict[str, bytes], list[str]]:
    """(regular tracked files -> bytes, tracked paths that are not regular files)."""
    what = "the gh-pages files"
    out = _run(pages, what, "ls-files", "-s", "-z").stdout
    entries: list[tuple[str, str, str]] = []
    for item in out.split(b"\0"):
        if not item:
            continue
        meta, tab, raw_path = item.partition(b"\t")
        fields = _decode(meta, what).split(" ")
        if not tab or len(fields) != 3 or fields[2] != "0" or fields[0] == "160000":
            raise GitError(what)
        entries.append((_decode(raw_path, what), fields[1], fields[0]))
    irregular = [p for p, _o, mode in entries if mode not in ("100644", "100755")]
    regular = [e for e in entries if e[2] in ("100644", "100755")]
    if index:
        blobs = _read_blobs(pages, [oid for _p, oid, _m in regular], what)
        return {path: data for (path, _o, _m), data in zip(regular, blobs)}, irregular
    held: dict[str, bytes] = {}
    for path, _oid, _mode in regular:
        full = pages / path
        if full.is_symlink() or not full.is_file():
            irregular.append(path)
            continue
        try:
            held[path] = full.read_bytes()
        except OSError as exc:
            raise GitError(what) from exc
    return held, irregular


def _check_site_folder(
    files: dict[str, bytes], manifest: dict, prefix: str, expected: dict[str, str] | None
) -> list[str]:
    """One site folder of gh-pages: retention.json, retained and current files."""
    files = dict(files)
    problems: list[str] = []
    retained: dict[str, dict] = {}
    raw = files.pop("retention.json", None)
    if raw is not None:
        retained, details = _retention_map(raw)
        problems.extend(f"{prefix}retention.json: not a valid retention map: {d}" for d in details)
    for rel, entry in sorted(retained.items()):
        path = prefix + rel
        data = files.pop(rel, None)
        if data is None:
            problems.append(f"{path}: listed in retention.json but missing")
            continue
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            problems.append(f"{path}: retained file changed (sha256 differs from retention.json)")
            continue
        kind = site_path_kind(rel, retained_engine_names(rel))
        if kind not in ("asset", "core", "assets-json", "engine"):
            problems.append(f"{path}: retained file outside the site allowlist")
        elif kind != "engine" and forbidden_type(rel, data):
            problems.append(f"{path}: retained file of a forbidden type outside an engine folder")
    problems.extend(_site_problems(files, manifest, prefix))
    if expected is not None:
        current = {rel: hashlib.sha256(data).hexdigest() for rel, data in files.items()}
        problems.extend(_compare_hashes(
            current, expected, prefix,
            "not in the site folder", "differs from the site folder", "in the site folder but missing",
        ))
    return problems


def check_gh_pages(
    pages: Path, manifest: dict, *, index: bool = False,
    target: str | None = None, site: Path | None = None,
) -> list[str]:
    files, irregular = _gh_entries(pages, index)
    root = {p: d for p, d in files.items() if not p.startswith("try/")}
    tried = {p[len("try/"):]: d for p, d in files.items() if p.startswith("try/")}
    expected: dict[str, str] | None = None
    if site is not None:
        expected = {r: h for r, h in tree_hashes(site).items() if r != "retention.json"}
    problems: list[str] = [f"{p}: not a regular file" for p in sorted(irregular)]
    if site is not None:
        problems.extend(f"{p}: not a regular file" for p in irregular_paths(site))
    if target == "root":
        problems.extend(f"{p}: not allowed with --target root" for p in sorted(files) if p.startswith("try/"))
    elif "404.html" in tried:
        problems.append("try/404.html: not allowed in try/")
        del tried["404.html"]
    if target == "root":
        tried = {}
    forwarder = set(root) == {"index.html", "404.html", ".nojekyll"} and target != "root"
    if forwarder:
        for path, data in sorted(root.items()):
            reason = forbidden_type(path, data)
            if reason:
                problems.append(f"{path}: {reason} outside the pinned engine files")
    else:
        problems.extend(_check_site_folder(root, manifest, "", expected if target == "root" else None))
    if tried or target == "try":
        problems.extend(_check_site_folder(tried, manifest, "try/", expected if target == "try" else None))
    return problems


def output_dir(arg: str | None, *, prefix: str = "fmea-pages-") -> Path:
    """The folder a tool writes to: a new temp folder, or ``arg`` if git ignores it (spec 7.2)."""
    if arg is None:
        return Path(tempfile.mkdtemp(prefix=prefix))
    path = Path(arg).resolve()
    parent, rest = path, []
    while not parent.exists() and parent.parent != parent:
        rest.insert(0, parent.name)
        parent = parent.parent
    if parent.is_file():
        parent, rest = parent.parent, [path.name]
    probe = subprocess.run(
        ["git", "-C", str(parent), "rev-parse", "--is-inside-work-tree"],
        capture_output=True, check=False,
    ) if parent.exists() else None
    if probe is not None and probe.returncode == 0 and probe.stdout.strip() == b"true":
        relative = "/".join(rest) + "/" if rest else "./"
        ignored = subprocess.run(
            ["git", "-C", str(parent), "check-ignore", "-q", "--", relative],
            capture_output=True, check=False,
        )
        if ignored.returncode != 0:
            print(f"Refusing to write inside the work tree: {path} is not ignored by git", file=sys.stderr)
            raise SystemExit(2)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _range_arg(value: str) -> str:
    base, sep, tip = value.partition("..")
    if not sep or not base or not tip or ".." in tip:
        raise argparse.ArgumentTypeError("expected A..B with both parts non-empty")
    return value


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="check_data_guard.py", description=__doc__.splitlines()[0])
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("staged", help="check every staged file")
    git_mode = modes.add_parser("git", help="check tracked files and a commit range")
    git_mode.add_argument("--range", dest="rev_range", type=_range_arg, default=None)
    site_mode = modes.add_parser("site", help="check an assembled site folder")
    site_mode.add_argument("dir", type=Path)
    site_mode.add_argument("--files", dest="files_list", type=Path, default=None)
    site_mode.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    pages_mode = modes.add_parser("gh-pages", help="check a gh-pages checkout")
    pages_mode.add_argument("dir", type=Path)
    pages_mode.add_argument("--index", action="store_true")
    pages_mode.add_argument("--target", choices=("root", "try"), default=None)
    pages_mode.add_argument("--site", type=Path, default=None)
    pages_mode.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.mode == "gh-pages" and args.site is not None and args.target is None:
        parser.error("--site needs --target")
    repo = Path.cwd()
    manifest: dict = {}
    if args.mode in ("site", "gh-pages"):
        try:
            manifest = load_manifest(args.manifest)
        except (OSError, ValueError):
            print(f"Data guard: cannot read the manifest {args.manifest}")
            return 2
    try:
        if args.mode == "staged":
            problems = check_staged(repo)
        elif args.mode == "git":
            problems = check_git(repo, args.rev_range)
        elif args.mode == "site":
            try:
                problems = check_site(args.dir, manifest, args.files_list)
            except (OSError, ValueError):
                print(f"Data guard: cannot read the site folder or files list {args.dir}")
                return 2
        else:
            problems = check_gh_pages(
                args.dir, manifest, index=args.index, target=args.target, site=args.site
            )
    except GitError as exc:
        print(f"Data guard: cannot read {exc}")
        return 2
    for line in problems:
        print(line)
    if problems:
        print(f"Data guard: {len(problems)} problem(s). {SUMMARY_TAIL}")
        return 1
    print(f"Data guard: OK ({args.mode})")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    sys.exit(main())
