"""Evidence-checked content breakdowns and library intelligence (no inference calls)."""
import copy
import math
from datetime import datetime

FIELDS = ('hook','spoken_opening','opening_visual','caption','format','cta','pattern','performance_hypothesis','adaptation_script')

def number(v):
    if type(v) not in (int,float) or not math.isfinite(v) or v<0:
        raise ValueError('Expected a finite nonnegative time')
    return v

def validate(value):
    if not isinstance(value,dict):raise ValueError('Breakdown must be an object')
    out=copy.deepcopy(value)
    if out.get('status') not in ('complete','partial','needs_input'):raise ValueError('Invalid breakdown status')
    evidence=out.get('evidence',[])
    if not isinstance(evidence,list) or len(evidence)>500:raise ValueError('Invalid evidence list')
    indexed={}
    for e in evidence:
        if not isinstance(e,dict) or not isinstance(e.get('id'),str) or not e['id'] or e['id'] in indexed:raise ValueError('Evidence needs unique IDs')
        if e.get('kind') not in ('transcript','frame','caption','metrics','source'):raise ValueError('Unsupported evidence kind')
        if not isinstance(e.get('source'),str) or not e['source']:raise ValueError('Evidence source required')
        if not isinstance(e.get('text',''),str):raise ValueError('Evidence text must be a string')
        if e.get('at') is not None:number(e['at'])
        indexed[e['id']]=e
    def claim(c, kinds=None):
        if c is None:return
        if not isinstance(c,dict) or not isinstance(c.get('text'),str) or not c['text'].strip():raise ValueError('Claim text required')
        if c.get('kind') not in ('observed','inferred','original'):raise ValueError('Claim kind required')
        refs=c.get('evidence_ids',[])
        if not refs or any(r not in indexed for r in refs):raise ValueError('Claim needs known evidence IDs')
        if kinds and not any(indexed[r]['kind'] in kinds for r in refs):raise ValueError('Claim lacks the required evidence type')
    for key in FIELDS:
        claim(out.get(key), {'transcript'} if key=='spoken_opening' else {'frame'} if key=='opening_visual' else {'metrics'} if key=='performance_hypothesis' else None)
    if out.get('performance_hypothesis') and out['performance_hypothesis']['kind']!='inferred':raise ValueError('Performance explanations are hypotheses')
    if out.get('adaptation_script') and out['adaptation_script']['kind']!='original':raise ValueError('Adaptation script must be original')
    duration=out.get('duration_seconds')
    if duration is not None:number(duration)
    for key in ('beats','transcript'):
        rows=out.get(key,[])
        if not isinstance(rows,list) or len(rows)>2000:raise ValueError('Invalid timed rows')
        previous=-1
        for row in rows:
            claim(row,{'transcript'} if key=='transcript' else None)
            start,end=row.get('start'),row.get('end')
            if start is None and end is None and key=='transcript':continue
            number(start);number(end)
            if end<=start or start<previous or (duration is not None and end>duration+0.1):raise ValueError('Invalid or unsorted time range')
            previous=start
    if out.get('status')=='complete' and (not evidence or not out.get('beats') or not out.get('hook')):
        raise ValueError('Complete analysis needs evidence, hook and timed beats')
    if not isinstance(out.get('gaps',[]),list) or any(not isinstance(v,str) for v in out.get('gaps',[])):raise ValueError('Gaps must be strings')
    if not isinstance(out.get('pattern_key',''),str) or len(out.get('pattern_key',''))>150:raise ValueError('Invalid pattern key')
    return out

def groups(posts, analyses):
    grouped={}
    for p in posts:
        a=analyses.get(p['id'],{});key=a.get('pattern_key')
        if not key:continue
        scope = 'paid' if p['distribution']=='paid' else 'source evidence' if p.get('source_kind') in ('code','web','media') else 'organic / unverified'
        g=grouped.setdefault((scope,key),{'key':key,'distribution':scope,'post_ids':[],'creators':set(),'multiples':[]})
        g['post_ids'].append(p['id'])
        if p.get('creator'):g['creators'].add((p['platform'],p['creator'].lower()))
        m=p.get('performance',{}).get('multiple')
        if m is not None:g['multiples'].append(m)
    result=[]
    for g in grouped.values():
        g['creator_count']=len(g.pop('creators'));ms=g.pop('multiples')
        g['measured_count']=len(ms);g['above_baseline_count']=sum(m>1 for m in ms)
        g['label']='Observed across creators' if g['creator_count']>=2 else 'Single-creator example'
        result.append(g)
    return sorted(result,key=lambda g:(-g['creator_count'],-len(g['post_ids']),g['key']))

def cohort_rankings(posts):
    """Ranks only this collected sample; same platform/category/provider/metric and age band."""
    from datetime import timezone
    now=datetime.now(timezone.utc)
    pools={}
    for p in posts:
        if p.get('source_kind') in ('code','web','media'):continue
        if p.get('distribution')=='paid' or not p.get('category') or not p.get('published_at'):continue
        snaps=p.get('snapshots',[])
        if not snaps:continue
        latest=max(snaps,key=lambda s:datetime.fromisoformat(s['retrieved_at'].replace('Z','+00:00')))
        observed=latest.get('observed_at')
        if not observed or not latest.get('definition'):continue
        when=datetime.fromisoformat(observed.replace('Z','+00:00'));published=datetime.fromisoformat(p['published_at'].replace('Z','+00:00'))
        age=(when-published).total_seconds()/86400
        if not 2<=age<=45 or not 0<=(now-when).total_seconds()<=86400:continue
        views=latest.get('metrics',{}).get('views')
        if views is None:continue
        key=(p['platform'],p['category'],latest['provider'],latest['definition'])
        pools.setdefault(key,[]).append((p['id'],views))
    result={}
    for key,rows in pools.items():
        if len(rows)<5:continue
        for pid,views in rows:
            rank=1+sum(v>views for _,v in rows)
            result[pid]={'rank':rank,'sample_size':len(rows),'category':key[1], 'post_ids':[i for i,_ in rows],
                         'scope':'Collected sample only; posts 2–45 days old, observations in past 24 hours; tied views share rank'}
    return result
