# Operation and limits

The workflow probes the video, samples frames throughout the selected interval, obtains captions or transcribes audio, describes frame batches through Stimulir, and synthesizes an answer from that evidence. Browser Use webpage inspection is a separate bounded step; the calling agent follows observed links as needed.

| Resource | Bound |
|---|---|
| Local or completed downloaded media | 512 MiB per video |
| Selected video interval | At most 60 minutes; narrow with `--start` / `--end` |
| Frames | 24 by default, 1–64 total including requested timestamps; at most 2 per second |
| Frame resolution | Width 768 by default, configurable 128–1536; aspect ratio preserved, height capped at 1536 |
| Visual calls | Six frames per call, then one synthesis call |
| Captions | At most 5 MiB; matching local WebVTT supported |
| Speech | Mono 16 kHz PCM in chunks up to 120 seconds; no ASR calls when usable captions exist |
| Transcript synthesis | 12,000-character excerpts, up to 240,000 characters; full transcript retained |
| Process deadlines | Media commands 300 seconds, probing 30 seconds, browser inspection 110 seconds |
| Inference timeout | 120 seconds per request; no automatic provider retry |

The downloaded file cap is checked both by yt-dlp and after completion. Unknown-size streams or separate audio/video tracks may temporarily exceed it before completion; it is not a filesystem quota. yt-dlp is restricted to one video, ignores inherited configs/plugins/cookies, and downloads up to 720p when available. Live streams, playlists, authenticated sources and DRM are unsupported. Some sites require additional JavaScript runtimes or block downloads; use a direct public media URL or local file. No cookie extraction is provided.

Sampling uses real decoded frame timestamps rather than nominal output frame numbers, including focused ranges and nonzero source PTS. Multi-stream videos use the default non-cover-art video stream, or the first non-cover-art video stream if none is default; metadata and extraction use the same stream. Frames are sparse; subtle changes, brief events and motion may be missed. Narrow the interval and increase the frame budget when the question needs more detail. Audio transcriptions may be wrong; empty ASR output is reported as “no speech returned,” not proof that the recording is silent. Caption coverage and translations may differ from the spoken track; inspect provenance.

Each unique `watch-*` directory contains:

- `report.json`: status, source, selected range, metadata, portable frame paths, transcript, visual notes, answer, gaps, warnings, provider-reported token counts when supplied, including failed/truncated inference calls; these are not a billing or allowance ledger.
- `report.md`: generated answer plus explicit evidence limitations.
- `transcript.json` / `transcript.txt`: full available timestamped speech/captions, including when final synthesis fails.
- `frames/`: sampled JPEGs; no downloaded source video or temporary WAV files are retained.

Source URL credentials, fragments and unknown query parameters are omitted from artifacts. Common public video/navigation parameters (such as `id`, `video_id`, `v`, `t`, `page` and `q`) are retained. Browser links changed by redaction are marked `usable: false`; do not navigate to these altered links. Request a direct public link or local file instead. Webpage text and transcripts are user data and can contain sensitive information; URL redaction is not general content anonymization. The browser reader returns observed DOM links and text only, runs no model-written code, and receives no Stimulir credentials. It uses Browser Use's browser and browser-harness transport, not its autonomous Agent. Browser navigation is restricted to the requested domain, and private destinations and returned links are rejected by default; `--allow-private` is an explicit trusted-development override. This does not isolate all network requests made by page JavaScript. It is a local skill, not a sandboxed multi-tenant media ingestion service.

A complete watch requires `WATCH_VISION_MODEL`. If speech processing fails, a visual-only answer may be returned as `partial`; if all usable evidence or final synthesis fails, status is `failed` and the CLI exits 1. A partial answer exits 0 but includes gaps. Always read the status and limitations before presenting the result.
