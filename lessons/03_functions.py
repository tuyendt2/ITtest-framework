#!/usr/bin/env python3
"""
LESSON 03 - Functions, closures, decorators
===========================================
Run:  python3 lessons/03_functions.py

C++ notes:
  * No overloading by signature. Use default args / *args / **kwargs instead.
  * Arguments are passed "by object reference": the function gets a reference
    to the same object. Rebinding the parameter doesn't affect the caller, but
    MUTATING a mutable object (list, dict) does.
  * Functions are first-class objects: store them in variables, dicts, pass them.
"""
import functools
import time

# ---------------------------------------------------------------------------
# 1. Defining functions, defaults, keyword args, type hints
# ---------------------------------------------------------------------------
def connect(host: str, port: int = 8080, timeout: float = 5.0) -> str:
    """Docstring: describes the function. Shown by help(connect)."""
    return f"connect to {host}:{port} (timeout={timeout})"

print(connect("localhost"))
print(connect("localhost", 9000))
print(connect("localhost", timeout=1.0))        # keyword argument - skip middle ones
print(connect(port=1, host="h"))                # any order with keywords
# Type hints are NOT enforced at runtime; they document & help tools (mypy, IDEs).

# Return multiple values = return a tuple
def min_max(values):
    return min(values), max(values)

lo, hi = min_max([3, 1, 4])
print(lo, hi)

# ---------------------------------------------------------------------------
# 2. *args and **kwargs (variadic)
# ---------------------------------------------------------------------------
def log(level, *messages, **fields):
    # messages is a tuple of extra positional args
    # fields is a dict of extra keyword args
    extra = " ".join(f"{k}={v}" for k, v in fields.items())
    print(f"[{level}]", *messages, extra)

log("INFO", "server", "started", port=8080, pid=1234)

# Unpack a list/dict INTO a call
args = ["WARN", "disk", "low"]
kw = {"free_mb": 12}
log(*args, **kw)

# Keyword-only args (after *) and positional-only (before /)
def run(cmd, /, *, timeout=10, check=False):
    return f"{cmd} timeout={timeout} check={check}"

print(run("ls", timeout=3))   # run("ls", 3) would be an error: timeout is keyword-only

# ---------------------------------------------------------------------------
# 3. THE mutable default argument trap
# ---------------------------------------------------------------------------
def bad_append(item, bucket=[]):     # the [] is created ONCE at definition time!
    bucket.append(item)
    return bucket

print(bad_append(1), bad_append(2))  # [1, 2] [1, 2]  - shared state, surprise

def good_append(item, bucket=None):  # idiom: use None and create inside
    if bucket is None:
        bucket = []
    bucket.append(item)
    return bucket

print(good_append(1), good_append(2))

# ---------------------------------------------------------------------------
# 4. Scope: LEGB (Local, Enclosing, Global, Built-in)
# ---------------------------------------------------------------------------
counter = 0

def increment():
    global counter         # needed to REBIND a module-level name
    counter += 1

increment(); increment()
print("counter =", counter)

# ---------------------------------------------------------------------------
# 5. Lambdas and functions as values
# ---------------------------------------------------------------------------
square = lambda n: n * n            # single-expression anonymous function
print(square(5))

records = [("tc2", 3.1), ("tc1", 0.5), ("tc3", 1.2)]
print(sorted(records, key=lambda r: r[1]))   # sort by duration

# Dispatch table: dict of functions (replaces switch / function pointer tables)
def do_start(): return "starting"
def do_stop():  return "stopping"
handlers = {"start": do_start, "stop": do_stop}
print(handlers["start"]())

# ---------------------------------------------------------------------------
# 6. Closures - inner functions capture variables of the enclosing scope
#    (like a C++ lambda capturing by reference)
# ---------------------------------------------------------------------------
def make_counter(start=0):
    count = start
    def inc(step=1):
        nonlocal count     # rebind the enclosing variable
        count += step
        return count
    return inc

c = make_counter(10)
print(c(), c(), c(5))      # 11 12 17

# Late-binding gotcha: closures capture variables, not values
funcs = [lambda: i for i in range(3)]
print([f() for f in funcs])           # [2, 2, 2]
funcs = [lambda i=i: i for i in range(3)]   # bind current value via default arg
print([f() for f in funcs])           # [0, 1, 2]

# functools.partial: pre-fill some arguments (like std::bind)
local_connect = functools.partial(connect, "127.0.0.1", timeout=0.5)
print(local_connect(7000))

# ---------------------------------------------------------------------------
# 7. Decorators - a function that wraps another function.
#    @deco above a def means: func = deco(func)
# ---------------------------------------------------------------------------
def timed(func):
    @functools.wraps(func)            # keep the original name/docstring
    def wrapper(*args, **kwargs):
        t0 = time.perf_counter()
        try:
            return func(*args, **kwargs)
        finally:
            print(f"{func.__name__} took {(time.perf_counter() - t0) * 1000:.2f} ms")
    return wrapper

@timed
def slow_add(a, b):
    time.sleep(0.01)
    return a + b

print(slow_add(1, 2))

# Decorator with arguments = a function returning a decorator
def retry(times=3, delay=0.0, exceptions=(Exception,)):
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(1, times + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    print(f"  attempt {attempt} failed: {e}")
                    if attempt == times:
                        raise
                    time.sleep(delay)
        return wrapper
    return decorator

calls = {"n": 0}

@retry(times=3, exceptions=(ConnectionError,))
def flaky_connect():
    calls["n"] += 1
    if calls["n"] < 3:
        raise ConnectionError("refused")
    return "connected"

print(flaky_connect())

# Built-in caching decorator (memoization)
@functools.lru_cache(maxsize=None)
def fib(n):
    return n if n < 2 else fib(n - 1) + fib(n - 2)

print("fib(80) =", fib(80))

if __name__ == "__main__":
    print("\nLesson 03 done.")
