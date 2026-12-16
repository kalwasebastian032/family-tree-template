"""Minimal, deterministic GEDCOM 5.5.1 line model: parse text into a tree of nodes and write it back.

Only what this project needs: levels, optional xref, tag, value, CONT/CONC folding.
Files are always written as UTF-8 with LF line endings so diffs stay readable.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

LINE_RE = re.compile(r"^(\d+) (?:(@[^@ ]+@) )?([A-Za-z0-9_]+)(?: (.*))?$")
MAX_LINE_VALUE = 200  # GEDCOM 5.5.1 limits a line to 255 chars; fold long values with CONC


class GedcomSyntaxError(ValueError):
    def __init__(self, lineno: int, message: str):
        super().__init__(f"line {lineno}: {message}")
        self.lineno = lineno


@dataclass
class Node:
    tag: str
    value: str = ""
    xref: str | None = None
    children: list[Node] = field(default_factory=list)

    # --- navigation -------------------------------------------------------
    def first(self, tag: str) -> Node | None:
        return next((c for c in self.children if c.tag == tag), None)

    def all(self, tag: str) -> list[Node]:
        return [c for c in self.children if c.tag == tag]

    def get(self, path: str, default: str = "") -> str:
        """Value at a dotted path, e.g. 'BIRT.DATE'."""
        node: Node | None = self
        for part in path.split("."):
            node = node.first(part) if node else None
        return node.text if node else default

    @property
    def text(self) -> str:
        """Value with CONT/CONC continuation lines joined."""
        out = self.value
        for c in self.children:
            if c.tag == "CONT":
                out += "\n" + c.value
            elif c.tag == "CONC":
                out += c.value
        return out

    # --- mutation -----------------------------------------------------------
    def add(self, tag: str, value: str = "", index: int | None = None) -> Node:
        node = Node(tag, "")
        node.set_text(value)
        if index is None:
            self.children.append(node)
        else:
            self.children.insert(index, node)
        return node

    def set(self, tag: str, value: str) -> Node:
        """Set the first child with `tag` (create it if missing)."""
        node = self.first(tag)
        if node is None:
            return self.add(tag, value)
        node.set_text(value)
        return node

    def remove(self, tag: str, value: str | None = None) -> int:
        before = len(self.children)
        self.children = [c for c in self.children if not (c.tag == tag and (value is None or c.value == value))]
        return before - len(self.children)

    def set_text(self, text: str) -> None:
        self.children = [c for c in self.children if c.tag not in ("CONT", "CONC")]
        lines = text.split("\n")
        first, rest = lines[0], lines[1:]
        self.value, extra = _fold(first)
        conts: list[Node] = [Node("CONC", v) for v in extra]
        for line in rest:
            head, more = _fold(line)
            conts.append(Node("CONT", head))
            conts.extend(Node("CONC", v) for v in more)
        self.children = conts + self.children


def _fold(value: str) -> tuple[str, list[str]]:
    if len(value) <= MAX_LINE_VALUE:
        return value, []
    parts = []
    while len(value) > MAX_LINE_VALUE:
        cut = MAX_LINE_VALUE
        # never split right before/after a space (CONC must not start or end with one)
        while cut > 1 and (value[cut - 1] == " " or value[cut] == " "):
            cut -= 1
        parts.append(value[:cut])
        value = value[cut:]
    parts.append(value)
    return parts[0], parts[1:]


def parse(text: str) -> list[Node]:
    """Parse GEDCOM text into top-level records. Raises GedcomSyntaxError."""
    if text.startswith("﻿"):
        text = text[1:]
    roots: list[Node] = []
    stack: list[Node] = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip():
            continue
        m = LINE_RE.match(raw.lstrip())
        if not m:
            raise GedcomSyntaxError(lineno, f"malformed line: {raw!r}")
        level, xref, tag, value = int(m.group(1)), m.group(2), m.group(3), m.group(4) or ""
        if level > len(stack):
            raise GedcomSyntaxError(lineno, f"level jumps from {len(stack) - 1} to {level}")
        node = Node(tag, value, xref)
        del stack[level:]
        if level == 0:
            roots.append(node)
        else:
            stack[-1].children.append(node)
        stack.append(node)
    return roots


def dumps(records: list[Node]) -> str:
    out: list[str] = []

    def emit(node: Node, level: int) -> None:
        parts = [str(level)]
        if node.xref:
            parts.append(node.xref)
        parts.append(node.tag)
        line = " ".join(parts)
        if node.value != "":
            line += " " + node.value
        out.append(line)
        for c in node.children:
            emit(c, level + 1)

    for r in records:
        emit(r, 0)
    return "\n".join(out) + "\n"


def load(path: str | Path) -> list[Node]:
    return parse(Path(path).read_text(encoding="utf-8"))


def save(records: list[Node], path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(dumps(records), encoding="utf-8", newline="\n")
