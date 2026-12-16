import shutil

import pytest

from family_tree.tree import Tree


@pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz not installed")
def test_svg_contains_every_person_with_polish_characters(ft, proj):
    code, out = ft("render")
    assert code == 0
    svg = (proj / "output" / "tree.svg").read_text(encoding="utf-8")
    t = Tree.load(proj / "data" / "family.ged")
    for p in t.people:
        n = t.name_of(p)
        assert n.full in svg, n.full
    for word in ("Łukasik", "Ślusarczyk", "Żak", "Wąchock", "Gąsior", "Iłża"):
        assert word in svg
