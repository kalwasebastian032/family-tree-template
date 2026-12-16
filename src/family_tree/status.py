"""`ft status`: where the research stands, in at most 25 lines (SessionStart hook, family-next)."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from . import threads
from .match import research_dir
from .report import generations, person_gaps
from .research import list_inbox, list_requests
from .tree import Tree

MAX_LINES = 25
MAX_THREADS = 8
WIDTH = 220
CANDIDATE_RE = re.compile(r"^## \d{4}-\d\d-\d\d — (.+?) \([^)]*\)\n\n- Source: (S\d+).*\n- Best tree match: .*?\((@I\d+@)\)", re.M)


def waiting_candidates(tree: Tree, root: Path) -> list[str]:
    """Candidate entries whose source is still not cited on the person they may concern."""
    p = research_dir(root) / "candidates.md"
    out = []
    for who, sid, xref in CANDIDATE_RE.findall(p.read_text(encoding="utf-8") if p.exists() else ""):
        indi = tree.find(xref)
        if indi is not None and f"@{sid}@" not in tree.citations_of(indi):
            out.append(f"{who} {sid}→{xref.strip('@')}")
    return list(dict.fromkeys(out))


def unverified_links(root: Path) -> list[str]:
    p = research_dir(root) / "links.md"
    rows = [ln.split(" | ") for ln in (p.read_text(encoding="utf-8").splitlines() if p.exists() else [])
            if ln.rstrip().endswith("| unverified |")]
    return [f"{r[1]} {r[2]}" for r in rows]


def _some(items: list[str], n: int) -> str:
    return "; ".join(items[:n]) + (f"; +{len(items) - n} more" if len(items) > n else "")


def status(tree: Tree, root: Path) -> str:
    ts = threads.all_threads(root)
    active = sorted((t for t in ts if t.status == "open"), key=lambda t: t.last_activity, reverse=True)
    count = {s: sum(t.status == s for t in ts) for s in threads.STATUSES}
    gaps, gen = person_gaps(tree), generations(tree)
    lines = [f"family-tree status, {date.today().isoformat()}",
             f"Tree: {len(tree.people)} people, {len(tree.families)} families, {len(tree.sources)} sources; "
             f"{sum(map(len, gaps.values()))} missing data points"]
    inbox = [f"{name} ({', '.join(files[:3])}{', …' if len(files) > 3 else ''})" for name, files in list_inbox(root)]
    lines.append(f"INBOX: {len(inbox)} new — process first (family-inbox): {_some(inbox, 4)}" if inbox
                 else "Inbox: empty")
    lines.append("Threads: " + ", ".join(f"{n} {s}" for s, n in count.items()))
    shown = MAX_THREADS if len(active) <= MAX_THREADS else MAX_THREADS - 1
    for t in active[:shown]:
        lines.append(f"- [open] {t.id} ({', '.join(t.persons)}; last {t.last_activity}): next: {t.next_step}")
        lines.append(f"    may unlock: {t.unlocks}")
    if active[shown:]:
        lines.append(f"- [open] also: {', '.join(t.id for t in active[shown:])}")
    for s in ("waiting-for-user", "blocked"):
        ids = [f"{t.id} ({', '.join(t.requests)})" if t.requests else t.id for t in ts if t.status == s]
        if ids:
            lines.append(f"- [{s}] {', '.join(ids)}")
    open_requests = [rid for rid, state, _ in list_requests(root) if state == "open"]
    lines.append(f"Requests waiting for you: {len(open_requests)}" + (f" ({', '.join(open_requests)})" if open_requests
                                                                       else ""))
    unread, judge = threads.pending(tree, root, [t.id for t in ts])
    check = ([f"{len(unread)} source(s) to read"] if unread else []) + (
        [f"{len(judge)} proposal(s) without a verdict"] if judge else []) + [
        f"unverified link {x}" for x in unverified_links(root)]
    lines.append("To verify: " + (_some(check, 4) or "nothing"))
    cand = waiting_candidates(tree, root)
    lines.append(f"Candidates waiting for more evidence: {len(cand)}" + (f" ({_some(cand, 3)})" if cand else ""))
    covered = {x for t in ts for x in t.persons}
    loose = sorted((x for x in gaps if x.strip("@") not in covered), key=lambda x: (gen[x], x))
    lines.append("Gaps in no thread: " + (_some([f"{tree.label(x)}: {', '.join(gaps[x][:2])}" for x in loose], 2)
                                          or "none"))
    return "\n".join(ln if len(ln) <= WIDTH else ln[:WIDTH - 1] + "…" for ln in lines[:MAX_LINES])
