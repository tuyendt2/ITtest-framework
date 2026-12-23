#!/usr/bin/env python3
"""
LESSON 05 - Exceptions and context managers (Python's RAII)
===========================================================
Run:  python3 lessons/05_errors_and_context_managers.py

C++ notes:
  * Exceptions are the NORMAL error mechanism in Python (no error codes).
    "Easier to ask forgiveness than permission" (EAFP) is the Python style.
  * No destructors you can rely on for timing. Use 'with' blocks instead:
    __enter__ ~ constructor acquiring a resource, __exit__ ~ destructor.
"""
import contextlib
import os
import tempfile
import time

# ---------------------------------------------------------------------------
# 1. try / except / else / finally
# ---------------------------------------------------------------------------
def parse_port(text: str) -> int:
    try:
        port = int(text)                 # may raise ValueError
    except ValueError as e:              # catch specific types (like catch(const T&))
        print(f"  cannot parse {text!r}: {e}")
        return -1
    except (TypeError, OverflowError):   # several types in one clause
        return -2
    else:                                # runs only if NO exception happened
        print(f"  parsed {port}")
        return port
    finally:                             # ALWAYS runs (cleanup)
        print("  parse_port finished")

parse_port("8080")
parse_port("abc")

# EAFP vs LBYL (look before you leap)
config = {"port": 1}
try:
    timeout = config["timeout"]
except KeyError:
    timeout = 5

# ---------------------------------------------------------------------------
# 2. Raising and custom exceptions
# ---------------------------------------------------------------------------
class TestFrameworkError(Exception):          # base for your library's errors
    pass

class ProcessStartError(TestFrameworkError):
    def __init__(self, exe: str, reason: str):
        super().__init__(f"failed to start {exe}: {reason}")
        self.exe = exe
        self.reason = reason

def start(exe):
    if not os.path.exists(exe):
        raise ProcessStartError(exe, "not found")

try:
    start("/no/such/binary")
except TestFrameworkError as e:               # catching the base catches subclasses
    print("caught:", e, "| exe =", e.exe)

# Exception chaining: keep the original cause
def load_config(path):
    try:
        with open(path) as f:
            return f.read()
    except FileNotFoundError as e:
        raise TestFrameworkError(f"config missing: {path}") from e

try:
    load_config("/nope.ini")
except TestFrameworkError as e:
    print("caught:", e, "| cause:", repr(e.__cause__))

# Re-raise the current exception with bare 'raise'
try:
    try:
        1 / 0
    except ZeroDivisionError:
        print("logging and re-raising")
        raise
except ZeroDivisionError:
    print("outer caught it")

# Common built-in exceptions: ValueError, TypeError, KeyError, IndexError,
# FileNotFoundError, PermissionError, TimeoutError, ConnectionRefusedError,
# OSError (base of IO errors), RuntimeError, NotImplementedError, AssertionError

# assert - for internal invariants (disabled with python -O)
assert 1 + 1 == 2, "math is broken"

# ---------------------------------------------------------------------------
# 3. Context managers - the 'with' statement
# ---------------------------------------------------------------------------
# Files: closed automatically when the block ends, even on exceptions
tmp_dir = tempfile.mkdtemp()
path = os.path.join(tmp_dir, "demo.txt")
with open(path, "w") as f:
    f.write("hello\n")
print("file closed?", f.closed)

# Writing your own as a class (explicit __enter__/__exit__)
class Timer:
    def __init__(self, label):
        self.label = label

    def __enter__(self):                      # value returned is bound by 'as'
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc, tb):    # called on normal exit AND on exception
        self.elapsed = time.perf_counter() - self.t0
        print(f"[{self.label}] {self.elapsed * 1000:.2f} ms (exception: {exc_type})")
        return False                          # False = don't swallow the exception

with Timer("sleep") as t:
    time.sleep(0.01)

# Writing one as a generator (much shorter) - code before yield = enter, after = exit
@contextlib.contextmanager
def working_directory(path):
    old = os.getcwd()
    os.chdir(path)
    try:
        yield path
    finally:
        os.chdir(old)                         # guaranteed restore

with working_directory(tmp_dir):
    print("inside:", os.getcwd())
print("back to:", os.getcwd())

# Multiple managers in one 'with'
with open(path) as src, open(path + ".copy", "w") as dst:
    dst.write(src.read())

# Useful helpers from contextlib
with contextlib.suppress(FileNotFoundError):  # ignore a specific error
    os.remove("/definitely/not/here")

# ExitStack: manage a dynamic number of resources (like a vector<unique_ptr>)
with contextlib.ExitStack() as stack:
    files = [stack.enter_context(open(os.path.join(tmp_dir, f"f{i}.txt"), "w")) for i in range(3)]
    for i, fh in enumerate(files):
        fh.write(str(i))
    stack.callback(lambda: print("ExitStack cleanup callback ran"))
# all three files closed here

# A realistic one: a process that is always killed at the end (used in the framework)
@contextlib.contextmanager
def managed_process(cmd):
    import subprocess
    proc = subprocess.Popen(cmd)
    try:
        yield proc
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()

with managed_process(["sleep", "10"]) as p:
    print("started pid", p.pid)
print("process exit code:", p.returncode)   # killed by SIGTERM -> -15

if __name__ == "__main__":
    print("\nLesson 05 done.")
