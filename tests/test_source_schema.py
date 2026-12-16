"""source.md schema (ft check-source) and the claims derived from a reading."""

import copy
from pathlib import Path

import pytest

from family_tree import source_schema as S

REPO = Path(__file__).parent.parent
f = lambda v, c="high", **k: {"value": v, "confidence": c, **k}  # noqa: E731

META = {
    "schema": "1", "id": "R0009", "title": "Akt urodzenia nr 7/1890 (FICTIONAL)", "kind": "document",
    "record_type": "birth", "reader": "record-reader", "accessed": "2026-12-12", "language": "ru", "quay": "3",
    "files": [], "act_number": f("7"), "record_date": f("14 JAN 1890", julian="2 JAN 1890"),
    "event_date": f("13 JAN 1890", julian="1 JAN 1890", written="1/13 января 1890"), "place": f("Wąchock"),
    "persons": [
        {"role": "child", "sex": "F", "given": f("Anna"), "surname": f("Zielińska")},
        {"role": "father", "given": f("Józef"), "surname": f("Zieliński"), "age": f("22")},
        {"role": "mother", "given": f("Agnieszka"), "surname": f("Łukasik", "low")}],
    "illegible": [], "candidates": ["I5: name, place"]}
BODY = {"Transcription (original)": "Состоялось …", "Translation (Polish)": "Działo się …"}


def errors(change=None, body=None):
    meta = copy.deepcopy(META)
    if change:
        change(meta)
    return S.check_text(S.dump(meta, {**BODY, **(body or {})}))


def test_valid_file_round_trips():
    text = S.dump(META, BODY)
    meta, sections, heading = S.parse(text)
    assert S.check_text(text) == [] and meta == META
    assert S.dump(meta, sections) == text and heading.startswith("R0009: ")


@pytest.mark.parametrize("change, expected", [
    (lambda m: m.pop("language"), "missing field language"),
    (lambda m: m.pop("event_date"), "missing field event_date"),
    (lambda m: m.update(place=None), "missing field place"),
    (lambda m: m["place"].update(confidence="certain"), "confidence 'certain' is not one of"),
    (lambda m: m["place"].pop("confidence"), "confidence None"),
    (lambda m: m.update(act_number=f("", "high")), "empty value must have confidence low"),
    (lambda m: m.update(event_date=f("13.01.1890")), "unrecognised date"),
    (lambda m: m.update(event_date=f("1 JAN 1890", julian="1 JAN 1890")), "is 13 JAN 1890 Gregorian"),
    (lambda m: m["persons"].pop(0), "exactly one child"),
    (lambda m: m["persons"][0].update(role="kid"), "needs a role"),
    (lambda m: m["persons"][1]["age"].update(value="22 lat"), "whole years"),
    (lambda m: m.update(quay="4"), "quay"),
    (lambda m: m.update(kind="scan"), "kind"),
    (lambda m: m.update(accessed="12.12.2026"), "accessed"),
])
def test_errors_are_reported(change, expected):
    assert any(expected in e for e in errors(change)), errors(change)


def test_body_rules():
    assert any("Translation" in e for e in errors(body={"Translation (Polish)": ""}))
    assert any("illegible" in e for e in errors(body={"Transcription (original)": "Марианны […]"}))
    assert not errors(lambda m: m.update(illegible=["surname"]), {"Transcription (original)": "Марианны […]"})
    broken = S.dump(META, BODY).replace("## Notes", "## Uwagi")
    assert any("sections must be" in e for e in S.check_text(broken))


def test_syntax_slips_are_errors_not_guesses():
    good = S.dump(META, BODY)
    assert "line 1" in S.check_text(good[4:])[0]
    assert "double quotes" in S.check_text(good.replace('title: "Akt urodzenia', "title: Akt: "))[0]
    assert "duplicate key" in S.check_text(good.replace('quay: "3"', 'quay: "3"\nquay: "2"'))[0]


def test_julian_dates():
    assert S.julian_to_gregorian("1 JAN 1890") == "13 JAN 1890"
    assert S.julian_to_gregorian("6 MAR 1901") == "19 MAR 1901"
    assert S.julian_to_gregorian("JAN 1890") is None


def test_claims_leave_out_low_confidence_facts():
    child, father, mother = S.to_finding(S.dump(META, BODY))["claims"]
    assert child["birth"] == {"date": "13 JAN 1890", "place": "Wąchock"} and child["event"] == "BIRT"
    assert child["page"] == "akt 7/1890" and child["quay"] == 3
    assert child["mother"] == {"given": "Agnieszka"}          # the low-confidence maiden name is no fact
    assert father["birth"] == {"date": "ABT 1868"}
    assert mother["surname"] == "Łukasik"                     # …but is kept, or the name match would widen


def test_cli_checks_folder_id_and_files(ft, proj):
    d = proj / "research" / "sources" / "R0009"
    d.mkdir(parents=True)
    (d / "source.md").write_text(S.dump(META, BODY), encoding="utf-8")
    assert ft("check-source")[0] == 0
    (d / "source.md").write_text(S.dump({**META, "id": "S0001", "files": ["scan.jpg"]}, BODY), encoding="utf-8")
    code, out = ft("check-source", str(d / "source.md"))
    assert code == 1 and "folder name" in out and "scan.jpg is not in" in out
    assert ft("match", str(d / "source.md"))[0] == 2  # an invalid reading never reaches the matcher


def test_add_source_writes_a_valid_file(ft, proj):
    assert ft("add-source", "--kind", "oral", "--informant", "mama", "--excerpt", "babcia: Helena")[0] == 0
    code, out = ft("check-source")
    assert code == 0 and "1 file(s), 0 with errors" in out


def test_sources_in_the_repository_are_valid():
    paths = sorted((REPO / "research" / "sources").glob("*/source.md"))
    assert {p.parent.name: S.check_file(p) for p in paths if S.check_file(p)} == {}


def test_browser_actions_have_their_own_limit(ft, proj):
    row = ("log-search", "--tool", "built-in browser x", "--query", "q", "--result", "ok", "--browser")
    for _ in range(40):
        assert ft(*row)[0] == 0
    code, out = ft(*row)
    assert code == 1 and "browser action limit" in out
    assert ft("log-search", "--tool", "wikitree", "--query", "q", "--result", "0", "--external", "--cap", "1")[0] == 0
    assert ft("session-start", "I5")[0] == 0
    code, out = ft(*row)
    assert code == 0 and "this session: 1/40" in out
