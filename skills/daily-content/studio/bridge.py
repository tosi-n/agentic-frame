#!/usr/bin/env python3
"""Same-workspace bridge for Codex and Content Studio. No token values in output."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--runtime', required=True)
parser.add_argument('--brand', help='Brand ID; defaults to the runtime file brand')
parser.add_argument('action', choices=['catalog', 'catalog-search', 'state', 'send'])
parser.add_argument('target', nargs='?')
parser.add_argument('--file', help='JSON action payload; omit for an empty object')
args = parser.parse_args()
runtime = json.loads(Path(args.runtime).read_text())
url = runtime['url']
if urlsplit(url).hostname != '127.0.0.1' or urlsplit(url).scheme != 'http':
    raise SystemExit('Local runtime required')
headers = {'X-Studio-Token': runtime['token'], 'X-Studio-Brand':args.brand or runtime.get('brand_id','default')}
data = None
if args.action == 'catalog-search':
    if not args.target: parser.error('catalog-search needs a job description')
    path = '/api/catalog_search?' + urlencode({'q': args.target})
elif args.action == 'catalog':
    if not args.target:
        parser.error('catalog needs an endpoint ID')
    path = '/api/catalog?' + urlencode({'endpoint': args.target})
elif args.action == 'state':
    path = '/api/state'
else:
    if args.target not in ('brief', 'plan', 'approve', 'search', 'import', 'save', 'research', 'prepare', 'analyze', 'produce', 'handoff', 'complete', 'ad_plan', 'approve_ads', 'collect_ads', 'prepare_ads', 'analyze_content', 'seen', 'watch', 'saved_list', 'growth_voice', 'growth_review', 'growth_outcome', 'growth_analyze', 'growth_draft', 'growth_voice_job', 'growth_content_job', 'growth_profile_job', 'growth_visual', 'growth_content_brief', 'brand_create', 'brand_rename', 'accounts', 'share_references', 'adapt_brand', 'discovery_policy', 'refresh_previews', 'analytics_import', 'analytics_plan', 'analytics_approve', 'analytics_collect', 'analytics_prepare', 'reference_upload','reference_from_take','reference_review','subject_save','subject_sheet_project','shot_references','take_review','calendar_save','calendar_link','calendar_cancel','calendar_retry','scheduler_config','scheduler_tick','creative_save','creative_plan','generation_plan','generation_providers','generation_save','generation_approve','generation_run','generation_poll','take_select','creative_assemble','delivery_channels','delivery_bind','delivery_prepare','delivery_approve','delivery_submit','delivery_reconcile'):
        parser.error('Unsupported action')
    payload = json.loads(Path(args.file).read_text()) if args.file else {}
    data = json.dumps(payload, allow_nan=False).encode()
    headers['Content-Type'] = 'application/json'
    path = '/api/' + args.target
req = Request(url + path, headers=headers, data=data)
with urlopen(req, timeout=45) as response:
    print(response.read().decode())
