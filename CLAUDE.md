# family-tree

A family tree kept by talking to Claude Code. Answer in the user's language (usually Polish); project
files are in English.

## Start of every session

**Before anything else, use the skill `family-next`.** The SessionStart hook has already put
`ft status` into your context; the skill turns it into 2–4 proposals and asks which thread to take.
(Subagents: skip this and do your task. If the user's first message already names the task or forbids
questions, the skill says how to skip the choice.)

## Rules

- `data/family.ged` is the source of truth and is written only through the `ft` CLI (`uv run ft --help`).
- Research goes by threads (`research/threads/<id>/`). Default: one thread, in the main session:
  `family-research <thread>`, then `family-integrate <thread>`. Several threads at once
  (`branch-researcher` subagents, at most 3) **only when the user explicitly asks for it**.
- Every external query and every browser action goes through `ft ratelimit acquire` first. Refused or
  no state file = do not send it. If the sandbox blocks `~/.config/family-tree`, run that one command outside it
  (README, "One setting for you"); never change the sandbox settings yourself.
- If `uv run ft` fails in the sandbox (uv cache or lock), use `.venv/bin/ft` with the same arguments.
- Acts are read only by `record-reader`; links are judged only by `match-verifier`.
- Living people never appear in an external query (`ft privacy-check`).
- Outside family-next do not ask questions you can settle yourself: decide and note it in `DECISIONS.md`.
- Small commits, no push unless asked.
