"""Reference solutions used ONLY to check that every exercise's tests are correct.

They are never shown to learners or sent to the AI tutor.
Run: python -m tests.check_content
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _starter_class(exercise_id, extra):
    """Starter code of an exercise plus extra methods (for 'modify this class' tasks)."""
    from src.content import get_problem
    return get_problem(exercise_id)["starter_code"] + extra


SOLUTIONS = {
# ---------------------------------------------------------------- Chapter 1
"R-1.1": "def is_multiple(n, m):\n    return n % m == 0\n",
"R-1.2": "def is_even(k):\n    return k & 1 == 0\n",
"R-1.3": """
def minmax(data):
    lo = hi = data[0]
    for x in data:
        if x < lo:
            lo = x
        if x > hi:
            hi = x
    return lo, hi
""",
"R-1.4": "def sum_of_squares(n):\n    return sum(k * k for k in range(1, n))\n",
"R-1.6": "def sum_of_odd_squares(n):\n    return sum(k * k for k in range(1, n, 2))\n",
"R-1.11": "def powers_of_two():\n    return [2 ** k for k in range(9)]\n",
"R-1.12": "from random import randrange\n\ndef my_choice(data):\n    return data[randrange(len(data))]\n",
"C-1.13": """
def reverse_list(data):
    result = []
    for j in range(len(data) - 1, -1, -1):
        result.append(data[j])
    return result
""",
"C-1.14": """
def has_odd_product_pair(data):
    return sum(1 for x in data if x % 2 == 1) >= 2
""",
"C-1.15": "def all_distinct(data):\n    return len(set(data)) == len(data)\n",
"C-1.20": """
from random import randint

def shuffle(data):
    for j in range(len(data) - 1, 0, -1):
        k = randint(0, j)
        data[j], data[k] = data[k], data[j]
""",
"C-1.23": """
def safe_list_assignment(data, index, value):
    try:
        data[index] = value
    except IndexError:
        return "Don't try buffer overflow attacks in Python!"
    return data
""",
"C-1.24": "def count_vowels(text):\n    return sum(1 for c in text.lower() if c in 'aeiou')\n",
"C-1.25": """
import string

def remove_punctuation(text):
    return ''.join(c for c in text if c not in string.punctuation)
""",
# ---------------------------------------------------------------- Chapter 2
"R-2.4": """
class Flower:
    def __init__(self, name, petals, price):
        self._name = name
        self._petals = petals
        self._price = price
    def get_name(self): return self._name
    def get_petals(self): return self._petals
    def get_price(self): return self._price
    def set_name(self, name): self._name = name
    def set_petals(self, petals): self._petals = petals
    def set_price(self, price): self._price = price
""",
"R-2.6": ("CC", "make_payment", """    def make_payment(self, amount):
        if amount < 0:
            raise ValueError("payment cannot be negative")
        self._balance -= amount
"""),
"R-2.5": ("CC", "charge|make_payment", """    def charge(self, price):
        if not isinstance(price, (int, float)):
            raise TypeError("price must be numeric")
        if price + self._balance > self._limit:
            return False
        self._balance += price
        return True

    def make_payment(self, amount):
        if not isinstance(amount, (int, float)):
            raise TypeError("amount must be numeric")
        self._balance -= amount
"""),
"R-2.7": ("CC", "__init__", """    def __init__(self, customer, bank, acnt, limit, balance=0):
        self._customer = customer
        self._bank = bank
        self._account = acnt
        self._limit = limit
        self._balance = balance
"""),
"R-2.9": ("ADD", """
    def __sub__(self, other):
        if len(self) != len(other):
            raise ValueError("dimensions must agree")
        result = Vector(len(self))
        for j in range(len(self)):
            result[j] = self[j] - other[j]
        return result
"""),
"R-2.10": ("ADD", """
    def __neg__(self):
        result = Vector(len(self))
        for j in range(len(self)):
            result[j] = -self[j]
        return result
"""),
"R-2.12": ("ADD", """
    def __mul__(self, k):
        result = Vector(len(self))
        for j in range(len(self)):
            result[j] = self[j] * k
        return result

    def __rmul__(self, k):
        return self * k
"""),
"R-2.15": ("CC_V", "__init__", """    def __init__(self, d):
        if isinstance(d, int):
            self._coords = [0] * d
        else:
            self._coords = list(d)
"""),
"C-2.25": ("ADD", """
    def __mul__(self, other):
        if isinstance(other, Vector):
            if len(self) != len(other):
                raise ValueError("dimensions must agree")
            return sum(self[j] * other[j] for j in range(len(self)))
        result = Vector(len(self))
        for j in range(len(self)):
            result[j] = self[j] * other
        return result
"""),
"C-2.26": """
class ReversedSequenceIterator:
    def __init__(self, sequence):
        self._seq = sequence
        self._k = len(sequence)
    def __next__(self):
        self._k -= 1
        if self._k < 0:
            raise StopIteration()
        return self._seq[self._k]
    def __iter__(self):
        return self
""",
"C-2.27": ("ADD", """
    def __contains__(self, k):
        if (k - self._start) % self._step != 0:
            return False
        index = (k - self._start) // self._step
        return 0 <= index < self._length
"""),
"C-2.31": """
class AbsDiffProgression(Progression):
    def __init__(self, first=2, second=200):
        super().__init__(first)
        self._next = second
    def _advance(self):
        self._current, self._next = self._next, abs(self._next - self._current)
""",
"C-2.32": """
class SqrtProgression(Progression):
    def __init__(self, start=65536):
        super().__init__(start)
    def _advance(self):
        self._current = self._current ** 0.5
""",
# ---------------------------------------------------------------- Chapter 3
"R-3.6": "def sum_of_evens(n):\n    return n * (n + 1)\n",
"Sec-3.3.3": """
def prefix_average(S):
    total = 0
    result = []
    for j, x in enumerate(S):
        total += x
        result.append(total / (j + 1))
    return result
""",
"C-3.45": """
def find_missing(S):
    n = len(S) + 1
    total = 0
    for x in S:
        total += x
    return n * (n - 1) // 2 - total
""",
"C-3.54": """
def most_frequent(S):
    counts = [0] * (4 * len(S) + 1)
    for x in S:
        counts[x] += 1
    best = 0
    for v in range(len(counts)):
        if counts[v] > counts[best]:
            best = v
    return best
""",
"C-3.50": """
def horner(coefficients, x):
    result = 0
    for a in reversed(coefficients):
        result = result * x + a
    return result
""",
"C-3.36": """
def ten_largest(S):
    best = []
    for x in S:
        if len(best) < 10 or x > best[-1]:
            j = len(best)
            best.append(x)
            while j > 0 and best[j - 1] < x:
                best[j] = best[j - 1]
                j -= 1
            best[j] = x
            if len(best) > 10:
                best.pop()
    return best
""",
# ---------------------------------------------------------------- Chapter 4
"R-4.1": """
def rec_max(S, start=0):
    if start == len(S) - 1:
        return S[start]
    rest = rec_max(S, start + 1)
    return S[start] if S[start] > rest else rest
""",
"R-4.6": "def harmonic(n):\n    if n == 0:\n        return 0\n    return harmonic(n - 1) + 1 / n\n",
"R-4.7": """
def str_to_int(digits):
    if len(digits) == 1:
        return ord(digits) - ord('0')
    return str_to_int(digits[:-1]) * 10 + ord(digits[-1]) - ord('0')
""",
"C-4.9": """
def rec_minmax(S, start=0):
    if start == len(S) - 1:
        return S[start], S[start]
    lo, hi = rec_minmax(S, start + 1)
    x = S[start]
    return (x if x < lo else lo), (x if x > hi else hi)
""",
"C-4.10": "def log2_floor(n):\n    if n == 1:\n        return 0\n    return 1 + log2_floor(n // 2)\n",
"C-4.12": "def multiply(m, n):\n    if n == 1:\n        return m\n    return m + multiply(m, n - 1)\n",
"C-4.14": """
def hanoi(n, source, target, spare):
    if n == 0:
        return []
    return (hanoi(n - 1, source, spare, target) + [(source, target)]
            + hanoi(n - 1, spare, target, source))
""",
"C-4.15": """
def subsets(items):
    if not items:
        return [[]]
    rest = subsets(items[1:])
    return rest + [[items[0]] + s for s in rest]
""",
"C-4.16": "def reverse_string(s):\n    if s == '':\n        return ''\n    return reverse_string(s[1:]) + s[0]\n",
"C-4.17": "def is_palindrome(s):\n    if len(s) < 2:\n        return True\n    return s[0] == s[-1] and is_palindrome(s[1:-1])\n",
"C-4.18": """
def _balance(s):
    if s == '':
        return 0
    c = s[0].lower()
    here = 0
    if c.isalpha():
        here = 1 if c in 'aeiou' else -1
    return here + _balance(s[1:])

def more_vowels(s):
    return _balance(s) > 0
""",
"C-4.19": """
def evens_first(S, lo=0, hi=None):
    if hi is None:
        hi = len(S) - 1
    if lo >= hi:
        return None
    if S[lo] % 2 == 0:
        return evens_first(S, lo + 1, hi)
    if S[hi] % 2 == 1:
        return evens_first(S, lo, hi - 1)
    S[lo], S[hi] = S[hi], S[lo]
    return evens_first(S, lo + 1, hi - 1)
""",
"C-4.21": """
def find_pair(S, k, lo=0, hi=None):
    if hi is None:
        hi = len(S) - 1
    if lo >= hi:
        return None
    total = S[lo] + S[hi]
    if total == k:
        return (S[lo], S[hi])
    if total < k:
        return find_pair(S, k, lo + 1, hi)
    return find_pair(S, k, lo, hi - 1)
""",
"C-4.22": """
def power(x, n):
    result = 1
    base = x
    while n > 0:
        if n & 1:
            result *= base
        base *= base
        n //= 2
    return result
""",
# ---------------------------------------------------------------- Chapter 6
"R-6.3": "def transfer(S, T):\n    while not S.is_empty():\n        T.push(S.pop())\n",
"R-6.4": "def clear_stack(S):\n    if not S.is_empty():\n        S.pop()\n        clear_stack(S)\n",
"R-6.5": """
def reverse_with_stack(data):
    s = ArrayStack()
    for x in data:
        s.push(x)
    for j in range(len(data)):
        data[j] = s.pop()
""",
"Sec-6.1.4": """
def is_matched(expr):
    pairs = {')': '(', ']': '[', '}': '{'}
    s = ArrayStack()
    for c in expr:
        if c in '([{':
            s.push(c)
        elif c in pairs:
            if s.is_empty() or s.pop() != pairs[c]:
                return False
    return s.is_empty()
""",
"C-6.19": """
def is_matched_html(raw):
    s = ArrayStack()
    j = raw.find('<')
    while j != -1:
        k = raw.find('>', j + 1)
        if k == -1:
            return False
        tag = raw[j + 1:k].split(' ')[0]
        if not tag.startswith('/'):
            s.push(tag)
        else:
            if s.is_empty() or s.pop() != tag[1:]:
                return False
        j = raw.find('<', k + 1)
    return s.is_empty()
""",
"C-6.22": """
def eval_postfix(expr):
    s = ArrayStack()
    for tok in expr.split():
        if tok in '+-*/':
            b = s.pop()
            a = s.pop()
            if tok == '+': s.push(a + b)
            elif tok == '-': s.push(a - b)
            elif tok == '*': s.push(a * b)
            else: s.push(a / b)
        else:
            s.push(float(tok))
    return s.pop()
""",
"C-6.16": ("CC_S", """class Full(Exception):
    pass


class ArrayStack:
    def __init__(self, maxlen=None):
        self._data = []
        self._maxlen = maxlen
    def __len__(self):
        return len(self._data)
    def is_empty(self):
        return len(self._data) == 0
    def push(self, e):
        if self._maxlen is not None and len(self._data) >= self._maxlen:
            raise Full("Stack is full")
        self._data.append(e)
    def top(self):
        if self.is_empty():
            raise Empty("Stack is empty")
        return self._data[-1]
    def pop(self):
        if self.is_empty():
            raise Empty("Stack is empty")
        return self._data.pop()
"""),
"C-6.29": ("RAW_REPLACE", "    def rotate(self):\n        pass\n", """    def rotate(self):
        if self.is_empty():
            raise Empty("Queue is empty")
        back = (self._front + self._size) % len(self._data)
        self._data[back] = self._data[self._front]
        self._front = (self._front + 1) % len(self._data)
"""),
"R-6.11": """
from collections import deque

class DequeQueue:
    def __init__(self):
        self._d = deque()
    def __len__(self):
        return len(self._d)
    def is_empty(self):
        return len(self._d) == 0
    def enqueue(self, e):
        self._d.append(e)
    def first(self):
        if self.is_empty():
            raise Empty("Queue is empty")
        return self._d[0]
    def dequeue(self):
        if self.is_empty():
            raise Empty("Queue is empty")
        return self._d.popleft()
""",
"C-6.25": """
class StackQueue:
    def __init__(self):
        self._in = ArrayStack()
        self._out = ArrayStack()
    def __len__(self):
        return len(self._in) + len(self._out)
    def is_empty(self):
        return len(self) == 0
    def enqueue(self, e):
        self._in.push(e)
    def _shift(self):
        if self._out.is_empty():
            while not self._in.is_empty():
                self._out.push(self._in.pop())
        if self._out.is_empty():
            raise Empty("Queue is empty")
    def first(self):
        self._shift()
        return self._out.top()
    def dequeue(self):
        self._shift()
        return self._out.pop()
""",
"P-6.35": """
class LeakyStack:
    def __init__(self, capacity):
        self._data = [None] * capacity
        self._size = 0
        self._bottom = 0
    def __len__(self):
        return self._size
    def is_empty(self):
        return self._size == 0
    def push(self, e):
        cap = len(self._data)
        if self._size == cap:
            self._data[self._bottom] = e
            self._bottom = (self._bottom + 1) % cap
        else:
            self._data[(self._bottom + self._size) % cap] = e
            self._size += 1
    def top(self):
        if self.is_empty():
            raise Empty("Stack is empty")
        return self._data[(self._bottom + self._size - 1) % len(self._data)]
    def pop(self):
        value = self.top()
        self._size -= 1
        return value
""",
"P-6.36": """
from collections import deque

def capital_gain(transactions):
    lots = deque()
    gain = 0
    for line in transactions:
        parts = line.split()
        shares, price = int(parts[1]), int(parts[4])
        if parts[0] == 'buy':
            lots.append([shares, price])
        else:
            while shares > 0:
                lot = lots[0]
                used = min(shares, lot[0])
                gain += used * (price - lot[1])
                lot[0] -= used
                shares -= used
                if lot[0] == 0:
                    lots.popleft()
    return gain
""",
}


def _replace_method(source, names, new_code):
    """Replace the methods called names (a|b) in source with new_code."""
    lines = source.splitlines(keepends=True)
    out, skipping = [], False
    pattern = re.compile(rf"    def ({names})\(")
    inserted = False
    for line in lines:
        if pattern.match(line):
            skipping = True
            if not inserted:
                out.append(new_code)
                inserted = True
            continue
        if skipping:
            if line.startswith("    def ") or (line.strip() and not line.startswith("     ") and not line.startswith("\t")):
                skipping = False
            else:
                continue
        out.append(line)
    return "".join(out)


def solution_for(exercise_id):
    from src.content import get_problem
    sol = SOLUTIONS[exercise_id]
    if isinstance(sol, str):
        return sol
    kind = sol[0]
    starter = get_problem(exercise_id)["starter_code"]
    if kind in ("CC", "CC_V"):
        return _replace_method(starter, sol[1], sol[2])
    if kind == "ADD":
        return starter.replace("    # add __contains__ here\n", "") + sol[1]
    if kind == "CC_S":
        return sol[1]
    if kind == "RAW_REPLACE":
        return starter.replace(sol[1], sol[2])
    raise ValueError(kind)
