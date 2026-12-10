import copy
import struct
import zlib
import zipfile
from pathlib import Path
import unittest
import test_growth as fixtures


def png(path,w=320,h=320):
    def chunk(t,b):return struct.pack('>I',len(b))+t+b+struct.pack('>I',zlib.crc32(t+b)&0xffffffff)
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+b'\xff\xff\xff'*w)*h))+chunk(b'IEND',b''))


class VisualTests(unittest.TestCase):
    setUp=fixtures.GrowthTests.setUp
    mutation=fixtures.GrowthTests.mutation
    job=fixtures.GrowthTests.job
    setup_draft=fixtures.GrowthTests.setup_draft
    def visual(self):
        did=self.setup_draft()
        job=self.app.dispatch('handoff',{'kind':'growth_visual','draft_id':did,'width':320,'height':320})
        folder=Path(job['directory']);png(folder/'card.png')
        with zipfile.ZipFile(folder/'source.zip','w') as z:z.writestr('source.svg','<svg/>')
        package={k:'Synthetic fixture; not an observed reference' for k in ('concept','reader_task','reference_inspection','mobile_check','claim_check','caption_check')}
        package.update(editable_source='source.zip',assets=[{'path':'card.png','alt':'Synthetic white card'}])
        result={'status':'complete','summary':'Fixture','artifacts':[{'path':'card.png'},{'path':'source.zip'}],'visual_package':package}
        return did,job,folder,result
    def test_audio_review_survives_completion_and_changes_manifest(self):
        did,j,f,r=self.visual()
        r['visual_package']['audio_check']='Intentional silent still; no audio required.'
        self.app.dispatch('complete',{'id':j['id'],'result':r})
        package=self.app.state['growth']['drafts'][0]['visual_package']
        self.assertEqual(package['audio_check'],r['visual_package']['audio_check'])
        import hashlib,json
        content={k:v for k,v in package.items() if k!='manifest'}
        self.assertEqual(package['manifest'],hashlib.sha256(json.dumps(content,sort_keys=True).encode()).hexdigest())
    def test_pair_approval_copy_and_bytes(self):
        did,j,f,r=self.visual();self.app.dispatch('complete',{'id':j['id'],'result':r})
        self.mutation('growth_review',id=did,status='approved')
        d=self.app.state['growth']['drafts'][0]
        self.assertEqual(d['visual_package']['manifest'],d['visual_package']['approved_manifest'])
        (f/'card.png').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'files changed'):self.mutation('growth_review',id=did,status='approved')
        self.assertEqual(self.app.public()['growth']['drafts'][0]['status'],'draft')
    def test_caption_edit_requires_new_render(self):
        did,j,f,r=self.visual();self.app.dispatch('complete',{'id':j['id'],'result':r})
        self.mutation('growth_review',id=did,text='New caption')
        with self.assertRaisesRegex(ValueError,'Copy changed'):self.mutation('growth_review',id=did,status='approved')
    def test_invalid_media_and_size_are_atomic(self):
        did,j,f,r=self.visual();before=copy.deepcopy(self.app.state['growth'])
        (f/'card.png').write_text('not a render')
        with self.assertRaises(ValueError):self.app.dispatch('complete',{'id':j['id'],'result':r})
        png(f/'card.png',321,320)
        with self.assertRaisesRegex(ValueError,'dimensions'):self.app.dispatch('complete',{'id':j['id'],'result':r})
        self.assertEqual(before,self.app.state['growth'])
    def test_missing_source_or_outside_asset(self):
        did,j,f,r=self.visual();r['visual_package']['assets'][0]['path']='../outside.png'
        with self.assertRaises(ValueError):self.app.dispatch('complete',{'id':j['id'],'result':r})
        r['visual_package']['assets'][0]['path']='card.png';r['visual_package']['editable_source']='card.png'
        with self.assertRaises(ValueError):self.app.dispatch('complete',{'id':j['id'],'result':r})
    def test_partial_does_not_attach_package(self):
        did,j,f,r=self.visual();r['status']='partial'
        self.app.dispatch('complete',{'id':j['id'],'result':r})
        self.assertNotIn('visual_package',self.app.state['growth']['drafts'][0])
    def test_stale_job_and_foreign_draft(self):
        did,j,f,r=self.visual();self.mutation('growth_review',id=did,text='Concurrent edit')
        with self.assertRaisesRegex(ValueError,'context changed'):self.app.dispatch('complete',{'id':j['id'],'result':r})
        with self.assertRaises(ValueError):self.app.dispatch('handoff',{'kind':'growth_visual','draft_id':'other-brand'})
    def test_voice_changes_cannot_reapprove_old_pair(self):
        did,j,f,r=self.visual();self.app.dispatch('complete',{'id':j['id'],'result':r})
        self.mutation('growth_review',id=did,status='approved')
        self.mutation('growth_voice',guidance='Different voice',examples='New example')
        self.mutation('growth_voice',approve=True)
        with self.assertRaises(ValueError):self.mutation('growth_review',id=did,status='approved')
    def test_arbitrary_platform(self):
        did=self.setup_draft();self.app.state['growth']['drafts'][0]['platform']='future-platform'
        j=self.app.dispatch('handoff',{'kind':'growth_visual','draft_id':did,'route':'frontend-design'})
        self.assertEqual(j['payload']['draft']['platform'],'future-platform')
        self.assertNotIn('heyhi',str(j['payload']).lower())
