---
name: bilingual-reading-page
description: Turn any document (docx/pdf/md/txt — already bilingual, or single-language and needing translation) into an elegant static interactive bilingual reading webpage: side-by-side sentence-aligned two-column layout, dual layout modes, hover glossary cards for difficult/slang/literary terms, offline single-folder output. Use whenever the user asks for a 双语页面 / 对照阅读页 / 交互阅读 / bilingual page / bilingual reader / interactive translation page / 中英对照网页, or asks to "升级"/"做成网页" for a bilingual or foreign-language article — even if they don't say "interactive".
---

# Bilingual Reading Page

Build a self-contained interactive bilingual reading webpage from a source document. The
output is one folder — `index.html` + `content.js` + the build script — that works offline
by double-clicking `index.html` (no server, no dependencies).

## What the page gives the reader

- **双栏对照 layout (default)**: each row pairs one source sentence with its translation,
  left source / right target. The row *is* the correspondence mechanism — no hover
  highlighting is needed or wanted.
- **隐藏翻译栏 layout**: one click hides the translation column for pure source-language
  reading (single centered column), preference persisted. Switching keeps the reader's place:
  the first visible pair stays at the same viewport offset, restored by an instant jump rather
  than an animated scroll — the content is identical, so nothing looks abrupt, whereas the
  animation read as a jump.
- **Glossary cards**: dotted-underlined terms (in either language) show a floating card on
  hover with a category tag and a Chinese explanation — for 高深词、俚语、自造词、典故.
- 原书 page badges ("原书 p.N" beside the ¶ mark at each page turn, see §5), font-size
  controls, layout toggle, preferences persisted in localStorage, mobile single-column, and a
  collapsible floating control (译 / A− / A＋ / ↑) that appears once the reader scrolls.

## Workflow

**Standing conventions (apply to every run):**
- **Write lessons back by default.** Whenever a run uncovers a new pitfall, quirk, or
  convention — regex behavior, agent-output edge cases, browser/testing quirks, workflow
  gaps — update `SKILL.md` / `references/pipeline.md` in the same session, without being
  asked. Keep the existing terse, evidence-backed style ("what broke, why, the rule that
  prevents it"); pipeline.md §1–§2 are the model.
- **Ask before choosing the external passes.** Unless the user has already said which way to
  go, ask once (one question, listing the modes) which external mode to use: (a) split passes —
  translation suggestions via `translation_request.md`, then glossary cards via
  `glossary_request.md`/`glossary_reply.json` (see §3–§4); (b) one-shot combined via
  `combined_request.md` (single JSON, applier chains everything, see §4); or (c) none
  (cards and translation written inline here). Don't pick silently. Long texts or serialized
  projects lean external; short pieces are fine either way. When both passes run, translation
  review comes **before** glossary anchoring (see "Pass order" at the end of §2).
- **Ask before writing glossary cards.** Unless the user has already said, ask once (in the
  same question as the external mode when convenient) how detailed the cards should be and
  which kinds of words to cover — density (sparse / default 5–8 per 1,000 words / dense),
  explanation length (one line / default 2–3 sentences / in-depth), and the categories to
  include or leave out (slang, coinages, jargon, brands, allusions, wordplay …). Don't pick
  silently; the defaults in §4 apply only once the user has answered.
- **Verify by effect, not by count.** "It ran" and "the numbers match" have each hidden a real
  defect: anchors reported fine because both sides had N hits (two were on the wrong ¶); a
  position-restore test that passed only because the test had switched smooth scrolling off;
  a skill "sync" that had copied nothing. Check landing spots — which ¶ each anchor is on, the
  measured offset before/after, byte-identical outputs.
- **Keep the skill copy in lockstep.** An improvement made in a project is copied into
  `scripts/` / `assets/` the same session and then *proven*: run the skill's copy on the
  project's data and byte-compare `content.js`, and smoke-test the request → apply → merge
  chain with the skill's scripts in a temp copy of the project. A whole round of build-script
  features (page badges, `range` scoping, whole-word matching, the audit) was once described
  here as synced while missing from the skill's copy.
- **When a convention is renamed, grep the text that quotes it.** The ledger/reply split
  renamed the glossary reply to `glossary_reply.json`, yet `make_glossary_request.py` went on
  telling the agent to save as `glossary.json` — i.e. to overwrite the accumulated table.
- **Check the preview server first.** On a serialized project the sessions may be days apart
  and `http.server` dies with its session: `curl` the port before any browser verification
  and restart it if it's down.
- **Patch with assertions.** Apply multi-point edits through a script that asserts every
  `old` occurs exactly once before writing anything; an unasserted find-and-replace once
  dropped a patch silently while the report said it was applied.

### 1. Determine the input mode

Read the document first (for docx see `scripts/build_content.py`'s `load_docx_paras`;
pandoc is an acceptable cross-check).

- **Already bilingual** (interleaved paragraphs, or a table): identify the pairing — which
  paragraph indices form (source, target) pairs. Note any paragraph that breaks alternation
  (titles, footnotes) and exclude or handle them.
- **Monolingual**: translate it first. Translate **sentence by sentence** with a 1:1 aim —
  when one source sentence must become two target sentences (or vice versa), that's fine;
  it gets resolved in the merge step, not by warping the translation. Keep a literary
  register faithful to the author's voice; keep proper nouns with a transliteration on
  first use; if the source is a scan, note suspected typos in a 译注 in the page footer.
  Save the result as paragraph pairs in `pairs.json`:
  `[{"en": "paragraph…", "zh": "paragraph…"}, …]` (keys follow the actual language pair).

**An installment that ends at a page boundary must be sentence-complete.** Serialized batches
stop at page ends, but never mid-sentence: when a sentence straddles the break, carry its
remainder into the batch (it runs a few lines onto the next page) and start the next
installment at the following sentence. Don't trim to the page line — that cut two sentences
in half (`No, she doesn't care, she's dancing` ‖ `through my gaze.`, and `Yes, have it your`
‖ `own way, make love and get it over.`). Audit by scanning EN ¶ tails: anything not ending in
terminal punctuation, apart from headings (`SCENE`) and deliberate interruptions (`—`), is a cut.

### 2. Align sentences and build `content.js`

Copy **all of** `scripts/` into the output folder — the request generators, the applier and
the merger import `build_content` from their own folder, so a lone `build_content.py` can't run
the chain. Only `build_content.py` gets edited — its **CONFIG** section:
`SOURCE` (`"docx"` with pair start/count, or `"pairs"` with `pairs.json`), the merge tables,
and the glossary wiring — either `GLOSSARY_JSON` (agent-authored file, see §4) or the hand
`GLOSSARY`/`ANNOTATIONS` tables below it. Then run it; iterate until all assertions pass.

**Before editing the CONFIG for the first time, read `references/pipeline.md`.** It documents
the battle-tested splitting regexes (English abbreviations, `).` sentence ends, Chinese
`。）` vs `！）`), the merge conventions, the collision-proof token machinery for inserting
term markup, and two failure modes that assertions alone will not catch (misaligned merges
with matching counts; annotation substring collisions).

Hard rules:
- Per paragraph, source and target segment counts must be equal — the script asserts this.
- After the counts pass, **eyeball the actual segment texts** of a few pairs (print EN/ZH
  side by side); matching counts with swapped/shifted alignment has happened before.
- Never post-edit `content.js` by hand for annotations — add them to the CONFIG and rerun,
  so every insertion stays assertion-checked against the source text.

**Pass order: translation review BEFORE glossary.** When both external passes are used, run
§3 (suggestions) first, then §4 (glossary). Reasons: the translation request then contains
clean text (no 《》 anchors yet — nothing for the agent to break or strip), and glossary
anchors are picked on the *final* wording — an anchor word that itself had a better
translation can still be improved, instead of being frozen by markup.

### 3. Translation suggestions (optional external pass)

Right after §2's build succeeds (MERGE tables settled), the sentence-level rendering can be
reviewed by an external agent. Run `scripts/make_translation_request.py` — it emits the page's
**actual rows** (`build_content.en_rows` / `zh_rows` on pairs.json — the same functions the
build and the applier use, so `para`/`seg` mean the same thing in all three; nothing is read
from content.js, which the browser may have cached). Existing anchors are shown as `《锚点词》`,
never as `[[…|id]]`: there are none on a first review, and on later re-reviews the agent must
keep that word in `new`. The agent returns `suggestions.json`:

```json
{"suggestions": [{"para": 139, "seg": 1, "en": "ESTELLE: You looked so—so far away.",
                  "old": "爱丝黛拉：您刚才神游天外——走得太远了。",
                  "new": "爱丝黛拉：您刚才看上去那么——那么恍惚。",
                  "reason": "一句话中文理由"}]}
```

`en`/`old` must be copied verbatim from the request file. Apply with
`scripts/apply_translation_suggestions.py`: it re-derives rows from pairs.json (single
source of truth — already-applied or stale entries are rejected and never touch the file),
locates the target row by its offset in the paragraph (the summed length of the rows before
it — never "k-th occurrence", see pipeline.md), backs up pairs.json → pairs.json.bak,
and — if anything was applied — **automatically reruns the build**. No manual rebuild step;
re-running the applier is always safe and idempotent. On success it also **archives the
matching request files** (`translation_request*.md`, plus `combined_request*.md` when the
reply carried terms) into `archive/` — the working folder only ever holds requests still
awaiting a reply, so a stale request can't be sent by mistake (that exact mix-up happened:
an old full-text translation_request was dispatched instead of the ranged one).

Three guards keep a failed reply traceless:
- **A reply whose suggestions are *all* rejected is treated as stale** — typically last
  batch's `suggestions.json` not yet replaced. Nothing is merged, nothing is archived, exit 1.
  Before this rule the rejections were followed by the archive step, which swept up the
  *pending* request as "processed".
- **`new` must keep the row's existing anchor words** (the `《词》` of the request). One that
  drops them is refused up front; otherwise the next build fails on the glossary find — after
  pairs.json has already been written.
- **Exit 0 means "processed and anchors symmetric".** An asymmetric merge, or an audit finding
  in the rebuild, exits 1 and prints the fix (pin `pi`); the request is still archived because
  the reply itself was processed. A merge that *fails* keeps the request in place — the merger
  needs its filename to infer the batch range.

Re-running after a successful apply prints the stale-reply message and changes nothing.

Rules for this pass:
- The request file must reflect the *current* pairs.json: after applying any batch (the
  auto-rebuild updates content), regenerate the request file before dispatching it again —
  an external agent copying rows from a stale request produces verbatim mismatches that all
  get rejected. Generate → dispatch → apply → regenerate for the next round.
- Each suggestion replaces exactly one rendered row (`new` covers the whole row and keeps
  sentence-final punctuation). 《》 markers copied from the request file are fine — the
  applier strips them before verifying/writing — but an anchor *word itself* must survive
  in `new` (later re-reviews only); a `new` that drops it is rejected, with the anchor named.
- A row-boundary-changing edit can invalidate that ¶'s MERGE point (counts still match,
  rows silently off by one — see pipeline.md). After applying such edits, eyeball those ¶s
  and shift MERGE indices if the auto-rebuild reports a mismatch.

**Recurring seams are merged by rule.** `AUTO_MERGE_ZH` (on) merges the two ZH seams that
recur in every installment — a mid-¶ stage direction `（…。）` joined with the sentence after
it (EN's `[She stops.] The…` is one row), and a lone trailing `……` folded into the previous
row — so `MERGE_ZH` only lists what the rules miss (a hand entry for a ¶ replaces the
automatic one; `MERGE_EN` has no automatic rule). Rows are derived only by `en_rows()` /
`zh_rows()`, which the applier and the row-level request generators call too, so a row number
means the same row everywhere.
- No quota: the reviewing agent decides how many lines are worth changing. Suggest only where
  the current rendering is genuinely improvable, each with a one-line reason; never pad the
  list to look thorough; no wholesale re-polish.

### 4. Glossary annotations (default on; skip if the user declines)

**Confirm the card scope first (mandatory).** Before any card is written — here or by an
external agent — the user must have said how detailed the cards should be and which kinds of
words to cover. Ask once if they haven't; only then proceed, applying their answer over the
defaults below. The request generators emit only the defaults, so when the user's answer
differs, append it to the request file's spec before dispatching.

Defaults, used only as the answer's fallback: pick the terms a serious reader would stumble
over — slang, author coinages, math/science jargon, brands, historical & literary allusions,
wordplay. Write explanations **in Chinese** (two or three sentences: what it literally is,
where it comes from, why the author chose it). Give each term one id; wrap its occurrences in
*both* languages with the same id so hovering either side shows the same card. Expect roughly
5–8 annotations per 1,000 words of source. Category tags are free-form; the template colors a
known set and falls back gracefully.

**Handing card authoring to another agent (recommended for long texts).** After `pairs.json`
exists, run `scripts/make_glossary_request.py` — it emits `glossary_request.md`: the numbered
bilingual text plus the selection/writing spec and a fixed JSON contract. Any agent that can
only see that file returns `glossary.json`:

```json
{"terms": [{"id": "barbedienne", "tag": "品牌·器物", "headword": "…", "desc": "…中文 2–3 句…",
            "occurrences": [{"side": "en", "find": "Barbedienne", "n": 1},
                            {"side": "zh", "find": "巴伯迪耶纳", "n": 1, "pi": 27}]}]}
```

`find` is copied verbatim from the corresponding side; `n` is a per-side quota consumed in
paragraph order; optional `pi` (1-based ¶ number printed in the request file) pins a quota to
one paragraph, and `range: [lo, hi]` confines it to one installment — use one of them whenever
the same string recurs and only some spots should be wrapped. **Ranged requests get their
ranges stamped for you** (the merger does it, see below): the agent sees only the batch, so its
`n` counts hits *inside the batch*, whereas an unscoped quota resolves from the top of the
whole text — a `gaze` anchor landed on an early ¶'s "gaze at each other" when the agent meant
¶417, and `nincompoop` on an unrelated ¶'s 傻瓜 (both real). Point the build script's
`GLOSSARY_JSON` at that file and it resolves all wiring itself: paragraph-ordered walk,
longest-match-first (`toothbrushes` never eaten by `toothbrush`), EN whole-word matching
(`gaze` never hits `gazes`), quota leftovers stay plain, misses fail the build with term+string
and the limiting range, and EN sentence-initial matches automatically become literal
`[[..|..]]` markup (sidestepping the token/lookahead trap in pipeline.md §2).
Keep hand `w()/ax()` CONFIG tables only for out-of-band fixes; the hand path and the JSON path
must not both annotate the same term.

**Roles — never let one file be both ledger and reply.** `glossary.json` is the whole-text
accumulated table and the build's only glossary input; external agents never overwrite it.
Their per-batch reply goes to `glossary_reply.json` and is folded in **term by term** by
`scripts/merge_glossary.py`, which rejects duplicate ids and accepts a new term only if it
**builds and leaves every already-accepted anchor where it is** (each candidate is
trial-built on top of the accepted set, `build_content.build(terms=…)`). An agent
re-annotating an existing concept at the same spot competes for the text — either its quota
goes unconsumed (the build fails) or it pushes the old term elsewhere (its landing changes) —
and only that term is skipped, with the reason. Nothing is guessed from string similarity: an
earlier "finds overlap" check deleted the ZH anchor of `a mug's game` (傻瓜才干的事) because
`nincompoop`'s ZH anchor is 傻瓜 — two different expressions in different ¶s — and left a
one-sided card. What the rule cannot see is the same concept re-annotated in *different*
words (`the_gaze` beside `gaze`): skim the merged list for headwords duplicating an existing
concept and fold those into the old entry by hand (move the occurrences, delete the new id,
rebuild). Before the trial builds the merger stamps `range` on every unpinned occurrence from
the pending request's filename (`combined_request_296-416.md` → `[296, 416]`; several pending
ranges → not scoped, pass `--range LO-HI` — also when re-merging after the request was
archived), existence-checks every `find` against the current pairs.json **within its scope**
(per-`pi` when pinned, inside the batch when ranged) and **drops missing occurrences with a
warning instead of crashing the build**. Nothing is written until at least one term is
accepted and the final table builds; the previous table is kept as `glossary.json.bak`.
After a successful merge it rebuilds
`content.js`, reports anchor symmetry, and archives `glossary_request*.md` into `archive/`.
This keeps a hand edit to pairs.json from being fatal: an anchor whose wording no longer
exists is pruned with a warning. When a *kept* term's zh anchor must move after a hand edit
(en unchanged),
edit its `find` in glossary.json to the new wording and rebuild.

**Audit anchors by landing spot.** Every build ends with `锚点对称性`: per term, the set of ¶s
its EN anchors landed on must equal the ZH set. A mismatch means one side hit the wrong
occurrence (an EN substring, a ZH string that recurs in an earlier ¶) and the hover card shows
on one side only — pin it with `pi` and rebuild. Equal hit *counts* do not catch this: two
misanchored terms passed a count-only check. `python -I merge_glossary.py --audit` runs just
this check against the current glossary.json.

**Serialized works — request only the new part.** Both generators take `--from N [--to M]`
(1-based whole-text ¶ numbers): `python make_glossary_request.py --from 213`,
`python make_translation_request.py --from 213 --to 260`. The emitted file
(`glossary_request_213-260.md` / `translation_request_213-260.md`) keeps whole-text ¶
numbering, so the agent's `pi`/`para` fields drop straight into the full build — never
re-request already-reviewed ¶s when appending a new installment.

**One-shot variant (single dispatch, both passes).** `scripts/make_combined_request.py
[--from N] [--to M]` emits `combined_request[_N-M].md` — Part A translation review + Part B
glossary cards, returning ONE json: `{"suggestions": […], "terms": […]}`. Save it as
`suggestions.json` and run the same applier: it applies suggestions, auto-rebuilds, then
detects the `terms` key, splits it to `glossary_reply.json`, and chains the merge
automatically (pruning anchors whose wording the suggestions changed). Trade-off vs the
split path: one dispatch and a single coherent agent voice, at the cost of glossary anchors
being chosen by the same pass that rewrites — mitigated by the merge's existence check.
Choose per batch; both paths end in the same accumulated glossary.json.

### 5. Assemble the page

Optional source-page badges: if the source is a paged PDF/scan, run
`scripts/make_page_map.py` (edit its PDF_PATH/PAGE_OFFSET/SKIP_PAGES) — it scans the PDF,
maps each first-¶-of-page to its book page (OCR-tolerant normalization: l/I/1 conflated,
hyphenated line-breaks joined), and writes `pages.json`. The build embeds it as `const PAGES`
and the template renders an “原书 p.N” badge next to the ¶ mark at each page turn (absent
when pages.json doesn't exist). Re-run it after appending installments.

Copy `assets/page_template.html` → `index.html` and edit only the marked spots: the header
title/subtitle/kicker lines, the hint line (it contains a live demo term), and the footer
(译注 / 关于本文). The template loads `content.js` at runtime and renders everything else.

The footer's scope line (e.g. “原书页 3–46” / “至第 N 页”) is batch-dependent: update it
together with the header subtitle on every installment — a finished p.3–46 page once shipped
with a footer still saying “至第 32 页”.

### 6. Verify in a browser before delivering

Serve the folder (`python -m http.server <port>`) — embedded/automation browsers usually cannot
open `file:` — then drive a browser with whatever browser tool is available and check, in order:
1. Rendered counts match the build report; **no literal `[[` remains anywhere**
   (`document.querySelectorAll('.s').some(t => t.textContent.includes('[['))`-style sweep,
   plus zero console-breaking errors).
2. Eyeball alignment: first pair, a long-sentence pair, and the pair with the most merges.
3. Hover a dotted term in each language → card appears with tag + explanation, clamped to
   the viewport; moving away hides it.
4. Toggle 双栏对照 ↔ 隐藏翻译栏 (toolbar buttons and the floating 译 button; hidden → single
   source column, no re-render — it's CSS-driven via `body[data-tz]`); narrow the viewport to
   ≈420 px → single column.
5. Position restore: scroll to mid-page, note the viewport offset of the first visible `.pair`,
   toggle, measure again — same offset (±1 px), no scrolling animation.
6. Annotation landing spots: for a few terms compare the ¶ numbers of the dotted spans on the
   EN and ZH sides — the build's audit line alone has been trusted too far.
7. Badges and ending: first and last read 原书 p.<first> / p.<last>, and the text stops where
   the installment is meant to stop.

Test quirks:
- Smooth scrolling — in automation, set `document.documentElement.style.scrollBehavior='auto'`
  before locator clicks, and move the pointer to a different position before hovering a target
  (no move = no `pointerover`). But never test a feature with the thing it depends on switched
  off: step 5 must run with smooth scrolling on, or it passes for the wrong reason.
- The browser caches `content.js` across rebuilds: before judging a page stale or fresh, fetch it
  with `fetch('content.js', {cache: 'reload'})`, or the check verifies the previous build.
- Pointer-move APIs take device pixels while page rects are CSS pixels — convert before hovering
  (pipeline.md §6); a hover that "passed" may only have landed near the term.

### 7. Deliver

Report the output folder and how to open it (double-click `index.html`; no server needed).
If a localhost preview tab is open, note it dies with the session — the folder is the
deliverable. On a serialized project, stop at the dispatch point: the request is generated,
the working folder holds only that request, and the report names the file to send and what to
bring back (`suggestions.json`).
