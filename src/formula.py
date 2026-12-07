"""Parser e valutatore delle formule delle moderator properties (grammatica di prompts/generate_properties.md).

  formula := term | formula OR term
  term    := factor | term AND factor
  factor  := NOT factor | "(" formula ")" | atom
  atom    := <room>.<device>.<attribute> <op> <value> | TIME_IN("HH:MM", "HH:MM")

La formula F descrive la situazione VIETATA: se F è vera in uno stato, la proprietà è violata.

AST (tuple):
  ("or", [nodi]) | ("and", [nodi]) | ("not", nodo)
  ("atom", "room.device.attr", op, valore)        valore: str oppure int
  ("time", inizio_minuti, fine_minuti)            inizio incluso, fine esclusa, può passare la mezzanotte
"""
from __future__ import annotations

import json
import re
from typing import Any, Iterator

Node = tuple

_TOKEN = re.compile(r"""\s*(?:
      (?P<time>TIME_IN\(\s*"(?P<h1>\d{2}):(?P<m1>\d{2})"\s*,\s*"(?P<h2>\d{2}):(?P<m2>\d{2})"\s*\))
    | (?P<kw>AND|OR|NOT)\b
    | (?P<par>[()])
    | (?P<var>[A-Za-z_]\w*\.[A-Za-z_]\w*\.[A-Za-z_]\w*)
    | (?P<op>==|!=|<=|>=|<|>)
    | (?P<str>"[^"]*")
    | (?P<int>-?\d+)
)""", re.VERBOSE)

_OPS = {
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
}


def _tokenize(formula: str) -> list[tuple[str, Any]]:
    tokens: list[tuple[str, Any]] = []
    pos = 0
    while pos < len(formula):
        if formula[pos:].strip() == "":
            break
        m = _TOKEN.match(formula, pos)
        if not m or m.end() == pos:
            raise ValueError(f"token non riconosciuto alla posizione {pos}: {formula[pos:pos + 25]!r}")
        pos = m.end()
        if m.group("time"):
            h1, m1, h2, m2 = (int(m.group(g)) for g in ("h1", "m1", "h2", "m2"))
            if not (h1 < 24 and h2 < 24 and m1 < 60 and m2 < 60):
                raise ValueError(f"orario non valido in {m.group('time')}")
            tokens.append(("time", (h1 * 60 + m1, h2 * 60 + m2)))
        elif m.group("kw"):
            tokens.append((m.group("kw"), None))
        elif m.group("par"):
            tokens.append((m.group("par"), None))
        elif m.group("var"):
            tokens.append(("var", m.group("var")))
        elif m.group("op"):
            tokens.append(("op", m.group("op")))
        elif m.group("str"):
            tokens.append(("value", m.group("str")[1:-1]))
        else:
            tokens.append(("value", int(m.group("int"))))
    return tokens


class _Parser:
    def __init__(self, tokens: list[tuple[str, Any]]):
        self.tokens = tokens
        self.i = 0

    def peek(self) -> str | None:
        return self.tokens[self.i][0] if self.i < len(self.tokens) else None

    def take(self, kind: str) -> Any:
        if self.peek() != kind:
            found = self.peek() or "fine della formula"
            raise ValueError(f"atteso {kind}, trovato {found} (token n. {self.i + 1})")
        value = self.tokens[self.i][1]
        self.i += 1
        return value

    def formula(self) -> Node:
        terms = [self.term()]
        while self.peek() == "OR":
            self.take("OR")
            terms.append(self.term())
        return terms[0] if len(terms) == 1 else ("or", terms)

    def term(self) -> Node:
        factors = [self.factor()]
        while self.peek() == "AND":
            self.take("AND")
            factors.append(self.factor())
        return factors[0] if len(factors) == 1 else ("and", factors)

    def factor(self) -> Node:
        kind = self.peek()
        if kind == "NOT":
            self.take("NOT")
            return ("not", self.factor())
        if kind == "(":
            self.take("(")
            node = self.formula()
            self.take(")")
            return node
        if kind == "time":
            start, end = self.take("time")
            return ("time", start, end)
        var = self.take("var")
        op = self.take("op")
        value = self.take("value")
        return ("atom", var, op, value)


def parse(formula: str) -> Node:
    """Formula -> AST. Solleva ValueError se la formula non rispetta la grammatica."""
    parser = _Parser(_tokenize(formula))
    node = parser.formula()
    if parser.peek() is not None:
        raise ValueError(f"token in eccesso: {parser.peek()} (token n. {parser.i + 1})")
    return node


def walk(node: Node) -> Iterator[Node]:
    """Tutti gli atomi (di stato e di tempo) nell'ordine in cui compaiono."""
    if node[0] in ("atom", "time"):
        yield node
    elif node[0] == "not":
        yield from walk(node[1])
    else:
        for child in node[1]:
            yield from walk(child)


def state_atoms(node: Node) -> list[Node]:
    return [n for n in walk(node) if n[0] == "atom"]


def time_atoms(node: Node) -> list[Node]:
    return [n for n in walk(node) if n[0] == "time"]


def variables(node: Node) -> list[str]:
    """Variabili di stato distinte, nell'ordine di prima apparizione."""
    return list(dict.fromkeys(a[1] for a in state_atoms(node)))


def in_window(minute: int, start: int, end: int) -> bool:
    if start <= end:
        return start <= minute < end
    return minute >= start or minute < end  # finestra a cavallo della mezzanotte


def eval_atom(node: Node, state: dict[str, Any], minute: int | None = None) -> bool:
    if node[0] == "time":
        if minute is None:
            raise ValueError("la formula contiene TIME_IN ma non è stato dato l'orario")
        return in_window(minute, node[1], node[2])
    _, var, op, value = node
    current = state[var]
    if op in ("<", "<=", ">", ">=") and not (isinstance(current, int) and isinstance(value, int)):
        raise ValueError(f"operatore {op} su valore non numerico: {var}")
    return _OPS[op](current, value)


def evaluate(node: Node, state: dict[str, Any], minute: int | None = None) -> bool:
    """True se la situazione vietata F vale nello stato dato (cioè la proprietà è violata)."""
    kind = node[0]
    if kind == "or":
        return any(evaluate(c, state, minute) for c in node[1])
    if kind == "and":
        return all(evaluate(c, state, minute) for c in node[1])
    if kind == "not":
        return not evaluate(node[1], state, minute)
    return eval_atom(node, state, minute)


def atom_text(node: Node) -> str:
    if node[0] == "time":
        return f'TIME_IN("{fmt_time(node[1])}", "{fmt_time(node[2])}")'
    return f"{node[1]} {node[2]} {json.dumps(node[3])}"


def fmt_time(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"
