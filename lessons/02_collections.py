#!/usr/bin/env python3
"""
LESSON 02 - Built-in collections
================================
Run:  python3 lessons/02_collections.py

C++ mapping:
  list   ~ std::vector<any>       (mutable, ordered)
  tuple  ~ const std::tuple        (immutable, ordered)
  dict   ~ std::unordered_map      (but keeps INSERTION ORDER)
  set    ~ std::unordered_set
  collections.deque        ~ std::deque
  collections.defaultdict  ~ map where operator[] creates a default value
  heapq                    ~ std::priority_queue (min-heap functions on a list)
"""
from collections import Counter, defaultdict, deque, namedtuple, OrderedDict
import heapq

# ---------------------------------------------------------------------------
# list
# ---------------------------------------------------------------------------
ports = [8080, 8081, 9000]
ports.append(9001)            # push_back
ports.insert(0, 80)           # insert at index
ports.extend([1, 2])          # append many
last = ports.pop()            # pop_back, returns value
ports.remove(1)               # remove first matching VALUE
print(ports, "len =", len(ports), "last popped =", last)
print(8080 in ports)          # linear search
print(ports.index(9000))      # position of value

ports.sort()                  # in place
print(sorted(ports, reverse=True))   # returns a new sorted list
print(sorted(["b", "A", "c"], key=str.lower))   # custom sort key (no comparator functor)

# Slices work on lists too, and can assign
nums = list(range(10))
nums[2:5] = [99]              # replace a slice
print(nums)
copy = nums[:]                # shallow copy (or list(nums), nums.copy())

# !!! Assignment never copies. Both names refer to the same list.
alias = nums
alias.append(-1)
print("nums also changed:", nums[-1])

# Lists can hold mixed types (but usually don't in good code)
mixed = [1, "two", 3.0, [4]]

# Gotcha: [[0]*3]*3 makes 3 references to the SAME inner list
bad = [[0] * 3] * 3
bad[0][0] = 1
print("bad grid:", bad)
good = [[0] * 3 for _ in range(3)]   # comprehension creates distinct rows
good[0][0] = 1
print("good grid:", good)

# ---------------------------------------------------------------------------
# tuple - immutable, used for fixed records & returning multiple values
# ---------------------------------------------------------------------------
endpoint = ("127.0.0.1", 8080)
host, port = endpoint          # unpacking (like structured bindings: auto [h, p] = ...)
print(host, port)
single = (42,)                 # one-element tuple needs a trailing comma

first, *middle, last = [1, 2, 3, 4, 5]   # star-unpacking
print(first, middle, last)

Point = namedtuple("Point", ["x", "y"])  # lightweight struct with names
p = Point(1, 2)
print(p.x, p[1], p)

# ---------------------------------------------------------------------------
# dict - THE workhorse of Python
# ---------------------------------------------------------------------------
config = {"port": 8080, "host": "localhost", "debug": False}
config["timeout"] = 5                 # insert/overwrite
print(config["port"])                 # KeyError if missing (unlike C++ operator[])
print(config.get("missing"))          # None if missing
print(config.get("missing", "dflt"))  # default value
print("host" in config)               # key lookup
del config["debug"]

for key, value in config.items():     # iterate pairs (insertion order is kept)
    print(f"  {key} -> {value}")
print(list(config.keys()), list(config.values()))

config.update({"port": 9090, "retries": 3})   # merge
merged = config | {"extra": 1}                # merge into new dict (3.9+)
print(merged)

value = config.setdefault("log", "info")      # insert if missing, return value

# Keys must be hashable (immutable): str, int, tuple... not list.
grid = {(0, 0): "origin", (1, 2): "somewhere"}

# defaultdict: missing key -> created with the factory
by_status = defaultdict(list)
for tc, status in [("tc1", "PASS"), ("tc2", "FAIL"), ("tc3", "PASS")]:
    by_status[status].append(tc)
print(dict(by_status))

# Counter: counting made trivial
words = "error warn error info error warn".split()
counts = Counter(words)
print(counts, counts.most_common(1))

# ---------------------------------------------------------------------------
# set
# ---------------------------------------------------------------------------
a = {1, 2, 3}
b = {2, 3, 4}
print(a | b, a & b, a - b, a ^ b)  # union, intersection, difference, symmetric diff
a.add(10)
a.discard(99)                       # no error if absent
empty_set = set()                   # NOTE: {} is an empty DICT, not a set

# ---------------------------------------------------------------------------
# Comprehensions - concise loops that build collections (very idiomatic)
# ---------------------------------------------------------------------------
squares = [n * n for n in range(10)]
evens = [n for n in range(20) if n % 2 == 0]
port_map = {f"svc{i}": 8000 + i for i in range(3)}      # dict comprehension
unique_len = {len(w) for w in words}                    # set comprehension
pairs = [(x, y) for x in range(2) for y in range(2)]   # nested loops
print(squares, evens, port_map, unique_len, pairs, sep="\n")

# Generator expression: lazy, no list built (use in sum/any/all/max)
total = sum(n * n for n in range(1_000_000))   # _ is a digit separator
print("total =", total)
log_lines = ["INFO start", "ERROR boom", "INFO done"]
print(any("ERROR" in l for l in log_lines), all(l for l in log_lines))

# ---------------------------------------------------------------------------
# deque and heapq
# ---------------------------------------------------------------------------
q = deque(maxlen=3)              # ring buffer: keeps the last 3 items
for line in ["l1", "l2", "l3", "l4"]:
    q.append(line)
print(q)                         # deque(['l2', 'l3', 'l4'], maxlen=3)
q.appendleft("l0"); q.popleft()

heap = []
for prio, task in [(3, "low"), (1, "high"), (2, "mid")]:
    heapq.heappush(heap, (prio, task))   # tuples compare element-wise
print([heapq.heappop(heap)[1] for _ in range(len(heap))])   # high, mid, low

# ---------------------------------------------------------------------------
# Useful built-ins on iterables
# ---------------------------------------------------------------------------
data = [5, 3, 9, 1]
print(len(data), min(data), max(data), sum(data))
print(list(reversed(data)))
print(max(["aa", "b", "cccc"], key=len))
print(list(map(str, data)), list(filter(lambda n: n > 3, data)))

if __name__ == "__main__":
    print("\nLesson 02 done.")
