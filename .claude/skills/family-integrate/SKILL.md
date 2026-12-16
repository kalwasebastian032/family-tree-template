---
name: family-integrate
description: Bring the results of one or more research threads into the tree and the shared research files. Has every proposed link judged by the match-verifier subagent, then `ft thread integrate` writes accepted links through the CLI, sends contradictory proposals for the same person from different threads to candidates, merges requests and logs, validates and renders; one commit per thread. Use in the main session after family-research on a thread, or after all branch-researcher subagents have finished. Arguments: thread ids.
---

# family-integrate

Arguments: `<thread id> …`. Main session only, and only when no branch-researcher is running.
The script decides what is written; you launch the verifier, add what needs judgement, and commit.

1. `uv run ft thread pending <ids>`:
   - `read …` = a source nobody has read: launch **record-reader** with every file path, then
     `uv run ft check-source <source.md>` and `uv run ft thread propose <thread> <S id>`.
   - `judge …` = a proposed link: launch **match-verifier** (`subagent_type: "match-verifier"`), one at
     a time, with only: `Proposal <pid>: person <I id>, evidence research/sources/<S id>/source.md, tree
     data/family.ged. Write the verdict to research/verification.md. Today is <date>.` Nothing
     about the search, the other thread or your hopes.
   Repeat until it prints `nothing pending`. Never write a verdict or edit a reading yourself.
2. For each thread, in the given order, `uv run ft thread integrate <id>`. It
   - links what was accepted (`data/family.ged`, `research/links.md`), moves the rest to `research/candidates.md`;
   - sends **both** proposals to candidates, with a note, when two sources say different things about
     the same person (dates, places, parents). Against a link made earlier only the new one is stopped: tell the
     user, because the older one may be wrong;
   - merges the thread's log and requests into the shared files, updates `thread.md`, validates, renders.

   Exit 1 with "nothing written" names what still needs a reading or a verdict (possibly in another
   thread): do that, then repeat. Do not work around it with `ft match --apply` or `ft cite`.
3. **New facts from LINKed records** (not from candidates or conflicts, not from fields with confidence `low`):
   fill an empty date or place with `ft edit-person`, add parents with `ft add-person` + `ft add-relation`, and
   cite the same source (`ft cite`, same page and quay). If the tree already holds another value, change nothing:
   add a finding and tell the user. Then `uv run ft validate` and `uv run ft render`.
4. Bring `thread.md` up to date: `uv run ft thread update <id> --status <…> --finding "<…>" --next "<…>"`.
   `--next` replaces the whole list, so repeat the steps that stay. Statuses: `open`; `waiting-for-user` (only a
   request or an answer from the user moves it); `blocked` (no source available now); `done`.
   A conflict or a new lead becomes a next step: which act would settle it.
5. Checks: `uv run ft validate`, `uv run ft check-source`, `uv run ft thread check` (a request or
   candidate that it reports belongs under Linked entries of a thread), `uv run ft privacy-check`.
6. **One commit per thread**, before the next thread is integrated:
   `git add data/family.ged research && git commit -m "<thread id>: <n> links, <m> candidates, <k> requests"`.
   No push.
7. Report per thread: links with the verifier's reason, conflicts (what each source says), candidates, requests for
   the user, new status and next step.
