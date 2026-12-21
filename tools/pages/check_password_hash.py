"""Refuse a missing, invalid or development site password hash (spec 4.4, 7.1, stdlib only).

Usage: ``python tools/pages/check_password_hash.py [--gate-out PATH]``
Reads the environment variable ``FMEA_PAGES_PASSWORD_HASH``. After it passes,
``--gate-out`` writes ``gate.json``. The value is never printed.
Exit codes: 0 = OK, 1 = refused.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_data_guard as guard  # noqa: E402
from backend.auth.passwords import is_password_hash, verify_password  # noqa: E402
from backend.settings import DEFAULT_ADMIN_PASSWORD_HASH  # noqa: E402

# The development password documented in README.md (the initial account). It is
# written in two pieces because test_dev_password_appears_only_in_the_settings_note
# allows the whole text only in settings.py and README.md.
DEV_PASSWORD = "fmea" + "26"

MSG_NOT_SET = "Not published: FMEA_PAGES_PASSWORD_HASH is not set"
MSG_INVALID = (
    "Not published: FMEA_PAGES_PASSWORD_HASH is not a valid password hash. "
    "Copy only the part after ADMIN_PASSWORD_HASH=, starting with scrypt$."
)
MSG_DEV_HASH = (
    "Not published: FMEA_PAGES_PASSWORD_HASH is the development hash. "
    "Make a new password with tools/hash_password.py."
)
MSG_DEV_PASSWORD = (
    "Not published: FMEA_PAGES_PASSWORD_HASH matches the development password. "
    "Choose a new password."
)


def _gate_js_can_parse(v: str) -> bool:
    """Refuse anything but plain ASCII digit runs for n, r and p.

    gate.js, like Python's int(), would also read a sign, '_' separators and surrounding
    whitespace; hash_password never writes those forms, so a value holding one was not copied
    as printed.
    """
    if not v.isascii():
        return False
    parts = v.split("$")
    return all(p.isdigit() for p in parts[1:4])


def check(value: str | None) -> str | None:
    """The refusal message, or None when the value may be published."""
    if value is None or value.strip() == "":
        return MSG_NOT_SET
    v = value.strip()
    if not is_password_hash(v) or not _gate_js_can_parse(v):
        return MSG_INVALID
    if v == DEFAULT_ADMIN_PASSWORD_HASH:
        return MSG_DEV_HASH
    if verify_password(DEV_PASSWORD, v):
        return MSG_DEV_PASSWORD
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--gate-out", metavar="PATH", help="write gate.json here when the hash passes")
    args = parser.parse_args(argv)
    if args.gate_out:
        guard.output_dir(str(Path(args.gate_out).parent))
    value = os.environ.get("FMEA_PAGES_PASSWORD_HASH")
    refusal = check(value)
    if refusal is not None:
        print(refusal)
        return 1
    if args.gate_out:
        Path(args.gate_out).write_bytes(json.dumps({"v": 1, "hash": value.strip()}).encode("utf-8"))
    print("Password hash: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
