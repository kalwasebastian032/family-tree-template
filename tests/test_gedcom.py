from family_tree import gedcom
from family_tree.dates import DateError, parse_date

from conftest import FIX


def test_sample_round_trips_byte_for_byte():
    text = (FIX / "sample.ged").read_text(encoding="utf-8")
    assert gedcom.dumps(gedcom.parse(text)) == text


def test_multiline_and_long_values_fold_with_cont_and_conc():
    n = gedcom.Node("NOTE")
    long = "słowo " * 60
    n.set_text("first line\n" + long.strip())
    out = gedcom.dumps([n])
    assert "1 CONT " in out and "1 CONC " in out
    assert all(len(line) <= 255 for line in out.splitlines())
    assert gedcom.parse(out)[0].text == "first line\n" + long.strip()


def test_level_jump_is_a_syntax_error():
    try:
        gedcom.parse("0 HEAD\n2 VERS 5.5.1\n")
    except gedcom.GedcomSyntaxError as e:
        assert "line 2" in str(e)
    else:
        raise AssertionError("expected an error")


def test_date_forms():
    assert parse_date("14 FEB 1868").exact
    assert parse_date("ABT 1880").lo_year == 1878 and parse_date("ABT 1880").hi_year == 1882
    assert parse_date("BEF 1900").hi_year == 1899
    assert parse_date("AFT 1900").lo_year == 1901
    assert parse_date("BET 1898 AND 1900").years() == "1898–1900"
    assert parse_date("MAR 1901").lo_year == 1901
    for bad in ("1868-02-14", "31 FEB 1868", "ABT", "BET 1900 AND 1890"):
        try:
            parse_date(bad)
        except DateError:
            continue
        raise AssertionError(bad)
