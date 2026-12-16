"""Schema of research/{sources,inbox}/<id>/source.md: strict front matter + fixed sections.

The front matter is a small, strict subset of YAML (any YAML parser reads it too):

    key: "text" | {"value": "…", "confidence": "high"} | ["…"] | bare text
    persons:
      - role: child
        given: {"value": "Jan", "written": "Янъ", "confidence": "high"}

so it needs no YAML dependency, every scalar is text, and a syntax slip is an error with a line
number instead of a silently different value. The record-reader subagent writes these files;
`ft check-source` runs `check_file`; `to_finding` turns a checked reading into the claims that
the matching rule (match.py) decides on.
"""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path

from .dates import MONTHS, DateError, parse_date, try_parse

SCHEMA = "1"
CONFIDENCE = ("high", "medium", "low")
KINDS = ("document", "index", "web", "oral")
RECORD_TYPES = ("birth", "marriage", "death", "other")
LANGUAGES = ("pl", "ru", "la", "de", "uk", "en", "other")
READERS = ("record-reader", "main-session", "user", "cli")
PRINCIPALS = {"birth": ("child",), "marriage": ("groom", "bride"), "death": ("deceased",), "other": ()}
ROLES = ("child", "father", "mother", "groom", "bride", "deceased", "spouse", "groom_father", "groom_mother",
         "bride_father", "bride_mother", "witness", "declarant", "godparent", "priest", "other")
ALLOWED_KEYS = ("schema", "id", "title", "kind", "record_type", "reader", "archive", "informant", "signature",
                "locator", "url", "accessed", "language", "quay", "files", "act_number", "record_date",
                "event_date", "place", "persons", "illegible", "candidates", "confidence_note")
REQUIRED = ("schema", "id", "title", "kind", "record_type", "reader", "accessed", "language", "quay", "files",
            "persons", "illegible", "candidates")
LIST_FIELDS = ("files", "persons", "illegible", "candidates")
ACT_FIELDS = ("act_number", "record_date", "event_date", "place")
DATE_FIELDS = ("record_date", "event_date", "birth_date", "death_date")
PERSON_FIELDS = ("given", "surname", "age", "birth_date", "birth_place", "death_date", "death_place",
                 "residence", "occupation")
SECTIONS = ("Concerns", "Transcription (original)", "Translation (Polish)", "Relevant excerpt", "Notes")
EMPTY = "—"
UNREADABLE_RE = re.compile(r"\[[^\]\n]*(?:…|\.\.\.|\?|unclear|illegible|nieczyteln|нечит|нрзб)[^\]\n]*\]", re.I)
LINE_RE = re.compile(r"^([a-z_]+):(?: (.*))?$")


class SchemaError(ValueError):
    pass


# --- front matter ---------------------------------------------------------------

def _value(text: str, where: str):
    text = text.strip()
    if text in ("", "null"):
        return None
    if text[0] in "\"{[":
        try:
            return json.loads(text, object_pairs_hook=_no_duplicates, parse_int=str, parse_float=str)
        except ValueError as e:
            raise SchemaError(f"{where}: not valid JSON-style YAML ({e}): {text[:60]}") from e
    if ": " in text or " #" in text or text[0] in "'&*!|>%@`#-":
        raise SchemaError(f"{where}: put this value in double quotes: {text[:60]}")
    return text


def _no_duplicates(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("duplicate key")
    return out


def parse(text: str) -> tuple[dict, dict[str, str], str]:
    """-> (front matter, {section: body}, heading line). Raises SchemaError."""
    if not text.startswith("---\n"):
        raise SchemaError("line 1: file must start with a '---' front matter block")
    head, sep, body = text[4:].partition("\n---\n")
    if not sep:
        raise SchemaError("front matter is not closed with '---'")
    meta: dict = {}
    block: list | None = None  # the list a '  - ' item belongs to
    for n, ln in enumerate(head.split("\n"), start=2):
        where = f"line {n}"
        if not ln.strip():
            continue
        if ln.startswith("  - ") and block is not None:
            m = LINE_RE.match(ln[4:])
            if m:
                block.append({m.group(1): _value(m.group(2) or "", where)})
            else:
                block.append(_value(ln[4:], where))
            continue
        if ln.startswith("    ") and block and isinstance(block[-1], dict):
            m = LINE_RE.match(ln[4:])
            target = block[-1]
        else:
            m, target = LINE_RE.match(ln), meta
        if not m:
            raise SchemaError(f"{where}: cannot read {ln[:60]!r}")
        key = m.group(1)
        if key in target:
            raise SchemaError(f"{where}: duplicate key {key!r}")
        if target is meta and not (m.group(2) or "").strip():
            block = meta[key] = []
        else:
            if target is meta:
                block = None
            target[key] = _value(m.group(2) or "", where)
    for key, v in meta.items():
        if v == [] and key not in LIST_FIELDS:
            meta[key] = None
    heading, sections, current = "", {}, None
    for line, fenced in _outside_fences(body):
        if not fenced and line.startswith("# ") and not heading:
            heading = line[2:].strip()
        elif not fenced and line.startswith("## "):
            current = line[3:].strip()
            if current in sections:
                raise SchemaError(f"section '## {current}' appears twice")
            sections[current] = []
        elif current is not None:
            sections[current].append(line)
    return meta, {k: "\n".join(v).strip() for k, v in sections.items()}, heading


def _outside_fences(body: str):
    fenced = False
    for line in body.split("\n"):
        if line.startswith("```"):
            fenced = not fenced
            yield line, True
        else:
            yield line, fenced


def dump(meta: dict, sections: dict[str, str]) -> str:
    """Deterministic source.md text (the only writer besides record-reader)."""
    enc = lambda v: json.dumps(v, ensure_ascii=False)  # noqa: E731
    out = ["---"]
    for key in ALLOWED_KEYS:
        if key not in meta:
            continue
        v = meta[key]
        if v is None:
            out.append(f"{key}: null")
        elif key in ("persons", "illegible", "candidates") and v:
            out.append(f"{key}:")
            for item in v:
                if isinstance(item, dict):
                    for i, (k, x) in enumerate(item.items()):
                        out.append(f"{'  - ' if i == 0 else '    '}{k}: {enc(x)}")
                else:
                    out.append(f"  - {enc(item)}")
        else:
            out.append(f"{key}: {enc(v)}")
    out += ["---", "", f"# {meta['id']}: {meta['title']}", ""]
    for s in SECTIONS:
        out += [f"## {s}", "", sections.get(s) or EMPTY, ""]
    return "\n".join(out)


# --- checks ---------------------------------------------------------------------

def julian_to_gregorian(text: str) -> str | None:
    """'1 JAN 1890' (Julian) -> '13 JAN 1890'. None if the date has no day."""
    r = try_parse(text)
    if r is None or not r.exact:
        return None
    d = date.fromordinal(r.lo)
    y, m = (d.year, d.month) if d.month > 2 else (d.year - 1, d.month + 12)
    g = d + timedelta(days=y // 100 - y // 400 - 2)
    return f"{g.day} {list(MONTHS)[g.month - 1]} {g.year}"


def _check_field(name: str, f, errors: list[str]) -> None:
    if not isinstance(f, dict):
        errors.append(f'{name}: must be {{"value": …, "confidence": …}}')
        return
    extra = set(f) - {"value", "written", "julian", "confidence", "note"}
    if extra:
        errors.append(f"{name}: unknown key(s) {', '.join(sorted(extra))}")
    if not isinstance(f.get("value"), str):
        errors.append(f"{name}: missing 'value' (text; \"\" when unreadable)")
        return
    if f.get("confidence") not in CONFIDENCE:
        errors.append(f"{name}: confidence {f.get('confidence')!r} is not one of {', '.join(CONFIDENCE)}")
    elif not f["value"] and f["confidence"] != "low":
        errors.append(f"{name}: an empty value must have confidence low")
    base = name.rsplit(".", 1)[-1]
    if base in DATE_FIELDS and f["value"]:
        try:
            parse_date(f["value"])
        except DateError as e:
            errors.append(f"{name}: {e} (GEDCOM syntax, Gregorian)")
    if base == "age" and f["value"] and not re.fullmatch(r"\d{1,3}", f["value"]):
        errors.append(f"{name}: age must be whole years, e.g. \"61\"")
    if "julian" in f:
        want = julian_to_gregorian(f["julian"] or "")
        if base not in DATE_FIELDS or want is None:
            errors.append(f"{name}: 'julian' must be a full GEDCOM date on a date field")
        elif f["value"] != want:
            errors.append(f"{name}: Julian {f['julian']} is {want} Gregorian, not {f['value']}")


def check_text(text: str, folder: Path | None = None) -> list[str]:
    """All schema errors (empty list = valid). `folder` also checks the id and the kept files."""
    try:
        meta, sections, heading = parse(text)
    except SchemaError as e:
        return [str(e)]
    errors: list[str] = []
    for k in REQUIRED:
        if k not in meta:
            errors.append(f"missing field {k}")
    errors += [f"unknown field {k}" for k in meta if k not in ALLOWED_KEYS]
    for k, allowed in (("kind", KINDS), ("record_type", RECORD_TYPES), ("language", LANGUAGES),
                       ("reader", READERS)):
        if k in meta and meta[k] not in allowed:
            errors.append(f"{k}: {meta[k]!r} is not one of {', '.join(allowed)}")
    if meta.get("schema") != SCHEMA:
        errors.append(f"schema: must be {SCHEMA}")
    for k in LIST_FIELDS:
        if k in meta and not isinstance(meta[k], list):
            errors.append(f"{k}: must be a list")
            meta[k] = []
    kind, rtype = meta.get("kind"), meta.get("record_type")
    if not (meta.get("quay") in ("0", "1", "2", "3") or (kind == "oral" and not meta.get("quay"))):
        errors.append("quay: must be 0, 1, 2 or 3")
    try:
        date.fromisoformat(meta.get("accessed") or "")
    except (ValueError, TypeError):
        errors.append("accessed: must be YYYY-MM-DD")
    for k in ("title", "id"):
        if k in meta and not (isinstance(meta[k], str) and meta[k]):
            errors.append(f"{k}: must not be empty")

    read = kind in ("document", "index")
    for k in ACT_FIELDS:
        if meta.get(k) is not None:
            _check_field(k, meta[k], errors)
        elif read and (k not in meta or rtype != "other"):
            errors.append(f"missing field {k}" + (" (null is allowed only for record_type other)" if k in meta else ""))

    roles = []
    for i, p in enumerate(meta.get("persons") or []):
        if not isinstance(p, dict) or p.get("role") not in ROLES:
            errors.append(f"persons[{i}]: needs a role, one of {', '.join(ROLES)}")
            continue
        role = p["role"]
        roles.append(role)
        errors += [f"persons[{i}] {role}: unknown key {k}" for k in p
                   if k not in (*PERSON_FIELDS, "role", "sex", "note")]
        if p.get("sex") not in (None, "M", "F", "U"):
            errors.append(f"persons[{i}] {role}: sex must be M, F or U")
        if role in PRINCIPALS.get(rtype, ()):
            errors += [f"persons[{i}] {role}: missing {k}" for k in ("given", "surname") if k not in p]
        elif "given" not in p and "surname" not in p:
            errors.append(f"persons[{i}] {role}: needs given or surname")
        for k in PERSON_FIELDS:
            if k in p:
                _check_field(f"persons[{i}] {role}.{k}", p[k], errors)
    if read:
        if not roles:
            errors.append("persons: a document or index needs at least one person")
        for r in PRINCIPALS.get(rtype, ()):
            if roles.count(r) != 1:
                errors.append(f"persons: a {rtype} record needs exactly one {r}")
    for r in ("father", "mother", "spouse", "groom_father", "groom_mother", "bride_father", "bride_mother"):
        if roles.count(r) > 1:
            errors.append(f"persons: more than one {r}")

    if [s for s in sections if s in SECTIONS] != list(SECTIONS):
        errors.append("sections must be, in order: " + ", ".join(f"## {s}" for s in SECTIONS))
    errors += [f"unknown section ## {s}" for s in sections if s not in SECTIONS]
    if heading != f"{meta.get('id')}: {meta.get('title')}":
        errors.append("the '# ' heading must be '<id>: <title>'")
    orig, tran = (sections.get(s, "") for s in SECTIONS[1:3])
    if kind == "document":
        if orig in ("", EMPTY):
            errors.append("Transcription (original): empty for a document")
        if meta.get("language") != "pl" and tran in ("", EMPTY):
            errors.append("Translation (Polish): empty for a record that is not in Polish")
    if UNREADABLE_RE.search(orig) and not meta.get("illegible"):
        errors.append("illegible: the transcription marks unreadable or uncertain places, but the list is empty")

    if folder is not None:
        if meta.get("id") != folder.name:
            errors.append(f"id: {meta.get('id')} differs from the folder name {folder.name}")
        for f in meta.get("files") or []:
            if not isinstance(f, str) or Path(f).name != f or not (folder / f).is_file():
                errors.append(f"files: {f} is not in {folder.name}/")
    return errors


def check_file(path: Path) -> list[str]:
    path = Path(path)
    if not path.is_file():
        return ["file not found"]
    return check_text(path.read_text(encoding="utf-8"), path.resolve().parent)


# --- reading -> claims ----------------------------------------------------------

def _usable(f) -> str:
    """Only high/medium readings may count as facts; a low one is a hint for a human."""
    return f["value"] if isinstance(f, dict) and f.get("confidence") in ("high", "medium") else ""


def _clean(d: dict) -> dict:
    return {k: v for k, v in d.items() if v}


def to_finding(text: str) -> dict:
    """Finding dict (docs/finding-schema.md) derived from a valid source.md."""
    meta, sections, _ = parse(text)
    people: dict[str, dict] = {}
    for p in meta["persons"]:
        people.setdefault(p["role"], p)
    rtype = meta["record_type"]
    event = {"date": _usable(meta.get("event_date")), "place": _usable(meta.get("place"))}
    rec = try_parse(_usable(meta.get("record_date")) or event["date"])

    def ident(role: str) -> dict:
        p = people.get(role) or {}
        return _clean({"given": _usable(p.get("given")), "surname": _usable(p.get("surname"))})

    def claim(role: str, tag: str = "", father="", mother="", spouse="", marriage=False) -> None:
        p = people.get(role)
        who = ident(role)
        if not p or not who.get("given"):
            return
        # a surname read with low confidence stays in the claim: dropping it would widen the name match
        who["surname"] = who.get("surname") or (p.get("surname") or {}).get("value", "")
        birth = {"date": _usable(p.get("birth_date")), "place": _usable(p.get("birth_place"))}
        death = {"date": _usable(p.get("death_date")), "place": _usable(p.get("death_place"))}
        if tag == "BIRT":
            birth = {"date": birth["date"] or event["date"], "place": birth["place"] or event["place"]}
        if tag == "DEAT":
            death = {"date": death["date"] or event["date"], "place": death["place"] or event["place"]}
        if not birth["date"] and _usable(p.get("age")) and rec:
            birth["date"] = f"ABT {rec.lo_year - int(p['age']['value'])}"
        c = {"role": role, **who, "sex": p.get("sex") or "", "event": tag, "page": page, "birth": _clean(birth),
             "death": _clean(death), "father": ident(father), "mother": ident(mother), "spouse": ident(spouse),
             "marriage": _clean(event) if marriage else {}}
        c = _clean(c)
        if meta.get("quay"):
            c["quay"] = int(meta["quay"])
        claims.append(c)

    act = (meta.get("act_number") or {}).get("value", "")
    if act and "/" not in act and rec:
        act = f"{act}/{rec.lo_year}"
    page = ", ".join(x for x in (f"akt {act}" if act else "", meta.get("locator") or "") if x)
    claims: list[dict] = []
    if rtype == "birth":
        claim("child", "BIRT", "father", "mother")
        claim("father", spouse="mother")
        claim("mother", spouse="father")
    elif rtype == "death":
        claim("deceased", "DEAT", "father", "mother", "spouse")
        claim("spouse", spouse="deceased")
        claim("father", spouse="mother")
        claim("mother", spouse="father")
    elif rtype == "marriage":
        claim("groom", "MARR", "groom_father", "groom_mother", "bride", marriage=True)
        claim("bride", "MARR", "bride_father", "bride_mother", "groom", marriage=True)
        for side in ("groom", "bride"):
            claim(f"{side}_father", spouse=f"{side}_mother")
            claim(f"{side}_mother", spouse=f"{side}_father")
    else:
        for role in people:
            claim(role)
    return {"source": meta, "sections": sections, "claims": claims}
