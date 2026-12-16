"""Who may appear in an external query, and a check of what was actually sent.

Rule (DECISIONS #20): a person counts as living when there is no death record and the birth was
less than 100 years ago, or is unknown. An unknown birth is bounded by the children's births
(a parent is at least 12 years older than a child), the same bound the date checks use.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .dates import try_parse
from .gedcom import Node
from .names import fold
from .tree import Tree

LIVING_YEARS = 100


def is_living(p: Node, tree: Tree, today: date | None = None) -> bool:
    if p.first("DEAT") is not None:
        return False
    cutoff = (today or date.today()).year - LIVING_YEARS
    b = try_parse(p.get("BIRT.DATE"))
    if b is not None:
        return b.hi_year > cutoff
    kids = [try_parse(c.get("BIRT.DATE")) for c in tree.children_of(p)]
    kids = [k for k in kids if k is not None]
    if kids and min(k.hi_year for k in kids) - 12 <= cutoff:
        return False
    return True


@dataclass
class Marker:
    xref: str
    label: str
    patterns: list[re.Pattern]


def living_markers(tree: Tree, today: date | None = None) -> list[Marker]:
    """For each living person: given name + any surname (birth or married), in either order, and
    exact birth dates, as folded regexes."""
    out = []
    for p in tree.people:
        if not is_living(p, tree, today):
            continue
        n = tree.name_of(p)
        pats = []
        givens = [g for g in fold(n.given).split() if len(g) > 1]
        for s in [n.surname, *n.married]:
            s = fold(s)
            if not s:
                continue
            for g in givens:
                pats.append(re.compile(rf"\b{re.escape(g)}\b.{{0,40}}\b{re.escape(s)}\b"))
                pats.append(re.compile(rf"\b{re.escape(s)}\b.{{0,40}}\b{re.escape(g)}\b"))
        b = try_parse(p.get("BIRT.DATE"))
        if b is not None and b.exact:
            d = date.fromordinal(b.lo)
            for form in (d.isoformat(), f"{d.day:02d}.{d.month:02d}.{d.year}", f"{d.day}.{d.month}.{d.year}",
                         fold(p.get("BIRT.DATE"))):
                pats.append(re.compile(re.escape(fold(form))))
        out.append(Marker(p.xref, tree.label(p.xref), pats))
    return out


def check_text(text: str, markers: list[Marker]) -> list[str]:
    t = fold(text)
    return [m.label for m in markers if any(p.search(t) for p in m.patterns)]


def check_log(log: Path, markers: list[Marker]) -> tuple[list[str], list[str]]:
    """Scan research/log.md. Returns (breaches, notes):
    breaches = rows whose *query* (what was sent) mentions a living person, or whose person column
    names one on an external row; notes = rows where only the *result* (what came back) mentions
    one — not a breach, since nothing about them was sent."""
    hits, notes = [], []
    if not log.exists():
        return hits, notes
    living_ids = {m.xref.strip("@") for m in markers}
    for ln in log.read_text(encoding="utf-8").splitlines():
        if not ln.startswith("| ") or ln.startswith("| #") or ln.startswith("|---"):
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", ln)[1:-1]]
        if len(cells) < 7:
            continue
        person, query, result, external = cells[3], cells[4], cells[5], cells[6] in ("yes", "browser")
        who = check_text(query, markers)
        if external:
            ids = set(re.findall(r"I\d+", person))
            who += [m.label for m in markers if m.xref.strip("@") in ids & living_ids]
        if who:
            hits.append(f"{ln}\n    -> query sent about living: {', '.join(sorted(set(who)))}")
        elif check_text(result, markers):
            notes.append(f"row {cells[0]}: result text mentions {', '.join(check_text(result, markers))} "
                         "(came back, nothing sent)")
    return hits, notes


def queryable(tree: Tree, today: date | None = None) -> tuple[list[str], list[str]]:
    living, dead = [], []
    for p in tree.people:
        (living if is_living(p, tree, today) else dead).append(tree.label(p.xref))
    return dead, living
