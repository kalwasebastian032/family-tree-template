import shutil

from family_tree.research import list_requests

from conftest import FIX, load, verdict


def test_request_then_inbox_item_is_processed(ft, proj):
    code, rid = ft("request", "add", "--title", "Marriage of Stanisław Zieliński",
                   "--why", "Geneteka needs manual searching", "--url", "https://geneteka.genealodzy.pl/",
                   "--how", "Region: świętokrzyskie; surname Zieliński; first name Stanisław; type: małżeństwa",
                   "--look-for", "spouse name and parents", "--person", "@I8@")
    assert code == 0 and rid.strip() == "R0001"
    inbox = proj / "research" / "inbox" / "R0001"
    assert inbox.is_dir()
    # the user drops a note; the model writes extraction.json after reading it
    for f in (FIX / "research" / "inbox" / "R0001").iterdir():
        shutil.copy(f, inbox / f.name)
    code, out = ft("inbox", "list")
    assert "R0001: extraction.json, note.md" in out

    verdict(ft, proj, inbox / "extraction.json")
    code, out = ft("inbox", "register", "R0001")
    assert code == 0, out
    assert out.count("LINK") == 2, out
    t = load(proj)
    assert t.citations_of(t.find("@I8@")) and t.citations_of(t.find("@I9@"))
    sdir = proj / "research" / "sources" / "S0002"
    assert (sdir / "note.md").exists() and not (sdir / "extraction.json").exists()
    assert list_requests(proj) == [("R0001", "done", "Marriage of Stanisław Zieliński")]
    assert "Outcome" in (proj / "research" / "REQUESTS.md").read_text(encoding="utf-8")
    assert not inbox.exists() and (proj / "research" / "inbox" / "_processed" / "R0001").exists()
    assert ft("inbox", "list")[1].strip() == "inbox is empty"
    assert ft("validate")[0] == 0


def test_inbox_item_without_extraction_is_refused(ft, proj):
    item = proj / "research" / "inbox" / "photo1"
    item.mkdir(parents=True)
    (item / "scan.jpg").write_bytes(b"\xff\xd8fake")
    code, out = ft("inbox", "register", "photo1")
    assert code == 2 and "record-reader" in out


def test_marriage_claims_are_cited_on_the_family(ft, proj):
    item = proj / "research" / "inbox" / "R0001"
    item.mkdir(parents=True)
    for f in (FIX / "research" / "inbox" / "R0001").iterdir():
        shutil.copy(f, item / f.name)
    verdict(ft, proj, item / "extraction.json")
    assert ft("inbox", "register", "R0001")[0] == 0
    t = load(proj)
    fam = next(f for f in t.families if f.get("HUSB") == "@I8@")
    cits = fam.first("MARR").all("SOUR")
    assert len(cits) == 1 and cits[0].get("PAGE") == "akt 41/1922"  # deduplicated for groom and bride
    assert t.find("@I8@").first("MARR") is None
