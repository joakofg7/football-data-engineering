"""Reproducible, dependency-free Football Data Engineering pipeline."""
from __future__ import annotations
import argparse, csv, hashlib, json, os, sqlite3, tempfile, time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://api.openligadb.de/getmatchdata/bl1/"
USER_AGENT = "FootballDataEngineering/1.0 (+https://footintelligence.framer.website/contacto)"
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE season(season INTEGER PRIMARY KEY, source_url TEXT NOT NULL, sha256 TEXT NOT NULL, retrieved_utc TEXT NOT NULL);
CREATE TABLE team(team_id INTEGER PRIMARY KEY, team_name TEXT NOT NULL);
CREATE TABLE fixture(match_id INTEGER PRIMARY KEY, season INTEGER NOT NULL REFERENCES season(season),
    matchday INTEGER NOT NULL CHECK(matchday BETWEEN 1 AND 34), kickoff_utc TEXT NOT NULL,
    home_id INTEGER NOT NULL REFERENCES team(team_id), away_id INTEGER NOT NULL REFERENCES team(team_id),
    finished INTEGER NOT NULL CHECK(finished IN (0,1)), home_goals INTEGER CHECK(home_goals>=0),
    away_goals INTEGER CHECK(away_goals>=0), CHECK(home_id<>away_id),
    CHECK((finished=0 AND home_goals IS NULL AND away_goals IS NULL) OR
          (finished=1 AND home_goals IS NOT NULL AND away_goals IS NOT NULL)),
    UNIQUE(season,home_id,away_id));
CREATE INDEX fixture_season_matchday ON fixture(season,matchday);
CREATE VIEW team_match AS
 SELECT season, match_id, matchday, home_id team_id, away_id opponent_id, 'H' venue, home_goals gf, away_goals ga
 FROM fixture WHERE finished=1
 UNION ALL
 SELECT season, match_id, matchday, away_id, home_id, 'A', away_goals, home_goals
 FROM fixture WHERE finished=1;
CREATE VIEW standings AS SELECT season, t.team_id, t.team_name, count(*) played,
 sum(gf>ga) wins, sum(gf=ga) draws, sum(gf<ga) losses, sum(gf) gf, sum(ga) ga,
 sum(gf-ga) gd, sum(CASE WHEN gf>ga THEN 3 WHEN gf=ga THEN 1 ELSE 0 END) points
 FROM team_match tm JOIN team t ON t.team_id=tm.team_id GROUP BY season,t.team_id;
"""
def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data); tmp=Path(f.name)
    os.replace(tmp,path)
def snapshot(season, raw_dir, refresh=False, offline=False):
    path=raw_dir/f"bl1_{season}.json"; meta=path.with_suffix(".meta.json")
    if refresh and offline: raise ValueError("--refresh and --offline are mutually exclusive")
    if refresh or not path.exists():
        if offline: raise FileNotFoundError(path)
        # One request per season, bounded retries for transient errors; no polling.
        for attempt in range(3):
            try:
                req=Request(BASE+str(season), headers={"User-Agent":USER_AGENT,"Accept":"application/json"})
                with urlopen(req, timeout=30) as resp: data=resp.read(20_000_001)
                if len(data)>20_000_000: raise ValueError("Payload too large")
                validate_payload(json.loads(data),season)
                break
            except HTTPError as e:
                if e.code not in (500,502,503,504) or attempt==2: raise
                time.sleep(2**(attempt+1))
            except (URLError,TimeoutError):
                if attempt==2: raise
                time.sleep(2**(attempt+1))
        atomic_write(path,data)
        atomic_write(meta,json.dumps({"source_url":BASE+str(season),"retrieved_utc":now(),"sha256":hashlib.sha256(data).hexdigest()},indent=2).encode())
    data=path.read_bytes()
    # Existing snapshot imports record file mtime only when no receipt is available.
    digest=hashlib.sha256(data).hexdigest()
    receipt=json.loads(meta.read_text()) if meta.exists() else {"source_url":BASE+str(season),"retrieved_utc":datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),"sha256":digest,"timestamp_basis":"snapshot file modification time"}
    if receipt["sha256"]!=digest or receipt["source_url"]!=BASE+str(season): raise ValueError("Snapshot receipt mismatch")
    if not meta.exists(): atomic_write(meta,json.dumps(receipt,indent=2).encode())
    return json.loads(data),receipt

def require_int(x,label,minimum=0):
    if type(x) is not int or x<minimum: raise ValueError(f"{label}: invalid integer")
    return x
def normalize_match(m,season):
    mid=require_int(m["matchID"],"matchID",1)
    if m["leagueSeason"]!=season or m["leagueShortcut"]!="bl1": raise ValueError(f"{mid}: wrong season or league")
    md=require_int(m["group"]["groupOrderID"],"matchday",1)
    if md>34: raise ValueError(f"{mid}: invalid matchday")
    kickoff=m["matchDateTimeUTC"]
    dt=datetime.fromisoformat(kickoff.replace("Z","+00:00"))
    if dt.utcoffset() is None: raise ValueError(f"{mid}: kickoff lacks timezone")
    teams=[]
    for key in ("team1","team2"):
        t=m[key]; name=t["teamName"]
        if not isinstance(name,str) or not name.strip(): raise ValueError(f"{mid}: missing team name")
        teams.append((require_int(t["teamId"],"teamId",1),name.strip()))
    if teams[0][0]==teams[1][0]: raise ValueError(f"{mid}: same team on both sides")
    finished=m["matchIsFinished"]
    if type(finished) is not bool: raise ValueError(f"{mid}: invalid finished flag")
    goals=[None,None]
    if finished:
        finals=[r for r in (m.get("matchResults") or []) if r.get("resultTypeID")==2]
        if len(finals)!=1: raise ValueError(f"{mid}: expected exactly one final score")
        goals=[require_int(finals[0][k],k) for k in ("pointsTeam1","pointsTeam2")]
    return teams,(mid,season,md,dt.astimezone(timezone.utc).isoformat(),teams[0][0],teams[1][0],int(finished),*goals)

def validate_payload(payload,season):
    if not isinstance(payload,list) or not payload: raise ValueError("Expected non-empty JSON match list")
    ids=set(); pairs=set(); team_ids=set(); days=Counter()
    for m in payload:
        teams,row=normalize_match(m,season)
        if row[0] in ids: raise ValueError(f"Duplicate matchID {row[0]}")
        ids.add(row[0]); pair=(row[4],row[5])
        if pair in pairs: raise ValueError(f"Duplicate home/away pairing {pair}")
        pairs.add(pair); team_ids.update(pair); days[row[2]]+=1
    # This project supports Bundesliga's 18-team, 34-matchday league format.
    if len(payload)!=306 or len(team_ids)!=18 or len(days)!=34 or any(v!=9 for v in days.values()):
        raise ValueError("Incomplete or unexpected Bundesliga season schedule (expected 306 fixtures, 18 teams, 34x9)")
    return {"records":len(payload),"teams":len(team_ids),"matchdays":len(days)}

def rows(conn,query,params=()):
    return [dict(r) for r in conn.execute(query,params)]
def export_csv(path, records, fields=None):
    if not records and fields is None: raise ValueError("No data to export")
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields or list(records[0])); w.writeheader(); w.writerows(records)
def build(seasons,raw_dir,out,refresh=False,offline=False):
    seasons=sorted(set(seasons))
    if not seasons: raise ValueError("At least one season required")
    out.mkdir(parents=True,exist_ok=True)
    # Build into a private staging directory; replace published artifacts only if all checks pass.
    with tempfile.TemporaryDirectory(dir=out) as folder:
        stage=Path(folder); db=stage/"football.sqlite"; c=sqlite3.connect(db); c.row_factory=sqlite3.Row
        reports=[]
        try:
            c.executescript(SCHEMA)
            with c:
                for season in seasons:
                    payload,receipt=snapshot(season,raw_dir,refresh,offline)
                    summary=validate_payload(payload,season)
                    c.execute("INSERT INTO season VALUES (?,?,?,?)",(season,receipt["source_url"],receipt["sha256"],receipt["retrieved_utc"]))
                    for m in payload:
                        teams,fixture=normalize_match(m,season)
                        c.executemany("INSERT INTO team VALUES (?,?) ON CONFLICT(team_id) DO UPDATE SET team_name=excluded.team_name",teams)
                        c.execute("INSERT INTO fixture VALUES (?,?,?,?,?,?,?,?,?)",fixture)
                    result=c.execute("SELECT COUNT(*) n, COALESCE(SUM(home_goals+away_goals),0) goals FROM fixture WHERE season=? AND finished=1",(season,)).fetchone()
                    gold=c.execute("SELECT COUNT(*) n, COALESCE(SUM(gf),0) gf, COALESCE(SUM(ga),0) ga FROM team_match WHERE season=?",(season,)).fetchone()
                    standings=c.execute("SELECT COALESCE(SUM(played),0) played, COALESCE(SUM(wins),0) wins, COALESCE(SUM(losses),0) losses, COALESCE(SUM(draws),0) draws, COALESCE(SUM(points),0) points FROM standings WHERE season=?",(season,)).fetchone()
                    checks={"schedule_complete":True,"unique_fixture_ids":True,"valid_final_scores":True,"team_rows_balanced":gold["n"]==2*result["n"]==standings["played"],"goals_reconciled":gold["gf"]==gold["ga"]==result["goals"],"points_reconciled":standings["wins"]==standings["losses"] and standings["points"]==3*standings["wins"]+standings["draws"],"foreign_keys_valid":not c.execute("PRAGMA foreign_key_check").fetchall()}
                    if not all(checks.values()): raise ValueError(f"Quality checks failed: {checks}")
                    reports.append({"season":season,**summary,"finished":result["n"],"goals":result["goals"],"team_match_rows":gold["n"],"checks":checks,**receipt})
            if c.execute("PRAGMA integrity_check").fetchone()[0]!="ok": raise ValueError("SQLite integrity check failed")
            fixtures=rows(c,"SELECT f.match_id,f.season,f.matchday,f.kickoff_utc,h.team_name home,a.team_name away,f.finished,f.home_goals,f.away_goals FROM fixture f JOIN team h ON h.team_id=f.home_id JOIN team a ON a.team_id=f.away_id ORDER BY season,matchday,kickoff_utc,match_id")
            standings=rows(c,"SELECT * FROM standings ORDER BY season,points DESC,gd DESC,gf DESC,team_name")
            team_matches=rows(c,"SELECT * FROM team_match ORDER BY season,match_id,venue")
            for name,data in (("fixtures",fixtures),("standings",standings),("team_match",team_matches)): export_csv(stage/f"{name}.csv",data,["season","match_id","matchday","team_id","opponent_id","venue","gf","ga"] if name=="team_match" else None if data else ["season","team_id","team_name","played","wins","draws","losses","gf","ga","gd","points"])
            report={"source":"OpenLigaDB","license":"ODbL 1.0","generated_utc":now(),"seasons":reports}
            (stage/"quality_report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
            # Static dashboard payload (no live API calls from visitors).
            dashboard={"report":report,"fixtures":fixtures,"standings":standings}
            (stage/"data.js").write_text("window.FDE_DATA = "+json.dumps(dashboard,ensure_ascii=True,separators=(",",":"))+";\n",encoding="utf-8")
        finally: c.close()
        for p in stage.iterdir(): os.replace(p,out/p.name)
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seasons",nargs="+",type=int,default=[2023,2024])
    parser.add_argument("--raw-dir",type=Path,default=ROOT/"data/raw")
    parser.add_argument("--out",type=Path,default=ROOT/"output")
    mode=parser.add_mutually_exclusive_group(); mode.add_argument("--refresh",action="store_true"); mode.add_argument("--offline",action="store_true")
    args=parser.parse_args()
    if any(not 1963<=s<=datetime.now(timezone.utc).year for s in args.seasons): parser.error("Season must be a Bundesliga starting year")
    report=build(args.seasons,args.raw_dir,args.out,args.refresh,args.offline)
    print(json.dumps(report,indent=2,ensure_ascii=False))
if __name__=="__main__": main()
