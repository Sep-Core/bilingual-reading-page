# Pipeline details: alignment, annotations, pitfalls

Battle-tested conventions from the reference implementation. Follow them unless the
document forces something else.

## 1. Sentence splitting

### Source (EN) — regex-driven with abbreviation protection

```python
ABBR = ['A. E. Staley', 'p.s.i.', 'i.e.', 'C.D.', 'Mrs.', 'Mr.', 'St.']  # extend per document
def protect(s):
    for k, a in enumerate(ABBR):
        s = s.replace(a, f'\x00{k}\x01')
    return s
# split AFTER: [.!?]+ optionally followed by closing [”"')]  then whitespace,
# with lookahead: optional openers [“"'(\[]* then an ASCII capital
ends = re.finditer(r'[.!?]+[”"\')]*\s+(?=[“"\'(\[]*[A-Z])', t)
```

Why each piece exists (removing any of these caused real bugs):
- `[”"\')]*` after the punctuation — sentences can end with `."` or `).` (`…sections). My…`,
  `…it.) I felt…`). Without `)` in the closing class the two sentences silently fuse.
- Capital-letter lookahead — keeps `3.5 feet`, `62-63 p.s.i. on`, `etc. etc.` intact.
- Abbreviation protection — `A. E. Staley` would otherwise split after `E. `.
- Closer class has no `]` — `."] Capital` (a closing stage direction / bracketed note followed by
  the next sentence) does **not** split, while `". [Stage…"` does (opener `[` is in the lookahead
  class). In plays and interview transcripts EN therefore fuses at every `.]` seam while ZH still
  splits after `）`. That seam is now merged by rule (`AUTO_MERGE_ZH`, see "Merging") — before
  the rule existed one play run needed 24 hand entries there. Still spot-check every
  `.]`+capital site, not just the counts.
- `(\[]*` in the lookahead — annotations are inserted **before** splitting, so a wrapped
  sentence may start with `[[Foliated…`; the split must treat `[[` as a sentence start.

### Target (ZH) — sentence-final punctuation with two special cases

```python
# split after [。？！] + optional closing quote ”, EXCEPT:
#   [！？] + ）  → mid-sentence exclamation inside parentheses, do NOT split
#   。 + ）     → standalone parenthetical sentence (…的。）), split AFTER the ）
pat = re.compile(r'[。？！][”"]?(?!）)|[。？！][”"]?）(?![，、；：])')
```

- `求值！），环绕着…` → the `！）` is insertive; splitting there produced a segment starting
  with `，`.
- `…我是怎么知道的。）我感到…` → the sentence really ends at `）`.
- Split only on `[。？！]`, never on `；、：` — Chinese uses semicolons inside long sentences
  that correspond to one source sentence.

### Merging

When counts differ, merge adjacent segments on **one** side via a `MERGE` table
`{pair_index: [(i, i+1), …]}`. Joiner: a space for EN, an empty string for ZH. Apply merges
in reverse index order. Record merges as you discover them by comparing counts, then verify
by eye.

Two seams recur so often that they are merged by rule (`AUTO_MERGE_ZH`, on by default):
① a mid-¶ stage direction `（她停下舞步。）` joins the sentence after it (EN's
`[She stops.] The…` is one row), ② a lone trailing `……` folds into the previous row (EN keeps
its `. . . .` on the sentence). A hand `MERGE_ZH[pi]` entry replaces the automatic rule for
that ¶; `MERGE_EN` has no automatic rule. Rows are derived only through `en_rows()` /
`zh_rows()` — shared by the build, the applier and the row-level request generators.

### The counts-match trap

Both sides can lose the *same* boundary and still produce equal counts — the pairing then
looks green but is shifted by one from that paragraph on. After the script passes, print
EN/ZH segment starts side by side for: the first pair, the pair with most merges, and any
pair you edited. Read the actual text, not the numbers.

### Page-boundary cuts (serialized works)

An installment that ends at a page end must still end at a sentence end. When a sentence
straddles the break, the earlier batch carries its remainder (a few lines onto the next page)
and the next batch starts at the following sentence. Cutting at the page line produced two
dangling half-sentences — `No, she doesn't care, she's dancing` ‖ `through my gaze.`, and
`Yes, have it your` ‖ `own way, make love and get it over.` — and the second one went out as a
nonsense row (`Yes, have it your` / `对，随你的`) in an external review request. Audit: scan
every EN ¶ tail; one that ends without terminal punctuation, and is neither a heading
(`SCENE`) nor a deliberate interruption (`—`), is a cut.

## 2. Term annotations without collisions

Annotations insert `[[text|id]]` markup into the paragraph text *before* splitting.
Naive `str.replace` chains break in two ways (both happened):

1. **Self-collision**: wrapping n>1 occurrences of `Har-Tru` re-finds the occurrence inside
   the markup just inserted (`[[Har-Tru|hartru]]` contains `Har-Tru`) → nested markup.
2. **Cross-collision**: after `[[sinh|sinhcosh]]` is inserted, a later `cosh` annotation
   matches inside the id string and shreds the markup; same class as `butterfly drill`
   matching inside `[[butterfly drills|…]]`.

Fix (implemented in `scripts/build_content.py`):
- Replace with `re.sub(re.escape(old), token, text, count=n)` — one pass over the original
  string; replacements are never rescanned.
- Token format hides its payload from later finds: `STX + tid[::-1] + SEP + text[::-1] + ETX`
  (control chars + reversal). A later find can only match plain text. Detokenize to
  `[[text|id]]` at the end and assert no STX remains.
- The split regexes are chosen to be safe **with markup already present** (see §1).
- For context-wrapped finds (`known as Slug` → wrap only `Slug`), use the `ax()` escape
  hatch with an explicit replacement string, and make sure later finds cannot match inside
  earlier `ax()` output.
- **Sentence-initial terms**: a `w()` token starts with a control char, so the EN split's
  capital-letter lookahead fails right after a sentence end and silently fuses that sentence into
  the previous one. If the term begins a sentence, use `ax()` with literal `[[text|id]]` markup —
  `[` sits in the opener class, so the split still fires. ZH-side tokens are inert for `split_zh`
  (its rule has no lookahead), so `w()` is safe anywhere on the target side.
- **Automated path**: when `GLOSSARY_JSON` is set, the resolver does the wrapping itself from
  agent-authored `glossary.json` (see SKILL.md §4 for the contract) — single-pass combined regex,
  longest-match-first, per-side quotas consumed in paragraph order, `pi` pinning and `range`
  batch scoping (`_allowed_paras`), EN whole-word matching
  (`(?<![A-Za-z])…(?![A-Za-z])` — `gaze` must not hit `gazes`), and automatic literal
  markup for EN sentence-initial matches. All of §2's collision machinery still applies; the
  hand `w()/ax()` path remains for out-of-band fixes.
- **Whole-sentence finds**: agent-sent `find` strings may end in sentence-final punctuation
  (they often annotate a whole telling line). The resolver strips that trailing punctuation out
  of the markup (`[[您说——活着|to_live]]？`) — leaving it inside would let the split regexes cut
  the markup open at the `？`/`?` and corrupt the segment counts. Caught in the first real
  agent run; keep the strip rule if you ever re-implement the resolver.
- **Translation edits can move a merge point**: when an applied suggestion changes where the
  ZH sentence boundaries fall inside a paragraph (e.g. an interjection "Whew!"/"呼！" moved
  from one row to the previous), the old target-side MERGE entry for that paragraph now merges
  the *wrong* pair — counts still match, rows are silently off by one. After applying
  suggestions, eyeball every ¶ that got a row-boundary-changing edit and shift its MERGE
  index if needed. Real run: two MERGE points had to move from (3,4)/(9,10) to (2,3)/(8,9).

Every annotation is `(side, pair_index, exact_old, term_id, n)`; the script asserts each
`old` exists before replacing. A missing find is a typo in your `old` — fix the CONFIG, do
not loosen the assertion.

## 3. Glossary authoring

- One id per concept; both languages wrap to the same id (`[[easement|easements]]` and
  `[[地役权|easements]]`). Ids: lowercase `[a-z0-9_]+`.
- Card = `(tag, headword, Chinese explanation)`. Tag palette known by the template:
  俚语·口语 自造词 数学 气象·地理 历史 文学·宗教 品牌·器物 网球·棒球 术语 双关 罕见词
  农学 心理学 哲学 拉丁语 — unknown tags get a neutral color, so new categories are fine.
- Explanation style: 2–3 句中文 —— 它本义是什么 / 典故或来源 / 作者为何用在这里。
  Note scan typos in the entry and reference the 译注 instead of silently correcting.

## 4. Page template contract

`assets/page_template.html` expects `content.js` defining:

```js
const TERMS = { id: ["标签", "词头", "中文解释"], … };
const PAGES = { 1: 3, 61: 4, … };        // 1-based ¶ → book page; {} = no badges
const PARAS = [ { en: ["句子…", …], zh: ["句子…", …] }, … ];
```

(json.dumps with `ensure_ascii=False` is a valid JS literal; escape U+2028/2029.)
Edit in the template only the spots marked `<!-- ✎ 编辑 -->`: kicker/title/subtitle/hint and
the footer block. The hint line contains a live `.term` span — keep its `data-t` pointing at
a real glossary id so the demo works.

Built-in toolbar state (nothing to edit): layout mode (`brp_mode`: `side` 双栏对照 / `zhoff`
隐藏翻译栏; the old `brp_tz` key is read once for migration) and font size (`brp_fs`).
`zhoff` flips `body[data-tz]` and hides the translation via CSS only — no re-render. A
collapsible floating control (译 / A− / A＋ / ↑) appears after 420 px of scroll. When adapting
the template to another language pair, keep the `en`/`zh` data keys and CSS class names as-is
(they mean "source"/"target" throughout the JS), and relabel only the visible strings.

Page badges: the template reads `PAGES[pi+1]` (1-based ¶ → book page, built from `pages.json`)
and renders "原书 p.N" next to the ¶ mark; an empty `PAGES` renders nothing.
Position restore on toggle: `setMode` records the viewport offset of the first `.pair` below
the header, flips `body[data-tz]`, then `scrollTo`s that pair back to the same offset with
`scroll-behavior` temporarily `auto` (see §6 for why it must not animate).

## 5. Single source of truth (retrospective)

The worst failure mode of the whole pipeline was **state coupling**: content.js was both a
build artifact *and* the baseline the suggestion applier verified against. A stale content.js
made replays double-apply edits ("呼！呼！"), and the only defense was a human rule
("rebuild before the next batch") that the operator eventually violates. Fixes, in order of
preference — prefer structure over rules:

1. Verify against the canonical source (pairs.json), re-deriving rows with the build
   script's own split/merge code (`import build_content`). Replays become idempotent:
   already-applied entries simply mismatch and are rejected.
2. Automate the follow-up: the applier now reruns the build itself on success. A step the
   operator can forget should be a step that doesn't exist.
2b. Locate edits by derived-row offset, never by "k-th occurrence" of `old` in the raw
   paragraph: when a MERGE folds one of several identical rows (¶417 had TWO
   "（她停下舞步。）" rows, one merged with its neighbor), occurrence-count and
   derived-row index disagree and the edit lands on the WRONG spot — silently, since the
   substring exists. The fix: derived rows join to the raw text verbatim, so the target
   offset is just the sum of preceding row lengths; keep the row snapshot in sync after
   each applied suggestion (later suggestions in the same paragraph locate by prefix).
3. Order passes so constraints never cross: translation review **before** glossary — the
   review sees clean text (no 《》 anchors to preserve or strip), and anchors are picked on
   final wording, so anchor words stay optimizable.
4. Keep the failure messages self-sufficient: count-mismatch errors print 60-char segment
   heads so MERGE fixing doesn't rely on re-deriving indices by hand.
5. Windows: a subprocess that prints Chinese must run as
   `[sys.executable, '-I', '-X', 'utf8', script]` — without `-X utf8` the child's stdout is
   GBK, the parent's `'已写出' in stdout` success check silently fails, and a *successful*
   rebuild gets reported as "重建失败" (real run). Better still: reconfigure the process's
   own stdout once at import (`sys.stdout.reconfigure(encoding='utf-8', errors='replace')`)
   so no print can crash the tool under a GBK console — this bit three separate scripts
   before the fix became structural.
6. Derive rows in exactly one place. `en_rows()` / `zh_rows()` in build_content are the only
   row derivation; the applier **and the row-level request generators** (translation /
   combined) call them, so a request's `para`/`seg` is the page's own row number and existing
   anchors can be printed as `《词》`. Before this, the generators carried a private copy of the
   split rules and the applier read content.js — three derivations free to drift.
7. Fail before writing. merge_glossary trial-builds the candidate table
   (`build_content.build(terms=…)`) and only then touches glossary.json; the applier verifies
   every suggestion against pairs.json before it writes. A rejected reply has zero side
   effects — including the archive step: a reply whose suggestions are *all* rejected (last
   batch's file not yet replaced) leaves the request in place, and a `new` that drops an
   existing anchor word is refused before pairs.json is written. The exit code says whether
   anything is left for a human (asymmetric anchors), separately from whether the request was
   processed (archived). Pass the table through the formal `terms=` parameter — a monkeypatch
   of `load_terms` broke the moment the project and skill copies differed in signature.
8. Scope each quota to what its author saw. A ranged request shows ¶s lo–hi, but `n` resolved
   from the top of the whole text, so an anchor could land on an earlier, already-reviewed ¶
   (`gaze` on an early "gaze at each other" when the agent meant ¶417; `nincompoop` on an
   unrelated ¶'s 傻瓜 instead of ¶435). Unpinned occurrences now get `range: [lo, hi]` —
   stamped by the merger from the pending request's filename — and the resolver consumes a
   quota only inside it (`_allowed_paras`). EN finds match whole words only.
9. Audit by landing spot, not by count. `anchor_asymmetry(wraps)` compares, per term, the ¶
   sets of its EN and ZH anchors; the build prints every mismatch and `merge_glossary.py
   --audit` re-runs the check. Both misanchors above had the right number of hits on each side
   and had been reported as "all normal" on that basis.
10. Merge the recurring seams by rule (`AUTO_MERGE_ZH`): a ZH segment ending in `）` joins the
   next one, a lone trailing `……` joins the previous one. One play run had needed 24 hand
   entries at exactly these seams.
11. End installments at sentence boundaries. A sentence straddling a page break belongs whole
   to the earlier batch; cutting at the page line left two half-sentences dangling across two
   installments (the tail-scan audit is in §1).
12. Prove the sync. After copying a script or template into the skill, run the skill's copy on
   the project's data and byte-compare the output; apply multi-point edits with an asserting
   patch script. Both rules come from the same incident class — a change reported as applied
   that was not (the skill's build script lacked a whole round of features; a "60-char preview"
   patch had matched nothing).
13. Reposition instantly, don't animate. Switching layouts changes the column width and line
   heights, which drags the viewport; `setMode` anchors the first visible pair and jumps back
   to its offset with smooth scrolling temporarily off. Animating that return read as a jump,
   because nothing else on screen moves — an instant jump is invisible.
14. When a convention is renamed, grep the text that quotes it: the ledger/reply split renamed
   the glossary reply to `glossary_reply.json`, yet the glossary request generator kept telling
   the agent to save as `glossary.json` — i.e. to overwrite the accumulated table.
15. Decide duplicates by building, not by string similarity. The merge used to prune any new
   anchor whose find overlapped an existing same-side find (substring either way) — a guess
   that "same concept, new id". It deleted the ZH anchor of `a mug's game`（傻瓜才干的事）
   because `nincompoop`'s ZH anchor is 傻瓜, leaving an EN-only card, while catching the real
   re-annotation in the same reply (`racks and prongs and garrotes` beside `racks`) only by
   coincidence. Now each new term is trial-built on top of the accepted set and accepted only
   if the build passes and no accepted anchor moves — the two actual failure modes of
   stacking, checked where they happen. Side benefit: one bad term no longer blocks the batch.

## 6. Browser verification quirks (embedded / automation browser)

- `file:` URLs are not navigable — serve with `python -m http.server <port>`. The server dies
  with its session — on long projects `curl` the port first and restart it if needed.
- Smooth scrolling stalls locator-based clicks (e.g. Playwright): set
  `document.documentElement.style.scrollBehavior='auto'` first (test-only; harmless to users).
  But never test a feature with the thing it depends on switched off: the toggle's position
  restore looked fine in a test that had disabled smooth scrolling, and glided visibly for the
  user once it was on.
- CSS `scroll-behavior: smooth` also turns a *programmatic* `scrollTo` into an animated glide —
  wrap measured programmatic scrolls in a temporary `'auto'` (that is what `setMode` does).
- When the pane is not being painted (occluded, or in the background while you work) the page
  runs without frames: `requestAnimationFrame` never fires, timers are throttled (a 100 ms
  `setTimeout` took ~380 ms), CSS transitions don't advance, `screenshot()` times out after
  30 s, and programmatic scrolls may not apply. The template therefore uses no `rAF` at all —
  the floating control steps with `setInterval`, and the hover card adds `show` synchronously
  after a forced layout read. In that state verify at the DOM level (class, content, bounding
  box), say that the visual check could not be taken, and don't retry the screenshot.
- Programmatic scrolls fire no `scroll` events in synthetic paths: sync scroll-dependent state
  explicitly after one (the floating control's `scrolled` class does).
- The browser caches `content.js` across rebuilds: fetch it with
  `fetch('content.js', {cache: 'reload'})` before judging a page stale, or the check verifies
  the previous build.
- The pointer-move API takes **device pixels**; `getBoundingClientRect()` gives **CSS pixels**.
  Convert with `k = (tool-reported viewport width in device px) / innerWidth` — under display
  scaling `devicePixelRatio` was 0.909 and the pointer landed one line below the term (an
  earlier hover had "passed" only by luck). When a coordinate-driven check misbehaves, log the
  `pointermove` client coordinates before anything else.
- Move the pointer to a *different* position before hovering a target — no pointer movement,
  no `pointerover`.
- After reload the pointer stays where it was; events won't refire at identical coordinates.
