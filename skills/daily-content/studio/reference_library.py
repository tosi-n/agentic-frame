"""Brand-local visual references, subject sheets and continuity evidence."""
import base64
import copy
import json
import uuid
from pathlib import Path
from datetime import datetime,timezone
import growth
import visual_package

ACTIONS={'reference_upload','reference_from_take','reference_review','subject_save','subject_sheet_project','shot_references','take_review'}

def ids(value):
    if not isinstance(value,list) or len(value)>30 or any(not isinstance(x,str) for x in value):raise ValueError('Expected a bounded list of IDs')
    return list(dict.fromkeys(value))

class Library:
    def __init__(self,w):
        self.w=w;w.data.setdefault('references',[]);w.data.setdefault('subjects',[])
    def reference(self,id):return next((x for x in self.w.data['references'] if x['id']==id),None) or self.w.missing('reference')
    def subject(self,id):return next((x for x in self.w.data['subjects'] if x['id']==id),None) or self.w.missing('subject')
    def check(self,r):
        p=(self.w.app.root/r['path']).resolve()
        if not p.is_relative_to(self.w.app.root.resolve()) or not p.is_file() or visual_package.digest(p)!=r['sha256']:raise ValueError('Reference bytes changed or disappeared; import and review again')
        if (r.get('review') or {}).get('sha256')!=r['sha256']:raise ValueError('Inspect and approve every reference image before generation')
        return p
    def add(self,data,raw,source):
        if not 0<len(raw)<=10_000_000:raise ValueError('Reference image must be under 10 MB')
        ext='.png' if raw.startswith(b'\x89PNG\r\n\x1a\n') else '.jpg' if raw.startswith(b'\xff\xd8\xff') else '.webp' if raw[:4]==b'RIFF' and raw[8:12]==b'WEBP' else None
        if not ext:raise ValueError('Use PNG, JPEG or WebP images')
        metadata={k:growth.text(data.get(k,''),k,k in ('name','rights'),3000) for k in ('name','role','view','rights','notes')}
        if len(self.w.data['references'])>=500:raise ValueError('Reference library limit reached')
        path=self.w.app.root/'references'/(uuid.uuid4().hex+ext);path.parent.mkdir(exist_ok=True);path.write_bytes(raw)
        try:
            width,height=visual_package.dimensions(path)
            if width*height>40_000_000 or min(width,height)<32:raise ValueError('Reference dimensions unsupported')
        except Exception:path.unlink();raise
        r=dict(metadata,id=path.stem,path=str(path.relative_to(self.w.app.root)),url='/artifacts/'+str(path.relative_to(self.w.app.root)),width=width,height=height,sha256=visual_package.digest(path),source=source,review=None)
        self.w.data['references'].append(r);self.w.save();return r
    def dispatch(self,action,d):
        w=self.w
        if action=='reference_upload':
            try:raw=base64.b64decode(d.get('base64',''),validate=True)
            except Exception:raise ValueError('Invalid image encoding')
            return self.add(d,raw,{'kind':'uploaded','at':w.lib.now()})
        if action=='reference_from_take':
            p=w.project(d['project_id']);t=next((t for t in p['takes'] if t['id']==d['take_id']),None)
            if not t or t['state']!='complete':raise ValueError('Choose a completed image take')
            n=d.get('asset_index',0)
            if type(n)!=int or not 0<=n<len(t.get('assets',[])):raise ValueError('Choose a generated image asset')
            a=t['assets'][n];path=(w.app.root/a['path']).resolve()
            if not path.is_relative_to(w.app.root.resolve()) or path.suffix not in ('.png','.jpg','.jpeg','.webp') or visual_package.digest(path)!=a['sha256']:raise ValueError('Generated reference is missing or changed')
            return self.add(d,path.read_bytes(),{'kind':'generated','project_id':p['id'],'take_id':t['id'],'call_id':t.get('call_id'),'reference_evidence':t.get('reference_evidence',[]),'at':w.lib.now()})
        if action=='reference_review':
            r=self.reference(d['reference_id']);notes=growth.text(d.get('notes'),'inspection notes')
            if visual_package.digest(w.app.root/r['path'])!=r['sha256']:raise ValueError('Reference changed; import again')
            if type(d.get('approved'))!=bool:raise ValueError('Choose approve or reject')
            r['review']={'sha256':r['sha256'] if d['approved'] else None,'notes':notes,'at':w.lib.now()};w.save();return {'ok':True}
        if action=='subject_save':
            w.check_revision(d);old=self.subject(d['id']) if d.get('id') else {'id':uuid.uuid4().hex,'revision':0}
            changes={k:growth.text(d.get(k,old.get(k,'')),k,k in ('name','type','identity','rights'),6000) for k in ('name','type','identity','rights','sheet_brief')}
            refs=ids(d.get('reference_ids',old.get('reference_ids',[])))
            for id in refs:self.reference(id)
            old.update(changes,reference_ids=refs,revision=old['revision']+1)
            if old not in w.data['subjects']:w.data['subjects'].append(old)
            for p in w.data['projects']:
                if any(old['id'] in s.get('subject_ids',[]) for s in (p.get('direction') or {}).get('shots',[])):p.update(revision=p['revision']+1,generation_approval=None)
            w.save();return old
        if action=='subject_sheet_project':
            s=self.subject(d['subject_id'])
            direction={'concept':'Build an inspectable multi-view reference sheet for '+s['name'],'energy_arc':'Static reference sheet, no animation','shots':[{'id':'sheet','start':0,'end':1,'description':s['sheet_brief'] or 'Consistent front, side, rear and face/detail views of the same subject.','reference_ids':s['reference_ids']}]}
            p=w.dispatch('creative_save',{'revision':w.data['revision'],'title':s['name']+' — reference sheet','objective':s['identity']+'\n'+s['sheet_brief']+'\nRights: '+s['rights']+'\nGenerate an actual still image sheet. Use existing references when supplied.','audience':'Production reference','platform':'reference','width':1536,'height':1024,'direction':direction})
            project=w.project(p['id']);project['subject_sheet_for']=s['id'];w.save();return p
        if action=='shot_references':
            w.check_revision(d);p=w.project(d['project_id']);direction=copy.deepcopy(p['direction'])
            if not direction:raise ValueError('Plan shots first')
            for row in d.get('shots',[]):
                shot=next((s for s in direction['shots'] if s['id']==row['id']),None)
                if not shot:raise ValueError('Unknown shot')
                shot['reference_ids']=ids(row.get('reference_ids',[]));shot['subject_ids']=ids(row.get('subject_ids',[]))
                for id in shot['reference_ids']:self.reference(id)
                for id in shot['subject_ids']:self.subject(id)
            p.update(direction=direction,revision=p['revision']+1,generation_approval=None);w.save();return {'ok':True}
        if action=='take_review':
            p=w.project(d['project_id']);t=next(t for t in p['takes'] if t['id']==d['take_id'])
            if t['state']!='complete' or t['project_revision']!=p['revision']:raise ValueError('Review a completed current-revision take')
            if d.get('verdict') not in ('pass','reject'):raise ValueError('Use pass or reject')
            t['continuity_review']={'verdict':d['verdict'],'notes':growth.text(d.get('notes'),'continuity observations'),'fingerprint':self.take_hash(p,t),'at':w.lib.now()}
            if d['verdict']=='reject':t.pop('selection',None)
            w.save();return {'ok':True}
    def take_hash(self,p,t):return self.w.lib.digest([p['revision'],t.get('reference_evidence',[]),t['assets']])
    def reviewed_take(self,p,t):
        shot=next((s for s in (p.get('direction') or {}).get('shots',[]) if s['id']==t['shot_id']),{})
        if shot.get('subject_ids') or shot.get('reference_ids'):
            r=t.get('continuity_review') or {}
            if r.get('verdict')!='pass' or r.get('fingerprint')!=self.take_hash(p,t):raise ValueError('Inspect identity, wardrobe, product details and motion; pass continuity review before selecting')
    def manifest(self,p,plan,require_review=False):
        manifest=[]
        shots={s['id']:s for s in (p.get('direction') or {}).get('shots',[])}
        for call in plan['calls']:
            rows=self.w.execution.references.bindings(call);bound={r['reference_id'] for r in rows};shot=shots.get(call['shot_id'],{})
            required=set(shot.get('reference_ids',[]));subject_sources=[]
            for id in shot.get('subject_ids',[]):
                s=self.subject(id)
                if not s['reference_ids']:raise ValueError('Subject needs an actual reference image or character sheet')
                for source_id in s['reference_ids']:
                    original=self.reference(source_id)
                    derived=any(any(e.get('reference_id')==source_id and e.get('sha256')==original['sha256'] for e in self.reference(b).get('source',{}).get('reference_evidence',[])) for b in bound)
                    if source_id not in bound and not derived:required.add(source_id)
                    if require_review:self.check(original)
                    subject_sources.append({'reference_id':source_id,'sha256':original['sha256'],'review':copy.deepcopy(original['review'])})
            if not required.issubset(bound):raise ValueError('Every assigned subject/reference must be bound into this shot’s native image input')
            for b in rows:
                r=self.reference(b['reference_id'])
                if require_review:self.check(r)
                manifest.append(dict(b,call_id=call['id'],sha256=r['sha256'],path=r['path'],role=r['role'],view=r['view'],review=copy.deepcopy(r['review']),subject_sources=subject_sources))
        return manifest
    def files(self,manifest):
        files={}
        for item in manifest:
            for source in item.get('subject_sources',[]):
                original=self.reference(source['reference_id']);self.check(original)
                if original['sha256']!=source['sha256'] or original['review']!=source['review']:raise ValueError('Subject source approval changed')
            r=self.reference(item['reference_id']);path=self.check(r)
            if r['sha256']!=item['sha256'] or r['review']!=item['review']:raise ValueError('Reference approval changed after generation was approved')
            files[r['id']]=path
        return files
    def urls(self,manifest):
        urls={}
        for id,path in self.files(manifest).items():
            r=self.reference(id)
            h=r.get('hosting') or {}
            if not h or datetime.fromisoformat(h['expires_at'])<=datetime.now(timezone.utc):
                h=self.w.execution.references.host_image(path);r['hosting']=h;self.w.save()
            urls[r['id']]=h['url']
        return urls
