import json

from family_tree.match import decide

from conftest import FIX, load, verdict

R = FIX / "research"


def test_strong_match_goes_to_tree(ft, proj):
    verdict(ft, proj, R / "strong_match.json")
    code, out = ft("match", str(R / "strong_match.json"), "--apply")
    assert code == 0 and out.startswith("LINK"), out
    t = load(proj)
    jozef = t.find("@I5@")
    assert t.citations_of(jozef) == ["@S0002@"]
    cit = jozef.first("BIRT").first("SOUR")
    assert cit.get("PAGE") == "akt 18/1868" and cit.get("QUAY") == "3"
    src = (proj / "research" / "sources" / "S0002" / "source.md").read_text(encoding="utf-8")
    assert "Wąchock" in src and "Józef Zieliński (@I5@)" in src
    assert "| confirmed (match-verifier " in (proj / "research" / "links.md").read_text(encoding="utf-8")
    assert not (proj / "research" / "candidates.md").exists()
    assert ft("validate")[0] == 0


def test_weak_match_goes_to_candidates_not_tree(ft, proj):
    code, out = ft("match", str(R / "weak_match.json"), "--apply")
    assert code == 0 and out.startswith("CANDIDATE"), out
    t = load(proj)
    assert t.citations_of(t.find("@I5@")) == []
    cand = (proj / "research" / "candidates.md").read_text(encoding="utf-8")
    assert "Józef Zieliński" in cand and "only 0 fact(s)" in cand
    assert not (proj / "research" / "links.md").exists()


def test_dry_run_does_not_write(ft, proj):
    before = (proj / "data" / "family.ged").read_text(encoding="utf-8")
    code, out = ft("match", str(R / "strong_match.json"))
    assert code == 0 and "LINK" in out
    assert (proj / "data" / "family.ged").read_text(encoding="utf-8") == before
    assert not (proj / "research").exists()


def test_one_fact_is_not_enough(proj):
    claim = {"given": "Józef", "surname": "Zieliński", "birth": {"date": "1868"}}
    d = decide(load(proj), claim)
    assert d.status == "candidate" and d.best.xref == "@I5@" and d.best.score == 1


def test_contradiction_blocks_link_even_with_two_facts(proj):
    claim = {"given": "Józef", "surname": "Zieliński", "birth": {"date": "1868", "place": "Wąchock"},
             "father": {"given": "Michał"}}
    d = decide(load(proj), claim)
    assert d.status == "candidate" and "contradicts" in d.reason


def test_reject_link_moves_it_back_to_candidates(ft, proj):
    verdict(ft, proj, R / "strong_match.json")
    ft("match", str(R / "strong_match.json"), "--apply")
    code, out = ft("reject-link", "S0002", "I5", "--reason", "parish is wrong")
    assert code == 0
    t = load(proj)
    assert t.citations_of(t.find("@I5@")) == []
    assert "| rejected |" in (proj / "research" / "links.md").read_text(encoding="utf-8")
    assert "parish is wrong" in (proj / "research" / "candidates.md").read_text(encoding="utf-8")


def test_link_without_accept_is_not_written(ft, proj):
    f, ged = R / "strong_match.json", proj / "data" / "family.ged"
    before = ged.read_text(encoding="utf-8")
    code, out = ft("match", str(f), "--apply")
    assert code == 1 and "no match-verifier verdict" in out
    assert ged.read_text(encoding="utf-8") == before and not (proj / "research").exists()
    verdict(ft, proj, f, "reject")
    code, out = ft("match", str(f), "--apply")
    assert code == 0 and out.startswith("CANDIDATE") and "match-verifier" in out
    assert load(proj).citations_of(load(proj).find("@I5@")) == []


def test_verdict_is_void_when_the_evidence_changes(ft, proj):
    f = proj / "finding.json"
    f.write_text((R / "strong_match.json").read_text(encoding="utf-8"), encoding="utf-8")
    old = verdict(ft, proj, f)
    f.write_text(f.read_text(encoding="utf-8").replace("akt 18/1868", "akt 19/1868"), encoding="utf-8")
    code, out = ft("match", str(f), "--apply")
    assert code == 1 and old[0] not in out


def test_confirm_link_and_search_log(ft, proj):
    (proj / "research").mkdir()
    (proj / "research" / "links.md").write_text(  # a row from before the verdict gate
        "| 2026-12-11 | Józef Zieliński (@I5@) | S0002 | akt 1 | x | unverified |\n", encoding="utf-8")
    assert ft("confirm-link", "S0002", "I5")[0] == 0
    assert "| confirmed |" in (proj / "research" / "links.md").read_text(encoding="utf-8")
    assert ft("confirm-link", "S0002", "I5")[0] == 2  # nothing left to confirm
    assert ft("log-search", "--where", "Geneteka", "--query", "Zieliński | Wąchock 1860-1870",
              "--result", "0 rows", "--person", "@I1@")[0] == 0
    log = (proj / "research" / "log.md").read_text(encoding="utf-8")
    assert "Zieliński \\| Wąchock" in log and "0 rows" in log
