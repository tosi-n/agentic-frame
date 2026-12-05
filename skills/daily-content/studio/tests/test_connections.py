import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from test_studio import Studio,RESEARCH
from connections import configure_treg

class ConnectionTests(unittest.TestCase):
    def test_explicit_shared_config_and_env_precedence(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{},clear=True):
            root=Path(tmp);token=root/'private.json';token.write_text(json.dumps({'token':'synthetic-fixture'}));token.chmod(0o600)
            config=root/'connections.json';config.write_text(json.dumps({'treg_token_file':str(token)}))
            self.assertEqual(configure_treg(config_file=config),'configured_file')
            self.assertEqual(os.environ['TREG_TOKEN'],'synthetic-fixture')
            self.assertEqual(configure_treg('/does-not-exist'),'environment')
    def test_missing_and_nonprivate_config(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{},clear=True):
            root=Path(tmp);self.assertEqual(configure_treg(config_file=root/'absent'),'missing')
            token=root/'token';token.write_text('synthetic');token.chmod(0o644)
            with self.assertRaises(ValueError):configure_treg(token)
    def test_raw_evidence_reaches_growth_jobs_and_persists(self):
        with tempfile.TemporaryDirectory() as root:
            app=Studio(root,RESEARCH)
            evidence={'id':'fixture','receipt':'/fixture/raw.json','purpose':'profile_samples','review_limit':10}
            with patch.object(app.lib,'collect_plan',return_value={'posts':[],'collection_evidence':[evidence],'status':'complete','gaps':[],'cost_micro_usd':0}):
                job=app.new_job('search',{'plan':{}});app.search(job)
            job=app.dispatch('handoff',{'kind':'growth_voice_job'})
            self.assertEqual(job['payload']['collection_evidence'],[evidence])
            self.assertEqual(Studio(root,RESEARCH).state['collection_evidence'],[evidence])
