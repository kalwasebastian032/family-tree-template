from family_tree.report import generations, person_gaps, plausibly_living

from conftest import load


def test_generations_oldest_first_and_partners_aligned(ft, proj):
    # add a father for Helena (I9): she must stay in Stanisław's generation, her father one above
    _, m = ft("add-person", "--given", "Michał", "--surname", "Żak", "--sex", "M")
    ft("add-relation", "parent", "I9", m.strip())
    t = load(proj)
    g = generations(t)
    assert g["@I1@"] == g["@I4@"] == 1
    assert g["@I5@"] == g["@I7@"] == 2
    assert g["@I8@"] == g["@I9@"] == g["@I10@"] == 3
    assert g["@I12@"] == 4 and g[m.strip()] == 2


def test_gaps_and_living_estimate(ft, proj):
    t = load(proj)
    gaps = person_gaps(t)
    assert "birth date" in gaps["@I4@"] and "any source" in gaps["@I4@"]
    assert "marriage date with Katarzyna Gąsior" in gaps["@I3@"]
    assert not plausibly_living(t.find("@I4@"), t)  # no dates, but her daughter was born ~1872
    assert plausibly_living(t.find("@I12@"), t)
    code, out = ft("gaps")
    assert code == 0 and "ask: Krystyna Zielińska (@I12@)" in out
