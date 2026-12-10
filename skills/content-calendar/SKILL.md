---
name: content-calendar
description: Plan a brand-scoped editorial calendar and execute its preparation, review, publishing and measurement tasks through an agent harness and persistent scheduler.
---

# Content calendar

Use the brand's audience, goal, positioning, evidence, accounts and timezone. Keep campaign, publishing brand, subject brand and destination account distinct. Calendar entries belong in the brand workspace, never this skill. Reuse daily-content for research and writing, creative-production for directed media, content-delivery for provider execution and experiment-feedback for outcomes.

A calendar is a durable plan, not an active scheduler. Inspect the actual harness and scheduler before enabling it. In Content Studio, read [the calendar and production contract](../daily-content/references/calendar-production.md). The UI and `studio/bridge.py` expose the same actions. In another harness, preserve the same artifacts and invariants without requiring Studio.

Plan preparation early enough for generation, editing and review. Every channel version needs an intended account, time with UTC offset, IANA timezone, saved caption/media revision and explicit publication authorization. Draft approval and publishing approval are separate. An existing authorization may cover a batch; apply it to the concrete named destinations and revisions without inventing another permission gate.

Record run IDs, dependencies and results. Duplicate suppression uses account + creative revision/media hashes + intended slot. On an uncertain provider response reconcile the existing remote task or queue; never blindly resubmit. Successful channels stay successful when another fails. Cancelled local triggers do not cancel remotely scheduled posts. Verify cancellations with the actual provider separately.

Use hosted publication queues when available. Local preparation only runs while its computer/server is available. Surface missed tasks and avoid silently posting late. Record scheduler heartbeat and last error. Preparation and analytics jobs default to read/planning mode; generation and distribution require their own applicable authorization. Never claim a scheduled/published state from a local calendar date or HTTP acceptance alone.
