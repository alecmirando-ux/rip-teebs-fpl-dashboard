#!/usr/bin/env python3
"""Fetch completed FPL Draft league fixtures and rebuild the dashboard data."""
import json, math, os, statistics, urllib.request
from datetime import datetime, timezone

LEAGUE_ID = int(os.environ.get("FPL_DRAFT_LEAGUE_ID", "17512"))
API_URL = f"https://draft.premierleague.com/api/league/{LEAGUE_ID}/details"

req = urllib.request.Request(API_URL, headers={"User-Agent": "Mozilla/5.0 (compatible; FPL-Draft-League-Dashboard/1.0)"})
with urllib.request.urlopen(req, timeout=30) as response:
    raw = json.load(response)

entries = raw.get("league_entries", [])
fixtures = [m for m in raw.get("matches", []) if m.get("finished") is True and m.get("league_entry_1_points") is not None and m.get("league_entry_2_points") is not None]
if not entries or not fixtures:
    raise RuntimeError("The API response did not contain league entries and completed, scored fixtures; refusing to overwrite the published data.")

teams_by_id = {}
for e in entries:
    eid = e["id"]
    first = (e.get("player_first_name") or "").strip()
    last = (e.get("player_last_name") or "").strip()
    manager = (first + " " + last).strip() or "Manager not assigned"
    name = e.get("entry_name") or "Unassigned team"
    teams_by_id[eid] = {"id": eid, "name": name, "manager": manager, "short": e.get("short_name") or "—", "weekly": []}

weeks = sorted({m["event"] for m in fixtures})
for gw in weeks:
    games = [m for m in fixtures if m["event"] == gw]
    scores = {}
    opponents = {}
    for m in games:
        a,b=m["league_entry_1"],m["league_entry_2"]
        if a not in teams_by_id or b not in teams_by_id: continue
        pa,pb=m["league_entry_1_points"],m["league_entry_2_points"]
        scores[a]=pa; scores[b]=pb; opponents[a]=(b,pb); opponents[b]=(a,pa)
    if len(scores) != len(teams_by_id):
        # Only use complete league gameweeks, avoiding partial/in-progress rounds.
        continue
    ordered=sorted(scores.values(), reverse=True)
    def rank(value):
        return (ordered.index(value)+1 + (len(ordered)-ordered[::-1].index(value)))/2
    for tid,t in teams_by_id.items():
        opp_id, against=opponents[tid]
        vals=list(scores.values())
        wins=sum(v < scores[tid] for v in vals)
        draws=sum(v == scores[tid] for v in vals)-1
        t["weekly"].append({"gw":gw,"points":scores[tid],"opponent":opp_id,"against":against,
            "rank_for":rank(scores[tid]),"rank_against":rank(against),
            "expected_against":sum(v for k,v in scores.items() if k!=tid)/(len(scores)-1),
            "allplay_wins":wins,"allplay_draws":draws})

weeks=sorted({w["gw"] for t in teams_by_id.values() for w in t["weekly"]})
if not weeks:
    raise RuntimeError("No fully completed gameweeks found; refusing to overwrite the published data.")

out=[]
for tid,t in teams_by_id.items():
    weekly=[w for w in t["weekly"] if w["gw"] in weeks]
    if not weekly: continue
    wins=draws=losses=0
    for w in weekly:
        opp=teams_by_id[w["opponent"]]
        ow=next(x for x in opp["weekly"] if x["gw"]==w["gw"])
        if w["points"]>ow["points"]: wins+=1
        elif w["points"]<ow["points"]: losses+=1
        else: draws+=1
    points=sum(w["points"] for w in weekly)
    avg=points/len(weekly)
    against=sum(w["against"] for w in weekly)/len(weekly)
    expected=sum(w["expected_against"] for w in weekly)/len(weekly)
    actual_equiv=wins+0.5*draws
    expected_equiv=sum((w["allplay_wins"]+0.5*w["allplay_draws"])/7 for w in weekly)
    vals=[w["points"] for w in weekly]
    out.append({"id":tid,"name":t["name"],"manager":t["manager"],"short":t["short"],"gws":len(weekly),"points":points,"avg":avg,
      "against":against,"expectedAgainst":expected,"againstDelta":against-expected,
      "avgRank":sum(w["rank_for"] for w in weekly)/len(weekly),"avgOppRank":sum(w["rank_against"] for w in weekly)/len(weekly),
      "wins":wins,"draws":draws,"losses":losses,"actualEquiv":actual_equiv,"expectedEquiv":expected_equiv,"luck":actual_equiv-expected_equiv,
      "sd":statistics.pstdev(vals) if len(vals)>1 else 0,"best":max(vals),"worst":min(vals),
      "highWeeks":sum(v>=60 for v in vals),"lowWeeks":sum(v<35 for v in vals),"weekly":weekly})

# Keep the same ordering as the league entry list for stable selectors.
last_gw=max(weeks)
remaining=[]
for m in raw.get("matches", []):
    if m.get("finished") is False and m.get("event", 0) > last_gw:
        a,b=m.get("league_entry_1"),m.get("league_entry_2")
        if a in teams_by_id and b in teams_by_id:
            remaining.append({"gw":m["event"],"team1":a,"team2":b})
result={"league_id":LEAGUE_ID,"league_name":raw.get("league",{}).get("name","FPL Draft League"),
        "season":"FPL Draft","updated_at":datetime.now(timezone.utc).isoformat(),"gameweeks":weeks,"teams":out,
        "remaining_fixtures":remaining}
with open("data.json","w",encoding="utf-8") as f:
    json.dump(result,f,ensure_ascii=False,separators=(",",":"))
print(f"Updated {result['league_name']}: {len(out)} teams, completed GWs {weeks[0]}–{weeks[-1]} ({len(weeks)} total).")
