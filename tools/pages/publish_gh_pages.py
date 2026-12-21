"""Publish a Pages site into a gh-pages checkout and keep old files for N days (spec 7.1, 7.4).

  python tools/pages/publish_gh_pages.py --site DIR --pages DIR --target root|try
         [--keep-days 7] [--today YYYY-MM-DD]
  python tools/pages/publish_gh_pages.py --pages DIR --target root|try --purge RELPATH

The target folder is ``pages/`` (root) or ``pages/try/``. ``pages/.git`` is never touched.
A root publish deletes ``pages/try/`` as a whole. ``retention.json`` always lists the files
that an older build had and the new one lacks, each with the UTC date it was superseded.
Standard library only (the publish job installs nothing).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path, PurePosixPath

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_data_guard as guard  # noqa: E402

RETENTION = "retention.json"


class PublishError(Exception):
    pass


def _walk(folder: Path) -> dict[str, str]:
    """posix relpath -> sha256 of every regular file under folder; .git and retention.json are skipped."""
    found: dict[str, str] = {}
    if not folder.is_dir():
        return found

    def visit(path: Path, prefix: str) -> None:
        with os.scandir(path) as scan:
            entries = sorted(scan, key=lambda e: e.name)
        for entry in entries:
            if entry.name == ".git":
                continue
            rel = prefix + entry.name
            if entry.is_symlink():
                continue
            if entry.is_dir(follow_symlinks=False):
                visit(Path(entry.path), rel + "/")
            elif entry.is_file(follow_symlinks=False) and rel != RETENTION:
                found[rel] = hashlib.sha256(Path(entry.path).read_bytes()).hexdigest()

    visit(folder, "")
    return found


def _unsafe(relpath: str) -> bool:
    """A path that could leave the folder, enter a .git folder (in any case) or name a drive or stream."""
    parts = PurePosixPath(relpath).parts
    return (
        not relpath or not parts or "\\" in relpath or ":" in relpath or relpath.startswith("/")
        or ".." in parts or any(part.lower() == ".git" for part in parts)
    )


def _spelled_as_on_disk(folder: Path, parts: tuple[str, ...]) -> bool:
    """Every part names an entry with exactly that spelling (Windows ignores case when opening)."""
    here = folder
    for part in parts:
        try:
            names = os.listdir(here)
        except OSError:
            return False
        if part not in names:
            return False
        here = here / part
    return True


def _read_map(folder: Path, target: str) -> dict[str, dict]:
    path = folder / RETENTION
    if not path.is_file():
        return {}
    data = path.read_bytes()
    entries = json.loads(data.decode("utf-8")) if not guard.check_retention(data) else None
    # Step 3 of publish deletes old entries' files, so a key must be a plain path inside the folder.
    if entries is None or any(_unsafe(key) for key in entries):
        raise PublishError(f"Not published: retention.json in the {target} folder is not valid.")
    return entries


def _write_map(folder: Path, entries: dict[str, dict]) -> None:
    text = json.dumps(entries, indent=2, sort_keys=True) + "\n"
    (folder / RETENTION).write_bytes(text.encode("utf-8"))


def _remove_empty_folders(folder: Path) -> None:
    for path in sorted((p for p in folder.rglob("*") if p.is_dir() and ".git" not in p.relative_to(folder).parts),
                       key=lambda p: len(p.parts), reverse=True):
        try:
            path.rmdir()
        except OSError:
            pass


def _folder(pages: Path, target: str) -> Path:
    return pages if target == "root" else pages / "try"


def publish(site: Path, pages: Path, target: str, keep_days: int = 7, today: date | None = None) -> None:
    today = today or datetime.now(timezone.utc).date()
    folder = _folder(pages, target)
    entries = _read_map(folder, target)
    if target == "root":
        shutil.rmtree(pages / "try", ignore_errors=True)
    old = {rel: h for rel, h in _walk(folder).items() if rel not in entries}

    # Step 1: copy the new build in; its files leave the map.
    new_paths: set[str] = set()
    for rel in guard.tree_hashes(site):
        if rel == RETENTION:
            continue
        dest = folder / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((site / rel).read_bytes())
        new_paths.add(rel)
        entries.pop(rel, None)

    # Step 2: older files that the new build lacks are kept, or deleted when the guard would refuse them.
    for rel in sorted(old):
        if rel in new_paths:
            continue
        path = folder / rel
        kind = guard.site_path_kind(rel, guard.retained_engine_names(rel))
        data = path.read_bytes()
        if kind is None or kind == "fixed" or (kind != "engine" and guard.forbidden_type(rel, data)):
            path.unlink()
        else:
            entries[rel] = {"superseded": today.isoformat(), "sha256": hashlib.sha256(data).hexdigest()}

    # Step 3: entries older than keep_days are deleted with their files.
    for rel in sorted(entries):
        path = folder / rel
        age = (today - date.fromisoformat(entries[rel]["superseded"])).days
        if not path.is_file():
            del entries[rel]
        elif age > keep_days:
            path.unlink()
            del entries[rel]

    _remove_empty_folders(folder)
    _write_map(folder, entries)


def purge(pages: Path, target: str, relpath: str) -> None:
    folder = _folder(pages, target)
    refusal = PublishError(f"Not purged: {relpath} is not a published file in the {target} folder.")
    posix = PurePosixPath(relpath)
    parts = posix.parts
    if (
        _unsafe(relpath) or posix.as_posix() == RETENTION
        or (target == "root" and parts[0].lower() == "try")
    ):
        raise refusal
    path = folder.joinpath(*parts)
    if path.is_symlink() or not path.is_file() or not _spelled_as_on_disk(folder, parts):
        raise refusal
    entries = _read_map(folder, target)
    path.unlink()
    entries.pop(posix.as_posix(), None)  # "./a.js" and "a//a.js" name the entry "a.js"
    _remove_empty_folders(folder)
    _write_map(folder, entries)


def _separate_checkout(pages: Path) -> bool:
    try:
        done = subprocess.run(
            ["git", "-C", str(pages), "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, encoding="utf-8",
        )
        if done.returncode != 0 or not done.stdout.strip():
            return False
        top = Path(done.stdout.strip())
        return os.path.samefile(top, pages) and not os.path.samefile(pages, REPO_ROOT)
    except OSError:
        return False


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pages", required=True, type=Path)
    parser.add_argument("--target", required=True, choices=("root", "try"))
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--site", type=Path)
    what.add_argument("--purge", metavar="RELPATH")
    parser.add_argument("--keep-days", type=int, default=7)
    parser.add_argument("--today", type=date.fromisoformat)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if not _separate_checkout(args.pages):
        print(f"Refusing to publish: {args.pages} is not a separate gh-pages checkout")
        return 2
    try:
        if args.purge is not None:
            purge(args.pages, args.target, args.purge)
            print(f"Purged {args.purge} ({args.target})")
        else:
            publish(args.site, args.pages, args.target, args.keep_days, args.today)
            held = len(_read_map(_folder(args.pages, args.target), args.target))
            print(f"Published {args.target}: retention.json lists {held} file(s)")
    except PublishError as exc:
        print(exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
