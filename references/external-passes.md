# External review and glossary pipeline

Read only the selected mode below. Current worked examples use en/zh storage keys;
see SKILL.md for the language-experience boundary and required workflow choice.
Detailed failure histories are retained here and in pipeline.md for maintenance.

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

**Confirm the card scope before authoring.** Reuse the user's established preferences;
otherwise ask about reader needs, term categories and explanation depth together with the
workflow-direction question. Include their choices in the generated request before dispatch.
Select and explain terms according to the actual reading need, with no density, length or
repetition target. Prefer omission to weak or redundant annotations.

Pick terms the intended reader would otherwise struggle with — for example slang,
coinages, jargon, historical or literary allusions and wordplay. Use the agreed explanation
language and enough detail to resolve the difficulty in context; do not pad to a target.
Give each concept one id and use it in both languages. Annotate repeated occurrences only
where helpful. Category tags are free-form; unknown tags receive a neutral color.

**Handing card authoring to another agent (recommended for long texts).** After `pairs.json`
exists, run `scripts/make_glossary_request.py` — it emits `glossary_request.md`: the numbered
bilingual text plus the selection/writing spec and a fixed JSON contract. Any agent that can
only see that file returns `glossary_reply.json`:

```json
{"terms": [{"id": "barbedienne", "tag": "品牌·器物", "headword": "…", "desc": "…按阅读需要撰写的解释…",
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

