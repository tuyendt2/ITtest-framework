#!/usr/bin/env python3
"""
test_executor.py - run ONE integration test case against a C/C++ executable.

Lifecycle of a test case
------------------------
  1. prepare   create <test_dir>/ and <test_dir>/output/, save testcase.json
  2. launch    start the executable with its inputs; stdout+stderr -> console.log
  3. startup   wait until it is ready:  port (LISTEN on port) | log: <text> | <seconds> | exit
  4. events_after_startup     run actions (send requests, connect, wait_log, cmd ...)
  5. port_status              verify TCP state(s) of the port: LISTEN / ESTABLISHED / CLOSED
  6. events_before_shutdown   run actions (e.g. query internal status one last time)
  7. shutdown  SIGTERM (default) | SIGINT | SIGKILL | send: QUIT | cmd: ... | wait
  8. verify    console output, exit code, expected files in the output dir
  9. report    result.json + executor.log in <test_dir>

It can be used as a library (the TestManager does that) or from the command line:

    python3 test_executor.py --exe sample_app/sample_server --port 9100 \
        --inputs "--port {port} --output-dir {output_dir}" \
        --expect "Server listening on port {port}" --port-status LISTEN \
        --after "send: STATUS => state=RUNNING" --test-dir /tmp/tc1

Python features shown: dataclasses with defaults/factories, classmethod
constructors, subprocess.Popen lifecycle, threading.Timer watchdog, context
managers, logging with per-test file handlers, shlex, pathlib, json.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import port_checker
from actions import Action, ActionContext, run_actions
from common import CheckResult, TestResult, Verdict, expand, split_lines, text_matches


# ---------------------------------------------------------------------------
# Test case definition (one row of the Excel sheet)
# ---------------------------------------------------------------------------
@dataclass
class TestCaseSpec:
    test_id: str
    executable: str = ""
    port: int | None = None
    inputs: str = ""                                    # command-line arguments, with placeholders
    description: str = ""
    startup: str = ""                                   # port | log: text | <seconds> | exit
    expected_output: list[str] = field(default_factory=list)
    port_status: list[str] = field(default_factory=list)          # LISTEN, 9001:LISTEN ...
    events_after_startup: list[str] = field(default_factory=list)
    events_before_shutdown: list[str] = field(default_factory=list)
    expected_files: list[str] = field(default_factory=list)
    expected_exit_code: int | None = None
    shutdown: str = "SIGTERM"
    timeout: float = 60.0                               # hard limit for the whole test case
    env: dict[str, str] = field(default_factory=dict)
    host: str = "127.0.0.1"
    enabled: bool = True
    extra: dict[str, object] = field(default_factory=dict)   # unknown Excel columns, kept for the report

    @classmethod
    def from_row(cls, row: dict[str, object]) -> TestCaseSpec:
        """Build from a dict of normalised column name -> cell value (see excel_io)."""
        def text(key, default=""):
            v = row.get(key)
            return default if v is None or str(v).strip() == "" else str(v).strip()

        def number(key, conv, default=None):
            v = text(key)
            return conv(float(v)) if v else default

        env = {}
        for line in split_lines(row.get("env")):
            k, _, v = line.partition("=")
            env[k.strip()] = v.strip()

        known = {f for f in cls.__dataclass_fields__}
        return cls(
            test_id=text("test_id"),
            executable=text("executable"),
            port=number("port", int),
            inputs=text("inputs"),
            description=text("description"),
            startup=text("startup"),
            expected_output=split_lines(row.get("expected_output")),
            port_status=split_lines(str(row.get("port_status") or "").replace(",", "\n")),
            events_after_startup=split_lines(row.get("events_after_startup")),
            events_before_shutdown=split_lines(row.get("events_before_shutdown")),
            expected_files=split_lines(row.get("expected_files")),
            expected_exit_code=number("expected_exit_code", int),
            shutdown=text("shutdown", "SIGTERM"),
            timeout=number("timeout", float, 60.0),
            env=env,
            host=text("host", "127.0.0.1"),
            enabled=text("enabled", "Y").upper() not in ("N", "NO", "FALSE", "0", "SKIP"),
            extra={k: v for k, v in row.items() if k not in known and k != "env"},
        )

    def validate(self) -> list[str]:
        """Return a list of configuration problems (empty = OK). Parses all actions up front
        so a typo in the sheet is reported as ERROR before the executable is started."""
        problems = []
        if not self.test_id:
            problems.append("test_id is empty")
        if not self.executable:
            problems.append("executable is empty (column 'executable' or --executable)")
        for line in self.events_after_startup + self.events_before_shutdown:
            try:
                Action.parse(line)
            except Exception as e:            # noqa: BLE001
                problems.append(str(e))
        needs_port = self.port_status or self.startup.lower() == "port"
        if needs_port and not self.port:
            problems.append("port_status/startup=port requires a port")
        return problems


# ---------------------------------------------------------------------------
# The executor
# ---------------------------------------------------------------------------
class TestExecutor:
    SHUTDOWN_GRACE_S = 10.0

    def __init__(self, spec: TestCaseSpec, test_dir: Path, base_dir: Path | None = None,
                 line_buffered: bool = True, default_timeout: float = 5.0):
        self.spec = spec
        self.test_dir = Path(test_dir).resolve()
        self.output_dir = self.test_dir / "output"
        self.console_log = self.test_dir / "console.log"
        self.base_dir = Path(base_dir or Path.cwd()).resolve()   # relative exe paths resolve here
        self.line_buffered = line_buffered
        self.default_timeout = default_timeout
        self.proc: subprocess.Popen | None = None
        self.checks: list[CheckResult] = []
        self._timed_out = threading.Event()
        self.log = logging.getLogger(f"executor.{spec.test_id}")

    # -- public API -------------------------------------------------------
    def run(self) -> TestResult:
        t0 = time.monotonic()
        result = TestResult(self.spec.test_id, Verdict.ERROR, test_dir=str(self.test_dir))
        self._prepare_dirs()
        handler = self._attach_file_logger()
        try:
            if not self.spec.enabled:
                result.verdict = Verdict.SKIPPED
                self.log.info("test case disabled - skipped")
                return result
            problems = self.spec.validate()
            if problems:
                raise ValueError("invalid test case: " + "; ".join(problems))
            result.command = self._run_lifecycle()
            result.exit_code = self.proc.returncode if self.proc else None
            result.checks = self.checks
            result.verdict = Verdict.PASS if all(c.passed for c in self.checks) else Verdict.FAIL
        except Exception as e:                  # noqa: BLE001 - any framework problem => ERROR
            self.log.exception("test case ERROR")
            result.error = f"{type(e).__name__}: {e}"
            result.checks = self.checks
        finally:
            self._kill_leftovers()
            result.duration_s = round(time.monotonic() - t0, 3)
            if result.exit_code is None and self.proc:
                result.exit_code = self.proc.returncode
            self.log.info("VERDICT %s in %.2fs (%d checks, %d failed)", result.verdict.value,
                          result.duration_s, len(result.checks), len(result.failed_checks))
            (self.test_dir / "result.json").write_text(json.dumps(result.to_dict(), indent=2))
            self.log.removeHandler(handler)
            handler.close()
        return result

    # -- lifecycle --------------------------------------------------------
    def _run_lifecycle(self) -> str:
        variables = self._variables()
        cmd = self._build_command(variables)
        cmd_text = shlex.join(cmd)
        self.log.info("test case %s: %s", self.spec.test_id, self.spec.description)
        self.log.info("command: %s", cmd_text)

        if self.spec.port and self.spec.startup.lower() != "exit" and self._port_in_use():
            raise RuntimeError(f"port {self.spec.port} is already in use by another process "
                               f"before the test started (check with: ss -tlnp | grep {self.spec.port})")

        env = {**os.environ, **{k: expand(v, variables) for k, v in self.spec.env.items()}}
        with open(self.console_log, "wb") as console:
            self.proc = subprocess.Popen(cmd, stdout=console, stderr=subprocess.STDOUT,
                                         stdin=subprocess.DEVNULL, cwd=self.output_dir, env=env,
                                         start_new_session=True)   # own process group
        variables["pid"] = self.proc.pid
        self.log.info("started pid %d", self.proc.pid)

        watchdog = threading.Timer(self.spec.timeout, self._on_timeout)
        watchdog.daemon = True
        watchdog.start()
        ctx = ActionContext(host=self.spec.host, port=self.spec.port, pid=self.proc.pid,
                            output_dir=self.output_dir, read_log=self._read_console,
                            variables=variables, log=self.log, default_timeout=self.default_timeout)
        try:
            one_shot = self.spec.startup.lower() == "exit"
            started = self._wait_startup(variables)
            if started or one_shot:
                self.checks += run_actions(self.spec.events_after_startup, ctx, "after_startup")
                if not one_shot:
                    self._check_port_status()
                self.checks += run_actions(self.spec.events_before_shutdown, ctx, "before_shutdown")
            ctx.close_connections()
            self._shutdown(ctx)
        finally:
            watchdog.cancel()
            ctx.close_connections()

        if self._timed_out.is_set():
            self.checks.append(CheckResult("test timeout", False,
                                           f"killed after {self.spec.timeout}s"))
        self._verify_output(variables)
        self._verify_exit_code()
        self._verify_files(variables)
        return cmd_text

    def _wait_startup(self, variables: dict) -> bool:
        """Return True if the process is up and ready."""
        mode = self.spec.startup or ("port" if self.spec.port else "1")
        mode_l = mode.lower()
        deadline = time.monotonic() + max(self.spec.timeout - 1, 1)
        self.log.info("waiting for startup (%s)", mode)

        if mode_l == "exit":                    # one-shot program: wait until it finishes
            try:
                self.proc.wait(timeout=self.spec.timeout)
            except subprocess.TimeoutExpired:
                pass
            self.log.info("process exited with %s", self.proc.returncode)
            return False

        def ready() -> bool:
            if mode_l == "port":
                return "LISTEN" in port_checker.port_states(self.proc.pid, self.spec.port)
            if mode_l.startswith("log:"):
                return text_matches(self._read_console(), expand(mode[4:].strip(), variables))[0]
            return False

        if mode_l not in ("port",) and not mode_l.startswith("log:"):
            # numeric delay
            delay = float(mode)
            end = time.monotonic() + delay
            while time.monotonic() < end and self.proc.poll() is None:
                time.sleep(0.05)
            ok = self.proc.poll() is None
        else:
            ok = False
            while time.monotonic() < deadline and self.proc.poll() is None:
                if ready():
                    ok = True
                    break
                time.sleep(0.1)

        if not ok:
            why = (f"process exited early with code {self.proc.returncode}"
                   if self.proc.poll() is not None else "timeout")
            self.checks.append(CheckResult(f"startup ({mode})", False, why))
            self.log.warning("startup failed: %s", why)
        else:
            self.checks.append(CheckResult(f"startup ({mode})", True, "process is ready"))
            self.log.info("startup OK")
        return ok

    def _check_port_status(self) -> None:
        for entry in self.spec.port_status:
            port, state = self.spec.port, entry
            if ":" in entry:                    # "9001:LISTEN"
                p, state = entry.split(":", 1)
                port = int(p)
            ok, detail = port_checker.check_port_state(self.proc.pid, port, state,
                                                       timeout=self.default_timeout)
            self.log.info("port status %s -> %s (%s)", entry, "OK" if ok else "FAILED", detail)
            self.checks.append(CheckResult(f"port status {entry}", ok, detail))

    def _shutdown(self, ctx: ActionContext) -> None:
        if self.proc.poll() is not None:
            self.log.info("process already exited with %s", self.proc.returncode)
            return
        how = expand(self.spec.shutdown or "SIGTERM", ctx.variables)
        self.log.info("shutdown via %s", how)
        if how.upper().startswith("SIG"):
            self.proc.send_signal(getattr(signal, how.upper()))
        elif how.lower() == "wait":
            pass                                 # process is expected to exit on its own
        else:                                    # an action, e.g. "send: QUIT => BYE"
            self.checks += run_actions([how], ctx, "shutdown")

        grace = self.spec.timeout if how.lower() == "wait" else self.SHUTDOWN_GRACE_S
        try:
            self.proc.wait(timeout=grace)
            if self._timed_out.is_set():         # it was the watchdog that killed it
                self.checks.append(CheckResult("graceful shutdown", False,
                                               "killed by the test timeout watchdog"))
            else:
                self.checks.append(CheckResult("graceful shutdown", True,
                                               f"exited with code {self.proc.returncode}"))
        except subprocess.TimeoutExpired:
            self.log.warning("process did not exit within %.0fs - SIGKILL", grace)
            self._kill_group(signal.SIGKILL)
            self.proc.wait()
            self.checks.append(CheckResult("graceful shutdown", False,
                                           f"did not exit within {grace}s, killed"))

    # -- verification -----------------------------------------------------
    def _verify_output(self, variables: dict) -> None:
        log_text = self._read_console()
        for exp in self.spec.expected_output:
            exp = expand(exp, variables)
            ok, desc = text_matches(log_text, exp)
            self.checks.append(CheckResult(f"console {desc}", ok, "" if ok else "not satisfied"))

    def _verify_exit_code(self) -> None:
        if self.spec.expected_exit_code is None:
            return
        rc = self.proc.returncode
        ok = rc == self.spec.expected_exit_code
        self.checks.append(CheckResult(f"exit code == {self.spec.expected_exit_code}", ok,
                                       f"actual {rc}"))

    def _verify_files(self, variables: dict) -> None:
        for entry in self.spec.expected_files:
            entry = expand(entry, variables)
            pattern, _, expected = (s.strip() for s in entry.partition("=>"))
            negate = pattern.startswith("!")
            pattern = pattern.lstrip("!")
            matches = sorted(self.output_dir.glob(pattern))
            if negate:
                ok = not matches
                self.checks.append(CheckResult(f"no file {pattern}", ok,
                                               ", ".join(m.name for m in matches)))
                continue
            if not matches:
                self.checks.append(CheckResult(f"file {pattern}", False, "not found in output dir"))
                continue
            if expected:
                ok, desc = text_matches(matches[0].read_text(errors="replace"), expected)
                self.checks.append(CheckResult(f"file {matches[0].name} {desc}", ok, ""))
            else:
                self.checks.append(CheckResult(f"file {pattern}", True,
                                               ", ".join(m.name for m in matches)))

    # -- helpers ----------------------------------------------------------
    def _variables(self) -> dict[str, object]:
        return {"port": self.spec.port or "", "host": self.spec.host,
                "output_dir": str(self.output_dir), "test_dir": str(self.test_dir),
                "test_id": self.spec.test_id}

    def _build_command(self, variables: dict) -> list[str]:
        exe = Path(expand(self.spec.executable, variables)).expanduser()
        if not exe.is_absolute():
            candidate = self.base_dir / exe
            exe = candidate if candidate.exists() else Path(shutil.which(str(exe)) or candidate)
        if not exe.is_file() or not os.access(exe, os.X_OK):
            raise FileNotFoundError(f"executable not found or not executable: {exe}")
        cmd = [str(exe)] + shlex.split(expand(self.spec.inputs, variables))
        # Programs writing to a file (not a terminal) block-buffer stdout, so log lines
        # would appear late. stdbuf forces line buffering for C stdio / iostreams.
        if self.line_buffered and shutil.which("stdbuf"):
            cmd = ["stdbuf", "-oL", "-eL"] + cmd
        return cmd

    def _prepare_dirs(self) -> None:
        if self.test_dir.exists():
            shutil.rmtree(self.test_dir)
        self.output_dir.mkdir(parents=True)
        (self.test_dir / "testcase.json").write_text(json.dumps(asdict(self.spec), indent=2,
                                                                default=str))

    def _attach_file_logger(self) -> logging.Handler:
        h = logging.FileHandler(self.test_dir / "executor.log", encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s"))
        self.log.addHandler(h)
        self.log.setLevel(logging.DEBUG)
        return h

    def _port_in_use(self) -> bool:
        """True if something already accepts connections on host:port (a leftover
        instance from an earlier run, or another program)."""
        try:
            with socket.create_connection((self.spec.host, self.spec.port), timeout=0.5):
                return True
        except OSError:
            return False

    def _read_console(self) -> str:
        try:
            return self.console_log.read_text(errors="replace")
        except FileNotFoundError:
            return ""

    def _on_timeout(self) -> None:
        self._timed_out.set()
        self.log.error("test timeout (%ss) - killing process group", self.spec.timeout)
        self._kill_group(signal.SIGKILL)

    def _kill_group(self, sig: int) -> None:
        if self.proc is None:
            return
        try:
            os.killpg(self.proc.pid, sig)
        except (ProcessLookupError, PermissionError):
            pass

    def _kill_leftovers(self) -> None:
        """Make sure nothing survives the test (children included)."""
        if self.proc is None:
            return
        if self.proc.poll() is None:
            self._kill_group(signal.SIGKILL)
            self.proc.wait()
        else:
            self._kill_group(signal.SIGKILL)   # children of an exited parent


# ---------------------------------------------------------------------------
# Command line: run a single test case without Excel
# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Run one integration test case.")
    p.add_argument("--exe", required=True, help="path to the executable")
    p.add_argument("--id", default="single_test", help="test id")
    p.add_argument("--port", type=int)
    p.add_argument("--inputs", default="", help='arguments, e.g. "--port {port} --out {output_dir}"')
    p.add_argument("--startup", default="", help="port | log: <text> | <seconds> | exit")
    p.add_argument("--expect", action="append", default=[], help="expected console text (repeatable)")
    p.add_argument("--port-status", action="append", default=[], help="LISTEN/ESTABLISHED/CLOSED")
    p.add_argument("--after", action="append", default=[], help="event after startup (repeatable)")
    p.add_argument("--before", action="append", default=[], help="event before shutdown (repeatable)")
    p.add_argument("--file", action="append", default=[], help="expected output file (repeatable)")
    p.add_argument("--exit-code", type=int)
    p.add_argument("--shutdown", default="SIGTERM")
    p.add_argument("--timeout", type=float, default=60)
    p.add_argument("--test-dir", default="./single_test_run")
    a = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s")
    spec = TestCaseSpec(test_id=a.id, executable=a.exe, port=a.port, inputs=a.inputs,
                        startup=a.startup, expected_output=a.expect, port_status=a.port_status,
                        events_after_startup=a.after, events_before_shutdown=a.before,
                        expected_files=a.file, expected_exit_code=a.exit_code,
                        shutdown=a.shutdown, timeout=a.timeout)
    result = TestExecutor(spec, Path(a.test_dir)).run()
    for c in result.checks:
        print(f"  [{'OK ' if c.passed else 'BAD'}] {c.name}  {c.detail}")
    print(f"{result.test_id}: {result.verdict.value}  {result.error}")
    return 0 if result.verdict == Verdict.PASS else 1


if __name__ == "__main__":
    sys.exit(main())
