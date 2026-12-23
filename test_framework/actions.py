"""
actions.py - the small "event language" used in the Excel columns
events_after_startup / events_before_shutdown (one action per line):

    sleep: 0.5                        wait 0.5 s
    send: STATUS => state=RUNNING     send a line to {host}:{port}; reply must contain text
    send[9001]: PING => re:^PONG$     another port; regex expectation
    send: RELOAD                      send without checking the reply
    connect                           open a persistent client connection (kept until shutdown)
    connect[9001]                     ... on another port
    disconnect                        close all persistent connections
    wait_log: Client connected        wait (default 5 s) until the console log contains text
    wait_log[10]: re:ready in \\d+ms   ... custom timeout, regex
    check_port: ESTABLISHED           port state at this moment (LISTEN/ESTABLISHED/CLOSED)
    check_port[9001]: LISTEN
    check_file: status.txt => state=RUNNING   file in the output dir must exist (and contain)
    cmd: ls {output_dir} => status.txt        run a shell command: exit 0 (and output contains)
    signal: SIGUSR1                   send a signal to the process under test

Every expectation accepts the same syntax: text | re:regex | !text (must NOT contain).
Placeholders {port} {host} {output_dir} {test_dir} {pid} are expanded first.

Python features shown: __init_subclass__ registry (plugin pattern), abstract
methods, regex parsing, sockets, subprocess, signal.
"""
from __future__ import annotations

import logging
import os
import re
import signal as signal_mod
import socket
import subprocess
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import port_checker
from common import CheckResult, expand, text_matches


@dataclass
class ActionContext:
    """Everything an action may need, handed over by the TestExecutor."""
    host: str
    port: int | None
    pid: int
    output_dir: Path
    read_log: Callable[[], str]               # returns the console log so far
    variables: dict[str, object]
    log: logging.Logger
    default_timeout: float = 5.0
    connections: list[socket.socket] = field(default_factory=list)

    def close_connections(self) -> None:
        for s in self.connections:
            try:
                s.close()
            except OSError:
                pass
        self.connections.clear()


class ActionError(Exception):
    pass


# keyword[option]: argument
_LINE_RE = re.compile(r"^\s*(?P<kw>\w+)\s*(?:\[(?P<opt>[^\]]*)\])?\s*(?::\s*(?P<arg>.*))?$")


class Action(ABC):
    registry: dict[str, type[Action]] = {}
    keyword: str = ""

    def __init_subclass__(cls, keyword: str = "", **kwargs):
        super().__init_subclass__(**kwargs)
        if keyword:
            cls.keyword = keyword
            Action.registry[keyword] = cls

    def __init__(self, line: str, option: str, arg: str):
        self.line, self.option, self.arg = line, option, arg

    @classmethod
    def parse(cls, line: str) -> Action:
        m = _LINE_RE.match(line)
        if not m or m["kw"].lower() not in cls.registry:
            known = ", ".join(sorted(cls.registry))
            raise ActionError(f"cannot parse action {line!r} (known actions: {known})")
        return cls.registry[m["kw"].lower()](line, (m["opt"] or "").strip(), (m["arg"] or "").strip())

    # helpers ---------------------------------------------------------------
    def split_expect(self) -> tuple[str, str | None]:
        """'payload => expected' -> ('payload', 'expected')"""
        if "=>" in self.arg:
            left, right = self.arg.split("=>", 1)
            return left.strip(), right.strip()
        return self.arg, None

    def target_port(self, ctx: ActionContext) -> int:
        port = int(self.option) if self.option else ctx.port
        if not port:
            raise ActionError(f"{self.keyword}: no port given and test case has no port")
        return port

    @abstractmethod
    def run(self, ctx: ActionContext) -> CheckResult: ...


class Sleep(Action, keyword="sleep"):
    def run(self, ctx):
        secs = float(self.arg or 1)
        time.sleep(secs)
        return CheckResult(self.line, True, f"slept {secs}s")


class Send(Action, keyword="send"):
    def run(self, ctx):
        payload, expected = self.split_expect()
        port = self.target_port(ctx)
        reply = self._request(ctx.host, port, payload, ctx.default_timeout)
        ctx.log.info("    send %r to %s:%s -> reply %r", payload, ctx.host, port, reply)
        if expected is None:
            return CheckResult(self.line, True, f"reply: {reply!r}")
        ok, desc = text_matches(reply, expected)
        return CheckResult(self.line, ok, f"reply {reply!r} {desc}")

    @staticmethod
    def _request(host: str, port: int, payload: str, timeout: float) -> str:
        data = payload.replace("\\t", "\t").replace("\\r", "\r").encode()   # allow \t \r escapes from Excel
        with socket.create_connection((host, port), timeout=timeout) as s:
            s.sendall(data + b"\n")
            reply = b""
            deadline = time.monotonic() + timeout
            while b"\n" not in reply and time.monotonic() < deadline:
                try:
                    chunk = s.recv(4096)
                except socket.timeout:
                    break
                if not chunk:
                    break
                reply += chunk
        return reply.decode(errors="replace").strip()


class Connect(Action, keyword="connect"):
    def run(self, ctx):
        port = self.target_port(ctx)
        s = socket.create_connection((ctx.host, port), timeout=ctx.default_timeout)
        ctx.connections.append(s)
        return CheckResult(self.line, True, f"connected to {ctx.host}:{port} "
                                            f"(open connections: {len(ctx.connections)})")


class Disconnect(Action, keyword="disconnect"):
    def run(self, ctx):
        n = len(ctx.connections)
        ctx.close_connections()
        return CheckResult(self.line, True, f"closed {n} connection(s)")


class WaitLog(Action, keyword="wait_log"):
    def run(self, ctx):
        timeout = float(self.option) if self.option else ctx.default_timeout
        deadline = time.monotonic() + timeout
        while True:
            ok, desc = text_matches(ctx.read_log(), self.arg)
            if ok or time.monotonic() >= deadline:
                return CheckResult(self.line, ok, f"console {desc} (within {timeout}s)")
            time.sleep(0.1)


class CheckPort(Action, keyword="check_port"):
    def run(self, ctx):
        ok, detail = port_checker.check_port_state(ctx.pid, self.target_port(ctx),
                                                   self.arg or "LISTEN", ctx.default_timeout)
        return CheckResult(self.line, ok, detail)


class CheckFile(Action, keyword="check_file"):
    def run(self, ctx):
        rel, expected = self.split_expect()
        path = ctx.output_dir / rel
        if not path.is_file():
            return CheckResult(self.line, False, f"file not found: {path}")
        if expected is None:
            return CheckResult(self.line, True, f"file exists: {path.name}")
        ok, desc = text_matches(path.read_text(errors="replace"), expected)
        return CheckResult(self.line, ok, f"{path.name} {desc}")


class Cmd(Action, keyword="cmd"):
    def run(self, ctx):
        command, expected = self.split_expect()
        timeout = float(self.option) if self.option else 30
        r = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=timeout,
                           cwd=ctx.output_dir)
        out = r.stdout + r.stderr
        ctx.log.info("    cmd %r -> exit %s, output %r", command, r.returncode, out[-500:])
        if r.returncode != 0:
            return CheckResult(self.line, False, f"exit code {r.returncode}: {out.strip()[-300:]}")
        if expected is None:
            return CheckResult(self.line, True, "exit code 0")
        ok, desc = text_matches(out, expected)
        return CheckResult(self.line, ok, f"output {desc}")


class Signal(Action, keyword="signal"):
    def run(self, ctx):
        sig = getattr(signal_mod, self.arg.upper())
        os.kill(ctx.pid, sig)
        return CheckResult(self.line, True, f"sent {self.arg.upper()} to pid {ctx.pid}")


def run_actions(lines: list[str], ctx: ActionContext, phase: str) -> list[CheckResult]:
    """Run actions in order. A failing action is recorded; an exception (e.g.
    connection refused) is recorded as a failed check and the phase continues."""
    results = []
    for i, raw in enumerate(lines, 1):
        line = expand(raw, ctx.variables)
        ctx.log.info("  [%s #%d] %s", phase, i, line)
        try:
            res = Action.parse(line).run(ctx)
        except Exception as e:                     # noqa: BLE001 - report, don't crash the run
            res = CheckResult(line, False, f"{type(e).__name__}: {e}")
        res.name = f"{phase} #{i}: {res.name}"
        ctx.log.info("    -> %s %s", "OK" if res.passed else "FAILED", res.detail)
        results.append(res)
    return results
