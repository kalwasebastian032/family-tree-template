---
name: family-inbox
description: Process what the user dropped into research/inbox/ (scans, screenshots, photos of documents, notes) — have the record-reader subagent read every record (including Russian-language acts from the Kingdom of Poland, 1868–1917: Cyrillic transcription + Polish translation + confidence per field) and the match-verifier subagent judge every proposed link, save the records as sources, update research/REQUESTS.md, validate, render and commit. Use when the user says they added something to the inbox or answers a request.
---

# family-inbox

If record-reader or match-verifier is not available (`.claude/agents/` not loaded), restart the
session and leave the item in the inbox; do not do their work yourself.

## Rules

- GEDCOM writes only through `ft`. Never call the denied genealogy-mcp writing tools
  (`project_save`, `project_transfer`, `project_log`, `project_coverage`, `project_policy`).
- Processing the inbox is offline work: no external searches here. If a record suggests a
  search, add it to the next `family-research` round (or `ft request add` if only the user can do it).
- New names found on a record, e.g. parents, may be used in later external queries only if
  `uv run ft privacy-check --query "<text>"` passes.

## Steps

1. `uv run ft inbox list` — items are `research/inbox/<id>/` folders (an `R0001`-style id
   answers that request in `research/REQUESTS.md`; read the request to know what was sought).
2. **One record = one folder.** If an item holds several acts, split it into
   `research/inbox/<id>-<act>-<year>/` (move the files); close the request yourself at the end with
   `uv run ft request done <id> --note "<outcome>"`.
3. **Reading: always the record-reader subagent** (Agent tool, `subagent_type: "record-reader"`),
   also for a short note or an index row. Never read an act yourself. Give it the full
   path of every file in the folder (it may have no way to list them), the metadata you know (from the request, file names, the user's message) and the few tree people it
   may concern. It writes `research/inbox/<id>/source.md` (`docs/source-schema.md`).
   Several items may be read in parallel. **No external OCR/HTR service** (e.g. Transkribus) unless the
   user has configured it *and* explicitly allowed it in this conversation for these files.
4. After each reading: `uv run ft check-source research/inbox/<id>/source.md`. On errors send them back
   to record-reader (format only); do not edit the reading yourself.
5. `uv run ft match research/inbox/<id>/source.md` (dry run). For every line
   `proposal <pid>: … [link]` launch the **match-verifier** subagent
   (`subagent_type: "match-verifier"`), one at a time, with only: `Proposal <pid>: person <I id>,
   evidence research/inbox/<id>/source.md, tree data/family.ged. Write the verdict to
   research/verification.md. Today is <date>.`
6. `uv run ft inbox register <id>` → creates `research/sources/<S id>/source.md`, copies the original
   files, writes a link only for an `accept` (tree + `research/links.md`), everything else →
   `research/candidates.md`; closes the request, moves the item to `research/inbox/_processed/`.
   Without a verdict it refuses and writes nothing. Then `uv run ft check-source` once more.
7. New relatives that appear in a **LINKed** record (e.g. parents named in a death act) may be
   added with `ft add-person` / `ft add-relation` and cited to the same source (`ft cite`, same
   page and quay). Never from a candidate or a field with confidence `low`.
8. If the record answers a request only partly, add a follow-up `ft request add` with what is
   still missing.
9. Update the thread that the request or the people belong to (`uv run ft thread list`):
   `uv run ft thread update <thread> --status <…> --finding "<what the record settled>" --next "<…>"`
   (`--next` replaces the whole list), and name new `research/candidates.md` headings under its Linked
   entries (`uv run ft thread check` lists them). `uv run ft validate` (fix errors), `uv run ft render`, then
   `git add data/family.ged research && git commit -m "family-inbox: <item>: <result>"`.
10. Report per item: what the record is, the reading confidence, LINK/CANDIDATE and why (the
    verifier's reason), the illegible places, the source id, and any new requests.
