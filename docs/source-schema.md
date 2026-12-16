# source.md — schema of a reading

One record = one folder = one `source.md`, in `research/inbox/<id>/` (fresh reading) or
`research/sources/<S id>/` (registered evidence). Written by the **record-reader** subagent (or by
`ft` when a source is registered); checked by `uv run ft check-source <path>`
(code: `src/family_tree/source_schema.py`); turned into claims for the matching rule by code, so
nobody retypes names or dates.

## Template

```markdown
---
schema: "1"
id: "R0003-7-1867"
title: "Akt małżeństwa nr 7/1867, parafia Wąchock — Wojciech Zieliński i Marianna Wójcik (FICTIONAL)"
kind: "document"
record_type: "marriage"
reader: "record-reader"
archive: "Archiwum Państwowe (fictional example)"
signature: "zesp. 999, sygn. 99 (fictional)"
locator: "skan 12"
url: "https://example.org/fictional/scan/12"
accessed: "2026-12-12"
language: "ru"
quay: "3"
files: ["scan12.png"]
act_number: {"value": "7/1867", "written": "№ 7", "confidence": "high"}
record_date: {"value": "15 FEB 1867", "written": "3 / 15 Февраля 1867", "julian": "3 FEB 1867", "confidence": "high"}
event_date: {"value": "15 FEB 1867", "written": "сего числа", "julian": "3 FEB 1867", "confidence": "medium"}
place: {"value": "Wąchock", "written": "Вонхоцк", "confidence": "high"}
persons:
  - role: "groom"
    sex: "M"
    given: {"value": "Wojciech", "written": "Войцехъ", "confidence": "high"}
    surname: {"value": "Zieliński", "written": "Зелинскій", "confidence": "high"}
    age: {"value": "27", "written": "двадцати семи", "confidence": "high"}
  - role: "bride"
    sex: "F"
    given: {"value": "Marianna", "written": "Маріанна", "confidence": "high"}
    surname: {"value": "Wójcik", "written": "Вуйцикъ", "confidence": "high"}
    age: {"value": "19", "written": "девятнадцати", "confidence": "high"}
  - role: "groom_mother"
    given: {"value": "Agnieszka", "written": "Агнешки", "confidence": "high"}
    surname: {"value": "Nowak", "written": "Но[вак?]", "confidence": "low", "note": "maiden name"}
illegible:
  - "groom's mother's maiden name: Но[вак?]"
candidates:
  - "I1: same name, age fits ABT 1840"
confidence_note: "free text about the whole reading"
---

# R0003-7-1867: Akt małżeństwa nr 7/1867, parafia Wąchock — Wojciech Zieliński i Marianna Wójcik (FICTIONAL)

## Concerns

—

## Transcription (original)

original script and spelling

## Translation (Polish)

full Polish translation

## Relevant excerpt

the sentence that matters

## Notes

doubts, both calendar dates, facts worth following
```

## Rules the checker enforces

- **Syntax**: the front matter is a strict subset of YAML: every value in double quotes, `{…}`
  and `[…]` values as JSON on one line, lists of persons indented exactly as above. `null` = not
  applicable; an empty list is `[]`. Escape a double quote inside a value as `\"`.
- **Always**: `schema id title kind record_type reader accessed language quay files persons
  illegible candidates`. `id` = folder name; the `# ` heading = `<id>: <title>`; `files` exist in
  the folder.
- **kind**: `document` (the act itself), `index` (index row, transcript), `web`, `oral`.
  **record_type**: `birth`, `marriage`, `death`, `other`. **language**: `pl ru la de uk en other`.
  **quay**: 3 original act, 2 index/transcript, 1 oral or family note, 0 estimate.
- **document and index** also need `act_number record_date event_date place` (`null` only for
  `record_type: other`) and at least one person: birth → exactly one `child`; marriage → one
  `groom`, one `bride`; death → one `deceased`, each with `given` and `surname`.
- **Field** = `{"value", "confidence"}`, optionally `"written"` (as in the record), `"julian"`,
  `"note"`. `confidence` is `high`, `medium` or `low`, nothing else. Unreadable: `"value": ""` with
  `"low"`.
- **Dates** in GEDCOM syntax (`13 JAN 1890`, `JAN 1890`, `ABT 1840`), always **Gregorian**. With
  `julian` the checker recomputes the conversion (+12 days in the 1800s up to 28 Feb 1900 Julian,
  +13 after). `record_date` = the day the act was written; `event_date` = the birth, marriage or
  death itself.
- **Roles**: `child father mother groom bride deceased spouse groom_father groom_mother
  bride_father bride_mother witness declarant godparent priest other`. Person fields: `given
  surname age birth_date birth_place death_date death_place residence occupation`, plus plain
  `sex` (`"M"`, `"F"`, `"U"`) and `note`. A woman's `surname` is her maiden name.
- A document has a transcription, and a translation unless it is in Polish. If the transcription
  marks an unreadable or uncertain place (`[…]`, `[…?]`, `[нечитаемо]`), `illegible` is not empty.

## What the levels do

Only `high` and `medium` fields count as facts in `ft match`. A `low` one stays visible for people
but can never help to make a link. In S0004–S0008, read before this schema existed, the levels
come from the old free-text confidence; a field it did not rate is `medium` unless the
transcription marks it as uncertain.
