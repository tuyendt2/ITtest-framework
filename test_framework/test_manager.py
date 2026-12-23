#!/usr/bin/env python3
"""
test_manager.py - run every test case of an Excel sheet and produce an Excel report.

    python3 test_manager.py testcases/sample_testcases.xlsx
    python3 test_manager.py tests.xlsx --executable ./build/my_server --filter "TC_01*" --jobs 4

What it does
------------
  * reads the test cases (one row = one test case) from the Excel file
  * creates   <execute_folder>/run_<timestamp>/
                  test_report.xlsx           <- PASS/FAIL per test, links to folders/logs
                  <copy of the input excel>
                  manager.log
                  <test_id>/                 <- one folder per test case
                      console.log            stdout+stderr of the executable
                      executor.log           every step the executor did
                      result.json            machine-readable verdict + checks
                      testcase.json          the test definition as it was run
                      output/                the output directory given to the executable
  * runs the TestExecutor for each enabled case (optionally in parallel)
  * exit code 0 if nothing FAILED/ERRORED (CI friendly), 1 otherwise

Python features shown: argparse, fnmatch, ThreadPoolExecutor, logging setup,
shutil.copy2, platform info, f-string tables.
"""
from __future__ import annotations

import argparse
import fnmatch
import logging
import platform
import re
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import TestResult, Verdict
from excel_io import read_test_cases, timestamp, write_report
from test_executor import TestCaseSpec, TestExecutor

log = logging.getLogger("manager")


class TestManager:
    def __init__(self, excel: Path, execute_folder: Path, executable: str | None = None,
                 sheet: str | None = None, filters: list[str] | None = None, jobs: int = 1,
                 line_buffered: bool = True, stop_on_fail: bool = False):
        self.excel = excel.resolve()
        self.execute_folder = execute_folder.resolve()
        self.default_executable = executable
        self.sheet = sheet
        self.filters = filters or []
        self.jobs = max(1, jobs)
        self.line_buffered = line_buffered
        self.stop_on_fail = stop_on_fail
        self.run_dir = self.execute_folder / f"run_{timestamp()}"

    # -- loading ----------------------------------------------------------
    def load(self) -> tuple[list[TestCaseSpec], dict[str, dict]]:
        rows = read_test_cases(self.excel, self.sheet)
        specs, by_id, seen = [], {}, set()
        for row in rows:
            if self.default_executable and not row.get("executable"):
                row["executable"] = self.default_executable
            spec = TestCaseSpec.from_row(row)
            if not spec.test_id:
                spec.test_id = f"row{row['_excel_row']}"
            spec.test_id = re.sub(r"[^\w.-]+", "_", spec.test_id)     # safe folder name
            if spec.test_id in seen:                                   # keep ids unique
                spec.test_id = f"{spec.test_id}_row{row['_excel_row']}"
            seen.add(spec.test_id)
            if self.filters and not any(fnmatch.fnmatch(spec.test_id, f) for f in self.filters):
                continue
            specs.append(spec)
            by_id[spec.test_id] = row
        return specs, by_id

    # -- running ----------------------------------------------------------
    def run_one(self, spec: TestCaseSpec) -> TestResult:
        log.info("=== %s START  %s", spec.test_id, spec.description)
        executor = TestExecutor(spec, self.run_dir / spec.test_id, base_dir=self.excel.parent,
                                line_buffered=self.line_buffered)
        res = executor.run()
        msg = f"=== {spec.test_id} {res.verdict.value} ({res.duration_s:.2f}s)"
        for c in res.failed_checks:
            msg += f"\n      FAILED: {c.name} -> {c.detail}"
        if res.error:
            msg += f"\n      ERROR: {res.error}"
        (log.info if res.verdict in (Verdict.PASS, Verdict.SKIPPED) else log.warning)(msg)
        return res

    def run(self) -> list[TestResult]:
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self._setup_file_log()
        shutil.copy2(self.excel, self.run_dir / self.excel.name)   # keep the exact input used
        specs, rows = self.load()
        log.info("loaded %d test case(s) from %s", len(specs), self.excel)
        log.info("run folder: %s", self.run_dir)

        t0 = time.monotonic()
        results: list[TestResult] = []
        if self.jobs == 1:
            for spec in specs:
                res = self.run_one(spec)
                results.append(res)
                if self.stop_on_fail and res.verdict in (Verdict.FAIL, Verdict.ERROR):
                    log.warning("stop-on-fail: aborting remaining tests")
                    break
        else:
            # NOTE: parallel runs need distinct ports per test case in the sheet!
            with ThreadPoolExecutor(max_workers=self.jobs) as pool:
                results = list(pool.map(self.run_one, specs))   # keeps the sheet order

        elapsed = time.monotonic() - t0
        report = self.run_dir / "test_report.xlsx"
        meta = {
            "Input file": str(self.excel),
            "Run folder": str(self.run_dir),
            "Started": self.run_dir.name.removeprefix("run_"),
            "Duration": f"{elapsed:.1f} s",
            "Host": f"{platform.node()} ({platform.system()} {platform.release()})",
            "Python": platform.python_version(),
            "Filters": ", ".join(self.filters) or "(all)",
        }
        write_report(report, results, meta, rows)
        self._print_summary(results, elapsed, report)
        return results

    # -- helpers ----------------------------------------------------------
    def _setup_file_log(self) -> None:
        fh = logging.FileHandler(self.run_dir / "manager.log", encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s"))
        logging.getLogger().addHandler(fh)

    @staticmethod
    def _print_summary(results: list[TestResult], elapsed: float, report: Path) -> None:
        width = max([len(r.test_id) for r in results] + [7])
        print("\n" + "=" * (width + 30))
        print(f"{'TEST ID':<{width}}  {'RESULT':<8} {'TIME':>8}")
        print("-" * (width + 30))
        for r in results:
            print(f"{r.test_id:<{width}}  {r.verdict.value:<8} {r.duration_s:>7.2f}s")
        print("-" * (width + 30))
        counts = {v.value: sum(r.verdict == v for r in results) for v in Verdict}
        print("  ".join(f"{k}={v}" for k, v in counts.items()) + f"   total time {elapsed:.1f}s")
        print(f"Report: {report}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Run Excel-defined integration tests.")
    p.add_argument("excel", type=Path, help="Excel file with the test cases")
    p.add_argument("--sheet", help="sheet name (default: 'TestCases' or the first sheet)")
    p.add_argument("--executable", help="default executable for rows with an empty 'executable'")
    p.add_argument("--execute-folder", type=Path, default=Path("execute_folder"),
                   help="root folder for run results (default: ./execute_folder)")
    p.add_argument("--filter", action="append", default=[],
                   help="only run test ids matching this glob (repeatable), e.g. 'TC_00*'")
    p.add_argument("--jobs", "-j", type=int, default=1, help="parallel test cases (default 1)")
    p.add_argument("--stop-on-fail", action="store_true", help="stop at the first FAIL/ERROR")
    p.add_argument("--no-stdbuf", action="store_true",
                   help="don't force line-buffered stdout of the executable via stdbuf")
    p.add_argument("-v", "--verbose", action="store_true", help="also print every executor step")
    a = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s",
                        stream=sys.stdout)
    if not a.verbose:                 # executor details still go to each test's executor.log
        logging.getLogger("executor").propagate = False

    mgr = TestManager(a.excel, a.execute_folder, a.executable, a.sheet, a.filter, a.jobs,
                      line_buffered=not a.no_stdbuf, stop_on_fail=a.stop_on_fail)
    results = mgr.run()
    bad = [r for r in results if r.verdict in (Verdict.FAIL, Verdict.ERROR)]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
