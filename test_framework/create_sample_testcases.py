#!/usr/bin/env python3
"""
create_sample_testcases.py - generate testcases/sample_testcases.xlsx for the sample server.
Use it as a template for your own sheet: copy the file, then add/edit rows in Excel.

Cells with several entries: one entry per line (Alt+Enter in Excel) or separated by ';;'
"""
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

HERE = Path(__file__).resolve().parent
OUT = HERE / "testcases" / "sample_testcases.xlsx"
EXE = "../sample_app/sample_server"           # relative to the Excel file's folder
STD_INPUTS = "--port {port} --output-dir {output_dir}"

COLUMNS = [
    ("test_id", "Unique id; also the name of the result folder."),
    ("enabled", "Y (default) / N to skip the test case."),
    ("description", "Free text, copied to the report."),
    ("executable", "Path to the executable (absolute, relative to this Excel file, or in PATH). "
                   "Empty = value of test_manager --executable."),
    ("port", "Port of the executable. Available as {port} in every other column."),
    ("inputs", "Command-line parameters. Placeholders: {port} {output_dir} {test_dir} {test_id} {host}. "
               "{output_dir} is created by the framework for each test case."),
    ("startup", "When is the process ready? 'port' (LISTEN on port, default when port is set), "
                "'log: <text>' (console contains text), '<seconds>' (fixed delay), "
                "'exit' (one-shot program: wait until it finishes)."),
    ("expected_output", "Console (stdout+stderr) must contain each line. 're:<regex>' for regex, "
                        "'!<text>' must NOT appear."),
    ("port_status", "TCP state(s) checked after events_after_startup: LISTEN, ESTABLISHED, CLOSED. "
                    "Other port: '9001:LISTEN'. Several: one per line or comma separated."),
    ("events_after_startup", "Actions run after startup, one per line (see the Actions table below)."),
    ("events_before_shutdown", "Actions run just before shutdown, one per line."),
    ("expected_files", "Files in {output_dir}: 'name', 'glob*.txt', 'name => text' (content check), "
                       "'!name' (must not exist)."),
    ("expected_exit_code", "Expected exit code of the process; empty = not checked."),
    ("shutdown", "SIGTERM (default), SIGINT, SIGKILL, 'wait' (process exits by itself), "
                 "or any action, e.g. 'send: QUIT => BYE'."),
    ("timeout", "Hard limit in seconds for the whole test case (default 60)."),
    ("env", "Extra environment variables, one KEY=VALUE per line."),
]

ACTIONS = [
    ("sleep: 0.5", "Wait 0.5 seconds."),
    ("send: STATUS => state=RUNNING", "Send a line to {host}:{port}; the reply must contain the text."),
    ("send[9001]: PING => re:^PONG$", "Send to another port; regex expectation."),
    ("send: RELOAD", "Send without checking the reply."),
    ("connect / connect[9001]", "Open a persistent client connection (kept until shutdown)."),
    ("disconnect", "Close all persistent connections."),
    ("wait_log: Client connected", "Wait (5 s default) until the console log contains the text."),
    ("wait_log[10]: re:ready in \\d+ms", "Custom timeout + regex."),
    ("check_port: ESTABLISHED", "Check port state at this moment (LISTEN/ESTABLISHED/CLOSED)."),
    ("check_file: status.txt => RUNNING", "File in output dir must exist (and contain text)."),
    ("cmd: ls {output_dir} => status.txt", "Run a shell command; must exit 0 (and output contains)."),
    ("signal: SIGUSR1", "Send a signal to the process under test."),
]

#          id, enabled, description, executable, port, inputs, startup, expected_output,
#          port_status, after_startup, before_shutdown, expected_files, exit_code, shutdown, timeout, env
CASES = [
    ["TC_001", "Y", "Starts, listens on its port, stops cleanly on SIGTERM", EXE, 47101, STD_INPUTS, "port",
     "Starting sample_server\nServer listening on port {port}\nServer stopped\n!ERROR",
     "LISTEN", "", "", "status.txt\nsummary.txt => state=STOPPED", 0, "SIGTERM", 20, ""],
    ["TC_002", "Y", "Internal status via requests", EXE, 47102, STD_INPUTS, "",
     "Request: PING\nRequest: STATUS", "LISTEN",
     "send: PING => PONG\nsend: STATUS => state=RUNNING\nsend: VERSION => re:^\\d+\\.\\d+\\.\\d+$",
     "send: STATUS => requests=4", "summary.txt => requests=4", 0, "SIGTERM", 20, ""],
    ["TC_003", "Y", "Client connection shows as ESTABLISHED", EXE, 47103, STD_INPUTS, "",
     "Client connected", "LISTEN\nESTABLISHED", "connect\nwait_log: Client connected (clients=1)",
     "send: STATUS => clients=2\ndisconnect\nwait_log: Client disconnected (clients=0)",
     "", 0, "SIGTERM", 20, ""],
    ["TC_004", "Y", "Graceful shutdown through the QUIT command", EXE, 47104, STD_INPUTS,
     "log: Server listening", "Shutdown requested\nre:total requests=\\d+", "LISTEN", "", "",
     "summary.txt", 0, "send: QUIT => BYE", 20, ""],
    ["TC_005", "Y", "Startup failure is reported with exit code 2", EXE, 47105,
     STD_INPUTS + " --fail-startup", "exit", "ERROR: startup failed", "", "", "",
     "!summary.txt", 2, "", 10, ""],
    ["TC_006", "Y", "Name parameter, cmd and check_file actions, SIGINT", EXE, 47106,
     STD_INPUTS + " --name {test_id}", "", "name={test_id}", "LISTEN",
     "send: STATUS => name={test_id}\ncheck_file: status.txt => state=RUNNING\ncmd: ls => status.txt",
     "check_port: LISTEN", "summary.txt", 0, "SIGINT", 20, "MY_MODE=test"],
    ["TC_007", "Y", "DEMO: intentionally failing expectation", EXE, 47107, STD_INPUTS, "", "Server listening",
     "LISTEN", "send: STATUS => state=DEGRADED", "", "", 0, "SIGTERM", 20, ""],
    ["TC_008", "N", "DEMO: disabled test case is SKIPPED", EXE, 47108, STD_INPUTS, "", "", "", "", "",
     "", "", "", "", ""],
    ["TC_009", "Y", "Any one-shot command line program can be tested too", "/bin/echo", "",
     "hello from {test_id}", "exit", "hello from TC_009", "", "", "", "", 0, "", 10, ""],
]


def main() -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "TestCases"
    ws.append([c for c, _ in COLUMNS])
    for row in CASES:
        ws.append(row)
    hdr_fill = PatternFill("solid", fgColor="305496")
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = hdr_fill
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    widths = [9, 8, 34, 26, 7, 38, 18, 34, 14, 42, 40, 30, 10, 18, 8, 14]
    for col, w in zip("ABCDEFGHIJKLMNOP", widths):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "B2"

    help_ws = wb.create_sheet("Help")
    help_ws.append(["Column", "Meaning"])
    for name, meaning in COLUMNS:
        help_ws.append([name, meaning])
    help_ws.append([])
    help_ws.append(["Action (events_* columns)", "Meaning"])
    start = help_ws.max_row
    for a, m in ACTIONS:
        help_ws.append([a, m])
    for r in (1, start):
        for cell in help_ws[r]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = hdr_fill
    help_ws.column_dimensions["A"].width = 36
    help_ws.column_dimensions["B"].width = 110
    for row in help_ws.iter_rows():
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT)
    print(f"written {OUT}")


if __name__ == "__main__":
    main()
