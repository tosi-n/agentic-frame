"""Explicit shared connection configuration; never search unrelated credential stores."""
import json
import os
from pathlib import Path


def configure_treg(token_file=None, config_file=None):
    if os.environ.get('TREG_TOKEN','').strip(): return 'environment'
    config = Path(config_file).expanduser() if config_file else Path.home()/'.config/content-studio/connections.json'
    if token_file is None and config.is_file():
        settings=json.loads(config.read_text())
        token_file=settings.get('treg_token_file')
    if not token_file: return 'missing'
    path=Path(token_file).expanduser()
    if not path.is_absolute(): raise ValueError('Treg credential path must be absolute')
    if path.stat().st_mode & 0o077: raise ValueError('Treg credential file must be private (chmod 600)')
    raw=path.read_text().strip()
    value=json.loads(raw).get('token') if raw.startswith('{') else raw
    if not isinstance(value,str) or not value.strip(): raise ValueError('Selected Treg credential file has no token')
    os.environ['TREG_TOKEN']=value.strip()
    return 'configured_file'
