# Setup

Requires Python 3.11+, FFmpeg and FFprobe on PATH. Install FFmpeg using the platform's maintained package manager (for example `brew install ffmpeg` on macOS or `apt-get install ffmpeg` on Debian). Browser Use needs a local Chrome/Chromium executable. It always launches a new profile; no existing browser account is used.

For YouTube sources, also install Deno 2.3+ on PATH. The Python dependency includes yt-dlp's matching EJS challenge scripts via its `default` extra; no runtime script-download option is enabled. See the [official yt-dlp EJS setup guide](https://github.com/yt-dlp/yt-dlp/wiki/EJS). Sites can still block automated access; use a direct public file or authorized local copy when that happens.

From the installed `watch` directory:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install '.[browser]'
python scripts/setup.py
```

Alternatively use `uv sync --extra browser`. For just direct video/local file analysis, omit the browser extra. Browser Use is pinned to 1.0.12 because its browser API changed substantially in 1.0; the adapter uses its Browser class and bundled browser-harness helpers for fixed page reads, not a Browser Use Agent or model-generated Python. No Browser Use Cloud subscription/key is required. `browse.py --executable /path/to/chromium` selects a binary, never a profile. Public destinations are required by default. `--allow-private` is only for trusted local development pages and disables that boundary for the run.

Bind these process environment settings through the normal workspace credential mechanism:

| Setting | Purpose |
|---|---|
| `STIMULIR_API_KEY` | Required for inference; never put it in the prompt, report, or shell history |
| `STIMULIR_API_BASE` | Default `https://api.stimulir.com`; accepts the origin or `/api/v1/inference` prefix |
| `STIMULIR_PROJECT_ID` | Optional workspace project header, forwarded on all inference requests |
| `WATCH_VISION_MODEL` | Enabled image+text chat model used for frame analysis and synthesis |
| `WATCH_TRANSCRIPTION_MODEL` | Enabled audio transcription model, used only if captions are unavailable |
| `WATCH_BROWSER_MODEL` | Enabled text chat model for interpreting Browser Use page evidence |

Run `python scripts/setup.py --list-models` to list the gateway's IDs. Select models with the relevant capabilities and grants; the list does not guarantee that a worker is ready. There are deliberately no hardcoded model defaults or provider fallback. The helper does not read `.env` files or discover credentials in other projects. `--extract-only` needs no inference key.

Gateway routes: `GET /api/v1/inference/models`, `POST /api/v1/inference/chat/completions`, and multipart `POST /api/v1/inference/audio/transcriptions`. Speech uses `response_format=json` and optional language, compatible with Stimulir's managed Whisper route. When no segment timestamps are returned, reports clearly label chunk-level timing.

HTTPS is required, except loopback HTTP for development fixtures. Proxy environment settings are not inherited by inference clients. There is no automatic paid retry or switch to another provider. Fix access/model readiness and explicitly rerun after an inference failure.

For testing:

```bash
python -m pip install '.[browser,test]'
pytest -q
ruff check scripts tests
```

Tests use real FFmpeg media, a local controlled gateway, and real Chromium. Set `WATCH_TEST_CHROMIUM` if Chromium is not at `/usr/bin/chromium`; no live provider key is required. Tests do not validate the quality or readiness of a particular live Stimulir model.
