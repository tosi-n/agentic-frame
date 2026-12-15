"""Small process helpers, adapted from claude-video (see LICENSE.upstream)."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# Media decoders may only open local media, never a playlist that fetches URLs.
INPUT_ARGS = [
    "-protocol_whitelist",
    "file,pipe",
    "-format_whitelist",
    "mov,matroska,webm,avi,flv,asf,mpegts,mpeg,ogg,wav,mp3,aac,flac",
]


def configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass


def public_url(value: str) -> str:
    """Artifact provenance omits credentials, signed queries and fragments."""
    parts = urlsplit(value)
    host = parts.hostname or ""
    if ":" in host:
        host = "[" + host + "]"
    try:
        port = parts.port
    except ValueError:
        port = None
    # Preserve common public content/navigation IDs; omit unknown/signed parameters.
    public_keys = {
        "v",
        "t",
        "id",
        "video",
        "video_id",
        "clip",
        "clip_id",
        "page",
        "p",
        "q",
        "query",
        "search",
        "lang",
        "start",
        "end",
    }
    query = urlencode(
        [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k.lower() in public_keys]
    )
    return urlunsplit((parts.scheme, host + (f":{port}" if port else ""), parts.path, query, ""))


def diagnostic(value, limit=600):
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    value = str(value or "")
    for name in ("STIMULIR_API_KEY",):
        secret = os.getenv(name)
        if secret:
            value = value.replace(secret, "[redacted]")
    value = re.sub(r"https?://[^\s\x1b]+", lambda m: public_url(m[0]), value)
    return value.strip()[-limit:]


def process_env():
    # Media subprocesses do not need any inference credentials or inherited proxy.
    return {
        k: v
        for k, v in os.environ.items()
        if not any(s in k.upper() for s in ("KEY", "TOKEN", "SECRET", "PASSWORD", "PROXY"))
    }


def run_text(cmd: list[str], **kwargs):
    kwargs.setdefault("timeout", 300)
    kwargs.setdefault("env", process_env())
    try:
        return subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", **kwargs)
    except subprocess.TimeoutExpired:
        raise SystemExit(f"{cmd[0]} timed out. Use a shorter interval or a smaller local video.") from None
    except OSError:
        raise SystemExit(f"Cannot run {cmd[0]}. Check that it is installed and executable.") from None
