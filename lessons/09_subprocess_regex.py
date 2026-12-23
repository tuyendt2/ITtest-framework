#!/usr/bin/env python3
"""
LESSON 09 - Running programs (subprocess) and regular expressions
=================================================================
Run:  python3 lessons/09_subprocess_regex.py

This is the heart of "automate things" and of testing a C/C++ executable.

subprocess cheat sheet:
  subprocess.run([...])         run, wait, get CompletedProcess (like system() but safe)
  subprocess.Popen([...])       start and keep control (async: poll, wait, kill, pipes)
  Pass a LIST of args (no shell) -> no quoting problems, no shell injection.
  shell=True only when you really need pipes/globs, and never with untrusted input.
"""
import re
import shlex
import signal
import subprocess
import sys
import threading
import time

# ---------------------------------------------------------------------------
# 1. subprocess.run - the 90% case
# ---------------------------------------------------------------------------
r = subprocess.run(["ls", "-l", "/"], capture_output=True, text=True)
print("exit code:", r.returncode)
print("first line:", r.stdout.splitlines()[0])

# check=True raises CalledProcessError on non-zero exit (like set -e)
try:
    subprocess.run(["ls", "/does/not/exist"], capture_output=True, text=True, check=True)
except subprocess.CalledProcessError as e:
    print("failed with", e.returncode, "stderr:", e.stderr.strip())

# Timeout
try:
    subprocess.run(["sleep", "5"], timeout=0.2)
except subprocess.TimeoutExpired:
    print("timed out (the child was killed)")

# stdin input, merging stderr into stdout, custom env and cwd
r = subprocess.run(["sort"], input="b\na\nc\n", capture_output=True, text=True)
print("sorted:", r.stdout.split())
r = subprocess.run([sys.executable, "-c", "import os,sys; print(os.environ['MODE']); print('err', file=sys.stderr)"],
                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                   env={"MODE": "test", "PATH": "/usr/bin:/bin"}, cwd="/tmp")
print("merged output:", r.stdout.split())

# Building a command line from a string safely
cmdline = 'my_app --name "hello world" --port 8080'
print("shlex.split:", shlex.split(cmdline))         # respects quotes like a shell
print("shlex.join :", shlex.join(["echo", "a b"]))  # inverse, for logging

# shell=True for pipelines (trusted strings only!)
r = subprocess.run("echo one two three | wc -w", shell=True, capture_output=True, text=True)
print("words:", r.stdout.strip())

# ---------------------------------------------------------------------------
# 2. Popen - long-running processes (servers under test!)
# ---------------------------------------------------------------------------
# Child that prints a line every 50 ms
child_code = "import time,sys\nfor i in range(100):\n print(f'tick {i}', flush=True); time.sleep(0.05)"

# Redirect output straight to a file: simplest & no pipe-buffer deadlock risk
with open("/tmp/lesson09_child.log", "w") as logf:
    proc = subprocess.Popen([sys.executable, "-c", child_code], stdout=logf, stderr=subprocess.STDOUT)
    print("started pid", proc.pid, "poll() =", proc.poll())   # None => still running
    time.sleep(0.3)
    proc.send_signal(signal.SIGTERM)       # same as proc.terminate()
    try:
        proc.wait(timeout=2)
    except subprocess.TimeoutExpired:
        proc.kill()                        # SIGKILL
        proc.wait()
print("exit code:", proc.returncode, "(negative = killed by that signal number)")
print("log tail:", open("/tmp/lesson09_child.log").read().splitlines()[-1])

# Reading output live with a background thread (when you need it in memory)
proc = subprocess.Popen([sys.executable, "-c", child_code], stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, text=True, bufsize=1)
lines: list[str] = []

def reader():
    for line in proc.stdout:              # blocks until a line arrives / EOF
        lines.append(line.rstrip())

t = threading.Thread(target=reader, daemon=True)
t.start()
time.sleep(0.2)
proc.terminate(); proc.wait(); t.join(timeout=1)
print("captured live:", lines[:3])
# NOTE: never use proc.stdout.read() + wait() with big outputs without a reader
# thread or communicate(): the pipe buffer fills up and both sides deadlock.

# communicate(): send input, read all output, wait - deadlock-free
proc = subprocess.Popen(["cat"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
out, _ = proc.communicate("via communicate\n", timeout=5)
print(out.strip())

# ---------------------------------------------------------------------------
# 3. Regular expressions (module re) - parsing logs and outputs
# ---------------------------------------------------------------------------
log = """2026-12-20 10:00:01 INFO  Server listening on port 8080
2026-12-20 10:00:02 WARN  slow client 10.0.0.5:51234
2026-12-20 10:00:03 ERROR code=42 msg="disk full"
2026-12-20 10:00:04 INFO  status=RUNNING clients=3"""

# search: find first match anywhere; match: only at start; fullmatch: whole string
m = re.search(r"listening on port (\d+)", log)     # always use raw strings r"..."
if m:
    print("port:", int(m.group(1)), "| whole match:", m.group(0), "| span:", m.span())

# Named groups
m = re.search(r"code=(?P<code>\d+) msg=\"(?P<msg>[^\"]*)\"", log)
print(m.group("code"), m["msg"], m.groupdict())

# findall / finditer
print("levels:", re.findall(r"^\S+ \S+ (\w+)", log, flags=re.MULTILINE))
for m in re.finditer(r"(\w+)=(\w+)", log):
    print("  kv:", m.group(1), "->", m.group(2))

# Compile once, use many times (faster in loops) + verbose mode with comments
LINE_RE = re.compile(r"""
    ^(?P<date>\d{4}-\d{2}-\d{2})\s+
     (?P<time>[\d:]+)\s+
     (?P<level>[A-Z]+)\s+
     (?P<text>.*)$
""", re.VERBOSE | re.MULTILINE)
parsed = [m.groupdict() for m in LINE_RE.finditer(log)]
print("parsed record:", parsed[2])

# sub: search & replace (with a function too)
print(re.sub(r"\d+\.\d+\.\d+\.\d+", "<ip>", "from 10.0.0.5 and 192.168.1.1"))
print(re.sub(r"\d+", lambda m: str(int(m.group()) * 2), "a1 b20"))
print(re.split(r"[,;\s]+", "a, b;c  d"))

if __name__ == "__main__":
    print("\nLesson 09 done.")
