# Calendar, directed production and distribution

Requires Agentic Frame and managed-skills 0.10.0 together, including managed `content-delivery`. The server is the durable state owner. All actions below are available through the local UI or `bridge.py --runtime BRAND/.runtime.json send ACTION --file payload.json`. Brand routing is request-scoped. The normal library import does not restore approvals, calendar triggers or publication state.

## Calendar and scheduler

`calendar_save`: `{revision, title, publish_at, timezone, account_id, draft_id, project_id, campaign_id, notes, occurrences:1, interval_days:1, tasks:[]}`. Use current `workflow.revision`; optional IDs are empty strings. Timestamp includes offset; timezone is IANA. Bounded recurring items expand as separate occurrences, preserving local wall time through DST and rejecting nonexistent times. Editing executed task history is prohibited. `calendar_link {revision,id,draft_id,project_id}` attaches completed work without changing task history; changed delivery context requires fresh approval.

Tasks: `{kind, due_at, payload}`. Supported kinds: creative_plan, generation_plan, generation_run, generation_poll, growth_draft, creative_assemble, analytics_prepare, delivery_submit, delivery_reconcile. Account/project/campaign are inherited when omitted. A delivery task payload must name `delivery_id`. Generation and delivery tasks still require their specific approvals. Each task persists a job ID before later ticks can trigger it again. Jobs interrupted by restart require review; uncertain provider operations use reconciliation controls. Calendar cancellation stops only pending local triggers.

`scheduler_config {enabled:true|false}` enables/pauses the local 30-second runner. `scheduler_tick {}` performs the same check for another scheduler or harness. Paused runners do not dispatch. A brand runs one job at a time. Busy tasks defer; tasks over 24 hours overdue become missed and are not silently sent. `calendar_retry {revision,id,task_id}` re-arms stopped non-mutating tasks. `calendar_cancel {revision,id}` cancels local triggers.

No recurring calendar or publication authority is inferred from installing a skill. A scheduler can invoke the bridge, but the Studio server must be running; hosted Postiz scheduling continues independently after verified submission. The UI shows heartbeat, last error, due tasks and job history.

## Creative project

`creative_save {revision,id?,title,objective,audience,platform,draft_id,width,height,direction?}` creates or revises a project. Blank draft_id is allowed during planning. Direction contains concept, camera, lens, lighting, palette, energy_arc, sound_direction; references `[{url,role,notes}]`; subjects `[{name,type,front,side,back,details,rights}]`; shots `[{id,start,end,description,camera,emotion,dialogue,audio,transition,effects,continuity}]`; effects_inventory and density_map strings. Times are seconds, ordered and non-overlapping. Model requests refer to saved shot IDs.

`creative_plan {project_id,instructions?,handoff?}` uses creative-production to propose `direction`. `generation_plan` proposes `generation_plan` via content-delivery's inspected native catalog contract. Agent output is unapproved, rejected if the project/brief changed during execution. Worker jobs cannot spend or publish.

`generation_save {revision,project_id,plan}`, `generation_approve {project_id}`, `generation_run {project_id}` save/approve/execute exact requests. Approval binds the project revision and direction and is consumed on execution. Receipts and take IDs persist. `generation_poll {project_id}` resumes known provider tasks and downloads completed results without submission. Unknown task IDs or result-fetch formats remain explicit gaps. Takes from a prior creative revision cannot be selected for current assembly.

`take_select {project_id,take_id,in,out,notes}` selects a downloaded segment, validated against available media duration. `creative_assemble {project_id,route?,handoff?}` invokes existing growth_visual with the project's canvas, saved caption, selected takes and editable-source requirement. Its reviewed output appears beside the caption in Production.

## Publishing

`delivery_channels {}` explicitly reads connected Postiz channels through Treg. `delivery_bind {revision,account_id,channel_id}` records the chosen account/channel plus inspected native settings schema. This does not connect OAuth or grant write access. Use a platform identifier matching the connected provider (for example linkedin-page is distinct from linkedin).

`delivery_prepare {revision,entry_id,settings}` binds an approved draft/media package to one account and future slot. The settings include the channel's native `__type` and any required fields from its schema. `delivery_approve {delivery_id}` authorizes that exact payload and media upload. `delivery_submit {delivery_id}` validates the approval and current voice/media, checks the live channel and remote queue, hosts approved local media (Treg CLI, up to 30 MB/file), imports it into Postiz, submits once and verifies the queue. Larger assets require a separately supported upload route; no silent recompression. A source ZIP is never uploaded as post media.

`delivery_reconcile {delivery_id}` reads the remote queue; it never submits. Scheduled/published states require matching channel, post ID (when known), date and provider state; published additionally requires a release URL. Remote edits/cancellations are not implemented by local calendar cancellation: use the provider with explicit authorization and reconcile afterward. The ledger retains remote IDs, receipts, URLs, unknown outcomes and failures. Analytics can join those IDs to experiment-feedback; private reporting is not fabricated from publication.

Assembly writes a complete edit manifest to a local file; provider receipts are excluded from the worker prompt. Choose `route: hyperframes` for directed visuals or `video-edit` for speech-led footage with its required runtime available.

If the local worker cannot launch an installed renderer, use **Assemble in this chat** (the same `creative_assemble` action with `handoff:true`) and complete the returned job through the bridge after actual render inspection. Keep worker permissions unchanged; never relabel a preparation ZIP as a finished visual package.
