# Conversation-led growth

Keep identity, goal, audience, positioning and constraints in the workspace brief. Voice, conversations, draft review and owned results live under `growth` in studio.json, managed only through the server. No identity, sample, cadence or metric target belongs in a distributable skill.

## Workflow

1. Use Search for a bounded approved collection, or import evidenced references. The existing Treg adapter owns paid collection. Platform capability must be inspected, not inferred from a platform name.
2. Run `growth_analyze` using the separately installed managed social-engagement-intelligence skill. It ranks useful contributions from available source context. Incomplete conversation access remains a gap.
3. Save approved writing examples and explicit boundaries in Voice. Run `growth_voice_job` to propose guidance using brand-voice; review and explicitly approve the profile. Editing it clears approval.
4. Run `growth_draft` to prepare original posts, threads, replies, captions or scripts. Edit and review in the queue. Copy or open a source for manual posting, or use a separately authorized connector in chat. Studio does not publish or schedule. Copy approval is not publication authorization.
5. Record owned observations with experiment/draft IDs, account, platform, metric definition, reporting window, source evidence, distribution and attribution basis. Use analytics-dashboard and experiment-feedback to interpret compatible results and choose the next test. Do not imply per-reply causality from account-level changes.

## Bridge and records

Use `bridge.py --runtime WORKSPACE/.runtime.json send ACTION --file payload.json`. `state` returns growth revision. Mutations `growth_voice`, `growth_review` and `growth_outcome` require the current `revision` for optimistic concurrency. A stale revision fails without changing state. Agent jobs capture that revision and brief; stale results fail before commit.

Voice save: `{revision, guidance, boundaries, examples, feedback}`; approval: `{revision, approve:true}`. Each field is a string (max 12,000 chars); examples retain source labels. Guidance plus examples are required for approval. Revision changes make prior draft approvals stale; edit/review the draft against the latest voice before approving it again.

Review: `{revision, id, text}` edits and clears approval; `{revision, id, status:"approved|dismissed|draft"}` changes review state. Server only approves drafts tied to the approved current voice. Agents cannot approve drafts. No review state claims published status.

Outcome: `{revision, draft_id, experiment_id, account, platform, metric, definition, value, denominator, window_start, window_end, source_url, evidence, distribution, attribution}`. `value` is a finite nonnegative count/numerator; `denominator:null` means count. A rate requires positive denominator and numerator <= denominator. Windows are timezone-aware ISO timestamps with end after start. Source URL is HTTPS; evidence is a nonempty array of report/export references. Distribution is organic/paid/unknown; attribution is account_observation/platform_attributed/experiment. The supplied report must belong to the account; the validator cannot verify ownership or causality. Do not record missing values as zero. Net changes requiring negative values belong in a separate sourced report. The UI shows each observation separately rather than summing overlapping windows.

Growth jobs use the existing worker or chat handoff and are visible in Production. See `studio/agent-contract.md` for exact agent output. Agent planning/analysis jobs use zero provider spending; separately approved analytics collection uses the Treg plan budget; the optional local calendar runner starts paused and requires explicit configuration. Export includes growth for offline audit; normal reference Import does not restore growth approvals or outcomes.

For a fresh profile, first collect authored posts as `profile_samples` through an approved Treg plan. Collect topics as `discovery`, then actual replies as `conversation_context` using returned post IDs in a separately reviewed follow-up plan. Growth jobs receive raw receipt descriptors; voice inference may use these instead of manually pasted examples. Source author, quote/repost status, date bounds and exact source links must be inspected. Save resulting profiles unapproved. A Treg connection must be configured for each running Studio through environment or shared explicit connection config.

## Analytics & Growth / Production

Overview and Profile review live in Analytics & Growth. Caption editing, visual creation and combined caption/media approval live in Production. The same server actions remain available through the chat bridge.

Use managed analytics-dashboard/helpers/social.py for analytics normalization and calculations. `analytics_import` accepts `{observations:[...]}` with the managed contract. GET `/api/analytics` requires token and selected brand and accepts account, platform, start/end UTC dates, distribution, save_metric, reach_threshold and save_threshold. Records are stored per brand.

`analytics_prepare` is a catalog-only planning job using registered accounts, saved receipts and the current brand brief. It returns `analytics_plan`, never approval. `analytics_plan` saves an inspected executable Treg plan; `analytics_approve` approves its exact hash; `analytics_collect` consumes that approval once and preserves receipts. Editing scope or plan requires renewed approval. Opening the dashboard makes no paid calls. Existing user authorization may be applied through the bridge; do not invent an extra budget gate.

Public profile snapshots and dated post lifetime counts support public performance diagnostics. Private impressions, profile visits and follows require a supplied owned report or an actually connected read-only source. Missing data stays unknown. Choose explicit platform metric definitions; saves and bookmarks are not synonyms. Thresholds are experiment settings, never universal success criteria. No background refresh or publishing is installed.
