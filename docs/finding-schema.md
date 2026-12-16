# Finding / extraction JSON

For web leads and older findings. **Records are no longer written in this format**: record-reader
writes `source.md` ([source-schema.md](source-schema.md)) and code derives the claims below from it.
Everything after that is deterministic: `ft match <file> --apply` or `ft inbox register <item>` (reads
`research/inbox/<item>/source.md`, or an old `extraction.json`).

```jsonc
{
  "request_id": "R0001",            // optional: closes this entry in research/REQUESTS.md
  "source": {                       // becomes SOUR @S000n@ + research/sources/S000n/source.md
    "id": "S0007",                  // optional: reuse an existing source instead of creating one
    "title": "Akt zgonu nr 12/1901, Wąchock — Wojciech Zieliński",
    "kind": "document",             // document | index | web | oral
    "informant": "mama",            // oral only -> title "Relacja ustna: mama"
    "archive": "Archiwum Państwowe w Kielcach",
    "signature": "zesp. 999 …, sygn. 132",   // fonds / unit (goes to SOUR.PUBL)
    "act": "12",
    "url": "https://…",
    "access_date": "2026-12-11",
    "language": "ru",               // pl | ru | la | de
    "confidence": "high for names and dates; medium for the witnesses' ages",
    "quay": 3,                      // 3 original act, 2 index/transcript, 1 oral/late, 0 estimate
    "transcription": "…original script, line breaks kept…",
    "translation": "…Polish translation…",
    "excerpt": "…the sentence that matters…",
    "notes": "…new facts not yet in the tree, doubts…"
  },
  "claims": [                       // one per person the record is about
    {
      "role": "child",              // child | father | mother | groom | bride | deceased | spouse | witness…
      "given": "Józef",             // Cyrillic is fine: names are normalised (Иосиф = Józef, -ский = -ski)
      "surname": "Zieliński",
      "sex": "M",
      "event": "BIRT",              // where the citation goes: BIRT, DEAT, BURI, NAME, MARR (cited on the couple's family), or omit
      "page": "akt 18/1868",        // GEDCOM PAGE of the citation
      "quay": 3,
      "birth":    {"date": "14 FEB 1868", "place": "Wąchock"},   // GEDCOM date syntax; age at death -> "ABT <year>"
      "death":    {"date": "", "place": ""},
      "father":   {"given": "Wojciech", "surname": "Zieliński"},
      "mother":   {"given": "Marianna", "surname": "Wójcik"},     // maiden surname
      "spouse":   {"given": "", "surname": ""},
      "marriage": {"date": "", "place": ""}
    }
  ]
}
```

## Matching rule (src/family_tree/match.py)

- Given name **and** surname (birth or married) must match, after normalisation.
- Then at least **2 independent facts** must agree: birth year (±1 beyond ABT tolerance),
  birth place, death year, death place, father's given name, mother's given name (+maiden
  surname), spouse's given name, marriage year, marriage place.
- Any contradiction (impossible year, a different father/mother name) blocks the link.
- More than one person meeting the rule → ambiguous → candidate.
- A person who passes is a *proposal* with an id; it is written only with the match-verifier's
  `accept` in `research/verification.md` (DECISIONS #35).
- Link → citation in GEDCOM + row in `research/links.md` (`confirmed`).
  Otherwise → entry in `research/candidates.md`. Nothing is ever added to the tree as a new
  person by the matcher; adding people is a separate, explicit `ft add-person` step.

## Dates

| Record says | GEDCOM |
|---|---|
| 14 lutego 1868 | `14 FEB 1868` |
| 6/19 marca 1901 (Julian/Gregorian) | `19 MAR 1901` (Gregorian; mention both in `notes`) |
| około 1880, „ok. 1880” | `ABT 1880` |
| przed 1900 | `BEF 1900` |
| po 1900 | `AFT 1900` |
| między 1898 a 1900 | `BET 1898 AND 1900` |
| lat 61 at death in 1901 | birth `ABT 1840` |
