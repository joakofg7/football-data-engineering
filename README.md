# Football Data Engineering

**From REST API to a validated analytical data model.** Independent football portfolio project for Joaquín Ferraro Gutiérrez's Football Intelligence portfolio. [Website](https://footintelligence.framer.website) · [Español](README_ES.md)

This project demonstrates ingestion, relational modelling, data quality and reproducible delivery rather than a prediction model. It uses two historical Bundesliga seasons (2023/24 and 2024/25), obtained from the public OpenLigaDB API.

## Observed results

| Season | Fixtures / finished | Teams | Goals | Team-match rows | Quality checks |
|---|---:|---:|---:|---:|---:|
| 2023/24 | 306 / 306 | 18 | 985 | 612 | 7/7 |
| 2024/25 | 306 / 306 | 18 | 959 | 612 | 7/7 |
| Total | 612 / 612 | 18 per season | 1,944 | 1,224 | 14/14 |

The counts are generated from the saved API snapshots; see `output/quality_report.json` for hashes, times and test outcomes. These are source records, not an external certification of their accuracy.

## Architecture

```mermaid
flowchart LR
  A[OpenLigaDB REST API] --> B[Bronze: cached JSON + SHA-256 receipt]
  B --> C[Python validation and normalization]
  C --> D[Silver: SQLite fixtures / teams / seasons]
  D --> E[Gold: team_match and standings SQL views]
  E --> F[CSV exports and static interactive dashboard]
  C --> G[Quality report]
  D --> G
```

- **Extract**: one response per season, timeout, bounded retries for transient errors, meaningful User-Agent, no polling; cache the response and record a SHA-256 receipt.
- **Transform**: enforce the supported 18-team schedule; typed IDs, distinct teams, UTC kickoff, scores only when a game is finished. Final score uses the provider result type 2 for the Bundesliga.
- **Load**: create SQLite with relationships and uniqueness constraints in a staging directory; replace output artifacts only after successful checks. Rerunning the same snapshots does not duplicate rows. Artifacts are individually replaced; concurrent-reader publication is not a transactional multi-file deployment.
- **Serve**: SQL views, CSV tables, quality-report JSON and a bilingual browser-based explorer. No backend or API calls on visitors' devices.

### Relational model

```mermaid
erDiagram
  SEASON ||--o{ FIXTURE : has
  TEAM ||--o{ FIXTURE : hosts
  TEAM ||--o{ FIXTURE : visits
  FIXTURE ||--o{ TEAM_MATCH : derives
  TEAM ||--o{ TEAM_MATCH : participates
  TEAM_MATCH }o--|| STANDINGS : aggregates
```

Physical tables: `season`, `team`, `fixture`. The two analytical relations are views, not physical fact tables. See [data dictionary](docs/data_dictionary.md). Team names are the latest name observed for an ID across loaded seasons, not a slowly changing dimension.

## Reproduce locally

Python 3.10+ and SQLite (Python standard library); no external packages or API key required for the supplied snapshots.

```bash
python src/pipeline.py --offline
python -m unittest discover -s tests -v
# Optional, if Node.js is installed:
node tests/frontend-smoke.cjs
python -m http.server 8000
```

Open http://localhost:8000/ (English) or http://localhost:8000/?lang=es. The included generated artifacts make the dashboard usable directly from static hosting. To refresh existing snapshots intentionally:

```bash
python src/pipeline.py --seasons 2023 2024 --refresh
```

By default cached snapshots are used if present. The API is community maintained; availability, completeness and accuracy are not guaranteed. Please respect its [terms of use](https://www.openligadb.de/en/terms-of-use), avoid unnecessary requests, and use your own application/contact URL when adapting the code. A 429 response is surfaced rather than repeatedly retried. The supported season format is specifically 18 Bundesliga teams and 34 matchdays; older formats and other leagues need adaptation.

## Analytical examples

```sql
-- Per-season derived table (illustrative tie-break ordering)
SELECT team_name, played, wins, draws, losses, gf, ga, gd, points
FROM standings WHERE season = 2024
ORDER BY points DESC, gd DESC, gf DESC, team_name;

-- Home and away performance
SELECT season, team_id, venue, COUNT(*) AS matches,
       SUM(gf) AS goals_for, SUM(ga) AS goals_against,
       SUM(CASE WHEN gf > ga THEN 3 WHEN gf = ga THEN 1 ELSE 0 END) AS points
FROM team_match GROUP BY season, team_id, venue;
```

To analyse in Power BI, import the CSV exports (or connect to SQLite through a suitable driver). Relate `fixtures` to `team_match` on match_id; use separate dimensions if building a star schema. This repository does **not** contain a deployed Azure system or a Power BI report. An Azure Blob Storage + scheduled Function + managed SQL pipeline is a possible next step, not an implemented feature.

## Quality assurance

The build fails on duplicate IDs or home/away pairings, incomplete schedules, invalid results, or reconciliation failures. Seven checks per season validate schedule coverage, fixture uniqueness, final scores, two team rows per completed match, goals, points and foreign keys. SQLite integrity is checked separately. Nine automated tests cover valid and invalid data, checksum mismatch, repeated runs and preserving the previous database on a failed build. A JavaScript smoke test also checks filtering, translation switching and CSV payload generation with a minimal DOM; it does not cover browser rendering. CI workflow is included; it runs the Python checks offline when pushed to GitHub. The checks do not catch an incorrectly entered but internally consistent score.

## Files

- `src/pipeline.py`: ingestion, transformation, SQL model and exports.
- `tests/test_pipeline.py`: automated tests.
- `data/raw/`: API snapshots and provenance receipts.
- `output/`: database, tables, audit and browser payload.
- `index.html`: standalone bilingual project explorer.
- `docs/data_dictionary.md`: model and field definitions.

## Data attribution and licence

Match data from [OpenLigaDB](https://www.openligadb.de), licensed under the [Open Database Licence (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The raw snapshots and derived data/database in `data/raw/` and `output/` remain under ODbL 1.0. No third-party team images have been embedded or distributed; any image URLs present in raw source records are references only. The original source is accessible via the receipt URLs. Source code is separate from the data licence; no open-source code licence is asserted here without the portfolio owner's decision.

This is an independent technical portfolio project, not a project performed for or endorsed by Sevilla FC, OpenLigaDB or the Bundesliga.
