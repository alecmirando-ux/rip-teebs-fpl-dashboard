#!/usr/bin/env python3
"""Build Draft Intelligence data from public FPL endpoints and the post-draft squad snapshots."""
import json, os, re, time, urllib.request, unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LEAGUE_ID = int(os.environ.get('FPL_DRAFT_LEAGUE_ID', '17512'))
HEADERS = {'User-Agent': 'Mozilla/5.0 (compatible; RIP-TEEBS-Draft-Intelligence/1.0)', 'Accept': 'application/json'}

def fetch(url, timeout=35):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))

def norm(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '', s)

def main():
    config = json.loads((ROOT/'draft_config.json').read_text(encoding='utf-8'))
    league_data = json.loads((ROOT/'data.json').read_text(encoding='utf-8'))
    weeks = [int(x) for x in league_data.get('gameweeks', [])]
    if not weeks: raise RuntimeError('No completed league gameweeks in data.json')
    last_gw = max(weeks)

    bootstrap = fetch('https://draft.premierleague.com/api/bootstrap-static')
    players = bootstrap.get('elements', [])
    by_name = {}
    for p in players:
        for n in (p.get('web_name'), p.get('first_name','')+' '+p.get('second_name','')):
            if norm(n): by_name[norm(n)] = p
    id_by_key = {}
    by_id = {int(p['id']): p for p in players}
    unresolved = []
    for manager in config['managers']:
        resolved=[]
        for display in manager['players']:
            candidates=[display] + config.get('aliases',{}).get(display, [])
            match=next((by_name.get(norm(c)) for c in candidates if by_name.get(norm(c))), None)
            if not match:
                # Exact surname/full-name suffix fallback, only if unique.
                hits=[p for p in players if norm(display) in (norm(p.get('web_name')), norm(p.get('first_name','')+' '+p.get('second_name','')))]
                if len(hits)==1: match=hits[0]
            if match:
                resolved.append({'element':match['id'],'name':match.get('web_name') or display,'full_name':(match.get('first_name','')+' '+match.get('second_name','')).strip(),'position':match.get('element_type')})
                id_by_key[match['id']]=match
            else:
                unresolved.append({'manager':manager['short'],'player':display})
        manager['resolved_players']=resolved

    # FPL event-live endpoint provides per-gameweek points for each player.
    points_by_gw={}
    for gw in weeks:
        try:
            live=fetch(f'https://fantasy.premierleague.com/api/event/{gw}/live/')
            points_by_gw[gw]={int(x['id']):int(x.get('stats',{}).get('total_points',0) or 0) for x in live.get('elements',[])}
        except Exception as exc:
            print(f'WARNING: could not fetch GW{gw} player points: {exc}')
    available_weeks=sorted(points_by_gw)
    if not available_weeks: raise RuntimeError('Could not retrieve any event-live player points; refusing to publish partial Draft Intelligence.')

    transactions=[]
    try:
        tx=fetch(f'https://draft.premierleague.com/api/draft/league/{LEAGUE_ID}/transactions')
        transactions=tx.get('transactions', [])
        (ROOT/'draft_transactions_latest.json').write_text(json.dumps(tx,separators=(',',':')),encoding='utf-8')
    except Exception as exc:
        snapshot=ROOT/'draft_transactions_initial.json'
        if snapshot.exists(): transactions=json.loads(snapshot.read_text(encoding='utf-8')).get('transactions', [])
        else: raise RuntimeError(f'Could not retrieve league transactions and no snapshot exists: {exc}')
        print(f'WARNING: using saved transaction snapshot: {exc}')

    # Keep only transactions that the API marks with raw result code "a".
    # The UI retains the raw code and reconciliation status; no undocumented codes are relabelled.
    accepted=[t for t in transactions if t.get('result')=='a' and int(t.get('event') or 0)<=last_gw and t.get('element_in') is not None]
    accepted.sort(key=lambda t:(int(t.get('event') or 0), t.get('added',''), int(t.get('id') or 0)))

    ownership={}
    original_owner={}
    for m in config['managers']:
        for p in m['resolved_players']:
            ownership[p['element']]=m['entry_id']; original_owner[p['element']]=m['entry_id']

    # Replay transactions at their effective event. Save ownership before each GW's points are counted.
    tx_by_gw=defaultdict(list)
    for t in accepted: tx_by_gw[int(t['event'])].append(t)
    owned_points=defaultdict(int)
    player_points=defaultdict(int)
    unowned_points=defaultdict(int)
    manager_gw_points=defaultdict(lambda:defaultdict(int))
    ownership_snapshots={}
    transfer_rows=[]
    for gw in available_weeks:
        for t in tx_by_gw.get(gw,[]):
            incoming=int(t['element_in']); outgoing=int(t['element_out']) if t.get('element_out') is not None else None
            entry=int(t['entry'])
            if outgoing is not None and ownership.get(outgoing)==entry:
                del ownership[outgoing]
            ownership[incoming]=entry
            transfer_rows.append({'event':gw,'entry':entry,'element_in':incoming,'element_out':outgoing,'kind':t.get('kind'),'result':t.get('result'),'added':t.get('added'),'transaction_id':t.get('id')})
        ownership_snapshots[gw]=dict(ownership)
        gw_points=points_by_gw[gw]
        for element, pts in gw_points.items():
            player_points[element]+=pts
            owner=ownership.get(element)
            if owner is not None:
                owned_points[(owner,element)]+=pts
                manager_gw_points[owner][gw]+=pts
            else:
                unowned_points[element]+=pts

    # Apply any later transactions (e.g. an in-progress Gameweek) for the current ownership check.
    final_replay=dict(ownership)
    for t in accepted:
        if int(t.get('event') or 0) > max(available_weeks):
            incoming=int(t['element_in']); outgoing=int(t['element_out']) if t.get('element_out') is not None else None
            entry=int(t['entry'])
            if outgoing is not None and final_replay.get(outgoing)==entry: final_replay.pop(outgoing,None)
            final_replay[incoming]=entry

    # Latest public ownership snapshot is used to check the replay, not to silently alter history.
    current_owners={}
    reconciliation={'available':False,'matched':None,'mismatches':[]}
    try:
        status=fetch(f'https://draft.premierleague.com/api/league/{LEAGUE_ID}/element-status')
        for row in status.get('element_status',[]):
            current_owners[int(row['element'])]=int(row['owner']) if row.get('owner') is not None else None
        reconciliation['available']=True
        mismatches=[]
        for element in set(final_replay) | set(current_owners):
            replay=final_replay.get(element)
            owner=current_owners.get(element)
            if replay!=owner: mismatches.append({'element':element,'replayed_owner':replay,'current_owner':owner})
        reconciliation['mismatches']=mismatches[:100]
        reconciliation['matched']=len(mismatches)==0
    except Exception as exc:
        reconciliation['error']=str(exc)

    # Transfer impact is points for incoming vs outgoing player from the effective GW to the latest complete GW.
    impact=[]
    for t in transfer_rows:
        entry=t['entry']; inc=t['element_in']; out=t['element_out']; gw=t['event']
        in_pts=sum(points_by_gw.get(w,{}).get(inc,0) for w in available_weeks if w>=gw)
        out_pts=sum(points_by_gw.get(w,{}).get(out,0) for w in available_weeks if w>=gw) if out is not None else 0
        impact.append({**t,'incoming_name':(by_id.get(inc) or {}).get('web_name') or f'Player {inc}',
                       'outgoing_name':(by_id.get(out) or {}).get('web_name') if out is not None else None,
                       'incoming_points_since':in_pts,'outgoing_points_since':out_pts,'net_points_since':in_pts-out_pts})

    manager_out=[]
    for m in config['managers']:
        eid=m['entry_id']; orig=[]
        for p in m['resolved_players']:
            pts=owned_points[(eid,p['element'])]
            orig.append({'element':p['element'],'name':p['name'],'full_name':p['full_name'],'position':p['position'],'points_while_owned':pts,'season_points':player_points[p['element']]})
        orig.sort(key=lambda x:x['points_while_owned'],reverse=True)
        manager_transfers=[x for x in impact if x['entry']==eid]
        manager_out.append({'entry_id':eid,'team_id':m.get('team_id'),'short':m['short'],'name':m['name'],'original_squad':orig,
            'original_squad_points':sum(x['points_while_owned'] for x in orig),
            'manager_points_by_gw':{str(g):manager_gw_points[eid].get(g,0) for g in available_weeks},
            'transfer_count':len(manager_transfers),'transfers':manager_transfers,
            'best_transfer':max(manager_transfers,key=lambda x:x['net_points_since']) if manager_transfers else None,
            'worst_transfer':min(manager_transfers,key=lambda x:x['net_points_since']) if manager_transfers else None})

    # Players with the most points accumulated while not held by any manager are opportunity candidates.
    missed=[]
    drafted=set(original_owner)
    for p in players:
        eid=int(p['id']); total=player_points[eid]
        if total<=0: continue
        unowned=unowned_points[eid]
        if unowned>0 and eid not in drafted:
            missed.append({'element':eid,'name':p.get('web_name'),'points_while_unowned':unowned,'season_points':total,'team':p.get('team')})
    missed.sort(key=lambda x:x['points_while_unowned'],reverse=True)

    result={'league_id':LEAGUE_ID,'season':config['season'],'through_gw':max(available_weeks),'gameweeks':available_weeks,
      'updated_at':datetime.now(timezone.utc).isoformat(),'managers':manager_out,'transfers':impact,
      'missed_opportunities':missed[:30],'transaction_record_count':len(transactions),
      'transaction_result_counts':{k:sum(1 for t in transactions if t.get('result')==k) for k in sorted({str(t.get('result')) for t in transactions})},
      'result_a_replay_count':len(transfer_rows),'unresolved_screenshot_players':unresolved,
      'reconciliation':reconciliation,
      'methodology':{'result_filter':'Only transaction records with raw API result="a" are replayed; other result codes are retained in source data but not interpreted. This is provisional until confirmed against the live ownership snapshot.',
        'points':'FPL event-live total_points, counted only for gameweeks in the published league dashboard.',
        'ownership':'The seven user-supplied post-draft squad screenshots are the GW1 starting squads. Transfers are applied in their API event before counting that event\'s player points.',
        'draft_order':'The screenshots do not show draft round or pick order; no round/pick rankings are claimed.'}}
    (ROOT/'draft_intelligence.json').write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    print(f"Draft Intelligence updated through GW{result['through_gw']}: {len(transfer_rows)} result=a rows replayed, {len(unresolved)} unresolved screenshot players, ownership reconciliation={reconciliation.get('matched')}")

if __name__=='__main__': main()
