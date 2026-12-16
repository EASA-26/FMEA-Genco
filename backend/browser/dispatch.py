"""Browser-edition dispatcher: the server's report routes as plain Python calls (design spec 4.1).

* This module is FastAPI-free: it imports only the shared rules modules, the
  session store and the report models, so it runs under Pyodide.
* The server never imports it.
* It uses Python 3.11 syntax (Pyodide's interpreter).

Every public method answers with a reply dict and never raises. Keys:
``status`` (int), ``detail`` (error text), ``json`` (the report as JSON),
and ``restart`` (True only after MemoryError or RecursionError, when the
engine should be restarted).
"""
from __future__ import annotations

import importlib
from collections.abc import Callable

from backend.api.report_rules import MSG_SERVER_ERROR, MSG_UPLOAD_SUPERSEDED
from backend.api.services import ReportServices
from backend.api.upload_rules import (
    MSG_NO_FILE,
    clean_filename,
    has_accepted_extension,
    too_large_message,
    wrong_type_message,
)
from backend.config.mapping import ACCEPTED_EXTENSIONS
from backend.report.models import Report
from backend.sessions.store import MSG_NO_REPORT, Session, SessionStore

_FATAL = (MemoryError, RecursionError)


def _report_reply(report: Report) -> dict:
    return {"status": 200, "json": report.model_dump_json()}


class BrowserEngine:
    def __init__(self, *, max_upload_mb: int = 20, services: ReportServices | None = None) -> None:
        self.store = SessionStore(idle_minutes=60, max_sessions=1)
        # store.get is never called: sign-in and idle live in the page (spec 4.4).
        self.session: Session = self.store.create("admin")
        self._services = services if services is not None else ReportServices()
        self._max_bytes = max_upload_mb * 1024 * 1024
        self._max_mb = max_upload_mb

    def warm_up(self) -> None:
        importlib.import_module("backend.report.builder")
        importlib.import_module("backend.pdf.render")

    def load_workbook(self, filename: str, data: bytes) -> dict:
        return self._answer(MSG_SERVER_ERROR, lambda: self._load_workbook(filename, data))

    def get_report(self) -> dict:
        return self._answer(MSG_SERVER_ERROR, self._get_report)

    def discard(self) -> dict:
        return self._answer(MSG_SERVER_ERROR, self._discard)

    # ------------------------------------------------------------------ #
    def _load_workbook(self, filename: str, data: bytes) -> dict:
        upload = self.store.begin_upload(self.session)
        name = clean_filename(filename)
        if not name:
            return {"status": 400, "detail": MSG_NO_FILE}
        if not has_accepted_extension(name, ACCEPTED_EXTENSIONS):
            return {"status": 400, "detail": wrong_type_message(ACCEPTED_EXTENSIONS)}
        if len(data) > self._max_bytes:
            return {"status": 413, "detail": too_large_message(self._max_bytes)}
        try:
            report = self._services.build_report(data, name)
        except _FATAL:
            raise
        except Exception as exc:
            message = self._services.open_error_message(exc)
            if message is None:
                return {"status": 500, "detail": MSG_SERVER_ERROR}
            return {"status": 400, "detail": message}
        if not self.store.set_report(self.session, report, upload=upload):
            return {"status": 409, "detail": MSG_UPLOAD_SUPERSEDED}
        return _report_reply(report)

    def _get_report(self) -> dict:
        report = self.store.get_report(self.session)
        if report is None:
            return {"status": 404, "detail": MSG_NO_REPORT}
        return _report_reply(report)

    def _discard(self) -> dict:
        self.store.clear_report(self.session)
        return {"status": 204}

    @staticmethod
    def _answer(detail: str, call: Callable[[], dict]) -> dict:
        """Run ``call``; never raise. Out-of-memory or recursion asks for an engine restart."""
        try:
            return call()
        except _FATAL:
            return {"status": 500, "detail": detail, "restart": True}
        except Exception:
            return {"status": 500, "detail": detail}
