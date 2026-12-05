import copy
import json
import tempfile
import unittest
from pathlib import Path
from test_studio import Studio, RESEARCH
import growth

NOW='2026-12-05T10:00:00Z'
OP={'id':'conversation-1','source_url':'https://example.com/post/1','context':'A specific public question',
    'rationale':'Relevant to the supplied audience','contribution':'Explain a tradeoff with evidence',
    'priority':'high','observed_at':NOW,'evidence':['receipt:1']}
DRAFT={'opportunity_id':'conversation-1','kind':'reply','platform':'x','text':'An original contribution',
       'hypothesis':'Useful context may encourage a discussion','evidence':['receipt:1']}

class GrowthTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.app=Studio(self.tmp.name,RESEARCH)
    def mutation(self,action,**data):
        return self.app.dispatch(action,dict(revision=self.app.state['growth']['revision'],**data))
    def job(self,kind,result):
        job=self.app.dispatch('handoff',{'kind':kind})
        self.app.dispatch('complete',{'id':job['id'],'result':dict(status='complete',summary='Fixture result',**result)})
    def setup_draft(self):
        self.mutation('growth_voice',guidance='Concise, specific',examples='My own supplied writing')
        self.mutation('growth_voice',approve=True)
        self.job('growth_analyze',{'opportunities':[OP]})
        self.job('growth_draft',{'drafts':[dict(DRAFT,status='approved')]})
        return self.app.state['growth']['drafts'][0]['id']
    def test_persistence_and_agents_cannot_approve(self):
        did=self.setup_draft()
        self.assertEqual(self.app.state['growth']['drafts'][0]['status'],'draft')
        self.mutation('growth_review',id=did,status='approved')
        self.assertEqual(Studio(self.tmp.name,RESEARCH).state['growth'],self.app.state['growth'])
    def test_voice_change_invalidates_approval(self):
        did=self.setup_draft();self.mutation('growth_review',id=did,status='approved')
        self.mutation('growth_voice',guidance='New voice',examples='Another approved sample')
        self.mutation('growth_voice',approve=True)
        with self.assertRaises(ValueError): self.mutation('growth_review',id=did,status='approved')
        self.mutation('growth_review',id=did,text='Reviewed for new voice')
        self.assertEqual(self.app.state['growth']['drafts'][0]['status'],'draft')
        self.mutation('growth_review',id=did,status='approved')
    def test_stale_writes_do_not_change_state(self):
        self.mutation('growth_voice',guidance='First')
        before=copy.deepcopy(self.app.state)
        with self.assertRaises(ValueError): self.app.dispatch('growth_voice',{'revision':0,'guidance':'Stale'})
        self.assertEqual(before,self.app.state)
    def test_stale_agent_result_does_not_overwrite_user_edits(self):
        job=self.app.dispatch('handoff',{'kind':'growth_voice_job'})
        self.mutation('growth_voice',guidance='User edit')
        with self.assertRaises(ValueError):
            self.app.dispatch('complete',{'id':job['id'],'result':{'status':'complete','voice':{'guidance':'Old','examples':'Old'}}})
        self.assertEqual(self.app.state['growth']['voice']['guidance'],'User edit')
        self.app.dispatch('complete',{'id':job['id'],'result':{'status':'needs_input','summary':'Context changed; review local proposal'}})
        self.assertEqual(job['status'],'running')
        self.assertEqual(self.app.state['jobs'][-1]['status'],'needs_input')
    def test_bad_agent_result_is_atomic(self):
        job=self.app.dispatch('handoff',{'kind':'growth_analyze'})
        before=copy.deepcopy(self.app.state['growth'])
        for row in [dict(OP,evidence=[]),dict(OP,source_url='javascript:alert(1)'),dict(OP,observed_at='2026-12-05'),dict(OP,priority='guaranteed')]:
            with self.assertRaises(ValueError): self.app.dispatch('complete',{'id':job['id'],'result':{'status':'complete','opportunities':[OP,row]}})
            self.assertEqual(before,self.app.state['growth'])
    def test_unknown_reply_source_rejected(self):
        with self.assertRaises(ValueError): growth.apply_agent(growth.empty(),'growth_draft',{'drafts':[DRAFT]},NOW)
    def test_owned_counts_rates_and_unknowns(self):
        did=self.setup_draft()
        row={'draft_id':did,'experiment_id':'test-1','account':'owned@example','platform':'x','metric':'visits','definition':'Account visits',
             'value':4,'denominator':None,'window_start':NOW,'window_end':'2026-12-06T10:00:00Z',
             'source_url':'https://example.com/owned/report','evidence':['owned-export:1'],'distribution':'organic','attribution':'account_observation'}
        self.mutation('growth_outcome',**row)
        self.mutation('growth_outcome',**dict(row,value=2,denominator=4))
        before=copy.deepcopy(self.app.state['growth'])
        for change in [{'value':None},{'value':float('nan')},{'value':True},{'denominator':0},{'denominator':3},{'evidence':[]},{'window_end':NOW},{'distribution':'viral'}]:
            with self.assertRaises(ValueError):self.mutation('growth_outcome',**dict(row,**change))
            self.assertEqual(before,self.app.state['growth'])
        self.assertEqual(len(before['outcomes']),2)
    def test_voice_proposal_requires_human_approval(self):
        self.job('growth_voice_job',{'voice':{'guidance':'Concise','examples':'Own writing','approved':True}})
        self.assertFalse(self.app.state['growth']['voice']['approved'])
    def test_blocked_job_preserves_growth(self):
        job=self.app.dispatch('handoff',{'kind':'growth_analyze'})
        before=copy.deepcopy(self.app.state['growth'])
        self.app.dispatch('complete',{'id':job['id'],'result':{'status':'needs_input','summary':'Missing source context'}})
        self.assertEqual(before,self.app.state['growth'])

if __name__=='__main__':unittest.main()
