"""Deterministic skeleton of the research plan: which acts should exist for each person, the
likely year range, and who holds them by the Polish custody rule (USC keeps births for 100 years,
marriages and deaths for 80; older books are in state or church archives).

The model completes only the archive-era rows (archive, parish, scans/index online, language).
"""

from __future__ import annotations

from datetime import date

from .dates import DateRange, try_parse
from .privacy import is_living
from .tree import Tree

USC_YEARS = {"BIRT": 100, "MARR": 80, "DEAT": 80}
EVENT_NAME = {"BIRT": "birth", "MARR": "marriage", "DEAT": "death"}


def language(lo: int, hi: int) -> str:
    """Language of civil-religious acts in the Kingdom of Poland (Russian partition)."""
    def one(y: int) -> str:
        return "pl" if y < 1868 else ("ru (Cyrillic)" if y <= 1917 else "pl")
    a, b = one(lo), one(hi)
    return a if a == b else f"{a} / {b}"


def custodian(event: str, lo: int | None, hi: int | None, today: int) -> tuple[str, str]:
    """(custodian, available online) for a year range."""
    if lo is None:
        return "unknown (no date)", "unknown"
    cutoff = today - USC_YEARS[event]  # events in or before this year have left the USC
    if lo > cutoff:
        return f"USC (< {USC_YEARS[event]} years)", "not available online"
    if hi <= cutoff:
        return "archive (state or church)", "to check"
    return f"USC or archive (range crosses {cutoff})", "to check"


def _range(r: DateRange | None) -> tuple[int | None, int | None]:
    return (r.lo_year, r.hi_year) if r else (None, None)


def estimate_birth(tree: Tree, p) -> tuple[int | None, int | None, str]:
    b = try_parse(p.get("BIRT.DATE"))
    if b:
        return b.lo_year, b.hi_year, p.get("BIRT.DATE")
    kids = [try_parse(c.get("BIRT.DATE")) for c in tree.children_of(p)]
    kids = [k for k in kids if k]
    if kids:
        first = min(k.lo_year for k in kids)
        return first - 45, min(k.hi_year for k in kids) - 15, "estimated from children (parent 15–45)"
    return None, None, "unknown"


def skeleton(tree: Tree, today: date | None = None) -> list[dict]:
    year = (today or date.today()).year
    rows = []
    for p in sorted(tree.people, key=lambda x: int(x.xref.strip("@I"))):
        who = tree.label(p.xref)
        living = is_living(p, tree, today)
        lo, hi, how = estimate_birth(tree, p)
        events = [("BIRT", lo, hi, how, p.get("BIRT.PLAC"))]
        for fam in tree.families_of(p, "FAMS"):
            m = try_parse(fam.get("MARR.DATE"))
            if m:
                mlo, mhi, mhow = m.lo_year, m.hi_year, fam.get("MARR.DATE")
            else:
                kids = [try_parse(c.get("BIRT.DATE")) for c in tree.children_of(p)]
                kids = [k for k in kids if k]
                if kids:
                    mlo, mhi = min(k.lo_year for k in kids) - 25, min(k.hi_year for k in kids)
                    mhow = "estimated from first child (0–25 years before)"
                else:
                    mlo, mhi, mhow = None, None, "unknown"
                # nobody marries before 16: bound by the partners' known births
                births = [try_parse(tree.find(x).get("BIRT.DATE")) for x in (fam.get("HUSB"), fam.get("WIFE"))
                          if x and tree.find(x) is not None]
                births = [b for b in births if b]
                if mlo is not None and births:
                    mlo = max(mlo, max(b.lo_year for b in births) + 16)
                    mhi = max(mhi, mlo)
                    mhow += "; not before both partners were 16"
            events.append(("MARR", mlo, mhi, mhow, fam.get("MARR.PLAC") + f" [{fam.xref}]"))
        d = try_parse(p.get("DEAT.DATE"))
        if p.first("DEAT") is not None or not living:
            dlo, dhi = _range(d)
            events.append(("DEAT", dlo, dhi, p.get("DEAT.DATE") or "unknown", p.get("DEAT.PLAC")))
        for ev, elo, ehi, ehow, place in events:
            cust, online = custodian(ev, elo, ehi, year)
            rows.append({
                "person": who, "living": living, "event": EVENT_NAME[ev],
                "years": "?" if elo is None else (str(elo) if elo == ehi else f"{elo}–{ehi}"),
                "basis": ehow, "place": place or "?", "custodian": cust, "online": online,
                "language": "?" if elo is None else language(elo, ehi),
            })
    return rows


def render_markdown(rows: list[dict]) -> str:
    head = ("| Person | Living? | Act | Years | Basis | Place (as recorded) | Custodian (100/80-year rule) "
            "| Available online | Language |\n|---|---|---|---|---|---|---|---|---|\n")
    body = "".join(
        f"| {r['person']} | {'yes' if r['living'] else 'no'} | {r['event']} | {r['years']} | {r['basis']} "
        f"| {r['place']} | {r['custodian']} | {r['online']} | {r['language']} |\n" for r in rows)
    return head + body
