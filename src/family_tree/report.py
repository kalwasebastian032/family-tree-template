"""Tree summary and gap analysis (what is missing, whom to ask about what)."""

from __future__ import annotations

from datetime import date

from .dates import try_parse
from .gedcom import Node
from .tree import Tree

APPROX_PREFIXES = ("ABT", "BEF", "AFT", "BET", "EST", "CAL", "FROM", "TO")


def generations(tree: Tree) -> dict[str, int]:
    """Generation number per person, 1 = the oldest generation in the tree.

    Constraints solved by iteration: partners share a generation, children are one below their
    parents. Levels only grow, so inconsistent data cannot loop forever (capped)."""
    gen = {p.xref: 1 for p in tree.people}
    for _ in range(4 * len(gen) + 4):
        changed = False
        for fam in tree.families:
            partners = [x for x in (fam.get("HUSB"), fam.get("WIFE")) if x in gen]
            kids = [c.value for c in fam.all("CHIL") if c.value in gen]
            top = max([gen[x] for x in partners] + [gen[k] - 1 for k in kids], default=1)
            for x in partners:
                if gen[x] < top:
                    gen[x], changed = top, True
            for k in kids:
                if gen[k] < top + 1:
                    gen[k], changed = top + 1, True
        if not changed:
            break
    low = min(gen.values(), default=1)
    return {k: v - low + 1 for k, v in gen.items()}


def _years(indi: Node) -> str:
    b, d = indi.get("BIRT.DATE"), indi.get("DEAT.DATE")
    parts = []
    if b:
        parts.append(f"* {b}")
    if d or indi.first("DEAT") is not None:
        parts.append(f"† {d or 'date unknown'}")
    return ", ".join(parts) or "dates unknown"


def summary(tree: Tree) -> str:
    gen = generations(tree)
    lines = [f"People: {len(tree.people)}, families: {len(tree.families)}, sources: {len(tree.sources)}",
             f"Generations: {max(gen.values(), default=0)} (1 = oldest)", ""]
    for level in sorted(set(gen.values())):
        lines.append(f"Generation {level}:")
        for p in tree.people:
            if gen[p.xref] != level:
                continue
            n = tree.name_of(p)
            married = f" (married name: {', '.join(n.married)})" if n.married else ""
            nsrc = len(tree.citations_of(p))
            lines.append(f"  {p.xref} {n.full}{married} — {_years(p)} — sources: {nsrc}")
    gaps_by = person_gaps(tree)
    missing = sum(len(v) for v in gaps_by.values())
    lines += ["", f"Missing data points: {missing} (run `ft gaps` for details)"]
    return "\n".join(lines)


def person_gaps(tree: Tree) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for p in tree.people:
        gaps = []
        n = tree.name_of(p)
        if not n.given:
            gaps.append("given name")
        if not n.surname:
            gaps.append("surname" + (" (maiden name)" if p.get("SEX") == "F" else ""))
        if p.get("SEX") not in ("M", "F"):
            gaps.append("sex")
        b = p.first("BIRT")
        if b is None or not b.get("DATE"):
            gaps.append("birth date")
        elif b.get("DATE").startswith(APPROX_PREFIXES) or try_parse(b.get("DATE")) and not try_parse(b.get("DATE")).exact:
            gaps.append(f"exact birth date (now {b.get('DATE')})")
        if b is None or not b.get("PLAC"):
            gaps.append("birth place")
        d = p.first("DEAT")
        if d is not None:
            if not d.get("DATE"):
                gaps.append("death date")
            if not d.get("PLAC"):
                gaps.append("death place")
        parents = tree.parents_of(p)
        if not any(x.get("SEX") == "M" for x in parents):
            gaps.append("father")
        if not any(x.get("SEX") == "F" for x in parents):
            gaps.append("mother")
        for fam in tree.families_of(p):
            if fam.get("HUSB") and fam.get("WIFE"):
                m = fam.first("MARR")
                if m is None or not m.get("DATE"):
                    sp = next(tree.find(x) for x in (fam.get("HUSB"), fam.get("WIFE")) if x != p.xref)
                    gaps.append(f"marriage date with {tree.name_of(sp).full}")
        if not tree.citations_of(p):
            gaps.append("any source")
        if gaps:
            out[p.xref] = gaps
    return out


def gaps_report(tree: Tree) -> str:
    """Gaps per person plus who could know (living relatives = people with no death record,
    closest generation first)."""
    gen = generations(tree)
    gaps = person_gaps(tree)
    lines = []
    for p in sorted(tree.people, key=lambda x: (-gen[x.xref], int(x.xref.strip('@I')))):
        if p.xref not in gaps:
            continue
        lines.append(f"{tree.label(p.xref)} [generation {gen[p.xref]}]: " + ", ".join(gaps[p.xref]))
        ask = _who_to_ask(tree, p, gen)
        if ask:
            lines.append(f"    ask: {ask}")
    if not lines:
        return "No gaps found."
    return "\n".join(lines)


def _who_to_ask(tree: Tree, p: Node, gen: dict[str, int]) -> str:
    """Possibly living relatives closest to the person: descendants and spouses without DEAT."""
    seen, queue, found = {p.xref}, [p], []
    while queue and len(found) < 3:
        cur = queue.pop(0)
        siblings = [c for par in tree.parents_of(cur) for c in tree.children_of(par)]
        for nxt in tree.children_of(cur) + tree.spouses_of(cur) + siblings:
            if nxt.xref in seen:
                continue
            seen.add(nxt.xref)
            queue.append(nxt)
            if plausibly_living(nxt, tree) and nxt is not p:
                found.append(tree.label(nxt.xref))
    if plausibly_living(p, tree):
        found.insert(0, f"{tree.label(p.xref)} themself (if living)")
    return "; ".join(found[:3])


def plausibly_living(p: Node, tree: Tree | None = None) -> bool:
    """No death recorded and possibly born less than 105 years ago. Without a birth date, the
    birth is bounded by the children's births (parent at least 12 years older)."""
    if p.first("DEAT") is not None:
        return False
    limit = date.today().year - 105
    b = try_parse(p.get("BIRT.DATE"))
    if b is not None:
        return b.hi_year >= limit
    if tree is not None:
        kids = [try_parse(c.get("BIRT.DATE")) for c in tree.children_of(p)]
        kids = [k for k in kids if k is not None]
        if kids and min(k.hi_year for k in kids) - 12 < limit:
            return False
    return True
