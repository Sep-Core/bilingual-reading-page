---
name: bilingual-reading-page
description: >-
  Turn any document (docx/pdf/md/txt — already bilingual, or single-language and needing translation) into an elegant static interactive bilingual reading webpage: side-by-side sentence-aligned two-column layout, dual layout modes, hover glossary cards for difficult/slang/literary terms, offline single-folder output. Use whenever the user asks for a 双语页面 / 对照阅读页 / 交互阅读 / bilingual page / bilingual reader / interactive translation page / 中英对照网页, or asks to "升级"/"做成网页" for a bilingual or foreign-language article — even if they don't say "interactive".
---

# Bilingual Reading Page

Create an offline bilingual reading folder with sentence-aligned columns, a source-only
layout, glossary cards and reading-position preservation. Deliver `index.html`, `content.js`
and the scripts needed to rebuild the content; the reader can open the page directly.

## Language scope and defaults

The intended scope is any language pair. **Our practical experience so far is limited to
English/Chinese (en/zh); other languages still need implementation work and validation.**
The current scripts use en/zh keys, English/Chinese sentence splitters and language-specific
labels. Do not claim that changing the labels alone proves support for another pair. Inspect
and adapt segmentation, merge rules, word boundaries, typography, text direction, labels and
annotation language for the requested languages. Keep the storage keys when compatible with
the existing pipeline; they act as source/target slots. Describe any unverified limitations.

Default page features are aligned bilingual rows, a source-only toggle, font controls,
glossary cards, responsive layout and persisted preferences. Source-page badges are optional.
Keep translation style faithful to the source's genre, register and authorial voice.

## Workflow choices and boundaries

- **Ask which workflow to use before choosing external passes**, unless the user has already
  chosen: separate translation review then glossary; a combined external pass; or work within
  the current session. Preserve that choice across continuations unless the task changes.
- Before authoring glossary cards, establish the intended reader, categories and explanation
  depth. Reuse existing preferences or ask together with the workflow-direction question.
  Select terms and explanation length by actual need. **No numerical density, length or
  repetition targets; prefer omission to weak or redundant annotations.**
- Complete the current deliverable without automatically editing this skill. Update shared
  scripts, templates or instructions only when maintaining the skill is explicitly requested
  or already authorized. Keep project-specific changes in the project.
- Verify actual alignment and anchor locations, not only counts. Keep `pairs.json` as the
  source of truth and regenerate `content.js`; do not patch generated markup by hand.
- Translation review precedes glossary anchoring. Separate the accumulated `glossary.json`
  from the batch reply `glossary_reply.json`; external replies never overwrite the ledger.

## 1. Determine the input mode

Read the document and identify source/target paragraphs, headings, notes and pairing breaks.
For already bilingual input, preserve its wording unless editing is requested. For monolingual
input, translate into paragraph pairs in `pairs.json`; the current schema is
`[{"en": "source paragraph", "zh": "target paragraph"}, ...]`.

Aim for sentence alignment without distorting translation to force matching boundaries.
Handle split/merged sentences in the merge tables. If serialized work ends at a page boundary,
include the rest of any sentence that crosses it; resume at the next complete sentence.
Flag uncertain OCR rather than silently inventing text.

## 2. Align sentences and build content

Copy the complete `scripts/` directory to the output folder because its modules import each
other. Configure the project's `build_content.py`: input mode/path, merge tables and glossary
input. Read [pipeline.md](references/pipeline.md) before adjusting segmentation or annotation
rules; its language-specific rules document the tested en/zh implementation.

Run the builder and resolve assertions. Source and target segment counts must agree within
each paragraph; also inspect the actual sentence pairs in changed or complex paragraphs.
Matching counts alone do not prove semantic alignment. Keep row derivation shared by the
builder, request generators and suggestion applier.

## 3. Review translation, if selected

Read [external-passes.md](references/external-passes.md) for the selected external mode,
reply contracts, stale-reply handling and request archiving. For separate review, generate
`translation_request.md`, receive `suggestions.json`, and apply it through
`apply_translation_suggestions.py`. For combined review, use `make_combined_request.py` and
the same applier; it splits returned terms into `glossary_reply.json` and invokes the merger.

Review only genuinely improvable wording; no target number of suggestions. Verify against
the current `pairs.json`, preserve existing anchor words and inspect paragraphs whose row
boundaries changed. The applier rebuilds automatically; do not treat a stale reply as success.

## 4. Author and merge glossary cards

Follow the agreed reader needs and workflow direction. Explain terms only when the context
benefits from an explanation; avoid redundant cards, unsupported claims and filler. Use the
agreed explanation language. No numerical annotation or explanation quotas apply.

For an external pass, `make_glossary_request.py` generates the task; save the reply as
`glossary_reply.json`. Read [external-passes.md](references/external-passes.md) for the JSON
contract and merge behavior. `glossary.json` remains the whole-text accumulated build input.

Keep an id per concept shared across languages. Copy `find` strings exactly from the relevant
text. `n` remains a technical occurrence count, chosen for the locations actually needed;
use `pi` or `range` to disambiguate repeated strings. These addressing fields are not editorial
quotas. Keep accepted anchor locations stable while merging and audit both sides by paragraph
location, not just hit counts. Inspect duplicate concepts even when their wording differs.

For serialized work, generate requests only for the new range with `--from` / `--to`, retaining
whole-text paragraph numbers. Preserve the request's scope when applying its reply.

## 5. Assemble the page

Copy `assets/page_template.html` to `index.html` and customize its marked title, subtitle,
hint and footer. The page loads generated `content.js`. Match visible language labels and
explanations to the requested language pair; inspect scripts before assuming non-en/zh support.

For PDF page badges, configure and run `make_page_map.py` to generate `pages.json`. Verify
the mapping and refresh it when extending the source. Update the header and footer together
so they describe the same source range and edition.

## 6. Verify according to the change

Use the current host's supported browser tools and authorization rules. Use direct local-file
access when supported; otherwise use the host preview or a local server when permitted.
Read [pipeline.md §6](references/pipeline.md#6-browser-verification-quirks-embedded--automation-browser)
only when a browser/environment issue needs diagnosis; its historical workarounds are not
universal requirements.

For a new page or changes to layout, template or interaction, check:

- Current generated content loads, the console has no blocking errors and no literal `[[`
  markup remains in rendered text.
- Sentence alignment holds in representative and complex passages; glossary anchors land on
  corresponding paragraphs in both languages.
- Cards show the correct explanation, remain inside the viewport and dismiss as intended.
- Bilingual/source-only modes, font controls, floating controls and narrow-screen layout work.
- Toggling layout preserves the reading position without an animated return. Measure the
  relevant pair's viewport offset using the page's normal scrolling settings.
- Page badges, source range, header/footer and ending match the intended deliverable.

For content-only edits or appended installments, rebuild and run the alignment/anchor audits,
then inspect changed passages, new cards, page mapping and the ending. Repeat broader UI
checks when shared code changed, a failure appears or an unresolved concern warrants them.
Confirm that checks use the latest build; refresh or bypass cached resources as appropriate.
If browser verification is unavailable under the host's rules, state that limitation and
report the structural checks actually completed; do not claim visual verification.

## 7. Deliver

Provide the output folder and explain that `index.html` opens offline. State what was checked
and any remaining language or verification limitations. A preview server is temporary; the
folder is the deliverable. When the agreed workflow pauses for an external reply, identify
the pending request, required reply filename and next command rather than claiming completion.
