import copy
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import content_analysis as analysis
import prepare_media
from test_studio import post, RESEARCH
from server import Studio

def breakdown():
    return {'status':'complete','duration_seconds':6,'evidence':[{'id':'f','kind':'frame','source':'frame.jpg','at':0,'text':'Test fixture'},{'id':'t','kind':'transcript','source':'transcript.json','text':'Test words'}],
            'hook':{'text':'A result first','kind':'inferred','evidence_ids':['f']},'pattern_key':'Result first',
            'beats':[{'start':0,'end':6,'text':'Show result','kind':'inferred','evidence_ids':['f']}],
            'transcript':[{'start':None,'end':None,'text':'Test words','kind':'observed','evidence_ids':['t']}],'gaps':['Untimed transcript']}

class AnalysisTests(unittest.TestCase):
    def test_cohort_rank_is_sample_only_and_requires_fresh_peers(self):
        from datetime import datetime,timezone,timedelta
        now=datetime.now(timezone.utc)
        rows=[]
        for i in range(5):
            rows.append({'id':str(i),'platform':'tiktok','category':'Tech','distribution':'organic','published_at':(now-timedelta(days=4)).isoformat(),'snapshots':[{'provider':'fixture','definition':'plays','observed_at':now.isoformat(),'retrieved_at':now.isoformat(),'metrics':{'views':i*100}}]})
        ranked=analysis.cohort_rankings(rows)
        self.assertEqual(ranked['4']['rank'],1);self.assertEqual(ranked['4']['sample_size'],5)
        self.assertIn('Collected sample only',ranked['4']['scope'])
        self.assertEqual(analysis.cohort_rankings(rows[:4]),{})
        rows[0]['snapshots'][0]['observed_at']=(now-timedelta(days=2)).isoformat()
        self.assertEqual(analysis.cohort_rankings(rows),{})

    def test_unknown_transcript_timing_preserved(self):
        self.assertIsNone(analysis.validate(breakdown())['transcript'][0]['start'])
    def test_rejects_invented_refs_and_timing(self):
        for change in ('refs','time','nan','causal','visual'):
            a=breakdown()
            if change=='refs':a['hook']['evidence_ids']=['missing']
            if change=='time':a['beats'][0]['end']=10
            if change=='nan':a['beats'][0]['start']=float('nan')
            if change=='causal':a['performance_hypothesis']={'text':'Caused growth','kind':'observed','evidence_ids':['f']}
            if change=='visual':a['opening_visual']={'text':'Scene','kind':'observed','evidence_ids':['t']}
            with self.assertRaises(ValueError):analysis.validate(a)
    def test_groups_deduplicate_creator_and_keep_paid_separate(self):
        rows=[{'id':'a','platform':'tiktok','creator':'Same','distribution':'organic','performance':{'multiple':2}}, {'id':'b','platform':'tiktok','creator':'same','distribution':'organic','performance':{'multiple':None}}, {'id':'c','platform':'meta','creator':'Other','distribution':'paid','performance':{}}]
        groups=analysis.groups(rows,{p['id']:breakdown() for p in rows})
        self.assertEqual(len(groups),2);self.assertEqual(groups[0]['creator_count'],1)
        self.assertEqual(groups[0]['measured_count'],1)
    def test_handoff_result_survives_restart_and_reaches_production(self):
        with tempfile.TemporaryDirectory() as tmp:
            app=Studio(tmp,RESEARCH);app.dispatch('import',{'posts':[post()]});pid=app.state['posts'][0]['id']
            job=app.dispatch('handoff',{'kind':'analyze_content','ids':[pid]})
            with self.assertRaises(ValueError):app.dispatch('complete',{'id':job['id'],'result':{'status':'complete'}})
            app.dispatch('complete',{'id':job['id'],'result':{'status':'complete','analyses':{pid:breakdown()}}})
            self.assertEqual(app.state['posts'][0]['snapshots'][0]['metrics']['views'],100)
            restored=Studio(tmp,RESEARCH);self.assertIn(pid,restored.state['analyses'])
            with patch.object(restored,'skill_path',return_value='/fixture/SKILL.md'):
                produce=restored.dispatch('handoff',{'kind':'produce','ids':[pid],'route':'hyperframes','instructions':'Original draft'})
            self.assertEqual(produce['payload']['analyses'][pid]['pattern_key'],'Result first')
    def test_external_sources_reach_breakdown_and_adapt_with_provenance(self):
        rows=[post(url='https://x.com/person/status/123',snapshots=[]),
              post(url='https://www.linkedin.com/feed/update/urn:li:activity:123/',snapshots=[]),
              post(url='https://youtu.be/M7lc1UVf-VE',snapshots=[]),
              post(url='https://github.com/example/project/blob/main/code.swift#L2',snapshots=[]),
              post(url='https://example.com/doc',source_kind='web',snapshots=[]),
              post(url='https://stream.mux.com/example.m3u8',source_kind='media',snapshots=[],media=[{'type':'hls','url':'https://stream.mux.com/example.m3u8','checked_at':'2026-12-03T12:00:00Z','evidence':['fixture:source']}])]
        with tempfile.TemporaryDirectory() as tmp:
            app=Studio(tmp,RESEARCH);app.dispatch('import',{'posts':rows})
            ids=[p['id'] for p in app.state['posts']]
            job=app.dispatch('handoff',{'kind':'analyze_content','ids':ids})
            self.assertEqual(len(job['payload']['posts']),6)
            self.assertEqual(job['payload']['posts'][-1]['media'][0]['type'],'hls')
            partial={'status':'needs_input','evidence':[{'id':'s','kind':'source','source':'fixture:source','text':'Reference exists; media not inspected'}], 'gaps':['No accessible transcript or verified timed media'], 'beats':[], 'transcript':[]}
            app.dispatch('complete',{'id':job['id'],'result':{'status':'needs_input','summary':'Supply accessible media','analyses':{pid:partial for pid in ids}}})
            restored=Studio(tmp,RESEARCH)
            self.assertEqual(set(restored.state['analyses']),set(ids))
            with patch.object(restored,'skill_path',return_value='/fixture/SKILL.md'):
                draft=restored.dispatch('handoff',{'kind':'produce','ids':ids,'route':'hyperframes','instructions':'Original adaptation only'})
            self.assertEqual(len(draft['payload']['posts']),6)
            self.assertEqual(draft['payload']['analyses'][ids[3]]['gaps'],partial['gaps'])
            self.assertTrue(draft['payload']['posts'][3]['original_url'].endswith('#L2'))

    def test_invalid_import_does_not_apply_reference_or_breakdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            app=Studio(tmp,RESEARCH)
            with self.assertRaises(ValueError):app.dispatch('import',{'posts':[post()],'analyses':{'unknown':breakdown()}})
            self.assertEqual(app.state['posts'],[]);self.assertEqual(app.state['analyses'],{})

    def test_watch_seen_and_stale_analysis(self):
        with tempfile.TemporaryDirectory() as tmp:
            app=Studio(tmp,RESEARCH);app.dispatch('import',{'posts':[post()]});pid=app.state['posts'][0]['id']
            for _ in range(2):app.dispatch('watch',{'id':pid,'watching':True})
            self.assertEqual(len(app.state['watchlist']),1)
            app.dispatch('seen',{'id':pid});self.assertTrue(app.state['library_meta'][pid]['seen_at'])
            job=app.dispatch('handoff',{'kind':'analyze_content','ids':[pid]})
            app.dispatch('brief',{'brief':{'name':'Changed'}})
            with self.assertRaises(ValueError):app.dispatch('complete',{'id':job['id'],'result':{'status':'complete','analyses':{pid:breakdown()}}})
            self.assertEqual(app.state['analyses'],{})
    def test_stt_adapter_passes_only_selected_file_and_preserves_unknown_times(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'input.wav';source.write_bytes(b'fixture')
            calls=[]
            def run(args):
                calls.append(args)
                if args[0]=='ffprobe':return json.dumps({'format':{'duration':'4'},'streams':[{'codec_type':'audio'}]})
                if args[0]=='ffmpeg':Path(args[-1]).write_bytes(b'fixture');return ''
                return json.dumps({'text':'Fixture words','duration_seconds':4})
            with patch.object(prepare_media,'run',side_effect=run):path=prepare_media.prepare(source,Path(tmp)/'output',stt=True)
            result=json.loads(path.read_text());self.assertIsNone(result['transcript'][0]['start'])
            self.assertEqual(calls[-1][:3],['stimulir','voice','stt']);self.assertEqual(calls[-1][-1],'--json')
            self.assertFalse(Path(calls[-1][-2]).exists())
    def test_no_stt_without_explicit_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'input.wav';source.write_bytes(b'fixture')
            with patch.object(prepare_media,'run',return_value=json.dumps({'format':{'duration':'4'},'streams':[{'codec_type':'audio'}]})) as run:
                prepare_media.prepare(source,Path(tmp)/'output')
            self.assertEqual(run.call_count,1)

if __name__=='__main__':unittest.main()
