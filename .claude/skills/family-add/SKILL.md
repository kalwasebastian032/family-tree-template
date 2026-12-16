---
name: family-add
description: Add people, relations and facts to the family tree from a free-form statement (Polish or English), e.g. "Mój pradziadek Józef Zieliński urodził się ok. 1868 w Wąchocku, ożenił się z Agnieszką Łukasik" or "mama mówi, że babcia Helena była z domu Żak". Records who said it as an oral source, writes everything through the `ft` CLI, then validates, renders and commits. Use whenever the user tells you something about a relative.
---

# family-add

All writes go through `uv run ft …` (never edit `data/family.ged` by hand). Your job is
understanding the statement; the scripts do the rest.

## Steps

1. **Read the current tree**: `uv run ft summary`. For every person mentioned, look them up:
   `uv run ft find "<name>"` and `uv run ft show-person <id>` (parents, spouses, children).
2. **Extract from the statement**: people, sex, given names, birth (maiden) surname, married
   surname, events (birth, death, burial, baptism, marriage) with date and place, occupation,
   relations (parent/child/spouse, which marriage), and **who is the informant** (the user,
   unless they say "mama mówi…", "według cioci…").
3. **Decide identity**: same person already in the tree only if name *and* at least one more
   detail fit (dates, spouse, parents). If two existing people could fit, or the statement
   contradicts the tree, **ask the user one short question** before writing. Never merge on name alone.
4. **Convert dates** to GEDCOM (see `docs/finding-schema.md`): `ok./około 1880` → `ABT 1880`,
   `przed` → `BEF`, `po` → `AFT`, `między X a Y` → `BET X AND Y`, `14 lutego 1868` → `14 FEB 1868`.
   Unknown → leave empty. Places: as said, most specific first (`Wąchock, pow. starachowicki`).
   Women: `--surname` = maiden name, `--married-surname` = name after marriage.
5. **Source**: one oral source per informant per conversation:
   `uv run ft add-source --kind oral --informant "me" --excerpt "<their words, short>"`
   (or `--informant mama`). Reuse its id for every fact from that statement.
6. **Write** (print each id you get back):
   - `uv run ft add-person --given … --surname … --sex M|F|U [--married-surname …] [--birth-date … --birth-place …] [--death-date … | --died] …`
   - `uv run ft edit-person <id> …` for new facts on existing people (empty string clears a field)
   - `uv run ft add-relation parent <child> <parent> [--other-parent <id>] [--family F..]`
   - `uv run ft add-relation spouse <a> <b> [--marr-date …] [--marr-place …] [--divorced]`
     (a second marriage is simply another `spouse` relation; children of it need `--other-parent`)
   - `uv run ft cite <S id> <person id> --event BIRT|DEAT|NAME… --quay 1 --page "rozmowa <date>"`
     for every fact you wrote (MARR → cite on the family id printed by `add-relation spouse`).
7. **Validate**: `uv run ft validate`. Fix every ERROR (usually a wrong date or a wrong parent) —
   if the user's statement itself is inconsistent, tell them and ask. Mention WARNINGs.
8. **Render**: `uv run ft render` → `output/tree.svg`.
9. **Commit** only `data/family.ged` and `research/`:
   `git add data/family.ged research && git commit -m "family-add: <what changed, who said it>"`.
10. **Report** in the user's language: who was added/changed (with ids), the source, validation
    result, and the 1–3 most useful follow-up questions (from `uv run ft gaps`).

## Rules

- Living people (no death, born < 100 years ago): record only what the user volunteers.
- Do not invent data. "Chyba", "nie pamiętam dokładnie" → approximate date (`ABT`) and say so
  in a `--note`.
- Work on another file with `--ged <path> --root <dir>` (used for tests on copies).
