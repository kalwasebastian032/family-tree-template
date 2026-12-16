"""Threads, status and integration on a fictional project: four threads, one new inbox file, and
two threads that found different births for the same Agnieszka Łukasik (I6)."""

import json
import multiprocessing as mp
import re
import shutil

import pytest

from conftest import FIX, load
from family_tree import threads
from family_tree.match import VERDICT_HEADER
from family_tree.sources import reserve_source
from family_tree.validate import validate_file

A, B = "zielinski-wachock", "lukasik-ilza"


@pytest.fixture
def tp(proj):
    shutil.copytree(FIX / "threads" / "research", proj / "research")
    return proj


def judge(ft, tp, word="accept", only=None):
    """Stand-in for match-verifier: a verdict for everything `ft thread pending` asks about."""
    _, out = ft("thread", "pending")
    found = re.findall(r"^judge \S+ proposal (\w{8}): person (I\d+), evidence (\S+)", out, re.M)
    p = tp / "research" / "verification.md"
    with p.open("a", encoding="utf-8") as f:
        f.write(VERDICT_HEADER if p.stat().st_size == 0 else "")
        for pid, who, ev in found:
            if only is None or only in ev:
                f.write(f"| 2026-12-12 | {pid} | {who} | {ev} | {word} | test |\n")
    return found


def read(tp, name):
    return (tp / "research" / name).read_text(encoding="utf-8")


def test_status_is_short_and_names_everything(tp, ft):
    code, out = ft("status")
    lines = out.strip().splitlines()
    assert code == 0 and len(lines) <= 25
    inbox = next(i for i, ln in enumerate(lines) if ln.startswith("INBOX: 1 new") and "R0001 (note.md)" in ln)
    assert inbox < next(i for i, ln in enumerate(lines) if ln.startswith("- [open]"))
    assert "Threads: 2 open, 1 waiting-for-user, 0 blocked, 1 done" in out
    assert "[waiting-for-user] zak-skarzysko (R0001)" in out and "5 proposal(s) without a verdict" in out
    assert "Requests waiting for you: 1 (R0001)" in out and "may unlock: the Zieliński line before 1840" in out
    assert "Gaps in no thread: Marianna Wójcik" in out


def test_status_stays_short_with_many_threads_and_without_research(tp, ft, proj):
    for i in range(15):
        ft("thread", "new", f"extra-{i}", "--title", "x" * 300, "--goal", "g", "--unlocks", "u" * 500, "--next", "n")
    _, out = ft("status")
    assert len(out.strip().splitlines()) <= 25 and max(map(len, out.splitlines())) <= 220 and "also:" in out
    assert "Gaps in no thread" in out            # nothing at the end is cut off
    shutil.rmtree(tp / "research")
    code, out = ft("status")
    assert code == 0 and "Inbox: empty" in out


def test_candidate_stops_waiting_once_its_source_is_cited(tp, ft):
    (tp / "research" / "candidates.md").write_text(
        "# C\n\n## 2026-12-11 — Jadwiga Zielińska (child)\n\n- Source: S0001 — p. 1\n"
        "- Best tree match: Jadwiga Zielińska (@I10@) (facts: none)\n- Why not linked: x\n", encoding="utf-8")
    assert "Candidates waiting for more evidence: 1 (Jadwiga Zielińska S0001→I10)" in ft("status")[1]
    ft("cite", "S0001", "I10")
    assert "Candidates waiting for more evidence: 0" in ft("status")[1]


def test_check_reports_orphans_and_broken_threads(tp, ft):
    assert ft("thread", "check")[0] == 0
    (tp / "research" / "candidates.md").write_text("# C\n\n### Lead nobody follows\n", encoding="utf-8")
    ft("request", "add", "--title", "t", "--why", "w", "--url", "u", "--how", "h", "--look-for", "l")
    code, out = ft("thread", "check")
    assert code == 1 and "Lead nobody follows" in out and "R0002 belongs to no thread" in out
    p = tp / "research" / "threads" / A / "thread.md"
    p.write_text(p.read_text(encoding="utf-8").replace('status: "open"', 'status: "maybe"'), encoding="utf-8")
    assert "'maybe' is not one of" in ft("thread", "check")[1]


def test_integration_needs_every_verdict_and_writes_nothing_without(tp, ft):
    before = {p: p.read_bytes() for p in tp.rglob("*") if p.is_file() and "state" not in p.parts}
    code, out = ft("thread", "integrate", A)
    assert code == 1 and "no match-verifier verdict" in out
    judge(ft, tp, only="S0002")
    judge(ft, tp, only="S0003")
    before[tp / "research" / "verification.md"] = (tp / "research" / "verification.md").read_bytes()
    code, out = ft("thread", "integrate", A)     # the other thread's contradicting proposal must be judged too
    assert code == 1 and "contradicts S0003" in out and B in out
    assert before == {p: p.read_bytes() for p in tp.rglob("*") if p.is_file() and "state" not in p.parts}


def test_accepted_link_goes_in_and_conflicting_ones_become_candidates(tp, ft):
    assert len(judge(ft, tp)) == 5
    for tid in (A, B):
        code, out = ft("thread", "integrate", tid)
        assert code == 0, out
    tree = load(tp)
    assert "@S0002@" in tree.citations_of(tree.find("@I5@"))
    assert not {"@S0003@", "@S0004@"} & set(tree.citations_of(tree.find("@I6@")))
    cand = read(tp, "candidates.md")
    assert "conflict with S0004 of thread lukasik-ilza: birth date 3 MAY 1871 vs 9 NOV 1873" in cand
    assert "conflict with S0003 of thread zielinski-wachock: birth date 9 NOV 1873 vs 3 MAY 1871" in cand
    assert "Józef Zieliński (@I5@) | S0002" in read(tp, "links.md")
    assert "Status | Note" in read(tp, f"threads/{A}/proposals.md") and "| conflict |" in read(tp, f"threads/{A}/proposals.md")
    # shared log and requests, exactly once
    log = read(tp, "log.md")
    assert log.count("[lukasik-ilza]") == 2 and "| 3 | 2026-12-12 | [lukasik-ilza] internet_archive" in log
    assert "## R0002 — [open] Death act of Antoni Łukasik" in read(tp, "REQUESTS.md")
    assert "— [R0002] Death act" in read(tp, f"threads/{B}/requests.md")
    assert 'requests: ["R0002"]' in read(tp, f"threads/{B}/thread.md") and "integrated: 1 link(s)" in read(tp, f"threads/{B}/thread.md")
    assert validate_file(tp / "data" / "family.ged").ok and (tp / "output" / "tree.svg").exists()
    ft("thread", "integrate", B)
    assert read(tp, "log.md") == log and read(tp, "REQUESTS.md").count("Death act of Antoni") == 1
    assert read(tp, "candidates.md") == cand
    assert "nothing pending" in ft("thread", "pending")[1]
    assert ft("thread", "check")[0] == 0


@pytest.mark.parametrize("word", ["accept", "candidate"])
def test_contradicting_candidate_is_a_conflict_too(tp, ft, word):
    judge(ft, tp, only="S0002")
    judge(ft, tp, only="S0003", word=word)
    judge(ft, tp, only="S0004", word="candidate")
    for tid in (A, B):
        assert ft("thread", "integrate", tid)[0] == 0
    assert not {"@S0003@", "@S0004@"} & set(load(tp).citations_of(load(tp).find("@I6@")))
    assert read(tp, "candidates.md").count("conflict with S000") == 2


def test_rejected_proposal_is_no_conflict(tp, ft):
    judge(ft, tp, only="S0002")
    judge(ft, tp, only="S0003")
    judge(ft, tp, word="reject", only="S0004")
    for tid in (A, B):
        assert ft("thread", "integrate", tid)[0] == 0
    cites = load(tp).citations_of(load(tp).find("@I6@"))
    assert "@S0003@" in cites and "@S0004@" not in cites
    assert "match-verifier" in read(tp, "candidates.md") and "conflict with" not in read(tp, "candidates.md")


def test_later_contradiction_of_a_linked_source_is_stopped(tp, ft):
    b = tp / "research" / "threads" / B
    shutil.move(b, tp / "away")
    judge(ft, tp)
    assert ft("thread", "integrate", A)[0] == 0
    shutil.move(tp / "away", b)
    judge(ft, tp)
    code, out = ft("thread", "integrate", B)
    assert code == 0 and "(already linked)" in out
    cites = load(tp).citations_of(load(tp).find("@I6@"))
    assert "@S0003@" in cites and "@S0004@" not in cites


def test_differences():
    f = threads.differences
    base = {"birth": {"date": "3 MAY 1871", "place": "Iłża"}, "mother": {"given": "Katarzyna", "surname": "Gąsior"}}
    assert f(base, json.loads(json.dumps(base))) == []
    assert f(base, {"birth": {"date": "ABT 1872"}}) == []
    assert f(base, {"birth": {"date": "4 MAY 1871"}})                       # two exact dates must agree
    assert f(base, {"birth": {"place": "Radom"}}) and f(base, {"mother": {"given": "Karolina"}})
    assert f({"marriage": {"date": "1890"}, "spouse": {"given": "Anna"}},
             {"marriage": {"date": "1900"}, "spouse": {"given": "Zofia"}}) == []  # two marriages


def test_same_request_from_two_threads_is_filed_once(tp, ft):
    for tid in (A, B):
        ft("thread", "request", tid, "--title", "Same", "--why", "w", "--url", "u", "--how", "h", "--look-for", "l")
    judge(ft, tp)
    for tid in (A, B):
        ft("thread", "integrate", tid)
    assert read(tp, "REQUESTS.md").count("] Same\n") == 1


def test_unread_source_blocks_and_an_empty_reservation_is_dropped(tp, ft):
    judge(ft, tp)
    sid = ft("thread", "new-source", A)[1].strip()
    page = tp / "research" / "sources" / sid / "page.txt"
    page.write_text("x")
    code, out = ft("thread", "integrate", A)
    assert code == 1 and "not read yet" in out and sid in out
    page.unlink()
    assert ft("thread", "integrate", A)[0] == 0
    assert not page.parent.exists() and sid not in read(tp, f"threads/{A}/proposals.md")


def _reserve(root, q):
    q.put(reserve_source(load(root), root))


def test_parallel_threads_never_get_the_same_source_id(tp):
    ctx = mp.get_context("spawn")
    q = ctx.Queue()
    ps = [ctx.Process(target=_reserve, args=(tp, q)) for _ in range(6)]
    for p in ps:
        p.start()
    ids = [q.get(timeout=30) for _ in ps]
    for p in ps:
        p.join()
    assert len(set(ids)) == 6 and not {"S0001", "S0002", "S0003", "S0004"} & set(ids)


def test_session_limits_reset_with_session_start(tp, ft):
    log = lambda: ft("log-search", "--external", "--tool", "t", "--query", "q", "--result", "r", "--cap", "1")  # noqa: E731
    assert log()[0] == 0 and log()[0] == 1
    assert ft("session-start", "zielinski-wachock")[0] == 0 and log()[0] == 0


def test_ratelimit_exit_codes(tp, ft):
    assert ft("ratelimit", "acquire", "geneteka", "--thread", A)[0] == 1          # browser not held
    assert ft("ratelimit", "acquire", "browser", "--thread", A)[0] == 0
    assert ft("ratelimit", "acquire", "browser", "--thread", B)[0] == 3
    assert ft("ratelimit", "acquire", "geneteka", "--thread", A)[0] == 0
    assert ft("ratelimit", "acquire", "geneteka", "--thread", A)[0] == 3          # 120 s > --max-wait
    assert ft("ratelimit", "acquire", "familysearch")[0] == 1
    assert "browser actions 1/40" in ft("ratelimit", "status")[1]


def test_cite_replace_rewrites_quay_and_note(tp, ft):
    ft("cite", "S0001", "I10", "--page", "p. 1", "--quay", "1", "--note", "doubtful")
    assert ft("cite", "S0001", "I10", "--page", "p. 1", "--quay", "3", "--replace")[0] == 0
    ged = (tp / "data" / "family.ged").read_text(encoding="utf-8")
    assert "doubtful" not in ged and "3 QUAY 3" not in ged.split("@I10@ INDI")[0]
    cit = load(tp).find("@I10@").first("SOUR")
    assert cit.get("QUAY") == "3" and cit.first("NOTE") is None
    assert ft("cite", "S0001", "I10", "--page", "p. 9", "--replace")[0] != 0
