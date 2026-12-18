"""Parity comparison (spec 10.3, 10.6). Stdlib plus PyMuPDF (test-only).

  python tools/pages/parity/compare.py all --out DIR [--heap-gate]
  python tools/pages/parity/compare.py pdf A B

Reads only; writes nothing but the job summary (``GITHUB_STEP_SUMMARY``). Exit 0 on
success (last line ``Parity: OK``), 1 otherwise. Timings are recorded, never gated; with --heap-gate a large-workbook heap over 1 GiB (or no heap figure) is a problem.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

CASES = ("sample", "edge", "clean", "large")
FIXTURES = ("normal", "stress", "adversarial")
HEAP_LIMIT_BYTES = 1024 ** 3
CI_BUDGETS = {
    "engine_ready_ms": 20000,
    "sample.read_ms": 3000,
    "large.read_ms": 60000,
    "sample.pdf_ms": 10000,
    "large.pdf_ms": 300000,
    "heap_bytes_large": HEAP_LIMIT_BYTES,
}
INTEGRITY_KEYS = ("core_name_mismatch_failed",)
_DROPPED = ("report_id", "generated_at")


def normalise_report(text: str) -> dict:
    data = json.loads(text)
    for key in _DROPPED:
        data.pop(key, None)
    return data


def _dictionary_text(doc, xref: int, info_xref: int | None) -> str:
    text = re.sub(r"/Length\s+\d+", "/Length", doc.xref_object(xref))
    if xref == info_xref:
        text = re.sub(r"/(CreationDate|ModDate)\s*(\((?:\\.|[^\\)])*\)|<[0-9A-Fa-f\s]*>)", r"/\1", text)
    return text


def _info_xref(doc) -> int | None:
    kind, value = doc.xref_get_key(-1, "Info")
    match = re.match(r"(\d+)\s+0\s+R", value) if kind == "xref" else None
    return int(match.group(1)) if match else None


def compare_pdfs(a: bytes, b: bytes) -> list[str]:
    import pymupdf

    da = pymupdf.open(stream=a, filetype="pdf")
    db = pymupdf.open(stream=b, filetype="pdf")
    try:
        problems: list[str] = []
        if da.xref_length() != db.xref_length():
            problems.append(f"xref count: {da.xref_length()} != {db.xref_length()}")
        if da.page_count != db.page_count:
            problems.append(f"page count: {da.page_count} != {db.page_count}")
        if problems:
            return problems
        info_a, info_b = _info_xref(da), _info_xref(db)
        for i in range(1, da.xref_length()):
            if _dictionary_text(da, i, info_a) != _dictionary_text(db, i, info_b):
                problems.append(f"object {i}: dictionary differs")
            if da.xref_is_stream(i) != db.xref_is_stream(i) or (
                da.xref_is_stream(i) and da.xref_stream(i) != db.xref_stream(i)
            ):
                problems.append(f"object {i}: stream differs")
        return problems
    finally:
        da.close()
        db.close()


def compare_dispatch(native: list, pyodide: list) -> list[str]:
    if len(native) != len(pyodide):
        return [f"dispatch length: {len(native)} != {len(pyodide)}"]
    problems: list[str] = []
    for n, p in zip(native, pyodide):
        step = n.get("step")
        if p.get("step") != step:
            problems.append(f"dispatch {step}: step differs")
            continue
        for field in ("status", "detail", "error_count"):
            if n.get(field) != p.get(field):
                problems.append(f"dispatch {step}: {field} differs")
        nj, pj = n.get("json"), p.get("json")
        if (nj is None) != (pj is None) or (
            nj is not None and normalise_report(nj) != normalise_report(pj)
        ):
            problems.append(f"dispatch {step}: json differs")
    return problems


def summary(out: Path) -> str:
    metrics_path = Path(out) / "pyodide" / "metrics.json"
    metrics = json.loads(metrics_path.read_text(encoding="utf-8")) if metrics_path.is_file() else {}
    cases = metrics.get("cases", {})
    rows: list[tuple[str, object]] = [("engine_ready_ms", metrics.get("engine_ready_ms"))]
    for case in CASES:
        if case in cases:
            rows.append((f"{case}.read_ms", cases[case].get("read_ms")))
            rows.append((f"{case}.pdf_ms", cases[case].get("pdf_ms")))
    rows.append(("heap_bytes_large", metrics.get("heap_bytes_large")))
    lines = ["| Measure | Recorded | CI budget |", "|---|---|---|"]
    for name, value in rows:
        budget = CI_BUDGETS.get(name)
        recorded = "—" if value is None else str(value)
        lines.append(f"| {name} | {recorded} | {'—' if budget is None else budget} |")
    table = "\n".join(lines)
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if target:
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(table + "\n")
    return table


def _read(path: Path):
    return path.read_bytes()


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def compare_all(out: Path) -> list[str]:
    problems: list[str] = []

    def need(rel: str) -> Path | None:
        path = out / rel
        if path.is_file():
            return path
        problems.append(f"missing: {rel}")
        return None

    for case in CASES:
        n, p = need(f"native/{case}.json"), need(f"pyodide/{case}.json")
        if n and p:
            a, b = normalise_report(n.read_text(encoding="utf-8")), normalise_report(p.read_text(encoding="utf-8"))
            if a != b:
                keys = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
                problems.append(f"report {case}: differs in {', '.join(keys)}")
        pn, pp = out / "native" / f"{case}.pdf", out / "pyodide" / f"{case}.pdf"
        if pn.is_file() != pp.is_file():
            problems.append(f"pdf {case}: only one side")
        elif pn.is_file():
            problems += [f"pdf {case}: {line}" for line in compare_pdfs(_read(pn), _read(pp))]
    for fixture in FIXTURES:
        n, p = need(f"native/fixture-{fixture}.pdf"), need(f"pyodide/fixture-{fixture}.pdf")
        if n and p:
            problems += [f"pdf fixture-{fixture}: {line}" for line in compare_pdfs(_read(n), _read(p))]
    n, p = need("native/dispatch-edge.json"), need("pyodide/dispatch-edge.json")
    if n and p:
        problems += compare_dispatch(_json(n), _json(p))
    integrity = need("pyodide/integrity.json")
    if integrity:
        try:
            data = _json(integrity)
        except ValueError:
            data = None
        if data != dict.fromkeys(INTEGRITY_KEYS, True):
            problems.append(
                'integrity: pyodide/integrity.json must be {"core_name_mismatch_failed": true}'
            )
    return problems


def heap_gate(metrics: dict) -> str | None:
    value = metrics.get("heap_bytes_large")
    if not isinstance(value, int) or isinstance(value, bool):
        return "Heap budget missed: no heap figure recorded"
    if value > HEAP_LIMIT_BYTES:
        return f"Heap budget missed: {value} bytes > 1 GiB"
    return None


def _finish(problems: list[str]) -> int:
    for line in problems:
        print(line)
    if problems:
        print(f"Parity: {len(problems)} problem(s).")
        return 1
    print("Parity: OK")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare native and Pyodide parity outputs.")
    sub = parser.add_subparsers(dest="command", required=True)
    all_parser = sub.add_parser("all")
    all_parser.add_argument("--out", type=Path, required=True)
    all_parser.add_argument("--heap-gate", action="store_true")
    pdf_parser = sub.add_parser("pdf")
    pdf_parser.add_argument("a", type=Path)
    pdf_parser.add_argument("b", type=Path)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if args.command == "pdf":
        return _finish(compare_pdfs(_read(args.a), _read(args.b)))
    heap_problems: list[str] = []
    if args.heap_gate:
        try:
            metrics = _json(args.out / "pyodide" / "metrics.json")
        except (OSError, ValueError):
            metrics = {}
        message = heap_gate(metrics if isinstance(metrics, dict) else {})
        if message:
            print(message, flush=True)
            heap_problems.append(message)
    problems = heap_problems + compare_all(args.out)
    print(summary(args.out))
    return _finish(problems)


if __name__ == "__main__":
    sys.exit(main())
