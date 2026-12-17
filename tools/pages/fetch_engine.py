"""Engine pin and verified download (spec 4.2, 7.1 step 6, stdlib only).

  python tools/pages/fetch_engine.py --cache DIR [--manifest PATH]
      downloads the 14 engine files named by engine-manifest.json into DIR (or
      reuses verified cached copies) and checks every checksum. Exit 1 names
      each mismatch.
  python tools/pages/fetch_engine.py --pin --cache DIR --write PATH
      (once, on a PC) builds the manifest from npm, the Pyodide lock and PyPI.

Only verified bytes are written to the cache. ``--write`` may only name
tools/pages/engine-manifest.json, a git-ignored path or a path outside the
repository.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import importlib.util
import io
import json
import re
import subprocess
import sys
import tarfile
import urllib.request
from collections.abc import Callable
from pathlib import Path

NPM_METADATA = "https://registry.npmjs.org/pyodide/314.0.8"
NPM_TARBALL = "https://registry.npmjs.org/pyodide/-/pyodide-314.0.8.tgz"
PYODIDE_CDN = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/"
RUNTIME_FILES = ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip")
LOCK_WHEELS = {
    "pillow": "12.2.0", "pydantic": "2.12.5", "pydantic-core": "2.41.5",
    "annotated-types": "0.7.0", "typing-extensions": "4.15.0",
    "typing-inspection": "0.4.2", "charset-normalizer": "3.4.7",
}
PYPI_WHEELS = {"openpyxl": "3.1.5", "et-xmlfile": "2.0.0", "reportlab": "4.5.1"}
TARBALL_NAME = "pyodide-314.0.8.tgz"
PYPI_HOST_PREFIX = "https://files.pythonhosted.org/"

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_guard():
    spec = importlib.util.spec_from_file_location(
        "fetch_engine_guard", Path(__file__).with_name("check_data_guard.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load_guard()


def normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def download(url: str) -> bytes:
    if not url.startswith("https://"):
        raise ValueError("only https downloads are allowed")
    with urllib.request.urlopen(url, timeout=120) as response:
        return response.read()


def _integrity(data: bytes) -> str:
    return "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode("ascii")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _member(tar_bytes: bytes, member: str) -> bytes | None:
    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as tar:
        try:
            handle = tar.extractfile(member)
        except KeyError:
            return None
        return handle.read() if handle is not None else None


def fetch(manifest: dict, cache: Path, opener: Callable[[str], bytes] = download) -> list[str]:
    problems: list[str] = []
    files = manifest["files"]
    (cache / "files").mkdir(parents=True, exist_ok=True)

    tarball: bytes | None = None
    if any(entry["source"] == "npm" for entry in files):
        wanted = manifest["npm"]["integrity"]
        cached = cache / TARBALL_NAME
        if cached.is_file() and _integrity(cached.read_bytes()) == wanted:
            tarball = cached.read_bytes()
        else:
            try:
                data = opener(manifest["npm"]["tarball"])
            except (OSError, ValueError) as exc:
                problems.append(f"{TARBALL_NAME}: download failed ({type(exc).__name__})")
                data = None
            if data is not None:
                if _integrity(data) == wanted:
                    cached.write_bytes(data)
                    tarball = data
                else:
                    problems.append(f"{TARBALL_NAME}: npm integrity differs from engine-manifest.json")

    for entry in files:
        name = entry["name"]
        target = cache / "files" / name
        if target.is_file() and _sha256(target.read_bytes()) == entry["sha256"]:
            continue
        if entry["source"] == "npm":
            if tarball is None:
                continue
            data = _member(tarball, entry["member"])
            if data is None:
                problems.append(f"{name}: missing from the npm tarball")
                continue
        else:
            try:
                data = opener(entry["url"])
            except (OSError, ValueError) as exc:
                problems.append(f"{name}: download failed ({type(exc).__name__})")
                continue
        if _sha256(data) != entry["sha256"]:
            problems.append(f"{name}: sha256 differs from engine-manifest.json")
            continue
        target.write_bytes(data)
    return problems


def pin(cache: Path, opener: Callable[[str], bytes] = download) -> dict:
    meta = json.loads(opener(NPM_METADATA))
    dist = meta.get("dist", {})
    if dist.get("tarball") != NPM_TARBALL:
        raise ValueError(f"npm tarball URL differs: {dist.get('tarball')}")
    integrity = dist.get("integrity")
    tarball = opener(NPM_TARBALL)
    if _integrity(tarball) != integrity:
        raise ValueError(f"{NPM_TARBALL}: npm integrity differs")
    cache.mkdir(parents=True, exist_ok=True)
    (cache / TARBALL_NAME).write_bytes(tarball)

    files: list[dict] = []
    for name in RUNTIME_FILES:
        member = "package/" + name
        data = _member(tarball, member)
        if data is None:
            raise ValueError(f"{name}: missing from the npm tarball")
        files.append({"name": name, "source": "npm", "member": member, "sha256": _sha256(data)})

    lock_bytes = _member(tarball, "package/pyodide-lock.json")
    if lock_bytes is None:
        raise ValueError("pyodide-lock.json: missing from the npm tarball")
    packages = json.loads(lock_bytes).get("packages", {})
    by_name = {normalise(key): (key, entry) for key, entry in packages.items()}
    for wanted, version in LOCK_WHEELS.items():
        if wanted not in by_name:
            raise ValueError(f"{wanted}: not in the Pyodide lock")
        key, entry = by_name[wanted]
        if entry.get("version") != version:
            raise ValueError(f"{wanted}: lock has version {entry.get('version')}, expected {version}")
        files.append({
            "name": entry["file_name"], "source": "pyodide", "url": PYODIDE_CDN + entry["file_name"],
            "package": key, "version": version, "sha256": entry["sha256"],
        })

    for package, version in PYPI_WHEELS.items():
        url = f"https://pypi.org/pypi/{package}/{version}/json"
        urls = json.loads(opener(url)).get("urls", [])
        wheels = [item for item in urls if item.get("packagetype") == "bdist_wheel"]
        if len(wheels) != 1 or not str(wheels[0].get("url", "")).startswith(PYPI_HOST_PREFIX):
            raise ValueError(f"{package}: PyPI does not list exactly one wheel on files.pythonhosted.org")
        wheel = wheels[0]
        files.append({
            "name": wheel["filename"], "source": "pypi", "url": wheel["url"],
            "package": package, "version": version, "sha256": wheel["digests"]["sha256"],
        })

    files.sort(key=lambda entry: entry["name"])
    return {"v": 1, "pyodide": guard.PYODIDE_VERSION,
            "npm": {"tarball": NPM_TARBALL, "integrity": integrity}, "files": files}


def _write_target_ok(path: Path) -> bool:
    path = path.resolve()
    if path == guard.DEFAULT_MANIFEST.resolve():
        return True
    if REPO_ROOT not in path.parents:
        return True
    probe = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "check-ignore", "-q", "--", str(path)],
        capture_output=True, check=False,
    )
    return probe.returncode == 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pin and download the browser engine files.")
    parser.add_argument("--cache", required=True)
    parser.add_argument("--manifest", type=Path, default=guard.DEFAULT_MANIFEST)
    parser.add_argument("--pin", action="store_true")
    parser.add_argument("--write", type=Path, default=None)
    args = parser.parse_args(argv)
    if args.pin and args.write is None:
        parser.error("--pin needs --write")

    cache = guard.output_dir(args.cache)
    if args.pin:
        try:
            if not _write_target_ok(args.write):
                raise ValueError(f"{args.write} may not be written (not ignored by git)")
            manifest = pin(cache, opener=download)
            args.write.write_bytes((json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8"))
        except (OSError, ValueError) as exc:
            print(f"Engine pin failed: {exc}")
            return 1
        print(f"Engine pin: wrote {args.write} ({len(manifest['files'])} files)")
        return 0

    try:
        manifest = guard.load_manifest(args.manifest)
    except (OSError, ValueError) as exc:
        print(f"Engine files: cannot read the manifest ({exc})")
        return 1
    problems = fetch(manifest, cache, opener=download)
    for line in problems:
        print(line)
    if problems:
        print(f"Engine files: {len(problems)} problem(s). Nothing may be published.")
        return 1
    print(f"Engine files: OK ({len(manifest['files'])} files in {cache})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
