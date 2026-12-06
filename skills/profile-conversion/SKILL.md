---
name: profile-conversion
description: Review how a company, product, creator or personal profile turns relevant visitors into followers or a useful next action, using supplied or collected profile evidence across platforms. Produce recommendations without editing or publishing the profile.
---

# Profile conversion

Read the selected brand's audience, goal, positioning, constraints and publishing account. A subject brand mentioned in a campaign is not necessarily the publishing identity. Keep a business's product claims separate from a person's experience or endorsement.

Inspect the profile promise, bio/about text, avatar/banner where available, pinned/featured material, recent content and destination. Evaluate only surfaces supported by the platform and actually inspected. A URL alone is not evidence of what is on the page. Mark unavailable surfaces unknown and propose the smallest missing collection. For live social evidence use the installed Treg skill and current catalog with existing authorization; use supplied exports when sufficient. Do not fall back to browser scraping silently. Website destination inspection may use an available authorized read-only tool.

Explain who the profile serves, what a visitor can expect repeatedly, whether recent work demonstrates that promise, and how the next action relates to the business or personal goal. Recommend specific edits with supporting references; do not invent credentials, results, ownership, testimonials or personal experience. Recognizable attribution on useful assets may be tested, but is not a substitute for utility. A clear reader benefit need not force every opening to use “you”.

Write a durable `profile-review.json` at the user-selected output location with `status`, `summary`, `next_action`, `evidence` and `findings`: each finding has `surface`, `observed`, `recommendation`, `evidence`. Evidence is an inspected URL, export or receipt reference. Distinguish observed issues from inferred improvements. If nothing was inspected, return `needs_input` with the missing evidence rather than a review. Recommendations never authorize changing a profile.

For an optional Content Studio handoff, return the review as `profile_review` in the `growth_profile_job` result. In a direct Codex/Claude chat the same artifact and workflow work without a server. Compare subsequent owned profile visits, follows and destination conversions only when account, window and attribution are known; a viral post does not establish profile conversion or sales.

When reviewing visual profile surfaces, inspect actual avatar/banner, pinned media
and recent resources; state cover-only versus full-content coverage. Text samples
can inform voice but cannot substantiate visual findings. To produce recommended
reference cards, diagrams, carousels or videos, hand off an evidence-backed content
brief to daily-content/references/visual-content.md and existing production skills.
The profile review itself is never a rendered visual deliverable.

In Content Studio, this review belongs in **Analytics & Growth → Profile review**, alongside sourced performance diagnostics. Rendered assets and full post/media review belong in **Production**. Use managed analytics-dashboard for compatible account/platform/report windows; recommendations and diagnostic ratios do not establish causal conversion.
