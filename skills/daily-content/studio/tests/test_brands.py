import copy,json,tempfile,unittest,threading
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from test_studio import Studio,RESEARCH,post,Handler,ThreadingHTTPServer
from workspace import Workspace
import growth
import hashlib


def brief():return dict(id='task',audience='Educators',task='Choose an accessible lesson format',save_reason='Reusable checklist',evidence_needed='Tested examples',format='Checklist',next_action='Try one lesson',hypothesis='More qualified enquiries',platform='linkedin',evidence=['fixture:research'])

def draft():return dict(kind='post',platform='linkedin',text='An evidence-grounded example.',hypothesis='Readers use it',evidence=['fixture:research'])

class BrandTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);root=Path(self.tmp.name)
        self.hub=Workspace(root/'workspace',lambda p:Studio(p,RESEARCH))
        self.addCleanup(lambda:[f.close() for f in self.hub.locks])
        self.a=self.hub.select();ident=self.hub.dispatch(self.a,'brand_create',{'name':'Second brand'})['id'];self.b=self.hub.select(ident)
    def test_legacy_registration_keeps_durable_data_and_approvals(self):
        root=Path(self.tmp.name)/'legacy';s=Studio(root,RESEARCH);s.dispatch('import',{'posts':[post()]});s.state['growth']['voice']['approved']=True;s.save();before=copy.deepcopy(s.state)
        hub=Workspace(Path(self.tmp.name)/'migration',lambda p:Studio(p,RESEARCH),['Legacy='+str(root)]);self.addCleanup(lambda:[f.close() for f in hub.locks])
        self.assertEqual(hub.select().state,before);self.assertEqual(hub.registry['brands'][0]['path'],str(root.resolve()))
    def test_brand_selection_and_reference_sharing_are_isolated(self):
        self.a.dispatch('import',{'posts':[post(fit='Only for A',saved=True)]});self.assertEqual(self.b.state['posts'],[])
        self.hub.dispatch(self.a,'share_references',{'target_brand_id':self.b.brand_id,'ids':[self.a.state['posts'][0]['id']]})
        self.assertFalse(self.b.state['posts'][0]['saved']);self.assertFalse(self.b.state['posts'][0].get('fit'));self.assertEqual(self.b.state['growth']['drafts'],[])
        self.b.dispatch('brief',{'brief':{'name':'Target'}});self.assertNotEqual(self.a.state['brief'],self.b.state['brief'])
        self.assertIs(self.hub.select(self.a.brand_id),self.a)
    def test_cross_brand_adaptation_uses_target_voice_and_never_approval(self):
        self.a.state['growth']=growth.apply_agent(self.a.state['growth'],'growth_draft',{'drafts':[draft()]},self.a.lib.now());source=self.a.state['growth']['drafts'][0];source['status']='approved';source['visual_package']={'manifest':'source-only','assets':[]}
        self.b.state['growth']['voice']['guidance']='Target voice'
        job=self.hub.dispatch(self.a,'adapt_brand',{'target_brand_id':self.b.brand_id,'draft_id':source['id'],'handoff':True,'platform':'linkedin','campaign_id':'launch'})
        self.assertEqual(job['payload']['growth']['voice']['guidance'],'Target voice');self.assertNotIn('status',job['payload']['adaptation'])
        self.b.dispatch('complete',{'id':job['id'],'result':{'status':'complete','drafts':[dict(draft(),status='approved')]}})
        result=self.b.state['growth']['drafts'][0];self.assertEqual(result['status'],'draft');self.assertEqual(result['publishing_brand_id'],self.b.brand_id);self.assertEqual(result['subject_brand_id'],self.a.brand_id);self.assertEqual(result['campaign_id'],'launch');self.assertEqual(result['adapted_from']['source_draft_id'],source['id'])
        self.assertEqual(source['status'],'approved');self.assertNotIn('visual_package',result)
    def test_stale_brand_context_rejects_worker_completion(self):
        job=self.b.dispatch('handoff',{'kind':'growth_content_job'})
        self.b.dispatch('brief',{'brief':{'name':'Changed'}})
        with self.assertRaises(ValueError):self.b.dispatch('complete',{'id':job['id'],'result':{'status':'complete','content_briefs':[brief()]}})
        self.assertEqual(self.b.state['growth']['content_briefs'],[])
    def test_brief_snapshot_and_platform_account_validation(self):
        self.b.dispatch('growth_content_brief',{'revision':0,'content_brief':brief()})
        self.b.dispatch('accounts',{'accounts':[{'id':'account','platform':'linkedin','handle':'Example','url':'https://www.linkedin.com/in/example'}]})
        with self.assertRaises(ValueError):self.b.dispatch('handoff',{'kind':'growth_draft','account_id':'account','platform':'x'})
        job=self.b.dispatch('handoff',{'kind':'growth_draft','account_id':'account','content_brief_id':'task'})
        self.b.dispatch('complete',{'id':job['id'],'result':{'status':'complete','drafts':[draft()]}})
        self.assertEqual(self.b.state['growth']['drafts'][0]['content_brief']['task'],brief()['task'])
        self.assertEqual(self.b.state['growth']['drafts'][0]['account_id'],'account')
    def test_http_brand_routing_and_artifact_urls(self):
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);server.app=self.a;server.workspace=self.hub
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(lambda:(server.shutdown(),server.server_close(),thread.join()))
        base=f'http://127.0.0.1:{server.server_port}'
        def req(path,brand,body=None):return urlopen(Request(base+path,headers={'X-Studio-Token':self.hub.token,'X-Studio-Brand':brand,'Content-Type':'application/json'},data=json.dumps(body).encode() if body is not None else None))
        with req('/api/brief',self.b.brand_id,{'brief':{'name':'Target only'}}):pass
        with req('/api/state',self.a.brand_id) as r:self.assertNotEqual(json.load(r)['brief'].get('name'),'Target only')
        with req('/api/state',self.b.brand_id) as r:self.assertEqual(json.load(r)['brief']['name'],'Target only')
        with self.assertRaises(HTTPError):req('/api/state','invalid')
        folder=self.b.root/'jobs/test';folder.mkdir(parents=True);(folder/'test.txt').write_text('target artifact')
        self.b.state['jobs'].append({'id':'test','status':'complete','artifacts':[{'path':'jobs/test/test.txt','url':'/artifacts/jobs/test/test.txt'}]})
        self.b.state['growth']['drafts']=[{'id':'paired','revision':1,'status':'draft','visual_package':{'draft_revision':1,'assets':[{'path':'jobs/test/test.txt','url':'/artifacts/jobs/test/test.txt','sha256':hashlib.sha256(b'target artifact').hexdigest()}]}}]
        public=self.hub.public(self.b)
        url=public['jobs'][0]['artifacts'][0]['url']
        self.assertEqual(public['growth']['drafts'][0]['visual_package']['assets'][0]['url'],url)
        with urlopen(base+url) as r:self.assertEqual(r.read(),b'target artifact')
        with self.assertRaises(HTTPError):urlopen(base+'/artifacts/jobs/test/test.txt')
    def test_duplicate_name_and_unknown_target_rejected(self):
        with self.assertRaises(ValueError):self.hub.dispatch(self.a,'brand_create',{'name':'Second brand'})
        with self.assertRaises(ValueError):self.hub.select('../elsewhere')
        self.assertEqual(len(self.hub.apps),2)

class PracticalContractTests(unittest.TestCase):
    def test_profile_validation_preserves_unknowns_and_recommendations(self):
        current=growth.empty();row={'summary':'Promise needs a clearer audience','next_action':'Test one bio revision','evidence':['fixture:profile'],'findings':[{'surface':'Pinned post','observed':'Not supplied','recommendation':'Collect before assessing','evidence':['fixture:profile-scope']}]}
        result=growth.apply_agent(current,'growth_profile_job',{'profile_review':row},'2026-12-06T12:00:00Z')
        self.assertEqual(result['profile_review']['findings'][0]['observed'],'Not supplied')
        self.assertIsNone(current['profile_review']);self.assertTrue(growth.invalidate(result)['profile_review']['stale'])
    def test_invalid_batch_is_atomic_and_brief_update_keeps_draft_snapshot(self):
        current=growth.empty()
        with self.assertRaises(ValueError):growth.apply_agent(current,'growth_content_job',{'content_briefs':[brief(),{'task':'Incomplete'}]},'2026-12-06T12:00:00Z')
        self.assertEqual(current['content_briefs'],[])
        result=growth.transition(current,'growth_content_brief',{'revision':0,'content_brief':brief()},'2026-12-06T12:00:00Z')
        self.assertEqual(len(result['content_briefs']),1)
        with self.assertRaises(ValueError):growth.transition(result,'growth_content_brief',{'revision':0,'content_brief':brief()},'2026-12-06T12:00:00Z')

class CachedPreviewRoutingTests(unittest.TestCase):
    setUp=BrandTests.setUp
    def test_cached_image_is_brand_scoped_and_survives_source_failure(self):
        self.b.previews.fetch=lambda url:(b'\xff\xd8\xfftest','.jpg')
        p=post();self.b.dispatch('import',{'posts':[p]});ident=self.b.state['posts'][0]['id']
        self.b.previews.store(self.b.state['posts'][0],['https://example.org/image'])
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);server.app=self.a;server.workspace=self.hub
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();self.addCleanup(lambda:(server.shutdown(),server.server_close(),thread.join()))
        base=f'http://127.0.0.1:{server.server_port}';url=self.hub.public(self.b)['posts'][0]['preview']['url']
        with urlopen(base+url) as r:self.assertEqual(r.read(),b'\xff\xd8\xfftest')
        with self.assertRaises(HTTPError):urlopen(base+url.split('?')[0]+'?brand='+self.a.brand_id)
        with self.assertRaises(ValueError):self.b.dispatch('refresh_previews',{'ids':['unknown']})
        with self.assertRaises(ValueError):self.b.dispatch('refresh_previews',{'ids':[ident],'per_post_micro':-1})
