"""Report rules shared by the server and the browser edition, moved unchanged from routes_report.py and main.py (browser-edition design spec 4.1)."""
from __future__ import annotations

from pydantic import BaseModel

from backend.report.models import Report
from backend.sessions.store import Session, SessionStore

MSG_SERVER_ERROR = "Something went wrong on the server. Please try again or contact support."
MSG_BAD_REQUEST_FORMAT = "Some of the information sent was missing or not in the expected format."

MSG_UPLOAD_SUPERSEDED = (
    "This upload was cancelled before it finished: the workbook was closed or another "
    "upload started. Upload the workbook again to continue."
)
MSG_EXPORT_BLOCKED = "Fix the errors listed before previewing or exporting."
MSG_PDF_FAILED = "The PDF could not be created. Please try again or contact support."
MSG_EMAIL_UNAVAILABLE = (
    "Outlook can only open the email here when the app runs on your own computer with the "
    "classic Outlook app. Download the PDF and attach it to an email instead."
)


class AcceptanceRequest(BaseModel):
    # A JSON body only (like EmailRequest): a text/plain body is refused with 422.
    report_id: str
    ids: list[str]
    accepted: bool                   # False undoes


def pdf_for_session(store: SessionStore, session: Session, services) -> tuple[Report | None, bytes | None]:
    """Return (report, pdf). pdf is None when there is no report or it has errors.

    Runs in the threadpool. The per-session lock means concurrent requests
    (preview and download together) render once and share the cached bytes.
    """
    with session.pdf_lock:
        report, version, cached = store.snapshot(session)
        if report is None or not report.can_export:
            return report, None
        if cached is not None:
            return report, cached
        pdf = services.render_pdf(report)
        store.cache_pdf(session, version, pdf)
        return report, pdf


class EmailRequest(BaseModel):
    # Typed recipient list (may be empty); checked by parse_recipients.
    to: str = ""
