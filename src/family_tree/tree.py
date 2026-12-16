"""Family tree operations on top of the GEDCOM node model.

Conventions (see DECISIONS.md):
- People: @I<n>@, families: @F<n>@, sources: @S<nnnn>@ (same id as research/sources/<id>/).
- The primary NAME is the birth name (TYPE birth); a married name is a second NAME with TYPE married.
- Citations: `2 SOUR @S0001@ / 3 PAGE <signature, act no.> / 3 QUAY <0-3>` under the event or NAME,
  or `1 SOUR` directly on the person when no event is given.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from . import gedcom
from .dates import DateError, parse_date
from .gedcom import Node

EVENTS = {"BIRT": "birth", "DEAT": "death", "BURI": "burial", "BAPM": "baptism", "CHR": "christening"}
FAMILY_EVENTS = {"MARR": "marriage", "DIV": "divorce"}
SUBMITTER = "@U1@"


class TreeError(ValueError):
    pass


def empty_records(note: str | None = None) -> list[Node]:
    head = Node("HEAD")
    sour = head.add("SOUR", "FAMILY_TREE")
    sour.add("NAME", "family-tree CLI")
    sour.add("VERS", "0.1.0")
    head.add("DATE", date.today().strftime("%d %b %Y").upper())
    head.add("SUBM", SUBMITTER)
    g = head.add("GEDC")
    g.add("VERS", "5.5.1")
    g.add("FORM", "LINEAGE-LINKED")
    head.add("CHAR", "UTF-8")
    head.add("LANG", "Polish")
    if note:
        head.add("NOTE", note)
    subm = Node("SUBM", xref=SUBMITTER)
    subm.add("NAME", "family-tree")
    return [head, subm, Node("TRLR")]


@dataclass
class Name:
    given: str
    surname: str
    married: list[str]

    @property
    def full(self) -> str:
        return " ".join(p for p in (self.given, self.surname) if p) or "(unknown)"


class Tree:
    def __init__(self, records: list[Node], path: Path | None = None):
        self.records = records
        self.path = path

    # --- io -------------------------------------------------------------------
    @classmethod
    def load(cls, path: str | Path) -> Tree:
        p = Path(path)
        if not p.exists():
            raise TreeError(f"{p} does not exist (create it with `ft init`)")
        return cls(gedcom.load(p), p)

    def save(self, path: str | Path | None = None) -> None:
        target = Path(path) if path else self.path
        if target is None:
            raise TreeError("no path to save to")
        head = self.header
        if head is not None:
            head.set("DATE", date.today().strftime("%d %b %Y").upper())
        gedcom.save(self.records, target)

    # --- lookup ---------------------------------------------------------------
    @property
    def header(self) -> Node | None:
        return next((r for r in self.records if r.tag == "HEAD"), None)

    def by_tag(self, tag: str) -> list[Node]:
        return [r for r in self.records if r.tag == tag]

    @property
    def people(self) -> list[Node]:
        return self.by_tag("INDI")

    @property
    def families(self) -> list[Node]:
        return self.by_tag("FAM")

    @property
    def sources(self) -> list[Node]:
        return self.by_tag("SOUR")

    def find(self, xref: str) -> Node | None:
        x = norm_xref(xref)
        return next((r for r in self.records if r.xref == x), None)

    def need(self, xref: str, tag: str) -> Node:
        node = self.find(xref)
        if node is None or node.tag != tag:
            raise TreeError(f"no {tag} record {norm_xref(xref)}")
        return node

    def _next_xref(self, prefix: str, width: int = 0) -> str:
        nums = [int(m.group(1)) for r in self.records if r.xref
                for m in [re.fullmatch(rf"@{prefix}(\d+)@", r.xref)] if m]
        n = max(nums, default=0) + 1
        return f"@{prefix}{n:0{width}d}@"

    def _insert(self, node: Node) -> Node:
        # keep records grouped: HEAD, SUBM, INDI, FAM, SOUR, others, TRLR
        order = {"HEAD": 0, "SUBM": 1, "INDI": 2, "FAM": 3, "SOUR": 4, "TRLR": 9}
        rank = order.get(node.tag, 5)
        idx = len(self.records)
        for i, r in enumerate(self.records):
            if order.get(r.tag, 5) > rank:
                idx = i
                break
        self.records.insert(idx, node)
        return node

    # --- people ---------------------------------------------------------------
    @staticmethod
    def name_of(indi: Node) -> Name:
        given, surname, married = "", "", []
        for n in indi.all("NAME"):
            m = re.match(r"^(.*?)/(.*)/(.*)$", n.value)
            g = (m.group(1) + m.group(3)).strip() if m else n.value.strip()
            s = m.group(2).strip() if m else ""
            g = n.get("GIVN") or g
            s = n.get("SURN") or s
            if n.get("TYPE").lower() == "married":
                if s:
                    married.append(s)
                given = given or g
            elif not (given or surname):
                given, surname = g, s
        return Name(given, surname, married)

    def label(self, xref: str) -> str:
        node = self.find(xref)
        return f"{self.name_of(node).full} ({node.xref})" if node else xref

    def add_person(self, given: str = "", surname: str = "", sex: str = "U", **facts: str) -> Node:
        if not (given or surname):
            raise TreeError("a person needs at least a given name or a surname")
        indi = Node("INDI", xref=self._next_xref("I"))
        self._insert(indi)
        self._set_name(indi, given, surname)
        indi.add("SEX", _sex(sex))
        self.edit_person(indi.xref, **facts)
        return indi

    def _set_name(self, indi: Node, given: str, surname: str) -> None:
        name = next((n for n in indi.all("NAME") if n.get("TYPE").lower() != "married"), None)
        if name is None:
            name = indi.add("NAME", "", index=0)
        name.value = f"{given} /{surname}/".strip()
        name.remove("GIVN")
        name.remove("SURN")
        sub = [c for c in name.children]
        name.children = []
        if given:
            name.add("GIVN", given)
        if surname:
            name.add("SURN", surname)
        name.set("TYPE", "birth")
        name.children += [c for c in sub if c.tag not in ("GIVN", "SURN", "TYPE")]

    def edit_person(self, xref: str, *, given: str | None = None, surname: str | None = None,
                    sex: str | None = None, married_surname: str | None = None,
                    note: str | None = None, occupation: str | None = None, **events: str | None) -> Node:
        """Set fields that are not None. An empty string clears the field.

        Event keywords: birth_date, birth_place, death_date, death_place, burial_date, burial_place,
        baptism_date, baptism_place; `died=True` marks a death without date (DEAT Y).
        """
        indi = self.need(xref, "INDI")
        if given is not None or surname is not None:
            cur = self.name_of(indi)
            self._set_name(indi, cur.given if given is None else given,
                           cur.surname if surname is None else surname)
        if sex is not None:
            indi.set("SEX", _sex(sex))
        if married_surname is not None:
            indi.children = [c for c in indi.children
                             if not (c.tag == "NAME" and c.get("TYPE").lower() == "married")]
            if married_surname:
                g = self.name_of(indi).given
                n = Node("NAME", f"{g} /{married_surname}/".strip())
                if g:
                    n.add("GIVN", g)
                n.add("SURN", married_surname)
                n.add("TYPE", "married")
                idx = max(i for i, c in enumerate(indi.children) if c.tag == "NAME") + 1
                indi.children.insert(idx, n)
        if occupation is not None:
            indi.remove("OCCU")
            if occupation:
                indi.add("OCCU", occupation)
        died = events.pop("died", None)
        tags = {v: k for k, v in EVENTS.items()}
        for key, value in events.items():
            if value is None:
                continue
            ev_name, _, part = key.rpartition("_")
            if ev_name not in tags or part not in ("date", "place"):
                raise TreeError(f"unknown field {key}")
            self._set_event(indi, tags[ev_name], part, value)
        if died and indi.first("DEAT") is None:
            indi.add("DEAT", "Y")
        if note is not None:
            indi.remove("NOTE")
            if note:
                indi.add("NOTE", note)
        return indi

    @staticmethod
    def _set_event(owner: Node, tag: str, part: str, value: str) -> None:
        if part == "date" and value:
            try:
                parse_date(value)
            except DateError as e:
                raise TreeError(f"{tag} date: {e}") from None
        sub = "DATE" if part == "date" else "PLAC"
        ev = owner.first(tag)
        if ev is None:
            if not value:
                return
            ev = owner.add(tag)
        if value:
            ev.set(sub, value)
            ev.value = ""
        else:
            ev.remove(sub)
            if not ev.children and not ev.value:
                owner.children.remove(ev)

    # --- families -------------------------------------------------------------
    def families_of(self, indi: Node, tag: str = "FAMS") -> list[Node]:
        return [f for f in (self.find(n.value) for n in indi.all(tag)) if f is not None]

    def parents_of(self, indi: Node) -> list[Node]:
        out = []
        for fam in self.families_of(indi, "FAMC"):
            for t in ("HUSB", "WIFE"):
                p = self.find(fam.get(t))
                if p is not None:
                    out.append(p)
        return out

    def spouses_of(self, indi: Node) -> list[Node]:
        out = []
        for fam in self.families_of(indi):
            for t in ("HUSB", "WIFE"):
                x = fam.get(t)
                if x and x != indi.xref and self.find(x) is not None:
                    out.append(self.find(x))
        return out

    def children_of(self, indi: Node) -> list[Node]:
        return [c for fam in self.families_of(indi) for c in (self.find(n.value) for n in fam.all("CHIL")) if c]

    def _new_family(self) -> Node:
        return self._insert(Node("FAM", xref=self._next_xref("F")))

    def _put_partner(self, fam: Node, indi: Node) -> None:
        if indi.xref in (fam.get("HUSB"), fam.get("WIFE")):
            return
        sex = indi.get("SEX")
        slots = ["HUSB"] if sex == "M" else ["WIFE"] if sex == "F" else ["HUSB", "WIFE"]
        for slot in slots:
            if not fam.get(slot):
                # HUSB before WIFE before CHIL
                idx = 0 if slot == "HUSB" else (1 if fam.first("HUSB") else 0)
                fam.children.insert(idx, Node(slot, indi.xref))
                if not any(n.value == fam.xref for n in indi.all("FAMS")):
                    indi.add("FAMS", fam.xref)
                return
        raise TreeError(f"family {fam.xref} already has a {'/'.join(slots)}; pass --family or create another")

    def _add_child(self, fam: Node, child: Node) -> None:
        if any(n.value == child.xref for n in fam.all("CHIL")):
            return
        fam.add("CHIL", child.xref)
        if not any(n.value == fam.xref for n in child.all("FAMC")):
            child.add("FAMC", fam.xref)

    def link_parent(self, child_x: str, parent_x: str, family: str | None = None,
                    other_parent: str | None = None) -> Node:
        child = self.need(child_x, "INDI")
        parent = self.need(parent_x, "INDI")
        if child is parent:
            raise TreeError("a person cannot be their own parent")
        other = self.need(other_parent, "INDI") if other_parent else None
        fam: Node | None = self.need(family, "FAM") if family else None
        if fam is None:
            for f in self.families_of(child, "FAMC"):
                partners = {f.get("HUSB"), f.get("WIFE")} - {""}
                if parent.xref in partners or (other and other.xref in partners) or not other:
                    fam = f
                    break
        if fam is None:
            own = self.families_of(parent)
            if other:
                own = [f for f in own if other.xref in (f.get("HUSB"), f.get("WIFE"))]
            if len(own) == 1:
                fam = own[0]
            elif len(own) > 1:
                raise TreeError(f"{self.label(parent.xref)} has several families "
                                f"({', '.join(f.xref for f in own)}); pass --family or --other-parent")
        if fam is None:
            fam = self._new_family()
        self._put_partner(fam, parent)
        if other:
            self._put_partner(fam, other)
        self._add_child(fam, child)
        return fam

    def link_spouses(self, a_x: str, b_x: str, marr_date: str = "", marr_place: str = "",
                     divorced: bool = False) -> Node:
        a, b = self.need(a_x, "INDI"), self.need(b_x, "INDI")
        if a is b:
            raise TreeError("a person cannot marry themselves")
        fam = next((f for f in self.families_of(a) if b.xref in (f.get("HUSB"), f.get("WIFE"))), None)
        if fam is None:
            # reuse a family where a is the only partner (e.g. created by link_parent)
            fam = next((f for f in self.families_of(a)
                        if not (f.get("HUSB") and f.get("WIFE"))), None) or self._new_family()
            self._put_partner(fam, a)
            self._put_partner(fam, b)
        if marr_date or marr_place:
            if fam.first("MARR") is None:
                idx = max((i for i, c in enumerate(fam.children) if c.tag in ("HUSB", "WIFE", "CHIL")), default=-1) + 1
                fam.children.insert(idx, Node("MARR"))
            if marr_date:
                self._set_event(fam, "MARR", "date", marr_date)
            if marr_place:
                self._set_event(fam, "MARR", "place", marr_place)
        elif fam.first("MARR") is None:
            fam.add("MARR", "Y")
        if divorced and fam.first("DIV") is None:
            fam.add("DIV", "Y")
        return fam

    # --- sources & citations --------------------------------------------------
    def next_source_id(self) -> str:
        return self._next_xref("S", 4).strip("@")

    def add_source_record(self, sid: str, title: str, author: str = "", publication: str = "",
                          url: str = "", repository: str = "") -> Node:
        xref = f"@{sid}@"
        if self.find(xref):
            raise TreeError(f"source {xref} already exists")
        s = Node("SOUR", xref=xref)
        s.add("TITL", title)
        if author:
            s.add("AUTH", author)
        if publication or repository:
            s.add("PUBL", "; ".join(p for p in (repository, publication) if p))
        if url:
            s.add("NOTE", f"URL: {url}")
        s.add("NOTE", f"Evidence folder: research/sources/{sid}/source.md")
        s.add("REFN", sid)
        return self._insert(s)

    def cite(self, sid: str, target_x: str, event: str | None = None, page: str = "",
             quay: int | None = None, note: str = "", replace: bool = False) -> Node:
        """replace: rewrite QUAY and NOTE of an existing citation with the same source and page."""
        src = self.need(f"@{sid.strip('@')}@", "SOUR")
        target = self.find(target_x)
        if target is None or target.tag not in ("INDI", "FAM"):
            raise TreeError(f"no person or family {norm_xref(target_x)}")
        owner = target
        if event and event.upper() in FAMILY_EVENTS and target.tag == "INDI":
            raise TreeError(f"{event} is a family event: cite it on the family id, not on {target.xref}")
        if event:
            ev = event.upper()
            if ev == "NAME":
                owner = target.first("NAME") or target
            else:
                owner = target.first(ev)
                if owner is None:
                    owner = target.add(ev, "Y")
        if quay is not None and quay not in (0, 1, 2, 3):
            raise TreeError("QUAY must be 0, 1, 2 or 3")
        same = [c for c in owner.all("SOUR") if c.value == src.xref and c.get("PAGE", "") == page]
        if replace:
            if not same:
                raise TreeError(f"no citation of {src.xref} with this page to replace")
            c = same[0]
            c.remove("QUAY")
            c.remove("NOTE")
        elif same:
            return owner
        else:
            c = owner.add("SOUR", src.xref)
            if page:
                c.add("PAGE", page)
        if quay is not None:
            c.add("QUAY", str(quay))
        if note:
            c.add("NOTE", note)
        return c

    def uncite(self, sid: str, target_x: str) -> int:
        """Remove every citation of source `sid` on the person/family and its events."""
        x = f"@{sid.strip('@')}@"
        target = self.find(target_x)
        if target is None:
            raise TreeError(f"no record {norm_xref(target_x)}")
        owners = [target] + (self.families_of(target) if target.tag == "INDI" else [])
        removed = 0
        for o in owners:
            removed += o.remove("SOUR", x)
            for c in o.children:
                removed += c.remove("SOUR", x)
        return removed

    def citations_of(self, indi: Node) -> list[str]:
        out = [c.value for c in indi.all("SOUR")]
        for ch in indi.children:
            out += [c.value for c in ch.all("SOUR")]
        for fam in self.families_of(indi):
            out += [c.value for ev in fam.children for c in ev.all("SOUR")]
        return sorted(set(out))


def norm_xref(x: str) -> str:
    x = x.strip()
    return x if x.startswith("@") else f"@{x}@"


def _sex(s: str) -> str:
    s = (s or "U").strip().upper()[:1]
    s = {"K": "F", "W": "F"}.get(s, s)  # Polish: kobieta
    if s not in ("M", "F", "U"):
        raise TreeError("sex must be M, F or U")
    return s
