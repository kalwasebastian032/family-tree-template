import json
import shutil

from family_tree.names import given_key, place_key, same_surname, terms, transliterate

from conftest import FIX, load, verdict

ACT = FIX / "research" / "russian_act"


def test_transliteration_and_name_equivalents():
    assert transliterate("Зелинский") == "Zelinskij"
    assert same_surname("Зелинский", "Zieliński")
    assert same_surname("Вуйцик", "Wójcik")
    assert given_key("Войцех") == given_key("Wojciech")
    assert given_key("Матвей") == given_key("Mateusz")
    assert place_key("Вонхоцк") == place_key("Wąchock")


def test_dictionary_covers_key_words_of_the_act():
    text = (ACT / "act_1901_death_ru.txt").read_text(encoding="utf-8")
    t = terms()
    for word in ("марта", "состоялось", "явились", "умер", "оставив после себя", "вдову",
                 "урожденной"[:-2], "от роду", "неграмотны"):
        found = any(k.startswith(word) or word in k for k in {**t["phrases"], **t["months"]})
        assert found, word
    assert "Войцех" in text and "Вуйцик" in text


def test_russian_act_through_inbox_links_to_wojciech(ft, proj):
    item = proj / "research" / "inbox" / "act-1901-12"
    item.mkdir(parents=True)
    shutil.copy(ACT / "act_1901_death_ru.txt", item)
    shutil.copy(ACT / "expected_extraction.json", item / "extraction.json")
    verdict(ft, proj, item / "extraction.json")
    code, out = ft("inbox", "register", "act-1901-12")
    assert code == 0, out
    assert out.startswith("LINK") and "Wojciech Zieliński (@I1@)" in out
    assert "5 independent facts" in out and "spouse Марианна = Marianna Wójcik" in out
    t = load(proj)
    deat = t.find("@I1@").first("DEAT")
    assert deat.first("SOUR").get("PAGE") == "akt 12/1901"
    src = (proj / "research" / "sources" / "S0002" / "source.md").read_text(encoding="utf-8")
    assert "умер в Вонхоцке Войцех Зелинский" in src          # original Cyrillic kept
    assert "zmarł w Wąchocku Wojciech Zieliński" in src       # Polish translation
    assert "confidence_note: \"high for names" in src
    assert (proj / "research" / "sources" / "S0002" / "act_1901_death_ru.txt").exists()
    assert ft("validate")[0] == 0
