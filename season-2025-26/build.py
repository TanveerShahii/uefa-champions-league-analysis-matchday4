"""Rebuild the European Nights match explorer from the reviewed source snapshots."""
import argparse, csv, html, json, re, sqlite3, subprocess, unicodedata
from collections import Counter,defaultdict
from datetime import datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parent
SOURCE='https://www.uefa.com/uefachampionsleague/news/029c-1e9a2f63fe2d-ebf9ad643892-1000--champions-league-all-the-fixtures-and-results/'
STATS=['possessionPct','totalShots','shotsOnTarget','totalPasses','accuratePasses','wonCorners','foulsCommitted','saves','yellowCards','redCards','interceptions','totalTackles','offsides']
STAGE={'Final':'final','Semi-final results':'semifinals','Quarter-final results':'quarterfinals','Round of 16 results':'round-of-16','Knockout phase play-off results':'knockout-round-playoffs','League phase results':'league-phase'}
def csvread(p):
    with p.open() as f: return list(csv.DictReader(f))
def write(p,rows,fields):
    with p.open('w',newline='') as f:
        w=csv.DictWriter(f,fields);w.writeheader();w.writerows(rows)
def clean(s):
    return html.unescape(re.sub('<[^>]+>',' ',s)).replace('\ufeff','').replace('\u200b','').strip()
def norm(s):
    return re.sub('[^a-z0-9]','',unicodedata.normalize('NFKD',s).encode('ascii','ignore').decode().lower())
def num(x):
    return round(float(x),2) if x not in ('',None) else None
def sources(folder, uefa_page):
    official_rows=csvread(folder/'uefa_player_match_stats.csv')
    matches=csvread(folder/'matches.csv')
    stats=csvread(folder/'team_match_stats.csv')
    teams=defaultdict(dict)
    for p in official_rows:teams[int(p['uefa_match_id'])][p['home_away']]=p['team']
    stamp={int(p['uefa_match_id']):p['date_utc'] for p in official_rows}
    found={};stage=None;day=0
    tokens=re.compile(r'<(h[23])[^>]*>(.*?)</\1>|<a\b[^>]*href="([^"]*/match/(\d+)[^"]*)"[^>]*>(.*?)</a>',re.S)
    for m in tokens.finditer(uefa_page):
        h,heading,url,i,line=m.groups()
        if h=='h2':
            stage=STAGE.get(clean(heading));day=0
        elif h=='h3':
            mt=re.match(r'Matchday (\d+)',clean(heading));day=int(mt[1]) if mt else 0
        elif stage and int(i) in teams and int(i) not in found:
            line=clean(line)
            line=re.sub(r'[\u200e\u200f\u202a-\u202e]','',line)
            a=re.match(r'(.+?)\s+(\d+)[-–](\d+)\s+(.+?)(?:\s*\(.*\))?$',line)
            if a:
                hs,as_=map(int,a.group(2,3))
                ps=re.search(r'\((\d+)[-–](\d+) pens\)',line)
                hname,aname=(teams[int(i)][k] for k in ('home','away'))
                found[int(i)]=dict(id=int(i),date=stamp[int(i)][:10],date_utc=stamp[int(i)],stage=stage,day=day,home=hname,away=aname,hg=hs,ag=as_,pens=list(map(int,ps.groups())) if ps else None,url=url)
    assert len(found)==189, f'UEFA results coverage: {len(found)}'
    def canonical(s):
        x=norm(s)
        groups=[
         ('AFC Ajax','Ajax Amsterdam'),('Arsenal FC','Arsenal'),('Atalanta BC','Atalanta'),
         ('Atlético de Madrid','Atlético Madrid'),('Bayer 04 Leverkusen','Bayer Leverkusen'),
         ('Chelsea FC','Chelsea'),('Club Brugge KV','Club Brugge'),('F.C. Copenhagen','F.C. København'),
         ('FC Barcelona','Barcelona'),('FC Bayern München','Bayern Munich'),
         ('FC Internazionale Milano','Internazionale'),('FC Kairat Almaty','Kairat Almaty'),
         ('FK Bodø/Glimt','Bodo/Glimt'),('Galatasaray A.Ş.','Galatasaray'),
         ('Liverpool FC','Liverpool'),('Newcastle United FC','Newcastle United'),
         ('Olympiacos FC','Olympiacos'),('Olympique de Marseille','Marseille'),
         ('Pafos FC','Pafos'),('Qarabağ FK','FK Qarabag'),
         ('R. Union Saint-Gilloise','Union St.-Gilloise'),('Real Madrid C.F.','Real Madrid'),
         ('SK Slavia Praha','Slavia Prague'),('SL Benfica','Benfica'),('SSC Napoli','Napoli'),
         ('Sporting Clube de Portugal','Sporting CP'),('Villarreal CF','Villarreal')]
        aliases={norm(k):norm(b) for a,b in groups for k in (a,b)}

        return aliases.get(x,x)
    def match_key(date,h,a):
        return date[:10],canonical(h),canonical(a)
    espn={match_key(p['date_utc'],p['home_team'],p['away_team']):p for p in matches}
    bystats={(r['match_id'],r['home_away']):r for r in stats}
    notjoined=[]
    for i,m in found.items():
        k=match_key(m['date'],m['home'],m['away'])
        z=espn.get(k)
        if not z:
            # Require kickoff, score, and both teams where possible; no silent fuzzy joins.
            candidates=[p for p in matches if p['date_utc'][:16]==m['date_utc'][:16] and int(p['home_score'])==m['hg'] and int(p['away_score'])==m['ag'] and (canonical(p['home_team'])==k[1] or canonical(p['away_team'])==k[2])]
            if len(candidates)==1: z=candidates[0]
        if not z:
            notjoined.append((i,m['date'],m['home'],m['away']));continue
        assert (int(z['home_score']),int(z['away_score']))==(m['hg'],m['ag'])
        m['venue']=z.get('venue');m['city']=z.get('city');m['espn']=int(z['match_id'])
        m['stats']=[[num(bystats.get((z['match_id'],side),{}).get(k)) for k in STATS] for side in ('home','away')]
    if notjoined: print('Unmatched team stats:',notjoined)
    return found,official_rows

ROW=re.compile(r"^\s*(?:(\S.*?)\s+)?(\d{1,3})\s+(\d{1,3})['’](\d{2})[\"”](.*)$")
TAIL=re.compile(r'\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)(?:\s+\d+%)?\s*$')
def parse_passes(pdf, sides):
    if not pdf.exists():return {},{}
    raw=subprocess.check_output(['pdftotext','-layout',str(pdf),'-'],text=True)
    values={};connections=defaultdict(list)
    for page in re.split(r'(?mi)^.*Total passes received:.*$',raw):
        lines=page.splitlines();tmp=[]
        for j,line in enumerate(lines):
            if not (("'" in line or "’" in line) and ('"' in line or '”' in line)):continue
            m=ROW.match(line.strip())
            if not m:
                standalone=re.match(r"^\s*(\d{1,3})['’](\d{2})[\"”](.*)$",line)
                if not standalone:continue
                previous=next((re.match(r'^\s*([^0-9]+?)\s+(\d{1,3})\s*$',q)
                               for q in reversed(lines[max(0,j-6):j])
                               if re.match(r'^\s*([^0-9]+?)\s+(\d{1,3})\s*$',q)),None)
                if not standalone or not previous: continue
                m=ROW.match(previous[1]+' '+previous[2]+' '+line.strip())
                if not m: continue
            nm,no,mm,ss,remain=m.groups();rem=remain
            ends=TAIL.search(rem)
            if not ends or not rem.rstrip().endswith('%'):
                for nxt in lines[j+1:j+5]:
                    if ROW.match(nxt) or 'Total passes' in nxt:break
                    candidate=TAIL.search(nxt)
                    if candidate and nxt.rstrip().endswith('%'):
                        rem=remain+' '+nxt if not ends or remain.strip() else nxt
                        ends=TAIL.search(rem)
                        break
            if not ends: continue
            nums=list(map(int,ends.groups()))
            if nums[6]>nums[7] or any(nums[k]>nums[k+1] for k in (0,2,4)): continue
            if nums[0]+nums[2]+nums[4]!=nums[6] or nums[1]+nums[3]+nums[5]!=nums[7]:
                nums[:6]=[None]*6
            matrix=re.findall(r'\b\d+\b|(?<!\S)-(?!\S)',rem[:ends.start()])
            tmp.append((int(no),int(mm)*60+int(ss),norm(nm or ''),nums,matrix))
        if not tmp:continue
        def confidence(side):
            return sum(no in side and (abs(int(side[no]['played_seconds'])-pt)<=12 or norm(side[no]['player'])==name) for no,pt,name,_,_ in tmp)
        scores={a:confidence(b) for a,b in sides.items()}
        ordered=sorted(scores,key=scores.get,reverse=True)
        side=ordered[0]
        if scores[side]<3 or scores[side]==scores[ordered[1]]:continue
        jerseys=[t[0] for t in tmp]
        for idx,(no,pt,nm,ns,matrix) in enumerate(tmp):
            p=sides[side].get(no)
            if not p or (abs(int(p['played_seconds'])-pt)>90 and norm(p['player'])!=nm):continue
            values[side,no]=ns
            if len(matrix)==len(jerseys)-1:
                counts=[int(x) if x!='-' else 0 for x in matrix]
                if sum(counts)==ns[6]:
                    for receiver,count in zip(jerseys[:idx]+jerseys[idx+1:],counts):
                        if count and receiver in sides[side]:connections[side].append((no,receiver,count))
    return values,connections

def build(folder,page,tpcache):
    matches,source=sources(folder,page)
    typed=[]; pby=defaultdict(lambda: {'home':{},'away':{}}); byid=defaultdict(list)
    for p in source:pby[int(p['uefa_match_id'])][p['home_away']][int(p['jersey_number'])]=p
    missing={}
    for i,sides in pby.items():
        passes,edges=parse_passes(tpcache/f'{i}.pdf',sides)
        m=matches[i]
        m['edges']=[edges.get(side,[]) for side in ('home','away')]
        for side,players in sides.items():
            for no,p in players.items():
                pp=passes.get((side,no))
                scoredata=(num(p.get('goals')),num(p.get('attempts_on_target')))
                pts=int(p['played_seconds'])
                d=dict(match_id=i,side=side,team=p['team'],player_id=int(p['uefa_player_id']),player=p['player'],role=p['position'],jersey=no,starter=(p['started']=='True'),seconds=pts,goals=int(scoredata[0] or 0),on_target=int(scoredata[1] or 0),shots=sum(int(num(p.get(k)) or 0) for k in ('attempts_on_target','attempts_off_target','attempts_blocked','attempts_post','attempts_bar')),fouls=int(num(p.get('fouls_committed')) or 0),fouls_won=int(num(p.get('fouls_suffered')) or 0),offsides=int(num(p.get('offsides')) or 0),yellow=int(num(p.get('yellow_cards')) or 0),red=int(num(p.get('red_cards')) or 0),completed=pp[6] if pp else None,attempted=pp[7] if pp else None,long_completed=pp[0] if pp else None,long_attempted=pp[1] if pp else None,medium_completed=pp[2] if pp else None,medium_attempted=pp[3] if pp else None,short_completed=pp[4] if pp else None,short_attempted=pp[5] if pp else None)
                typed.append(d);byid[i].append(d)
                if not pp:missing[i]=missing.get(i,0)+1
    out=ROOT/'data';out.mkdir(exist_ok=True)
    # Preserve facts, attribution and reproducibility without redistributing UEFA PDFs.
    mf=[{k:v for k,v in m.items() if k not in ('edges','stats','pens')}|{'shootout_home':m['pens'][0] if m['pens'] else None,'shootout_away':m['pens'][1] if m['pens'] else None} for m in matches.values()]
    write(out/'matches.csv',mf,list(dict.fromkeys(k for m in mf for k in m)))
    statsrows=[dict(match_id=m['id'],side=side,**dict(zip(STATS,m['stats'][j]))) for m in matches.values() if 'stats'in m for j,side in enumerate(('home','away'))]
    write(out/'team_match.csv',statsrows,['match_id','side']+STATS)
    write(out/'player_match.csv',typed,list(typed[0]))
    edge_rows=[dict(match_id=m['id'],side=side,from_jersey=a,to_jersey=b,num=c) for m in matches.values() for j,side in enumerate(('home','away')) for a,b,c in m['edges'][j]]
    write(out/'passing_edges.csv',edge_rows,['match_id','side','from_jersey','to_jersey','num'])
    print('Match coverage:',len(matches),'team matches:',len(statsrows)//2,'player appearances:',len(typed),'passing:',len(typed)-sum(missing.values()),'matches with missing rows:',len(missing),'edges:',len(edge_rows))

def render():
    out=ROOT/'data'; db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
    db.executescript((ROOT/'analysis.sql').read_text().split('-- VIEWS')[0])
    def bulk(table,path,fields,parse):
        data=csvread(out/path);db.executemany(f'INSERT INTO {table} ({",".join(fields)}) VALUES ({",".join("?" for _ in fields)})',[parse(r) for r in data]);return data
    matches=bulk('matches','matches.csv',['id','date','day','stage','home','away','hg','ag'],lambda r:[r[k] for k in ['id','date','day','stage','home','away','hg','ag']])
    pfields=list(csvread(out/'player_match.csv')[0])
    numeric=set(pfields)-{'team','player','side','role','starter'}
    players=bulk('players','player_match.csv',pfields,lambda r:[(num(r[k]) if k in numeric else (1 if r[k]=='True' else 0) if k=='starter' else r[k]) for k in pfields])
    edges=csvread(out/'passing_edges.csv')
    db.executescript((ROOT/'analysis.sql').read_text().split('-- VIEWS')[1])
    ratings={(r['match_id'],r['player_id']):r['rating'] for r in db.execute('SELECT * FROM player_rating')}
    rank=[dict(r) for r in db.execute('SELECT * FROM league_rank ORDER BY day,rank,team')]
    ds=defaultdict(dict)
    for row in csvread(out/'team_match.csv'):ds[int(row['match_id'])][row['side']]=[num(row[k]) for k in STATS]
    pl=defaultdict(lambda:[[],[]])
    for p in players:
        i=int(p['match_id']);j=int(p['side']=='away');rating=ratings.get((i,int(p['player_id'])))
        pl[i][j].append([p['player'],p['role'],int(p['jersey']),int(p['seconds']),int(p['starter']=='True'),int(p['goals']),int(p['shots']),int(p['on_target']),num(p['completed']),num(p['attempted']),rating,int(p['fouls']),int(p['yellow']),int(p['red']),num(p['long_completed']),num(p['long_attempted']),num(p['medium_completed']),num(p['medium_attempted']),num(p['short_completed']),num(p['short_attempted'])])
    e=defaultdict(lambda:[[],[]])
    for row in edges:e[int(row['match_id'])][int(row['side']=='away')].append([int(row[k]) for k in ('from_jersey','to_jersey','num')])
    mm=[dict(id=int(m['id']),date=m['date'],stage=m['stage'],day=int(m['day']),home=m['home'],away=m['away'],hg=int(m['hg']),ag=int(m['ag']),venue=m.get('venue',''),city=m.get('city',''),url=m['url'],pens=[m['shootout_home'],m['shootout_away']] if m['shootout_home'] else None,stats=[ds[int(m['id'])].get(s) for s in ('home','away')],pl=pl[int(m['id'])],edges=e[int(m['id'])]) for m in matches]
    assert len(mm)==189 and sum(m['hg']+m['ag'] for m in mm)==655
    assert Counter(m['day'] for m in mm if m['day'])=={i:18 for i in range(1,9)}
    assert len(players)==5849 and len({(p['match_id'],p['player_id']) for p in players})==5849
    assert len(rank)==36*8
    assert all(0<=p[10]<=10 for m in mm for s in m['pl'] for p in s if p[10] is not None)
    assert sum(x['pts'] for x in rank if x['day']==8)==432-sum(m['hg']==m['ag'] for m in mm if m['day'])
    final=next(m for m in mm if m['stage']=='final')
    assert final['pens']==['4','3'] and (final['hg'],final['ag'])==(1,1)
    assert sum(1 for s in final['pl'] for p in s if p[9] is not None)>25
    payload=json.dumps(dict(matches=mm,rank=rank,stat_keys=STATS,counts=dict(matches=len(mm),players=len(players),passing=sum(p['attempted']!='' for p in players),team=sum(all(m['stats']) for m in mm),goals=655,rated=len(ratings))),ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    output=(ROOT/'dashboard.template.html').read_text().replace('__SEASON_DATA__',payload)
    (ROOT/'dist').mkdir(exist_ok=True);(ROOT/'dist/index.html').write_text(output)
    print('Rendered:',len(output),'chars; data assertions passed.')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sources',type=Path);p.add_argument('--uefa-html',type=Path);p.add_argument('--passing-cache',type=Path)
    a=p.parse_args()
    if a.sources:build(a.sources,a.uefa_html.read_text(),a.passing_cache)
    render()
