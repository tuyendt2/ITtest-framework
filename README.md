# Learn Python (for a C++ developer) + an Excel-driven integration test framework

```
learn-python/
├── lessons/                     14 runnable lessons, the guide is inline as comments
└── test_framework/              integration tests for C/C++ executables
    ├── test_manager.py          reads Excel -> runs every case -> Excel report
    ├── test_executor.py         runs ONE test case (library + CLI)
    ├── actions.py               the event language (send/connect/wait_log/cmd ...)
    ├── port_checker.py          LISTEN / ESTABLISHED detection (psutil or /proc)
    ├── excel_io.py              Excel reading + report writing (openpyxl)
    ├── common.py                result types and the expectation syntax
    ├── create_sample_testcases.py   generates testcases/sample_testcases.xlsx
    ├── testcases/sample_testcases.xlsx
    └── sample_app/              sample C++ TCP server used by the sample tests
```

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt    # openpyxl + psutil (psutil is optional, falls back to /proc on Linux)
make -C test_framework/sample_app  # build the sample C++ server
```

## Part 1 - Lessons

Run each one with `python3 lessons/NN_xxx.py` and read it from top to bottom. Each file prints its results, so change something and run it again.

| # | File | Topics | Where the framework uses it |
|---|------|--------|------------------------------|
| 01 | basics | types, ints, strings, f-strings, slicing, control flow, `match`, `is` vs `==` | everywhere |
| 02 | collections | list/tuple/dict/set, comprehensions, `defaultdict`, `Counter`, `deque`, `heapq` | excel_io (dict rows) |
| 03 | functions | defaults, `*args/**kwargs`, the mutable-default trap, closures, decorators, `lru_cache` | actions, manager |
| 04 | classes | `self`, properties, dunder methods, ABCs, `dataclass`, `Enum`, `__slots__` | `TestCaseSpec`, `Verdict`, `Action` |
| 05 | errors & context managers | try/except/else/finally, custom exceptions, `with`, `contextlib`, `ExitStack` | executor ERROR handling |
| 06 | files, modules, CLI | modules/packages/venv, `pathlib`, file I/O, JSON/CSV, `argparse`, `logging`, `shutil` | manager/executor CLI, logs |
| 07 | iterators & generators | `yield`, lazy pipelines, `wait_until`, `itertools` | wait-for-startup loops |
| 08 | typing | hints, `Optional`, `Callable`, `Literal`, `TypedDict`, generics, `Protocol` | all modules |
| 09 | subprocess & regex | `run`, `Popen`, timeouts, signals, avoiding pipe deadlocks, `shlex`, `re` | executor launch, `re:` expectations |
| 10 | networking & concurrency | sockets, the GIL, threads/locks/queues, `ThreadPoolExecutor`, `asyncio` | `send`, `connect`, `--jobs` |
| 11 | testing | `unittest`, `mock`, `pytest` fixtures and parametrize | how to unit-test your scripts |
| 12 | advanced | descriptors, `__init_subclass__` plugins, metaclasses, `functools`, `weakref`, openpyxl, packaging, `ctypes` | action registry, report |
| 13 | language extras | walrus `:=`, full `match` (class/dict patterns, guards), MRO and mixins, operator overloading, `__new__`/`__getattr__`, class decorators, `copy`/`deepcopy`, exception groups and `except*`, async generators, `TaskGroup`, timeouts, advanced typing, `IntEnum`/`StrEnum`/`Flag`, packages and relative imports, `inspect`, `ast.literal_eval` | - |
| 14 | stdlib and tooling | `struct`, `memoryview` and `ctypes.Structure` for binary protocols, `math`/`decimal`/`random`/`statistics`, `datetime` and `zoneinfo`, INI/TOML config, HTTP with `urllib`, `sqlite3`, `hashlib`/`base64`/`uuid`/`pickle`, `pdb`, `traceback`, `cProfile`, `tracemalloc`, ruff and mypy | binary-protocol actions, test history |

## Part 2 - Test framework

### Run it

```bash
cd test_framework
python3 test_manager.py testcases/sample_testcases.xlsx
python3 test_manager.py my_tests.xlsx --executable ./build/my_app   # default exe for empty cells
python3 test_manager.py my_tests.xlsx --filter "TC_01*" -j 4 -v     # subset, 4 in parallel, verbose
python3 test_manager.py --help
```
The exit code is 0 when nothing FAILED or ERRORED, so you can use it in CI.

A single test case can be run without Excel:
```bash
python3 test_executor.py --exe sample_app/sample_server --port 47150 \
  --inputs "--port {port} --output-dir {output_dir}" \
  --expect "Server listening on port {port}" --port-status LISTEN \
  --after "send: STATUS => state=RUNNING" --file "summary.txt => state=STOPPED" --exit-code 0
```

### Result layout

```
execute_folder/run_20261220_163625/
├── test_report.xlsx        Summary | Results (PASS/FAIL + links) | Checks (every check)
├── sample_testcases.xlsx   copy of the input that was used
├── manager.log
└── TC_001/
    ├── console.log         stdout + stderr of the executable
    ├── executor.log        every step, request and reply, with timestamps
    ├── result.json         verdict + all checks (machine readable)
    ├── testcase.json       the test definition as it was run
    └── output/             passed to the executable as {output_dir}; also its working directory
```
The report links to the folders with relative paths, so you can zip or move the whole run folder.

### Excel format (sheet `TestCases`, one row = one test case)

Column names are matched loosely: `Status on port` = `port_status`, `Output string` = `expected_output`, `Event after startup` = `events_after_startup`, `Inputs`/`Args`/`Parameters` = `inputs`, and so on (see `ALIASES` in `excel_io.py`). Columns the framework doesn't know are ignored. A cell can hold several entries, one per line (Alt+Enter) or separated by `;;`. Lines starting with `#` are comments.

| Column | Meaning |
|---|---|
| test_id | unique id; also the folder name |
| enabled | Y (default) / N to skip the case |
| description | free text |
| executable | absolute path, a path relative to the Excel file, or a name in PATH |
| port | port number; usable as `{port}` in any other column |
| inputs | command-line arguments. Placeholders: `{port} {output_dir} {test_dir} {test_id} {host}` |
| startup | `port` (wait for LISTEN; default when a port is set), `log: <text>`, `<seconds>`, `exit` (one-shot program) |
| expected_output | console must contain each line. `re:<regex>`, or `!<text>` = must not appear |
| port_status | `LISTEN`, `ESTABLISHED`, `CLOSED`; another port: `9001:LISTEN` |
| events_after_startup | actions (below), run after startup |
| events_before_shutdown | actions, run just before shutdown |
| expected_files | files in output dir: `name`, `*.csv`, `name => text`, `!core*` |
| expected_exit_code | blank = not checked |
| shutdown | `SIGTERM` (default), `SIGINT`, `SIGKILL`, `wait`, or an action such as `send: QUIT => BYE` |
| timeout | seconds for the whole case (default 60); a watchdog kills the process group when it runs out |
| env | `KEY=VALUE` per line |

**Actions** (one per line):
```
sleep: 0.5
send: STATUS => state=RUNNING          send a line to host:port, check the reply
send[9001]: PING => re:^PONG$          other port, regex
connect / connect[9001]                keep a client connection open (for ESTABLISHED)
disconnect
wait_log: Client connected             wait up to 5 s for console text   (wait_log[10]: ... = 10 s)
check_port: ESTABLISHED                port state at this moment
check_file: status.txt => RUNNING
cmd: ls {output_dir} => status.txt     shell command; must exit 0
signal: SIGUSR1
```

### Order of steps in one test case
prepare folders → check the port is free → launch (stdout and stderr go to console.log) → wait for startup → events_after_startup → port_status → events_before_shutdown → shutdown (graceful, then SIGKILL after 10 s) → check expected_output, exit code and files → write result.json.

Verdicts: **PASS** = every check passed. **FAIL** = at least one check failed. **ERROR** = the test could not run (bad row, missing executable, port already in use). **SKIPPED** = the case is disabled.

### Adapting it to your executable
* **Request format:** `send` writes one line ending in `\n` and reads one reply line. If your app speaks a different protocol (binary, HTTP, length-prefixed), add a new action class in `actions.py`. Subclassing `Action` with a `keyword="..."` is enough, because subclasses register themselves:
  ```python
  class HttpGet(Action, keyword="http_get"):
      def run(self, ctx):
          url, expected = self.split_expect()
          body = urllib.request.urlopen(url, timeout=ctx.default_timeout).read().decode()
          ok, desc = text_matches(body, expected or "")
          return CheckResult(self.line, ok, desc)
  ```
* **Output buffering:** when stdout is a file, C/C++ programs buffer it in blocks, so lines show up late. The executor wraps the command with `stdbuf -oL -eL` to fix this (turn it off with `--no-stdbuf`). Programs that manage their own buffering should flush explicitly (`std::endl` / `fflush`).
* **Parallel runs (`-j`)** need a different port for each row.
