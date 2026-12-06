"""Workspace growth records. Pure validation and copy-on-write transitions."""
import copy
import math
import uuid
from datetime import datetime
from urllib.parse import urlsplit


def empty():
    return {'revision': 0, 'voice': {'revision': 0, 'guidance': '', 'boundaries': '', 'examples': '', 'feedback': '', 'approved': False},
            'opportunities': [], 'drafts': [], 'outcomes': [], 'content_briefs': [], 'profile_review': None}


def text(value, name, required=True, limit=12000):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ValueError(f'Invalid {name}')
    return value.strip()


def url(value):
    value = text(value, 'source URL', limit=2048)
    p = urlsplit(value)
    if p.scheme != 'https' or not p.hostname or p.username or p.password or p.port not in (None,443):
        raise ValueError('Use a public HTTPS source URL without credentials')
    if p.hostname in ('localhost',) or '.' not in p.hostname:
        raise ValueError('Use a public HTTPS source URL')
    return value


def stamp(value):
    value = text(value, 'timestamp', limit=100)
    try:
        if datetime.fromisoformat(value.replace('Z','+00:00')).tzinfo is None: raise ValueError()
    except ValueError: raise ValueError('A timezone-aware ISO timestamp is required')
    return value


def evidence(value):
    if not isinstance(value,list) or not 1 <= len(value) <= 50: raise ValueError('Source evidence is required')
    return [text(x,'evidence reference',limit=2000) for x in value]


def opportunity(row):
    if not isinstance(row,dict): raise ValueError("Expected opportunity object")
    out = {k:text(row.get(k),k,limit=100 if k=='id' else 12000) for k in ('id','context','rationale','contribution')}
    out.update(source_url=url(row.get('source_url')), observed_at=stamp(row.get('observed_at')), evidence=evidence(row.get('evidence')))
    out['priority']=row.get('priority','medium')
    if out['priority'] not in ('high','medium','low'): raise ValueError('Invalid opportunity priority')
    return out


BRIEF_FIELDS=('audience','task','save_reason','evidence_needed','format','next_action','hypothesis','platform')

def content_brief(row):
    if not isinstance(row,dict):raise ValueError('Expected content brief')
    result={k:text(row.get(k),k,limit=4000) for k in BRIEF_FIELDS}
    result.update(id=text(row.get('id') or uuid.uuid4().hex,'brief ID',limit=100),evidence=evidence(row.get('evidence')))
    return result

def profile_review(row):
    if not isinstance(row,dict):raise ValueError('Expected profile review')
    result={k:text(row.get(k),k) for k in ('summary','next_action')}
    result['evidence']=evidence(row.get('evidence'))
    rows=row.get('findings')
    if not isinstance(rows,list) or not 1<=len(rows)<=30:raise ValueError('Expected 1–30 profile findings')
    result['findings']=[]
    for f in rows:
        value={k:text(f.get(k),k,limit=4000) for k in ('surface','observed','recommendation')}
        value['evidence']=evidence(f.get('evidence'));result['findings'].append(value)
    return result


def transition(current, action, data, now):
    g=copy.deepcopy(current)
    if data.get('revision') != g['revision']: raise ValueError('Growth workspace changed. Refresh before saving.')
    if action == 'growth_content_brief':
        b=content_brief(data.get('content_brief'))
        existing={row['id']:row for row in g.setdefault('content_briefs',[])};existing[b['id']]=b
        if len(existing)>500:raise ValueError('Content brief limit reached')
        g['content_briefs']=list(existing.values())
    elif action == 'growth_voice':
        v=g['voice']
        if data.get('approve'):
            if not v['guidance'] or not v['examples']: raise ValueError('Add guidance and approved writing examples first')
            v['approved']=True
        else:
            for k in ('guidance','boundaries','examples','feedback'): v[k]=text(data.get(k,''),k,False)
            v['revision']+=1;v['approved']=False
    elif action == 'growth_review':
        d=next((x for x in g['drafts'] if x['id']==data.get('id')),None)
        if not d: raise ValueError('Unknown draft')
        if 'text' in data:
            d['text']=text(data['text'],'draft');d['revision']+=1;d['status']='draft'
            d['voice_revision']=g['voice']['revision']
            if d.get('visual_package'):
                d['visual_package']['stale_reason']='Copy changed; render and review the pair again'
                d['visual_package'].pop('approved_manifest',None)
        else:
            status=data.get('status')
            if status not in ('approved','dismissed','draft'): raise ValueError('Invalid review status')
            if status=='approved' and (not g['voice']['approved'] or d['voice_revision']!=g['voice']['revision']):
                raise ValueError('Approve the current voice and revise this draft against it first')
            if status=='approved' and d.get('visual_package'):
                if d['visual_package'].get('stale_reason') or d['visual_package']['draft_revision']!=d['revision']:raise ValueError('Visual package is stale; render it again')
                d['visual_package']['approved_manifest']=d['visual_package']['manifest']
            d['status']=status
        d['updated_at']=now
    elif action == 'growth_outcome':
        draft=next((x for x in g['drafts'] if x['id']==data.get('draft_id')),None)
        if not draft: raise ValueError('Choose a known draft')
        o={k:text(data.get(k),k,limit=500) for k in ('experiment_id','account','platform','metric','definition')}
        o['source_url']=url(data.get('source_url'));o['evidence']=evidence(data.get('evidence'))
        o['window_start']=stamp(data.get('window_start'));o['window_end']=stamp(data.get('window_end'))
        if datetime.fromisoformat(o['window_end'].replace('Z','+00:00')) <= datetime.fromisoformat(o['window_start'].replace('Z','+00:00')): raise ValueError('End must follow start')
        o['distribution']=data.get('distribution');o['attribution']=data.get('attribution')
        if o['distribution'] not in ('organic','paid','unknown'): raise ValueError('Invalid distribution')
        if o['attribution'] not in ('account_observation','platform_attributed','experiment'): raise ValueError('Invalid attribution')
        o['value']=data.get('value');o['denominator']=data.get('denominator')
        for key in ('value','denominator'):
            val=o[key]
            if key=='denominator' and val is None: continue
            if isinstance(val,bool) or not isinstance(val,(int,float)) or not math.isfinite(val) or val < 0: raise ValueError('Metrics must be finite nonnegative numbers')
        if o['denominator'] is not None and (o['denominator']<=0 or o['value']>o['denominator']): raise ValueError('Invalid rate denominator')
        if len(g['outcomes'])>=2000: raise ValueError('Export outcomes before adding more')
        o.update(draft_revision=draft['revision'],visual_manifest=draft.get('visual_package',{}).get('manifest'),id=uuid.uuid4().hex,draft_id=draft['id'],opportunity_id=draft.get('opportunity_id'),recorded_at=now,ownership='owned_report_supplied')
        g['outcomes'].append(o)
    else: raise ValueError('Unknown growth action')
    for draft in g['drafts']:
        if draft['status']=='approved' and (not g['voice']['approved'] or draft['voice_revision']!=g['voice']['revision']): draft['status']='draft'
    g['revision']+=1
    return g


def apply_agent(current, kind, result, now):
    """Agents may propose voice/opportunities/drafts; never approve or write outcomes."""
    g=copy.deepcopy(current)
    if kind=='growth_content_job':
        rows=result.get('content_briefs')
        if not isinstance(rows,list) or not 1<=len(rows)<=20:raise ValueError('Expected 1–20 content briefs')
        incoming=[content_brief(row) for row in rows]
        existing={row['id']:row for row in g.setdefault('content_briefs',[])};existing.update({row['id']:row for row in incoming})
        if len(existing)>500:raise ValueError('Content brief limit reached')
        g['content_briefs']=list(existing.values())
    elif kind=='growth_profile_job':
        g['profile_review']=dict(profile_review(result.get('profile_review')),reviewed_at=now,voice_revision=g['voice']['revision'])
    elif kind=='growth_voice_job':
        v=result.get('voice')
        if not isinstance(v,dict): raise ValueError('Voice proposal required')
        g['voice']={k:text(v.get(k,''),k,k in ('guidance','examples')) for k in ('guidance','boundaries','examples','feedback')}
        g['voice'].update(revision=current['voice']['revision']+1,approved=False)
    elif kind=='growth_analyze':
        rows=result.get('opportunities')
        if not isinstance(rows,list) or len(rows)>100: raise ValueError('Expected at most 100 opportunities')
        incoming=[opportunity(r) for r in rows]
        if len({r['id'] for r in incoming})!=len(incoming): raise ValueError('Duplicate opportunity IDs')
        merged={r['id']:r for r in g['opportunities']};merged.update({r['id']:r for r in incoming})
        if len(merged)>1000: raise ValueError('Opportunity limit reached')
        g['opportunities']=list(merged.values())
    elif kind=='growth_draft':
        rows=result.get('drafts')
        if not isinstance(rows,list) or not 1<=len(rows)<=20: raise ValueError('Expected 1–20 drafts')
        known={o['id'] for o in g['opportunities']}
        for row in rows:
            if not isinstance(row,dict): raise ValueError('Expected draft object')
            oid=row.get('opportunity_id')
            if oid is not None and oid not in known: raise ValueError('Unknown opportunity')
            kind_=row.get('kind')
            if kind_ not in ('post','thread','reply','caption','script'): raise ValueError('Invalid draft kind')
            if kind_=='reply' and not oid: raise ValueError('Reply needs a source opportunity')
            g['drafts'].append({'id':uuid.uuid4().hex,'opportunity_id':oid,'kind':kind_,
                'platform':text(row.get('platform'),'platform',limit=100),'text':text(row.get('text'),'draft'),
                'hypothesis':text(row.get('hypothesis'),'hypothesis'),'evidence':evidence(row.get('evidence')),
                'status':'draft','revision':1,'voice_revision':g['voice']['revision'],'updated_at':now})
        if len(g['drafts'])>1000: raise ValueError('Draft limit reached')
    else: raise ValueError('Unknown growth job')
    for draft in g['drafts']:
        if draft['status']=='approved' and (not g['voice']['approved'] or draft['voice_revision']!=g['voice']['revision']): draft['status']='draft'
    g['revision']+=1
    return g


def invalidate(current):
    g=copy.deepcopy(current)
    g['revision']+=1
    g['voice']['approved']=False
    if g.get('profile_review'):g['profile_review']['stale']=True
    for draft in g['drafts']:
        if draft['status']=='approved': draft['status']='draft'
    return g
