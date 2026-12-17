"""Assemble the Pages site from the Vite output, the engine cache and the core bundle (spec 7.1).

  python tools/pages/assemble_site.py --target root|try --cache DIR --core DIR --meta DIR
         [--gate-test] [--site DIR] [--manifest PATH]

Completes ``--site`` (default ``frontend/dist-pages``): the engine folder, the two bundles, a
404.html (root only) and .nojekyll. With --gate-test it adds a gate.json made from a throwaway
password, which is written only to <meta>/gate-test-password.txt.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_data_guard as guard  # noqa: E402
from backend.auth.passwords import hash_password  # noqa: E402

DEFAULT_SITE = REPO_ROOT / "frontend" / "dist-pages"


class AssembleError(Exception):
    pass


def _check_inputs(site: Path, cache: Path, core: Path, manifest: dict) -> dict:
    if not (site / "index.html").is_file():
        raise AssembleError("Not assembled: index.html is missing. Run the Pages build first.")
    mismatch = AssembleError("Not assembled: engine-paths.json does not match the core folder.")
    try:
        paths = json.loads((core / "engine-paths.json").read_bytes())
        lock = (core / guard.LOCK_NAME).read_bytes()
        if paths["py"] != "engine/" + guard.engine_folder_name(manifest, lock) + "/":
            raise mismatch
        for key in ("core", "assets"):
            name = paths[key].rsplit("/", 1)[-1]
            if not guard.named_hash_ok(name, (core / name).read_bytes()):
                raise mismatch
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise mismatch from exc
    for entry in manifest["files"]:
        path = cache / "files" / entry["name"]
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            raise AssembleError(
                f"Not assembled: {entry['name']} in the engine cache does not match engine-manifest.json."
            )
    return paths


def assemble(
    site: Path, target: str, cache: Path, core: Path, meta: Path, gate_test: bool, manifest: dict
) -> None:
    paths = _check_inputs(site, cache, core, manifest)
    engine = site / "engine"
    if engine.exists():
        shutil.rmtree(engine)
    folder = engine / paths["py"].strip("/").split("/", 1)[1]
    folder.mkdir(parents=True)
    for entry in manifest["files"]:
        shutil.copyfile(cache / "files" / entry["name"], folder / entry["name"])
    shutil.copyfile(core / guard.LOCK_NAME, folder / guard.LOCK_NAME)
    for key in ("core", "assets"):
        name = paths[key].rsplit("/", 1)[-1]
        shutil.copyfile(core / name, engine / name)
    if target == "root":
        shutil.copyfile(site / "index.html", site / "404.html")
    else:
        (site / "404.html").unlink(missing_ok=True)
    (site / ".nojekyll").write_bytes(b"")
    if gate_test:
        password = secrets.token_urlsafe(18)
        if os.environ.get("GITHUB_ACTIONS") == "true":
            print("::add-mask::" + password, flush=True)
        (site / "gate.json").write_text(
            json.dumps({"v": 1, "hash": hash_password(password)}), encoding="utf-8"
        )
        (meta / "gate-test-password.txt").write_bytes(password.encode("utf-8"))
    guard.write_hash_list(meta / "site-files.sha256", guard.tree_hashes(site))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Assemble the Pages site.")
    parser.add_argument("--target", choices=("root", "try"), required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--core", type=Path, required=True)
    parser.add_argument("--meta", required=True)
    parser.add_argument("--gate-test", action="store_true")
    parser.add_argument("--site", type=Path, default=DEFAULT_SITE)
    parser.add_argument("--manifest", type=Path, default=guard.DEFAULT_MANIFEST)
    args = parser.parse_args(argv)

    meta = guard.output_dir(args.meta)
    site = guard.output_dir(str(args.site))
    try:
        manifest = guard.load_manifest(args.manifest)
        assemble(site, args.target, args.cache, args.core, meta, args.gate_test, manifest)
    except AssembleError as exc:
        print(exc)
        return 1
    print(f"Site assembled ({args.target}): {len(guard.tree_hashes(site))} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
