---
name: family-gaps
description: Find missing data in the family tree (dates, places, parents, maiden names, marriages, sources) and turn it into concrete questions — whom to ask (the user, mama, living relatives) and which documents to request (USC, parish, archives). Use when the user asks what is missing, what to ask family about, or how to continue.
---

# family-gaps

1. `uv run ft gaps` — per person: missing fields and possibly living relatives to ask.
   `uv run ft summary` for context (generations, sources).
2. **Prioritise** (most valuable first):
   1. missing parents of the oldest generation (they block going further back);
   2. maiden names of women (needed to find marriage and birth acts);
   3. exact birth/marriage date + place (parish!) — an approximate year and a parish are enough
      to search Geneteka and archive scans;
   4. people with no source at all;
   5. death dates/places.
3. **Write the questions in the user's language, grouped by whom to ask**:
   - the user / mama / named living relatives — oral questions, phrased simply
     ("Czy pamiętasz, z jakiej wsi pochodziła babcia Helena?", "Jak miała na nazwisko z domu?");
   - documents at home: photos with captions, prayer cards (obrazki), certificates, military books;
   - offices: USC for records under 100 years (births) / 80 years (marriages, deaths) — odpis
     zupełny, requested by a descendant; parish office for baptism/marriage books;
   - archives / indexes for older records → hand over to `family-research` in phase 2.
4. For each question say **what it unlocks** (e.g. "the parish of the 1894 marriage → search
   Geneteka for Józef and Agnieszka's children").
5. Keep it short: at most ~10 questions, the rest as a count.

Read-only: this skill never changes the tree. When the user answers, use `family-add`.
