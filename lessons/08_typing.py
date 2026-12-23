#!/usr/bin/env python3
"""
LESSON 08 - Type hints (static typing on top of a dynamic language)
===================================================================
Run:  python3 lessons/08_typing.py
Check types statically:  pip install mypy && mypy lessons/08_typing.py

C++ notes:
  * Hints are ignored by the interpreter at runtime, but checked by mypy/pyright
    and used by IDEs for completion. For a test framework that others use,
    hints are strongly recommended - they are your "header file".
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Generic, Iterable, Iterator, Literal, Optional, Protocol, TypeVar, TypedDict

# Basic annotations
port: int = 8080
hosts: list[str] = ["a", "b"]
env: dict[str, str] = {}
pair: tuple[str, int] = ("h", 1)
anything: Any = object()

# Optional / unions: "X | None" means may be None (like std::optional<X>)
def find_port(name: str, table: dict[str, int]) -> int | None:
    return table.get(name)

maybe: Optional[int] = find_port("x", {"x": 1})   # Optional[int] == int | None

# Callables (like std::function<bool(const std::string&)>)
Predicate = Callable[[str], bool]          # type alias

def count_matching(lines: Iterable[str], pred: Predicate) -> int:
    return sum(1 for l in lines if pred(l))

print(count_matching(["ERROR x", "INFO y"], lambda l: l.startswith("ERROR")))

# Literal: restrict to specific values
PortState = Literal["LISTEN", "ESTABLISHED", "NONE"]

def expect_state(state: PortState) -> str:
    return f"expecting {state}"

print(expect_state("LISTEN"))   # expect_state("foo") -> flagged by mypy

# TypedDict: typed shape for dicts (e.g. JSON results)
class CheckResult(TypedDict):
    name: str
    passed: bool
    detail: str

cr: CheckResult = {"name": "log", "passed": True, "detail": ""}

# Generics (templates)
T = TypeVar("T")

def first(items: list[T], default: T) -> T:
    return items[0] if items else default

class Stack(Generic[T]):            # like template<class T> class Stack
    def __init__(self) -> None:
        self._items: list[T] = []
    def push(self, item: T) -> None:
        self._items.append(item)
    def pop(self) -> T:
        return self._items.pop()
    def __iter__(self) -> Iterator[T]:
        return iter(self._items)

s: Stack[int] = Stack()
s.push(1)
print(first([3, 4], 0), s.pop())

# Python 3.12 has new compact generic syntax:
#   def first[T](items: list[T], default: T) -> T: ...
#   class Stack[T]: ...

# Protocol: structural typing ("C++20 concepts" / duck typing made checkable)
class Runnable(Protocol):
    def run(self, log: str) -> bool: ...

@dataclass
class Contains:
    text: str
    def run(self, log: str) -> bool:
        return self.text in log

def run_all(checks: list[Runnable], log: str) -> list[bool]:
    return [c.run(log) for c in checks]   # Contains never inherits Runnable, yet type-checks

print(run_all([Contains("ok")], "all ok"))

# Runtime type checks when you need them
def to_port(value: object) -> int:
    if isinstance(value, int):
        return value
    if isinstance(value, (str, float)):
        return int(value)
    raise TypeError(f"cannot convert {type(value).__name__}")

print(to_port("80"), to_port(8.0))

if __name__ == "__main__":
    print("\nLesson 08 done.")
