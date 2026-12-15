"""Fixed read-only Browser Use operations in a credential-free child process."""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

# Before optional imports: never load another project's dotenv or send telemetry.
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["ANONYMIZED_TELEMETRY"] = "false"
os.environ["DO_NOT_TRACK"] = "1"
os.environ["BROWSER_USE_LOGGING_LEVEL"] = "critical"
os.environ["BH_AGENT_WORKSPACE"] = str(Path.cwd())

SNAPSHOT = r"""(() => ({
  url: location.href, title: document.title,
  text: (document.body?.innerText || '').slice(0, 16000),
  links: [...document.querySelectorAll('video, video source, iframe'), ...document.querySelectorAll('a[href]')]
    .slice(0, 200).map(e => ({
      kind: e.tagName.toLowerCase(),
      url: e.currentSrc || e.src || e.href || '',
      text: (e.textContent || e.title || '').trim().slice(0, 160)
    }))
}))()"""


async def inspect_page(url, executable=None, allow_private=False):
    from browser_use import Browser

    # Explicit chromium creates a new profile. Never attach to an existing browser.
    browser = Browser(
        "chromium",
        headless=True,
        user_data_dir=Path.cwd() / "profile",
        executable_path=executable,
        keep_alive=False,
        allowed_domains=[urlsplit(url).hostname],
        block_ip_addresses=not allow_private,
    )
    try:
        env = await browser.start()
        os.environ.update(env)
        from browser_harness import helpers

        await asyncio.to_thread(helpers.goto_url, url)
        await asyncio.to_thread(helpers.wait_for_load, timeout=15)
        # Give client-rendered pages a bounded opportunity to populate.
        deadline = time.monotonic() + 5
        snapshot = {}
        while time.monotonic() < deadline:
            snapshot = await asyncio.to_thread(helpers.js, SNAPSHOT)
            await asyncio.sleep(0.25)
        if not isinstance(snapshot, dict) or "url" not in snapshot:
            raise RuntimeError("No readable page evidence was returned.")
        return snapshot
    finally:
        await browser.stop()


def main():
    try:
        request = json.loads(sys.stdin.read())
        # Library progress output must not corrupt the one JSON result.
        with contextlib.redirect_stdout(sys.stderr):
            result = asyncio.run(
                asyncio.wait_for(inspect_page(request["url"], request.get("executable"), request.get("allow_private", False)), 90)
            )
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception:
        print(
            json.dumps(
                {"error": "Browser Use could not inspect the page. Check Chromium and public page access."}
            )
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
