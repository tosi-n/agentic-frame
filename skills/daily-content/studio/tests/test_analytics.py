import copy,json,threading
from pathlib import Path
from unittest.mock import patch
import test_growth as fixtures
from test_studio import RESEARCH,Studio,Handler,ThreadingHTTPServer
import unittest
from urllib.request import Request,urlopen
from urllib.error import HTTPError

class DashboardTests(unittest.TestCase):
 setUp=fixtures.GrowthTests.setUp
 def row(self):return dict(account='example',platform='x',source='fixture',source_kind='public',source_url='https://example.com/report',definition='Synthetic fixture',evidence='fixture:1',scope='account',distribution='unknown',period='snapshot',resource_id='example',collected_at='2026-12-06T12:00:00Z',metrics={'followers':42})
 def test_atomic_import_and_preserved_growth(self):
  before=copy.deepcopy(self.app.state['growth']);self.app.dispatch('analytics_import',{'observations':[self.row()]});self.assertEqual(self.app.state['growth'],before)
  with self.assertRaises(ValueError):self.app.dispatch('analytics_import',{'observations':[self.row(),dict(self.row(),metrics={'views':-1})]})
  self.assertEqual(len(self.app.state['analytics']['observations']),1)
  restored=Studio(self.tmp.name,RESEARCH);self.assertEqual(restored.state['analytics'],self.app.state['analytics'])
 def test_dashboard_endpoint_filters_and_auth(self):
  self.app.dispatch('analytics_import',{'observations':[self.row()]})
  server=ThreadingHTTPServer(('127.0.0.1',0),Handler);server.app=self.app;t=threading.Thread(target=server.serve_forever,daemon=True);t.start();self.addCleanup(lambda:(server.shutdown(),server.server_close(),t.join()))
  url=f'http://127.0.0.1:{server.server_port}/api/analytics?account=example&platform=x&start=2026-12-01&end=2026-12-06'
  with self.assertRaises(HTTPError):urlopen(url)
  with urlopen(Request(url,headers={'X-Studio-Token':self.app.token})) as r:self.assertEqual(json.load(r)['followers'],42)
  with urlopen(Request(url.replace('account=example','account=elsewhere'),headers={'X-Studio-Token':self.app.token})) as r:self.assertIsNone(json.load(r)['followers'])
 def test_collection_requires_plan_approval(self):
  with self.assertRaises(ValueError):self.app.dispatch('analytics_collect',{})
 def test_planner_never_collects_or_approves(self):
  j=self.app.dispatch('handoff',{'kind':'analytics_prepare'})
  self.assertEqual(j['status'],'running');self.assertIsNone(self.app.state['analytics']['approval'])
  with self.assertRaises(ValueError):self.app.dispatch('complete',{'id':j['id'],'result':{'status':'complete'}})
 def test_production_contains_visual_review_profile_in_analytics(self):
  html=(Path(__file__).resolve().parents[1]/'static/index.html').read_text()
  prod=html[html.index('<section id="production-view"'):]
  self.assertIn('id="growth-review"',prod)
  growth=html[html.index('<section id="growth-view"'):html.index('<section id="production-view"')]
  self.assertIn('id="growth-dashboard"',growth);self.assertIn('id="growth-profile"',growth);self.assertNotIn('id="growth-review"',growth)
 def test_exact_approval_consumed_and_plan_edit_clears_it(self):
  with patch.object(self.app.analytics,'validate_collection',side_effect=lambda p,lib:p),patch('os.environ',{'TREG_TOKEN':'test-only'}),patch('threading.Thread'):
   self.app.dispatch('analytics_plan',{'plan':{'requests':[{'scope':'a'}]}})
   self.app.dispatch('analytics_approve',{})
   self.app.state['analytics']['plan']['requests'][0]['scope']='b'
   with self.assertRaisesRegex(ValueError,'exact'):self.app.dispatch('analytics_collect',{})
   self.app.dispatch('analytics_approve',{})
   self.app.dispatch('analytics_collect',{})
   with self.assertRaisesRegex(ValueError,'exact'):self.app.dispatch('analytics_collect',{})
   self.app.dispatch('analytics_plan',{'plan':{'requests':[]}})
   self.assertIsNone(self.app.state['analytics']['approval'])
