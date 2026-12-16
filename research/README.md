# research/

| Path | What |
|---|---|
| `sources/<id>/source.md` | One evidence record per source (`S0001`…) in the [fixed schema](../docs/source-schema.md): archive, URL, fonds/signature, act no., access date, persons with a confidence per field, transcription, Polish translation, who it concerns and why. Original scans/screenshots sit next to it when they may legally be kept. The GEDCOM `SOUR @S0001@` record points here (`NOTE Evidence folder: …`, `REFN S0001`). |
| `threads/<id>/` | One line of research: `thread.md` (goal, people, status, next steps, findings, links to entries in the files below) and, once researched, `proposals.md`, `requests.md`, `log.md`. Start here; the shared files below stay the full record. |
| `links.md` | Every link the matching rule proposed (2+ independent facts) and match-verifier accepted. Rows marked `unverified` are older than that gate. |
| `verification.md` | Verdicts of the match-verifier subagent, one row per proposal. Append only. |
| `candidates.md` | Weak or ambiguous matches. Not in the tree. |
| `REQUESTS.md` | What only the user can fetch (login, CAPTCHA, manual scan browsing, no automated access). Each request has an id `R0001`… |
| `inbox/<id>/` | Drop results here (scans, screenshots, notes). For a request, use its id as the folder name. Processed items move to `inbox/_processed/`. |

Quality (GEDCOM `QUAY`): 3 = original act/scan, 2 = index/transcript, 1 = oral account or late
record, 0 = estimate.
