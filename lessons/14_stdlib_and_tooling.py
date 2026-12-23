#!/usr/bin/env python3
"""
LESSON 14 - Standard library tour + debugging, profiling and tooling
====================================================================
Run:  python3 lessons/14_stdlib_and_tooling.py

Topics:
  1. struct / bytes / memoryview / ctypes.Structure - binary protocols (C++ structs on the wire)
  2. Numbers: math, decimal, fractions, random, statistics
  3. Dates and times: datetime, timedelta, zoneinfo, time.monotonic
  4. Config files: configparser (INI), tomllib (TOML), env vars
  5. HTTP: urllib client against a local http.server (and the 'requests' package)
  6. sqlite3 - a database in one file, e.g. to keep test history
  7. hashlib, hmac, base64, uuid, secrets, pickle
  8. Debugging: breakpoint()/pdb, traceback, faulthandler
  9. Profiling: cProfile + pstats, timeit, tracemalloc
 10. Tooling: ruff, mypy, pytest, pyproject.toml (reference)
Only the standard library is needed.
"""
import base64
import configparser
import cProfile
import ctypes
import faulthandler
import hashlib
import hmac
import io
import json
import math
import os
import pickle
import pstats
import random
import secrets
import socket
import sqlite3
import statistics
import struct
import tempfile
import threading
import time
import timeit
import tomllib
import traceback
import tracemalloc
import urllib.error
import urllib.request
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal, getcontext
from fractions import Fraction
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

TMP = Path(tempfile.mkdtemp(prefix="lesson14_"))


def section(title: str) -> None:
    print(f"\n=== {title} ===")


# ---------------------------------------------------------------------------
section("1. Binary data: struct, bytes, memoryview, ctypes.Structure")
# ---------------------------------------------------------------------------
# struct converts between Python values and C-struct bytes using a format string.
#
# First char = byte order / alignment:
#   @  native order + native alignment (like the C compiler, padding included) - default
#   =  native order, NO padding
#   <  little-endian, no padding      >  or  !  big-endian / network order, no padding
#
# Format chars and the C types they mirror:
#   b/B int8/uint8   h/H int16/uint16   i/I int32/uint32   q/Q int64/uint64
#   f float   d double   ?  bool   s char[] (e.g. 16s)   x  pad byte
#
# Example C++ header sent over the network:
#   #pragma pack(push, 1)
#   struct MsgHeader { uint32_t magic; uint8_t version; uint8_t type;
#                      uint16_t flags; uint32_t length; };   // all big-endian
HEADER = struct.Struct("!IBBHI")          # pre-compiled format, reusable
MAGIC = 0xCAFEBABE
MSG_STATUS_REQ, MSG_STATUS_RESP = 1, 2
print("  header size:", HEADER.size, "bytes")

def encode(msg_type: int, payload: bytes, flags: int = 0) -> bytes:
    return HEADER.pack(MAGIC, 1, msg_type, flags, len(payload)) + payload

def recv_exact(sock: socket.socket, n: int) -> bytes:
    """TCP is a stream: recv() may return fewer bytes, so loop until we have n."""
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("peer closed")
        buf += chunk
    return bytes(buf)

def recv_message(sock: socket.socket) -> tuple[int, bytes]:
    magic, version, msg_type, flags, length = HEADER.unpack(recv_exact(sock, HEADER.size))
    if magic != MAGIC:
        raise ValueError(f"bad magic {magic:#x}")
    return msg_type, recv_exact(sock, length)

# Payload of the status reply:  struct Status { uint8_t state; uint32_t clients; double uptime; char name[16]; }
STATUS = struct.Struct("!BId16s")

# socketpair = two connected sockets in-process; a thread plays the "C++ server"
server_sock, client_sock = socket.socketpair()

def fake_cpp_server():
    msg_type, _ = recv_message(server_sock)
    if msg_type == MSG_STATUS_REQ:
        payload = STATUS.pack(1, 3, 12.5, b"sample")       # bytes are zero-padded to 16
        server_sock.sendall(encode(MSG_STATUS_RESP, payload))

threading.Thread(target=fake_cpp_server).start()
client_sock.sendall(encode(MSG_STATUS_REQ, b""))
msg_type, payload = recv_message(client_sock)
state, clients, uptime, name = STATUS.unpack(payload)
name_text = name.rstrip(b"\0").decode()      # strip the C-string zero padding
print(f"  status reply: type={msg_type} state={state} clients={clients} uptime={uptime} name={name_text}")
server_sock.close(); client_sock.close()

# Native vs packed layout - same as sizeof() with/without #pragma pack
print("  native '@BI' size:", struct.calcsize("@BI"), "| packed '=BI' size:", struct.calcsize("=BI"))

# Arrays of records: iter_unpack ; reading at an offset: unpack_from
samples = struct.pack("<3h", 100, -200, 300)
print("  iter_unpack:", [v for (v,) in struct.iter_unpack("<h", samples)])
print("  unpack_from offset 2:", struct.unpack_from("<h", samples, 2))

# bytes helpers
n = 0x12345678
print("  to_bytes:", n.to_bytes(4, "big").hex(" "), "| from_bytes:",
      hex(int.from_bytes(b"\x78\x56\x34\x12", "little")))
print("  bytes.fromhex:", bytes.fromhex("de ad be ef"), "| hex():", b"\x01\xff".hex())

# bytearray = mutable bytes; memoryview = zero-copy slice (like std::span<uint8_t>)
frame = bytearray(8)
view = memoryview(frame)
view[2:4] = b"\xab\xcd"                   # writes into frame, no copy
print("  bytearray via memoryview:", frame.hex(" "))

# ctypes.Structure mirrors a C struct exactly (handy with ctypes.CDLL, or for files)
class CStatus(ctypes.BigEndianStructure):
    _pack_ = 1
    _fields_ = [("state", ctypes.c_uint8), ("clients", ctypes.c_uint32),
                ("uptime", ctypes.c_double), ("name", ctypes.c_char * 16)]
cs = CStatus.from_buffer_copy(payload)
print("  ctypes.Structure:", cs.state, cs.clients, cs.uptime, cs.name, "| sizeof =", ctypes.sizeof(cs))


# ---------------------------------------------------------------------------
section("2. Numbers: math, decimal, fractions, random, statistics")
# ---------------------------------------------------------------------------
print("  math:", math.sqrt(2), math.floor(-2.5), math.ceil(2.1), math.gcd(12, 18), math.pi)
print("  isclose:", 0.1 + 0.2 == 0.3, math.isclose(0.1 + 0.2, 0.3))   # never == on floats
print("  inf/nan:", math.inf > 1e308, math.isnan(float("nan")))
print("  round() is banker's rounding:", round(2.5), round(3.5), round(2.675, 2))

# Decimal: exact base-10 arithmetic (money, protocol values with fixed decimals)
getcontext().prec = 28
print("  Decimal:", Decimal("0.1") + Decimal("0.2"),
      Decimal("2.675").quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
# Fraction: exact rationals
print("  Fraction:", Fraction(1, 3) + Fraction(1, 6), Fraction("0.75"))
print("  ints:", divmod(17, 5), pow(3, 4, 5), (255).bit_length(), bin(10), int("ff", 16), int("0b101", 0))

# random: seeded => reproducible test data (NOT for security, use secrets for that)
rng = random.Random(42)
print("  random:", rng.randint(1, 6), round(rng.random(), 3), rng.choice(["a", "b", "c"]),
      rng.sample(range(100), 3))
ports = list(range(47000, 47005)); rng.shuffle(ports); print("  shuffled ports:", ports)

latencies = [12.1, 15.3, 11.8, 30.2, 13.0, 12.7]
print(f"  stats: mean={statistics.mean(latencies):.2f} median={statistics.median(latencies)} "
      f"stdev={statistics.stdev(latencies):.2f} p90={statistics.quantiles(latencies, n=10)[-1]:.1f}")


# ---------------------------------------------------------------------------
section("3. Dates and times")
# ---------------------------------------------------------------------------
now_utc = datetime.now(timezone.utc)              # always prefer timezone-aware datetimes
print("  utc now:", now_utc.isoformat(timespec="seconds"))
print("  in Ho Chi Minh:", now_utc.astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%Y-%m-%d %H:%M %Z"))
print("  in Berlin     :", now_utc.astimezone(ZoneInfo("Europe/Berlin")).strftime("%Y-%m-%d %H:%M %Z"))

ts = datetime.strptime("2026-12-20 10:00:03", "%Y-%m-%d %H:%M:%S")   # parse log timestamps
later = ts + timedelta(minutes=90, seconds=5)
print("  parsed:", ts, "| +90m5s:", later.time(), "| diff s:", (later - ts).total_seconds())
print("  fromisoformat:", datetime.fromisoformat("2026-12-20T10:00:00+07:00"))
print("  date math:", date(2026, 12, 31) - date(2026, 12, 20), "| weekday:", date(2026, 12, 25).strftime("%A"))
print("  epoch:", int(time.time()), "->", datetime.fromtimestamp(0, timezone.utc))
# time.time()      wall clock (can jump: NTP, DST)  -> timestamps
# time.monotonic() never goes backwards              -> timeouts, durations
# time.perf_counter() highest resolution             -> benchmarking


# ---------------------------------------------------------------------------
section("4. Config files: INI, TOML, environment")
# ---------------------------------------------------------------------------
ini = TMP / "app.ini"
ini.write_text("""
[server]
host = localhost
port = 8080
debug = yes

[paths]
base = /opt/app
logs = %(base)s/logs
""")
cp = configparser.ConfigParser()
cp.read(ini)
print("  ini:", cp["server"]["host"], cp.getint("server", "port"), cp.getboolean("server", "debug"),
      cp["paths"]["logs"], cp.get("server", "timeout", fallback="30"))

toml_text = b"""
title = "integration tests"
[executor]
timeout = 30
ports = [47101, 47102]
[executor.env]
MODE = "test"
"""
cfg = tomllib.loads(toml_text.decode())          # tomllib.load(fh) needs a file opened in 'rb'
print("  toml:", cfg["executor"]["ports"], cfg["executor"]["env"])
# Writing TOML needs a package (tomli-w); YAML needs PyYAML (yaml.safe_load - never yaml.load).

timeout = int(os.environ.get("TEST_TIMEOUT", "60"))   # env vars override config, a common pattern
print("  env override:", timeout)


# ---------------------------------------------------------------------------
section("5. HTTP: urllib client + a local http.server")
# ---------------------------------------------------------------------------
class ApiHandler(BaseHTTPRequestHandler):
    def _reply(self, code: int, obj: dict) -> None:
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/status":
            self._reply(200, {"state": "RUNNING", "clients": 2})
        else:
            self._reply(404, {"error": "not found"})

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self._reply(201, {"received": data})

    def log_message(self, *args):          # silence the default per-request logging
        pass

httpd = ThreadingHTTPServer(("127.0.0.1", 0), ApiHandler)
base_url = f"http://127.0.0.1:{httpd.server_port}"
threading.Thread(target=httpd.serve_forever, daemon=True).start()

with urllib.request.urlopen(f"{base_url}/status", timeout=5) as resp:
    print("  GET:", resp.status, json.load(resp))

req = urllib.request.Request(f"{base_url}/cmd", data=json.dumps({"cmd": "reload"}).encode(),
                             headers={"Content-Type": "application/json"}, method="POST")
with urllib.request.urlopen(req, timeout=5) as resp:
    print("  POST:", resp.status, json.load(resp))

try:
    urllib.request.urlopen(f"{base_url}/missing", timeout=5)
except urllib.error.HTTPError as e:             # non-2xx raises HTTPError
    print("  HTTPError:", e.code, json.load(e))
httpd.shutdown()
# With the 'requests' package (pip install requests) the same is shorter:
#   r = requests.get(f"{base_url}/status", timeout=5); r.raise_for_status(); r.json()
#   requests.post(url, json={"cmd": "reload"}, timeout=5)
# Quick file server from a shell:  python3 -m http.server 8000


# ---------------------------------------------------------------------------
section("6. sqlite3 - keep test history in a single file")
# ---------------------------------------------------------------------------
db = sqlite3.connect(TMP / "history.db")        # ":memory:" for a throwaway database
db.row_factory = sqlite3.Row                   # rows accessible by column name
db.execute("""CREATE TABLE IF NOT EXISTS results (
                  run TEXT, test_id TEXT, verdict TEXT, duration REAL)""")
rows = [("run1", "TC_001", "PASS", 0.10), ("run1", "TC_002", "FAIL", 0.12),
        ("run2", "TC_001", "PASS", 0.09), ("run2", "TC_002", "PASS", 0.11)]
with db:                                       # transaction: commit on success, rollback on error
    db.executemany("INSERT INTO results VALUES (?, ?, ?, ?)", rows)   # ALWAYS use ? placeholders
for r in db.execute("""SELECT test_id, COUNT(*) AS runs,
                              SUM(verdict = 'PASS') AS passes, AVG(duration) AS avg_s
                       FROM results GROUP BY test_id"""):
    print(f"  {r['test_id']}: {r['passes']}/{r['runs']} passed, avg {r['avg_s']:.3f}s")
flaky = db.execute("SELECT test_id FROM results WHERE verdict = ? AND run = ?", ("FAIL", "run1")).fetchall()
print("  failed in run1:", [r[0] for r in flaky])
db.close()


# ---------------------------------------------------------------------------
section("7. hashlib, hmac, base64, uuid, secrets, pickle")
# ---------------------------------------------------------------------------
blob = TMP / "firmware.bin"
blob.write_bytes(os.urandom(1_000_000))

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):   # read in chunks: works on huge files
            h.update(chunk)
    return h.hexdigest()

print("  sha256:", sha256_file(blob)[:16], "...")
print("  md5 of text:", hashlib.md5(b"hello").hexdigest())        # checksums only, not security
sig = hmac.new(b"secret-key", b"message", hashlib.sha256).hexdigest()
print("  hmac:", sig[:16], "| constant-time compare:", hmac.compare_digest(sig, sig))
enc = base64.b64encode(b"\x00\x01binary\xff")
print("  base64:", enc, base64.b64decode(enc))
print("  uuid4:", uuid.uuid4(), "| token:", secrets.token_hex(8))

# pickle: serialise (almost) any Python object to bytes. Python-only format, and
# NEVER unpickle data from an untrusted source - loading it can run arbitrary code.
state = {"run": "run1", "results": [("TC_001", "PASS")], "when": datetime(2026, 12, 20)}
restored = pickle.loads(pickle.dumps(state))
print("  pickle roundtrip:", restored == state)


# ---------------------------------------------------------------------------
section("8. Debugging")
# ---------------------------------------------------------------------------
# breakpoint() drops into pdb at that line (like setting a breakpoint in gdb):
#     def parse(x):
#         breakpoint()
#         ...
# Or run a whole script under the debugger:  python3 -m pdb script.py
# Post-mortem on a crash:                      python3 -m pdb -c continue script.py
# pdb commands (gdb-like):
#   n(ext)  s(tep)  c(ontinue)  r(eturn)  l(ist)  ll (whole function)  w(here) = backtrace
#   p expr  pp expr  b file:line  b func  cl(ear)  u(p)/d(own) frames  interact  q(uit)
# Disable all breakpoint() calls:  PYTHONBREAKPOINT=0 python3 script.py
# VS Code / PyCharm debuggers work out of the box too.

def faulty(data):
    return data["missing"]

try:
    faulty({})
except KeyError:
    tb = traceback.format_exc()          # full traceback as a string (to log or save in a report)
    print("  traceback last line:", tb.strip().splitlines()[-1])
    frames = traceback.extract_tb(__import__("sys").exc_info()[2])
    print("  failing function:", frames[-1].name, "line", frames[-1].lineno)

print("  call stack depth here:", len(traceback.extract_stack()))
faulthandler.enable()                    # prints Python tracebacks on segfaults (e.g. in ctypes code)
# Dump the stack of all threads after N seconds, for hangs:  faulthandler.dump_traceback_later(30)
# Same from the command line:  python3 -X faulthandler script.py
# logging.exception("msg") inside an except block logs the message plus the traceback.


# ---------------------------------------------------------------------------
section("9. Profiling")
# ---------------------------------------------------------------------------
def slow_parse(n):
    return [line.split("=") for line in (f"key{i}=value{i}" for i in range(n))]

def workload():
    for _ in range(20):
        slow_parse(5000)
        sorted(random.random() for _ in range(5000))

profiler = cProfile.Profile()
profiler.enable()
workload()
profiler.disable()
out = io.StringIO()
pstats.Stats(profiler, stream=out).strip_dirs().sort_stats("cumulative").print_stats(5)
print("  cProfile top entries (sorted by cumulative time):")
table = out.getvalue().split("ncalls", 1)[1]
print("    ncalls " + "\n    ".join(l.strip() for l in table.splitlines() if l.strip()))
# Command line:  python3 -m cProfile -s cumtime script.py
# Flame graphs:  pip install py-spy && py-spy record -o out.svg -- python3 script.py

print("  timeit list-comp vs map:",
      round(timeit.timeit("[str(i) for i in range(1000)]", number=1000), 3), "s vs",
      round(timeit.timeit("list(map(str, range(1000)))", number=1000), 3), "s")

tracemalloc.start()                      # memory profiling: who allocated what
big = [bytes(1000) for _ in range(10_000)]
current, peak = tracemalloc.get_traced_memory()
top = tracemalloc.take_snapshot().statistics("lineno")[0]
print(f"  tracemalloc: current={current / 1e6:.1f} MB peak={peak / 1e6:.1f} MB | top: line {top.traceback[0].lineno}")
tracemalloc.stop()
del big


# ---------------------------------------------------------------------------
section("10. Tooling (reference - install in your venv)")
# ---------------------------------------------------------------------------
print(r"""  pip install ruff mypy pytest

  ruff check .            # linter (replaces flake8/pylint/isort), very fast
  ruff check --fix .      # auto-fix what it can
  ruff format .           # formatter (black-compatible)
  mypy test_framework/    # static type checking using your type hints
  pytest -q               # run tests (lesson 11)
  pytest --cov=.          # coverage report (pip install pytest-cov)

  pyproject.toml - one config file for all of them:
      [tool.ruff]
      line-length = 110
      [tool.ruff.lint]
      select = ["E", "F", "I", "B", "UP"]   # errors, pyflakes, import order, bugbear, pyupgrade
      [tool.mypy]
      python_version = "3.12"
      strict = true
      [tool.pytest.ini_options]
      testpaths = ["tests"]

  pre-commit (pip install pre-commit): runs ruff/mypy automatically on every git commit.
  python3 -X dev script.py : development mode with extra runtime checks and warnings.""")

if __name__ == "__main__":
    print("\nLesson 14 done. Temp files in", TMP)
