#!/usr/bin/env python3
"""
LESSON 06 - Modules, files, paths, JSON/CSV, argparse, logging
==============================================================
Run:  python3 lessons/06_files_modules_cli.py --name demo -v
      python3 lessons/06_files_modules_cli.py --help

Everything a typical automation script needs.

MODULES & PACKAGES
  * Any .py file is a module. 'import foo' runs foo.py once and caches it.
  * A folder with .py files (optionally an __init__.py) is a package:
        mypkg/__init__.py, mypkg/utils.py  ->  from mypkg.utils import helper
  * Python searches for modules in: the script's folder, PYTHONPATH, site-packages.
  * Third-party libs: install with pip, ideally inside a virtual environment:
        python3 -m venv .venv && source .venv/bin/activate && pip install openpyxl
        pip freeze > requirements.txt ; pip install -r requirements.txt
"""
import argparse                       # import a whole module
import csv
import json
import logging
import os
import shutil
import sys
from datetime import datetime, timedelta   # import specific names
from pathlib import Path                   # modern, object-oriented paths
import tempfile as tf                      # import with an alias

log = logging.getLogger(__name__)    # one logger per module is the convention


def demo_pathlib(base: Path):
    # Path objects: use '/' to join (like std::filesystem::path)
    out = base / "results" / "run1"
    out.mkdir(parents=True, exist_ok=True)         # mkdir -p

    f = out / "summary.txt"
    f.write_text("line1\nline2\n", encoding="utf-8")   # whole-file write
    print("read back:", f.read_text().splitlines())
    print("name:", f.name, "| stem:", f.stem, "| suffix:", f.suffix, "| parent:", f.parent.name)
    print("exists:", f.exists(), "is_file:", f.is_file(), "size:", f.stat().st_size)

    # Iterating / globbing
    (out / "a.log").touch()
    (out / "b.log").touch()
    print("logs:", sorted(p.name for p in out.glob("*.log")))
    print("recursive:", sorted(p.name for p in base.rglob("*.txt")))

    # Relative paths, absolute paths
    print("relative:", f.relative_to(base), "| absolute:", f.resolve().is_absolute())
    return out


def demo_file_io(folder: Path):
    path = folder / "app.log"
    # Text mode, line by line (memory efficient, works on huge files)
    with open(path, "w", encoding="utf-8") as fh:
        for i in range(5):
            fh.write(f"{datetime.now():%H:%M:%S} INFO line {i}\n")
        print("ERROR something", file=fh)     # print can write to a file

    with open(path, encoding="utf-8") as fh:
        errors = [line.rstrip("\n") for line in fh if "ERROR" in line]
    print("errors:", errors)

    # Append mode, binary mode
    with open(path, "a") as fh:
        fh.write("appended\n")
    with open(path, "rb") as fh:
        head = fh.read(16)                  # bytes
    print("first bytes:", head)


def demo_json_csv(folder: Path):
    result = {"test_id": "TC_001", "status": "PASS", "checks": [{"name": "log", "ok": True}],
              "duration_s": 1.23, "error": None}
    jpath = folder / "result.json"
    jpath.write_text(json.dumps(result, indent=2))     # dict -> JSON text
    loaded = json.loads(jpath.read_text())              # JSON text -> dict
    print("json roundtrip ok:", loaded == result)
    # json.dump(obj, fh) / json.load(fh) work directly with file handles

    cpath = folder / "report.csv"
    rows = [{"test_id": "TC_001", "status": "PASS"}, {"test_id": "TC_002", "status": "FAIL"}]
    with open(cpath, "w", newline="") as fh:            # newline="" is required for csv
        writer = csv.DictWriter(fh, fieldnames=["test_id", "status"])
        writer.writeheader()
        writer.writerows(rows)
    with open(cpath, newline="") as fh:
        for row in csv.DictReader(fh):                  # each row is a dict
            print("csv row:", row["test_id"], row["status"])


def demo_os_shutil(folder: Path):
    print("cwd:", os.getcwd())
    print("HOME env:", os.environ.get("HOME", "?"))     # environment variables
    os.environ["MY_APP_MODE"] = "test"                  # visible to child processes
    shutil.copy(folder / "app.log", folder / "app.log.bak")
    shutil.copytree(folder, folder.parent / "copy_of_run1", dirs_exist_ok=True)
    print("which g++:", shutil.which("g++"))            # find executable in PATH
    shutil.rmtree(folder.parent / "copy_of_run1")       # rm -rf
    print("timestamp folder name:", datetime.now().strftime("%Y%m%d_%H%M%S"))
    print("tomorrow:", (datetime.now() + timedelta(days=1)).date())


def parse_args(argv=None):
    # argparse: declarative CLI parsing with auto-generated --help
    p = argparse.ArgumentParser(description="Lesson 06 demo script")
    p.add_argument("--name", default="run", help="name of the run")
    p.add_argument("--count", type=int, default=1, help="how many times")
    p.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    p.add_argument("--mode", choices=["fast", "full"], default="fast")
    p.add_argument("files", nargs="*", help="optional positional files")
    return p.parse_args(argv)


def setup_logging(verbose: bool, logfile: Path | None = None):
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    if logfile:
        handlers.append(logging.FileHandler(logfile, encoding="utf-8"))
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        handlers=handlers,
    )


def main(argv=None) -> int:
    args = parse_args(argv)
    base = Path(tf.mkdtemp(prefix="lesson06_"))
    setup_logging(args.verbose, base / "lesson.log")
    log.info("args: %s", args)                # lazy %-formatting: cheap if level disabled
    log.debug("only visible with -v")

    folder = demo_pathlib(base)
    demo_file_io(folder)
    demo_json_csv(folder)
    demo_os_shutil(folder)
    log.warning("all demos done, files in %s", base)
    return 0                                  # exit code


if __name__ == "__main__":
    sys.exit(main())                          # propagate the exit code to the shell
