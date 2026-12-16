"""Validation: GEDCOM syntax (own parser + ged4py), references, and date logic.

Date rules only fire when they are broken for every possible date in the (approximate)
ranges, so ABT/BEF/AFT and missing data never cause false errors; borderline cases are
reported as warnings.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from . import gedcom
from .dates import DateError, DateRange, parse_date, years_between_max, years_between_min
from .tree import Tree

MIN_PARENT_AGE = 12
MAX_MOTHER_AGE = 55
MAX_FATHER_AGE = 80
MAX_LIFESPAN = 110
POSTHUMOUS_DAYS = 300  # a child may be born up to ~10 months after the father's death
MIN_MARRIAGE_AGE = 12

XREF_RE = re.compile(r"^@[A-Za-z0-9_]+@$")
POINTER_TAGS = {"FAMS": "FAM", "FAMC": "FAM", "HUSB": "INDI", "WIFE": "INDI", "CHIL": "INDI",
                "SOUR": "SOUR", "SUBM": "SUBM", "REPO": "REPO", "OBJE": "OBJE", "NOTE": "NOTE"}


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def render(self) -> str:
        lines = [f"ERROR: {e}" for e in self.errors] + [f"WARNING: {w}" for w in self.warnings]
        lines.append(f"{len(self.errors)} error(s), {len(self.warnings)} warning(s)")
        return "\n".join(lines)


def validate_file(path: str | Path) -> Report:
    rep = Report()
    p = Path(path)
    try:
        raw = p.read_bytes()
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        rep.errors.append(f"file is not valid UTF-8: {e}")
        return rep
    except OSError as e:
        rep.errors.append(str(e))
        return rep
    try:
        records = gedcom.parse(text)
    except gedcom.GedcomSyntaxError as e:
        rep.errors.append(f"syntax: {e}")
        return rep
    _check_with_ged4py(p, rep)
    validate_tree(Tree(records, p), rep)
    return rep


def _check_with_ged4py(path: Path, rep: Report) -> None:
    """Second, independent parser. Any exception means other software may reject the file."""
    try:
        from ged4py.parser import GedcomReader
    except ImportError:  # pragma: no cover
        rep.warnings.append("ged4py not installed; cross-check skipped")
        return
    try:
        with GedcomReader(str(path)) as reader:
            n = sum(1 for _ in reader.records0())
            for indi in reader.records0("INDI"):
                indi.name  # forces name parsing
        if n == 0:
            rep.errors.append("ged4py: no records found")
    except Exception as e:  # noqa: BLE001 - report whatever the other parser says
        rep.errors.append(f"ged4py could not parse the file: {e}")


def validate_tree(tree: Tree, rep: Report | None = None) -> Report:
    rep = rep or Report()
    _structure(tree, rep)
    _references(tree, rep)
    _dates(tree, rep)
    return rep


def _structure(tree: Tree, rep: Report) -> None:
    recs = tree.records
    if not recs or recs[0].tag != "HEAD":
        rep.errors.append("first record must be HEAD")
    if not recs or recs[-1].tag != "TRLR":
        rep.errors.append("last record must be TRLR")
    head = tree.header
    if head is not None:
        if head.get("GEDC.VERS") != "5.5.1":
            rep.errors.append(f"HEAD.GEDC.VERS is {head.get('GEDC.VERS')!r}, expected 5.5.1")
        if head.get("CHAR") != "UTF-8":
            rep.errors.append(f"HEAD.CHAR is {head.get('CHAR')!r}, expected UTF-8")
        if not head.get("SUBM"):
            rep.errors.append("HEAD.SUBM is required in GEDCOM 5.5.1")
    seen: set[str] = set()
    for r in recs:
        if r.tag in ("INDI", "FAM", "SOUR", "SUBM", "REPO", "OBJE", "NOTE") and not r.xref:
            rep.errors.append(f"{r.tag} record without xref id")
        if r.xref:
            if not XREF_RE.match(r.xref):
                rep.errors.append(f"bad xref {r.xref!r}")
            if r.xref in seen:
                rep.errors.append(f"duplicate xref {r.xref}")
            seen.add(r.xref)
    for indi in tree.people:
        if not indi.all("NAME"):
            rep.errors.append(f"{indi.xref}: person without NAME")
        if indi.get("SEX") not in ("M", "F", "U"):
            rep.warnings.append(f"{indi.xref}: SEX missing or not M/F/U")
    for fam in tree.families:
        if not (fam.get("HUSB") or fam.get("WIFE") or fam.all("CHIL")):
            rep.errors.append(f"{fam.xref}: empty family")
        elif not fam.all("CHIL") and not (fam.get("HUSB") and fam.get("WIFE")):
            rep.warnings.append(f"{fam.xref}: family with one partner and no children")


def _walk(node: gedcom.Node, owner: str):
    for c in node.children:
        yield owner, c
        yield from _walk(c, owner)


def _references(tree: Tree, rep: Report) -> None:
    for r in tree.records:
        for owner, node in _walk(r, r.xref or r.tag):
            want = POINTER_TAGS.get(node.tag)
            if want and node.value.startswith("@"):
                target = tree.find(node.value)
                if target is None:
                    rep.errors.append(f"{owner}: {node.tag} points to missing record {node.value}")
                elif target.tag != want:
                    rep.errors.append(f"{owner}: {node.tag} {node.value} is a {target.tag}, expected {want}")
    # links must be reciprocal
    for indi in tree.people:
        for tag, back in (("FAMS", ("HUSB", "WIFE")), ("FAMC", ("CHIL",))):
            for link in indi.all(tag):
                fam = tree.find(link.value)
                if fam is not None and fam.tag == "FAM" and not any(
                        n.value == indi.xref for t in back for n in fam.all(t)):
                    rep.errors.append(f"{indi.xref}: {tag} {fam.xref} but the family does not list this person")
    for fam in tree.families:
        for tag, back in (("HUSB", "FAMS"), ("WIFE", "FAMS"), ("CHIL", "FAMC")):
            for link in fam.all(tag):
                p = tree.find(link.value)
                if p is not None and p.tag == "INDI" and not any(n.value == fam.xref for n in p.all(back)):
                    rep.errors.append(f"{fam.xref}: {tag} {p.xref} but the person has no {back} {fam.xref}")
    for src in tree.sources:
        if not any(n.value == src.xref for r in tree.records for _, n in _walk(r, "") if n.tag == "SOUR"):
            rep.warnings.append(f"{src.xref}: source not cited anywhere")


def _event_date(tree: Tree, node: gedcom.Node, tag: str, rep: Report) -> DateRange | None:
    ev = node.first(tag)
    if ev is None:
        return None
    raw = ev.get("DATE")
    if not raw:
        return None
    try:
        return parse_date(raw)
    except DateError as e:
        rep.errors.append(f"{tree.label(node.xref)}: {tag} date: {e}")
        return None


def _dates(tree: Tree, rep: Report) -> None:
    births: dict[str, DateRange | None] = {}
    deaths: dict[str, DateRange | None] = {}
    for indi in tree.people:
        b = _event_date(tree, indi, "BIRT", rep) or _event_date(tree, indi, "BAPM", rep) \
            or _event_date(tree, indi, "CHR", rep)
        d = _event_date(tree, indi, "DEAT", rep)
        bu = _event_date(tree, indi, "BURI", rep)
        births[indi.xref], deaths[indi.xref] = b, d
        who = tree.label(indi.xref)
        if b and d and years_between_max(b, d) < 0:
            rep.errors.append(f"{who}: death ({d.years()}) before birth ({b.years()})")
        if b and d and years_between_min(b, d) > MAX_LIFESPAN:
            rep.errors.append(f"{who}: lifespan over {MAX_LIFESPAN} years")
        if d and bu and years_between_max(d, bu) < 0:
            rep.errors.append(f"{who}: burial before death")
        if b and bu and years_between_max(b, bu) < 0:
            rep.errors.append(f"{who}: burial before birth")

    for fam in tree.families:
        husb, wife = fam.get("HUSB"), fam.get("WIFE")
        marr = _event_date(tree, fam, "MARR", rep)
        _event_date(tree, fam, "DIV", rep)
        for p in (husb, wife):
            if not p or p not in births:
                continue
            b, d = births[p], deaths[p]
            if marr and b:
                if years_between_max(b, marr) < 0:
                    rep.errors.append(f"{tree.label(p)}: married ({marr.years()}) before birth ({b.years()})")
                elif years_between_max(b, marr) < MIN_MARRIAGE_AGE:
                    rep.errors.append(f"{tree.label(p)}: married younger than {MIN_MARRIAGE_AGE}")
            if marr and d and years_between_max(d, marr) > 0 and years_between_min(d, marr) > 0:
                rep.errors.append(f"{tree.label(p)}: married ({marr.years()}) after death ({d.years()})")
        for chil in fam.all("CHIL"):
            c = chil.value
            cb = births.get(c)
            if cb is None:
                continue
            for p, max_age in ((husb, MAX_FATHER_AGE), (wife, MAX_MOTHER_AGE)):
                if not p or p not in births:
                    continue
                pb, pd = births[p], deaths[p]
                role = "father" if p == husb else "mother"
                if pb:
                    if years_between_max(pb, cb) < 0:
                        rep.errors.append(f"{tree.label(c)}: born ({cb.years()}) before their {role} "
                                          f"{tree.label(p)} ({pb.years()})")
                    elif years_between_max(pb, cb) < MIN_PARENT_AGE:
                        rep.errors.append(f"{tree.label(c)}: {role} {tree.label(p)} would be younger "
                                          f"than {MIN_PARENT_AGE} at the birth")
                    elif years_between_min(pb, cb) > max_age:
                        rep.errors.append(f"{tree.label(c)}: {role} {tree.label(p)} would be older "
                                          f"than {max_age} at the birth")
                if pd:
                    grace = POSTHUMOUS_DAYS if role == "father" else 0
                    if cb.lo - pd.hi > grace:
                        rep.errors.append(f"{tree.label(c)}: born ({cb.years()}) after their {role} "
                                          f"{tree.label(p)} died ({pd.years()})")
