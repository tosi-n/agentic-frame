# Calendar, directed production and distribution

Requires Agentic Frame and managed-skills 0.11.0 together, including managed `content-delivery`. The server is the durable state owner. All actions below are available through the local UI or `bridge.py --runtime BRAND/.runtime.json send ACTION --file payload.json`. Brand routing is request-scoped. The normal library import does not restore approvals, calendar triggers or publication state.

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

## Image library and reusable characters/products

Images are brand-local immutable files, not URLs pasted into descriptions. `reference_upload {name,role,view,rights,notes,base64}` imports a PNG/JPEG/WebP up to 10 MB. `reference_from_take {project_id,take_id,asset_index:0,name,role,view,rights,notes}` copies a completed generated still into the library with its source receipt lineage. `reference_review {reference_id,approved,notes}` binds actual inspection to its SHA-256. Uploading does not approve generation or publication.

`subject_save {revision,id?,name,type,identity,rights,sheet_brief,reference_ids:[]}` creates/edits a reusable subject. `subject_sheet_project {subject_id}` creates a still-image project; run Plan generation, approve under existing authority, generate, inspect and promote a selected image, then link it back with subject_save. This supports fictional characters, authorized people, products and other recurring subjects across platforms. Editing a subject invalidates dependent project generation approvals and previous take selections through the project revision.

Shots additionally carry `subject_ids:[]` and `reference_ids:[]`. `shot_references {revision,project_id,shots:[{id,subject_ids,reference_ids}]}` changes those assignments. Each generation call must bind every assigned reference, including the linked references of every assigned subject. A subject without a real image blocks generation. Legacy text-only projects continue to work.

A binding is `{reference_id,body_path:"input.image_urls",index:0}` in a call's `reference_bindings` array. The exact native array slot in body contains `"studio-ref:REFERENCE_ID"`. The catalog must declare that image URL array. The path is provider-specific, not always input.image_urls. Approval fingerprints the images, their reviews, project and native plan. Execution hosts approved bytes through Treg, substitutes public URLs into a copied request and retains `submission.json` with `wire_body`; upload credentials never enter state. Expired hosted references are rehosted from the same reviewed bytes. Hosting is part of the authorized generation, not an independent background upload.

`take_review {project_id,take_id,verdict:"pass"|"reject",notes}` records inspected continuity against image inputs. Reference-led selection and assembly require a passing current take review. Rejection clears its selection. Preserve actual observed limitations; a model receipt is not visual review. Production exposes reference previews, subject editing, image assignments, take review and final video with caption. Asset links remain brand-scoped.

For first-frame video routes, a reviewed shot frame generated from a subject image can satisfy that subject's input requirement through stored `source.reference_evidence` with the exact original image ID and hash. The server checks both original and derived image approvals and fingerprints both. Uploads without that verified lineage cannot substitute for the original. Additional explicitly assigned shot references still require direct binding. This lets the model receive a scene frame while preserving traceable subject conditioning, rather than forcing a collage into first-frame input.


## Native generation providers

The project editor selects Treg, Dreamina or Stimulir. Check providers refreshes CLI installation and Dreamina sign-in status without generation. Read managed content-delivery `references/native-production.md` before planning native requests. Dreamina consumes separately approved credits and actual reviewed image files. Stimulir uses active CLI login for supported text-image models; FLUX/reference inputs are unavailable through the current gateway. Native output bytes become local reviewable takes with the same reference hashes and continuity gates. Reconcile preserves original submissions; never re-run an uncertain take.
