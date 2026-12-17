"""SYNTHETIC large workbook for the parity harness (spec 10.3, 10.6).

  python tools/pages/make_large_workbook.py [--out DIR]

Writes ``large.xlsx``: 3 analysis tabs of 1,500 rows each, invented content only.
Without ``--out`` the file goes to a new temp folder; a path inside the work tree
is refused unless git ignores it (spec 7.2).
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(path: Path, alias: str):
    spec = importlib.util.spec_from_file_location(alias, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load(HERE / "check_data_guard.py", "make_large_workbook_guard")
synthetic = _load(HERE.parent / "make_synthetic_workbook.py", "make_large_workbook_synthetic")

KEPT_FIRST_ROW = 3
KEPT_ROWS = 6
LAST_COLUMN = 22


def build_large_workbook(tabs: int = 3, rows_per_tab: int = 1500) -> bytes:
    wb = synthetic.make_clean_workbook()
    kept = []
    for name in (synthetic.CLEAN_TAB_601, synthetic.CLEAN_TAB_602):
        ws = wb[name]
        for r in range(KEPT_FIRST_ROW, ws.max_row + 1):
            kept.append([ws.cell(row=r, column=c).value for c in range(1, LAST_COLUMN + 1)])
    assert len(kept) == KEPT_ROWS
    for name in (synthetic.CLEAN_TAB_601, synthetic.CLEAN_TAB_602):
        del wb[name]
    wb["UOIR"].delete_rows(5, 2)

    for t in range(1, tabs + 1):
        synthetic.add_uoir_row(wb, 900 + t, f"SYNTHETIC Large Case {t}", f"SYNTHETIC Large Equipment {t}")
        title = f"SYNTHETIC Large Case {t}"
        ws = wb.create_sheet(synthetic.analysis_tab_name(900 + t, f"Large Case {t}"))
        ws["B1"] = title
        for c, header in enumerate(synthetic.ANALYSIS_HEADERS, start=1):
            ws.cell(row=2, column=c, value=header)
        for n in range(1, rows_per_tab + 1):
            values = list(kept[n % KEPT_ROWS])
            values[0] = n
            values[1] = f"SYNTHETIC failure mode {t}-{n}"
            values[14] = f"SYNTHETIC task {t}-{n}"
            for c, value in enumerate(values, start=1):
                if value is not None:
                    ws.cell(row=KEPT_FIRST_ROW - 1 + n, column=c, value=value)
    return synthetic.to_bytes(wb)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the SYNTHETIC large workbook.")
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    out = guard.output_dir(args.out)
    data = build_large_workbook()
    path = out / "large.xlsx"
    path.write_bytes(data)
    print(f"Wrote SYNTHETIC large workbook ({len(data)} bytes) to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
