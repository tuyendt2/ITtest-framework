#!/usr/bin/env python3
"""
LESSON 10 - Sockets, threads, processes, asyncio
================================================
Run:  python3 lessons/10_networking_concurrency.py

C++ notes:
  * The GIL (Global Interpreter Lock): in CPython only one thread runs Python
    bytecode at a time. Threads are still great for I/O-bound work (sockets,
    subprocesses, files) because the GIL is released while waiting.
    For CPU-bound work use multiprocessing / ProcessPoolExecutor.
    (Python 3.13+ has an optional "free-threaded" build without the GIL.)
  * concurrent.futures gives a std::async/std::future style API.
"""
import asyncio
import queue
import socket
import socketserver
import threading
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed

# ---------------------------------------------------------------------------
# 1. A tiny TCP server (socketserver) running in a background thread
# ---------------------------------------------------------------------------
class StatusHandler(socketserver.StreamRequestHandler):
    def handle(self):
        for raw in self.rfile:                      # one request per line
            cmd = raw.decode().strip()
            reply = {"STATUS": "state=RUNNING", "PING": "PONG"}.get(cmd, f"ERR unknown {cmd}")
            self.wfile.write((reply + "\n").encode())

class ThreadedServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True

server = ThreadedServer(("127.0.0.1", 0), StatusHandler)   # port 0 = pick a free port
port = server.server_address[1]
threading.Thread(target=server.serve_forever, daemon=True).start()
print("server on port", port)

# ---------------------------------------------------------------------------
# 2. A TCP client with raw sockets (same API shape as BSD sockets in C)
# ---------------------------------------------------------------------------
def send_request(host: str, port: int, message: str, timeout: float = 2.0) -> str:
    with socket.create_connection((host, port), timeout=timeout) as sock:   # closes automatically
        sock.sendall((message + "\n").encode())
        data = b""
        while not data.endswith(b"\n"):
            chunk = sock.recv(4096)
            if not chunk:            # peer closed
                break
            data += chunk
        return data.decode().strip()

print("STATUS ->", send_request("127.0.0.1", port, "STATUS"))
print("PING   ->", send_request("127.0.0.1", port, "PING"))

def is_port_open(host: str, port: int, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:                  # ConnectionRefusedError, timeout, ...
        return False

print("open?", is_port_open("127.0.0.1", port), "| closed port open?", is_port_open("127.0.0.1", 1))

# UDP for completeness
udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
udp.sendto(b"hello", ("127.0.0.1", 9))        # fire and forget
udp.close()

# ---------------------------------------------------------------------------
# 3. Threads, locks, events, queues
# ---------------------------------------------------------------------------
counter = 0
lock = threading.Lock()                       # std::mutex

def worker(n):
    global counter
    for _ in range(n):
        with lock:                            # std::lock_guard
            counter += 1

threads = [threading.Thread(target=worker, args=(10_000,)) for _ in range(4)]
for t in threads: t.start()
for t in threads: t.join()
print("counter =", counter)

stop = threading.Event()                      # a thread-safe flag / condition
q: queue.Queue[str] = queue.Queue()           # thread-safe producer/consumer queue

def producer():
    i = 0
    while not stop.is_set():
        q.put(f"msg{i}"); i += 1
        time.sleep(0.01)

pt = threading.Thread(target=producer, daemon=True)
pt.start()
time.sleep(0.05); stop.set(); pt.join()
print("produced:", q.qsize(), "first:", q.get())

# ---------------------------------------------------------------------------
# 4. concurrent.futures - run test cases in parallel with a pool
# ---------------------------------------------------------------------------
def fake_test(tc_id: str) -> tuple[str, str]:
    time.sleep(0.05)
    return tc_id, "PASS" if not tc_id.endswith("3") else "FAIL"

with ThreadPoolExecutor(max_workers=4) as pool:
    futures = {pool.submit(fake_test, f"TC_{i}"): i for i in range(6)}
    for fut in as_completed(futures):         # results in completion order
        print("  done:", fut.result())        # result() re-raises exceptions from the worker
    print("map ->", list(pool.map(fake_test, ["A", "B3"])))  # results in input order

def cpu_heavy(n):
    return sum(i * i for i in range(n))

if __name__ == "__main__":                    # REQUIRED guard for multiprocessing
    with ProcessPoolExecutor() as pp:         # true parallelism, separate processes
        print("process pool:", list(pp.map(cpu_heavy, [10**5, 2 * 10**5])))

# ---------------------------------------------------------------------------
# 5. asyncio - single-threaded concurrency with async/await (like C++20 coroutines)
# ---------------------------------------------------------------------------
async def async_request(port: int, msg: str) -> str:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write((msg + "\n").encode())
    await writer.drain()
    line = await asyncio.wait_for(reader.readline(), timeout=2)
    writer.close()
    await writer.wait_closed()
    return line.decode().strip()

async def run_async_demo():
    # gather runs coroutines concurrently
    replies = await asyncio.gather(*(async_request(port, m) for m in ["PING", "STATUS", "FOO"]))
    print("async replies:", replies)

    # Running a subprocess asynchronously
    proc = await asyncio.create_subprocess_exec("echo", "async-subprocess",
                                                stdout=asyncio.subprocess.PIPE)
    out, _ = await proc.communicate()
    print(out.decode().strip())

if __name__ == "__main__":
    asyncio.run(run_async_demo())
    server.shutdown()
    print("\nLesson 10 done.")
