#!/usr/bin/env python3
"""Read-only dependency and gateway checks; never searches for credentials."""

import argparse
import importlib.util
import json
import os
import shutil
import sys

from gateway import Gateway, GatewayError


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--list-models", action="store_true", help="Query the intended Stimulir workspace model catalog."
    )
    args = p.parse_args()
    report = {
        "python_supported": sys.version_info >= (3, 11),
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "ffprobe": bool(shutil.which("ffprobe")),
        "yt_dlp": bool(shutil.which("yt-dlp")),
        "browser_use": importlib.util.find_spec("browser_use") is not None,
        "gateway_key_bound": bool(os.getenv("STIMULIR_API_KEY")),
        "models_configured": {
            k: bool(os.getenv(k))
            for k in ["WATCH_VISION_MODEL", "WATCH_TRANSCRIPTION_MODEL", "WATCH_BROWSER_MODEL"]
        },
    }
    gateway = None
    try:
        if args.list_models:
            gateway = Gateway()
            data = gateway.request("GET", "/models")
            report["available_model_ids"] = [
                r["id"] for r in data.get("data", []) if isinstance(r, dict) and isinstance(r.get("id"), str)
            ]
        print(json.dumps(report, indent=2))
        return 0 if all(report[k] for k in ("python_supported", "ffmpeg", "ffprobe", "yt_dlp")) else 1
    except GatewayError as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    finally:
        if gateway:
            gateway.close()


if __name__ == "__main__":
    sys.exit(main())
