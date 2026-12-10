"""A local registry of isolated brand studios. Request-scoped routing, never a global selection."""
import copy
import json
import secrets
import uuid
import threading
from pathlib import Path
import growth


class Workspace:
    def __init__(self, root, factory, registrations=()):
        self.root=Path(root).expanduser().resolve();self.root.mkdir(parents=True,exist_ok=True)
        self.lock=threading.RLock();self.factory=factory;self.token=secrets.token_urlsafe(32);self.apps={};self.locks=[]
        self.path=self.root/'brands.json'
        self.registry=json.loads(self.path.read_text()) if self.path.exists() else {'version':1,'brands':[]}
        for value in registrations:
            name,path=value.split('=',1);self.register(name,Path(path).expanduser().resolve())
        if not self.registry['brands']:self.register('My brand',self.root/'brands/default')
        for row in self.registry['brands']:self.load(row)
        self.save()

    def register(self,name,path):
        name=growth.text(name,'brand name',limit=80)
        if path==self.root:raise ValueError('Brand directory must differ from workspace root')
        if any(Path(b['path']).resolve()==path for b in self.registry['brands']):return
        if any(b['name'].casefold()==name.casefold() for b in self.registry['brands']):raise ValueError('Brand name already exists')
        self.registry['brands'].append({'id':uuid.uuid4().hex,'name':name,'path':str(path)})

    def load(self,row):
        import fcntl
        path=Path(row['path']);path.mkdir(parents=True,exist_ok=True)
        lock=(path/'.server.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);self.locks.append(lock)
        app=self.factory(path);app.token=self.token;app.brand_id=row['id'];self.apps[row['id']]=app

    def save(self):
        app=next(iter(self.apps.values()),None)
        if app:app.lib.atomic(self.path,self.registry)

    def select(self,ident=None):
        ident=ident or self.registry['brands'][0]['id']
        if ident not in self.apps:raise ValueError('Unknown brand')
        return self.apps[ident]

    def public(self,app):
        data=app.public();data['active_brand_id']=app.brand_id
        for job in data['jobs']:
            for artifact in job.get('artifacts',[]):artifact['url']=artifact['url'].split('?')[0]+'?brand='+app.brand_id
        for draft in data['growth']['drafts']:
            for artifact in draft.get('visual_package',{}).get('assets',[]):artifact['url']=artifact['url'].split('?')[0]+'?brand='+app.brand_id
        for ref in data.get('workflow',{}).get('references',[]):
            ref['url']=ref['url'].split('?')[0]+'?brand='+app.brand_id
            ref.pop('hosting',None)
        for project in data.get('workflow',{}).get('projects',[]):
            for take in project['takes']:
                for artifact in take.get('assets',[]):artifact['url']=artifact['url'].split('?')[0]+'?brand='+app.brand_id
        data['brands']=[{'id':b['id'],'name':b['name'],'accounts':copy.deepcopy(self.apps[b['id']].state['accounts']),
            'references':len(self.apps[b['id']].state['posts']), 'drafts':len(self.apps[b['id']].state['growth']['drafts']),
            'active_jobs':sum(j['status'] in ('running','queued') for j in self.apps[b['id']].state['jobs'])} for b in self.registry['brands']]
        return data

    def dispatch(self,app,action,data):
        if action=='brand_create':
            if len(self.apps)>=100:raise ValueError('Brand limit reached')
            name=growth.text(data.get('name'),'brand name',limit=80)
            if any(b['name'].casefold()==name.casefold() for b in self.registry['brands']):raise ValueError('Brand name already exists')
            self.register(name,self.root/'brands'/uuid.uuid4().hex);row=self.registry['brands'][-1]
            self.load(row);self.apps[row['id']].state['brief']={'name':name};self.apps[row['id']].save();self.save()
            if hasattr(self,'url'):self.write_runtimes(self.url)
            return {'id':row['id']}
        if action=='brand_rename':
            name=growth.text(data.get('name'),'brand name',limit=80)
            if any(b['name'].casefold()==name.casefold() and b['id']!=app.brand_id for b in self.registry['brands']):raise ValueError('Brand name already exists')
            next(b for b in self.registry['brands'] if b['id']==app.brand_id)['name']=name;self.save();return {'ok':True}
        if action in ('share_references','adapt_brand'):
            target=self.select(data.get('target_brand_id'))
            if target is app:raise ValueError('Choose another brand')
            if action=='share_references':
                ids=data.get('ids');rows=[p for p in app.state['posts'] if p['id'] in (ids or [])]
                if not isinstance(ids,list) or not 1<=len(ids)<=100 or len(rows)!=len(set(ids)):raise ValueError('Choose 1–100 known organic references')
                rows=copy.deepcopy(rows)
                for row in rows:
                    row['saved']=False
                    for key in ('fit','pattern'):row.pop(key,None)
                target.dispatch('import',{'posts':rows});return {'ok':True,'target_brand_id':target.brand_id}
            draft=next((d for d in app.state['growth']['drafts'] if d['id']==data.get('draft_id')),None)
            if not draft:raise ValueError('Unknown source draft')
            # User-selected source material, without transferring source voice or approval.
            body={k:data[k] for k in ('instructions','platform','account_id','campaign_id') if k in data}
            body['subject_brand_id']=data.get('subject_brand_id') or draft.get('subject_brand_id') or app.brand_id
            if body['subject_brand_id'] not in self.apps:raise ValueError('Unknown subject brand')
            body['_adaptation']={'source_brand_id':app.brand_id,'source_draft_id':draft['id'],
                'source_revision':draft['revision'],'text':draft['text'],'evidence':draft['evidence'],
                'content_brief':draft.get('content_brief'), 'source_brief':copy.deepcopy(app.state['brief'])}
            return target.dispatch('handoff' if data.get('handoff') else 'growth_draft',dict(body,kind='growth_draft'))
        if data.get('subject_brand_id') and data['subject_brand_id'] not in self.apps:raise ValueError('Unknown subject brand')
        return app.dispatch(action,data)

    def write_runtimes(self,url):
        self.url=url
        for ident,app in self.apps.items():
            app.runtime_path=app.root/'.runtime.json'
            app.lib.atomic(app.runtime_path,{'url':url,'token':self.token,'brand_id':ident});app.runtime_path.chmod(0o600)
        first=self.select();first.lib.atomic(self.root/'.runtime.json',{'url':url,'token':self.token,'brand_id':first.brand_id});(self.root/'.runtime.json').chmod(0o600)
