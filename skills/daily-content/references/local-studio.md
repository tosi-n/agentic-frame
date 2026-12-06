# Local Content Studio

Use the bundled `studio/server.py` when the user wants a HyperFrames-like local UI for research, reference review and production. It serves the same workspace in Chrome or Codex's browser. The UI supports companies, products, brands, creators, founders and entrepreneurs. Context belongs in `--data`, never in either skill source.

## Install the matching skill versions

This feature spans three packages from two repositories: Agentic Frame `daily-content`, and managed `content-trend-research` plus `competitor-ad-research`. Update them together; old managed packages lack the runtime helper. Keep campaign data outside the installed skill directories. Production engines remain separate installed skills.

For a release-candidate bundle, extract it and run directly with explicit paths before replacing installed skills. Copy each package directory into the Codex skill location you use (`~/.agents/skills` or `~/.codex/skills`), preserving a backup of any existing package first. Start a fresh Codex chat after installation so new skill instructions load. Never copy workspace data, credentials, approvals or job artifacts into a skill package.

For Stimulir deployment, import both managed packages at the reviewed Git commit and republish the selected agent version. Git merge alone does not update pinned deployed skill versions or grant AdRadar/Treg access. The localhost UI runs on the laptop; it is not a deployed Compute HTTP service.

## Start

Requires Python 3.11+, the updated managed `content-trend-research` package, the updated `competitor-ad-research` package for the Meta ads shelf, and optionally an authenticated Codex CLI. No frontend build step or pip dependencies. Use a task-specific directory in the user's marketing workspace. Reuse an existing running instance/data directory instead of creating disconnected campaigns.

```bash
python3 <daily-content>/studio/server.py \
  --data <project>/marketing/organic-studio \
  --research-skill <managed-skills>/skills/content-trend-research \
  --enable-agent
```

Open `http://127.0.0.1:4318` in the requested browser. `--port` changes the port. `--codex` selects the installed executable. The server binds only loopback and permits one writer per data directory. Stop with Ctrl-C. It persists `studio.json`, approvals, runs and job artifacts in the project directory. Exclude these project files from public Git unless explicitly reviewed for publishing.

The research package is a real runtime dependency, not copied code: pass its path explicitly or install its updated version at `~/.agents/skills/content-trend-research`. Missing package fails clearly. Do not silently use an older workflow-only package without `helpers/library.py`.

Treg credentials use the server's `TREG_TOKEN` environment, explicit `--treg-token-file /absolute/private-file`, or a user-configured shared `~/.config/content-studio/connections.json` containing `{"treg_token_file":"/absolute/private-file"}`. The private file may contain a plain token or a JSON `token` field and must have mode 600. Environment takes precedence. This explicit shared configuration works for every brand/person workspace; never embed a pilot path in skill code. The browser never receives them, and worker subprocesses have that variable removed. Do not read unrelated credential files. The server's catalog-only bridge lets planning agents inspect schemas/prices without obtaining the token. If this host has only a Treg MCP grant, collect in that authorized host and import the normalized library instead; MCP access is not an implicit server token. No automatic installation or OAuth flow occurs.

## Working flow

1. Enter name/site/social URLs and any known goals or constraints. **Research from my links** invokes a local Codex job to propose a sourced brief. Observed/inferred/unknown/user evidence appears below the editable brief.
2. **Prepare a search plan** invokes the agent to inspect actual Treg capabilities and propose exact queries, limits, price ceilings and response mappings. Review/edit the brief and plan. Edits invalidate prior approval.
3. **Approve this search**, then **Run approved search**. Approval covers one exact revision and one bounded run. The server, not the agent, executes those read-only Treg GET/POST requests, saves receipts and imports normalized observations. Missing connection, unsupported methods, uncertain charges and provider errors remain visible.
4. Filter organic/unknown-distribution posts by category, industry, brand segment, platform, publisher and format; search hooks/accounts; sort by views, creator multiple or measured growth. The Organic shelf excludes paid posts. The Meta ads shelf displays AdRadar records with advertiser/country/activity filters and days-since-start sorting. Saved combines both types without mixing their metrics. Provider search results are not exhaustive. First snapshots often have no proven momentum.
5. **Analyze fit** adds brief-specific classification and adaptation reasoning without changing observed metrics. Select/save references. Click **Adapt for me**, choose an installed production skill and give original direction. Choose **Current Codex chat** to create a `produce` handoff and copy its prompt (works without `--enable-agent`), or the local Codex worker. Codex executes that skill and returns checked artifacts, or names missing capture/generation dependencies. This uses normal workspace-write sandboxing, never an approval bypass flag.
6. Review playable artifacts in Production, download the draft/source bundle, or request a revision. Publishing is outside this studio. Existing `daily-content` distribution rules still apply.

This is a local single-user studio, not a hosted multi-tenant service. It does not start recurring searches. Refreshes require a fresh reviewed plan/run, and recurring execution requires separately authorized scheduler integration. The agent runtime may use model credits; availability/authentication is checked on actual job execution. No LLM provider is bundled.

## Operate from the current Codex chat

The UI and Codex share the server's state. Use `studio/bridge.py` rather than editing `studio.json` behind the running server. The bridge reads the local session credential from `.runtime.json` but never prints it. Read state, explain findings in the chat, then make the authorized change through the bridge:

```bash
python3 <daily-content>/studio/bridge.py --runtime <data>/.runtime.json state
python3 <daily-content>/studio/bridge.py --runtime <data>/.runtime.json send plan --file plan-payload.json
python3 <daily-content>/studio/bridge.py --runtime <data>/.runtime.json send approve
python3 <daily-content>/studio/bridge.py --runtime <data>/.runtime.json send search
```

`send approve` is permitted only after the user approves the exact current search in the UI or chat. Show its scope and price ceiling first; do not treat a request to explain findings as approval. `send` supports `brief`, `plan`, `import`, `save`, `research`, `prepare`, `analyze`, `produce` using the same JSON payloads and checks as the UI. `brief` expects `{brief: ...}`, `plan` expects `{plan: ...}`, `import` expects `{posts: [...]}`, `save` expects `{id, saved}`. No command accepts shell code or publishes content.

To do the work in the current Codex chat instead of spawning a separate CLI worker, send `handoff` with `{kind: "research|prepare|prepare_ads|collect_ads|analyze|produce", ...}`. For production include `ids` (source post IDs), installed `route`, and original `instructions`. The server returns a job ID/directory, writes `input.json` and `prompt.txt`, and the UI shows that Codex is working. Read those files and execute the appropriate existing skills here. Then send `complete` with `{id, result}` using `studio/agent-contract.md`. Result files must exist inside that job's directory. The server validates results and displays artifacts. Missing dependencies can be completed as `needs_input`/`blocked` with a precise summary; don't leave an abandoned job running.

This chat-driven handoff works even without `--enable-agent`; that flag is required only for UI buttons that start a separate Codex CLI job. Both paths use the same brief, approvals, research, source IDs and production queue. Chat explanations remain in the chat; durable findings belong in the result/brief so the UI can show them.

Organic discovery uses Treg. Meta ad research uses the managed `competitor-ad-research` package and its granted `adradar_collect` tool. In Search plan → Meta ads, research or enter a verified advertiser/page ID, country, collection depth and goal; save and approve it before collection. The corresponding bridge actions are `ad_plan` (`{plan: ...}`), `approve_ads`, `collect_ads` and `prepare_ads`. A chat `handoff` with `kind: collect_ads` consumes the same exact approval and returns the approved scope; `complete` accepts the actual connector result as `result.adradar_result`. The local worker reports missing grants instead of installing a scraper or pretending to be connected. `--ads-skill` selects the package location; default is the sibling of the research package. Installing skills alone does not grant the connector.

## Import / export

Import accepts an actual `adradar_collect` result directly (`{adradar: result}` via the bridge), or a unified `{posts: [...], ads: [...]}` export. It also accepts `{ "posts": [...] }` using the normalized card contract in the managed skill's `references/organic-studio.md`; it also accepts a top-level posts array. Export preserves brief, plan, cards, snapshots and run summaries. Import never restores approval. A `trend-report.json` is not silently treated as a gallery manifest: project its sources/opportunities/snapshots into the explicit card contract first, preserving IDs/provenance. The local agent contract at `studio/agent-contract.md` defines research/plan/analyze/produce results.

## Verification

```bash
python3 -m unittest discover -s <daily-content>/studio/tests -v
```

Set `CONTENT_TREND_SKILL` to a different research package checkout for the tests. Tests use synthetic fixtures and mocked transports/processes, never paid calls. Browser-check the empty state and a separate test workspace with imported fixture cards, filters, playback fallback, approval invalidation and preview/download. Live Treg and production jobs must be reported separately from mocked integration tests.


## Content breakdowns and library intelligence

Open a reference and choose **Analyze content**, or select up to ten references and use the selection bar. Supply available local clip/caption paths or evidence instructions. Choose a local Codex worker, or **Current Codex chat** to create a handoff and copy its prompt. Both write the same validated `analyses` result. `bridge.py send handoff` accepts `{kind:"analyze_content",ids:[...],instructions:"..."}`; the matching direct worker action is `analyze_content`.

The media helper `studio/prepare_media.py INPUT --out JOB/media --transcript-json CAPTIONS.json` uses local FFmpeg/ffprobe to capture opening frames and a bounded sample across the clip. Inputs are local files up to 500 MB and ten minutes. It does not resolve social URLs or infer frame content. Use actual granted media/caption sources first. Without captions it records a gap. `--approve-stimulir-stt` makes one official `stimulir voice stt` call on temporary audio; use only after the user approves that exact provider/model/cost proposal in chat. It never stores audio or reads credential files. Automatic studio jobs have a zero paid-call budget. CLI plain transcripts remain untimed. Timestamped HybrIE transcription and vision use the existing video-audio-analysis skill and its actual ready runtime, with separately authorized inference.

Breakdowns show evidence-tagged hooks, spoken opening, opening visuals, caption, format, CTA, beats, searchable transcript, performance hypotheses and original adaptation scripts. Missing evidence stays unknown. Returned local video artifacts enable beat seeking; native platform embeds keep their own controls. Adaptation receives the full breakdown and brief identity; scripts from an older brief are flagged and not automatically prefilled.

**Watch creator**, **Unseen**, **Added today (UTC)** and **Watched creators** use persistent local state. Added today means first registration in this studio, not publication date. Watching does not schedule or run a collection; the watchlist is included in the next search-planning job and every collection still needs approval. Account-size filters use evidenced `creator_followers`; absent counts remain unknown. Format groups count distinct platform/account pairs, separate ads from organic references, and report only the measured subset above baseline. They are inferred groupings, not proof that a format caused growth. Category ranks require at least five comparable references (same platform, category, provider and metric definition, age 2–45 days, observations in the past 24 hours); they explicitly rank the collected sample, never the whole platform.

Breakdowns are stored separately from metric cards, survive collection refreshes, and can be exported/imported alongside references. Job artifacts remain project-local; exporting a manifest does not transfer media files. An imported breakdown without its original job can still be read, but cannot seek unavailable local media. Recurring refreshes remain a separately authorized automation, not a hidden background service.


## Named saved lists

Use the star on a card or the Save control in its detail view to choose one or more named lists, create a list, or save without a list. The Saved list selector opens All saved or one named group across organic and ad references. Manage lists creates, renames and deletes groups; deleting a group keeps references saved. Remove from all saved clears all group memberships for that reference. Existing ungrouped saves remain in All saved.

Lists persist in the workspace and travel in research exports as `saved_lists` objects with `id`, `name` and `reference_ids`. Import merges memberships for matching IDs/names and rejects conflicting names or unknown references; it never imports approvals. Re-collecting a reference preserves its memberships.

From Codex, `bridge.py send saved_list` accepts `{operation:"create",name:"Product demos"}`, `{operation:"rename",id:"...",name:"..."}` or `{operation:"delete",id:"..."}`. Read state for list IDs. `send save` accepts `{id:"reference-id",saved:true,list_ids:["list-id"]}` to replace memberships. Omit `list_ids` to retain existing memberships; `saved:false` always clears memberships. List changes do not authorize searches, generation or publishing.


## Multi-source Discovery (0.4.0)

Use matching daily-content and content-trend-research 0.4.0 runtimes. Discovery now includes X, LinkedIn, YouTube, GitHub, explicit web references, and direct video/HLS alongside Instagram/TikTok and Meta ads. Import through the same bridge `import` action; read the managed package's extended source contract for exact schema. All references support saved lists, selection, Analyze content and Adapt. Both worker and current-chat handoffs retain full provenance, media checks, gaps and any existing breakdown.

GitHub/code and web records are evidence sources, not social videos. Timed beats, spoken openings and visual claims require actual media/transcript/frame evidence; source implementation or a manifest check is insufficient. Report partial analysis/needs_input with exact missing access or clip requirements. Do not assume historical implementation is the current production experience. Missing timestamps/metrics are unknown. Source-only pattern groups stay distinct from organic/post groups.

The UI keeps original source links visible. Instagram/TikTok retain native embeds; YouTube uses the official iframe player after a click. X/LinkedIn/web/code use an explicit no-inline-player fallback unless evidenced media was supplied. Direct images/MP4/WebM use native browser media; HLS is attempted only if the browser reports native support. Missing/unsupported/expired media shows a precise fallback without generating transcripts. Playback verification is evidence attached to a check, not a guarantee that a remote asset still works. No server URL fetch/proxy, generic iframe embedding or automatic media download occurs.

Player references: https://developers.google.com/youtube/player_parameters and https://developer.mozilla.org/en-US/docs/Web/API/HTMLMediaElement/canPlayType .

## Treg preflight and evidence collection (0.6.0)

After starting any new workspace, read /api/state and verify connections.treg before promising live collection. A CLI login is not a Studio server connection. If missing, use the user's explicitly configured shared connection or supplied token-file path; do not search unrelated credential stores or copy tokens into projects. Restart with that configuration and use the catalog bridge to verify access. Workers cannot collect directly.

`bridge.py ... catalog-search "social posts by author"` discovers capabilities without paid calls. `catalog ENDPOINT_ID` returns the full current schema, routing contract and prices plus access information. Previously it returned access alone. Plan queries/bodies and response mappings from that evidence.

Choose raw evidence mode for provider-native routed responses when a normalized mapping is not known. Collection writes raw receipts and durable `collection_evidence` descriptors with purpose, query/body, items path and review limits. Growth jobs receive these descriptors, inspect receipts, and derive voice/conversations without another provider call. Unknown schemas, pending operations, incomplete upstream results and uncertain charges remain explicit gaps. Gallery normalization is separate: inspect the receipt first, then import sourced canonical cards with real field mappings.

## One Studio, several brands

Start `server.py --data /absolute/workspace --multi-brand --brand 'Business=/absolute/existing-business-studio' --brand 'Personal=/absolute/existing-personal-studio'` with the usual installed research skill and optional worker flags. Stop the old servers first: each brand keeps its own directory lock, data, job history and approvals. Registration reuses existing directories rather than copying or relabeling their content. The workspace persists `brands.json`; later starts need only `--data` and `--multi-brand`. Never register the workspace root itself as a brand.

The header switches brands or shows an All brands summary. Brand selection is per browser request, not a mutable global server setting. Writes, jobs, artifacts and completion are resolved against that brand. Use its `.runtime.json` with `bridge.py`, or pass `--brand ID` with the workspace runtime. Cross-brand sharing is explicit; source approvals are not transferred. Share reference copies, then reassess fit for the destination. Adaptation creates a linked unapproved draft using the destination's voice.

Account metadata is saved per brand (platform, handle, public profile URL); it does not connect providers. Shared campaign IDs connect variants while their approvals and outcomes stay separate. Useful content and Profile review tabs expose the same contracts available directly to agent chats. Discovery thresholds do not collect data or schedule refreshes. Export is a per-brand research artifact, not a complete workspace backup; back up registered directories and brands.json for full restoration.

Version 0.7 requires the companion managed `content-trend-research` from managed-skills 0.7.0 or newer. Update both skill sources together.

## Durable previews (0.7.1)

Install companion managed content-trend-research 0.7.1 or newer. Studio caches supplied HTTPS thumbnail images locally under each brand's `previews/` directory on startup/import/search. Display and cache reads never call Treg. Back up that directory with brand data. Cached images survive signed-URL expiry and server restart; image files are served only within their registered brand.

Use **Refresh previews** in Discovery for selected references, or up to 100 uncached references in the current shelf. The dialog shows the count and maximum spend per reference/total. Existing cache and working source images are reused without a paid call. The explicit `refresh_previews` bridge action accepts `{ids:[...],per_post_micro:50000}`; it uses known-post Treg detail capabilities with live catalog validation and unique per-run receipts, never topic searches. It does not alter metrics, drafts, saves or approvals. Unsupported platforms or paid ads keep their original links; refresh paid-ad metadata through the existing AdRadar workflow.

Progress and actual billed cost appear in Production. Unknown cost or uncertain transport results require receipt reconciliation before another attempt. A failed provider response is not a deleted post. Report missing, inaccessible and cached states accurately. Clearing browser cache does not repair expired remote links.
