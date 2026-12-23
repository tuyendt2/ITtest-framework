"""
common.py - small shared helpers used by the executor, the actions and the manager.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from enum import Enum


class Verdict(str, Enum):
    """str + Enum: members compare equal to their string value and JSON-serialise nicely."""
    PASS = "PASS"
    FAIL = "FAIL"
    ERROR = "ERROR"        # the framework could not run the test (bad config, exe missing...)
    SKIPPED = "SKIPPED"


@dataclass
class CheckResult:
    name: str              # e.g. "console contains 'Server listening'"
    passed: bool
    detail: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class TestResult:
    test_id: str
    verdict: Verdict
    duration_s: float = 0.0
    exit_code: int | None = None
    checks: list[CheckResult] = field(default_factory=list)
    error: str = ""
    test_dir: str = ""
    command: str = ""

    @property
    def failed_checks(self) -> list[CheckResult]:
        return [c for c in self.checks if not c.passed]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["verdict"] = self.verdict.value
        return d


_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def expand(text: str, variables: dict[str, object]) -> str:
    """Replace {name} with variables[name]; unknown {...} are left untouched
    (so regexes like \\d{3} keep working - str.format would choke on them)."""
    return _PLACEHOLDER.sub(lambda m: str(variables.get(m.group(1), m.group(0))), text)


def text_matches(haystack: str, expected: str) -> tuple[bool, str]:
    """Expectation mini-syntax used everywhere in the Excel sheet:

        text        -> haystack must contain text
        re:pattern  -> regex search must succeed
        !text       -> haystack must NOT contain text   (also !re:pattern)
    """
    negate = expected.startswith("!")
    if negate:
        expected = expected[1:]
    if expected.startswith("re:"):
        found = re.search(expected[3:], haystack, re.MULTILINE) is not None
        desc = f"regex /{expected[3:]}/"
    else:
        found = expected in haystack
        desc = f"'{expected}'"
    ok = found != negate
    return ok, ("must not contain " if negate else "contains ") + desc


def split_lines(cell: object) -> list[str]:
    """Excel cell -> list of non-empty, non-comment lines (Alt+Enter separates lines,
    ';;' can also be used as a separator on one line)."""
    if cell is None:
        return []
    out = []
    for raw in str(cell).replace(";;", "\n").splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            out.append(line)
    return out
