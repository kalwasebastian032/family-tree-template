from conftest import load


def test_add_person_with_maiden_name_and_approximate_date(ft, proj):
    code, out = ft("add-person", "--given", "Bronisława", "--surname", "Kaczmarczyk",
                   "--married-surname", "Zielińska", "--sex", "K", "--birth-date", "ABT 1905",
                   "--birth-place", "Wąchock")
    assert code == 0
    xref = out.strip()
    t = load(proj)
    p = t.find(xref)
    name = t.name_of(p)
    assert (name.given, name.surname, name.married) == ("Bronisława", "Kaczmarczyk", ["Zielińska"])
    assert p.get("SEX") == "F" and p.get("BIRT.DATE") == "ABT 1905"
    assert ft("validate")[0] == 0


def test_person_without_dates_is_valid(ft, proj):
    code, out = ft("add-person", "--given", "Ignacy", "--surname", "Żak", "--sex", "M")
    assert code == 0
    assert ft("validate")[0] == 0


def test_invalid_date_is_rejected(ft):
    code, out = ft("add-person", "--given", "X", "--surname", "Y", "--birth-date", "1885-03-12")
    assert code == 2 and "unrecognised date" in out


def test_edit_person_sets_and_clears_fields(ft, proj):
    assert ft("edit-person", "I7", "--death-date", "BEF 1950", "--death-place", "Mirzec")[0] == 0
    assert load(proj).find("@I7@").get("DEAT.PLAC") == "Mirzec"
    assert ft("edit-person", "I7", "--death-place", "")[0] == 0
    p = load(proj).find("@I7@")
    assert p.get("DEAT.PLAC") == "" and p.get("DEAT.DATE") == "BEF 1950"


def test_relations_parent_child_spouse_and_second_marriage(ft, proj):
    _, a = ft("add-person", "--given", "Piotr", "--surname", "Zieliński", "--sex", "M", "--birth-date", "1928")
    _, w1 = ft("add-person", "--given", "Ewa", "--surname", "Mróz", "--sex", "F")
    _, w2 = ft("add-person", "--given", "Teresa", "--surname", "Kos", "--sex", "F")
    _, kid = ft("add-person", "--given", "Marek", "--surname", "Zieliński", "--sex", "M", "--birth-date", "1960")
    a, w1, w2, kid = (x.strip() for x in (a, w1, w2, kid))
    # Piotr is a child of Stanisław (I8) and Helena (I9)
    assert ft("add-relation", "child", "I8", a, "--other-parent", "I9")[0] == 0
    code, f1 = ft("add-relation", "spouse", a, w1, "--marr-date", "1955", "--divorced")
    code2, f2 = ft("add-relation", "spouse", a, w2, "--marr-date", "1965")
    assert code == code2 == 0 and f1 != f2
    # with two marriages the CLI needs to know which one
    code, out = ft("add-relation", "parent", kid, a)
    assert code == 2 and "several families" in out
    assert ft("add-relation", "parent", kid, a, "--other-parent", w1)[0] == 0
    t = load(proj)
    piotr = t.find(a)
    assert {p.xref for p in t.parents_of(piotr)} == {"@I8@", "@I9@"}
    assert {s.xref for s in t.spouses_of(piotr)} == {w1, w2}
    assert [c.xref for c in t.children_of(t.find(w1))] == [kid]
    assert ft("validate")[0] == 0
