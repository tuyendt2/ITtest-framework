#!/usr/bin/env python3
"""
LESSON 07 - Iterators, generators, itertools
============================================
Run:  python3 lessons/07_iterators_generators.py

C++ notes:
  * The "iterator protocol": iter(obj) returns an iterator, next(it) returns the
    next item or raises StopIteration. 'for' uses this under the hood.
  * Generators are functions with 'yield': they produce values lazily and keep
    their state between calls (a coroutine-like std::generator from C++23).
"""
import itertools
import time
from pathlib import Path
import tempfile

# ---------------------------------------------------------------------------
# 1. The protocol by hand
# ---------------------------------------------------------------------------
it = iter([10, 20])
print(next(it), next(it), next(it, "default-when-exhausted"))

class Countdown:                     # an iterable class
    def __init__(self, n): self.n = n
    def __iter__(self):              # returning a generator is the easy way
        k = self.n
        while k > 0:
            yield k
            k -= 1

print(list(Countdown(3)))

# ---------------------------------------------------------------------------
# 2. Generator functions
# ---------------------------------------------------------------------------
def read_lines(path):
    """Lazily yield stripped lines - works on multi-GB logs with O(1) memory."""
    with open(path) as fh:
        for line in fh:
            yield line.rstrip("\n")

def grep(lines, pattern):
    for line in lines:
        if pattern in line:
            yield line

# Build a pipeline: nothing is read until we iterate (like Unix pipes / C++20 ranges)
tmp = Path(tempfile.mkdtemp()) / "x.log"
tmp.write_text("INFO a\nERROR b\nINFO c\nERROR d\n")
errors = grep(read_lines(tmp), "ERROR")
print("pipeline:", list(errors))

# Generators can be infinite
def poll(interval):
    n = 0
    while True:
        yield n
        n += 1
        time.sleep(interval)

for tick in poll(0.001):
    if tick == 3:
        break
print("polled until", tick)

# 'yield from' delegates to another iterable
def all_logs(*paths):
    for p in paths:
        yield from read_lines(p)

print(sum(1 for _ in all_logs(tmp, tmp)), "lines in two files")

# Generator expressions = lazy comprehensions
gen = (n * n for n in range(5))
print(type(gen).__name__, list(gen), list(gen))   # second list is empty: consumed!

# ---------------------------------------------------------------------------
# 3. A practical generator: wait-until helper (used a lot in test frameworks)
# ---------------------------------------------------------------------------
def wait_until(predicate, timeout=2.0, interval=0.05):
    """Return True as soon as predicate() is true, False on timeout."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return predicate()

t0 = time.monotonic()
print("waited:", wait_until(lambda: time.monotonic() - t0 > 0.1))

# ---------------------------------------------------------------------------
# 4. itertools - the STL <algorithm> of iterables
# ---------------------------------------------------------------------------
print(list(itertools.chain([1, 2], (3, 4))))                    # concatenate
print(list(itertools.islice(itertools.count(100, 10), 3)))      # first 3 of infinite counter
print(list(itertools.product(["8080", "9090"], ["-v", "-q"])))  # cartesian product: test matrix!
print(list(itertools.combinations("ABC", 2)))
print(list(itertools.permutations([1, 2, 3], 2))[:3])
print(list(itertools.accumulate([1, 2, 3, 4])))                 # running sums (partial_sum)
print(list(itertools.zip_longest("ab", "xyz", fillvalue="-")))
print(list(itertools.pairwise([1, 4, 9, 16])))                  # adjacent pairs (3.10+)
print(list(itertools.batched(range(7), 3)))                     # chunks (3.12+)

# groupby needs sorted input (groups consecutive equal keys)
results = [("PASS", "tc1"), ("FAIL", "tc2"), ("PASS", "tc3")]
for status, grp in itertools.groupby(sorted(results), key=lambda r: r[0]):
    print(status, [tc for _, tc in grp])

# ---------------------------------------------------------------------------
# 5. Generator send() - two-way communication (advanced, rarely needed)
# ---------------------------------------------------------------------------
def running_average():
    total, count, avg = 0.0, 0, None
    while True:
        value = yield avg
        total += value
        count += 1
        avg = total / count

ra = running_average()
next(ra)                 # prime it
print(ra.send(10), ra.send(20), ra.send(30))

if __name__ == "__main__":
    print("\nLesson 07 done.")
