import copy
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

STUDIO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STUDIO))
from server import Studio, Handler, ThreadingHTTPServer, load_research

RESEARCH = Path(os.environ.get('CONTENT_TREND_SKILL', str(STUDIO.parents[3] / 'managed-skills/skills/content-trend-research')))
if not RESEARCH.is_dir():
    RESEARCH = Path.home() / '.agents/skills/content-trend-research'
lib = load_research(RESEARCH)


def snapshot(views=100, observed='2026-11-30T12:00:00Z', retrieved='2026-11-30T12:01:00Z'):
    return {'provider': 'test.provider', 'observed_at': observed, 'retrieved_at': retrieved,
            'definition': 'public video plays', 'metrics': {'views': views}, 'evidence': 'fixture:receipt'}


def post(**changes):
    return dict({'url': 'https://www.tiktok.com/@example/video/1234567890123456789',
                 'title': 'Synthetic test fixture, not a trend', 'creator': '@example',
                 'published_at': '2026-11-29T12:00:00Z', 'evidence': ['fixture:receipt'],
                 'snapshots': [snapshot()]}, **changes)


def plan():
    return {'audience': 'Independent educators', 'goal': 'Authority', 'categories': ['Learning'],
            'industries': ['Education'], 'segments': ['Creators'], 'keywords': ['teach'],
            'platforms': ['tiktok'], 'date_range': '2026-11-01/2026-12-01', 'max_posts': 20,
            'budget_micro_usd': 2000, 'requests': [{'endpoint': 'test.posts.search', 'method': 'GET',
            'read_only': True, 'catalog_checked_at': '2026-12-01T00:00:00Z', 'catalog_evidence': 'fixture:catalog',
            'query': {'keyword': 'teach'}, 'max_cost_micro_usd': 1000, 'items_path': 'posts',
            'fields': {'url': 'url', 'title': 'title', 'published_at': 'published_at', 'views': 'views'},
            'metric_definition': 'public video plays'}]}


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.app=Studio(self.tmp.name,RESEARCH)

    def test_named_saved_lists_persist_and_roundtrip(self):
        self.app.dispatch('import', {'posts':[post()]})
        pid = self.app.state['posts'][0]['id']
        for name in ['Demos', 'Hooks']:
            self.app.dispatch('saved_list', {'operation':'create', 'name':name})
        ids = [x['id'] for x in self.app.state['saved_lists']]
        self.app.dispatch('save', {'id':pid, 'saved':True, 'list_ids':ids})
        self.app.dispatch('import', {'posts':[post(title='Refreshed')]})
        reopened = Studio(self.tmp.name, RESEARCH)
        self.assertTrue(reopened.state['posts'][0]['saved'])
        self.assertTrue(all(pid in x['reference_ids'] for x in reopened.state['saved_lists']))
        with tempfile.TemporaryDirectory() as root:
            other = Studio(root, RESEARCH)
            payload = {k:copy.deepcopy(reopened.state[k]) for k in ['posts','saved_lists']}
            other.dispatch('import', payload)
            other.dispatch('import', payload)
            self.assertEqual(other.state['saved_lists'], reopened.state['saved_lists'])
        self.app.dispatch('saved_list', {'operation':'rename','id':ids[0],'name':'Product demos'})
        self.app.dispatch('saved_list', {'operation':'delete','id':ids[0]})
        self.assertTrue(self.app.state['posts'][0]['saved'])
        self.app.dispatch('save', {'id':pid,'saved':False})
        self.assertEqual(self.app.state['saved_lists'][0]['reference_ids'], [])

    def test_named_saved_lists_validation_is_atomic(self):
        self.app.dispatch('import', {'posts':[post(saved=True)]})
        pid = self.app.state['posts'][0]['id']
        self.app.dispatch('saved_list', {'operation':'create','name':'Ideas'})
        for payload in [{'operation':'create','name':' ideas '}, {'operation':'create','name':'  '},
                        {'operation':'rename','id':'missing','name':'New'}]:
            before = copy.deepcopy(self.app.state)
            with self.assertRaises(ValueError): self.app.dispatch('saved_list',payload)
            self.assertEqual(self.app.state,before)
        with self.assertRaises(ValueError): self.app.dispatch('save',{'id':pid,'saved':True,'list_ids':['missing']})
        before = copy.deepcopy(self.app.state)
        with self.assertRaises(ValueError):
            self.app.dispatch('import', {'posts':[post(title='Do not apply')], 'saved_lists':[{'id':'new','name':'Bad','reference_ids':['missing']}]})
        self.assertEqual(self.app.state,before)
        self.assertTrue(self.app.state['posts'][0]['saved'])

    def test_approval_invalidated_on_brief_or_plan_edit(self):
        self.app.dispatch('plan',{'plan':plan()})
        self.app.dispatch('approve',{})
        self.assertIsNotNone(self.app.state['approval'])
        self.app.dispatch('brief',{'brief':{'name':'A founder'}})
        self.assertIsNone(self.app.state['approval'])
        with self.assertRaises(ValueError):self.app.dispatch('search',{})

    def test_approval_cannot_be_reused(self):
        self.app.dispatch('plan',{'plan':plan()});self.app.dispatch('approve',{})
        with patch.dict(os.environ,{'TREG_TOKEN':'test-only'}),patch('server.threading.Thread'):
            self.app.dispatch('search',{})
            with self.assertRaises(ValueError):self.app.dispatch('search',{})

    def test_import_validates_atomically(self):
        self.app.dispatch('import',{'posts':[post()]})
        with self.assertRaises(ValueError):self.app.dispatch('import',{'posts':[post(url='javascript:bad')]})
        self.assertEqual(len(self.app.state['posts']),1)
        self.assertEqual(len(Studio(self.tmp.name,RESEARCH).state['posts']),1)

    def test_restart_marks_running_interrupted(self):
        job=self.app.new_job('research',{})
        self.app.update_job(job,status='running')
        restored=Studio(self.tmp.name,RESEARCH)
        self.assertEqual(restored.state['jobs'][0]['status'],'interrupted')

    def test_analysis_does_not_overwrite_metrics(self):
        self.app.dispatch('import',{'posts':[post()]})
        p=self.app.state['posts'][0]
        job=self.app.new_job('analyze',{})
        self.app.apply_result(job,{'status':'complete','summary':'Test','posts':[{'id':p['id'],'fit':'Relevant','snapshots':[]}]},Path(self.tmp.name))
        self.assertEqual(p['fit'],'Relevant');self.assertEqual(p['snapshots'][0]['metrics']['views'],100)

    def test_artifact_escape_rejected(self):
        folder=Path(self.tmp.name,'jobs','test');folder.mkdir(parents=True)
        Path(self.tmp.name,'secret.txt').write_text('not served')
        job=self.app.new_job('produce',{})
        with self.assertRaises(ValueError):
            self.app.apply_result(job,{'status':'complete','artifacts':[{'path':'../../secret.txt'}]},folder)

    def test_rendered_media_result_and_persistence(self):
        folder=Path(self.tmp.name,'jobs','test');folder.mkdir(parents=True)
        (folder/'draft.mp4').write_bytes(b'fixture-media')
        job=self.app.new_job('produce',{})
        self.app.apply_result(job,{'status':'complete','summary':'Draft ready','artifacts':[{'path':'draft.mp4','label':'Draft'}]},folder)
        self.assertEqual(job['artifacts'][0]['url'],'/artifacts/jobs/test/draft.mp4')
        self.assertEqual(Studio(self.tmp.name,RESEARCH).state['jobs'][0]['status'],'complete')

    def test_worker_subprocess_result_contract(self):
        # A fixture executable exercises the real subprocess/result path, without an LLM call.
        runner=Path(self.tmp.name,'fixture-codex')
        runner.write_text(f'#!{sys.executable}\n' + '''import json,sys
from pathlib import Path
prompt=sys.stdin.read()
out=Path(sys.argv[sys.argv.index('-o')+1])
out.write_text(json.dumps({'status':'complete','summary':'Fixture research','brief':{'name':'Independent creator','identity':'creator'}}))
''')
        runner.chmod(0o700)
        self.app.codex=str(runner)
        job=self.app.new_job('research',{'brief':{}})
        self.app.run_agent(job)
        self.assertEqual(job['status'],'complete')
        self.assertEqual(self.app.state['brief']['identity'],'creator')

    def test_production_cannot_complete_with_no_media(self):
        job=self.app.new_job('produce',{})
        with self.assertRaises(ValueError):
            self.app.apply_result(job,{'status':'complete','summary':'Only planned'},Path(self.tmp.name))

    def test_stale_agent_result_cannot_overwrite_user_edit(self):
        job=self.app.new_job('research',{'brief':{}})
        self.app.dispatch('brief',{'brief':{'name':'User correction'}})
        with self.assertRaises(ValueError):
            self.app.apply_result(job,{'status':'complete','brief':{'name':'Stale guess'}},Path(self.tmp.name))
        self.assertEqual(self.app.state['brief']['name'],'User correction')

    def test_current_chat_handoff_without_cli_runner(self):
        job=self.app.dispatch('handoff',{'kind':'research'})
        self.assertEqual(job['runner'],'codex-chat')
        self.assertTrue(Path(job['directory'],'input.json').is_file())
        self.app.dispatch('complete',{'id':job['id'],'result':{'status':'complete','summary':'Researched in chat','brief':{'name':'A creator','identity':'creator'}}})
        self.assertEqual(self.app.state['brief']['name'],'A creator')
        self.assertEqual(self.app.state['jobs'][0]['status'],'complete')
        with self.assertRaises(ValueError):
            self.app.dispatch('complete',{'id':job['id'],'result':{'status':'complete'}})

    def test_rejected_result_cannot_partially_apply(self):
        job=self.app.new_job('research',{'brief':{}})
        with self.assertRaises(ValueError):
            self.app.apply_result(job,{'status':'complete','brief':{'name':'Must not persist'},'plan':plan()},Path(self.tmp.name))
        self.assertEqual(self.app.state['brief'],{})

    def ad_plan(self):
        return {'advertiser':'Fixture Brand','page_id':'123','page_id_source':'https://www.facebook.com/123','country':'GB','max_scrolls':3,'goal':'Study creative'}

    def ad_result(self, status='complete'):
        return {'status':status,'retrieved_at':'2026-12-01T10:00:00Z',
                'provenance':{'provider':'adradar','tool':'adradar_collect','request_arguments':{'page_id':'123','country':'GB','max_scrolls':3}},
                'ads':[{'ad_id':'456','page_name':'Fixture Brand','source_url':'https://www.facebook.com/ads/library/?id=456','text':'Synthetic fixture','active':True,'started_running_on':'2026-11-01','media':[]}]}

    def test_ads_approval_invalidated_and_consumed(self):
        self.app.dispatch('ad_plan',{'plan':self.ad_plan()})
        self.app.dispatch('approve_ads',{})
        self.app.dispatch('brief',{'brief':{'name':'New identity'}})
        with self.assertRaises(ValueError):self.app.dispatch('handoff',{'kind':'collect_ads'})
        self.app.dispatch('approve_ads',{})
        job=self.app.dispatch('handoff',{'kind':'collect_ads'})
        self.assertTrue(self.app.state['ad_approval']['used'])
        self.app.dispatch('complete',{'id':job['id'],'result':{'status':'complete','adradar_result':self.ad_result()}})
        self.assertEqual(len(self.app.state['ads']),1)
        with self.assertRaises(ValueError):self.app.dispatch('handoff',{'kind':'collect_ads'})

    def test_ads_scope_and_status_checked_before_import(self):
        self.app.dispatch('ad_plan',{'plan':self.ad_plan()});self.app.dispatch('approve_ads',{})
        job=self.app.dispatch('handoff',{'kind':'collect_ads'})
        raw=self.ad_result();raw['provenance']['request_arguments']['country']='US'
        with self.assertRaises(ValueError):self.app.dispatch('complete',{'id':job['id'],'result':{'status':'complete','adradar_result':raw}})
        with self.assertRaises(ValueError):self.app.dispatch('complete',{'id':job['id'],'result':{'status':'no_data','adradar_result':self.ad_result('blocked')}})
        self.assertEqual(self.app.state['ads'],[])

    def test_ads_share_saved_and_analysis_without_organic_metrics(self):
        self.app.dispatch('import',{'adradar':self.ad_result()})
        self.app.dispatch('save',{'id':'meta-ad:456','saved':True})
        job=self.app.dispatch('handoff',{'kind':'analyze'})
        self.assertEqual(job['payload']['posts'][0]['id'],'meta-ad:456')
        self.app.dispatch('complete',{'id':job['id'],'result':{'status':'complete','posts':[{'id':'meta-ad:456','fit':'Inferred fit'}]}})
        card=self.app.public()['ads'][0]
        self.assertTrue(card['saved']);self.assertIsNone(card['performance']['views'])
        self.assertEqual(card['performance']['days_since_start'],30)
        self.assertEqual(self.app.state['runs'][0]['status'],'complete')


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.app=Studio(self.tmp.name,RESEARCH)
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler);self.server.app=self.app
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.base=f'http://127.0.0.1:{self.server.server_port}'
        self.addCleanup(self.close)

    def close(self):self.server.shutdown();self.server.server_close();self.thread.join()

    def request(self,path,body=None,headers=None):
        return urlopen(Request(self.base+path,data=json.dumps(body).encode() if body is not None else None,
                              headers=headers or {}),timeout=3)

    def test_catalog_bridge_exposes_schema_and_search_without_provider_calls(self):
        headers={'X-Studio-Token':self.app.token}
        def catalog(path,query):
            self.assertTrue(path.startswith('/catalog/'))
            if path.endswith('/access'):return {'tier':'routed'},{}
            if path == '/catalog/search':return {'results':[{'id':'treg.x.user.posts'}]},{}
            return {'endpoint':{'id':'treg.x.user.posts','input':{'body':{'username':{'type':'string'}}}}},{}
        with patch.object(self.app.lib,'treg',side_effect=catalog) as mocked:
            with self.assertRaises(HTTPError) as e:self.request('/api/catalog?endpoint=treg.x.user.posts')
            self.assertEqual(e.exception.code,403);mocked.assert_not_called()
            with self.request('/api/catalog?endpoint=treg.x.user.posts',headers=headers) as r:data=json.load(r)
            self.assertIn('input',data['endpoint']);self.assertEqual(data['access']['tier'],'routed')
            with self.request('/api/catalog_search?q=X+recent+posts',headers=headers) as r:self.assertTrue(json.load(r)['results'])
            with self.assertRaises(HTTPError):self.request('/api/catalog_search?q=',headers=headers)
            self.assertEqual(mocked.call_count,3)

    def test_session_protected_mutation(self):
        with self.assertRaises(HTTPError) as e:self.request('/api/brief',{'brief':{}},{'Content-Type':'application/json'})
        self.assertEqual(e.exception.code,403)
        headers={'Content-Type':'application/json','X-Studio-Token':self.app.token}
        with self.request('/api/brief',{'brief':{'name':'Creator'}},headers) as r:self.assertEqual(r.status,200)

    def test_cross_origin_and_host_rejected(self):
        for headers in ({'Origin':'https://evil.test'},{'Host':'evil.test'}):
            with self.assertRaises(HTTPError) as e:self.request('/api/session',headers=headers)
            self.assertEqual(e.exception.code,403)

    def test_secrets_and_unregistered_files_not_served(self):
        Path(self.tmp.name,'secret.txt').write_text('secret')
        for path in ('/artifacts/secret.txt','/.runtime.json','/../studio.json'):
            with self.assertRaises(HTTPError):self.request(path)


if __name__=='__main__':unittest.main()
