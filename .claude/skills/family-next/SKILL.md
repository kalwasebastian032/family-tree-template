---
name: family-next
description: Start of every session in this project. From `ft status` (inbox, research threads, requests, candidates, gaps) proposes 2–4 lines of research worth continuing, each in one line with the reason and what it could unlock, new inbox files first, and asks the user which one to take. Use at the beginning of every interactive session before anything else, and when the user asks "co dalej", "nad czym pracujemy", "what next" or wants to switch threads.
---

# family-next

For the main session with the user present. Not for subagents, and not for a run with nobody to ask.

1. **Status.** The SessionStart hook has put the output of `ft status` in the context. If it is not there
   or is older than your last change, run `uv run ft status`. Read nothing else at this point,
   except `research/threads/<id>/thread.md` of a thread whose one line is not enough to judge it.
2. **If the user's first message already names the work** (a thread, a person, a task, or an order not to ask
   questions), do not make them choose: give the status in one or two lines, mention new inbox files,
   and start that work.
3. **Otherwise propose 2–4 options**, in the user's language, best first, one line each:
   `<n>. <title> (<id>): <why now>; może odblokować: <what>` (or the same in English).
   - **New files in the inbox always come first**: "process the inbox" (`family-inbox`), saying which
     request or thread they answer.
   - Then open threads. Prefer, in this order: a cheap next step with a likely hit (an index that covers the
     years, a known act number); a step that unblocks other threads or requests; a step that
     adds a generation. Put a thread down when its last steps were negative and the next one is vague.
   - Links or proposals waiting for a verdict are a small extra of the thread they belong to, not an option.
   - A `waiting-for-user` thread is an option only as a question the user can answer now.
   - The gain is an estimate: say "może", name what would be known, never promise a find.
   - Never mention data of living people beyond what the status shows.
4. **Ask which one to take**, as the last line. The default answer is **one** thread: name your
   recommendation, so that "tak" is enough. Do not offer the parallel mode as the default; mention in half a
   sentence that "równolegle: A, B" is possible only if two or more options are independent.
5. After the answer:
   - inbox → `family-inbox`;
   - one thread → `family-research <thread id>`, then `family-integrate <thread id>`;
   - **only on an explicit wish** ("równolegle: A, B, C", "in parallel") → parallel mode, section below;
   - something new → `uv run ft thread new <id> --title … --goal … --person … --unlocks … --next …`, then
     as for one thread.

## Parallel mode

1. At most **3** threads; take the first three and say that the rest wait. They should not depend on
   each other. Check that `git status` is clean, else commit or ask.
2. `uv run ft session-start "<ids>"` once. Split the limits (40 browser actions, 60 external
   queries together), e.g. 3 threads → 13 and 20 each; give a thread that needs no browser less.
3. Launch one **branch-researcher** per thread (Agent tool, `subagent_type: "branch-researcher"`, all in one
   message, in the background) with only: thread id, today's date, its share of the limits. If that type
   is not available, say so and continue with one thread yourself; no other agent type.
4. While they run do not research, do not touch the tree and do not run `session-start`. Answer the user.
5. When **all** have finished, run `family-integrate <ids>` with their reports.
