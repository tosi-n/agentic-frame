# agentic-frame

Installable media-production skills for coding agents.

The repo ships these media skills:

- `daily-content` — coordinate evidence-backed daily content, existing production skills, available publishing connectors, and owned performance feedback
- `watch` — understand local/public videos with timestamped frames, captions or speech through Stimulir, plus Browser Use webpage inspection ([setup](skills/watch/references/setup.md))
- `video-edit` — transcript-first video editing powered by HybrIE, with `ffmpeg` for deterministic rendering
- `animate-manim` — Manim overlay rendering used by `video-edit` when an edit needs motion graphics
- `clip-capture` — bare-bone screen/webcam/mic recording and trim, `ffmpeg` only, no server or cloud dependency
- `video-audio-analysis` — transcript + visual scene analysis for a video/audio file already on disk or in remote storage; hosted-capable, no live-hardware dependency
- `evidence-clip` — extract a sub-range as a standalone artifact with chain-of-custody, plus optional de-identification (real hosted transcript-PII scrub; media redaction is agent-directed, not automatic — see the skill's `SKILL.md`)
- `static-ads` — develop ad concepts with Stimulir image models and optional Dreamina Canvas iteration
- `ugc-video` — produce vertical presenter video with Stimulir media models and optional Dreamina Seedance 2.5
- `tesseract-motion` — create editable motion graphics with the Tesseract CLI and Stimulir-sourced media
- `post-to-video` — turn a social post into an editable Tesseract video with supplied or Stimulir-generated music
- `media-generate` — use ready scoped Stimulir Qwen speech, ACE-Step or Stable Audio music, and LTX video workers

`daily-content` includes a [local Content Studio](skills/daily-content/references/local-studio.md) for identity research, user-approved organic and Meta ad searches, playable reference cards and production jobs. It supports companies, products, brands and individual creators; goals and campaign history stay in the project's own context. Its optional research companion is [`content-trend-research`](https://github.com/stimulir/managed-skills/tree/main/skills/content-trend-research), a separate managed-skills package for Treg-first post discovery and tracking. Install both packages from reviewed revisions. Publishing connectors and a recurring runner must be configured separately.

The four marketing skills adapt the MIT-licensed [source marketing-skills](https://github.com/graphed-inc/marketing-skills). Their upstream license files are kept in the skill directories. Stimulir is the primary media source: Console image and speech gateways plus ready scoped HybrIE audio and video deployments. Available models depend on the live catalog, grants, and deployment state. A separately installed and authenticated `dreamina-canvas-cli` skill supplements `ugc-video`, `static-ads`, and `tesseract-motion` for Canvas and reference workflows. It is not bundled here. Reference voice cloning is available through a ready, scoped Stimulir Qwen3-TTS native worker, not the public Console TTS route.

For these media skills, read [access and setup](./skills/media-generate/references/access.md) and run the included preflight for the paths used by the task. The static ad generator and scoped native media client are included; Tesseract has its own pinned CLI installer guide. UGC orchestrates those helpers and the existing video editing skills. Dreamina Canvas has a separate CLI and skill installation and login.

The setup guide also points to the existing FFmpeg installer and separate Stimulir CLI `connect` instructions. Stimulir image models are the default for generated stills; a user can explicitly choose Codex image generation when the skill runs in a Codex host that exposes that capability.

`watch` adapts the MIT-licensed [claude-video](https://github.com/bradautomates/claude-video) skill. It produces durable frame/transcript evidence and timestamped answers, uses Stimulir for all inference, and opens an isolated Browser Use browser for public webpage inspection. It does not replace the existing HybrIE analysis/editing helpers. See [limits and failure handling](skills/watch/references/operation.md); sparse frame sampling cannot establish every event in a video.

## Install

### `npx skills add`

```bash
npx skills add tosi-n/agentic-frame
```

For video understanding, install the `watch` skill, then follow its [setup guide](skills/watch/references/setup.md). From that installed directory, `uv sync --extra browser` installs its Python dependencies; FFmpeg and a local Chromium/Chrome executable are required separately. Bind the intended Stimulir workspace key and capable model IDs before analysis.

After the skill files are installed, bootstrap dependencies per skill from the
installed skill directory itself:

```bash
cd ~/.claude/skills/video-edit      # or ~/.codex/skills/video-edit
uv sync

cd ~/.claude/skills/animate-manim   # or ~/.codex/skills/animate-manim
uv sync
```

`animate-manim` also needs the system dependencies in
[`skills/animate-manim/install.md`](./skills/animate-manim/install.md), most
notably LaTeX for `MathTex`.

`clip-capture` needs no `uv sync` for runtime use — its helpers are pure
standard library, only `ffmpeg` on `PATH`. See
[`skills/clip-capture/install.md`](./skills/clip-capture/install.md) for the
one-time macOS Screen Recording permission grant.

```bash
cd ~/.claude/skills/video-audio-analysis
uv sync  # installs httpx

cd ~/.claude/skills/evidence-clip
uv sync  # installs httpx
```

`evidence-clip` also needs network access to a Stimulir gateway endpoint and
a `STIMULIR_API_KEY` for its transcript de-identification step — see
[`skills/evidence-clip/install.md`](./skills/evidence-clip/install.md).

### Local clone + symlink

```bash
git clone https://github.com/tosi-n/agentic-frame.git ~/Developer/agentic-frame

cd ~/Developer/agentic-frame/skills/video-edit
uv sync

cd ~/Developer/agentic-frame/skills/animate-manim
uv sync

cd ~/Developer/agentic-frame/skills/video-audio-analysis
uv sync

cd ~/Developer/agentic-frame/skills/evidence-clip
uv sync
```

Then point your host at the skill directories you want:

```bash
ln -s ~/Developer/agentic-frame/skills/video-edit ~/.codex/skills/video-edit
ln -s ~/Developer/agentic-frame/skills/animate-manim ~/.codex/skills/animate-manim
ln -s ~/Developer/agentic-frame/skills/clip-capture ~/.codex/skills/clip-capture
ln -s ~/Developer/agentic-frame/skills/video-audio-analysis ~/.codex/skills/video-audio-analysis
ln -s ~/Developer/agentic-frame/skills/evidence-clip ~/.codex/skills/evidence-clip
```

Or for Claude Code:

```bash
ln -s ~/Developer/agentic-frame/skills/video-edit ~/.claude/skills/video-edit
ln -s ~/Developer/agentic-frame/skills/animate-manim ~/.claude/skills/animate-manim
ln -s ~/Developer/agentic-frame/skills/clip-capture ~/.claude/skills/clip-capture
ln -s ~/Developer/agentic-frame/skills/video-audio-analysis ~/.claude/skills/video-audio-analysis
ln -s ~/Developer/agentic-frame/skills/evidence-clip ~/.claude/skills/evidence-clip
```

## Repo layout

```text
agentic-frame/
├── .codex-plugin/
├── .claude-plugin/
└── skills/
    ├── video-edit/
    │   ├── SKILL.md
    │   ├── README.md
    │   ├── install.md
    │   ├── pyproject.toml
    │   └── helpers/
    ├── animate-manim/
    │   ├── SKILL.md
    │   ├── README.md
    │   ├── install.md
    │   ├── pyproject.toml
    │   ├── references/
    │   └── scripts/
    ├── clip-capture/
    │   ├── SKILL.md
    │   ├── README.md
    │   ├── install.md
    │   ├── pyproject.toml
    │   └── helpers/
    ├── video-audio-analysis/
    │   ├── SKILL.md
    │   ├── README.md
    │   ├── install.md
    │   ├── pyproject.toml
    │   └── helpers/
    └── evidence-clip/
        ├── SKILL.md
        ├── README.md
        ├── install.md
        ├── pyproject.toml
        └── helpers/
```

Each skill owns its own `pyproject.toml`. There is intentionally no repo-root
`uv sync` entrypoint.

### Organic growth workflow

`daily-content` includes a Growth workspace for conversation opportunities, versioned voice, reviewed posts/threads/replies and evidence-backed owned outcomes. `brand-voice` learns from approved workspace samples. Pair with `social-engagement-intelligence`, `experiment-feedback` and `analytics-dashboard` from managed-skills. The UI and chat bridge share durable state; copy approval does not publish. See [growth workflow](skills/daily-content/references/growth-workflow.md).

### Visual content packages (0.8.0)

Useful-content drafts now offer **Create visuals**. Existing frontend-design,
HyperFrames and other installed production skills render original assets; Studio
previews them beside the saved caption with source ZIP, alt text and inspection
notes. Approval checks caption revision and asset hashes. Edits require another
render/review. FFmpeg (`ffprobe`) is required to validate media dimensions.
No platform or brand is hardcoded. See [visual workflow](skills/daily-content/references/visual-content.md).

## Calendar and directed AI production

Version 0.10 adds `content-calendar` and `creative-production`, with Calendar and AI projects in Content Studio. Install managed `content-delivery` alongside `daily-content` for native Treg generation and Postiz scheduling. Existing brands, drafts, analytics and visual packages are preserved.

Plan references, continuity sheets and timed shots; approve a priced generation plan, inspect local takes, select segments and assemble through existing editing skills. Calendar preparation runs through the agent worker or chat handoff. The optional local scheduler starts paused and needs a running Studio. Hosted publishing requires a connected Postiz channel, an account binding and approval of exact copy, media, destination and time. A calendar date alone never publishes.

See [the workflow contract](skills/daily-content/references/calendar-production.md) for UI/agent actions, durable task IDs, recovery and deployment dependencies.

Reference-led production (0.11.0): brand-local image libraries, reusable characters/products, inspected native image bindings, immutable input evidence and continuity-reviewed takes. Install matching Agentic Frame and managed-skills releases.
