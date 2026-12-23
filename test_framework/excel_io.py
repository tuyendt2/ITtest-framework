"""
excel_io.py - read test cases from Excel, write the result report to Excel (openpyxl).

Python features shown: openpyxl reading/writing, styles, hyperlinks, conditional
fills, freeze panes, auto-filter, dict comprehensions, os.path.relpath.
"""
from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from common import TestResult, Verdict

# Column headers are normalised (lower case, non-alphanumerics -> "_") and then
# mapped through these aliases, so "Status on port" == "port_status" etc.
ALIASES = {
    "id": "test_id", "tc_id": "test_id", "test_case": "test_id", "testcase": "test_id",
    "test_case_id": "test_id", "test_name": "test_id",
    "exe": "executable", "binary": "executable", "executable_path": "executable",
    "input": "inputs", "input_parameters": "inputs", "parameters": "inputs",
    "args": "inputs", "arguments": "inputs", "command_line": "inputs",
    "output_string": "expected_output", "output_strings": "expected_output",
    "expected_output_string": "expected_output", "console_output": "expected_output",
    "expected_log": "expected_output", "output": "expected_output",
    "status_on_port": "port_status", "port_state": "port_status", "port_states": "port_status",
    "event_after_startup": "events_after_startup", "events_after_start": "events_after_startup",
    "after_startup": "events_after_startup",
    "event_before_shutdown": "events_before_shutdown", "before_shutdown": "events_before_shutdown",
    "exit_code": "expected_exit_code", "files": "expected_files", "output_files": "expected_files",
    "startup_condition": "startup", "ready": "startup", "wait_for": "startup",
    "enable": "enabled", "run": "enabled",
}

FILLS = {
    Verdict.PASS: PatternFill("solid", fgColor="C6EFCE"),
    Verdict.FAIL: PatternFill("solid", fgColor="FFC7CE"),
    Verdict.ERROR: PatternFill("solid", fgColor="FFEB9C"),
    Verdict.SKIPPED: PatternFill("solid", fgColor="D9D9D9"),
}
HEADER_FILL = PatternFill("solid", fgColor="305496")
HEADER_FONT = Font(bold=True, color="FFFFFF")


def normalise_header(name: object) -> str:
    key = re.sub(r"[^0-9a-z]+", "_", str(name or "").strip().lower()).strip("_")
    return ALIASES.get(key, key)


def read_test_cases(path: Path, sheet: str | None = None) -> list[dict[str, object]]:
    """Return one dict per non-empty data row: {normalised_header: cell value}."""
    wb = load_workbook(path, data_only=True)        # data_only: formulas -> their values
    if sheet:
        ws = wb[sheet]
    else:
        ws = wb["TestCases"] if "TestCases" in wb.sheetnames else wb.active
    rows = ws.iter_rows(values_only=True)
    header: list[str] = []
    for row in rows:                                  # first non-empty row is the header
        if any(c is not None for c in row):
            header = [normalise_header(c) for c in row]
            break
    if "test_id" not in header:
        raise ValueError(f"{path}: no 'test_id' column found in header {header}")

    cases = []
    for excel_row, row in enumerate(rows, start=2):
        if all(c is None or str(c).strip() == "" for c in row):
            continue
        record = {h: v for h, v in zip(header, row) if h}
        record["_excel_row"] = excel_row
        cases.append(record)
    return cases


def _style_header(ws, ncols: int) -> None:
    for col in range(1, ncols + 1):
        c = ws.cell(row=1, column=col)
        c.fill, c.font = HEADER_FILL, HEADER_FONT
        c.alignment = Alignment(vertical="center")
    ws.freeze_panes = "A2"


def _link(cell, target: Path, report_dir: Path, text: str) -> None:
    rel = os.path.relpath(target, report_dir)          # relative => the run folder can be moved/zipped
    cell.value = text
    cell.hyperlink = rel.replace(os.sep, "/")
    cell.style = "Hyperlink"


def write_report(path: Path, results: list[TestResult], meta: dict[str, object],
                 case_rows: dict[str, dict[str, object]]) -> None:
    report_dir = path.parent.resolve()
    wb = Workbook()

    # ---- Summary sheet ----------------------------------------------------
    ws = wb.active
    ws.title = "Summary"
    counts = {v: sum(1 for r in results if r.verdict == v) for v in Verdict}
    executed = len(results) - counts[Verdict.SKIPPED]
    rows = [("Test report", ""), ("", "")]
    rows += [(k, str(v)) for k, v in meta.items()]
    rows += [("", ""), ("Total test cases", len(results)), ("Executed", executed)]
    rows += [(v.value, counts[v]) for v in Verdict]
    rows += [("Pass rate", f"{(counts[Verdict.PASS] / executed * 100) if executed else 0:.1f}%")]
    for r in rows:
        ws.append(r)
    ws["A1"].font = Font(bold=True, size=14)
    for row in ws.iter_rows(min_row=1, max_col=2):
        label, value = row
        try:
            value.fill = FILLS[Verdict(label.value)]
        except ValueError:
            pass
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 80

    # ---- Results sheet (one row per test case) ----------------------------
    ws = wb.create_sheet("Results")
    headers = ["test_id", "description", "result", "duration_s", "exit_code",
               "checks", "failed_checks", "failure_details", "error",
               "test_folder", "console_log", "executor_log", "port", "inputs", "command"]
    ws.append(headers)
    for res in results:
        row = case_rows.get(res.test_id, {})
        failed = res.failed_checks
        ws.append([
            res.test_id, row.get("description") or "", res.verdict.value, res.duration_s,
            res.exit_code, len(res.checks), len(failed),
            "\n".join(f"{c.name}: {c.detail}" for c in failed), res.error,
            "", "", "", row.get("port"), row.get("inputs") or "", res.command,
        ])
        r = ws.max_row
        ws.cell(r, 3).fill = FILLS[res.verdict]
        ws.cell(r, 3).font = Font(bold=True)
        test_dir = Path(res.test_dir)
        _link(ws.cell(r, 10), test_dir, report_dir, test_dir.name)
        _link(ws.cell(r, 11), test_dir / "console.log", report_dir, "console.log")
        _link(ws.cell(r, 12), test_dir / "executor.log", report_dir, "executor.log")
        for col in (2, 8, 9, 14, 15):
            ws.cell(r, col).alignment = Alignment(wrap_text=True, vertical="top")
    _style_header(ws, len(headers))
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{ws.max_row}"
    widths = [14, 35, 10, 11, 10, 8, 13, 70, 40, 16, 13, 13, 8, 40, 60]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    # ---- Checks sheet (every individual check) ----------------------------
    ws = wb.create_sheet("Checks")
    ws.append(["test_id", "check", "result", "detail"])
    for res in results:
        for c in res.checks:
            ws.append([res.test_id, c.name, "PASS" if c.passed else "FAIL", c.detail])
            ws.cell(ws.max_row, 3).fill = FILLS[Verdict.PASS if c.passed else Verdict.FAIL]
    _style_header(ws, 4)
    ws.auto_filter.ref = f"A1:D{ws.max_row}"
    for col, w in zip("ABCD", (14, 60, 8, 90)):
        ws.column_dimensions[col].width = w

    wb.active = 1                                      # open on the Results sheet
    wb.save(path)


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")
