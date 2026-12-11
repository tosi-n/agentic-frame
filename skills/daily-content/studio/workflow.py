"""Persistent calendar, creative projects and exact-revision delivery orchestration."""
import copy
import importlib.util
import json
import math
import shutil
import subprocess
import threading
import time
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import growth
import visual_package
import reference_library

ACTIONS={'generation_providers','calendar_save','calendar_link','calendar_cancel','calendar_retry','scheduler_config','scheduler_tick','creative_save','creative_plan','generation_plan','generation_save','generation_approve','generation_run','generation_poll','take_select','creative_assemble','delivery_channels','delivery_bind','delivery_prepare','delivery_approve','delivery_submit','delivery_reconcile'}
TASKS={'creative_plan','generation_plan','generation_run','generation_poll','growth_draft','creative_assemble','analytics_prepare','delivery_submit','delivery_reconcile'}
ACTIONS |= reference_library.ACTIONS
AGENT_KINDS={'creative_plan','generation_plan'}


def instant(s):return datetime.fromisoformat(growth.stamp(s).replace('Z','+00:00'))

def number(v,name):
    if type(v) not in (int,float) or not math.isfinite(v) or v<0:raise ValueError('Invalid '+name)
    return v


def creative(value):
    if not isinstance(value,dict):raise ValueError('Creative direction required')
    out={k:growth.text(value.get(k,''),k,k in ('concept','energy_arc'),6000) for k in ('concept','camera','lens','lighting','palette','energy_arc','sound_direction')}
    out['references']=[];out['subjects']=[];out['shots']=[]
    for r in value.get('references',[]):
        out['references'].append({'url':growth.url(r.get('url')),'role':growth.text(r.get('role'),'reference role'),'notes':growth.text(r.get('notes',''),'reference notes',False)})
    for s in value.get('subjects',[]):
        out['subjects'].append({k:growth.text(s.get(k,''),k,k in ('name','type'),4000) for k in ('name','type','front','side','back','details','rights')})
    if len(out['references'])>40 or len(out['subjects'])>20:raise ValueError('Too many references or subjects')
    shots=value.get('shots',[])
    if not isinstance(shots,list) or not 1<=len(shots)<=60:raise ValueError('Plan 1–60 shots')
    ids=set();last=0
    for s in shots:
        row={k:growth.text(s.get(k,''),k,k in ('id','description'),6000) for k in ('id','description','camera','emotion','dialogue','audio','transition','effects','continuity')}
        row['start']=number(s.get('start'),'shot start');row['end']=number(s.get('end'),'shot end')
        if row['id'] in ids or row['start']<last or row['end']<=row['start']:raise ValueError('Shots need unique IDs and ordered non-overlapping times')
        for k in ('reference_ids','subject_ids'):row[k]=reference_library.ids(s.get(k,[]))
        ids.add(row['id']);last=row['end'];out['shots'].append(row)
    for k in ('effects_inventory','density_map'):
        out[k]=growth.text(value.get(k,''),k,False,12000)
    return out


class Workflow:
    def __init__(self,app):
        self.app=app;self.lib=app.lib
        path=Path(app.research).parent/'content-delivery/helpers/execution.py'
        if not path.exists():raise ValueError('Install managed content-delivery alongside daily-content 0.11.0')
        spec=importlib.util.spec_from_file_location('content_execution',path);self.execution=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.execution)
        app.state.setdefault('workflow',{'revision':0,'calendar':[],'projects':[],'bindings':[],'channels':[],'deliveries':[],'scheduler':{'enabled':False,'heartbeat':None,'last_error':None}})
        self.library=reference_library.Library(self)
        for entry in self.data['calendar']:
            for task in entry['tasks']:
                if task['status']=='running':task.update(status='interrupted',error='Runner restarted; inspect the linked job before retrying')
        for delivery in self.data['deliveries']:
            if delivery['status']=='submitting':delivery.update(status='unknown',error='Runner restarted during submission; reconcile queue')
    @property
    def data(self):return self.app.state['workflow']
    def save(self):self.data['revision']+=1;self.app.save()
    def project(self,ident):
        return next((p for p in self.data['projects'] if p['id']==ident),None) or self.missing('project')
    def entry(self,ident):
        return next((p for p in self.data['calendar'] if p['id']==ident),None) or self.missing('calendar item')
    def missing(self,name):raise ValueError('Unknown '+name)
    def draft(self,ident):
        return next((d for d in self.app.state['growth']['drafts'] if d['id']==ident),None) or self.missing('draft')
    def account(self,ident):return next((a for a in self.app.state['accounts'] if a['id']==ident),None) or self.missing('account')
    def check_revision(self,d):
        if d.get('revision')!=self.data['revision']:raise ValueError('Workflow changed; refresh before saving')
    def dispatch(self,action,d):
        if action in reference_library.ACTIONS:return self.library.dispatch(action,d)
        if action=='scheduler_tick':return self.tick()
        if action=='scheduler_config':
            if type(d.get('enabled'))!=bool:raise ValueError('Choose enabled or paused')
            self.data['scheduler']['enabled']=d['enabled'];self.save();return {'ok':True}
        if action=='calendar_save':return self.calendar_save(d)
        if action in ('calendar_cancel','calendar_retry'):
            self.check_revision(d);e=self.entry(d['id'])
            if action=='calendar_cancel':
                if any(t['status']=='running' for t in e['tasks']):raise ValueError('Wait for the active task before cancelling local triggers')
                e['cancelled']=True
            else:
                t=next(t for t in e['tasks'] if t['id']==d['task_id'])
                if t['status'] not in ('blocked','missed','interrupted'):raise ValueError('Only stopped tasks may be re-armed')
                if t['kind'] in ('generation_run','delivery_submit'):raise ValueError('Reconcile provider operations using their dedicated controls')
                t.update(status='pending',due_at=self.lib.now(),error=None,job_id=None)
            self.save();return {'ok':True}
        if action=='calendar_link':
            self.check_revision(d);e=self.entry(d['id'])
            if d.get('draft_id'):self.draft(d['draft_id'])
            if d.get('project_id'):self.project(d['project_id'])
            e.update(draft_id=d.get('draft_id',''),project_id=d.get('project_id',''));self.save();return {'ok':True}
        if action=='generation_providers':
            self.data['providers']=self.execution.native.capabilities();self.save();return self.data['providers']
        if action=='creative_save':
            self.check_revision(d);p=self.project(d['id']) if d.get('id') else {'id':uuid.uuid4().hex,'revision':0,'takes':[],'generation':None,'generation_approval':None,'direction':None}
            changes={k:growth.text(d.get(k,p.get(k,'')),k,k in ('title','objective'),6000) for k in ('title','objective','audience','draft_id','platform')}
            changes['generation_provider']=d.get('generation_provider',p.get('generation_provider','treg'))
            if changes['generation_provider'] not in self.execution.native.PROVIDERS:raise ValueError('Unsupported generation provider')
            if changes['draft_id']:self.draft(changes['draft_id'])
            direction=creative(d['direction']) if d.get('direction') else p['direction']
            width=d.get('width',p.get('width',1080));height=d.get('height',p.get('height',1920))
            if any(type(v)!=int or not 320<=v<=4096 for v in (width,height)):raise ValueError('Use canvas dimensions from 320 to 4096 pixels')
            changed=any(changes[k]!=p.get(k,'') for k in changes if k!='draft_id') or direction!=p['direction'] or width!=p.get('width') or height!=p.get('height')
            p.update(changes,direction=direction,width=width,height=height,revision=p['revision']+int(changed),generation_approval=None if changed else p['generation_approval'])
            if p not in self.data['projects']:self.data['projects'].append(p)
            self.save();return {'id':p['id']}
        if action in AGENT_KINDS:return self.agent(action,d)
        if action=='generation_save':
            p=self.project(d['project_id']);self.check_revision(d);plan=self.execution.validate_generation(d['plan']);self.validate_shots(p,plan)
            p.update(generation=plan,generation_approval=None);self.save();return {'ok':True}
        if action=='generation_approve':
            p=self.project(d['project_id']);plan=self.execution.validate_generation(p['generation']);self.validate_shots(p,plan)
            p['generation_approval']={'hash':self.generation_hash(p),'at':self.lib.now(),'used':False};self.save();return {'ok':True}
        if action in ('generation_run','generation_poll'):
            p=self.project(d['project_id'])
            if action=='generation_run':
                a=p.get('generation_approval') or {}
                if a.get('used') or a.get('hash')!=self.generation_hash(p):raise ValueError('Approve this exact generation plan and creative revision')
            refs=self.library.manifest(p,p['generation'],True) if action=='generation_run' else []
            job=self.app.new_job(action,{'project_id':p['id'],'project_revision':p['revision'],'plan':copy.deepcopy(p['generation']),'references':refs})
            if action=='generation_run':p['generation_approval']['used']=True;self.save()
            threading.Thread(target=self.run_generation,args=(job,action=='generation_poll'),daemon=True).start();return job
        if action=='take_select':
            p=self.project(d['project_id']);t=next(t for t in p['takes'] if t['id']==d['take_id'])
            if t['project_revision']!=p['revision']:raise ValueError('Take belongs to an older creative revision')
            if t.get('state')!='complete' or not t.get('assets'):raise ValueError('Only downloaded completed takes can be selected')
            self.library.reviewed_take(p,t)
            start=number(d.get('in',0),'in point');end=number(d.get('out'),'out point')
            if end<=start:raise ValueError('Out point must follow in point')
            asset=self.app.root/t['assets'][0]['path']
            probe=shutil.which('ffprobe')
            if not probe:raise ValueError('FFmpeg required to validate selection bounds')
            raw=subprocess.run([probe,'-v','error','-show_entries','format=duration','-of','json',str(asset)],capture_output=True,check=True,timeout=30)
            duration=json.loads(raw.stdout).get('format',{}).get('duration')
            if duration is not None and end>float(duration)+.1:raise ValueError('Selected segment exceeds media duration')
            t['selection']={'in':start,'out':end,'notes':growth.text(d.get('notes',''),'select notes',False)};self.save();return {'ok':True}
        if action=='creative_assemble':
            p=self.project(d['project_id']);selected=[t for t in p['takes'] if t.get('selection') and t['project_revision']==p['revision']]
            if not selected:raise ValueError('Select usable segments before assembly')
            for t in selected:self.library.reviewed_take(p,t)
            order={s['id']:s['start'] for s in p['direction']['shots']};selected.sort(key=lambda t:order.get(t['shot_id'],0))
            manifest={'project_id':p['id'],'revision':p['revision'],'title':p['title'],'direction':p['direction'],'width':p['width'],'height':p['height'],'brand_artifact_root':str(self.app.root),'references':copy.deepcopy(self.data['references']),'subjects':copy.deepcopy(self.data['subjects']),'selected_takes':[{k:t.get(k) for k in ('id','label','shot_id','selection','assets','reference_evidence','continuity_review')} for t in selected]}
            path=self.app.root/'creative'/p['id']/('edit-'+uuid.uuid4().hex+'.json');self.lib.atomic(path,manifest)
            job=self.app.dispatch('handoff' if d.get('handoff') else 'growth_visual',{'kind':'growth_visual','draft_id':p['draft_id'],'route':d.get('route','hyperframes'),'format':'directed video','width':p['width'],'height':p['height'],'instructions':'Read the creative-production skill if installed. Read the complete edit manifest at '+str(path)+'. It contains selected local assets, exact in/out ranges and full creative direction. Assemble these selections using the selected editing skill; inspect source media and final frames, preserve editable source, and return the normal visual package. This authorized QA/production assembly does not authorize publication or paid generation.'})
            p['assembly_job_id']=job['id'];self.save();return job
        if action=='delivery_channels':
            client=self.execution.Postiz(self.lib);rows=client.channels()
            if not isinstance(rows,list):raise ValueError('Unrecognized channel response; inspect provider receipt')
            self.lib.atomic(self.app.root/'delivery/channels.json',{'data':rows,'at':self.lib.now()})
            self.data['channels']=[{k:r.get(k) for k in ('id','name','identifier','profile','disabled')} for r in rows];self.save();return {'channels':self.data['channels']}
        if action=='delivery_bind':
            self.check_revision(d);a=self.account(d['account_id']);c=next((c for c in self.data['channels'] if c['id']==d['channel_id'] and not c.get('disabled')),None)
            if not c:raise ValueError('Refresh channels and choose an enabled destination')
            if a['platform']!=c['identifier']:raise ValueError('Account platform must match the connected channel identifier')
            settings=self.execution.Postiz(self.lib).settings(c['id']);self.lib.atomic(self.app.root/'delivery'/('settings-'+self.lib.digest(c['id'])+'.json'),settings)
            binding={'account_id':a['id'],'channel_id':c['id'],'platform':c['identifier'],'profile':c.get('profile'),'settings_schema':settings,'at':self.lib.now()}
            self.data['bindings']=[b for b in self.data['bindings'] if b['account_id']!=a['id']]+[binding];self.save();return binding
        if action=='delivery_prepare':return self.prepare_delivery(d)
        if action in ('delivery_approve','delivery_submit','delivery_reconcile'):
            r=next((r for r in self.data['deliveries'] if r['id']==d.get('delivery_id')),None)
            if not r:raise ValueError('Prepare a delivery first')
            if action=='delivery_approve':
                self.delivery_fingerprint(r,check=True)
                if r['status']!='draft':raise ValueError('Already submitted; reconcile the existing delivery')
                r['approval']={'hash':r['fingerprint'],'at':self.lib.now()};self.save();return {'ok':True}
            if action=='delivery_submit':
                self.delivery_fingerprint(r,check=True)
                if r['status']!='draft' or (r.get('approval') or {}).get('hash')!=r['fingerprint']:raise ValueError('Approve exact copy, media, destination and slot before submitting')
            job=self.app.new_job(action,{'delivery_id':r['id']})
            threading.Thread(target=self.run_delivery,args=(job,action=='delivery_reconcile'),daemon=True).start();return job
        raise ValueError('Unknown workflow action')

    def calendar_save(self,d):
        self.check_revision(d)
        tz=ZoneInfo(growth.text(d.get('timezone'),'timezone',limit=100));when=instant(d['publish_at'])
        if d.get('account_id'):self.account(d['account_id'])
        if d.get('draft_id'):self.draft(d['draft_id'])
        if d.get('project_id'):self.project(d['project_id'])
        tasks=[]
        for t in d.get('tasks',[]):
            if t.get('kind') not in TASKS:raise ValueError('Unsupported scheduled action')
            payload=t.get('payload',{})
            if not isinstance(payload,dict):raise ValueError('Task payload required')
            tasks.append({'id':uuid.uuid4().hex,'kind':t['kind'],'due_at':instant(t['due_at']).isoformat(),'payload':copy.deepcopy(payload),'status':'pending','job_id':None})
        if len(tasks)>20:raise ValueError('At most 20 tasks per calendar item')
        count=d.get('occurrences',1);days=d.get('interval_days',1)
        if type(count)!=int or not 1<=count<=90 or type(days)!=int or not 1<=days<=365:raise ValueError('Use 1–90 occurrences and a positive day interval')
        if d.get('id') and count!=1:raise ValueError('Edit one occurrence at a time')
        rows=[];series=uuid.uuid4().hex
        for i in range(count):
            local=when.astimezone(tz)+timedelta(days=i*days)
            # Reject nonexistent wall times instead of silently moving a DST occurrence.
            if local.astimezone(timezone.utc).astimezone(tz).replace(tzinfo=None)!=local.replace(tzinfo=None):raise ValueError('Recurring slot falls in a DST gap; choose another local time')
            row={k:growth.text(d.get(k,''),k,k=='title',6000) for k in ('title','campaign_id','account_id','draft_id','project_id','notes')}
            row.update(id=d.get('id') or uuid.uuid4().hex,series_id=series,publish_at=local.isoformat(),timezone=str(tz),tasks=copy.deepcopy(tasks),cancelled=False)
            for t in row['tasks']:
                t['id']=uuid.uuid4().hex;due=instant(t['due_at']).astimezone(tz)+timedelta(days=i*days)
                if due.astimezone(timezone.utc).astimezone(tz).replace(tzinfo=None)!=due.replace(tzinfo=None):raise ValueError('Recurring task falls in a DST gap')
                t['due_at']=due.isoformat()
            rows.append(row)
        old=self.entry(d['id']) if d.get('id') else None
        if old and any(t['status'] not in ('pending','blocked','missed') for t in old['tasks']):raise ValueError('Executed occurrences are immutable; create a new item')
        result=[r for r in self.data['calendar'] if not old or r['id']!=old['id']]+rows
        if len(result)>1000:raise ValueError('Calendar limit reached')
        self.data['calendar']=result;self.save();return {'ids':[r['id'] for r in rows]}

    def agent(self,kind,d):
        p=self.project(d['project_id'])
        payload={'brief':copy.deepcopy(self.app.state['brief']),'project':copy.deepcopy(p),'reference_library':copy.deepcopy(self.data['references']),'subject_library':copy.deepcopy(self.data['subjects']),'instructions':d.get('instructions','')}
        if not d.get('handoff') and (not self.app.agent or not self.app.codex):raise ValueError('Enable the agent worker or use chat handoff')
        job=self.app.new_job(kind,payload)
        if d.get('handoff'):
            folder=self.app.root/'jobs'/job['id'];folder.mkdir(parents=True,exist_ok=True);self.lib.atomic(folder/'input.json',payload);(folder/'prompt.txt').write_text(self.app.prompt(job,folder));self.app.update_job(job,status='running',runner='codex-chat',summary='Assigned to current agent chat');return dict(job,directory=str(folder))
        threading.Thread(target=self.app.run_agent,args=(job,),daemon=True).start();return job

    def agent_result(self,job,result,commit=False):
        if job['kind'] not in AGENT_KINDS:return
        p=self.project(job['payload']['project']['id'])
        if p['revision']!=job['payload']['project']['revision'] or self.lib.digest(job['payload']['brief'])!=self.lib.digest(self.app.state['brief']):raise ValueError('Creative context changed during planning')
        key='direction' if job['kind']=='creative_plan' else 'generation_plan'
        if result.get('status')=='complete' and key not in result:raise ValueError('Complete planning requires '+key)
        if key not in result:return
        value=creative(result[key]) if key=='direction' else self.execution.validate_generation(result[key])
        if key=='generation_plan':self.validate_shots(p,value)
        if commit:
            p['direction' if key=='direction' else 'generation']=value;p['generation_approval']=None
            if key=='direction':p['revision']+=1
            self.save()

    def validate_shots(self,p,plan):
        if any(c.get('provider','treg')!=p.get('generation_provider','treg') for c in plan['calls']):raise ValueError('Generation plan must use the selected project provider; edit the brief before switching routes')
        ids={s['id'] for s in (p.get('direction') or {}).get('shots',[])}
        if any(c['shot_id'] not in ids for c in plan['calls']):raise ValueError('Every generation must refer to a saved shot')
        self.library.manifest(p,plan)
    def generation_hash(self,p):return self.lib.digest([p['id'],p['revision'],p['direction'],p['generation'],self.library.manifest(p,p['generation'],True)])

    def run_generation(self,job,poll=False):
        self.app.update_job(job,status='running',summary='Reconciling provider tasks' if poll else 'Executing approved generation takes')
        try:
            p=self.project(job['payload']['project_id']);root=self.app.root/'jobs'/job['id'];root.mkdir(parents=True,exist_ok=True)
            if not poll:
                for c in job['payload']['plan']['calls']:
                    take={'id':uuid.uuid4().hex,'label':c['id'],'shot_id':c['shot_id'],'project_revision':job['payload']['project_revision'],'root':str(root/c['id']),'state':'submitting','assets':[],'provider':c.get('provider','treg')}
                    # Take directories use generated IDs; external shot labels never become paths.
                    take['root']=str(root/take['id'])
                    with self.app.lock:p['takes'].append(take);self.save()
                    evidence=[r for r in job['payload'].get('references',[]) if r['call_id']==c['id']]
                    with self.app.lock:take['reference_evidence']=copy.deepcopy(evidence);self.save()
                    try:
                        with self.app.lock:urls=self.library.urls(evidence) if c.get('provider','treg')=='treg' else self.library.files(evidence)
                        result=self.execution.submit_take(c,take['root'],self.lib,urls)
                    except Exception:
                        with self.app.lock:
                            result_path=Path(take['root'])/'result.json'
                            take.update(json.loads(result_path.read_text()) if result_path.exists() else {'state':'unknown'});self.save()
                        raise
                    with self.app.lock:take.update(result);self.save()
            if poll:
                for take in p['takes']:
                    if take.get('provider') in ('dreamina','stimulir') and take['state'] in ('unknown','awaiting_confirmation'):
                        result=self.execution.poll_take(take,take['root'],self.lib)
                        with self.app.lock:take.update(result);self.save()
            deadline=time.monotonic()+900
            while any(t['state']=='pending' for t in p['takes']) and time.monotonic()<deadline:
                for take in p['takes']:
                    if take['state']=='pending':
                        result=self.execution.poll_take(take,take['root'],self.lib)
                        with self.app.lock:take.update(result);self.save()
                if any(t['state']=='pending' for t in p['takes']):time.sleep(15)
            for take in p['takes']:
                if take['state']=='pending':
                    result=self.execution.poll_take(take,take['root'],self.lib)
                    with self.app.lock:take.update(result);self.save()
                if take['state']=='complete' and not take.get('assets'):
                    assets=[]
                    for local in take.get('local_assets',[]):
                        a=copy.deepcopy(local);path=Path(a['path']).resolve()
                        if not path.is_relative_to(Path(take['root']).resolve()) or not path.is_relative_to(self.app.root.resolve()) or visual_package.digest(path)!=a['sha256']:raise ValueError('Generated local asset changed or escaped take directory')
                        a.update(path=str(path.relative_to(self.app.root)),url='/artifacts/'+str(path.relative_to(self.app.root)),label=take['label']);assets.append(a)
                    for i,url in enumerate(take.get('urls',[])):
                        a=self.execution.download_media(url,Path(take['root'])/('media-'+str(i)));path=Path(a['path']);a.update(path=str(path.relative_to(self.app.root)),url='/artifacts/'+str(path.relative_to(self.app.root)),label=take['label']);assets.append(a)
                    with self.app.lock:take['assets']=assets;self.save()
            current=[t for t in p['takes'] if t['project_revision']==job['payload']['project_revision']]
            expected={c['id'] for c in p['generation']['calls']}
            complete=expected.issubset({t['label'] for t in current if t['state']=='complete' and t.get('assets')}) and all(t['state']=='complete' and t.get('assets') for t in current)
            self.app.update_job(job,status='complete' if complete else 'partial',summary='Takes downloaded for review' if complete else 'Some tasks are pending or need attention. Reconcile takes to resume without resubmitting.')
        except Exception as exc:self.app.update_job(job,status='blocked',summary=str(exc))

    def prepare_delivery(self,d):
        self.check_revision(d);e=self.entry(d['entry_id']);draft=self.draft(e['draft_id']);account=self.account(e['account_id'])
        binding=next((b for b in self.data['bindings'] if b['account_id']==account['id']),None)
        if not binding:raise ValueError('Connect and bind a publishing channel for this account')
        if draft['platform']!=account['platform'] or draft.get('account_id') not in (None,'',account['id']):raise ValueError('Draft destination differs from calendar account; adapt it first')
        settings=d.get('settings',{})
        if not isinstance(settings,dict) or settings.get('__type')!=binding['platform']:raise ValueError('Use the inspected channel settings and __type')
        self.execution.reject_credentials(settings)
        r={'id':uuid.uuid4().hex,'entry_id':e['id'],'draft_id':draft['id'],'account_id':account['id'],'binding':copy.deepcopy(binding),'publish_at':e['publish_at'],'settings':settings,'status':'draft','approval':None,'remote_id':None,'live_url':None}
        r['fingerprint']=self.delivery_fingerprint(r)
        if any(x['fingerprint']==r['fingerprint'] for x in self.data['deliveries']):raise ValueError('This exact delivery already exists; use its controls')
        self.data['deliveries'].append(r);self.save();return r

    def delivery_fingerprint(self,r,check=False):
        d=self.draft(r['draft_id']);e=self.entry(r['entry_id']);account=self.account(r['account_id']);voice=self.app.state['growth']['voice']
        if d['status']!='approved' or not voice['approved'] or d['voice_revision']!=voice['revision']:raise ValueError('Review and approve the current caption and voice first')
        if d.get('visual_package'):visual_package.check(d,self.app.root)
        if e['cancelled'] or e['draft_id']!=d['id'] or e['account_id']!=account['id'] or e['publish_at']!=r['publish_at']:raise ValueError('Calendar destination or slot changed')
        binding=next((b for b in self.data['bindings'] if b['account_id']==account['id']),None)
        if binding!=r['binding']:raise ValueError('Publishing connection changed; prepare a new delivery')
        if instant(r['publish_at'])<=datetime.now(timezone.utc):raise ValueError('Choose a future publication time')
        fingerprint=self.lib.digest([self.app.brand_id,account,d['id'],d['revision'],d['text'],voice['revision'],d.get('visual_package'),r['binding'],r['publish_at'],r['settings']])
        if check and fingerprint!=r['fingerprint']:raise ValueError('Content changed; prepare and approve a new delivery')
        return fingerprint

    def run_delivery(self,job,reconcile=False):
        r=next(r for r in self.data['deliveries'] if r['id']==job['payload']['delivery_id']);root=self.app.root/'delivery'/r['id'];root.mkdir(parents=True,exist_ok=True);client=self.execution.Postiz(self.lib)
        self.app.update_job(job,status='running',summary='Checking provider queue' if reconcile else 'Submitting approved content to the hosted schedule')
        try:
            d=self.draft(r['draft_id']);date=instant(r['publish_at']);start=(date-timedelta(days=1)).isoformat();end=(date+timedelta(days=1)).isoformat()
            if not reconcile:
                with self.app.lock:self.delivery_fingerprint(r,check=True);r['status']='submitting';r['caption']=d['text'];self.save()
                channels=client.channels();channel=next((x for x in channels if x['id']==r['binding']['channel_id']),None)
                if not channel or channel.get('disabled') or channel['identifier']!=r['binding']['platform'] or channel.get('profile')!=r['binding'].get('profile'):raise ValueError('Connected channel changed or is disabled')
                queue,headers=client.queue(start,end);self.execution.receipt(self.lib,root/'preflight.json',queue,headers)
                possible=client.match(queue,None,channel['id'],r['caption'])
                if possible:raise ValueError('Matching content already in remote queue; reconcile before submitting')
                media=[]
                for a in d.get('visual_package',{}).get('assets',[]):
                    if Path(a['path']).suffix=='.zip':continue
                    path=self.app.root/a['path']
                    if path.stat().st_size>30_000_000:raise ValueError('Media exceeds Treg hosting limit; provide a connected upload route')
                    command=shutil.which('treg')
                    if not command:raise ValueError('Treg CLI required to host approved local media')
                    hosted=subprocess.run([command,'--json','host',str(path)],capture_output=True,text=True,timeout=90)
                    if hosted.returncode:raise ValueError('Media hosting failed; inspect connection locally')
                    url=json.loads(hosted.stdout)['url']
                    uploaded,h=client.call('media.upload',body={'url':url,'adjust':False});self.execution.receipt(self.lib,root/('upload-'+a['sha256']+'.json'),uploaded,h)
                    if not uploaded.get('id') or not uploaded.get('path'):raise ValueError('Unrecognized media upload response')
                    media.append({'id':uploaded['id'],'path':uploaded['path'],'alt':a.get('alt','')})
                body={'type':'schedule','date':date.astimezone(timezone.utc).isoformat(),'shortLink':False,'tags':[],'posts':[{'integration':{'id':channel['id']},'value':[{'content':r['caption'],'image':media}],'settings':r['settings']}]}
                with self.app.lock:
                    self.delivery_fingerprint(r,check=True)
                    response=client.submit(body,root)
                    if isinstance(response,list) and len(response)==1 and response[0].get('integration')==channel['id']:r['remote_id']=response[0].get('postId')
                    r['status']='submitted';self.save()
            queue,headers=client.queue(start,end);self.execution.receipt(self.lib,root/'queue-receipt.json',queue,headers)
            matches=client.match(queue,r.get('remote_id'),r['binding']['channel_id'],r.get('caption',d['text']))
            matches=[x for x in matches if x.get('publishDate') and abs((instant(x['publishDate'])-date).total_seconds())<60]
            with self.app.lock:
                if len(matches)!=1:r['status']='unknown';r['error']='No unique matching remote post; inspect the queue before retrying'
                else:
                    found=matches[0];r['remote_id']=found['id'];r['live_url']=found.get('releaseURL');r['status']={'QUEUE':'scheduled','PUBLISHED':'published','ERROR':'failed','DRAFT':'remote_draft'}.get(found.get('state'),'unknown');r['error']=found.get('error')
                    if r['status']=='published' and not r['live_url']:r['status']='unknown'
                r['verified_at']=self.lib.now();self.save()
            self.app.update_job(job,status='complete' if r['status'] in ('scheduled','published') else 'partial',summary='Delivery '+r['status']+'; remote queue receipt saved')
        except Exception as exc:
            with self.app.lock:r.update(status='unknown',error=str(exc));self.save()
            self.app.update_job(job,status='blocked',summary=str(exc))

    def tick(self,at=None):
        now=instant(at or self.lib.now());scheduler=self.data['scheduler'];scheduler['heartbeat']=now.isoformat()
        if not scheduler['enabled']:self.app.save();return {'started':0,'paused':True}
        for entry in self.data['calendar']:
            for task in entry['tasks']:
                if task['status']=='running':
                    j=next((j for j in self.app.state['jobs'] if j['id']==task.get('job_id')),None)
                    if j and j['status'] not in ('queued','running'):task.update(status=j['status'],error=j.get('summary'));self.save()
        if any(j['status'] in ('running','queued') for j in self.app.state['jobs']):self.app.save();return {'started':0,'busy':True}
        for e in sorted(self.data['calendar'],key=lambda e:instant(e['publish_at'])):
            if e['cancelled']:continue
            for t in sorted(e['tasks'],key=lambda t:instant(t['due_at'])):
                if t['status']!='pending' or instant(t['due_at'])>now:continue
                if (now-instant(t['due_at'])).total_seconds()>86400:t.update(status='missed',error='More than 24 hours overdue; review before re-arming');self.save();continue
                t.update(status='running',started_at=now.isoformat());self.save()
                try:
                    body=dict(t['payload']);body.setdefault('project_id',e['project_id']);body.setdefault('account_id',e['account_id']);body.setdefault('campaign_id',e['campaign_id'])
                    if t['kind'] in ACTIONS:job=self.dispatch(t['kind'],body)
                    else:job=self.app.dispatch(t['kind'],body)
                    t['job_id']=job['id'];scheduler['last_error']=None
                except Exception as exc:t.update(status='blocked',error=str(exc));scheduler['last_error']=str(exc)
                self.save();return {'started':int(t['status']=='running'),'task_id':t['id']}
        self.app.save();return {'started':0}
