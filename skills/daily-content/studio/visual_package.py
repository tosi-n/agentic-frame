"""Rendered copy/visual packages; workers propose, people approve exact bytes."""
import hashlib
import json
import shutil
import subprocess
import zipfile
from pathlib import Path
import growth


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def dimensions(path):
    probe=shutil.which('ffprobe')
    if not probe:raise ValueError('Install FFmpeg to validate rendered visual media')
    try:
        p=subprocess.run([probe,'-v','error','-select_streams','v:0','-show_entries','stream=width,height','-of','json',str(path)],capture_output=True,timeout=30,check=True)
        stream=json.loads(p.stdout)['streams'][0]
        return stream['width'],stream['height']
    except (subprocess.SubprocessError,ValueError,KeyError,IndexError):raise ValueError('Visual artifact is not decodable media')


def validate(value, artifacts, folder, root, payload):
    if not isinstance(value,dict):raise ValueError('Rendered visual package required')
    out={k:growth.text(value.get(k),k) for k in ('concept','reader_task','reference_inspection','mobile_check','claim_check','caption_check')}
    if value.get('audio_check') is not None:out['audio_check']=growth.text(value['audio_check'],'audio_check')
    rows=value.get('assets')
    if not isinstance(rows,list) or not 1<=len(rows)<=20:raise ValueError('Supply 1–20 ordered visual assets')
    known={a['path']:a for a in artifacts};out['assets']=[]
    for row in rows:
        path=(folder/growth.text(row.get('path'),'asset path',limit=500)).resolve()
        if not path.is_relative_to(folder.resolve()):raise ValueError('Asset outside job')
        relative=str(path.relative_to(root))
        if relative not in known or path.suffix.lower() not in ('.png','.jpg','.jpeg','.webp','.mp4','.webm'):raise ValueError('Rendered visual must be a declared artifact')
        width,height=dimensions(path)
        if (width,height)!=(payload['width'],payload['height']):raise ValueError('Rendered dimensions differ from requested canvas')
        out['assets'].append(dict(known[relative],alt=growth.text(row.get('alt'),'alt text'),sha256=digest(path),width=width,height=height))
    source=(folder/growth.text(value.get('editable_source'),'editable source ZIP',limit=500)).resolve()
    if not source.is_relative_to(folder.resolve()) or str(source.relative_to(root)) not in known or source.suffix.lower()!='.zip':raise ValueError('Declare an editable source ZIP artifact')
    try:
        with zipfile.ZipFile(source) as z:
            if not z.namelist() or z.testzip():raise ValueError('Invalid editable source ZIP')
            if any(Path(n).is_absolute() or '..' in Path(n).parts for n in z.namelist()):raise ValueError('Unsafe editable source ZIP')
    except zipfile.BadZipFile:raise ValueError('Invalid editable source ZIP')
    out['assets'].append(dict(known[str(source.relative_to(root))],sha256=digest(source)))
    out.update(draft_revision=payload['draft']['revision'],voice_revision=payload['growth']['voice']['revision'],route=payload['route'],format=payload['format'])
    out['manifest']=hashlib.sha256(json.dumps(out,sort_keys=True).encode()).hexdigest()
    return out


def check(draft,root):
    p=draft['visual_package']
    if p.get('stale_reason') or p['draft_revision']!=draft['revision']:raise ValueError('Copy changed; render and review the pair again')
    for a in p['assets']:
        path=(root/a['path']).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file() or digest(path)!=a['sha256']:raise ValueError('Visual files changed or are missing; render and review again')
