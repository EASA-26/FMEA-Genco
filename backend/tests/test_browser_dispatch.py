"""Browser-edition dispatcher: server-vs-dispatcher equality and FastAPI-free imports (design spec 4.1, 10.2). SYNTHETIC data only."""
from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable

import pytest

import backend.main
from backend.api import report_rules, routes_report, upload, upload_rules
from backend.api.report_rules import (
    MSG_BAD_REQUEST_FORMAT,
    MSG_EMAIL_UNAVAILABLE,
    MSG_EXPORT_BLOCKED,
    MSG_PDF_FAILED,
    MSG_SERVER_ERROR,
    MSG_UPLOAD_SUPERSEDED,
)
from backend.api.services import ReportServices
from backend.api.upload_rules import MSG_NO_FILE
from backend.sessions.store import (
    MSG_NO_ITEMS,
    MSG_NO_REPORT,
    MSG_NOT_ACCEPTABLE,
    MSG_REPORT_NOT_OPEN,
    MSG_TOO_MANY_ITEMS,
    MSG_UNKNOWN_ITEMS,
)
from backend.settings import PROJECT_ROOT
from backend.tests.test_api_support import (
    FakeServices,
    cookie_value,
    login,
    make_client,
    make_settings,
    multipart_body,
)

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


# --------------------------------------------------------------------------- #
# Task 7: upload, report and discard (design spec 4.1, 10.2)
# --------------------------------------------------------------------------- #
MB = 1024 * 1024
PDF_MAGIC = b"%" + b"PDF-"
REPLY_KEYS = frozenset({"status", "detail", "error_count", "json", "pdf", "pdf_version", "restart"})


def make_engine(services=None, **kwargs):
    from backend.browser.dispatch import BrowserEngine

    return BrowserEngine(services=services, **kwargs)


def server_client(services, **settings):
    client = make_client(make_settings(**settings), services, raise_server_exceptions=False)
    assert login(client).status_code == 200
    return client


def post_file(client, name: str, data: bytes):
    body, content_type = multipart_body([("file", name, data)])
    return client.post("/api/workbook", content=body, headers={"Content-Type": content_type})


def strip_ids(text: str) -> dict:
    data = json.loads(text)
    data.pop("report_id", None)
    data.pop("generated_at", None)
    return data


def assert_same(response, reply: dict) -> None:
    assert set(reply) <= REPLY_KEYS
    assert reply["status"] == response.status_code
    if response.status_code >= 400:
        assert reply.get("detail") == response.json()["detail"]
        assert reply.get("error_count") == response.json().get("error_count")
    if "json" in reply:
        assert strip_ids(reply["json"]) == strip_ids(response.text)
    if "pdf" in reply:
        assert reply["pdf"][:5] == response.content[:5] == PDF_MAGIC


@pytest.mark.parametrize("fixture", ["sample_workbook_bytes", "edge_workbook_bytes", "clean_workbook_bytes"])
def test_upload_each_synthetic_variant_matches_server(request, fixture):
    data = request.getfixturevalue(fixture)
    client = server_client(ReportServices())
    engine = make_engine(ReportServices())
    response = post_file(client, "SYNTHETIC.xlsx", data)
    reply = engine.load_workbook("SYNTHETIC.xlsx", data)
    assert response.status_code == 200
    assert_same(response, reply)


@pytest.mark.parametrize(
    "name, data, max_upload_mb, status, detail",
    [
        ("", b"SYNTHETIC", 20, 400, MSG_NO_FILE),
        ("SYNTHETIC.txt", b"SYNTHETIC", 20, 400, "Please upload an Excel workbook (.xlsx or .xlsm)."),
        (
            "SYNTHETIC.xlsx",
            b"x" * (MB + 1),
            1,
            413,
            "The file is larger than 1 MB. Please upload a smaller workbook.",
        ),
        ("SYNTHETIC.xlsx", b"x" * MB, 1, 200, None),
    ],
    ids=["no-name", "wrong-type", "over-limit", "at-limit"],
)
def test_upload_refusals_match_server(name, data, max_upload_mb, status, detail):
    server_services, engine_services = FakeServices(), FakeServices()
    client = server_client(server_services, max_upload_mb=max_upload_mb)
    engine = make_engine(engine_services, max_upload_mb=max_upload_mb)
    response = post_file(client, name, data)
    reply = engine.load_workbook(name, data)
    assert_same(response, reply)
    assert reply["status"] == status
    assert reply.get("detail") == detail
    if status != 200:
        assert server_services.build_calls == []
        assert engine_services.build_calls == []


@pytest.mark.parametrize(
    "name, cleaned",
    [
        ("SYNTHETIC Café Wörkbook.XLSX", "SYNTHETIC Café Wörkbook.XLSX"),
        ("SYNTHETIC\x07bell.xlsx", "SYNTHETICbell.xlsx"),
        ("  SYNTHETIC spaced.xlsx  ", "SYNTHETIC spaced.xlsx"),
    ],
)
def test_unusual_file_names_match_server(name, cleaned):
    server_services, engine_services = FakeServices(), FakeServices()
    client = server_client(server_services)
    engine = make_engine(engine_services)
    response = post_file(client, name, b"SYNTHETIC")
    reply = engine.load_workbook(name, b"SYNTHETIC")
    assert reply["status"] == 200
    assert_same(response, reply)
    assert server_services.build_calls == engine_services.build_calls
    assert engine_services.build_calls[0][0] == cleaned


def test_unreadable_workbook_matches_server():
    client = server_client(ReportServices())
    engine = make_engine(ReportServices())
    response = post_file(client, "SYNTHETIC.xlsx", b"NOT A WORKBOOK")
    reply = engine.load_workbook("SYNTHETIC.xlsx", b"NOT A WORKBOOK")
    assert reply["status"] == 400
    assert reply["detail"]
    assert_same(response, reply)


def test_unexpected_error_is_500():
    server_services, engine_services = FakeServices(), FakeServices()
    server_services.build_error = RuntimeError("SYNTHETIC")
    engine_services.build_error = RuntimeError("SYNTHETIC")
    client = server_client(server_services)
    engine = make_engine(engine_services)
    response = post_file(client, "SYNTHETIC.xlsx", b"SYNTHETIC")
    reply = engine.load_workbook("SYNTHETIC.xlsx", b"SYNTHETIC")
    assert reply == {"status": 500, "detail": MSG_SERVER_ERROR}
    assert_same(response, reply)


class SupersedingServices(FakeServices):
    clear: Callable[[], None]

    def build_report(self, data, filename):
        self.clear()
        return super().build_report(data, filename)


def test_superseded_upload_is_409():
    engine_services = SupersedingServices()
    engine = make_engine(engine_services)
    engine_services.clear = lambda: engine.store.clear_report(engine.session)

    server_services = SupersedingServices()
    client = make_client(make_settings(), server_services, raise_server_exceptions=False)
    session = client.app.state.sessions.get(cookie_value(login(client)))
    server_services.clear = lambda: client.app.state.sessions.clear_report(session)

    response = post_file(client, "SYNTHETIC.xlsx", b"SYNTHETIC")
    reply = engine.load_workbook("SYNTHETIC.xlsx", b"SYNTHETIC")
    assert reply["status"] == 409
    assert reply["detail"] == MSG_UPLOAD_SUPERSEDED
    assert_same(response, reply)
    assert_same(client.get("/api/report"), engine.get_report())
    assert engine.get_report()["status"] == 404


@pytest.mark.parametrize("error", [MemoryError(), RecursionError()], ids=["memory", "recursion"])
def test_memory_and_recursion_errors_ask_for_restart(error):
    services = FakeServices()
    services.build_error = error
    engine = make_engine(services)
    assert engine.load_workbook("SYNTHETIC.xlsx", b"SYNTHETIC") == {
        "status": 500,
        "detail": MSG_SERVER_ERROR,
        "restart": True,
    }


def test_discard_then_report_is_404():
    client = server_client(FakeServices())
    engine = make_engine(FakeServices())
    assert_same(post_file(client, "SYNTHETIC.xlsx", b"SYNTHETIC"), engine.load_workbook("SYNTHETIC.xlsx", b"SYNTHETIC"))
    reply = engine.get_report()
    assert reply["status"] == 200
    assert_same(client.get("/api/report"), reply)
    response = client.delete("/api/workbook")
    reply = engine.discard()
    assert reply == {"status": 204}
    assert response.status_code == 204
    assert_same(response, reply)
    reply = engine.get_report()
    assert reply == {"status": 404, "detail": MSG_NO_REPORT}
    assert_same(client.get("/api/report"), reply)


def test_dispatch_imports_without_fastapi():
    result = run_without_fastapi(
        "import backend.browser.dispatch as d; d.BrowserEngine().warm_up(); "
        "print('backend.main' in sys.modules, 'backend.report.builder' in sys.modules, "
        "'backend.pdf.render' in sys.modules)"
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "False True True"


def test_server_never_imports_dispatch():
    result = subprocess.run(
        [sys.executable, "-c", "import sys, backend.main; print('backend.browser.dispatch' in sys.modules)"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "False"


# --------------------------------------------------------------------------- #
# Task 8: acceptance, PDF and email (design spec 4.1, 10.2)
# --------------------------------------------------------------------------- #
def acceptance(report_id: str, ids: list[str], accepted: bool = True) -> str:
    return json.dumps({"report_id": report_id, "ids": ids, "accepted": accepted})


def post_json(client, path: str, body: str):
    return client.post(path, content=body, headers={"Content-Type": "application/json"})


def _ids(reply: dict, severity: str) -> list[str]:
    return [i["id"] for i in json.loads(reply["json"])["issues"] if i["severity"] == severity]


def test_acceptance_refusals_in_store_order_match_server(edge_workbook_bytes):
    client = server_client(ReportServices())
    engine = make_engine(ReportServices())
    path = "/api/report/issues/acceptance"

    def step(server_body: str, engine_body: str, status: int, detail: str | None):
        response = post_json(client, path, server_body)
        reply = engine.set_acceptance(engine_body)
        assert reply["status"] == status
        assert reply.get("detail") == detail
        assert_same(response, reply)
        return reply

    step(acceptance("0" * 16, ["1"]), acceptance("0" * 16, ["1"]), 404, MSG_NO_REPORT)
    server_up = post_file(client, "SYNTHETIC.xlsx", edge_workbook_bytes)
    engine_up = engine.load_workbook("SYNTHETIC.xlsx", edge_workbook_bytes)
    assert_same(server_up, engine_up)
    sid, eid = server_up.json()["report_id"], json.loads(engine_up["json"])["report_id"]

    def both(ids, accepted=True, rid=None):
        return (acceptance(rid or sid, ids, accepted), acceptance(rid or eid, ids, accepted))

    step(*both(["1"], rid="0" * 16), 409, MSG_REPORT_NOT_OPEN)
    step(*both([]), 400, MSG_NO_ITEMS)
    step(*both(["1"] * 17), 400, MSG_TOO_MANY_ITEMS)
    step(*both(["9999"]), 400, MSG_UNKNOWN_ITEMS)
    info = _ids(engine_up, "info")[0]
    step(*both([info]), 400, MSG_NOT_ACCEPTABLE)
    warning = _ids(engine_up, "warning")[0]
    reply = step(*both([warning]), 200, None)
    assert "json" in reply


@pytest.mark.parametrize("body", ["not json", '{"report_id": 1}', "{}"])
def test_acceptance_bad_body_is_422(body):
    client = server_client(ReportServices())
    engine = make_engine(ReportServices())
    response = post_json(client, "/api/report/issues/acceptance", body)
    reply = engine.set_acceptance(body)
    assert reply == {"status": 422, "detail": MSG_BAD_REQUEST_FORMAT}
    assert_same(response, reply)


def test_pdf_gate_sequence_matches_server(edge_workbook_bytes):
    client = server_client(ReportServices())
    engine = make_engine(ReportServices())

    def check(status: int, error_count: int | None = None):
        response = client.get("/api/report/pdf")
        reply = engine.get_pdf(None)
        assert reply["status"] == status
        assert reply.get("error_count") == error_count
        assert_same(response, reply)
        return reply

    check(404)
    server_up = post_file(client, "SYNTHETIC.xlsx", edge_workbook_bytes)
    engine_up = engine.load_workbook("SYNTHETIC.xlsx", edge_workbook_bytes)
    assert_same(server_up, engine_up)
    sid, eid = server_up.json()["report_id"], json.loads(engine_up["json"])["report_id"]
    errors = _ids(engine_up, "error")
    assert len(errors) == 3
    reply = check(409, 3)
    assert reply["detail"] == MSG_EXPORT_BLOCKED

    path = "/api/report/issues/acceptance"
    assert_same(post_json(client, path, acceptance(sid, errors)), engine.set_acceptance(acceptance(eid, errors)))
    reply = check(200)
    assert isinstance(reply["pdf_version"], int)
    assert reply["pdf"][:5] == PDF_MAGIC

    undo_s, undo_e = acceptance(sid, errors[:1], False), acceptance(eid, errors[:1], False)
    assert_same(post_json(client, path, undo_s), engine.set_acceptance(undo_e))
    check(409, 1)
    assert engine.store.snapshot(engine.session).pdf_bytes is not None


def test_pdf_have_version_omits_bytes():
    services = FakeServices()
    engine = make_engine(services)
    assert engine.load_workbook("SYNTHETIC.xlsx", b"SYNTHETIC")["status"] == 200
    first = engine.get_pdf(None)
    assert first["status"] == 200
    assert isinstance(first["pdf_version"], int)
    assert first["pdf"][:5] == PDF_MAGIC
    assert engine.get_pdf(first["pdf_version"]) == {"status": 200, "pdf_version": first["pdf_version"]}
    assert services.render_calls == 1
    assert engine.load_workbook("SYNTHETIC.xlsx", b"SYNTHETIC")["status"] == 200
    second = engine.get_pdf(first["pdf_version"])
    assert "pdf" in second
    assert second["pdf_version"] > first["pdf_version"]


def test_pdf_render_failure_is_500_and_not_cached():
    server_services, engine_services = FakeServices(), FakeServices()
    client = server_client(server_services)
    engine = make_engine(engine_services)
    assert_same(post_file(client, "SYNTHETIC.xlsx", b"SYNTHETIC"), engine.load_workbook("SYNTHETIC.xlsx", b"SYNTHETIC"))
    server_services.render_error = RuntimeError("SYNTHETIC")
    engine_services.render_error = RuntimeError("SYNTHETIC")
    reply = engine.get_pdf(None)
    assert reply == {"status": 500, "detail": MSG_PDF_FAILED}
    assert_same(client.get("/api/report/pdf"), reply)
    assert engine.store.snapshot(engine.session).pdf_bytes is None
    server_services.render_error = None
    engine_services.render_error = None
    reply = engine.get_pdf(None)
    assert reply["status"] == 200
    assert_same(client.get("/api/report/pdf"), reply)
    assert server_services.render_calls == engine_services.render_calls == 2


@pytest.mark.parametrize("error", [MemoryError(), RecursionError()], ids=["memory", "recursion"])
def test_pdf_memory_error_asks_for_restart(error):
    services = FakeServices()
    engine = make_engine(services)
    assert engine.load_workbook("SYNTHETIC.xlsx", b"SYNTHETIC")["status"] == 200
    services.render_error = error
    assert engine.get_pdf(None) == {"status": 500, "detail": MSG_PDF_FAILED, "restart": True}


def test_acceptance_keeps_pdf_version_and_cache():
    services = FakeServices()
    engine = make_engine(services)
    up = engine.load_workbook("SYNTHETIC.xlsx", b"SYNTHETIC")
    first = engine.get_pdf(None)
    reply = engine.set_acceptance(acceptance(json.loads(up["json"])["report_id"], ["1"]))
    assert reply["status"] == 200
    assert engine.get_pdf(first["pdf_version"]) == {"status": 200, "pdf_version": first["pdf_version"]}
    assert services.render_calls == 1


@pytest.mark.parametrize(
    "body, status, detail",
    [
        ('{"to": ""}', 501, MSG_EMAIL_UNAVAILABLE),
        ("not json", 422, MSG_BAD_REQUEST_FORMAT),
        ('{"to": 5}', 422, MSG_BAD_REQUEST_FORMAT),
    ],
)
def test_email_is_501_or_422_like_render(body, status, detail):
    client = server_client(FakeServices(), outlook_email="off")
    engine = make_engine(FakeServices())
    response = post_json(client, "/api/report/email", body)
    reply = engine.email(body)
    assert reply == {"status": status, "detail": detail}
    assert_same(response, reply)


def test_methods_never_raise(monkeypatch):
    services = FakeServices()
    engine = make_engine(services)
    services.build_error = ValueError("SYNTHETIC")
    assert engine.load_workbook("SYNTHETIC.xlsx", b"SYNTHETIC") == {"status": 500, "detail": MSG_SERVER_ERROR}
    services.build_error = None
    up = engine.load_workbook("SYNTHETIC.xlsx", b"SYNTHETIC")
    assert up["status"] == 200
    services.render_error = ValueError("SYNTHETIC")
    assert engine.get_pdf(None) == {"status": 500, "detail": MSG_PDF_FAILED}

    def boom(*args, **kwargs):
        raise RecursionError()

    monkeypatch.setattr(engine.store, "update_issue_acceptance", boom)
    body = acceptance(json.loads(up["json"])["report_id"], ["1"])
    assert engine.set_acceptance(body) == {"status": 500, "detail": MSG_SERVER_ERROR, "restart": True}
