import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from datetime import datetime,timedelta,timezone
from test_studio import Studio,RESEARCH
import workflow

def direction():return {'concept':'Show the mechanism','energy_arc':'Question, proof, resolution','shots':[{'id':'s1','start':0,'end':5,'description':'One continuous demonstration'}]}

def generation():return {'budget_micro_usd':0,'calls':[{'id':'take1','shot_id':'s1','endpoint':'fixture.video-gen.create','catalog':{'endpoint':{'id':'fixture.video-gen.create','method':'POST','capability':'video-gen.test.generate','cost':{'type':'free'},'input':{},'async':{'id_from':'id'}}},'body':{},'max_cost_micro_usd':0}]}
class WorkflowTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.app=Studio(self.tmp.name,RESEARCH);self.w=self.app.workflow
 def send(self,action,**d):return self.app.dispatch(action,d)
 def project(self):
  return self.send('creative_save',revision=self.w.data['revision'],title='Fixture project',objective='Test original idea',direction=direction())['id']
 def calendar(self,**kw):
  d=dict(revision=self.w.data['revision'],title='Fixture content',publish_at='2030-12-10T10:00:00Z',timezone='Europe/London',tasks=[]);d.update(kw);return self.send('calendar_save',**d)['ids'][0]
 def test_calendar_persistence_and_dst_wall_time(self):
  self.calendar(publish_at='2030-03-30T10:00:00Z',occurrences=3)
  rows=self.w.data['calendar'];self.assertEqual(rows[0]['publish_at'],'2030-03-30T10:00:00+00:00');self.assertEqual(rows[1]['publish_at'],'2030-03-31T10:00:00+01:00')
  reopened=Studio(self.tmp.name,RESEARCH);self.assertEqual(reopened.state['workflow']['calendar'],rows)
 def test_dst_gap_rejected_atomically(self):
  with self.assertRaisesRegex(ValueError,'DST'):self.calendar(publish_at='2030-03-30T01:30:00Z',occurrences=2)
  self.assertEqual(self.w.data['calendar'],[])
 def test_stale_revision_does_not_overwrite(self):
  self.project()
  with self.assertRaises(ValueError):self.send('creative_save',revision=0,title='Other',objective='No')
  self.assertEqual(len(self.w.data['projects']),1)
 def test_direction_validation(self):
  d=direction();d['shots'].append(dict(d['shots'][0]))
  with self.assertRaises(ValueError):workflow.creative(d)
 def test_scheduler_paused_due_and_once(self):
  ident=self.calendar(tasks=[{'kind':'growth_draft','due_at':'2030-12-10T09:00:00Z','payload':{}}])
  with patch.object(self.app,'dispatch',return_value={'id':'job1'}) as dispatch:
   self.w.tick('2030-12-10T09:30:00Z');dispatch.assert_not_called()
   self.w.data['scheduler']['enabled']=True
   self.w.tick('2030-12-10T09:30:00Z');self.w.tick('2030-12-10T09:30:01Z');self.assertEqual(dispatch.call_count,1)
   self.assertEqual(self.w.entry(ident)['tasks'][0]['job_id'],'job1')
 def test_scheduler_missed_and_busy(self):
  ident=self.calendar(tasks=[{'kind':'growth_draft','due_at':'2030-12-08T09:00:00Z','payload':{}}]);self.w.data['scheduler']['enabled']=True
  self.w.tick('2030-12-10T10:00:00Z');self.assertEqual(self.w.entry(ident)['tasks'][0]['status'],'missed')
 def test_restart_does_not_replay_running_tasks(self):
  ident=self.calendar(tasks=[{'kind':'growth_draft','due_at':'2030-12-10T09:00:00Z','payload':{}}]);self.w.entry(ident)['tasks'][0]['status']='running';self.app.save()
  other=Studio(self.tmp.name,RESEARCH);self.assertEqual(other.workflow.entry(ident)['tasks'][0]['status'],'interrupted')
 def test_generation_exact_approval_invalidated_by_direction(self):
  p=self.project();self.send('generation_save',revision=self.w.data['revision'],project_id=p,plan=generation());self.send('generation_approve',project_id=p)
  self.send('creative_save',revision=self.w.data['revision'],id=p,title='Changed',objective='Changed')
  with self.assertRaises(ValueError):self.send('generation_run',project_id=p)
 def test_generation_approval_is_consumed(self):
  p=self.project();self.send('generation_save',revision=self.w.data['revision'],project_id=p,plan=generation());self.send('generation_approve',project_id=p)
  with patch('threading.Thread'):
   self.send('generation_run',project_id=p)
   with self.assertRaises(ValueError):self.send('generation_run',project_id=p)
 def test_planning_agent_cannot_approve_or_commit_stale_project(self):
  p=self.project();job=self.send('creative_plan',project_id=p,handoff=True)
  self.send('creative_save',revision=self.w.data['revision'],id=p,title='Changed',objective='Changed')
  with self.assertRaises(ValueError):self.send('complete',id=job['id'],result={'status':'complete','direction':direction()})
  self.assertIsNone(self.w.project(p)['generation_approval'])
 def setup_delivery(self):
  voice=self.app.state['growth']['voice'];voice.update(approved=True,revision=1)
  self.app.state['accounts']=[{'id':'a','platform':'x','handle':'fixture','url':'https://x.com/fixture'}]
  self.app.state['growth']['drafts']=[{'id':'d','platform':'x','text':'Synthetic test caption','revision':1,'voice_revision':1,'status':'approved'}]
  self.w.data['bindings']=[{'account_id':'a','channel_id':'channel','platform':'x','profile':'fixture','settings_schema':{}}]
  e=self.calendar(account_id='a',draft_id='d');r=self.send('delivery_prepare',revision=self.w.data['revision'],entry_id=e,settings={'__type':'x'});self.send('delivery_approve',delivery_id=r['id']);return r
 def test_delivery_blocks_changed_copy_or_voice(self):
  r=self.setup_delivery();self.app.state['growth']['drafts'][0]['text']='Changed'
  with self.assertRaisesRegex(ValueError,'changed'):self.send('delivery_submit',delivery_id=r['id'])
 def test_delivery_blocks_unapproved_draft(self):
  r=self.setup_delivery();self.app.state['growth']['drafts'][0]['status']='draft'
  with self.assertRaises(ValueError):self.send('delivery_submit',delivery_id=r['id'])
 def test_delivery_reconcile_not_submit_and_scoped(self):
  r=self.setup_delivery();r['status']='unknown';r['caption']='Synthetic test caption';r['remote_id']='p'
  j=self.app.new_job('delivery_reconcile',{'delivery_id':r['id']})
  with patch.object(self.w.execution.Postiz,'queue',return_value=({'posts':[{'id':'p','integration':{'id':'channel'},'publishDate':r['publish_at'],'state':'QUEUE'}]},{})),patch.object(self.w.execution.Postiz,'submit') as submit:
   self.w.run_delivery(j,True);submit.assert_not_called();self.assertEqual(r['status'],'scheduled')
 def test_cross_brand_state_isolation(self):
  self.project()
  with tempfile.TemporaryDirectory() as other:
   b=Studio(other,RESEARCH);self.assertEqual(b.state['workflow']['projects'],[])
 def test_delivery_restart_unknown(self):
  r=self.setup_delivery();r['status']='submitting';self.app.save();other=Studio(self.tmp.name,RESEARCH);self.assertEqual(other.state['workflow']['deliveries'][0]['status'],'unknown')
 def test_existing_growth_preserved_on_migration(self):
  before=copy.deepcopy(self.app.state['growth']);self.project();self.calendar();self.assertEqual(before,self.app.state['growth'])
 def test_link_completed_work_preserves_task_history(self):
  p=self.project();e=self.calendar(tasks=[{'kind':'creative_plan','due_at':'2030-12-09T09:00:00Z','payload':{}}]);task=self.w.entry(e)['tasks'][0];task.update(status='complete',job_id='finished')
  self.send('calendar_link',revision=self.w.data['revision'],id=e,project_id=p)
  self.assertEqual(self.w.entry(e)['tasks'][0],task);self.assertEqual(self.w.entry(e)['project_id'],p)
 def test_task_dst_gap_rejected(self):
  with self.assertRaisesRegex(ValueError,'DST'):self.calendar(publish_at='2030-03-30T10:00:00Z',occurrences=2,tasks=[{'kind':'creative_plan','due_at':'2030-03-30T01:30:00Z'}])
  self.assertEqual(self.w.data['calendar'],[])
 def test_delivery_submission_and_reconciliation(self):
  r=self.setup_delivery();j=self.app.new_job('delivery_submit',{'delivery_id':r['id']})
  queued={'posts':[{'id':'remote1','integration':{'id':'channel'},'content':'Synthetic test caption','publishDate':r['publish_at'],'state':'QUEUE'}]}
  with patch.object(self.w.execution.Postiz,'channels',return_value=[{'id':'channel','identifier':'x','profile':'fixture'}]),patch.object(self.w.execution.Postiz,'queue',side_effect=[({'posts':[]},{}),(queued,{})]),patch.object(self.w.execution.Postiz,'submit',return_value=[{'postId':'remote1','integration':'channel'}]) as submit:
   self.w.run_delivery(j);self.assertEqual(r['status'],'scheduled');self.assertEqual(submit.call_count,1)
   body=submit.call_args.args[0];self.assertEqual(body['type'],'schedule');self.assertEqual(body['posts'][0]['value'][0]['content'],'Synthetic test caption')
  with self.assertRaises(ValueError):self.send('delivery_submit',delivery_id=r['id'])
 def test_remote_duplicate_blocks_submission(self):
  r=self.setup_delivery();j=self.app.new_job('delivery_submit',{'delivery_id':r['id']})
  queued={'posts':[{'id':'existing','integration':{'id':'channel'},'content':'Synthetic test caption','publishDate':r['publish_at'],'state':'QUEUE'}]}
  with patch.object(self.w.execution.Postiz,'channels',return_value=[{'id':'channel','identifier':'x','profile':'fixture'}]),patch.object(self.w.execution.Postiz,'queue',return_value=(queued,{})),patch.object(self.w.execution.Postiz,'submit') as submit:
   self.w.run_delivery(j);submit.assert_not_called();self.assertEqual(r['status'],'unknown')

 def test_caption_link_keeps_existing_takes_valid(self):
  p=self.project();rev=self.w.project(p)['revision'];self.app.state['growth']['drafts']=[{'id':'d'}]
  self.send('creative_save',revision=self.w.data['revision'],id=p,draft_id='d')
  self.assertEqual(self.w.project(p)['revision'],rev)

 def test_assembly_manifest_keeps_large_direction_out_of_prompt(self):
  p=self.project();project=self.w.project(p);project['draft_id']='d';project['direction']['density_map']='x'*12000
  project['takes']=[{'id':'t','label':'one','shot_id':'s1','project_revision':project['revision'],'selection':{'in':0,'out':5},'assets':[],'data':{'huge':'y'*30000}}]
  with patch.object(self.app,'dispatch',return_value={'id':'assembly'}) as dispatch:
   self.w.dispatch('creative_assemble',{'project_id':p})
   data=dispatch.call_args.args[1];self.assertLess(len(data['instructions']),1500);self.assertEqual(data['route'],'hyperframes')
  manifest=json.loads(next((Path(self.tmp.name)/'creative'/p).glob('edit-*.json')).read_text())
  self.assertEqual(len(manifest['direction']['density_map']),12000);self.assertNotIn('data',manifest['selected_takes'][0])
