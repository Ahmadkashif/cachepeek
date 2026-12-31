"""Read the test files of http-tests/cache-tests as text. Nothing in them is run.

They are JavaScript, but most tests are plain data. Tests made in a loop by a function are left out and counted.
"""
import re
import zipfile
from pathlib import Path

ZIP = Path(__file__).parent.parent / "data/src.zip"
TOKEN = re.compile(r"""\s+|//[^\n]*|/\*.*?\*/|(?P<str>'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*")|(?P<tpl>`(?:\\.|[^`\\])*`)|(?P<num>-?\d+(?:\.\d+)?)|(?P<name>[A-Za-z_$][\w$]*)|(?P<op>=>|[^\s\w])""", re.S)
SHARED = {"fresh", "stale", "becomeStale"}


class NotPlain(Exception):
    pass


def tokens(text):
    at = 0
    while at < len(text):
        m = TOKEN.match(text, at)
        at = m.end()
        if m.lastgroup:
            yield m.lastgroup, m[0], m.start()


def content(key, n=15):
    seed = sum(map(ord, key))
    return "".join(chr(i * seed % 26 + 97) for i in range(n))


def merge(a, b):
    out = dict(a)
    for k, v in b.items():
        old = out.get(k)
        out[k] = merge(old or {}, v) if isinstance(v, dict) else (old or []) + v if isinstance(v, list) else v
    return out


class Reader:
    def __init__(self, text, known):
        self.t, self.i, self.known = list(tokens(text)), 0, dict(known)

    def eat(self, what=None):
        k, v, _ = self.t[self.i]
        if what and v != what:
            raise NotPlain(f"{v} where {what} was expected")
        self.i += 1
        return k, v

    def peek(self):
        return self.t[self.i][1] if self.i < len(self.t) else None

    def many(self, close, item):
        while self.peek() != close:
            item()
            if self.peek() != close:
                self.eat(",")
        self.eat(close)

    def value(self):
        k, v = self.eat()
        if v == "{":
            out = {}

            def pair():
                kind, key = self.eat()
                if kind not in ("name", "str"):
                    raise NotPlain(key)
                self.eat(":")
                out[self.unquote(key) if kind == "str" else key] = self.value()
            self.many("}", pair)
        elif v == "[":
            out = []
            self.many("]", lambda: out.append(self.value()))
        elif k == "str":
            out = self.unquote(v)
        elif k == "tpl":
            out = re.sub(r"\$\{(.*?)\}", lambda m: str(Reader(m[1], self.known).value()), self.unquote(v))
        elif k == "num":
            out = float(v) if "." in v else int(v)
        elif v in ("true", "false", "null"):
            out = {"true": True, "false": False, "null": None}[v]
        elif k == "name":
            while self.peek() == ".":
                self.eat()
                v = self.eat()[1]
            if self.peek() == "(":
                self.eat()
                args = []
                self.many(")", lambda: args.append(self.value()))
                if v == "makeTemplate":
                    out = args[0]
                elif v == "httpContent":
                    out = content(*args)
                elif isinstance(self.known.get(v), dict):
                    out = merge(self.known[v], args[0] if args else {})
                else:
                    raise NotPlain(v)
            elif v in self.known:
                out = self.known[v]
            else:
                raise NotPlain(v)
        else:
            raise NotPlain(v)
        if self.peek() in ("+", "?", "."):
            raise NotPlain("a sum")
        return out

    @staticmethod
    def unquote(s):
        return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m[1], m[1]), s[1:-1])

    def constants(self):
        """Learn every `const name = plain value`."""
        for i in range(len(self.t) - 3):
            if self.t[i][1] == "const" and self.t[i + 2][1] == "=":
                self.i = i + 3
                try:
                    self.known[self.t[i + 1][1]] = self.value()
                except (NotPlain, IndexError):
                    pass


def read():
    """All plain tests by id, each with the name of its suite, and the ids of all recorded results."""
    z = zipfile.ZipFile(ZIP)
    root = z.namelist()[0]
    text = lambda n: z.read(root + n).decode()
    shared = Reader(text("tests/lib/templates.mjs"), {})
    shared.constants()
    known = {k: v for k, v in shared.known.items() if k in SHARED}
    out = {}
    for n in z.namelist():
        if not re.fullmatch(re.escape(root) + r"tests/(?!index)[\w-]+\.mjs", n):
            continue
        r = Reader(z.read(n).decode(), known)
        r.constants()
        for i, (_, v, _) in enumerate(r.t):
            if v == "{" and i + 1 < len(r.t) and r.t[i + 1][1] == "name":
                r.i = i
                try:
                    t = r.value()
                except (NotPlain, IndexError):
                    continue
                if "requests" in t:
                    out[t["id"]] = t | {"suite": n.rsplit("/", 1)[1][:-4]}
    return out


if __name__ == "__main__":
    import collections
    import json
    tests = read()
    z = zipfile.ZipFile(ZIP)
    ids = set(json.loads(z.read(z.namelist()[0] + "results/nginx.json")))
    print(len(tests), "plain tests of", len(ids | set(tests)))
    print(collections.Counter(t["suite"] for t in tests.values()))
    print("left out", sorted(ids - set(tests)))
