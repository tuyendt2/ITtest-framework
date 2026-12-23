#!/usr/bin/env python3
"""
LESSON 01 - Python basics for a C++ developer
=============================================
Run:  python3 lessons/01_basics.py

Key mindset shifts coming from C++:
  * No compile step. The file runs top to bottom. Errors show up when that line runs.
  * Indentation IS the block structure (no { }). Use 4 spaces.
  * Variables are NAMES bound to OBJECTS (like a smart pointer to a heap object),
    not memory boxes. The type belongs to the object, not to the variable.
  * Everything is an object: ints, functions, classes, modules.
  * Memory is managed (reference counting + a cycle collector). No delete/free.
"""

# ---------------------------------------------------------------------------
# 1. Variables and dynamic typing
# ---------------------------------------------------------------------------
x = 42            # int   (arbitrary precision: no overflow, ever)
pi = 3.14159      # float (C++ double)
name = "Tuyen"    # str   (immutable unicode string)
ok = True         # bool  (True/False, capitalised)
nothing = None    # None  (roughly nullptr / std::nullopt)

print("type of x:", type(x))     # <class 'int'>
x = "now a string"               # legal: the NAME x now refers to a str object
print("type of x:", type(x))

big = 2 ** 200                   # ** is power. No overflow - ints grow as needed.
print("2**200 =", big)

# Integer division vs true division (different from C++!)
print("7 / 2  =", 7 / 2)    # 3.5   -> '/' ALWAYS returns float
print("7 // 2 =", 7 // 2)   # 3     -> floor division
print("-7 // 2 =", -7 // 2) # -4    -> floors toward -inf (C++ truncates to -3!)
print("7 % 3  =", 7 % 3)    # 1

# Multiple assignment and swapping (no std::swap needed)
a, b = 1, 2
a, b = b, a
print("swapped:", a, b)

# ---------------------------------------------------------------------------
# 2. Strings
# ---------------------------------------------------------------------------
s = "hello world"
s2 = 'single quotes are the same'
multi = """triple quotes
span multiple lines"""
raw = r"C:\no\escape\n"           # raw string: backslashes are literal (great for regex)

# f-strings: the way to format (like std::format / fmt)
port = 8080
ratio = 0.12345
print(f"port={port}, ratio={ratio:.2f}, hex={port:#x}, padded=[{port:>8}]")
print(f"{port=}")                 # debug form -> prints "port=8080"

# Common string methods (strings are immutable: methods return NEW strings)
line = "  INFO: Server started on port 8080  "
print(line.strip())                          # trim whitespace
print(line.strip().lower())
print("started" in line)                     # substring test -> True
print(line.strip().split(":"))               # ['INFO', ' Server started on port 8080']
print(",".join(["a", "b", "c"]))             # 'a,b,c'
print("port 8080".replace("8080", "9090"))
print("abc".startswith("a"), "abc".endswith("c"))
print(line.find("port"))                     # index or -1

# Indexing and slicing: s[start:stop:step]  (stop is exclusive)
s = "0123456789"
print(s[0], s[-1])        # first, last  (negative index counts from the end)
print(s[2:5])             # '234'
print(s[:3], s[7:])       # '012' '789'
print(s[::2])             # '02468'
print(s[::-1])            # reversed

# bytes vs str: sockets/subprocess deal in bytes; text is str
data = "STATUS\n".encode("utf-8")   # str -> bytes
print(data, data.decode())          # bytes -> str

# ---------------------------------------------------------------------------
# 3. Control flow
# ---------------------------------------------------------------------------
n = 15
if n % 15 == 0:
    print("FizzBuzz")
elif n % 3 == 0:          # 'elif', not 'else if'
    print("Fizz")
else:
    print(n)

# Logical operators are words: and, or, not
if n > 10 and not n > 100:
    print("between 10 and 100")

# Chained comparisons (no C++ equivalent)
if 10 < n <= 20:
    print("10 < n <= 20")

# Ternary
label = "big" if n > 10 else "small"

# Truthiness: empty containers, 0, "", None are False; everything else True
items = []
if not items:
    print("list is empty")

# for loops iterate over ITEMS (like range-based for), not indices
for ch in "abc":
    print(ch, end=" ")
print()

for i in range(3):            # 0,1,2      range(start, stop, step)
    print(i, end=" ")
print()

# Need index AND value? enumerate (don't do range(len(x)))
for idx, ch in enumerate(["x", "y", "z"]):
    print(idx, ch)

# Iterate two sequences in parallel: zip
for port, proto in zip([80, 443], ["http", "https"]):
    print(port, proto)

# while + break/continue; 'else' on a loop runs only if no break happened
k = 0
while True:
    k += 1                    # no ++ in Python
    if k == 2:
        continue
    if k > 4:
        break
print("k =", k)

for p in [8080, 8081]:
    if p == 9999:
        print("found")
        break
else:
    print("9999 not found (loop finished without break)")

# match statement (Python 3.10+) - like switch, but with pattern matching
def describe(cmd):
    match cmd.split():
        case ["start", port]:
            return f"start on {port}"
        case ["stop"]:
            return "stop"
        case ["send", *rest]:            # *rest captures the remaining items
            return f"send {' '.join(rest)}"
        case _:                          # default
            return "unknown"

print(describe("start 8080"), "|", describe("send hello world"), "|", describe("x"))

# ---------------------------------------------------------------------------
# 4. Identity vs equality
# ---------------------------------------------------------------------------
l1 = [1, 2]
l2 = [1, 2]
print(l1 == l2)     # True  - value equality (operator==)
print(l1 is l2)     # False - same object? (pointer comparison)
print(nothing is None)   # ALWAYS compare to None with 'is'

# ---------------------------------------------------------------------------
# 5. Input / output basics
# ---------------------------------------------------------------------------
print("a", "b", "c", sep="-", end="!\n")
# value = input("Enter something: ")   # reads a line from stdin (returns str)
# number = int(value)                  # convert explicitly: int(), float(), str()
print(int("42") + 1, float("1.5"), str(10) + "px")

# The standard "main guard": code below runs only when the file is executed
# directly, not when it is imported as a module (like having a main()).
def main():
    print("\nLesson 01 done.")

if __name__ == "__main__":
    main()
