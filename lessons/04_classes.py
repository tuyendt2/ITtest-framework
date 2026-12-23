#!/usr/bin/env python3
"""
LESSON 04 - Classes and OOP
===========================
Run:  python3 lessons/04_classes.py

C++ notes:
  * 'self' is the explicit 'this'. It must be the first parameter of methods.
  * Everything is public. Convention: _name = "internal, don't touch",
    __name = name-mangled (rarely needed).
  * All methods are "virtual". No header files, no const methods.
  * Operator overloading is done with "dunder" (double underscore) methods.
  * __init__ is the initializer (constructor). No destructor you can rely on:
    use context managers (lesson 05) for deterministic cleanup (RAII).
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum, auto


# ---------------------------------------------------------------------------
# 1. Basic class
# ---------------------------------------------------------------------------
class Server:
    instances = 0                        # class attribute (like static member)

    def __init__(self, host: str, port: int):
        self.host = host                 # instance attributes are created by assignment
        self.port = port
        self._running = False            # "private" by convention
        Server.instances += 1

    def start(self):
        self._running = True
        return self                      # allow chaining

    @property                            # getter used like an attribute: s.running
    def running(self) -> bool:
        return self._running

    @property
    def address(self) -> str:
        return f"{self.host}:{self.port}"

    @address.setter                      # setter with validation
    def address(self, value: str):
        host, port = value.split(":")
        self.host, self.port = host, int(port)

    @staticmethod                        # no self - just a function in the class namespace
    def is_valid_port(port: int) -> bool:
        return 0 < port < 65536

    @classmethod                         # gets the class as first arg: alternate constructors
    def from_string(cls, text: str) -> "Server":
        host, port = text.split(":")
        return cls(host, int(port))

    # Dunder methods
    def __repr__(self):                  # unambiguous text, used by debugger/print of lists
        return f"Server({self.host!r}, {self.port})"

    def __str__(self):                   # human-friendly text, used by print()
        return f"Server at {self.address}"

    def __eq__(self, other):             # operator==
        if not isinstance(other, Server):
            return NotImplemented
        return (self.host, self.port) == (other.host, other.port)

    def __hash__(self):                  # needed if __eq__ is defined and you want dict keys/sets
        return hash((self.host, self.port))


s = Server("localhost", 8080).start()
print(s, repr(s), s.running, s.address)
s.address = "0.0.0.0:9090"
print(s.address, Server.is_valid_port(70000))
print(Server.from_string("127.0.0.1:80") == Server("127.0.0.1", 80))
print("instances:", Server.instances)

# Introspection
print(hasattr(s, "port"), getattr(s, "port"), isinstance(s, Server))
setattr(s, "tag", "dynamic attribute")   # objects are open by default
print(s.tag, vars(s))


# ---------------------------------------------------------------------------
# 2. Inheritance and abstract base classes (interfaces)
# ---------------------------------------------------------------------------
class Check(ABC):                        # like a pure virtual base class
    def __init__(self, name: str):
        self.name = name

    @abstractmethod
    def run(self, log: str) -> bool:
        ...                              # '...' = placeholder body

    def describe(self):
        return f"{type(self).__name__}({self.name})"


class ContainsCheck(Check):
    def __init__(self, text: str):
        super().__init__(f"contains '{text}'")   # call base initializer
        self.text = text

    def run(self, log: str) -> bool:
        return self.text in log


class NotContainsCheck(ContainsCheck):
    def run(self, log: str) -> bool:
        return not super().run(log)


checks: list[Check] = [ContainsCheck("started"), NotContainsCheck("ERROR")]
log = "INFO started\nINFO ready"
for chk in checks:                       # polymorphism, no 'virtual' keyword needed
    print(chk.describe(), "->", chk.run(log))
# Check("x") would raise TypeError: can't instantiate abstract class

# Duck typing: anything with a .run(log) method works, no common base required.
class LambdaCheck:
    def __init__(self, fn): self.fn = fn
    def run(self, log): return self.fn(log)
    def describe(self): return "LambdaCheck"

print(LambdaCheck(lambda l: len(l) > 5).run(log))


# ---------------------------------------------------------------------------
# 3. dataclasses - structs with auto-generated __init__, __repr__, __eq__
#    Use these for data records (like test-case definitions!)
# ---------------------------------------------------------------------------
@dataclass
class TestCase:
    test_id: str
    port: int
    args: list[str] = field(default_factory=list)   # mutable default -> factory
    timeout: float = 10.0
    enabled: bool = True

    def __post_init__(self):             # validation after generated __init__
        if not 0 < self.port < 65536:
            raise ValueError(f"bad port {self.port}")


tc = TestCase("TC_001", 8080, ["--verbose"])
print(tc)
print(tc == TestCase("TC_001", 8080, ["--verbose"]))

@dataclass(frozen=True)                  # immutable & hashable (like const struct)
class Endpoint:
    host: str
    port: int

ep = Endpoint("localhost", 80)
# ep.port = 81  -> FrozenInstanceError


# ---------------------------------------------------------------------------
# 4. Enums
# ---------------------------------------------------------------------------
class Result(Enum):
    PASS = auto()
    FAIL = auto()
    ERROR = auto()
    SKIPPED = auto()

r = Result.PASS
print(r, r.name, r.value, Result["FAIL"], r is Result.PASS)


# ---------------------------------------------------------------------------
# 5. More operator overloading: container-like and callable objects
# ---------------------------------------------------------------------------
class LogBuffer:
    def __init__(self):
        self._lines: list[str] = []

    def __len__(self):            return len(self._lines)          # len(buf)
    def __getitem__(self, i):     return self._lines[i]            # buf[i], also enables iteration
    def __contains__(self, text): return any(text in l for l in self._lines)  # 'x' in buf
    def __iadd__(self, line):                                       # buf += "line"
        self._lines.append(line)
        return self
    def __call__(self, line):     self._lines.append(line)         # buf("line") - like operator()
    def __bool__(self):           return bool(self._lines)


buf = LogBuffer()
buf += "INFO boot"
buf("INFO listening on 8080")
print(len(buf), buf[1], "listening" in buf, [l for l in buf])


# ---------------------------------------------------------------------------
# 6. __slots__ (memory saving, fixed attributes) - like a real C++ struct layout
# ---------------------------------------------------------------------------
class Sample:
    __slots__ = ("t", "value")
    def __init__(self, t, value):
        self.t, self.value = t, value

smp = Sample(1.0, 42)
# smp.other = 1 -> AttributeError (no per-instance __dict__)

if __name__ == "__main__":
    print("\nLesson 04 done.")
