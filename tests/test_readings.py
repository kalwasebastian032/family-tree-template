"""Real record-reader output (Opus, 2026-12-12) on the fictional records, kept as regression data:
tests/fixtures/research/readings/<item>/source.md. `strong` and `weak` were made from the JSON fixtures."""

import re
import shutil

import pytest

from family_tree import source_schema as S

from conftest import FIX, load, verdict

R = FIX / "research"
ORIGINALS = {"act-1901-12": R / "russian_act" / "act_1901_death_ru.txt", "R0001": R / "inbox" / "R0001" / "note.md",
             "act-1890-4": R / "double_date" / "act_1890_birth_ru.txt",
             "act-1890-31": R / "illegible" / "act_1890_death_ru.txt", "strong": None, "weak": None}


def put(proj, item):
    d = proj / "research" / "inbox" / item
    d.mkdir(parents=True)
    shutil.copy(R / "readings" / item / "source.md", d)
    if ORIGINALS[item]:
        shutil.copy(ORIGINALS[item], d)
    return d / "source.md"


def person(meta, role):
    return next(p for p in meta["persons"] if p["role"] == role)


@pytest.mark.parametrize("item", ORIGINALS)
def test_readings_pass_the_schema(proj, item):
    assert S.check_file(put(proj, item)) == []


def test_russian_act(proj):
    meta, body, _ = S.parse(put(proj, "act-1901-12").read_text(encoding="utf-8"))
    assert meta["record_date"]["value"] == "19 MAR 1901" and meta["event_date"]["value"] == "18 MAR 1901"
    assert "умер в Вонхоцке Войцех Зелинский" in body["Transcription (original)"]
    assert "zmarł w Wąchocku Wojciech Zieliński" in body["Translation (Polish)"]
    assert meta["persons"] and all(f["confidence"] in S.CONFIDENCE for p in meta["persons"]
                                   for f in p.values() if isinstance(f, dict))


def test_double_date(proj):
    meta, _, _ = S.parse(put(proj, "act-1890-4").read_text(encoding="utf-8"))
    assert (meta["event_date"]["julian"], meta["event_date"]["value"]) == ("1 JAN 1890", "13 JAN 1890")
    assert (meta["record_date"]["julian"], meta["record_date"]["value"]) == ("3 JAN 1890", "15 JAN 1890")


def test_illegible_places_stay_gaps(proj):
    """The reader knew the tree says Gąsior and b. 1838; it must not have filled the gaps with that."""
    path = put(proj, "act-1890-31")
    meta, _, _ = S.parse(path.read_text(encoding="utf-8"))
    assert person(meta, "spouse").get("surname", {"value": ""})["value"] == ""
    assert person(meta, "deceased").get("age", {"value": ""})["value"] == ""
    assert meta["event_date"]["value"] == "1890" and len(meta["illegible"]) >= 4


def test_russian_act_from_inbox_to_tree(ft, proj):
    path = put(proj, "act-1901-12")
    code, out = ft("inbox", "register", "act-1901-12")
    assert code == 1 and "no match-verifier verdict" in out and path.exists()
    assert len(verdict(ft, proj, path)) == 1
    code, out = ft("inbox", "register", "act-1901-12")
    assert code == 0 and re.search(r"^LINK .*Wojciech Zieliński \(@I1@\)", out, re.M)
    assert "@I4@" not in out  # 'Katarzyna' without a surname is no lead to another Katarzyna
    cit = load(proj).find("@I1@").first("DEAT").first("SOUR")
    assert cit.get("PAGE") == "akt 12/1901" and cit.get("QUAY") == "3"
    assert ft("check-source")[0] == 0 and ft("validate")[0] == 0
    src = proj / "research" / "sources" / "S0002"
    assert (src / "act_1901_death_ru.txt").exists() and "@I1@" in (src / "source.md").read_text(encoding="utf-8")


def test_strong_is_a_proposal_and_weak_is_a_candidate(ft, proj):
    assert "[link] needs a match-verifier verdict" in ft("match", str(put(proj, "strong")))[1]
    out = ft("match", str(put(proj, "weak")))[1]
    assert out.startswith("CANDIDATE") and "[link]" not in out
