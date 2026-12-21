"""Native side of the parity harness (spec 10.3): SYNTHETIC inputs, server-side answers.

  python tools/pages/parity/native_outputs.py [--out DIR] [--only NAMES]

Writes, under --out: workbooks/<case>.xlsx, native/<case>.json, native/<case>.pdf,
fixtures/<fixture>.json, native/fixture-<fixture>.pdf and native/dispatch-edge.json.
The in-browser side (Pyodide) makes the same calls on the same bytes.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

CASES = ("sample", "edge", "clean", "large")
FIXTURES = ("normal", "stress", "adversarial")
DISPATCH_STEPS = ("pdf-blocked", "accept-all", "pdf-allowed", "undo-one", "pdf-blocked-again")


def _load(path: Path, alias: str):
    spec = importlib.util.spec_from_file_location(alias, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load(REPO_ROOT / "tools/pages/check_data_guard.py", "native_outputs_guard")
synthetic = _load(REPO_ROOT / "tools/make_synthetic_workbook.py", "native_outputs_synthetic")
large = _load(REPO_ROOT / "tools/pages/make_large_workbook.py", "native_outputs_large")
fixture_module = _load(REPO_ROOT / "backend/tests/test_pdf_fixtures.py", "native_outputs_fixtures")

from backend.browser.dispatch import BrowserEngine  # noqa: E402
from backend.api.services import ReportServices  # noqa: E402
from backend.report.models import Report  # noqa: E402


def dump(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def workbook_bytes(case: str) -> bytes:
    return large.build_large_workbook() if case == "large" else synthetic.VARIANTS[case]()


def accept_all_body(load_json: str) -> str:
    report = json.loads(load_json)
    ids = [i["id"] for i in report["issues"] if i["acceptable"] and not i["accepted"]]
    return json.dumps({"report_id": report["report_id"], "ids": ids, "accepted": True})


def undo_one_body(accepted_json: str) -> str:
    report = json.loads(accepted_json)
    first = next(i["id"] for i in report["issues"] if i["severity"] == "error" and i["acceptable"])
    return json.dumps({"report_id": report["report_id"], "ids": [first], "accepted": False})


def _entry(step: str, reply: dict) -> dict:
    return {
        "step": step,
        "status": reply.get("status"),
        "detail": reply.get("detail"),
        "error_count": reply.get("error_count"),
        "json": reply.get("json"),
    }


def run_dispatch(data: bytes) -> list[dict]:
    engine = BrowserEngine()
    loaded = engine.load_workbook("edge.xlsx", data)
    if loaded["status"] != 200:
        raise SystemExit(f"Native load failed: edge ({loaded['status']})")
    entries = [_entry("pdf-blocked", engine.get_pdf(None))]
    accepted = engine.set_acceptance(accept_all_body(loaded["json"]))
    entries.append(_entry("accept-all", accepted))
    entries.append(_entry("pdf-allowed", engine.get_pdf(None)))
    entries.append(_entry("undo-one", engine.set_acceptance(undo_one_body(accepted["json"]))))
    entries.append(_entry("pdf-blocked-again", engine.get_pdf(None)))
    return entries


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the native parity outputs.")
    parser.add_argument("--out", default=None)
    parser.add_argument("--only", default=None)
    args = parser.parse_args(argv)
    out = guard.output_dir(args.out)

    names = list(CASES + FIXTURES)
    if args.only:
        names = [n.strip() for n in args.only.split(",") if n.strip()]
        for name in names:
            if name not in CASES + FIXTURES:
                print(f"Unknown case or fixture: {name}")
                return 2

    for case in (c for c in CASES if c in names):
        data = workbook_bytes(case)
        workbook = out / "workbooks" / f"{case}.xlsx"
        workbook.parent.mkdir(parents=True, exist_ok=True)
        workbook.write_bytes(data)
        data = workbook.read_bytes()
        engine = BrowserEngine()
        loaded = engine.load_workbook(f"{case}.xlsx", data)
        if loaded["status"] != 200:
            print(f"Native load failed: {case} ({loaded['status']})")
            return 1
        dump(out / "native" / f"{case}.json", json.loads(loaded["json"]))
        pdf = engine.get_pdf(None)
        if pdf["status"] == 200:
            (out / "native" / f"{case}.pdf").write_bytes(pdf["pdf"])
        if case == "edge":
            dump(out / "native" / "dispatch-edge.json", run_dispatch(data))

    for fixture in (f for f in FIXTURES if f in names):
        report = getattr(fixture_module, f"{fixture}_report")()
        path = out / "fixtures" / f"{fixture}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(report.model_dump_json().encode("utf-8"))
        text = path.read_bytes().decode("utf-8")
        pdf = ReportServices().render_pdf(Report.model_validate_json(text))
        (out / "native" / f"fixture-{fixture}.pdf").parent.mkdir(parents=True, exist_ok=True)
        (out / "native" / f"fixture-{fixture}.pdf").write_bytes(pdf)

    print(f"Native outputs written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
