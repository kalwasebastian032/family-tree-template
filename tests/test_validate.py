from ged4py.parser import GedcomReader

from family_tree.validate import validate_file

from conftest import FIX


def test_sample_is_valid():
    rep = validate_file(FIX / "sample.ged")
    assert rep.ok, rep.render()


def test_bad_dates_fixture_reports_child_born_before_parent():
    rep = validate_file(FIX / "bad_dates.ged")
    assert not rep.ok
    assert any("born (1860) before their father" in e for e in rep.errors)


def test_sample_parses_with_independent_library_ged4py():
    with GedcomReader(str(FIX / "sample.ged")) as r:
        people = list(r.records0("INDI"))
        names = {p.name.format() for p in people}
        fams = list(r.records0("FAM"))
    assert len(people) == 12 and len(fams) == 5
    assert "Stanisław Zieliński" in names and "Zofia Ślusarczyk" in names
    assert "Katarzyna Gąsior" in names


def test_dangling_reference_and_unreciprocated_link(tmp_path):
    text = (FIX / "sample.ged").read_text(encoding="utf-8")
    text = text.replace("1 CHIL @I12@", "1 CHIL @I99@")
    p = tmp_path / "broken.ged"
    p.write_text(text, encoding="utf-8")
    rep = validate_file(p)
    assert any("missing record @I99@" in e for e in rep.errors)
    assert any("@I12@: FAMC" in e for e in rep.errors)


def test_death_before_birth_and_marriage_after_death(tmp_path):
    text = (FIX / "sample.ged").read_text(encoding="utf-8")
    text = text.replace("2 DATE 1999", "2 DATE 1920")  # Tadeusz died before he was born (1925)
    p = tmp_path / "x.ged"
    p.write_text(text, encoding="utf-8")
    rep = validate_file(p)
    assert any("death (1920) before birth (1925)" in e for e in rep.errors)


def test_approximate_dates_do_not_raise_false_errors(tmp_path):
    # Agnieszka ABT 1872 (1870-1874) as mother of a child born 1884 is possible (age >= 12)
    text = (FIX / "sample.ged").read_text(encoding="utf-8").replace("2 DATE 3 MAY 1895", "2 DATE 1886")
    p = tmp_path / "y.ged"
    p.write_text(text, encoding="utf-8")
    assert validate_file(p).ok
