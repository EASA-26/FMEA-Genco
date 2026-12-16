"""Install the local safety net: a pre-commit data-guard check and local-only ignore lines.

Run once on the PC from any worktree of the repository, and again after any change to
check_data_guard.py. Nothing here is committed or published.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

EXCLUDE_LINES: tuple[str, ...] = (
    "/.env",
    "/.env.*",
    "!/.env.example",
    ".env.local",
    ".env.*.local",
    "/.claude/hooks/",
    "/.claude/settings.local.json",
    "/.superpowers/",
    "/.venv*/",
    "node_modules/",
    "__pycache__/",
    "*.xlsx",
    "*.xlsm",
    "*.xlsb",
    "*.xls",
    "*.csv",
    "*.tsv",
    "*.ods",
    "*.pdf",
    "*.doc",
    "*.docx",
    "*.ppt",
    "*.pptx",
    "*.eml",
    "*.msg",
    "*.har",
)

PRE_COMMIT = '#!/bin/sh\nexec python -I "$(git rev-parse --git-common-dir)/hooks/fmea_data_guard.py" staged\n'


def _common_dir(cwd: Path) -> Path:
    out = subprocess.run(
        ["git", "rev-parse", "--git-common-dir"],
        cwd=cwd, capture_output=True, text=True, check=True,
    ).stdout.strip()
    path = Path(out)
    return path if path.is_absolute() else Path(cwd) / path


def install(cwd: Path) -> list[str]:
    """Install the safety net; return what changed."""
    common = _common_dir(Path(cwd))
    hooks_dir = common / "hooks"
    pre_commit = hooks_dir / "pre-commit"
    pre_bytes = PRE_COMMIT.encode()
    if pre_commit.exists() and pre_commit.read_bytes() != pre_bytes:
        raise RuntimeError("A different pre-commit hook already exists; nothing was changed.")

    changed: list[str] = []
    hooks_dir.mkdir(parents=True, exist_ok=True)

    guard_src = Path(__file__).with_name("check_data_guard.py").read_bytes()
    guard_dst = hooks_dir / "fmea_data_guard.py"
    if not guard_dst.exists() or guard_dst.read_bytes() != guard_src:
        guard_dst.write_bytes(guard_src)
        changed.append("hooks/fmea_data_guard.py")

    if not pre_commit.exists():
        pre_commit.write_bytes(pre_bytes)
        changed.append("hooks/pre-commit")
    os.chmod(pre_commit, 0o755)

    exclude = common / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    text = exclude.read_bytes().decode("utf-8") if exclude.exists() else ""
    present = {line.rstrip("\r") for line in text.splitlines()}
    missing = [line for line in EXCLUDE_LINES if line not in present]
    if missing:
        if text and not text.endswith("\n"):
            text += "\n"
        text += "".join(line + "\n" for line in missing)
        exclude.write_bytes(text.encode("utf-8"))
        changed.append("info/exclude")
    return changed


def main(argv: list[str] | None = None) -> int:
    try:
        changed = install(Path.cwd())
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if changed:
        print("Safety net installed: " + ", ".join(changed))
    else:
        print("Safety net already installed; nothing changed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
