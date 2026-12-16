---
name: family-show
description: Show the family tree — render output/tree.svg with Graphviz and summarise who is in it by generation, how well each person is sourced and what is missing. Use when the user asks to see, show, draw or summarise the tree ("pokaż drzewo", "kto jest w drzewie").
---

# family-show

1. `uv run ft validate` — if there are ERRORs, say so first (the drawing may be misleading).
2. `uv run ft render` → `output/tree.svg` (also `output/tree.dot`). Tell the user the path;
   offer to open it (`open output/tree.svg` on macOS) — do not open it unasked.
3. `uv run ft summary` and present it in the user's language:
   - number of people, families, sources, generations (1 = oldest);
   - per generation: names, life dates, number of sources (0 = only in the tree, unproven);
   - the total of missing data points.
4. Add a short assessment: which branch is best documented, which is thinnest, how many
   links in `research/links.md` are still `unverified`, open items in `research/REQUESTS.md`
   (`uv run ft request list`) and anything waiting in `research/inbox/` (`uv run ft inbox list`).
5. Mention that the same file opens in Topola Viewer or Gramps (see README).

Read-only: this skill never changes the tree.
