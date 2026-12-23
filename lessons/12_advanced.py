#!/usr/bin/env python3
"""
LESSON 12 - Advanced Python
===========================
Run:  python3 lessons/12_advanced.py

Topics: the data model & descriptors, __init_subclass__ plugin registries,
metaclasses (briefly), functools/operator, weakref, Excel with openpyxl,
packaging a project, and performance tips.
"""
import functools
import operator
import sys
import weakref
from dataclasses import dataclass
from pathlib import Path
import tempfile

# ---------------------------------------------------------------------------
# 1. Descriptors - the machinery behind @property, methods, classmethod
#    An object with __get__/__set__ placed as a CLASS attribute controls access.
# ---------------------------------------------------------------------------
class PortField:
    def __set_name__(self, owner, name):       # called when the class is created
        self.private = "_" + name

    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        return getattr(obj, self.private)

    def __set__(self, obj, value):
        value = int(value)
        if not 0 < value < 65536:
            raise ValueError(f"invalid port {value}")
        setattr(obj, self.private, value)

class ServiceConfig:
    port = PortField()                         # reusable validated attribute
    admin_port = PortField()
    def __init__(self, port, admin_port):
        self.port, self.admin_port = port, admin_port

cfg = ServiceConfig("8080", 9000)
print("descriptor:", cfg.port, type(cfg.port).__name__)
try:
    cfg.admin_port = 70000
except ValueError as e:
    print("rejected:", e)

# ---------------------------------------------------------------------------
# 2. Plugin registry with __init_subclass__ (used in our framework for event types)
# ---------------------------------------------------------------------------
class Action:
    registry: dict[str, type["Action"]] = {}

    def __init_subclass__(cls, keyword: str, **kw):   # runs for every subclass definition
        super().__init_subclass__(**kw)
        Action.registry[keyword] = cls

    def __init__(self, arg: str):
        self.arg = arg

    @classmethod
    def parse(cls, line: str) -> "Action":
        keyword, _, arg = line.partition(":")
        return cls.registry[keyword.strip()](arg.strip())

class Sleep(Action, keyword="sleep"):
    def run(self): return f"sleeping {float(self.arg)}s"

class Send(Action, keyword="send"):
    def run(self): return f"sending {self.arg!r}"

for line in ["sleep: 0.5", "send: STATUS"]:
    print("plugin:", Action.parse(line).run())

# ---------------------------------------------------------------------------
# 3. Metaclasses - the class of a class (type). Rarely needed; registries and
#    __init_subclass__ cover most use-cases. Shown for completeness.
# ---------------------------------------------------------------------------
class Singleton(type):
    _instances: dict = {}
    def __call__(cls, *a, **kw):              # intercept "ClassName(...)"
        if cls not in cls._instances:
            cls._instances[cls] = super().__call__(*a, **kw)
        return cls._instances[cls]

class Settings(metaclass=Singleton):
    def __init__(self): self.values = {}

print("singleton:", Settings() is Settings())
# Classes can even be created dynamically:
Dyn = type("Dyn", (object,), {"hello": lambda self: "hi from Dyn"})
print(Dyn().hello())

# ---------------------------------------------------------------------------
# 4. functools & operator goodies
# ---------------------------------------------------------------------------
@functools.total_ordering                     # define == and < ; get <=, >, >= for free
@dataclass
class Version:
    major: int
    minor: int
    def __lt__(self, o): return (self.major, self.minor) < (o.major, o.minor)

print(Version(1, 2) >= Version(1, 1), max([Version(1, 0), Version(2, 0)]))
print(functools.reduce(operator.mul, [1, 2, 3, 4]))            # std::accumulate
rows = [{"id": "b", "t": 2}, {"id": "a", "t": 1}]
print(sorted(rows, key=operator.itemgetter("t")))

@functools.singledispatch                     # overload on the type of the first arg
def render(value): return str(value)
@render.register
def _(value: bool): return "PASS" if value else "FAIL"
@render.register
def _(value: list): return ", ".join(render(v) for v in value)
print(render([True, False, 3]))

class Lazy:
    @functools.cached_property                # computed once, then stored
    def expensive(self):
        print("  (computing...)")
        return 42
lz = Lazy(); print(lz.expensive, lz.expensive)

# ---------------------------------------------------------------------------
# 5. Memory: references, weakref, sys.getrefcount
# ---------------------------------------------------------------------------
class Node: pass
n = Node()
w = weakref.ref(n)                            # like std::weak_ptr
print("alive:", w() is n, "refcount:", sys.getrefcount(n))
del n
print("after del:", w())                      # None - object was freed

# ---------------------------------------------------------------------------
# 6. Excel with openpyxl (pip install openpyxl) - used by test_manager.py
# ---------------------------------------------------------------------------
try:
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import Font, PatternFill

    path = Path(tempfile.mkdtemp()) / "demo.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Results"
    ws.append(["test_id", "result", "folder"])                # header row
    ws.append(["TC_001", "PASS", "execute_folder/TC_001"])
    ws.append(["TC_002", "FAIL", "execute_folder/TC_002"])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    ws["B3"].fill = PatternFill("solid", fgColor="FFC7CE")    # red-ish
    ws["C2"].hyperlink = "execute_folder/TC_001"              # relative link
    ws["C2"].style = "Hyperlink"
    ws.column_dimensions["C"].width = 30
    wb.save(path)

    wb2 = load_workbook(path)
    for row in wb2["Results"].iter_rows(min_row=2, values_only=True):
        print("excel row:", row)
except ImportError:
    print("openpyxl not installed - skipping Excel demo")

# ---------------------------------------------------------------------------
# 7. Packaging & project layout (reference)
# ---------------------------------------------------------------------------
"""
my_project/
  pyproject.toml          <- metadata, dependencies, entry points (replaces setup.py)
  src/my_tool/__init__.py
  src/my_tool/cli.py
  tests/test_cli.py

Minimal pyproject.toml:
  [project]
  name = "my-tool"
  version = "0.1.0"
  dependencies = ["openpyxl>=3.1"]
  [project.scripts]
  my-tool = "my_tool.cli:main"     # creates a 'my-tool' command on pip install

Install for development:  pip install -e .
"""

# ---------------------------------------------------------------------------
# 8. Performance tips
# ---------------------------------------------------------------------------
#  * Measure first:  python -m cProfile -s cumtime script.py   |  python -m timeit "..."
#  * Use built-ins (sum, sorted, set lookups, str.join) - they run in C.
#  * Avoid string += in loops; collect into a list and ''.join().
#  * Use sets/dicts for membership tests (O(1)) instead of lists (O(n)).
#  * Heavy numeric work: numpy. Hot loops: C/C++ extension via pybind11 / ctypes.
import timeit
print("join vs += :",
      round(timeit.timeit("''.join(str(i) for i in range(1000))", number=500), 3), "s vs",
      round(timeit.timeit("s=''\nfor i in range(1000): s += str(i)", number=500), 3), "s")

# ctypes: call a C library directly (handy for C/C++ developers)
import ctypes, ctypes.util
libc = ctypes.CDLL(ctypes.util.find_library("c"))
print("libc strlen:", libc.strlen(b"hello"))

if __name__ == "__main__":
    print("\nLesson 12 done.")
