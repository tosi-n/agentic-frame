#!/usr/bin/env python3
"""Prepare bounded LOCAL media evidence; optional explicitly approved Stimulir STT.
No social downloader. No credentials are read. Output contains no inferred claims.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile


def run(args):
    return subprocess.run(args,check=True,capture_output=True,text=True,timeout=180).stdout


def prepare(source,out,transcript=None,stt=False):
    source=Path(source).expanduser().resolve();out=Path(out).resolve()
    if not source.is_file() or source.stat().st_size>500_000_000:raise ValueError('Select a local media file under 500 MB')
    meta=json.loads(run(['ffprobe','-v','error','-protocol_whitelist','file,pipe','-show_format','-show_streams','-of','json',str(source)]))
    duration=float(meta['format']['duration'])
    if not math.isfinite(duration) or not 0<duration<=600:raise ValueError('Analysis is bounded to clips up to 10 minutes')
    out.mkdir(parents=True,exist_ok=True)
    payload={'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'duration_seconds':duration,'evidence':[],'transcript':[],'gaps':[]}
    if any(s.get('codec_type')=='video' for s in meta['streams']):
        times=sorted({0.0,min(1.0,duration/3),min(2.0,duration/2),*[round(duration*i/12,3) for i in range(1,12)]})
        for i,t in enumerate(times):
            dst=out/f'frame-{i:02d}.jpg'
            run(['ffmpeg','-nostdin','-v','error','-y','-ss',str(t),'-protocol_whitelist','file,pipe','-i',str(source),'-frames:v','1',str(dst)])
            if not dst.is_file():raise ValueError('Frame extraction failed')
            payload['evidence'].append({'id':f'frame-{i}','kind':'frame','source':dst.name,'at':t,'text':'Frame captured; visual inspection required'})
    else:payload['gaps'].append('No video stream: opening visuals unavailable')
    raw=json.loads(Path(transcript).read_text()) if transcript else None
    if stt:
        if transcript:raise ValueError('Choose supplied transcript or Stimulir STT, not both')
        if not any(s.get('codec_type')=='audio' for s in meta['streams']):raise ValueError('No audio stream to transcribe')
        with tempfile.TemporaryDirectory() as tmp:
            wav=Path(tmp)/'audio.wav'
            run(['ffmpeg','-nostdin','-v','error','-y','-protocol_whitelist','file,pipe','-i',str(source),'-vn','-ac','1','-ar','16000','-c:a','pcm_s16le',str(wav)])
            if wav.stat().st_size>25_000_000:raise ValueError('Extracted audio exceeds STT limit')
            raw=json.loads(run(['stimulir','voice','stt',str(wav),'--json']))
        payload['transcription_provider']='stimulir-cli'
    if raw is not None:
        (out/'transcript-source.json').write_text(json.dumps(raw,indent=2))
        segments=raw.get('segments') or [{'text':raw.get('text','')}]
        for i,row in enumerate(segments):
            if not row.get('text'):continue
            eid=f'transcript-{i}'
            payload['evidence'].append({'id':eid,'kind':'transcript','source':'transcript-source.json','text':row['text']})
            payload['transcript'].append({'text':row['text'],'kind':'observed','start':row.get('start'),'end':row.get('end'),'evidence_ids':[eid]})
        if not raw.get('segments'):payload['gaps'].append('Transcript has no verified segment timestamps; do not invent them')
    else:payload['gaps'].append('Transcript unavailable; provide captions/timestamped transcript or approve one Stimulir STT call')
    path=out/'media-evidence.json';path.write_text(json.dumps(payload,indent=2));return path

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source');p.add_argument('--out',required=True);p.add_argument('--transcript-json');p.add_argument('--approve-stimulir-stt',action='store_true',help='One user-approved CLI STT call; may incur charges. Preview provider/model before authorization.')
    a=p.parse_args();print(prepare(a.source,a.out,a.transcript_json,a.approve_stimulir_stt))
