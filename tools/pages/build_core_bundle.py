"""Core and assets bundles and the cut Pyodide lock (spec 4.2, 7.1 step 7, stdlib only).

  python tools/pages/build_core_bundle.py --cache DIR [--out DIR] [--repo DIR] [--manifest PATH]

Reads committed files only (``git ls-tree`` / ``git show`` on HEAD) and writes
fmea-core-<12 hex>.json, fmea-assets-<12 hex>.json, fmea-lock.json and
engine-paths.json into --out.
"""

from __future__ import annotations

import argparse
import base64
import importlib.util
import json
import subprocess
import sys
import tarfile
from pathlib import Path


def _sibling(name: str, alias: str):
    spec = importlib.util.spec_from_file_location(alias, Path(__file__).with_name(name))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _sibling("check_data_guard.py", "build_core_bundle_guard")
fe = _sibling("fetch_engine.py", "build_core_bundle_fetch")

PACKAGES = ["pydantic", "pillow", "charset-normalizer", "openpyxl", "et-xmlfile", "reportlab"]
PYPI_LOCK = {
    "openpyxl": (["openpyxl"], ["et-xmlfile"]),
    "et-xmlfile": (["et_xmlfile"], []),
    "reportlab": (["reportlab"], ["pillow", "charset-normalizer"]),
}
PYPI_FIELDS = (
    "name", "version", "file_name", "sha256", "imports", "depends",
    "install_dir", "package_type", "unvendored_tests", "tool",
)
LOCK_MEMBER = "package/pyodide-lock.json"


class BundleError(Exception):
    pass


def list_bundle_files(repo: Path) -> tuple[list[str], list[str], list[str]]:
    result = subprocess.run(
        ["git", "-C", str(repo), "ls-tree", "-r", "--name-only", "-z", "HEAD"],
        capture_output=True, check=False,
    )
    if result.returncode != 0:
        raise BundleError(f"git ls-tree failed in {repo}")
    committed = [p for p in result.stdout.decode("utf-8").split("\0") if p]
    core: list[str] = []
    binary: list[str] = []
    text: list[str] = []
    for path in committed:
        if guard.core_path_allowed(path):
            core.append(path)
        elif path in guard.ASSET_BINARY:
            binary.append(path)
        elif path in guard.ASSET_TEXT:
            text.append(path)
        elif path.startswith("backend/assets/") or any(path.startswith(f) for f in guard.CORE_DIRS):
            raise BundleError(f"Not on the bundle allowlist: {path}")
    present = set(committed)
    for path in (*guard.CORE_FILES, *guard.ASSET_BINARY, *guard.ASSET_TEXT):
        if path not in present:
            raise BundleError(f"Missing from the commit: {path}")
    return sorted(core), sorted(binary), sorted(text)


def read_committed(repo: Path, path: str) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(repo), "show", "HEAD:" + path], capture_output=True, check=False,
    )
    if result.returncode != 0:
        raise BundleError(f"Missing from the commit: {path}")
    return result.stdout


def build_bundle(repo: Path, text: list[str], binary: list[str]) -> bytes:
    files = {}
    for path in text:
        try:
            files[path] = read_committed(repo, path).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise BundleError(f"Not UTF-8 text: {path}") from exc
    blobs = {p: base64.b64encode(read_committed(repo, p)).decode("ascii") for p in binary}
    return guard.canonical_json({"v": 1, "files": files, "binary": blobs})


def build_fmea_lock(pyodide_lock: dict, manifest: dict) -> bytes:
    packages: dict[str, dict] = {}
    seen: dict[str, str] = {}
    for key, entry in pyodide_lock.get("packages", {}).items():
        norm = fe.normalise(key)
        if norm not in fe.LOCK_WHEELS:
            continue
        if norm in seen:
            raise BundleError(f"{norm}: more than one entry in the Pyodide lock")
        extra = sorted(set(entry) - set(PYPI_FIELDS))
        if extra:
            raise BundleError(f"{norm}: Pyodide lock has fields the PyPI entries lack: {', '.join(extra)}")
        seen[norm] = key
        packages[key] = entry
    for wanted in fe.LOCK_WHEELS:
        if wanted not in seen:
            raise BundleError(f"{wanted}: not in the Pyodide lock")

    wheels = {e["package"]: e for e in manifest["files"] if e.get("source") == "pypi"}
    for package, (imports, depends) in PYPI_LOCK.items():
        wheel = wheels.get(package)
        if wheel is None:
            raise BundleError(f"{package}: not in the engine manifest")
        packages[package] = {
            "name": package, "version": wheel["version"], "file_name": wheel["name"],
            "sha256": wheel["sha256"], "imports": list(imports), "depends": list(depends),
            "install_dir": "site", "package_type": "package", "unvendored_tests": False, "tool": {},
        }

    keys = {fe.normalise(key) for key in packages}
    for key, entry in packages.items():
        for dep in entry.get("depends", []):
            if fe.normalise(dep) not in keys:
                raise BundleError(f"{key} depends on {dep}, which is not in fmea-lock.json")
    return guard.canonical_json({"info": pyodide_lock["info"], "packages": packages})


def _pyodide_lock(cache: Path) -> dict:
    tarball = cache / fe.TARBALL_NAME
    try:
        with tarfile.open(tarball, mode="r:gz") as tar:
            handle = tar.extractfile(LOCK_MEMBER)
            if handle is None:
                raise BundleError(f"{LOCK_MEMBER}: missing from {fe.TARBALL_NAME}")
            return json.loads(handle.read())
    except (OSError, KeyError, tarfile.TarError) as exc:
        raise BundleError(f"{LOCK_MEMBER}: cannot read from {tarball} ({type(exc).__name__})") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the core and assets bundles.")
    parser.add_argument("--cache", required=True)
    parser.add_argument("--out", default=None)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--manifest", type=Path, default=guard.DEFAULT_MANIFEST)
    args = parser.parse_args(argv)

    out = guard.output_dir(args.out)
    try:
        manifest = guard.load_manifest(args.manifest)
        core_files, binary, text = list_bundle_files(args.repo)
        core = build_bundle(args.repo, core_files, [])
        assets = build_bundle(args.repo, text, binary)
        lock = build_fmea_lock(_pyodide_lock(Path(args.cache)), manifest)
    except (BundleError, OSError, ValueError) as exc:
        print(exc)
        print("Core bundle: not built.")
        return 1

    core_name = f"fmea-core-{guard.hashlib.sha256(core).hexdigest()[:12]}.json"
    assets_name = f"fmea-assets-{guard.hashlib.sha256(assets).hexdigest()[:12]}.json"
    paths = {
        "py": f"engine/{guard.engine_folder_name(manifest, lock)}/",
        "core": f"engine/{core_name}", "assets": f"engine/{assets_name}", "packages": PACKAGES,
    }
    (out / core_name).write_bytes(core)
    (out / assets_name).write_bytes(assets)
    (out / "fmea-lock.json").write_bytes(lock)
    (out / "engine-paths.json").write_bytes(guard.canonical_json(paths))
    print(f"Core bundle: OK ({core_name}, {assets_name}) in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
