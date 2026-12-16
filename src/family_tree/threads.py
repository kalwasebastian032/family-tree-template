"""Research threads: research/threads/<id>/, one folder per line of research.

thread.md     goal, people, status, next steps, findings (main session)
proposals.md  evidence gathered and the links it would make   \\
requests.md   things only the user can fetch                    > written by whoever researches
log.md        every search, same columns as research/log.md   /

A researcher (main session or branch-researcher subagent) writes only here and to the source
folders reserved with `new_source`. `integrate` is the single way from a thread into the shared
files and the tree: verdicts, conflicts between threads, links, log, requests.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from . import names
from .dates import try_parse, years_overlap
from .match import (LOG_HEADER, YEAR_TOLERANCE, VerdictMissing, apply_finding, decide, evidence_of, log_search,
                    proposal_id, read_verdicts, research_dir, score)
from .research import add_request, list_requests, load_finding, requests_path
from .sources import reserve_source, source_dir
from .tree import Tree

STATUSES = ("open", "waiting-for-user", "blocked", "done")
KEYS = ("id", "title", "status", "persons", "requests", "last_activity", "unlocks")
SECTIONS = ("Goal", "Next steps", "Linked entries", "Findings")
ID_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")

PROPOSALS_HEADER = ("# Proposals\n\nWritten by `ft thread new-source` and `ft thread propose`, settled by `ft thread "
                    "integrate`. Rule = what the two-fact\nrule says; Status = unread | pending | linked | candidate | "
                    "conflict | no-match.\n\n"
                    "| Evidence | Citation | Claim | Person | Proposal | Rule | Status | Note |\n"
                    "|---|---|---|---|---|---|---|---|\n")
REQUESTS_HEADER = ("# Requests of this thread\n\nCopied to research/REQUESTS.md by `ft thread integrate`, which "
                   "gives each its R number.\n\n")
REQUEST_FIELDS = {"person": "Person", "why": "Why", "url": "Where", "how": "How to search",
                  "look_for": "What to look for"}
MERGED_RE = re.compile(r"^<!-- merged through row (\d+) on [\d-]+ -->$", re.M)


# --- thread.md ------------------------------------------------------------------

@dataclass
class Thread:
    meta: dict
    sections: dict[str, str]
    path: Path

    def __getattr__(self, key):
        if key in KEYS:
            return self.meta[key]
        raise AttributeError(key)

    @property
    def next_step(self) -> str:
        """First item of Next steps, on one line."""
        m = re.search(r"^(?:[-*]|\d+\.) +(.+(?:\n +\S.*)*)", self.sections.get("Next steps", ""), re.M)
        return " ".join(m.group(1).split()) if m else ""


def threads_dir(root: Path) -> Path:
    return research_dir(root) / "threads"


def thread_dir(root: Path, tid: str) -> Path:
    d = threads_dir(root) / tid
    if not ID_RE.fullmatch(tid) or not (d / "thread.md").is_file():
        raise ValueError(f"no thread {tid!r} (see `ft thread list`)")
    return d


def load(path: Path) -> Thread:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    if not m:
        raise ValueError(f"{path}: no front matter")
    meta = {}
    for ln in m.group(1).splitlines():
        key, _, value = ln.partition(": ")
        try:
            meta[key] = json.loads(value)
        except ValueError as e:
            raise ValueError(f"{path}: {key}: the value must be JSON-style, e.g. \"text\" or [\"I1\"]") from e
    if set(meta) != set(KEYS):
        raise ValueError(f"{path}: front matter needs exactly {', '.join(KEYS)}")
    if meta["status"] not in STATUSES:
        raise ValueError(f"{path}: status {meta['status']!r} is not one of {', '.join(STATUSES)}")
    parts = re.split(r"^## (.+)$", m.group(2), flags=re.M)
    return Thread(meta, {h.strip(): b.strip() for h, b in zip(parts[1::2], parts[2::2])}, path)


def all_threads(root: Path) -> list[Thread]:
    return [load(p) for p in sorted(threads_dir(root).glob("*/thread.md"))]


def create(tree: Tree, root: Path, tid: str, title: str, goal: str, persons: list[str], unlocks: str,
           next_step: str) -> Path:
    if not ID_RE.fullmatch(tid):
        raise ValueError("a thread id is lower-case ASCII words joined by '-', e.g. zielinski-wachock")
    for x in persons:
        tree.need(f"@{x.strip('@')}@", "INDI")
    d = threads_dir(root) / tid
    d.mkdir(parents=True)
    meta = {"id": tid, "title": title, "status": "open", "persons": [x.strip("@") for x in persons], "requests": [],
            "last_activity": date.today().isoformat(), "unlocks": unlocks}
    head = "\n".join(f"{k}: {json.dumps(meta[k], ensure_ascii=False)}" for k in KEYS)
    body = {"Goal": goal, "Next steps": f"- {next_step}"}
    text = f"---\n{head}\n---\n\n# {title}\n" + "".join(f"\n## {s}\n\n{body.get(s, '')}\n" for s in SECTIONS)
    (d / "thread.md").write_text(text.rstrip() + "\n", encoding="utf-8")
    return d / "thread.md"


def update(root: Path, tid: str, status: str | None = None, findings: list[str] = (), next_steps: list[str] = (),
           requests: list[str] = ()) -> Thread:
    """Change only the named parts of thread.md; the rest stays as written. next_steps replaces the list."""
    p = thread_dir(root, tid) / "thread.md"
    t, text, today = load(p), p.read_text(encoding="utf-8"), date.today().isoformat()
    new = {"last_activity": today}
    if status:
        if status not in STATUSES:
            raise ValueError(f"status {status!r} is not one of {', '.join(STATUSES)}")
        new["status"] = status
    if requests:
        new["requests"] = sorted({*t.requests, *requests})
    for k, v in new.items():
        line = f"{k}: {json.dumps(v, ensure_ascii=False)}"
        text = re.sub(rf"^{k}: .*$", lambda _: line, text, count=1, flags=re.M)
    if next_steps:
        steps = "".join(f"- {s}\n" for s in next_steps)
        text = re.sub(r"^## Next steps\n.*?(?=^## |\Z)", lambda _: f"## Next steps\n\n{steps}\n", text, count=1,
                      flags=re.M | re.S)
    if findings:
        head, sep, tail = text.partition("\n## Findings\n")
        if not sep:
            raise ValueError(f"{p}: no '## Findings' section")
        rows = "".join(f"- {today}: {f}\n" for f in findings)
        text = head + sep + (tail.rstrip() or "") + "\n" + ("" if tail.strip() else "\n") + rows
    p.write_text(text.rstrip() + "\n", encoding="utf-8")
    return load(p)


def check(tree: Tree, root: Path) -> list[str]:
    """Broken threads, and requests or candidates that no thread mentions."""
    errors, text, seen, sources = [], "", set(), set()
    for p in sorted(threads_dir(root).glob("*/thread.md")):
        try:
            t = load(p)
        except ValueError as e:
            errors.append(str(e))
            continue
        text += p.read_text(encoding="utf-8")
        seen |= set(t.requests)
        sources |= {r.evidence for r in read_rows(p.parent)}
        if t.id != p.parent.name:
            errors.append(f"{p}: id {t.id!r} is not the folder name")
        errors += [f"{p}: section '## {s}' missing" for s in SECTIONS if s not in t.sections]
        errors += [f"{p}: {x} is not in the tree" for x in t.persons if tree.find(f"@{x}@") is None]
        if t.status != "done" and not t.next_step:
            errors.append(f"{p}: no next step")
    errors += [f"REQUESTS.md: {rid} belongs to no thread" for rid, _, _ in list_requests(root) if rid not in seen]
    cand = research_dir(root) / "candidates.md"
    for h, sid in re.findall(r"^##+ (.+)$(?:\n\n- Source: (S\d+))?", cand.read_text(encoding="utf-8")
                             if cand.exists() else "", re.M):
        if h not in text and sid not in sources:  # an integrated source is in its thread's proposals.md
            errors.append(f"candidates.md: '{h}' is mentioned in no thread")
    return errors


# --- what the researcher writes ---------------------------------------------------

@dataclass
class Row:
    evidence: str  # source id
    citation: str = ""
    claim: str = ""
    person: str = ""  # I id
    proposal: str = ""
    rule: str = ""
    status: str = "unread"
    note: str = ""


def _cell(s: str) -> str:
    return " ".join(str(s).replace("|", "/").split()) or "—"


def read_rows(d: Path) -> list[Row]:
    p = d / "proposals.md"
    rows = []
    for ln in p.read_text(encoding="utf-8").splitlines() if p.exists() else []:
        if ln.startswith("| S"):
            rows.append(Row(*("" if c.strip() == "—" else c.strip() for c in ln.strip("| ").split(" | "))))
    return rows


def _write_rows(d: Path, rows: list[Row]) -> None:
    (d / "proposals.md").write_text(
        PROPOSALS_HEADER + "".join("| " + " | ".join(_cell(v) for v in vars(r).values()) + " |\n" for r in rows),
        encoding="utf-8")


def new_source(tree: Tree, root: Path, tid: str) -> str:
    d = thread_dir(root, tid)
    sid = reserve_source(tree, root)
    _write_rows(d, [*read_rows(d), Row(sid)])
    return sid


def _claim_text(claim: dict) -> str:
    return f"{claim.get('given', '')} {claim.get('surname', '')} ({claim.get('role', 'person')})".strip()


def _rows_for(sid: str, finding: dict, decisions) -> list[Row]:
    out = []
    for d in decisions:
        person = d.best.xref.strip("@") if d.best else ""
        pid = proposal_id(evidence_of(finding), d.best.xref) if d.best and d.status == "link" else ""
        out.append(Row(sid, d.claim.get("page", ""), _claim_text(d.claim), person, pid, d.status, "pending", d.reason))
    return out or [Row(sid, rule="no-match", status="pending", note="no person could be read with enough confidence")]


def propose(tree: Tree, root: Path, tid: str, sid: str) -> list[Row]:
    """Apply the two-fact rule to a read source and record the outcome. Repeat after every change."""
    d = thread_dir(root, tid)
    rows = read_rows(d)
    mine = [r for r in rows if r.evidence == sid]
    if not mine:
        raise ValueError(f"{sid} was not reserved by thread {tid} (`ft thread new-source {tid}`)")
    if any(r.status not in ("unread", "pending") for r in mine):
        raise ValueError(f"{sid} is already integrated")
    finding = load_finding(source_dir(root, sid) / "source.md")
    new = _rows_for(sid, finding, [decide(tree, c) for c in finding["claims"]])
    at = rows.index(mine[0])
    _write_rows(d, rows[:at] + new + [r for r in rows[at:] if r.evidence != sid])
    return new


def log(root: Path, tid: str, tool: str, query: str, result: str, person: str = "", external: bool = False,
        browser: bool = False) -> int:
    return log_search(root, tool, query, result, person, external, browser=browser,
                      path=thread_dir(root, tid) / "log.md")


def request(root: Path, tid: str, title: str, **fields: str) -> str:
    p = thread_dir(root, tid) / "requests.md"
    text = p.read_text(encoding="utf-8") if p.exists() else REQUESTS_HEADER
    qid = f"Q{len(re.findall(r'^## Q', text, re.M)) + 1}"
    text += f"## {qid} — [new] {_one(title)}\n\n"
    text += "".join(f"- **{label}:** {_one(fields.get(k) or '—')}\n" for k, label in REQUEST_FIELDS.items()) + "\n"
    p.write_text(text, encoding="utf-8")
    return qid


def _one(s: str) -> str:
    return " ".join(s.split())


# --- integration ------------------------------------------------------------------

def differences(a: dict, b: dict) -> list[str]:
    """What two claims about one person say differently (a missing field is no difference)."""
    out = []
    for ev in ("birth", "death", "marriage"):
        x, y = a.get(ev) or {}, b.get(ev) or {}
        if ev == "marriage" and not names.same_given((a.get("spouse") or {}).get("given", ""),
                                                     (b.get("spouse") or {}).get("given", "")):
            continue  # two marriages can both be true
        p, q = try_parse(x.get("date")), try_parse(y.get("date"))
        if p and q and (p.lo != q.lo if p.exact and q.exact else not years_overlap(p, q, YEAR_TOLERANCE)):
            out.append(f"{ev} date {x['date']} vs {y['date']}")
        if x.get("place") and y.get("place") and names.place_key(x["place"]) != names.place_key(y["place"]):
            out.append(f"{ev} place {x['place']} vs {y['place']}")
    for who in ("father", "mother"):
        x, y = a.get(who) or {}, b.get(who) or {}
        if (x.get("given") and y.get("given") and not names.same_given(x["given"], y["given"])) or (
                x.get("surname") and y.get("surname") and not names.same_surname(x["surname"], y["surname"])):
            out.append(f"{who} {x.get('given', '')} {x.get('surname', '')} vs "
                       f"{y.get('given', '')} {y.get('surname', '')}")
    return out


def _claim_for(tree: Tree, finding: dict, xref: str) -> dict | None:
    """The claim of a finding that is about this person (the best agreeing one)."""
    scored = [(c, s) for c in finding["claims"] if (s := score(tree, tree.find(xref), c)) is not None]
    return max(scored, key=lambda cs: (not cs[1].contradictions, cs[1].score))[0] if scored else None


@dataclass
class Proposal:
    thread: str
    sid: str
    xref: str
    pid: str
    claim: dict
    status: str  # pending | linked | conflict


def _proposals(tree: Tree, root: Path) -> list[Proposal]:
    """Links proposed, made or stopped by a conflict, in every thread."""
    out = []
    for t in all_threads(root):
        rows = read_rows(t.path.parent)
        for sid in dict.fromkeys(r.evidence for r in rows if r.status in ("pending", "linked", "conflict")):
            finding = load_finding(source_dir(root, sid) / "source.md")
            if any(r.evidence == sid and r.status == "pending" for r in rows):
                for c in finding["claims"]:
                    d = decide(tree, c)
                    if d.status == "link":
                        out.append(Proposal(t.id, sid, d.best.xref, proposal_id(evidence_of(finding), d.best.xref), c,
                                            "pending"))
                continue
            for r in rows:
                if r.evidence == sid and r.status in ("linked", "conflict"):
                    claim = _claim_for(tree, finding, f"@{r.person}@")
                    if claim:
                        out.append(Proposal(t.id, sid, f"@{r.person}@", r.proposal, claim, r.status))
    return out


def pending(tree: Tree, root: Path, tids: list[str]) -> tuple[list[str], list[str]]:
    """(sources that nobody has read yet, proposals that need a verdict), as printable lines."""
    unread, judge = [], []
    for tid in tids:
        for sid in dict.fromkeys(r.evidence for r in read_rows(thread_dir(root, tid)) if r.status == "unread"):
            files = [f.name for f in sorted(source_dir(root, sid).iterdir()) if not f.name.startswith(".")]
            if files:
                unread.append(f"{tid}: research/sources/{sid}/ ({', '.join(files)})")
    verdicts = read_verdicts(root)
    for p in _proposals(tree, root):
        if p.thread in tids and p.status == "pending" and p.pid not in verdicts:
            judge.append(f"{p.thread}: proposal {p.pid}: person {p.xref.strip('@')}, "
                         f"evidence research/sources/{p.sid}/source.md")
    return unread, judge


@dataclass
class Report:
    lines: list[str] = field(default_factory=list)
    linked: int = 0
    candidates: int = 0
    conflicts: int = 0
    requests: int = 0
    log_rows: int = 0


def integrate(tree: Tree, root: Path, tid: str) -> Report:
    """Bring one thread into the tree (in memory; the caller saves) and the shared files.

    All checks come first: a missing reading or verdict raises and nothing is written."""
    d = thread_dir(root, tid)
    unread, judge = pending(tree, root, [tid])
    if unread:
        raise VerdictMissing("nothing written; not read yet (record-reader, then `ft thread propose`):\n  "
                             + "\n  ".join(unread))
    proposals, verdicts = _proposals(tree, root), read_verdicts(root)
    mine = [p for p in proposals if p.thread == tid and p.status == "pending"]
    conflicts: dict[str, str] = {}
    for p in mine:
        for q in proposals:
            if q.xref != p.xref or q.sid == p.sid or not (diff := differences(p.claim, q.claim)):
                continue
            verdict = "accept" if q.status != "pending" else verdicts.get(q.pid, ("", ""))[0]
            if not verdict:
                judge.append(f"{q.thread}: proposal {q.pid}: person {q.xref.strip('@')}, evidence "
                             f"research/sources/{q.sid}/source.md (contradicts {p.sid})")
            elif verdict != "reject":  # "candidate" is a possible truth too
                note = f"conflict with {q.sid} of thread {q.thread}{' (already linked)' if q.status == 'linked' else ''}"
                conflicts[p.pid] = "; ".join(filter(None, [conflicts.get(p.pid), f"{note}: {', '.join(diff)}"]))
    if judge:
        raise VerdictMissing("nothing written; no match-verifier verdict for:\n  " + "\n  ".join(dict.fromkeys(judge)))

    rep, rows = Report(), read_rows(d)
    for sid in dict.fromkeys(r.evidence for r in rows if r.status in ("unread", "pending")):
        at = next(i for i, r in enumerate(rows) if r.evidence == sid)
        others = [r for r in rows if r.evidence != sid]
        if rows[at].status == "unread":  # reserved, never used
            source_dir(root, sid).rmdir()
            rows = others
            continue
        finding = load_finding(source_dir(root, sid) / "source.md")
        decisions = apply_finding(tree, root, finding, in_place=sid, conflicts=conflicts)
        new = _rows_for(sid, finding, decisions)
        for r, dec in zip(new, decisions):
            pid = proposal_id(evidence_of(finding), dec.best.xref) if dec.best else ""
            stopped = dec.status == "candidate" and pid in conflicts
            r.status = "linked" if dec.status == "link" else "conflict" if stopped else dec.status
            r.rule = "link" if stopped else dec.status
            r.proposal = pid if r.rule == "link" else ""
            rep.linked += r.status == "linked"
            rep.conflicts += stopped
            rep.candidates += dec.status == "candidate"
            rep.lines.append(f"{r.status:9} {sid} {r.claim} -> {r.person or '—'}: {dec.reason}")
        if not decisions:
            new[0].status = "no-match"
        rows = rows[:at] + new + [r for r in rows[at:] if r.evidence != sid]
    if rows or (d / "proposals.md").exists():
        _write_rows(d, rows)
    rep.log_rows = _merge_log(root, d, tid)
    new_requests = _merge_requests(root, d)
    rep.requests = len(new_requests)
    rep.lines += [f"request   {rid}: {title}" for rid, title in new_requests]
    note = (f"integrated: {rep.linked} link(s), {rep.candidates} candidate(s) ({rep.conflicts} by conflict), "
            f"{rep.requests} request(s), {rep.log_rows} log row(s)")
    update(root, tid, findings=[note, *(ln for ln in rep.lines if not ln.startswith(("no-match", "request")))],
           requests=[rid for rid, _ in new_requests])
    rep.lines.append(note)
    return rep


def _merge_log(root: Path, d: Path, tid: str) -> int:
    src, dst = d / "log.md", research_dir(root) / "log.md"
    if not src.exists():
        return 0
    text = src.read_text(encoding="utf-8")
    last = max((int(n) for n in MERGED_RE.findall(text)), default=0)
    rows = [m.groups() for m in re.finditer(r"^\| (\d+) (\| [\d-]+ \| )(.*)$", text, re.M) if int(m.group(1)) > last]
    if not rows:
        return 0
    if not dst.exists():
        dst.write_text(LOG_HEADER, encoding="utf-8")
    n = len(re.findall(r"^\| \d+ \|", dst.read_text(encoding="utf-8"), re.M))
    with dst.open("a", encoding="utf-8") as f:
        f.write("".join(f"| {n + i} {day}[{tid}] {rest}\n" for i, (_, day, rest) in enumerate(rows, 1)))
    mark = f"<!-- merged through row {rows[-1][0]} on {date.today().isoformat()} -->"
    text = MERGED_RE.sub(mark, text) if last else text.replace("| # |", f"{mark}\n\n| # |", 1)
    src.write_text(text, encoding="utf-8")
    return len(rows)


def _merge_requests(root: Path, d: Path) -> list[tuple[str, str]]:
    """New requests get an R number; one that repeats an open request points to that one."""
    p = d / "requests.md"
    if not p.exists():
        return []
    out = []
    parts = re.split(r"(?=^## Q)", p.read_text(encoding="utf-8"), flags=re.M)
    for i, block in enumerate(parts):
        m = re.match(r"## Q\d+ — \[new\] (.*)", block)
        if not m:
            continue
        vals = {k: re.search(rf"^- \*\*{re.escape(label)}:\*\* (.*)$", block, re.M).group(1)
                for k, label in REQUEST_FIELDS.items()}
        same = f"- **Where:** {vals['url']}\n- **How to search:** {vals['how']}\n"
        shared = requests_path(root).read_text(encoding="utf-8") if requests_path(root).exists() else ""
        rid = next((b[3:8] for b in re.split(r"(?=^## R)", shared, flags=re.M)
                    if same in b and "— [open]" in b.split("\n", 1)[0]), None)
        if rid is None:
            rid = add_request(root, m.group(1), vals["why"], vals["url"], vals["how"], vals["look_for"],
                              vals["person"])
        parts[i] = block.replace("[new]", f"[{rid}]", 1)
        out.append((rid, m.group(1)))
    p.write_text("".join(parts), encoding="utf-8")
    return out
