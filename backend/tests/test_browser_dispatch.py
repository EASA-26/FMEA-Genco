"""Browser-edition dispatcher: server-vs-dispatcher equality and FastAPI-free imports (design spec 4.1, 10.2). SYNTHETIC data only."""
from __future__ import annotations

import subprocess
import sys

import backend.main
from backend.api import report_rules, routes_report, upload, upload_rules
from backend.settings import PROJECT_ROOT

BLOCKED = ("fastapi", "starlette", "multipart", "python_multipart")


def run_without_fastapi(code: str) -> subprocess.CompletedProcess:
    prelude = "import sys\n" + "".join(f"sys.modules[{name!r}] = None\n" for name in BLOCKED)
    return subprocess.run(
        [sys.executable, "-c", prelude + code],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_moved_names_are_the_same_objects():
    for name in (
        "wrong_type_message",
        "too_large_message",
        "MSG_NO_FILE",
        "MSG_INCOMPLETE",
        "clean_filename",
        "has_accepted_extension",
    ):
        assert getattr(upload, name) is getattr(upload_rules, name), name
    for name in (
        "MSG_UPLOAD_SUPERSEDED",
        "MSG_EXPORT_BLOCKED",
        "MSG_PDF_FAILED",
        "MSG_EMAIL_UNAVAILABLE",
        "AcceptanceRequest",
        "EmailRequest",
    ):
        assert getattr(routes_report, name) is getattr(report_rules, name), name
    assert routes_report._pdf_for_session is report_rules.pdf_for_session
    for name in ("MSG_SERVER_ERROR", "MSG_BAD_REQUEST_FORMAT"):
        assert getattr(backend.main, name) is getattr(report_rules, name), name
    for name in ("MSG_OUTLOOK_FAILED", "MSG_OUTLOOK_BUSY"):
        assert name in vars(routes_report)
        assert name not in vars(report_rules)


def test_rules_modules_import_without_fastapi():
    result = run_without_fastapi("import backend.api.upload_rules, backend.api.report_rules; print('ok')")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ok"
