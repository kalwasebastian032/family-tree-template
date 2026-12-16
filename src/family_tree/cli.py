"""`ft` — deterministic command-line interface used by the Claude Code skills.

Every command works on --ged (default: <root>/data/family.ged) and --root (default: current
directory; research/ and output/ live under it), so skills and tests can run on copies.
Exit codes: 0 ok, 1 validation errors / rule not met, 2 usage or data error.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import ratelimit, report, threads
from .match import (BROWSER_CAP, SESSION_TOOL, CapReached, VerdictMissing, apply_finding, confirm_link, count_external,
                    count_session, decide, evidence_of, log_search, proposal_id, reject_link)
from .render import render
from .research import add_request, close_request, list_inbox, list_requests, load_finding, register_inbox_item
from .source_schema import check_file
from .sources import create_source
from .tree import Tree, TreeError, empty_records
from . import gedcom
from .validate import validate_file

EVENT_FIELDS = ["birth_date", "birth_place", "death_date", "death_place", "burial_date", "burial_place",
                "baptism_date", "baptism_place"]


def _paths(a) -> tuple[Path, Path]:
    root = Path(a.root or os.environ.get("FT_ROOT") or ".").resolve()
    ged = Path(a.ged or os.environ.get("FT_GED") or root / "data" / "family.ged")
    return root, ged


def _person_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--given", help="given name(s)")
    p.add_argument("--surname", help="birth surname (maiden name for women)")
    p.add_argument("--married-surname", help="surname after marriage ('' clears)")
    p.add_argument("--sex", help="M, F or U (K = F)")
    for f in EVENT_FIELDS:
        p.add_argument("--" + f.replace("_", "-"), dest=f,
                       help="GEDCOM date, e.g. '12 MAR 1885', 'ABT 1880', 'BEF 1900', 'BET 1880 AND 1885'"
                       if f.endswith("date") else None)
    p.add_argument("--died", action="store_true", help="person is dead, date unknown (DEAT Y)")
    p.add_argument("--occupation")
    p.add_argument("--note")


def _person_kwargs(a) -> dict:
    kw = {f: getattr(a, f) for f in EVENT_FIELDS}
    kw.update(married_surname=a.married_surname, occupation=a.occupation, note=a.note, died=a.died)
    return kw


def _log_args(s: argparse.ArgumentParser) -> None:
    s.add_argument("--tool", "--where", dest="tool", required=True, help="tool or site, e.g. 'genealogy-mcp search_online wikitree'")
    s.add_argument("--query", required=True, help="the exact query sent")
    s.add_argument("--result", required=True, help="n hits / nothing / blocked: reason")
    s.add_argument("--person", default="")
    s.add_argument("--service", help="ratelimit service just used: its next gap counts from now")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--external", action="store_true", help="the query left this machine (counts against the cap)")
    g.add_argument("--browser", action="store_true",
                   help=f"one built-in browser action (limit {BROWSER_CAP} per session)")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="ft", description=__doc__.splitlines()[0])
    ap.add_argument("--ged", help="GEDCOM file (env FT_GED)")
    ap.add_argument("--root", help="project root holding research/ and output/ (env FT_ROOT)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="create an empty GEDCOM file (header only)")
    s.add_argument("--force", action="store_true")

    s = sub.add_parser("add-person", help="add a person; prints the new id")
    _person_args(s)

    s = sub.add_parser("edit-person", help="change fields of a person ('' clears a field)")
    s.add_argument("id")
    _person_args(s)

    s = sub.add_parser("add-relation", help="link people: parent CHILD PARENT | child PARENT CHILD | spouse A B")
    s.add_argument("kind", choices=["parent", "child", "spouse"])
    s.add_argument("a")
    s.add_argument("b")
    s.add_argument("--family", help="existing family id to use (e.g. for a second marriage)")
    s.add_argument("--other-parent", help="the child's other parent (picks/creates that couple's family)")
    s.add_argument("--marr-date")
    s.add_argument("--marr-place")
    s.add_argument("--divorced", action="store_true")

    s = sub.add_parser("find", help="search people by name")
    s.add_argument("query")

    s = sub.add_parser("show-person", help="print a person's GEDCOM record and relatives")
    s.add_argument("id")

    s = sub.add_parser("add-source", help="create SOUR + research/sources/<id>/source.md; prints the id")
    s.add_argument("--json", help="metadata JSON file (keys: see sources.create_source)")
    s.add_argument("--title")
    s.add_argument("--kind", default="document", choices=["document", "oral", "index", "web"])
    s.add_argument("--informant", help="for oral accounts, e.g. 'me' or 'mama'")
    s.add_argument("--archive")
    s.add_argument("--signature")
    s.add_argument("--act")
    s.add_argument("--url")
    s.add_argument("--access-date")
    s.add_argument("--excerpt")
    s.add_argument("--quay", type=int)
    s.add_argument("--file", action="append", default=[], help="original file to copy into the folder")

    s = sub.add_parser("cite", help="attach a source to a person/family (optionally an event)")
    s.add_argument("source")
    s.add_argument("target", help="person or family id")
    s.add_argument("--event", help="BIRT, DEAT, BURI, MARR, NAME, ...")
    s.add_argument("--page", default="", help="signature, act number, page")
    s.add_argument("--replace", action="store_true",
                   help="rewrite --quay and --note of the existing citation with the same source, event and page")
    s.add_argument("--quay", type=int, help="0-3")
    s.add_argument("--note", default="")

    sub.add_parser("validate", help="syntax (2 parsers), references, date logic")

    s = sub.add_parser("render", help="write output/tree.svg (and .dot) with Graphviz")
    s.add_argument("--out", help="SVG path (default <root>/output/tree.svg)")

    sub.add_parser("summary", help="who is in the tree, by generation")
    sub.add_parser("gaps", help="missing data per person and whom to ask")

    s = sub.add_parser("match", help="apply the 2-fact matching rule to a source.md or finding JSON")
    s.add_argument("finding", help="research/inbox/<id>/source.md or a finding .json")
    s.add_argument("--apply", action="store_true", help="write: cite strong matches the match-verifier accepted, log the rest to candidates.md")
    s.add_argument("--file", action="append", default=[], help="original file(s) for the source folder")

    s = sub.add_parser("check-source", help="check source.md files against the schema; exit 1 on errors")
    s.add_argument("paths", nargs="*", help="source.md files (default: all research/sources/*/source.md)")

    s = sub.add_parser("session-start", help="mark a new research session (resets the session limits of all threads)")
    s.add_argument("target", help="the thread(s) of this session, e.g. 'zak-skarzysko'")

    sub.add_parser("status", help="where the research stands, at most 25 lines (SessionStart hook)")

    s = sub.add_parser("ratelimit", help="pace and session limits shared by all threads")
    rl = s.add_subparsers(dest="lcmd", required=True)
    r = rl.add_parser("acquire", help="wait for the next free slot before ONE query or browser action; "
                                      "exit 1 = refused, 3 = busy, try later")
    r.add_argument("service", help="'browser' (exclusive use) or a service from src/family_tree/ratelimit.toml")
    r.add_argument("--thread", default="")
    r.add_argument("--max-wait", type=float, default=ratelimit.MAX_WAIT, help="seconds (default %(default)s)")
    r = rl.add_parser("release", help="give the browser back")
    r.add_argument("service", choices=["browser"])
    r.add_argument("--thread", default="")
    rl.add_parser("status")

    s = sub.add_parser("thread", help="research threads (research/threads/<id>/)")
    ts = s.add_subparsers(dest="tcmd", required=True)
    ts.add_parser("list")
    ts.add_parser("check", help="threads valid; every request and candidate belongs to a thread")
    r = ts.add_parser("show")
    r.add_argument("thread")
    r = ts.add_parser("new")
    r.add_argument("thread", help="id, e.g. zielinski-wachock")
    for f in ("title", "goal", "unlocks", "next"):
        r.add_argument("--" + f, required=True)
    r.add_argument("--person", action="append", default=[], help="person id (repeat)")
    r = ts.add_parser("update", help="status, findings, next steps (main session)")
    r.add_argument("thread")
    r.add_argument("--status", choices=threads.STATUSES)
    r.add_argument("--finding", action="append", default=[])
    r.add_argument("--next", action="append", default=[], help="replaces the list of next steps (repeat)")
    r = ts.add_parser("new-source", help="reserve research/sources/<new id>/ for this thread; prints the id")
    r.add_argument("thread")
    r = ts.add_parser("propose", help="two-fact rule on a read source -> proposals.md")
    r.add_argument("thread")
    r.add_argument("source", help="source id, e.g. S0009")
    r = ts.add_parser("log", help="append a search, or a note, to the thread's log.md")
    r.add_argument("thread")
    _log_args(r)
    r = ts.add_parser("request", help="something only the user can fetch -> the thread's requests.md")
    r.add_argument("thread")
    for f in ("title", "why", "url", "how", "look-for"):
        r.add_argument("--" + f, required=True)
    r.add_argument("--person", default="")
    r = ts.add_parser("pending", help="what must be read or judged before integration")
    r.add_argument("thread", nargs="*", help="default: all")
    r = ts.add_parser("integrate", help="accepted links -> tree, rest -> candidates, log and requests -> shared files; "
                                        "then validate and render")
    r.add_argument("thread")

    s = sub.add_parser("reject-link", help="undo a link after failed verification")
    s.add_argument("source")
    s.add_argument("person")
    s.add_argument("--reason", required=True)

    s = sub.add_parser("confirm-link", help="mark a link in research/links.md as confirmed")
    s.add_argument("source")
    s.add_argument("person")

    s = sub.add_parser("log-search", help="append a search (also a negative one) to research/log.md")
    _log_args(s)
    s.add_argument("--cap", type=int, default=int(os.environ.get("FT_SEARCH_CAP", "60")),
                   help="maximum external queries per session (env FT_SEARCH_CAP, default 60)")

    s = sub.add_parser("privacy-check", help="who may be queried; check a query or research/log.md for living people")
    s.add_argument("--list", action="store_true", help="print who may / may not appear in external queries")
    s.add_argument("--query", help="check this text before sending it")
    s.add_argument("--log", help="log file to scan (default research/log.md)")

    s = sub.add_parser("plan-skeleton", help="expected acts per person with custodian by the 100/80-year rule")

    s = sub.add_parser("request", help="manage research/REQUESTS.md")
    rs = s.add_subparsers(dest="rcmd", required=True)
    r = rs.add_parser("add")
    for f in ("title", "why", "url", "how", "look-for"):
        r.add_argument("--" + f, required=True)
    r.add_argument("--person", default="")
    rs.add_parser("list")
    r = rs.add_parser("done")
    r.add_argument("id")
    r.add_argument("--note", required=True)

    s = sub.add_parser("inbox", help="research/inbox/ items")
    is_ = s.add_subparsers(dest="icmd", required=True)
    is_.add_parser("list")
    r = is_.add_parser("register", help="item + extraction.json -> source, matching, REQUESTS update")
    r.add_argument("item")
    r.add_argument("--extraction")
    return ap


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    root, ged = _paths(a)
    try:
        return _run(a, root, ged)
    except VerdictMissing as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except ratelimit.Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    except ratelimit.Busy as e:
        print(f"busy: {e}", file=sys.stderr)
        return 3
    except (TreeError, ValueError, FileNotFoundError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


def _run(a, root: Path, ged: Path) -> int:
    if a.cmd == "init":
        if ged.exists() and not a.force:
            print(f"error: {ged} exists (use --force)", file=sys.stderr)
            return 2
        gedcom.save(empty_records(), ged)
        print(ged)
        return 0

    if a.cmd == "validate":
        rep = validate_file(ged)
        print(rep.render())
        return 0 if rep.ok else 1

    if a.cmd == "request":
        if a.rcmd == "add":
            print(add_request(root, a.title, a.why, a.url, a.how, a.look_for, a.person))
        elif a.rcmd == "list":
            for rid, status, title in list_requests(root):
                print(f"{rid} [{status}] {title}")
        else:
            if not close_request(root, a.id, a.note):
                print(f"error: no open request {a.id}", file=sys.stderr)
                return 2
        return 0

    if a.cmd == "ratelimit":
        if a.lcmd == "acquire":
            print(ratelimit.acquire(root, a.service, a.thread, a.max_wait))
        elif a.lcmd == "release":
            print("browser released" if ratelimit.release_browser(root, a.thread) else "you did not hold the browser")
        else:
            print(ratelimit.describe())
        return 0

    if a.cmd == "log-search":
        if a.service:
            ratelimit.done(a.service)
        try:
            n = log_search(root, a.tool, a.query, a.result, a.person, a.external, a.cap, a.browser)
        except CapReached as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
        print(f"logged #{n}; external this session: {count_session(root, 'yes')}/{a.cap}; "
              f"browser actions this session: {count_session(root, 'browser')}/{BROWSER_CAP}")
        return 0

    if a.cmd == "session-start":
        ratelimit.start_session()
        print(f"logged #{log_search(root, SESSION_TOOL, a.target, 'session limits reset')}")
        return 0

    if a.cmd == "check-source":
        paths = [Path(p) for p in a.paths] or sorted((root / "research" / "sources").glob("*/source.md"))
        bad = 0
        for p in paths:
            errors = check_file(p)
            bad += bool(errors)
            print(f"{'FAIL' if errors else 'ok  '} {p}" + "".join(f"\n     - {e}" for e in errors))
        print(f"{len(paths)} file(s), {bad} with errors")
        return 1 if bad else 0

    if a.cmd == "inbox" and a.icmd == "list":
        items = list_inbox(root)
        for name, files in items:
            print(f"{name}: {', '.join(files)}")
        if not items:
            print("inbox is empty")
        return 0

    tree = Tree.load(ged)

    if a.cmd == "status":
        from .status import status
        print(status(tree, root))
        return 0

    if a.cmd == "thread":
        return _thread(a, tree, root, ged)

    if a.cmd == "add-person":
        indi = tree.add_person(a.given or "", a.surname or "", a.sex or "U", **_person_kwargs(a))
        tree.save()
        print(indi.xref)
    elif a.cmd == "edit-person":
        tree.edit_person(a.id, given=a.given, surname=a.surname, sex=a.sex, **_person_kwargs(a))
        tree.save()
        print(tree.label(a.id))
    elif a.cmd == "add-relation":
        if a.kind == "parent":
            fam = tree.link_parent(a.a, a.b, a.family, a.other_parent)
        elif a.kind == "child":
            fam = tree.link_parent(a.b, a.a, a.family, a.other_parent)
        else:
            fam = tree.link_spouses(a.a, a.b, a.marr_date or "", a.marr_place or "", a.divorced)
        tree.save()
        print(fam.xref)
    elif a.cmd == "find":
        from .names import fold
        q = fold(a.query)
        for p in tree.people:
            n = tree.name_of(p)
            hay = fold(" ".join([n.given, n.surname, *n.married]))
            if all(w in hay for w in q.split()):
                print(f"{p.xref}\t{n.full}\t{p.get('BIRT.DATE')}\t{p.get('BIRT.PLAC')}")
    elif a.cmd == "show-person":
        indi = tree.need(a.id, "INDI")
        print(gedcom.dumps([indi]), end="")
        for rel, people in (("parents", tree.parents_of(indi)), ("spouses", tree.spouses_of(indi)),
                            ("children", tree.children_of(indi))):
            print(f"# {rel}: " + (", ".join(tree.label(p.xref) for p in people) or "—"))
    elif a.cmd == "add-source":
        meta = json.loads(Path(a.json).read_text(encoding="utf-8")) if a.json else {}
        for k in ("title", "kind", "informant", "archive", "signature", "act", "url", "access_date",
                  "excerpt", "quay"):
            v = getattr(a, k)
            if v is not None and not (k == "kind" and "kind" in meta):
                meta[k] = v
        sid = create_source(tree, root, meta, [Path(f) for f in a.file])
        tree.save()
        print(sid)
    elif a.cmd == "cite":
        tree.cite(a.source, a.target, a.event, a.page, a.quay, a.note, a.replace)
        tree.save()
        print(f"{a.source} -> {tree.label(a.target)}")
    elif a.cmd == "privacy-check":
        from . import privacy
        markers = privacy.living_markers(tree)
        if a.list:
            dead, living = privacy.queryable(tree)
            print("may be queried (deceased or born 100+ years ago):")
            print("".join(f"  {x}\n" for x in dead), end="")
            print("NEVER in external queries (living by the rule):")
            print("".join(f"  {x}\n" for x in living), end="")
            return 0
        if a.query is not None:
            who = privacy.check_text(a.query, markers)
            if who:
                print(f"BLOCK: query mentions living: {', '.join(who)}")
                return 1
            print("ok")
            return 0
        hits, notes = privacy.check_log(Path(a.log) if a.log else root / "research" / "log.md", markers)
        for h in hits:
            print(h)
        for n in notes:
            print("note:", n)
        print(f"{len(hits)} log row(s) sent data about living people; external queries: {count_external(root)}")
        return 1 if hits else 0
    elif a.cmd == "plan-skeleton":
        from .plan import render_markdown, skeleton
        print(render_markdown(skeleton(tree)), end="")
    elif a.cmd == "render":
        out = render(tree, Path(a.out) if a.out else root / "output" / "tree.svg")
        print(out)
    elif a.cmd == "summary":
        print(report.summary(tree))
    elif a.cmd == "gaps":
        print(report.gaps_report(tree))
    elif a.cmd == "match":
        finding = load_finding(Path(a.finding))
        if a.apply:
            decisions = apply_finding(tree, root, finding, [Path(f) for f in a.file])
            tree.save()
        else:
            decisions = [decide(tree, c) for c in finding.get("claims", [])]
            evidence = evidence_of(finding)
        _print_decisions(tree, decisions)
        if not a.apply:
            for d in decisions:
                if d.best and not d.best.contradictions:
                    print(f"proposal {proposal_id(evidence, d.best.xref)}: {d.best.label} <- {a.finding} "
                          f"[{d.status}]" + (" needs a match-verifier verdict" if d.status == "link" else ""))
    elif a.cmd == "reject-link":
        n = reject_link(tree, root, a.source, a.person, a.reason)
        tree.save()
        print(f"removed {n} citation(s); added to research/candidates.md")
    elif a.cmd == "confirm-link":
        if not confirm_link(tree, root, a.source, a.person):
            print(f"error: no unverified link {a.source} -> {a.person}", file=sys.stderr)
            return 2
        print("confirmed")
    elif a.cmd == "inbox" and a.icmd == "register":
        decisions = register_inbox_item(tree, root, a.item, Path(a.extraction) if a.extraction else None)
        tree.save()
        _print_decisions(tree, decisions)
    return 0


def _thread(a, tree: Tree, root: Path, ged: Path) -> int:
    if a.tcmd == "list":
        for t in threads.all_threads(root):
            print(f"{t.id} [{t.status}] {t.title} — last {t.last_activity}; next: {t.next_step or '—'}")
    elif a.tcmd == "check":
        errors = threads.check(tree, root)
        print("\n".join(errors) or "ok: every thread is valid; every request and candidate belongs to one")
        return 1 if errors else 0
    elif a.tcmd == "show":
        d = threads.thread_dir(root, a.thread)
        for name in ("thread.md", "proposals.md", "requests.md", "log.md"):
            if (d / name).exists():
                print(f"===== {name}\n{(d / name).read_text(encoding='utf-8')}")
    elif a.tcmd == "new":
        print(threads.create(tree, root, a.thread, a.title, a.goal, a.person, a.unlocks, a.next))
    elif a.tcmd == "update":
        t = threads.update(root, a.thread, a.status, a.finding, a.next)
        print(f"{t.id} [{t.status}]; next: {t.next_step or '—'}")
    elif a.tcmd == "new-source":
        print(threads.new_source(tree, root, a.thread))
    elif a.tcmd == "propose":
        for r in threads.propose(tree, root, a.thread, a.source):
            print(f"{r.rule.upper():10} {r.claim or '—'} -> {r.person or '—'}: {r.note}")
    elif a.tcmd == "log":
        if a.service:
            ratelimit.done(a.service)
        n = threads.log(root, a.thread, a.tool, a.query, a.result, a.person, a.external, a.browser)
        print(f"logged #{n} in thread {a.thread}")
    elif a.tcmd == "request":
        print(threads.request(root, a.thread, a.title, why=a.why, url=a.url, how=a.how, look_for=a.look_for,
                              person=a.person))
    elif a.tcmd == "pending":
        unread, judge = threads.pending(tree, root, a.thread or [t.id for t in threads.all_threads(root)])
        print("\n".join([f"read  {x}" for x in unread] + [f"judge {x}" for x in judge]) or "nothing pending")
    elif a.tcmd == "integrate":
        rep = threads.integrate(tree, root, a.thread)
        tree.save()
        print("\n".join(rep.lines))
        check = validate_file(ged)
        print(check.render())
        print(render(tree, root / "output" / "tree.svg"))
        return 0 if check.ok else 1
    return 0


def _print_decisions(tree: Tree, decisions) -> None:
    for d in decisions:
        who = " ".join(x for x in (d.claim.get("given"), d.claim.get("surname")) if x)
        target = d.best.label if d.best else "—"
        print(f"{d.status.upper():10} {who} ({d.claim.get('role', 'person')}) -> {target}: {d.reason}")


if __name__ == "__main__":
    sys.exit(main())
