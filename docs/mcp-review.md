# Review: MCP servers, skills and libraries for the family-tree project

**Checked on: 2026-12-11.** Numbers come from the GitHub REST API (stars, forks, open issues,
last commit, latest release, contributors), PyPI JSON + pypistats.org (downloads in the last
30 days), the npm registry, and the vendors' own pages. Repositories marked "code reviewed"
were shallow-cloned into a scratch directory and read; nothing was installed or run.

## Recommendation threshold

A candidate is **recommended** only if all hold:

1. active in the last 6 months (commit after 2026-06-11),
2. more than one contributor, or an official vendor tool,
3. a clearly larger user base than the rest of its category (stars and/or downloads),
4. an open-source licence.

Anything below is marked **not recommended** with the reason.

## 1. MCP servers

| Candidate | Stars / forks | Downloads (30 d) | Last commit | Last release | Contrib. | Open issues | Licence | Kind | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| [igormel81/genealogy-mcp](https://github.com/igormel81/genealogy-mcp) | 16 / 4 | PyPI 1 059 | 2026-12-08 | v0.8.2 (2026-12-08) | 2 | 1 | MIT | community, 2 maintainers | **Recommended for phase 2 (read/research tools only)** — code reviewed |
| [Scormave/gramps-web-mcp](https://github.com/Scormave/gramps-web-mcp) | 31 / 4 | n/a (Docker/.mcpb) | 2026-12-10 | v2.12.1 (2026-12-10) | 4 | 0 | AGPL-3.0 | community | Meets threshold, **not needed now** (requires a Gramps Web server) — code reviewed |
| [cabout-me/gramps-mcp](https://github.com/cabout-me/gramps-mcp) | 54 / 18 | — | 2025-09-14 | v1.1.0 (2025-09-12) | 1 | 24 | AGPL-3.0 | single person | Not recommended: inactive 15 months, one contributor, 24 open issues |
| [airy10/GedcomMCP](https://github.com/airy10/GedcomMCP) | 18 / 6 | not on PyPI | 2026-09-05 | v0.1.0a5 (alpha) | 3 | 2 | MIT | community | Not recommended: alpha, small user base, duplicates our deterministic scripts and writes GEDCOM itself |
| [ianderso/polish-archives-mcp](https://github.com/ianderso/polish-archives-mcp) | 5 / 3 | PyPI (no stats yet) | 2026-10-11 | v0.1.1 | 1 | 5 | MIT | single person | Not recommended: one contributor, tiny user base; also queries Geneteka at ≥4 s intervals while Geneteka's robots.txt sets `Crawl-delay: 120` |
| [ianderso/familysearch-mcp](https://github.com/ianderso/familysearch-mcp) | 4 / 0 | — | 2026-10-11 | v1.4.0 | 2 | 5 | MIT | community | Not recommended: tiny user base; FamilySearch forbids automated harvesting without written permission (see §5) |
| [JonathanReiss15/familysearch-mcp](https://github.com/JonathanReiss15/familysearch-mcp) | 8 / 10 | — | 2026-07-05 | none | 1 | 4 | MIT | single person | Not recommended: one contributor; uses the user's **browser session** to call FamilySearch — conflicts with FamilySearch Terms |
| [cyanheads/genealogy-mcp-server](https://github.com/cyanheads/genealogy-mcp-server) (WikiTree, Open Archives) | 2 / 0 | npm 1 087 (all in the first week) | 2026-12-07 | 0.4.0 | n/a | n/a | Apache-2.0 | single person | Not recommended: brand new, no track record |
| WikiTree MCPs (PeWu/wikitree-mcp, brianmcaudill/wikitree-mcp, Genealogy-MCP/wikitree-mcp) | 1 each | — | 2026-02…10 | — | 1 | — | Apache/AGPL | single person | Not recommended: negligible use; WikiTree's public API is already covered by genealogy-mcp |
| PyPI `gramps-mcp` (Genealogy-MCP group on GitLab) | 3 (GitHub mirror) | PyPI 559 | 2026-12-06 | 2.4.0 | n/a | — | AGPL-3.0 | community | Not recommended: needs Gramps Web; lower usage than Scormave |
| **Official FamilySearch MCP** | — | — | — | — | — | — | — | — | **Does not exist** (nothing on the developer portal; the only AI mention is an "AI Utilization Disclosure Addendum" for partner apps) |

npm search ("genealogy mcp", "gedcom mcp", "familysearch mcp") found no other relevant server
with meaningful usage. The MCP registry API could not be queried from the review shell.

### Code review — igormel81/genealogy-mcp (v0.8.2)

- **Size:** ~7.9 k lines of Python, stdlib `urllib` only for HTTP.
- **Outbound traffic:** only when a live-search tool is called, and only to the one site that
  tool targets: `archive.org` (advanced search), `api.wikitree.com`, `api.openarch.nl`,
  `ru.openlist.wiki`, `www.wikidata.org`, `api.bnf.fr`/`gallica.bnf.fr`, `www.loc.gov`.
  Sends the search terms (names, places, years) and a User-Agent naming the project. No
  telemetry. All other tools (dates, calendars, name variants, glossary, `where_are_records`,
  evidence checks) are offline lookups over bundled data.
- **System commands:** `subprocess.run(["git","config","user.name"])` (author name for edits)
  and, only for "gene-archive" family websites, a `gene apply` command whose path comes from
  the `GENE_CMD` env var. Neither is reachable unless we use the gene-archive feature (we won't).
- **Secrets:** none required. Env vars are paths/options only (`GENEALOGY_MCP_HOME`,
  `GENEALOGY_MCP_SITES`, `GENE_AUTHOR`, `GENE_CMD`).
- **Writes:** it can edit a `.ged` file in place (keeps a copy, shows the diff first).
  **In this project all GEDCOM writes go through our own `ft` CLI**, so only the read /
  research tools should be used; the skills say so.
- **Russian Empire support:** `find_sources(region="russian_empire")`, `where_are_records`
  (which archive now holds a historical province, including the Kingdom of Poland),
  Julian/Gregorian conversion, Church Slavonic numerals, old-orthography name variants and
  9 transliteration systems, `glossary` of old Russian record terms. This is the most useful
  part for us.
- **Risk notes:** young project (created 2026-10-12), so pin the version.

### Code review — Scormave/gramps-web-mcp (v2.12.1, C#/.NET)

- Talks only to the Gramps Web instance in `GRAMPS_API_URL`; no `Process.Start`; PRIVACY.md
  states no telemetry. Requires secrets (`GRAMPS_PASSWORD` or `GRAMPS_REFRESH_TOKEN`).
  Has a read-only switch (`GRAMPS_READ_ONLY`) and a confirmation mode for writes.
- Relevant only if the tree is moved to a self-hosted Gramps Web. Not part of the current design.

## 2. Claude Code / agent skills for genealogy

| Candidate | Stars / forks | Last commit | Last release | Contrib. | Licence | Verdict |
|---|---|---|---|---|---|---|
| [DenisSergeevitch/ex-ussr-kinship-research](https://github.com/DenisSergeevitch/ex-ussr-kinship-research) | 3 055 / 325 | 2026-12-11 | v1.73.0 (2026-12-10) | 71 | MIT | **Recommended as a reference skill for Russian-Empire records** — content reviewed |
| [emaynard/claude-family-history-research-skill](https://github.com/emaynard/claude-family-history-research-skill) | 147 / 13 | 2025-12-07 | v1.0.6 | 2 | MIT | Not recommended: no commit in 12 months |
| [sliday/genealogy-research](https://github.com/sliday/genealogy-research) | 57 / 0 | 2026-12-07 | — | n/a | MIT | Not recommended: Obsidian-vault workflow, small user base |
| [vaelen/gedcom-skills](https://github.com/vaelen/gedcom-skills) | 5 / 0 | 2026-10-03 | — | n/a | MIT | Not recommended: tiny user base |
| tamvodopad/* Russian Orthodox GEDCOM skills | 1–5 | 2026 | — | 1 | MIT/CC0 | Not recommended: single person, tiny user base |

**ex-ussr-kinship-research — what it does:** a long SKILL.md plus ~35 reference files
(`metric-books-scans.md`, `evidence-protocol.md`, `search-result-validation.md`,
`browser-and-captcha.md`, `gedcom.md`, regional guides) and helper scripts. Its rules match
ours: evidence first, two independent facts, record negative results, **never** bypass a
CAPTCHA or use solving services, hand blocked steps to the user. It explicitly covers
Szukaj w Archiwach, Geneteka and AGAD for Polish material, and documents Geneteka query
pitfalls (results that ignore filters). Caveats: it asks the agent to check GitHub for
updates at the start of a session, and ships FamilySearch browser-session scripts
(`familysearch_browser.py`) which we should not use (FamilySearch terms, §5). We use it as a
**reference** (read its `references/*.md`), not as our main workflow.

## 3. Python GEDCOM libraries and desktop tools

| Candidate | Stars / forks | PyPI downloads (30 d) | Last commit | Last release | Contrib. | Licence | Verdict |
|---|---|---|---|---|---|---|---|
| [nickreynke/python-gedcom](https://github.com/nickreynke/python-gedcom) | 175 / 46 | 13 911 | 2026-02-13 | v1.1.0 (2026-02-13) | 17 | GPL-2.0 | Not recommended as a dependency: no commit in 10 months (fails the 6-month rule); GPL |
| [andy-z/ged4py](https://github.com/andy-z/ged4py) | 22 / 7 | 7 068 | 2026-09-08 | 0.5.5 (PyPI) | 3 | MIT | **Recommended as an independent read-only parser** (cross-validation in tests and `ft validate`) |
| [DavidMStraub/python-gedcom7](https://github.com/DavidMStraub/python-gedcom7) (`gedcom7`) | 16 / 3 | 5 255 | 2026-11-17 | v1.4.0 | 4 | MIT | Meets threshold, but GEDCOM 7 only — keep for a future 7.0 migration |
| [gramps-project/gramps](https://github.com/gramps-project/gramps) | 3 228 / 575 | 5 858 | 2026-12-10 | v6.0.8 (2026-04-09) | 552 | GPL-2.0 | **Recommended as the desktop viewer/editor** (opens our GEDCOM 5.5.1; "Verify the data" tool). Not a library dependency (GTK, heavy) |
| [gramps-project/gramps-web-api](https://github.com/gramps-project/gramps-web-api) | 237 / 182 | — | 2026-12-10 | v3.27.0 | 41 | AGPL-3.0 | Mature, but a server; not needed now |
| [PeWu/topola-viewer](https://github.com/PeWu/topola-viewer) | 356 / 93 | npm `topola` 6 613 | 2026-12-10 | — | n/a | Apache-2.0 | **Recommended as the quick viewer** (loads a local .ged in the browser, client-side) |
| [vmiklos/ged2dot](https://github.com/vmiklos/ged2dot) | 109 / 21 | not on PyPI | 2026-12-01 | — | 1 listed maintainer | MPL-2.0 | Not recommended as a dependency: single maintainer, not packaged; we render DOT ourselves (~80 lines) |

**Consequence for the foundation:** no maintained Python library both reads *and* writes
GEDCOM 5.5.1 and passes the threshold. We write a small deterministic GEDCOM 5.5.1
reader/writer (`src/family_tree/gedcom.py`) and check every file with **ged4py** as a second,
independent parser. Rendering uses Graphviz directly. See DECISIONS.md.

## 4. Polish sources

Rule of law: civil-status records stay in the **Urząd Stanu Cywilnego (USC)** for **100 years
(births)** and **80 years (marriages, deaths)**, then go to the state archives (Prawo o aktach
stanu cywilnego, art. 28; also stated by the FamilySearch Poland research wiki). Newer records:
request an *odpis zupełny* from any USC (in person or via ePUAP) as a descendant or other
entitled relative — always manual, by the user.

| Source | What it holds | API? | Automated access | Our mode |
|---|---|---|---|---|
| [szukajwarchiwach.gov.pl](https://www.szukajwarchiwach.gov.pl/) (state archives) | catalogue of fonds/units and millions of scans, including parish/civil registers | no documented public API found; site is a JavaScript app (pages render empty to a plain fetch) | `robots.txt` disallows nothing; terms page not readable without a browser | Phase 2: at most occasional single catalogue lookups at a slow rate; **reading scans = manual (REQUESTS.md)** |
| [Geneteka](https://geneteka.genealodzy.pl/) (PTG) | volunteer index, ~69 M entries, links to scans | none | no terms page; `robots.txt` `Crawl-delay: 120`; PTG is the database producer under the Polish database-protection act | **Manual by default** (REQUESTS.md with exact form fields). If ever automated: single queries ≥120 s apart, never bulk |
| [metryki.genealodzy.pl](https://metryki.genealodzy.pl/) (PTG Skanoteka) | 14.4 M scans of parish/civil books | none | no stated terms; portal regulamin (genealodzy.pl) blocks actions causing excessive load | **Manual** (user browses scans, drops screenshots to `research/inbox/`) |
| [genealodzy.pl](https://genealodzy.pl/) portal & forum | forum, databases | none | regulamin §3.3: excessive load is blocked; guests may browse databases | Manual |
| BaSIA (Wielkopolska) | index with scans | none | robots.txt comment: robots may index info pages "but not the search engine" | Manual |
| Poznań Project | marriage index (Prussian partition) | none | — | Manual |
| [AGAD](https://agad.gov.pl/) | civil-religious records of former eastern territories (Zabużańskie) | via szukajwarchiwach | as above | Manual |
| Diocesan / parish archives | parish books not deposited in state archives, often 1900+ | none | written/paid queries, on-site visits | **Manual only**; skill drafts the letter |
| FamilySearch | microfilmed Polish civil-religious registers (Russian partition from 1808), partly digitised | official REST API only for approved Solutions Program partners; "API access for individual personal use will not be granted"; record search not open to third-party apps | Terms forbid scraping or bulk download without written permission | **Manual** (user logs in, searches catalogue, drops images to inbox) |
| WikiTree | collaborative tree | public read API (`api.wikitree.com`, appId recommended) | allowed for public profiles | OK in phase 2 via genealogy-mcp (leads only, never proof) |
| JRI-Poland | Jewish records index | none | — | Manual |

### Pace used by this project (added 2026-12-12)

Set in `src/family_tree/ratelimit.toml`, applied by `ft ratelimit`. Only Geneteka publishes a number.

| Service | Minimum gap | Basis |
|---|---|---|
| Geneteka | 120 s | `Crawl-delay` in robots.txt |
| szukajwarchiwach, metryki | 10 s | the owner's rule; no published number |
| WikiTree API | 10 s | our choice, after HTTP 429 on 4 parallel calls (`research/log.md` #15–#18) |
| Internet Archive, Open Archives, Gallica, Wikidata, single page fetches | 5 s | our cautious choice; their own limits were not looked up |

## 5. Russian partition (Kingdom of Poland)

- **Language of records:** 1808–1867 Polish (Napoleonic civil-religious format from 1808;
  Catholic clergy acted as civil registrars 1808–1825, separate registers for other faiths
  from 1826); **from 1868 to ~1917 Russian, Cyrillic**; Polish again from 1918. Russian-era
  acts often carry **double dates (Julian/Gregorian)**, e.g. «1/13 января» → 13 January.
- **Where the scans are:**
  - state archives (AP Kielce, Radom, Lublin, Łódź, Warszawa…) via **szukajwarchiwach.gov.pl** — manual viewing;
  - **metryki.genealodzy.pl** — PTG scans, manual viewing;
  - **FamilySearch** — microfilms of many parishes (catalogue: Poland, (county), (town) – Civil registration), many digitised; login and sometimes FamilySearch Center/affiliate access needed — manual;
  - **Geneteka** — indexes pointing to the act number and often to the scan.
  None of these permit automated bulk access; the skill files a precise REQUESTS.md entry.
- **Reading Russian handwriting:**

| Option | Maturity | API / cost | Where images go | Verdict |
|---|---|---|---|---|
| **Claude (the model in this Claude Code session)** reading a screenshot/scan | — | included | sent to Anthropic as part of the conversation, like any file Claude reads; not to any third party | **Default.** Output: Cyrillic transcription + Polish translation + confidence (high/medium/low) per field |
| **Transkribus** (READ-COOP SCE, Innsbruck; cooperative founded 2019, project since 2013) | 500 000+ users, 200 M+ pages, 438+ public models | Free: 50 credits/month (≈50 pages) in the web app, **no API**. API ("metagrapho", OpenID Connect, `api.transkribus.org`) from **Scholar €99/year (900 credits)**; HTR = 1 credit/page, API jobs at half price; top-up 250 credits = €59.50 | servers in Austria/Germany (EU); API images deleted 48 h after the job; web-app retention not fixed; terms require no personal data without a DPA | **Optional, off by default.** Only if the user configures an account and explicitly allows uploads. No public 19th-century Russian civil-record model was confirmed in the catalogue sample (one Cyrillic 14th–17th c. model; "Text Titan II" multilingual super-model, language list truncated) |
| genealogy-mcp `glossary`, dates, numerals | see §1 | free, offline | local | Recommended helper in phase 2 |
| Project dictionary `data/ru_pl_terms.yaml` | ours | — | local | Built in phase 1: given names (Иосиф→Józef…), months, record phrases (родился, сочетались браком, умер, свидетели…) |

- **Reference works (manual):** Shea & Hoffman, *In Their Words, vol. II: Russian* (record
  forms and vocabulary); ex-ussr-kinship-research `references/metric-books-scans.md`.

## 6. Recommendation

1. **No MCP server is needed for phase 1.** Our deterministic `ft` CLI owns the GEDCOM file;
   ged4py independently validates it.
2. **Phase 2:** add **genealogy-mcp** (pinned) for research helpers — `where_are_records`,
   `find_sources(russian_empire)`, name variants, Julian dates, glossary, WikiTree/Open Archives
   live search — and tell the skills never to use its GEDCOM-writing tools.
3. **Phase 2:** vendor **ex-ussr-kinship-research** (pinned tag) as a reference skill for
   Russian-Empire record reading and evidence protocol.
4. *(Superseded 2026-12-12 by DECISIONS #36: Geneteka, metryki and Szukaj w Archiwach are allowed in the built-in browser under strict limits; FamilySearch still is not.)*
   **No FamilySearch, Geneteka or Szukaj w Archiwach automation.** These are manual
   sources handled through `research/REQUESTS.md` + `research/inbox/`.
5. **Handwriting:** Claude reads scans by default; Transkribus only when the user configures
   it and explicitly allows uploads.
6. **Viewing:** Topola Viewer (quick) and Gramps 6 (full editor, data verification).

## 7. Installation commands (project scope — documented only, not run)

```bash
# Python deps of this project
uv sync

# Phase 2: genealogy-mcp as a project-scoped MCP server (writes .mcp.json)
claude mcp add --scope project genealogy -- uvx genealogy-mcp==0.8.2

# Phase 2: reference material, pinned (superseded 2026-12-11: vendored as reading material into
# docs/reference/ by tools/vendor_reference.py, NOT into .claude/skills — see DECISIONS #21)
# git clone --depth 1 --branch v1.73.0 https://github.com/DenisSergeevitch/ex-ussr-kinship-research <scratch dir>

# Optional, only if a Gramps Web server is ever used
# claude mcp add --scope project gramps-web -e GRAMPS_API_URL=... -e GRAMPS_READ_ONLY=true -- docker run -i --rm ...
```
