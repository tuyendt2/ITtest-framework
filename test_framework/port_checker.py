"""
port_checker.py - which TCP states does a process (and its children) have on a port?

Two back-ends:
  * psutil (pip install psutil) - portable (Linux, Windows, macOS)
  * /proc parsing - Linux only, zero dependencies (fallback)

Python features shown: optional imports, dataclasses, sets, generators,
int(x, 16) hex parsing, os.readlink, defensive OSError handling.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass

try:                                   # optional dependency pattern
    import psutil
except ImportError:                    # pragma: no cover
    psutil = None

# Kernel TCP state codes from include/net/tcp_states.h
_TCP_STATES = {
    "01": "ESTABLISHED", "02": "SYN_SENT", "03": "SYN_RECV", "04": "FIN_WAIT1",
    "05": "FIN_WAIT2", "06": "TIME_WAIT", "07": "CLOSE", "08": "CLOSE_WAIT",
    "09": "LAST_ACK", "0A": "LISTEN", "0B": "CLOSING",
}
# psutil uses e.g. "LISTEN", "ESTABLISHED", "CLOSE_WAIT" - same names as above.


@dataclass(frozen=True)
class Conn:
    local_port: int
    remote_port: int
    state: str


def _pids_with_children(pid: int) -> list[int]:
    if psutil is not None:
        try:
            p = psutil.Process(pid)
            return [pid] + [c.pid for c in p.children(recursive=True)]
        except psutil.Error:
            return [pid]
    # /proc fallback: scan every process and follow parent links
    parents: dict[int, int] = {}
    for entry in os.listdir("/proc"):
        if entry.isdigit():
            try:
                with open(f"/proc/{entry}/stat") as fh:
                    # format: pid (comm) state ppid ... ; comm may contain spaces
                    ppid = int(fh.read().rsplit(")", 1)[1].split()[1])
                parents[int(entry)] = ppid
            except (OSError, IndexError, ValueError):
                continue
    result, frontier = [pid], [pid]
    while frontier:
        cur = frontier.pop()
        kids = [c for c, pp in parents.items() if pp == cur]
        result += kids
        frontier += kids
    return result


def _proc_socket_inodes(pid: int) -> set[str]:
    inodes = set()
    try:
        for fd in os.listdir(f"/proc/{pid}/fd"):
            try:
                target = os.readlink(f"/proc/{pid}/fd/{fd}")
            except OSError:
                continue
            if target.startswith("socket:["):
                inodes.add(target[8:-1])
    except OSError:
        pass
    return inodes


def _proc_connections(pids: list[int]) -> list[Conn]:
    inodes = set().union(*(_proc_socket_inodes(p) for p in pids))
    conns = []
    for table in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            with open(table) as fh:
                next(fh)                              # skip header line
                for line in fh:
                    cols = line.split()
                    local, remote, st, inode = cols[1], cols[2], cols[3], cols[9]
                    if inode in inodes:
                        conns.append(Conn(int(local.split(":")[1], 16),
                                          int(remote.split(":")[1], 16),
                                          _TCP_STATES.get(st, st)))
        except OSError:
            continue
    return conns


def connections(pid: int, include_children: bool = True) -> list[Conn]:
    """All TCP connections owned by pid (and its children)."""
    pids = _pids_with_children(pid) if include_children else [pid]
    if psutil is not None:
        out = []
        for p in pids:
            try:
                for c in psutil.Process(p).net_connections(kind="tcp"):
                    out.append(Conn(c.laddr.port if c.laddr else 0,
                                    c.raddr.port if c.raddr else 0, c.status))
            except psutil.Error:
                continue
        return out
    return _proc_connections(pids)


def port_states(pid: int, port: int) -> set[str]:
    """Set of TCP states the process has with LOCAL port == port.
    Empty set means the process has no socket on that port ('CLOSED')."""
    return {c.state for c in connections(pid) if c.local_port == port}


def check_port_state(pid: int, port: int, expected: str, timeout: float = 3.0) -> tuple[bool, str]:
    """Wait up to `timeout` seconds for the expected state.

    expected: LISTEN | ESTABLISHED | CLOSED (or NONE) | any kernel state name
    Returns (passed, detail).
    """
    expected = expected.strip().upper()
    want_closed = expected in ("CLOSED", "NONE", "NOT_LISTEN")
    deadline = time.monotonic() + timeout
    while True:
        states = port_states(pid, port)
        ok = (not states or states == {"TIME_WAIT"}) if want_closed else expected in states
        if ok or time.monotonic() >= deadline:
            seen = ",".join(sorted(states)) or "none"
            return ok, f"port {port}: expected {expected}, seen [{seen}]"
        time.sleep(0.1)


if __name__ == "__main__":             # quick manual test: python port_checker.py <pid> <port>
    import sys
    pid_arg, port_arg = int(sys.argv[1]), int(sys.argv[2])
    print("backend:", "psutil" if psutil else "/proc")
    print(port_states(pid_arg, port_arg))
