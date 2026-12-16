# family-tree

A family tree kept by talking to Claude Code. There is no UI of its own: the source of truth is
`data/family.ged` (GEDCOM 5.5.1, UTF-8). Deterministic Python scripts (`ft`) do every write and
check; Claude Code skills handle understanding what you say, reading old records and judging
matches. Evidence for each fact lives in `research/`.

## Install

Requirements: [uv](https://docs.astral.sh/uv/), Graphviz (`brew install graphviz`), git.

```bash
uv sync
```

```bash
uv run pytest
```

```bash
uv run ft --help
```

`data/family.ged` starts empty (header only). Recreate it with `uv run ft init --force`.

## Getting started

1. Clone this repository and run `uv sync`.
2. Open the folder in Claude Code and trust it (hooks run only in trusted folders).
3. Rate-limit state is kept in `~/.config/family-tree/` (created on first use).
4. Tell Claude what you know, e.g. *"Mój dziadek Jan Kowalski urodził się ok. 1920 w Kielcach"*.
   `family-add` writes it into the tree; `family-gaps` and `family-next` suggest what to research.

Your data (`data/family.ged`, `research/`) is committed to **your** clone. If you publish your
clone, you publish your family: keep it private, or fork the template without your data.

The Polish phrases in examples ("tak", "równolegle", "mama mówi…") are only examples: talk to Claude
in any language.

## Skills (`.claude/skills/`)

Use them by talking to Claude Code in this folder (or with `/family-add` etc.).

| Skill | What it does | Writes? |
|---|---|---|
| `family-add` | From a free-form statement ("mama mówi, że babcia Helena była z domu Żak…") extracts people, relations, dates and the informant, writes them with `ft`, cites an oral source, validates, renders, commits. | yes |
| `family-show` | Renders `output/tree.svg` and summarises the tree by generation, sourcing and open items. | no |
| `family-gaps` | Lists missing data and turns it into questions: whom to ask and which documents to request. | no |
| `family-next` | Start of every session: from `ft status` proposes 2–4 research threads (new inbox files first) and asks which one to take. | no |
| `family-research` | Plans and runs archive searches for one thread (API → fetch → built-in browser → request), has acts read by record-reader, writes proposals, requests and the log into the thread. | thread only |
| `family-integrate` | Brings finished threads into the tree: verdicts by match-verifier, accepted links through the CLI, contradictions to candidates, shared log and requests, validate, render, one commit per thread. | yes |
| `family-inbox` | Processes what you drop into `research/inbox/` (scans, screenshots, notes; Russian acts → Cyrillic transcription + Polish translation + confidence): reading by record-reader, links by match-verifier, registers sources, closes requests, commits. | yes |

## Sessions and threads

Research goes by **threads**: one branch or one open question each, in `research/threads/<id>/`. `thread.md` holds the goal,
people, status (`open` / `waiting-for-user` / `blocked` / `done`), next steps and findings. `proposals.md`, `requests.md` and `log.md`
are what the research of that thread produced.

**Start of a session.** A SessionStart hook (`.claude/settings.json`) runs `ft status` and puts at most 25 lines into Claude's context:
inbox, threads, requests, what waits for a verdict, gaps. `CLAUDE.md` tells Claude to use `family-next` first. It proposes
2–4 options with a reason and what they may unlock, then asks. Say hello, or anything; to skip the choice name the task
right away. Hooks run only in a folder you have trusted in Claude Code.

**One thread (default).** Answer with a number, a name or "tak". Claude runs `family-research <thread>` and then
`family-integrate <thread>`, updates `thread.md` and commits. A new line of research: "nowy wątek: …".

**Several at once, only when you ask.** Write for example: *równolegle: zielinski-wachock, lukasik-ilza*. Each thread (at most 3) gets
a `branch-researcher` subagent on Sonnet, working in the background of the same session. It writes only to its thread and
to source folders it reserved, never to the tree or the shared files.

**Integration** is a script, `ft thread integrate`, run once per thread after all researchers have finished:

1. match-verifier judges every proposed link; without all verdicts nothing is written;
2. accepted links go into `data/family.ged`, the rest to `research/candidates.md`;
3. if two sources say different things about one person (date, place, parents), both proposals go to candidates with a note;
   against a link made earlier only the new one is stopped, and you are told;
4. requests get their `R` numbers, log rows move to `research/log.md`, then validate, render and one commit per thread.

**Shared pace.** Every external query and browser action first runs `ft ratelimit acquire <service>`, in both modes. It waits for a free slot
(Geneteka 120 s, other browser services 10 s, APIs 5–10 s: `src/family_tree/ratelimit.toml`) and counts for all threads together:
40 browser actions and 60 external queries per session. Only one thread can hold the browser. The state, timestamps
only, is in `~/.config/family-tree/ratelimit.json`.

**Sandbox setting.** Claude Code's sandbox does not let commands write to `~/.config/family-tree` by default, so `acquire`
would refuse there. `.claude/settings.json` in this repository already allows just this folder:

```json
"sandbox": { "filesystem": { "allowWrite": ["~/.config/family-tree"] } }
```

Remove it if you prefer Claude to ask each time.

## Models

| Who | Model | Does | Tools |
|---|---|---|---|
| main session | your choice; Sonnet is enough | plans, searches, drives the browser, keeps files, runs `ft` | all |
| `record-reader` (`.claude/agents/`) | Opus | reads one record: transcription, Polish translation, fields with high/medium/low, illegible places → `source.md` | Read, Write (`source.md` only), Glob, offline genealogy-mcp helpers |
| `branch-researcher` (`.claude/agents/`) | Sonnet | parallel mode only: researches one thread, has acts read by record-reader | search tools, browser, `ft` commands of its thread, Write (page text in a reserved source folder only) |
| `match-verifier` (`.claude/agents/`) | Opus | judges one proposed link → `accept` / `reject` / `candidate` in `research/verification.md` | Read, Grep, Glob (evidence and tree only), Write (append to that file only) |

Opus goes where errors are expensive (handwriting, Cyrillic, "is this our man?"), Sonnet does the rest, which saves limits.
The flow for a file you dropped: folder in `research/inbox/<id>/` → record-reader → `ft check-source` → `ft match` (prints a
proposal id) → match-verifier → `ft inbox register` (writes a link only for an `accept`). For a record found in research: `ft thread
new-source` → record-reader → `ft check-source` → `ft thread propose` → match-verifier → `ft thread integrate`. The file limits are
enforced by a hook, `tools/agent_guard.py`. Project hooks in agent files run only in a folder you have trusted in Claude Code.
After a change in `.claude/agents/` start a new session: an open one may keep the old text (seen on 2026-12-12).

## Browser access

| Service | Built-in browser |
|---|---|
| szukajwarchiwach.gov.pl | yes, ≥ 10 s between actions; its terms must be read in full first (DECISIONS #36) |
| metryki.genealodzy.pl | yes, ≥ 10 s between actions |
| Geneteka | yes, ≥ 120 s between queries (robots.txt) |
| FamilySearch, anything with a login or payment | no → `research/REQUESTS.md` |
| anything else | only after its terms and robots.txt are checked and noted in DECISIONS.md |

Single targeted queries, at most 40 actions per session for all threads together, each logged. A CAPTCHA, block or login
prompt ends the use of that service for the session and becomes a request for you. No logging in.

## The `ft` CLI

All commands accept `--ged <file>` and `--root <dir>` (or env `FT_GED`, `FT_ROOT`) so they can
run on copies.

| Command | Purpose |
|---|---|
| `ft add-person`, `ft edit-person ID` | names (birth + married), sex, birth/death/burial/baptism date+place, occupation, note; `ABT`/`BEF`/`AFT`/`BET … AND …` dates |
| `ft add-relation parent CHILD PARENT` / `child PARENT CHILD` / `spouse A B` | families, second marriages (`--family`, `--other-parent`), marriage date/place, divorce |
| `ft find`, `ft show-person` | look people up |
| `ft add-source`, `ft cite` | evidence folder + `SOUR` record; citation with `PAGE` and `QUAY` |
| `ft validate` | syntax (own parser **and** ged4py), dangling/one-sided references, date logic (child before parent, parent too young/old, death before birth, marriage after death, birth long after father's death); exit 1 on errors |
| `ft render` | `output/tree.svg` (+ `.dot`) via Graphviz |
| `ft summary`, `ft gaps` | overview by generation; missing data and whom to ask |
| `ft check-source [FILE…]` | check `source.md` against [the schema](docs/source-schema.md); no args: all of `research/sources/`; exit 1 on errors |
| `ft match FILE [--apply]` | the matching rule on a `source.md` (or finding JSON): LINK (2+ independent facts, no contradiction) or CANDIDATE, with proposal ids; `--apply` needs the match-verifier's `accept` |
| `ft status` | where the research stands, at most 25 lines |
| `ft thread list/show/check/new/update` | research threads; `check`: every request and candidate belongs to one |
| `ft thread new-source/propose/log/request` | what a researcher writes into its thread |
| `ft thread pending/integrate` | what still needs a reading or a verdict; thread → tree and shared files |
| `ft ratelimit acquire/release/status` | slot before each query or browser action; `acquire browser` = exclusive use; exit 1 refused, 3 busy |
| `ft session-start TARGET` | mark a new research session (resets the session limits) |
| `ft confirm-link`, `ft reject-link` | outcome of verification |
| `ft request add/list/done` | `research/REQUESTS.md` |
| `ft inbox list/register` | process `research/inbox/<id>/` with its `source.md` |
| `ft log-search` | `research/log.md`, negative results included; `--external` entries are capped (default 60 per session, `--cap` / `FT_SEARCH_CAP`), `--browser` entries at 40 per session |
| `ft privacy-check` | `--list`: who may appear in external queries; `--query TEXT`: check before sending; no args: scan `research/log.md` for living people |
| `ft plan-skeleton` | expected acts per person, custodian by the 100/80-year rule, available online or not |

Readings: [docs/source-schema.md](docs/source-schema.md). The matching rule and the JSON format for web leads:
[docs/finding-schema.md](docs/finding-schema.md).

## `research/`

```
research/
  sources/S0001/source.md     evidence: archive, URL, fonds/signature, act no., access date,
                  scan.jpg    transcription (original + Polish translation + confidence per field), who/why
  links.md                    links made by the matching rule and accepted by the match-verifier
  verification.md             the match-verifier's verdicts, one row per proposal
  candidates.md               weak or ambiguous matches — not in the tree
  REQUESTS.md                 what only you can fetch, with exact URL, form fields, what to look for
  threads/<id>/               one line of research: thread.md, proposals.md, requests.md, log.md
  inbox/R0001/                drop results here; processed items go to inbox/_processed/
  findings/                   finding JSON files written during research sessions
  log.md                      every search, including empty ones
```

In GEDCOM each source is `0 @S0001@ SOUR` with `TITL`, `PUBL` (archive; signature; act),
`NOTE Evidence folder: research/sources/S0001/source.md` and `REFN S0001`; citations are
`2 SOUR @S0001@ / 3 PAGE akt 12/1901 / 3 QUAY 3`. Oral accounts are sources too
("Relacja ustna: me", "Relacja ustna: mama").

## Opening the tree elsewhere

- **Topola Viewer** (quick, in the browser): open <https://pewu.github.io/topola-viewer/>,
  choose *Open file* → `data/family.ged`. The file is read locally in the browser.
- **Gramps 6** (full desktop editor, <https://gramps-project.org>): *Family Trees → Manage
  Family Trees → New*, open it, then *Family Trees → Import…* → `data/family.ged`
  (encoding: UTF-8). *Tools → Utilities → Verify the Data* gives a second opinion on dates.
  Edit in Gramps only if you then export back to GEDCOM 5.5.1 and run `uv run ft validate`;
  the canonical file stays `data/family.ged`.

## More

- [docs/mcp-review.md](docs/mcp-review.md) — MCP servers, skills, libraries, Polish sources,
  Russian-partition records, Transkribus (checked 2026-12-11).
- [docs/reference/README.md](docs/reference/README.md) — ex-ussr-kinship-research v1.73.0 vendored as reading material (no scripts).
- [DECISIONS.md](DECISIONS.md) — design decisions.

## Licence

MIT, see [LICENSE](LICENSE). `docs/reference/ex-ussr-kinship-research/` keeps its own MIT licence.
