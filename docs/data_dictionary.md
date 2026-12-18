# Data dictionary

## Bronze: data/raw

One original JSON response for each requested season, plus a sidecar receipt (source_url, sha256, retrieved_utc). Existing downloaded snapshots record their local modification time as the retrieval proxy and flag that basis. The source may contain extra fields not used in the relational model; no external image is fetched.

## Silver: normalized SQLite

| Table | Grain | Fields |
|---|---|---|
| season | One row per starting year | season (PK), source_url, sha256, retrieved_utc |
| team | One row per provider team ID | team_id (PK), team_name (latest loaded value) |
| fixture | One row per match | match_id (PK), season (FK), matchday, kickoff_utc, home_id (FK), away_id (FK), finished, home_goals, away_goals |

Scores are non-negative integers for completed fixtures; both are NULL for unfinished fixtures. All kickoff times are ISO 8601 UTC. Unique (season, home_id, away_id) enforces one meeting per ordered pair. This implementation targets 18-team, 34-round Bundesliga seasons.

## Gold: SQL views

| View | Grain | Fields |
|---|---|---|
| team_match | One row per team per finished fixture | season, match_id, matchday, team_id, opponent_id, venue (H/A), gf, ga |
| standings | One row per season per team with finished fixtures | season, team_id, team_name, played, wins, draws, losses, gf, ga, gd, points |

GF = goals for, GA = goals against, GD = GF − GA, points = 3 × wins + draws. The standings order is a display convention, not a guarantee of official tie-break order. Each fixture generates two team_match rows and goals reconcile across layers.

## Delivery

The fixtures CSV resolves team identifiers to the team names for convenient browsing; join it to team_match by match_id. The SQLite database retains IDs and the normalized relationship model. Browser payload uses the same generated tables and audit; no UI re-fetches source data. Source data and derived database: OpenLigaDB, ODbL 1.0.
