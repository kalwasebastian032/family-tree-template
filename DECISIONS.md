# Decisions

> Numbering is kept from the original project because the code refers to it. Entries specific to the
> original author's family were removed. Add your own decisions at the end.

Made in phase 1 (2026-12-11) without asking, as requested. Each can be revisited.

1. **GEDCOM 5.5.1, UTF-8, not 7.0.** Topola, Gramps 6 and the Polish genealogy tools read 5.5.1;
   GEDCOM 7 support is still thin (the only maintained Python 7.0 library, `gedcom7`, is
   7-only; Gramps needs an add-on). Nothing in the review was a strong reason for 7.0.
   Migration later: `gedcom7` library or Gramps import/export.

2. **Own small GEDCOM reader/writer, ged4py as the second parser.** No Python library that both
   reads and writes 5.5.1 passes the maturity threshold (python-gedcom: no commit for 10 months,
   GPL). `src/family_tree/gedcom.py` (~150 lines) writes deterministic, diff-friendly output
   (round-trip byte-identical). Every `ft validate` also parses the file with **ged4py** (MIT,
   active, 7 k downloads/month), so a file one parser accepts but another rejects is an error.

3. **Own Graphviz renderer instead of ged2dot.** ged2dot is single-maintainer and not on PyPI;
   generating DOT for this tree is ~80 lines. Graphviz itself does the layout.

4. **Name model.** Primary `NAME` = birth name (`TYPE birth`, women's maiden name); married
   name = second `NAME` with `TYPE married` (5.5.1 standard, read by Gramps and Topola).

5. **Approximate dates are ranges.** `ABT/EST/CAL` = ±2 years, `BEF/AFT` = open up to 100 years,
   `BET … AND …` exact bounds. Validation errors only when a rule is broken for *every* date in
   the ranges, so incomplete data never produces false errors.

6. **Date rules.** Parent at least 12 years older than the child; mother at most 55, father at
   most 80 at the birth; child born at most ~300 days after the father's death and not after
   the mother's; no marriage before age 12 or after death; lifespan ≤ 110.

7. **Matching rule in code, not in the prompt.** `ft match` requires a name match plus ≥ 2
   independent agreeing facts (birth year, birth place, death year, death place, father,
   mother, spouse, marriage year, marriage place) and no contradiction; several qualifying
   people → candidate. Birth place and death place count separately (as the brief's example
   "year and place" does). The model only extracts claims into JSON.

8. **Russian names are normalised deterministically.** Polish-orthography transliteration
   (ш→sz, ч→cz, в→w…), a phonetic fold (ą→on, ó→u, softening i dropped, y→i) and a given-name
   dictionary (`ru_pl_terms.toml`: Иосиф→Józef, Войцех→Wojciech…) make Зелинский = Zieliński,
   Вуйцик = Wójcik, Вонхоцк = Wąchock. Places compare by first component only.

9. **Links start as `unverified`.** Every link goes to `research/links.md`; the verification
   subagent of `family-research` confirms or rejects it (`ft confirm-link` / `ft reject-link`,
   which removes citations and adds a candidate entry).

10. **Matcher never creates people.** New relatives found in a linked record are added with
    explicit `ft add-person`/`add-relation` and cited to the same source.

11. **Source ids = folder names** (`S0001`, `research/sources/S0001/`). The GEDCOM SOUR record
    carries the path in a NOTE and the id in REFN — both standard 5.5.1 tags, so other programs
    keep them.

12. **Oral accounts are sources** with `QUAY 1` and title "Relacja ustna: <informant>".

13. **Inbox items are moved, not deleted**, to `research/inbox/_processed/`. `extraction.json`
    stays there; originals are copied into the source folder.

14. **Reading scans: the Claude model in the session by default.** Transkribus only when the
    user configures an account and explicitly allows uploads (its API needs a paid plan and its
    terms forbid personal data without a DPA). Note: "local" reading still means the image is
    part of the Claude conversation, not that it stays on the machine.

15. **No MCP server installed in phase 1.** Recommended for phase 2: `genealogy-mcp`
    (read/research tools only) and the `ex-ussr-kinship-research` skill as reference. No
    automation of FamilySearch, Geneteka or Szukaj w Archiwach — those go through REQUESTS.md.

16. **Python ≥ 3.12, argparse, stdlib only** besides ged4py — fewer dependencies to audit.

17. **Skills use `uv run ft`** and support `--ged/--root` so tests and dry runs use copies.

18. **Commits by skills** include only `data/family.ged` and `research/`; `output/` is ignored.

## Phase 2, research round 1 (2026-12-11)

19. **genealogy-mcp writing tools are denied** in `.claude/settings.json` (project scope only):
    `project_save` (edits a .ged in place; for gene-archive sites runs `gene apply` via
    subprocess), `project_transfer` (exports/imports GEDCOM files), `project_log`,
    `project_coverage` and `project_policy` (write side-car JSON next to the project/.ged or in
    `GENEALOGY_MCP_HOME`). These are exactly the tools the 0.8.2 source marks `WRITE`
    (read from the uv cache, `server.py`). Everything else is read-only; the network tools are
    `search_online`, `search_book_pages` and `place_history`. GEDCOM writes go only
    through `ft`; the search log is `ft log-search` (research/log.md), not `project_log`.

20. **Who counts as living** (never in an external query): no death date **and** birth less
    than 100 years ago **or unknown**. Someone born more than 100 years ago with no death date
    is outside the rule and may be queried.
    `ft privacy-check` applies the rule mechanically and scans research/log.md.

21. **ex-ussr-kinship-research is vendored as reading material** in `docs/reference/` by
    `tools/vendor_reference.py` (deterministic; provenance and removed files in
    `docs/reference/README.md`). Its SKILL.md is renamed `ORIGINAL-SKILL.md` so it can never be
    loaded as a skill; scripts, the self-update instruction and FamilySearch session passages
    are removed or commented out. This supersedes the phase-1 install command in
    `docs/mcp-review.md` §7, which cloned it into `.claude/skills/`.

22. *(Removed: specific to the original author's tree.)*
23. *(Removed: specific to the original author's tree.)*
24. **External-query discipline.** Every external call, including plain archive.org file and
    metadata fetches and the verifier's landing-page GETs, is logged with `--external` and counts
    toward the cap. Four WikiTree calls sent in parallel were rate-limited (HTTP 429). That was a
    pacing error; after one spaced retry also got 429, WikiTree moved to a user request.

25. *(Removed: specific to the original author's tree.)*
26. *(Removed: specific to the original author's tree.)*
27. *(Removed: specific to the original author's tree.)*
28. *(Removed: specific to the original author's tree.)*
29. *(Removed: specific to the original author's tree.)*
30. *(Removed: specific to the original author's tree.)*
31. *(Removed: specific to the original author's tree.)*
32. *(Removed: specific to the original author's tree.)*
33. *(Removed: specific to the original author's tree.)*
## Models, browser and source schema (2026-12-12)

Asked for by the user; details chosen without asking.

34. **Work is split between models.** The main session (meant to be Sonnet; nothing in the project sets or changes
    its model) plans, searches, drives the browser and keeps the files. Two project subagents run on Opus
    (`model: opus` in `.claude/agents/`): **record-reader** (transcription, translation, fields with a confidence each) and
    **match-verifier** (accept / reject / candidate). Reasons: handwriting and Cyrillic are where a stronger model
    pays off, and they are a small share of the tokens; a verifier that has not seen the search has no stake in
    the link. The main session never reads acts, so one reading has one author.
35. **The limits are in code, not only in the prompt.** (a) `tools/agent_guard.py`, a PreToolUse hook in both agent
    files: record-reader writes only `source.md` files; match-verifier reads only the evidence, the tree and
    `research/verification.md`, and can only append to the latter (its one writing tool, Write, replaces whole files).
    (b) `ft match` prints a proposal id = hash of the evidence + person; `--apply` and `ft inbox register` write a link only
    if `research/verification.md` has `accept` for that id, write nothing if a verdict is missing, and turn `reject` /
    `candidate` into a candidate entry. If the evidence is edited, the old verdict is void. `ft cite` stays open for
    links the user decides themselves.
36. **Built-in browser for sources without an API** (replaces "manual only" in #15 and extends #28). Rules are in the
    family-research skill: order API → fetch → browser → REQUESTS.md, 40 actions per session, pace, stop conditions, one log
    row per action.
    - **szukajwarchiwach.gov.pl — allowed, provisionally.** robots.txt disallows nothing (docs/mcp-review.md, checked
      2026-12-11). Terms exist at `/warunki-i-regulamin-serwisu`; in the 3-action check of 2026-12-12 only § 1 (definitions)
      came back, so **the terms have not been read in full**. Reading them is the first browser action of the next session; if they
      forbid this use, the service goes back to REQUESTS.md. The reuse rules (`/ponowne-wykorzystanie`) decide whether scans may be kept.
      **2026-12-12, later:** terms read in full: no clause forbids automated or assisted access,
      free, no login. § 3 makes accepting the terms a condition of searching; no popup or cookie banner was accepted (the banner
      treats continued use as consent). Whether to accept is the user's call.
      Each user decides for themselves whether to accept these terms; until they do, szukajwarchiwach requests go to REQUESTS.md.
    - **metryki.genealodzy.pl — allowed.** No stated terms; the portal rules forbid only excessive load (review of 2026-12-11) → 10 s.
    - **geneteka.genealodzy.pl — allowed.** No terms page; robots.txt `Crawl-delay: 120` → 120 s between queries, never bulk
      (PTG holds the database right). Review of 2026-12-11.
    - **skanoteka.genealodzy.pl — allowed** (2026-12-13). PTG's scan service, linked from Geneteka rows. robots.txt allows
      all but `/cgi-bin/`, `Crawl-delay: 60` → 60 s between actions; no terms page found on the home or help page, no login.
      Single targeted acts only, never whole books.
    - **familysearch.org — not allowed** (terms forbid automated access, login needed). Same for anything behind a login or payment.
    - A new service: read its terms and robots.txt first and add a line here; unclear = not allowed.
37. **Browser actions have their own counter.** `ft log-search --browser` marks a row `browser`: limit 40 since the last
    `ft session-start` row. They do not count against the cumulative external cap of #29, or that cap (92 of 100 used) would end the
    next session after 8 clicks. `ft privacy-check` scans them like external rows.
38. **`source.md` has a strict schema** ([docs/source-schema.md](docs/source-schema.md), `ft check-source`): front matter + five fixed
    sections. The front matter is a subset of YAML with JSON-style values, read by ~60 lines of own code: no new dependency
    (#16), and a slip gives an error instead of a guess. Claims for `ft match` are derived from it by code; only `high` and `medium`
    fields count as facts. Finding JSON stays for web leads and older files.
39. *(Removed: specific to the original author's tree.)*

40. **What counts as a reject.** The verifier rejects only on an impossibility, a conflict with a sourced fact of the tree, or
    several differences pointing the same way. One difference from an unsourced (or only oral) fact is an "open difference": it
    blocks `accept` and gives `candidate`, since the tree may be the wrong side. Neither is ever linked; the difference is
    whether the lead stays alive.

## Sessions, threads and parallel research (2026-12-12)

Asked for by the user; details chosen without asking.

41. **Research is organised in threads** (`research/threads/<id>/`), one question or branch each. The old files mix all branches in order
    of time, so a new session had to read everything to find out what to do. `thread.md` has a small fixed front matter (JSON-style
    values, like `source.md`) and a field `unlocks`, because the choice between threads is about what a find would open. The old files
    stay complete and in place; threads link to them, and `ft thread check` fails if a request or a candidate heading is in no thread.
42. **Both modes use the same files and the same integration.** family-research writes to the thread also when it runs in the main session, and
    family-integrate is the only way on from there. One path to test, and a thread can move between modes. Files that the user drops
    into the inbox keep their own path (family-inbox).
43. **Session start: hook + CLAUDE.md + family-next.** The hook runs on `startup` and `clear`, not on `resume` or `compact`, where the context already
    has the status and work is under way. family-next may ask one question. It does not ask if the first message already
    names the task or forbids questions. `CLAUDE.md` is also loaded by subagents, so it tells them to skip this.
44. **`ft status` calls a candidate "waiting" if its source is not cited on the person it was compared with.** Entries settled by hand
    later drop out without editing `candidates.md`.
45. **Source ids are reserved by creating the folder** (`ft thread new-source`; mkdir is atomic), so parallel researchers cannot take the same
    number and integration does not rename evidence, which would void the verdicts (#35). A reserved empty folder is removed at integration.
46. **Conflicts are found by code, across all threads.** Two proposals for one person conflict if an exact date differs at all, an
    approximate one by more than the matching tolerance, or a place or a parent's name differs. Both go to candidates. If one is already in
    the tree, it stays and only the new one is stopped: undoing a verified link is the user's decision. A proposal that the verifier
    rejected causes no conflict; one it left as `candidate` does, because it may still be the true one. Integration refuses to run while a contradicting proposal in another thread has no verdict, so the
    order of threads does not change the result. Different spouses are not a conflict (second marriages).
47. **Integration writes links, not facts.** As before (#34–#35), an accepted link adds the citation; new dates and parents from a linked record
    are entered by the main session through `ft`, into empty fields only.
48. **Rate limits: book the slot under a file lock, wait outside it.** Waiting processes do not block each other, and one that dies wastes its slot
    but never shortens a gap. `ft thread log --service` moves the gap to the end of the action. If more than 100 s would be needed, nothing is
    booked and the answer is "busy", because a longer wait would hit the default timeout of Claude Code's shell.
49. **The browser is a lease.** It ends on release or after 10 minutes without an action, so a crashed agent does not lock the others
    out. The state file holds only timestamps; the holder is recognised by the start time of its lease, kept in its thread folder
    (`.browser-lease`, git-ignored).
50. **Limits are per session for all threads**: 60 external queries, 40 browser actions. This replaces the cumulative cap of #29, which was nearly used
    up (92 of 100). `ft session-start` resets them; a branch-researcher cannot run it.
51. **No slot, no query.** A missing or unwritable state, an unknown service or a forbidden one (FamilySearch) is a refusal. The sandbox of Claude Code
    blocks `~/.config/family-tree`; the setting that opens it is described in the README and left to the user, because Claude should not
    widen its own sandbox.
52. **branch-researcher is limited by the hook** (`tools/agent_guard.py`): only listed `ft` commands, one per call; Write only for page text in a reserved,
    unread folder; only record-reader as a subagent; a query or browser action only within 3 minutes after some `ft ratelimit acquire` of that kind. The
    hook cannot tell which thread an agent belongs to, so "only your own thread" is an instruction, not a lock.
    In the main session the use of `ft ratelimit` is an instruction too: a hook there would also stop ordinary browser and web use in this folder.

## Places and parishes (2026-12-12)

53. **Parishes are written inside PLAC** ("village, parafia X[, powiat Y]"), as the user asked, only for events
    taken from a record; places known only from oral accounts stay as told. The drawing shows the marriage place.
54. *(Removed: specific to the original author's tree.)*
## Later entries

55. *(Removed: specific to the original author's tree.)*
56. *(Removed: specific to the original author's tree.)*
57. *(Removed: specific to the original author's tree.)*
58. *(Removed: specific to the original author's tree.)*
59. *(Removed: specific to the original author's tree.)*
60. *(Removed: specific to the original author's tree.)*
61. *(Removed: specific to the original author's tree.)*
62. *(Removed: specific to the original author's tree.)*
63. *(Removed: specific to the original author's tree.)*
