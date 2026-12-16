"""Evidence folders: research/sources/<id>/source.md (+ original files) linked to SOUR records."""

from __future__ import annotations

import re
import shutil
from datetime import date
from pathlib import Path

from . import source_schema
from .tree import Tree

def source_dir(root: Path, sid: str) -> Path:
    return Path(root) / "research" / "sources" / sid


def free_source_id(tree: Tree, root: Path) -> str:
    """Next id used neither by a SOUR record nor by a folder (a thread may have reserved one)."""
    n = int(tree.next_source_id()[1:])
    while source_dir(root, f"S{n:04d}").exists():
        n += 1
    return f"S{n:04d}"


def reserve_source(tree: Tree, root: Path) -> str:
    """Create the folder of a new source; mkdir is atomic, so parallel threads never share an id."""
    while True:
        sid = free_source_id(tree, root)
        try:
            source_dir(root, sid).mkdir(parents=True)
            return sid
        except FileExistsError:
            continue


def create_source(tree: Tree, root: Path, meta: dict, files: list[Path] | None = None,
                  claims: list[dict] | None = None, sections: dict[str, str] | None = None,
                  in_place: str | None = None) -> str:
    """Create SOUR record + evidence folder. `meta` is either the front matter of a checked
    source.md (has "schema"; then `sections` is its body) or the "source" object of a finding JSON:
    title, kind (document|oral|index|web), archive, signature, act, url, access_date, language,
    confidence, quay, transcription, translation, excerpt, concerns, notes, informant.
    in_place: id whose folder already holds this source.md; only the SOUR record is added."""
    kind = meta.get("kind", "document")
    title = meta.get("title") or (f"Relacja ustna: {meta['informant']}" if kind == "oral" and meta.get("informant")
                                  else None)
    if not title:
        raise ValueError("source needs a title (or kind=oral with an informant)")
    reading = "schema" in meta
    sid = in_place or (None if reading else meta.get("id")) or free_source_id(tree, root)
    d = source_dir(root, sid)
    if in_place is None:
        if d.exists() and any(d.iterdir()):
            raise ValueError(f"{d} already exists")
        d.mkdir(parents=True, exist_ok=True)
    copied = []
    for f in files or []:
        f = Path(f)
        shutil.copy2(f, d / f.name)
        copied.append(f.name)
    act = (meta.get("act_number") or {}).get("value") if reading else meta.get("act")
    pub = " ".join(p for p in (meta.get("signature") or "", f"akt {act}" if act else "") if p)
    tree.add_source_record(
        sid, title,
        author=meta.get("informant") or "" if kind == "oral" else meta.get("author") or "",
        publication=pub, url=meta.get("url") or "", repository=meta.get("archive") or "")
    if in_place:
        return sid
    if reading:
        front = {**meta, "id": sid, "files": copied}
    else:
        front = _front_from_json(meta, sid, title, kind, copied, claims or [])
        sections = {"Concerns": meta.get("concerns"), "Transcription (original)": _block(meta.get("transcription")),
                    "Translation (Polish)": _block(meta.get("translation")),
                    "Relevant excerpt": meta.get("excerpt"), "Notes": meta.get("notes")}
    (d / "source.md").write_text(source_schema.dump(front, sections or {}), encoding="utf-8")
    return sid


def _front_from_json(meta: dict, sid: str, title: str, kind: str, files: list[str], claims: list[dict]) -> dict:
    """Front matter for a finding JSON, which has one free-text confidence for the whole reading:
    its first word is used for every field, and no stated level counts as low."""
    note = meta.get("confidence") or ""
    word = re.match(r"[a-z]*", note.lower()).group()
    level = word if word in source_schema.CONFIDENCE else "low"
    fld = lambda v: {"value": str(v or ""), "confidence": level if v else "low"}  # noqa: E731
    roles = {c.get("role") for c in claims}
    rtype = next((t for t, need in source_schema.PRINCIPALS.items() if need and roles >= set(need)), "other")
    main = next((c for c in claims if c.get("role") in source_schema.PRINCIPALS[rtype]), {})
    event = main.get({"birth": "birth", "marriage": "marriage", "death": "death"}.get(rtype, "")) or {}
    persons: dict[str, dict] = {}
    for c in claims:
        role = c.get("role") if c.get("role") in source_schema.ROLES else "other"
        p = {"role": role}
        if c.get("sex"):
            p["sex"] = c["sex"]
        p.update({k: fld(c[k]) for k in ("given", "surname") if c.get(k)})
        for ev in ("birth", "death"):
            p.update({f"{ev}_{k}": fld(v) for k, v in (c.get(ev) or {}).items() if v})
        persons[role if role not in persons else f"{role}{len(persons)}"] = p
    for c in claims:
        side = f"{c['role']}_" if c.get("role") in ("groom", "bride") else ""
        if not side and c.get("role") not in ("child", "deceased"):
            continue
        for rel in ("father", "mother", *(() if side else ("spouse",))):
            who = {k: fld(v) for k, v in (c.get(rel) or {}).items() if k in ("given", "surname") and v}
            if who:
                persons.setdefault(side + rel, {"role": side + rel, **who})
    front = {"schema": source_schema.SCHEMA, "id": sid, "title": title, "kind": kind, "record_type": rtype,
             "reader": "cli", "archive": meta.get("archive"), "informant": meta.get("informant"),
             "signature": meta.get("signature"), "url": meta.get("url"),
             "accessed": meta.get("access_date") or date.today().isoformat(),
             "language": meta.get("language") or "pl",
             "quay": str(meta["quay"]) if meta.get("quay") is not None else ("" if kind == "oral" else "0"),
             "files": files, "persons": list(persons.values()), "illegible": [], "candidates": [],
             "confidence_note": note or None}
    if rtype != "other":
        front.update(act_number=fld(meta.get("act")), record_date=fld(""), event_date=fld(event.get("date")),
                     place=fld(event.get("place")))
    elif kind in ("document", "index"):
        front.update(act_number=fld(meta["act"]) if meta.get("act") else None, record_date=None, event_date=None,
                     place=None)
    return front


def _block(text: str | None) -> str:
    return "```text\n" + text.strip() + "\n```" if text else ""


def append_concerns(root: Path, sid: str, line: str) -> None:
    p = source_dir(root, sid) / "source.md"
    if not p.exists():
        return
    text = p.read_text(encoding="utf-8")
    head, sep, rest = text.partition("## Concerns\n\n")
    if not sep:
        return
    body, sep2, tail = rest.partition("\n\n## ")
    body = "" if body.strip() == "—" else body.rstrip() + "\n"
    p.write_text(head + sep + body + f"- {line}" + sep2 + tail, encoding="utf-8")
