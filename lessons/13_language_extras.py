#!/usr/bin/env python3
"""
LESSON 13 - Language extras: the features lessons 01-12 skipped
===============================================================
Run:  python3 lessons/13_language_extras.py

Topics:
  1. Walrus operator :=
  2. match statement in full (class/mapping/OR patterns, guards, 'as')
  3. Multiple inheritance, MRO, cooperative super(), mixins
  4. Operator overloading (arithmetic, comparison, formatting)
  5. __new__, __getattr__ / __setattr__, class decorators
  6. copy vs deepcopy
  7. Exception groups, except*, add_note, warnings
  8. Generator throw/close, async generators, async context managers,
     TaskGroup, cancellation, timeouts
  9. Advanced typing: overload, ParamSpec, Self, Final, NewType, TypeGuard, 'type'
 10. Enum variants: IntEnum, StrEnum, Flag
 11. Packages and imports in practice (relative imports, __all__, importlib)
 12. Introspection: inspect, eval/exec, ast.literal_eval
"""
from __future__ import annotations

import asyncio
import copy
import functools
import importlib
import inspect
import re
import sys
import tempfile
import textwrap
import warnings
from dataclasses import dataclass, field
from enum import Flag, IntEnum, StrEnum, auto
from pathlib import Path
from typing import Callable, Final, NewType, ParamSpec, Self, TypeGuard, TypeVar, overload


def section(title: str) -> None:
    print(f"\n=== {title} ===")


# ---------------------------------------------------------------------------
section("1. Walrus operator :=  (assign inside an expression)")
# ---------------------------------------------------------------------------
# Like C++ 'if (auto m = find(...); m)' - bind a value and test it in one go.
log = "INFO boot\nINFO listening on port 8080\nERROR disk full"

if (m := re.search(r"port (\d+)", log)) is not None:
    print("port found:", m.group(1))

# Read in chunks until an empty chunk (classic C 'while ((n = read(...)) > 0)')
import io
stream = io.BytesIO(b"x" * 10)
while chunk := stream.read(4):
    print("chunk", chunk)

# Inside comprehensions: compute once, filter and keep
lines = log.splitlines()
errors = [m.group(1) for line in lines if (m := re.match(r"ERROR (.*)", line))]
print("errors:", errors)


# ---------------------------------------------------------------------------
section("2. match - full pattern matching")
# ---------------------------------------------------------------------------
@dataclass
class Request:
    cmd: str
    args: list[str] = field(default_factory=list)

@dataclass
class Response:
    code: int
    body: str = ""

def handle(msg: object) -> str:
    match msg:
        # literal patterns, OR-ed together with |
        case "ping" | "PING":
            return "pong"
        # class pattern: isinstance check + attribute capture
        case Request(cmd="STATUS"):
            return "status requested"
        case Request(cmd="SET", args=[key, value]):          # nested sequence pattern
            return f"set {key}={value}"
        # guard: an extra 'if' condition
        case Response(code=code) if 200 <= code < 300:
            return f"success {code}"
        case Response(code=404 | 410 as code):               # 'as' binds the matched value
            return f"gone/not found ({code})"
        # mapping pattern: dict must CONTAIN these keys (extra keys allowed)
        case {"type": "event", "name": str(name), **rest}:   # str(name): type check + capture
            return f"event {name} extra={rest}"
        # sequence with a type constraint on elements
        case [int(a), int(b)]:
            return f"two ints, sum={a + b}"
        case _:
            return f"unhandled: {msg!r}"

tests = ["PING", Request("STATUS"), Request("SET", ["mode", "fast"]), Response(201),
         Response(404), {"type": "event", "name": "startup", "ts": 1}, [1, 2], 3.14]
for t in tests:
    print(f"  {t!r:55} -> {handle(t)}")
# NOTE: a bare name in a case CAPTURES; to compare against a constant use a
# dotted name (e.g. case Color.RED:) or a literal.


# ---------------------------------------------------------------------------
section("3. Multiple inheritance, MRO, cooperative super(), mixins")
# ---------------------------------------------------------------------------
# Python resolves attributes via the MRO (method resolution order, C3 linearisation).
# super() means "next class in the MRO", NOT "my parent" - that is what makes
# diamond hierarchies work without C++'s virtual inheritance.
class Base:
    def __init__(self, **kw):
        print("    Base.__init__")
        super().__init__()          # object.__init__ takes no args

class LoggingMixin(Base):           # mixin: a small class adding one capability
    def __init__(self, **kw):
        print("    LoggingMixin.__init__")
        self.log_prefix = kw.pop("log_prefix", "[log]")
        super().__init__(**kw)      # pass the rest along the chain
    def log(self, msg):
        print(f"    {self.log_prefix} {msg}")

class RetryMixin(Base):
    def __init__(self, **kw):
        print("    RetryMixin.__init__")
        self.retries = kw.pop("retries", 3)
        super().__init__(**kw)

class Client(LoggingMixin, RetryMixin):     # diamond: both mixins derive from Base
    def __init__(self, host, **kw):
        print("    Client.__init__")
        self.host = host
        super().__init__(**kw)

c = Client("localhost", log_prefix="[client]", retries=5)
print("  MRO:", [k.__name__ for k in Client.__mro__])   # Base.__init__ ran only ONCE
c.log(f"host={c.host} retries={c.retries}")
# Rule of thumb: mixins first, the "real" base class last; every __init__
# accepts **kw and forwards it with super().


# ---------------------------------------------------------------------------
section("4. Operator overloading")
# ---------------------------------------------------------------------------
@functools.total_ordering
class Duration:
    """Milliseconds value with arithmetic - like a tiny std::chrono::milliseconds."""
    __slots__ = ("ms",)

    def __init__(self, ms: float):
        self.ms = float(ms)

    # arithmetic: return NotImplemented for unsupported types so Python can try
    # the reflected operator on the other operand
    def __add__(self, other):
        if isinstance(other, Duration):
            return Duration(self.ms + other.ms)
        return NotImplemented
    def __sub__(self, other):
        return Duration(self.ms - other.ms) if isinstance(other, Duration) else NotImplemented
    def __mul__(self, k):                     # Duration * 3
        return Duration(self.ms * k) if isinstance(k, (int, float)) else NotImplemented
    __rmul__ = __mul__                        # 3 * Duration  (reflected operand)
    def __truediv__(self, other):             # Duration / Duration -> ratio, / number -> Duration
        if isinstance(other, Duration):
            return self.ms / other.ms
        return Duration(self.ms / other)
    def __neg__(self):    return Duration(-self.ms)
    def __abs__(self):    return Duration(abs(self.ms))
    def __bool__(self):   return self.ms != 0
    # comparison (total_ordering derives <=, >, >= from == and <)
    def __eq__(self, o):  return isinstance(o, Duration) and self.ms == o.ms
    def __lt__(self, o):  return self.ms < o.ms
    def __hash__(self):   return hash(self.ms)
    # formatting: f"{d:s}" uses __format__ with the spec after the colon
    def __format__(self, spec):
        if spec == "s":
            return f"{self.ms / 1000:.3f}s"
        return f"{self.ms:{spec}}ms" if spec else f"{self.ms:g}ms"
    def __repr__(self):   return f"Duration({self.ms:g})"

a, b = Duration(1500), Duration(250)
print(" ", a + b, a - b, a * 2, 3 * b, a / b, a / 3, -a, abs(-a))
print(" ", a > b, a >= b, sorted([a, b]), sum([a, b], Duration(0)))
print(f"  formatted: {a}  {a:s}  {a:.1f}")
# In-place ops (+=) fall back to __add__ if __iadd__ is missing.
# Other hooks: __matmul__ (@), __pow__, __mod__, __and__/__or__/__xor__ (& | ^),
# __lshift__ (<<), __getitem__/__setitem__ (lesson 04), __call__, __index__, __int__, __float__.


# ---------------------------------------------------------------------------
section("5. __new__, __getattr__/__setattr__, class decorators")
# ---------------------------------------------------------------------------
# __new__ creates the object (runs before __init__). Needed to subclass immutable
# types like int/str/tuple, because their value is fixed at creation.
class Port(int):
    def __new__(cls, value):
        value = int(value)
        if not 0 < value < 65536:
            raise ValueError(f"invalid port {value}")
        return super().__new__(cls, value)
    def __repr__(self):
        return f"Port({int(self)})"

p = Port("8080")
print("  Port:", p, repr(p), p + 1, isinstance(p, int))

# __getattr__ is called only when normal lookup FAILS -> great for proxies / dynamic config
class Config:
    def __init__(self, data: dict):
        object.__setattr__(self, "_data", data)       # bypass our own __setattr__
    def __getattr__(self, name):
        try:
            value = self._data[name]
        except KeyError:
            raise AttributeError(f"no config key {name!r}") from None
        return Config(value) if isinstance(value, dict) else value
    def __setattr__(self, name, value):               # called for EVERY assignment
        raise AttributeError("Config is read-only")

cfg = Config({"server": {"host": "localhost", "port": 8080}, "debug": True})
print("  config:", cfg.server.host, cfg.server.port, cfg.debug)
try:
    cfg.debug = False
except AttributeError as e:
    print(f"  {e}")
# (__getattribute__ intercepts ALL lookups - rarely needed and easy to recurse forever.)

# Class decorator: a function that receives the class and returns it (or a new one)
COMMANDS: dict[str, type] = {}

def command(name: str):
    def register(cls):
        COMMANDS[name] = cls
        cls.command_name = name
        return cls
    return register

@command("status")
class StatusCommand:
    def run(self): return "running"

print("  registry:", COMMANDS, COMMANDS["status"]().run())
# @dataclass, @functools.total_ordering are class decorators too.


# ---------------------------------------------------------------------------
section("6. copy vs deepcopy")
# ---------------------------------------------------------------------------
original = {"name": "tc1", "args": ["--port", "80"], "env": {"MODE": "x"}}
alias = original                       # same object (just another name)
shallow = copy.copy(original)          # new dict, but SAME inner list/dict objects
deep = copy.deepcopy(original)         # recursively copied (like a proper copy-ctor)

original["args"].append("--verbose")
original["name"] = "changed"
print("  alias  :", alias["name"], alias["args"])
print("  shallow:", shallow["name"], shallow["args"], "<- inner list is shared!")
print("  deep   :", deep["name"], deep["args"])
# Customise with __copy__ / __deepcopy__(self, memo) if a class holds sockets, locks...
# dataclasses.replace(obj, field=new) makes a modified copy of a dataclass.


# ---------------------------------------------------------------------------
section("7. Exception groups, except*, add_note, warnings")
# ---------------------------------------------------------------------------
# Several independent failures at once (e.g. parallel tasks) -> ExceptionGroup (3.11+)
def run_all_checks():
    problems = []
    for check in ("port", "log", "file"):
        try:
            if check == "port":
                raise ConnectionError("port 8080 not listening")
            if check == "file":
                raise FileNotFoundError("summary.txt")
        except Exception as e:
            e.add_note(f"while running check '{check}'")   # extra context shown in traceback
            problems.append(e)
    if problems:
        raise ExceptionGroup("checks failed", problems)

try:
    run_all_checks()
except* ConnectionError as eg:              # except* handles the MATCHING part of the group
    print("  network problems:", [str(e) for e in eg.exceptions])
except* OSError as eg:                      # every clause can run (unlike plain except)
    print("  file problems   :", [(str(e), e.__notes__) for e in eg.exceptions])

# warnings: non-fatal messages for users of your code (deprecations etc.)
def old_api():
    warnings.warn("old_api() is deprecated, use new_api()", DeprecationWarning, stacklevel=2)

with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    old_api()
print("  warning caught:", caught[0].category.__name__, caught[0].message)
# Turn warnings into errors while testing:  python -W error script.py


# ---------------------------------------------------------------------------
section("8. Generator control + async extras")
# ---------------------------------------------------------------------------
def monitored():
    try:
        while True:
            try:
                yield "tick"
            except ValueError as e:          # generator.throw() raises INSIDE the generator
                print("    generator got:", e)
    finally:
        print("    generator closed (cleanup ran)")   # generator.close() -> GeneratorExit

g = monitored()
next(g)
print("  throw ->", g.throw(ValueError("bad sample")))
g.close()

# Async generator: 'async def' + 'yield', consumed with 'async for'
async def log_stream(lines, delay=0.01):
    for line in lines:
        await asyncio.sleep(delay)
        yield line

# Async context manager: __aenter__/__aexit__ or @contextlib.asynccontextmanager
import contextlib

@contextlib.asynccontextmanager
async def fake_connection(name):
    print(f"    open {name}")
    try:
        yield name
    finally:
        print(f"    close {name}")

async def worker(name, secs):
    await asyncio.sleep(secs)
    if name == "bad":
        raise RuntimeError(f"{name} failed")
    return name

async def async_demo():
    async with fake_connection("conn1") as conn:
        async for line in log_stream(["a", "b"]):
            print(f"    {conn} read {line}")

    # TaskGroup (3.11+): structured concurrency - if one task fails, the others
    # are cancelled and errors come out as an ExceptionGroup
    try:
        async with asyncio.TaskGroup() as tg:
            t1 = tg.create_task(worker("ok", 0.01))
            tg.create_task(worker("bad", 0.02))
            tg.create_task(worker("slow", 5))       # gets cancelled
    except* RuntimeError as eg:
        print("  TaskGroup error:", eg.exceptions[0], "| first task result:", t1.result())

    # Timeouts and cancellation
    try:
        async with asyncio.timeout(0.05):           # 3.11+, or asyncio.wait_for(coro, 0.05)
            await asyncio.sleep(1)
    except TimeoutError:
        print("  timed out")

    task = asyncio.create_task(asyncio.sleep(10))
    await asyncio.sleep(0)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        print("  task cancelled:", task.cancelled())

    # Run blocking code without blocking the event loop
    import time
    result = await asyncio.to_thread(time.sleep, 0.01)
    print("  to_thread done:", result)

asyncio.run(async_demo())


# ---------------------------------------------------------------------------
section("9. Advanced typing (checked by mypy/pyright, ignored at runtime)")
# ---------------------------------------------------------------------------
# NewType: a distinct type for the checker, zero runtime cost (like a strong typedef)
TestId = NewType("TestId", str)
def load(tid: TestId) -> str: return f"loading {tid}"
print(" ", load(TestId("TC_001")))        # load("TC_001") would be flagged by mypy

MAX_RETRIES: Final = 3                    # constant; reassignment flagged

# @overload: several signatures for one implementation (C++ overloads, for the checker)
@overload
def parse(value: str) -> int: ...
@overload
def parse(value: bytes) -> str: ...
def parse(value):
    return int(value) if isinstance(value, str) else value.decode()
print(" ", parse("42") + 1, parse(b"hi").upper())

# Self: methods returning their own (sub)class - fluent builders
class QueryBuilder:
    def __init__(self): self.parts: list[str] = []
    def where(self, cond: str) -> Self:
        self.parts.append(cond)
        return self
print(" ", QueryBuilder().where("a=1").where("b=2").parts)

# ParamSpec: type a decorator so the wrapped signature is preserved
P = ParamSpec("P")
R = TypeVar("R")
def logged(func: Callable[P, R]) -> Callable[P, R]:
    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        print(f"    calling {func.__name__}{args}")
        return func(*args, **kwargs)
    return wrapper

@logged
def connect(host: str, port: int) -> str: return f"{host}:{port}"
print(" ", connect("h", 1))               # connect("h", "x") flagged: port must be int

# TypeGuard: a function that narrows a type for the checker
def is_str_list(val: list[object]) -> TypeGuard[list[str]]:
    return all(isinstance(x, str) for x in val)

items: list[object] = ["a", "b"]
if is_str_list(items):
    print(" ", ", ".join(items))          # checker knows items is list[str] here

# 3.12 syntax:  type Matrix = list[list[float]]   and   def first[T](xs: list[T]) -> T: ...


# ---------------------------------------------------------------------------
section("10. Enum variants")
# ---------------------------------------------------------------------------
class ExitCode(IntEnum):          # behaves like an int (compare with process return codes)
    OK = 0
    CONFIG_ERROR = 2
    BIND_ERROR = 3

print(" ", ExitCode(3).name, ExitCode.OK == 0, ExitCode.BIND_ERROR + 1)

class Level(StrEnum):             # behaves like a str (3.11+)
    INFO = auto()                 # auto() -> "info"
    ERROR = auto()
print(" ", Level.ERROR, Level.ERROR == "error", f"[{Level.INFO.upper()}]")

class Perm(Flag):                 # bit flags, like enum class with operator|
    READ = auto()
    WRITE = auto()
    EXEC = auto()
rw = Perm.READ | Perm.WRITE
print(" ", rw, Perm.WRITE in rw, Perm.EXEC in rw, list(rw))


# ---------------------------------------------------------------------------
section("11. Packages and imports in practice")
# ---------------------------------------------------------------------------
# Build a small package on disk, then import it.
root = Path(tempfile.mkdtemp())
pkg = root / "mytools"
(pkg / "net").mkdir(parents=True)
(pkg / "__init__.py").write_text(textwrap.dedent("""
    # runs on 'import mytools'; re-export the public API
    from .version import VERSION
    from .net.client import send
    __all__ = ["VERSION", "send"]        # what 'from mytools import *' exports
"""))
(pkg / "version.py").write_text("VERSION = '1.2.0'\n")
(pkg / "net" / "__init__.py").write_text("")
(pkg / "net" / "client.py").write_text(textwrap.dedent("""
    from ..version import VERSION        # relative import: '..' = parent package
    def send(msg):
        return f"[mytools {VERSION}] sent {msg}"
    _private_helper = 1                  # leading underscore: not part of the API
"""))

sys.path.insert(0, str(root))            # normally: install the package, or run from its parent dir
import mytools
from mytools.net import client
print(" ", mytools.VERSION, mytools.send("PING"), client.send.__module__)

# Import by name at runtime (plugin loading)
mod = importlib.import_module("mytools.version")
print("  dynamic import:", mod.VERSION, "| file:", Path(mod.__file__).relative_to(root))
# importlib.reload(mod) re-executes a module (useful in an interactive session)
# 'python -m mytools.net.client' runs a module inside a package with its imports working.
# Relative imports only work inside packages, NOT in a script run as 'python file.py'.


# ---------------------------------------------------------------------------
section("12. Introspection, eval/exec, ast.literal_eval")
# ---------------------------------------------------------------------------
def start_server(host: str, port: int = 8080, *, debug: bool = False) -> None:
    """Start the server."""

sig = inspect.signature(start_server)
for name, param in sig.parameters.items():
    default = None if param.default is inspect.Parameter.empty else param.default
    print(f"  param {name}: kind={param.kind.name} annotation={param.annotation} default={default}")
print("  doc:", inspect.getdoc(start_server), "| defined in line", inspect.getsourcelines(start_server)[1])
print("  members of Duration:", [n for n, _ in inspect.getmembers(Duration, inspect.isfunction)][:5])

# eval/exec run arbitrary code - NEVER on untrusted input (e.g. an Excel cell!)
print("  eval:", eval("2 ** 10"))
namespace: dict = {}
exec("def double(x):\n    return x * 2", namespace)
print("  exec:", namespace["double"](21))

# Safe alternative for parsing Python literals from text:
import ast
print("  literal_eval:", ast.literal_eval("{'ports': [80, 443], 'debug': False}"))
try:
    ast.literal_eval("__import__('os').system('rm -rf /')")
except ValueError:
    print("  literal_eval refused code - safe")

if __name__ == "__main__":
    print("\nLesson 13 done.")
