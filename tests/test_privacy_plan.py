"""Phase 2 helpers: search-log cap, privacy check, plan skeleton."""

from datetime import date

from family_tree.plan import custodian, language, skeleton
from family_tree.privacy import is_living, living_markers, check_text

from conftest import load


def test_log_cap_refuses_past_limit(ft, proj):
    for i in range(3):
        code, out = ft("log-search", "--tool", "wikitree", "--query", f"q{i}", "--result", "0", "--external",
                       "--cap", "3")
        assert code == 0
    code, out = ft("log-search", "--tool", "wikitree", "--query", "q4", "--result", "0", "--external", "--cap", "3")
    assert code == 1 and "cap reached" in out
    # offline lookups are logged but do not count
    assert ft("log-search", "--tool", "glossary", "--query", "умер", "--result", "ok", "--cap", "3")[0] == 0
    log = (proj / "research" / "log.md").read_text(encoding="utf-8")
    assert log.count("| yes |") == 3 and "| q4 |" not in log and "| glossary |" in log


def test_living_rule(proj):
    t = load(proj)
    today = date(2026, 12, 11)
    living = {p.xref for p in t.people if is_living(p, t, today)}
    assert living == {"@I12@"}  # Krystyna, born 1962, no death


def test_privacy_query_and_log(ft, proj):
    code, out = ft("privacy-check", "--query", "Krystyna Zielińska Skarżysko")
    assert code == 1 and "Krystyna" in out
    assert ft("privacy-check", "--query", "Zieliński Wąchock 1860-1870")[0] == 0
    ft("log-search", "--tool", "wikitree", "--query", "zielinska krystyna", "--result", "0", "--external")
    code, out = ft("privacy-check")
    assert code == 1 and "1 log row(s) sent" in out


def test_privacy_markers_fold_case_and_diacritics(proj):
    t = load(proj)
    m = living_markers(t, date(2026, 12, 11))
    assert check_text("KRYSTYNA ZIELINSKA", m)
    assert not check_text("Krystyna Kowalska", m)


def test_custodian_rule():
    assert custodian("BIRT", 1923, 1923, 2026) == ("archive (state or church)", "to check")
    assert custodian("BIRT", 1933, 1934, 2026)[1] == "not available online"
    assert custodian("MARR", 1940, 1946, 2026)[1] == "to check"
    assert custodian("DEAT", 1985, 1985, 2026)[1] == "not available online"
    assert custodian("BIRT", 1920, 1930, 2026)[0].startswith("USC or archive")
    assert language(1880, 1880) == "ru (Cyrillic)" and language(1923, 1923) == "pl"


def test_skeleton_covers_everyone(proj):
    t = load(proj)
    rows = skeleton(t, date(2026, 12, 11))
    assert {r["person"] for r in rows} == {t.label(p.xref) for p in t.people}
    assert all(r["online"] in {"to check", "not available online", "unknown"} for r in rows)


def test_privacy_result_mention_is_not_a_breach(ft, proj):
    ft("log-search", "--tool", "archive", "--query", "Zieliński Wąchock", "--result", "hit: Krystyna Zielińska 1990",
       "--external")
    code, out = ft("privacy-check")
    assert code == 0 and "note: row 1" in out
