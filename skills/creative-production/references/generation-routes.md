# Choose a generation route per stage

Keep the creative plan independent of the transport. A model family is not a provider account, and a model's upstream capability is not proof that a particular deployment exposes it. Record the requested capability, selected route, exact live model ID, supported conditioning mode, authentication/readiness evidence, quote and actual input hashes. Respect an explicitly chosen route. Otherwise choose a ready route that fits references, quality, cost and turnaround; don't make a blanket vendor preference override the brief.

| Route | Role | Verify before generation |
| --- | --- | --- |
| Treg | Catalogued image, video and audio APIs, including available ByteDance/Seedance routes | Live endpoint schema, exact model and native reference semantics, active team, quote and async recovery |
| Dreamina Canvas CLI | Direct Dreamina account and Canvas workflow for available image/video/audio models | Installed binary version/schema, auth status and account, live model list/find, accepted reference mode and quote |
| Stimulir | Workspace-authorized image generation/editing, speech and ready native media deployments | Actual route's auth, enabled model/deployment, image-plus-text schema and readiness; use CLI login for supported commands |

For Seedance, Treg and Dreamina are alternate access paths, not interchangeable credentials. Treg does not log into the user's Dreamina account. A Dreamina subscription or credits are not Treg balance. Match versions and conditioning modes explicitly; first-frame, first/last-frame and identity-reference generation have different semantics even within the same family. Never switch a pending task to another provider after a timeout without resolving its original outcome.

## Reference-conditioned stills through Stimulir

The [FLUX Klein model documentation](https://bfl.ai/models/flux-3-image-klein) describes text plus image/reference editing at the model-family level; inspect the exact selected variant and deployment rather than assuming a universal image count or schema. Use it for character/product sheets, scene keyframes and revisions when the Stimulir deployment exposes that capability. Retain each source's hash, role, prompt and output lineage. Inspect the actual output before it becomes a downstream reference.

The bundled static-ads `scripts/generate.py` is a narrower text-only OpenAI/Gemini gateway helper. It does not implement FLUX or image editing. Do not pass FLUX/reference fields into that helper, reduce an image task to text-only, or infer that Stimulir itself lacks reference generation. Use the selected deployment's documented image-plus-text route through an existing supported skill/client. A disabled/not-checked catalog entry is a readiness gap for that workspace, not evidence against the upstream model capability. Report the exact deployment/setup gap if no ready route is available.

## Dreamina handoff

Read the installed `dreamina-canvas-cli` skill and discover its binary/schema before constructing commands. Verify the intended account, then create/reuse the appropriate canvas. Bind approved Studio reference bytes to documented Canvas node/resource references; descriptions alone are not image inputs. Preserve the Studio reference ID/hash alongside public Canvas IDs, submit IDs and chosen output IDs. Reusable subject elements can support character/product continuity where available; separate shot nodes remain independently reviewable.

Use the CLI's quote, generation and recovery flow. Preserve original operation IDs on uncertainty, respect credit gates and download terminal outputs through the documented CLI. Do not persist credentials, signed download URLs or undocumented provider payloads. Inspect the retrieved image/video, record observed continuity and sound, and keep a sanitized provenance manifest with the output.

## Shared Studio workflow and current boundary

The current automatic paid-generation adapter is Treg-specific. Do not feed Dreamina commands or Stimulir requests into its Treg endpoint fields, label a manual handoff as a wired adapter, or invent a `provider` field accepted by the server. Existing agent handoffs can assemble downloaded media and return a final visual package. Import externally generated stills into the reference library with provenance and review; externally generated shots need an explicit supported import adapter before they can be claimed as native Studio takes.

The common workflow is: approved subject images → reference-conditioned stills/keyframes → video via a selected supported route → continuity-reviewed selections → sound/edit with existing skills → finished media, caption, source and review in Production. It can mix routes across stages while retaining input lineage. Generalize by brand, subject and platform, not a fixed example character or model.
