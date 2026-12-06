# Practical content across brands and platforms

This workflow runs directly in Codex/Claude or through optional Studio jobs. Keep artifacts in the task's durable output location. The UI is not a dependency. Use the installed managed content-trend-research skill for acquisition/assessment, brand-voice for expression, profile-conversion for the visitor journey, and experiment-feedback for owned outcomes. If a dependency is unavailable, name the missing part and use supplied evidence where possible.

## From evidence to a usable resource

1. Establish the publishing identity, audience task, goal, positioning, constraints, platform and account. Record the subject brand separately where a business campaign appears on a founder's account. A shared campaign ID links variants; it does not share approvals or voice.
2. Discover or inspect references through Treg. Thresholds such as follower count, age, bookmarks/views and views/followers are optional experiment settings, never universal definitions of success. Missing metrics remain unknown. Prioritize audience relevance and a transferable structure over raw popularity.
3. Identify an original insight or task the reader can complete. Produce a practical brief containing `id`, `audience`, `task`, `save_reason`, `evidence_needed`, `format`, `next_action`, `hypothesis`, `platform`, and nonempty `evidence` references. Missing product proof or original experience belongs in evidence_needed; do not fabricate it. A resource can be useful without being saved, especially on platforms where saves are unavailable.
4. Adapt the structure into a comparison, decision guide, checklist, annotated example, worksheet or demonstration as appropriate. Use existing installed visual/video skills when the chosen medium requires them. Make a specific, supportable promise in the opening; keep detail legible and usable. Never import a reference creator's numerical claim or testimonial as the brand's own.
5. Review the destination profile and content promise. Propose a relevant next action: use the resource, try a demonstrated task, follow for a defined topic, visit a substantiated product page, or start a qualified conversation. Avoid forced CTAs and engagement bait.
6. Produce an unapproved variant for each selected publishing brand/account/platform. Adapt hook, length, visual layout, voice and CTA to that destination. Preserve source references and campaign lineage. Do not infer a person's endorsement or experience from company evidence. Approval applies only to that exact saved variant; editing voice or identity invalidates it.
7. Define an experiment before interpreting performance: compare practical resources and other formats on similar topics within platform/account/time windows. Record exposure differences, owned saves/bookmarks, visits, follows, qualified conversations and conversions where available. A two-week run is a useful optional starting window, not a promise or automatic schedule. Missing data and small samples remain explicit. No causal or sales claim from external engagement.

## Direct agent artifacts

Keep `content-briefs.json`, `profile-review.json`, and `content-drafts.json` alongside source receipts. Each draft includes publishing/subject brand IDs, optional account/campaign IDs, platform, text, evidence, practical brief and status `draft`. Cross-brand adaptations retain source brand/draft/revision. Agents must never mark generated output approved. Publishing and scheduling require a separately supported integration and user authorization; this workflow does neither.

## Studio

Use `growth_content_job` to propose briefs, `growth_content_brief` to save an edited brief, `growth_profile_job` for profile recommendations and `growth_draft` with `content_brief_id`, `platform`, optional `account_id`, `subject_brand_id`, `campaign_id` and instructions. Existing legacy drafts without a brief remain readable and reviewable. Share selected organic references explicitly with `share_references`; use `adapt_brand` to generate a new draft with the target brand voice. Account records are destination metadata, not connected credentials.
