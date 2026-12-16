"""Deterministic matching rule: a finding is linked to a person in the tree only when, besides
given name and surname, at least TWO independent facts agree and none contradicts.

Facts (each counts once): birth year, birth place, death year, death place, father's given
name, mother's given name (+ maiden surname), spouse's given name, marriage year, marriage place.
Contradictions (disqualify): birth/death years that cannot overlap (±YEAR_TOLERANCE),
father's or mother's given name that differs from the parent recorded in the tree.

The model's job is to extract claims from a record (finding JSON); this module decides.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
import hashlib
import json
import re
from pathlib import Path

from . import names
from .dates import try_parse, years_overlap
from .gedcom import Node
from .sources import append_concerns, create_source
from .tree import Tree

MIN_FACTS = 2
YEAR_TOLERANCE = 1


@dataclass
class Candidate:
    xref: str
    label: str
    facts: list[str] = field(default_factory=list)
    contradictions: list[str] = field(default_factory=list)

    @property
    def score(self) -> int:
        return len(self.facts)


@dataclass
class Decision:
    claim: dict
    status: str  # "link" | "candidate" | "no-match"
    best: Candidate | None
    others: list[Candidate]
    reason: str
    verdict: str = ""  # proposal id the match-verifier accepted


def _person_names(tree: Tree, indi: Node) -> tuple[str, list[str]]:
    n = tree.name_of(indi)
    return n.given, [s for s in [n.surname, *n.married] if s]


def _ev(node: Node, tag: str) -> tuple[str, str]:
    ev = node.first(tag)
    return (ev.get("DATE"), ev.get("PLAC")) if ev is not None else ("", "")


def _cmp_year(label: str, claim_date: str, tree_date: str, c: Candidate) -> None:
    a, b = try_parse(claim_date), try_parse(tree_date)
    if a and b:
        if years_overlap(a, b, YEAR_TOLERANCE):
            c.facts.append(f"{label} year {claim_date} ~ {tree_date}")
        else:
            c.contradictions.append(f"{label} year {claim_date} vs {tree_date}")


def _cmp_place(label: str, claim_place: str, tree_place: str, c: Candidate) -> None:
    if claim_place and tree_place and names.place_key(claim_place) == names.place_key(tree_place):
        c.facts.append(f"{label} place {claim_place} = {tree_place}")


def _cmp_parent(tree: Tree, indi: Node, role: str, want: dict, c: Candidate) -> None:
    if not want or not want.get("given"):
        return
    sex = "M" if role == "father" else "F"
    parents = [p for p in tree.parents_of(indi) if p.get("SEX") == sex]
    if not parents:
        return
    for p in parents:
        given, surnames = _person_names(tree, p)
        if names.same_given(want["given"], given):
            s = want.get("surname")
            if s and surnames and not any(names.same_surname(s, x) for x in surnames):
                c.contradictions.append(f"{role} surname {s} vs {'/'.join(surnames)}")
                return
            c.facts.append(f"{role} {want['given']}{' ' + s if s else ''} = {tree.name_of(p).full}")
            return
    c.contradictions.append(f"{role} {want['given']} vs {', '.join(tree.name_of(p).full for p in parents)}")


def _cmp_spouse(tree: Tree, indi: Node, claim: dict, c: Candidate) -> None:
    want = claim.get("spouse") or {}
    marr = claim.get("marriage") or {}
    for fam in tree.families_of(indi):
        other = next((tree.find(x) for x in (fam.get("HUSB"), fam.get("WIFE")) if x and x != indi.xref), None)
        if other is None:
            continue
        given, surnames = _person_names(tree, other)
        if want.get("given") and names.same_given(want["given"], given) and (
                not want.get("surname") or any(names.same_surname(want["surname"], s) for s in surnames)):
            c.facts.append(f"spouse {want['given']} = {tree.name_of(other).full}")
            d, p = _ev(fam, "MARR")
            _cmp_year("marriage", marr.get("date", ""), d, c)
            _cmp_place("marriage", marr.get("place", ""), p, c)
            return


def score(tree: Tree, indi: Node, claim: dict) -> Candidate | None:
    """None if the name does not match at all."""
    given, surnames = _person_names(tree, indi)
    if not names.same_given(claim.get("given", ""), given):
        return None
    cs = claim.get("surname", "")
    if cs and not any(names.same_surname(cs, s) for s in surnames):
        return None
    c = Candidate(indi.xref, tree.label(indi.xref))
    for key, tag in (("birth", "BIRT"), ("death", "DEAT")):
        ev = claim.get(key) or {}
        d, p = _ev(indi, tag)
        _cmp_year(key, ev.get("date", ""), d, c)
        _cmp_place(key, ev.get("place", ""), p, c)
    _cmp_parent(tree, indi, "father", claim.get("father") or {}, c)
    _cmp_parent(tree, indi, "mother", claim.get("mother") or {}, c)
    _cmp_spouse(tree, indi, claim, c)
    return c


def decide(tree: Tree, claim: dict) -> Decision:
    cands = [c for c in (score(tree, i, claim) for i in tree.people) if c is not None]
    if not claim.get("surname"):  # a given name alone is not even a lead; it needs a fact
        cands = [c for c in cands if c.facts]
    cands.sort(key=lambda c: (-int(not c.contradictions), -c.score))
    clean = [c for c in cands if not c.contradictions]
    strong = [c for c in clean if c.score >= MIN_FACTS]
    if len(strong) == 1:
        b = strong[0]
        return Decision(claim, "link", b, [c for c in cands if c is not b],
                        f"{b.score} independent facts: {'; '.join(b.facts)}")
    if len(strong) > 1:
        return Decision(claim, "candidate", strong[0], strong[1:],
                        f"ambiguous: {len(strong)} people in the tree meet the rule")
    if not cands:
        return Decision(claim, "no-match", None, [], "nobody in the tree has this name")
    b = clean[0] if clean else cands[0]
    if b.contradictions:
        why = "contradicts: " + "; ".join(b.contradictions)
    else:
        why = f"only {b.score} fact(s) beyond the name" + (f": {'; '.join(b.facts)}" if b.facts else "")
    return Decision(claim, "candidate", b, [c for c in cands if c is not b], why)


# --- research files -----------------------------------------------------------

def research_dir(root: Path) -> Path:
    return Path(root) / "research"


def append_candidate(root: Path, d: Decision, sid: str | None) -> None:
    p = research_dir(root) / "candidates.md"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("# Candidates (weak matches, not in the tree)\n\n"
                     "Each entry needs more evidence before it can be linked (rule: 2+ independent facts "
                     "beyond the name).\n", encoding="utf-8")
    cl = d.claim
    who = " ".join(x for x in (cl.get("given"), cl.get("surname")) if x)
    best = f"{d.best.label} (facts: {', '.join(d.best.facts) or 'none'})" if d.best else "—"
    entry = (f"\n## {date.today().isoformat()} — {who} ({cl.get('role', 'person')})\n\n"
             f"- Source: {sid or '—'}{' — ' + cl['page'] if cl.get('page') else ''}\n"
             f"- Best tree match: {best}\n"
             f"- Why not linked: {d.reason}\n"
             f"- Claim: `{_claim_summary(cl)}`\n")
    with p.open("a", encoding="utf-8") as f:
        f.write(entry)


def _claim_summary(cl: dict) -> str:
    parts = []
    for k in ("birth", "death", "marriage"):
        ev = cl.get(k) or {}
        if ev:
            parts.append(f"{k}: {ev.get('date', '?')} {ev.get('place', '')}".strip())
    for k in ("father", "mother", "spouse"):
        v = cl.get(k) or {}
        if v:
            parts.append(f"{k}: {v.get('given', '')} {v.get('surname', '')}".strip())
    return "; ".join(parts) or "name only"


def log_link(root: Path, d: Decision, sid: str) -> None:
    p = research_dir(root) / "links.md"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("# Links made by the matching rule\n\n"
                     "Written only after the match-verifier subagent accepted the proposal "
                     "(see research/verification.md).\n\n"
                     "| Date | Person | Source | Citation | Facts | Status |\n|---|---|---|---|---|---|\n",
                     encoding="utf-8")
    with p.open("a", encoding="utf-8") as f:
        f.write(f"| {date.today().isoformat()} | {d.best.label} | {sid} | {d.claim.get('page', '')} | "
                f"{'; '.join(d.best.facts)} | confirmed (match-verifier {d.verdict}) |\n")


# --- proposals and the match-verifier's verdicts ---------------------------------

VERDICTS = ("accept", "reject", "candidate")
VERDICT_HEADER = ("## Match verdicts (match-verifier)\n\n"
                  "One row per proposal printed by `ft match`. The proposal id is a hash of the evidence and the "
                  "person,\nso a verdict is void once the evidence changes. Append only; the last row for an id "
                  "counts.\n\n"
                  "| Date | Proposal | Person | Evidence | Verdict | Reason |\n|---|---|---|---|---|---|\n")
VERDICT_RE = re.compile(r"^\| *\d{4}-\d\d-\d\d *\| *`?([0-9a-f]{8})`? *\|[^|]*\|[^|]*\| *([a-z]+) *\| *(.*?) *\|$", re.M)


class VerdictMissing(ValueError):
    pass


def proposal_id(evidence: str, xref: str) -> str:
    return hashlib.sha256(f"{xref}\n{evidence}".encode()).hexdigest()[:8]


def evidence_of(finding: dict) -> str:
    """Text the proposal id is bound to: the source.md as read, or the canonical JSON."""
    return finding.get("evidence") or json.dumps(finding, ensure_ascii=False, sort_keys=True)


def read_verdicts(root: Path) -> dict[str, tuple[str, str]]:
    p = research_dir(root) / "verification.md"
    text = p.read_text(encoding="utf-8") if p.exists() else ""
    return {pid: (v, why) for pid, v, why in VERDICT_RE.findall(text) if v in VERDICTS}


def apply_finding(tree: Tree, root: Path, finding: dict, files: list[Path] | None = None,
                  in_place: str | None = None, conflicts: dict[str, str] | None = None) -> list[Decision]:
    """Decide every claim; create the source once if anything is linked or kept as candidate;
    cite strong matches in the tree, append weak ones to research/candidates.md.

    A strong match is written only with the match-verifier's `accept`; `reject` and `candidate`
    turn it into a candidate. If a verdict is missing nothing at all is written.
    in_place: source id whose folder already holds the checked source.md (research threads).
    conflicts: {proposal id: why}, matches contradicted by another source: never linked."""
    decisions = [decide(tree, cl) for cl in finding.get("claims", [])]
    verdicts, evidence = read_verdicts(root), evidence_of(finding)
    missing = []
    for d in decisions:
        if d.status != "link":
            continue
        pid = proposal_id(evidence, d.best.xref)
        verdict, why = verdicts.get(pid, (None, ""))
        if verdict is None:
            missing.append(f"{pid} ({d.best.label})")
        elif verdict != "accept":
            d.status, d.reason = "candidate", f"match-verifier {pid}: {verdict} — {why} (rule: {d.reason})"
            if verdict == "candidate" and pid in (conflicts or {}):
                d.reason = f"{conflicts[pid]}; {d.reason}"
        elif pid in (conflicts or {}):
            d.status, d.reason = "candidate", f"{conflicts[pid]} (match-verifier {pid}: accept; rule: {d.reason})"
        else:
            d.verdict = pid
    if missing:
        raise VerdictMissing("nothing written; no match-verifier verdict in research/verification.md for proposal "
                             + ", ".join(missing))
    meta = dict(finding.get("source") or {})
    reading = "schema" in meta
    sid = None if reading else meta.get("id")
    if sid and tree.find(f"@{sid}@") is None:
        sid = None
    if not sid and meta and any(d.status != "no-match" for d in decisions):
        sid = create_source(tree, root, meta, files, finding.get("claims"), finding.get("sections"), in_place)
    for d in decisions:
        if d.status == "link":
            target, event = d.best.xref, (d.claim.get("event") or "").upper() or None
            if event in ("MARR", "DIV"):
                fam = _family_with_spouse(tree, tree.find(target), d.claim.get("spouse") or {})
                target, event = (fam.xref, event) if fam is not None else (target, None)
            tree.cite(sid, target, event=event, page=d.claim.get("page", ""), quay=d.claim.get("quay"))
            log_link(root, d, sid)
            append_concerns(root, sid, f"{d.best.label} — {d.claim.get('role', 'person')}; {d.reason}")
        elif d.status == "candidate":
            append_candidate(root, d, sid)
            if sid:
                append_concerns(root, sid, f"candidate only: {d.claim.get('given', '')} "
                                           f"{d.claim.get('surname', '')} — {d.reason}")
    return decisions


def _family_with_spouse(tree: Tree, indi: Node, spouse: dict) -> Node | None:
    for fam in tree.families_of(indi):
        other = next((tree.find(x) for x in (fam.get("HUSB"), fam.get("WIFE")) if x and x != indi.xref), None)
        if other is not None and names.same_given(spouse.get("given", ""), tree.name_of(other).given):
            return fam
    return None


def reject_link(tree: Tree, root: Path, sid: str, person: str, reason: str) -> int:
    """Undo a link after failed verification: remove citations, mark links.md, add to candidates."""
    n = tree.uncite(sid, person)
    p = research_dir(root) / "links.md"
    label = tree.label(person)
    if p.exists():
        lines = p.read_text(encoding="utf-8").splitlines()
        lines = [re.sub(r"\| (?:unverified|confirmed[^|]*) \|$", "| rejected |", ln) if (f"| {label} |" in ln and f"| {sid} |" in ln)
                 else ln for ln in lines]
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    d = Decision({"given": "", "surname": label, "role": "rejected link"}, "candidate", None, [],
                 f"verification rejected the link: {reason}")
    append_candidate(root, d, sid)
    return n


def confirm_link(tree: Tree, root: Path, sid: str, person: str) -> bool:
    """Mark a link as confirmed by the verification subagent."""
    p = research_dir(root) / "links.md"
    if not p.exists():
        return False
    label = tree.label(person)
    lines = p.read_text(encoding="utf-8").splitlines()
    hit = False
    for i, ln in enumerate(lines):
        if f"| {label} |" in ln and f"| {sid} |" in ln and "| unverified |" in ln:
            lines[i] = ln.replace("| unverified |", "| confirmed |")
            hit = True
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return hit


LOG_HEADER = ("# Search log\n\nEvery search, including those that found nothing. `External` = yes: the query "
              "left this machine (counts against the cap); `browser` = built-in browser action (own limit per "
              "session).\n\n"
              "| # | Date | Tool | Person | Query | Result | External |\n|---|---|---|---|---|---|---|\n")
DEFAULT_CAP = 60
BROWSER_CAP = 40  # built-in browser actions per research session
SESSION_TOOL = "session start"


class CapReached(ValueError):
    pass


def count_external(root: Path) -> int:
    p = research_dir(root) / "log.md"
    if not p.exists():
        return 0
    return sum(1 for ln in p.read_text(encoding="utf-8").splitlines()
               if ln.startswith("| ") and ln.rstrip().endswith("| yes |"))


def count_session(root: Path, mark: str) -> int:
    """Rows marked `mark` (yes | browser) since the last `session start` row (all if there is none)."""
    p = research_dir(root) / "log.md"
    n = 0
    for ln in p.read_text(encoding="utf-8").splitlines() if p.exists() else []:
        if re.match(rf"\| \d+ \| [\d-]+ \| {SESSION_TOOL} \|", ln):
            n = 0
        elif ln.startswith("| ") and ln.rstrip().endswith(f"| {mark} |"):
            n += 1
    return n


def log_search(root: Path, tool: str, query: str, result: str, person: str = "",
               external: bool = False, cap: int | None = None, browser: bool = False,
               path: Path | None = None) -> int:
    """Append to research/log.md — negative results included, so nobody repeats a search.
    Returns the row number. Queries are capped per session (default 60 external, 40 browser) here
    and, before they are sent, by `ft ratelimit`. A thread's own log (`path`) has no cap of its own."""
    p = path or research_dir(root) / "log.md"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(LOG_HEADER, encoding="utf-8")
    cap = DEFAULT_CAP if cap is None else cap
    if path is None and external and count_session(root, "yes") >= cap:
        raise CapReached(f"external query cap reached ({cap} per session); not logged — stop searching")
    if path is None and browser and count_session(root, "browser") >= BROWSER_CAP:
        raise CapReached(f"browser action limit reached ({BROWSER_CAP} per session); not logged — stop browsing")
    rows = sum(1 for ln in p.read_text(encoding="utf-8").splitlines()
               if ln.startswith("| ") and not ln.startswith("| #"))
    cell = lambda s: s.replace("|", "\\|").replace("\n", " ")  # noqa: E731
    with p.open("a", encoding="utf-8") as f:
        f.write(f"| {rows + 1} | {date.today().isoformat()} | {cell(tool)} | {cell(person)} | {cell(query)} "
                f"| {cell(result)} | {'browser' if browser else 'yes' if external else 'no'} |\n")
    return rows + 1
