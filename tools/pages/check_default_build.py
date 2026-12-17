"""Default-build guard (spec 4.6, 7.1 step 10, stdlib only).

The committed ``frontend/dist`` (the server build) must hold no browser-edition
code, no Content-Security-Policy meta tag and no file outside the allowed list.
It never prints file content, only ``<path>: <reason>`` lines.

Usage: ``python tools/pages/check_default_build.py [--dist DIR]``
Exit codes: 0 = OK, 1 = problems found, 2 = not a folder.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

FORBIDDEN_STRINGS = (
    "pyodide", "fmea-lock", "fmea-core", "fmea-assets", "engine.worker",
    "gate.json", "fmea-genco.signin", "scrypt", "__FMEA_ENGINE__",
)

DIST_FILE = re.compile(r"index\.html|favicon\.svg|assets/[^/]+\.(?:js|css|png|woff2|svg)")
_CSP_META = re.compile(rb"http-equiv\s*=\s*[\"']?content-security-policy", re.I)


def check_default_build(dist: Path) -> list[str]:
    dist = Path(dist)
    files = sorted(
        ((p.relative_to(dist).as_posix(), p) for p in dist.rglob("*") if p.is_file()),
        key=lambda item: item[0],
    )
    problems: list[str] = []
    for rel, path in files:
        if not DIST_FILE.fullmatch(rel):
            problems.append(f"{rel}: not allowed in the default build")
        data = path.read_bytes()
        lowered = data.lower()
        for s in FORBIDDEN_STRINGS:
            if s.lower().encode() in lowered:
                problems.append(f"{rel}: holds browser-edition code ({s})")
        if rel == "index.html" and _CSP_META.search(data):
            problems.append("index.html: has a Content-Security-Policy meta tag")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check that frontend/dist is the plain server build.")
    parser.add_argument("--dist", type=Path, default=Path(__file__).resolve().parents[2] / "frontend" / "dist")
    args = parser.parse_args(argv)
    if not args.dist.is_dir():
        print(f"Default build: {args.dist} is not a folder.")
        return 2
    problems = check_default_build(args.dist)
    for line in problems:
        print(line)
    if problems:
        print(f"Default build: {len(problems)} problem(s). The default build must not hold browser-edition code.")
        return 1
    print("Default build: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
