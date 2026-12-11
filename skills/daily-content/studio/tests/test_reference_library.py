import base64,copy,struct,zlib
import unittest
import test_workflow as fixture
generation=fixture.generation

def png():
 def chunk(t,b):return struct.pack('!I',len(b))+t+b+struct.pack('!I',zlib.crc32(t+b))
 return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!2I5B',64,64,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\x00'+b'\x80\x90\xa0'*64)*64))+chunk(b'IEND',b'')
class ReferenceTests(unittest.TestCase):
 setUp=fixture.WorkflowTests.setUp
 send=fixture.WorkflowTests.send
 project=fixture.WorkflowTests.project
 def ref(self):return self.send('reference_upload',name='Fixture image',rights='Synthetic test fixture',role='character sheet',view='front',base64=base64.b64encode(png()).decode())
 def subject(self,r):return self.send('subject_save',revision=self.w.data['revision'],name='Fixture adult',type='fictional character',identity='Dark hair, yellow coat',rights='Original fixture',reference_ids=[r['id']])
 def plan(self,p,r):
  plan=generation();c=plan['calls'][0];c['catalog']['endpoint']['input']={'body':{'input':{'type':'object','properties':{'image_urls':{'type':'array','items':{'type':'string'}}}}}}
  c['body']={'input':{'image_urls':['studio-ref:'+r['id']]}};c['reference_bindings']=[{'reference_id':r['id'],'body_path':'input.image_urls','index':0}];return plan
 def test_upload_and_review_hash(self):
  r=self.ref();self.assertEqual(r['width'],64)
  with self.assertRaises(ValueError):self.w.library.check(r)
  self.send('reference_review',reference_id=r['id'],approved=True,notes='Actual fixture checked');self.w.library.check(r)
  (self.app.root/r['path']).write_bytes(b'changed')
  with self.assertRaises(ValueError):self.w.library.check(r)
 def test_html_not_accepted_as_image(self):
  with self.assertRaises(ValueError):self.send('reference_upload',name='bad',rights='test',base64=base64.b64encode(b'<script>x</script>').decode())
 def test_character_cannot_silently_generate_text_only(self):
  r=self.ref();subject=self.subject(r);p=self.project();self.send('shot_references',revision=self.w.data['revision'],project_id=p,shots=[{'id':'s1','subject_ids':[subject['id']]}])
  with self.assertRaisesRegex(ValueError,'native image input'):self.send('generation_save',revision=self.w.data['revision'],project_id=p,plan=generation())
 def test_generation_approval_requires_reviewed_images(self):
  r=self.ref();p=self.project();self.send('generation_save',revision=self.w.data['revision'],project_id=p,plan=self.plan(p,r))
  with self.assertRaises(ValueError):self.send('generation_approve',project_id=p)
  self.send('reference_review',reference_id=r['id'],approved=True,notes='Checked image');self.send('generation_approve',project_id=p)
  before=self.w.generation_hash(self.w.project(p));self.send('reference_review',reference_id=r['id'],approved=True,notes='Changed review');self.assertNotEqual(before,self.w.generation_hash(self.w.project(p)))
 def test_subject_update_invalidates_project(self):
  r=self.ref();sub=self.subject(r);p=self.project();self.send('shot_references',revision=self.w.data['revision'],project_id=p,shots=[{'id':'s1','subject_ids':[sub['id']]}]);before=self.w.project(p)['revision']
  self.send('subject_save',revision=self.w.data['revision'],id=sub['id'],identity='Changed wardrobe');self.assertGreater(self.w.project(p)['revision'],before)
 def test_continuity_review_required_and_reject_unselects(self):
  p=self.project();project=self.w.project(p);project['direction']['shots'][0]['reference_ids']=['r'];t={'id':'t','shot_id':'s1','state':'complete','project_revision':project['revision'],'assets':[],'reference_evidence':[],'selection':{'in':0,'out':1}};project['takes'].append(t)
  with self.assertRaises(ValueError):self.w.library.reviewed_take(project,t)
  self.send('take_review',project_id=p,take_id='t',verdict='pass',notes='Identity checked');self.w.library.reviewed_take(project,t)
  self.send('take_review',project_id=p,take_id='t',verdict='reject',notes='Wardrobe drift');self.assertNotIn('selection',t)
 def test_unknown_cross_brand_reference_rejected(self):
  p=self.project()
  with self.assertRaises(ValueError):self.send('shot_references',revision=self.w.data['revision'],project_id=p,shots=[{'id':'s1','reference_ids':['other-brand']}])

 def test_reviewed_derived_shot_frame_carries_subject_lineage(self):
  original=self.ref();frame=self.ref();subject=self.subject(original);p=self.project()
  self.send('shot_references',revision=self.w.data['revision'],project_id=p,shots=[{'id':'s1','subject_ids':[subject['id']]}])
  for r in (original,frame):self.send('reference_review',reference_id=r['id'],approved=True,notes='Inspected fixture')
  frame['source']={'kind':'generated','reference_evidence':[{'reference_id':original['id'],'sha256':original['sha256']}]}
  plan=self.plan(p,frame);manifest=self.w.library.manifest(self.w.project(p),plan,True)
  self.assertEqual(manifest[0]['subject_sources'][0]['reference_id'],original['id'])
  frame['source']['reference_evidence'][0]['sha256']='wrong'
  with self.assertRaisesRegex(ValueError,'native image input'):self.w.library.manifest(self.w.project(p),plan,True)
 def test_derived_frame_cannot_bypass_revoked_source_review(self):
  original=self.ref();frame=self.ref();subject=self.subject(original);p=self.project()
  self.send('shot_references',revision=self.w.data['revision'],project_id=p,shots=[{'id':'s1','subject_ids':[subject['id']]}])
  self.send('reference_review',reference_id=frame['id'],approved=True,notes='Inspected fixture')
  frame['source']={'kind':'generated','reference_evidence':[{'reference_id':original['id'],'sha256':original['sha256']}]}
  with self.assertRaisesRegex(ValueError,'approve every reference'):self.w.library.manifest(self.w.project(p),self.plan(p,frame),True)

import test_studio as http_fixture
import json
from pathlib import Path
class ReferenceHTTPTests(unittest.TestCase):
 setUp=http_fixture.HTTPTests.setUp
 close=http_fixture.HTTPTests.close
 request=http_fixture.HTTPTests.request
 def test_upload_preview_and_no_arbitrary_file_access(self):
  headers={'X-Studio-Token':self.app.token,'Content-Type':'application/json'}
  with self.request('/api/reference_upload',{'name':'Test reference','rights':'Synthetic','base64':base64.b64encode(png()).decode()},headers) as response:r=json.load(response)
  with self.request(r['url']) as response:self.assertEqual(response.read(),png())
  with self.request('/references.js') as response:self.assertIn(b'renderReferenceLibrary',response.read())
 def test_generated_take_preview_is_served(self):
  path=Path(self.tmp.name)/'jobs/test/take/frame.png';path.parent.mkdir(parents=True);path.write_bytes(png())
  self.app.workflow.data['projects'].append({'id':'test','takes':[{'assets':[{'path':'jobs/test/take/frame.png'}]}]})
  with self.request('/artifacts/jobs/test/take/frame.png') as response:self.assertEqual(response.read(),png())

class NativeReferenceTests(ReferenceTests):
 def test_native_files_preserve_review_without_hosting(self):
  from unittest.mock import patch
  r=self.ref();self.send('reference_review',reference_id=r['id'],approved=True,notes='Inspected fixture');p=self.project()
  call={'id':'native','shot_id':'s1','provider':'dreamina','media_type':'image','canvas_id':'11111111-1111-4111-8111-111111111111','max_credits':20,'body':{'model':'fixture','mode':'i2i','prompt':'Preserve identity','references':['studio-ref:'+r['id']]},'reference_bindings':[{'reference_id':r['id'],'body_path':'references','index':0}]}
  manifest=self.w.library.manifest(self.w.project(p),{'calls':[call]},True)
  with patch.object(self.w.execution.references,'host_image') as hosting:
   files=self.w.library.files(manifest);hosting.assert_not_called();self.assertEqual(files[r['id']].read_bytes(),png())
  self.send('reference_review',reference_id=r['id'],approved=False,notes='Revoked')
  with self.assertRaises(ValueError):self.w.library.files(manifest)
 def test_provider_change_invalidates_generation_approval(self):
  p=self.project();self.w.project(p)['generation_approval']={'hash':'old'};revision=self.w.project(p)['revision']
  self.send('creative_save',revision=self.w.data['revision'],id=p,generation_provider='dreamina')
  self.assertGreater(self.w.project(p)['revision'],revision);self.assertIsNone(self.w.project(p)['generation_approval'])
