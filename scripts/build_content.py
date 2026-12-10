#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""双语交互阅读页 · 数据构建脚本（复制到输出目录后按 CONFIG 修改再运行）

用法：
  1. 双语文档存段落对：SOURCE='docx'（交错段落）或 SOURCE='pairs'（pairs.json，
     单语文档先自行翻译）；2. 术语注释二选一：GLOSSARY_JSON 填累积术语表
     glossary.json（外部答卷保存为 glossary_reply.json，经 merger 合入）（任务书由 make_glossary_request.py / make_combined_request.py 生成，
     推荐），或留空用下方手写 GLOSSARY/ANNOTATIONS；3. `python build_content.py`
     —— 断言全部通过后写出 content.js；4. 把 assets/page_template.html 复制为 index.html
     并改标记处。

详见技能 references/pipeline.md（分句正则的来历、合并约定、标注防冲突机制、
句首术语 token 陷阱、整句 find 尾部标点剥离、单一事实源原则）。
"""
import json, re, sys, zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

try:                                   # Windows GBK 控制台防崩：进程级转 UTF-8 输出
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

# ══════════════════════════════════ CONFIG ══════════════════════════════════
SOURCE       = 'pairs'            # 'docx' 或 'pairs'
DOCX_PATH    = '../某文档.docx'    # SOURCE='docx' 时生效
DOCX_W       = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
DOCX_PAIR_START = 4               # 第一组“源语言段落”的行下标（0 基）
DOCX_PAIR_COUNT = 26              # 段落对数量（其后每行依次为译文段）
PAIRS_JSON   = 'pairs.json'       # SOURCE='pairs' 时生效

GLOSSARY_JSON = ''                # 累积术语表 glossary.json（批次答卷先由 merger 合入）；留空用手写表格
PAGES_JSON    = 'pages.json'      # 段→原书页码（make_page_map.py 生成；缺失则页面无页码标记）

# 分句数不等的段落：把相邻句合并为同一段显示。joiner 自动取英文空格/中文空串。
MERGE_EN = {}   # 例：{7: [(1, 2)], 23: [(0, 1)]}
MERGE_ZH = {}   # 例：{1: [(1, 2)], 12: [(3, 4)]}；只在自动规则（下）覆盖不到的错位处手工登记
# 自动合并（未在 MERGE_ZH 手工登记的段才生效；已有手工条目原样保留）：
#   ① 段中的“（舞台指示。）”与其后一句并为一行——英文分句正则不在 “.] 大写” 处切分，
#      舞台指示天然与其后台词同行，中文侧却在“。）”后切开；
#   ② 段尾孤立的“……”并回上一句——英文的 “. . . .” 留在句尾，不会单独成行。
# 行数是否相等仍由构建断言把关；行内是否真的对应，仍须按 pipeline.md §1 抽查。
AUTO_MERGE_ZH = True

# 术语表（GLOSSARY_JSON 为空时使用）：id -> [标签, 词头, 中文解释]。id 用小写字母数字下划线。
GLOSSARY = {
    # 'jones': ('俚语·口语', 'jones（上瘾）', '美式俚语：强烈的瘾头、渴求。……'),
}

# 标注表（GLOSSARY_JSON 为空时使用）：w(侧, 段落号, 精确子串, 术语id, 前 n 处)；
# ax(侧, 段落号, 旧串, 含[[..|..]]的新串) —— 句首术语必须用 ax（token 会破坏分句大写前瞻）。
ANNOTATIONS = []
def w(side, pi, find, tid, n=1):   ANNOTATIONS.append((side, pi, find, tid, n))
def ax(side, pi, old, new, n=1):   ANNOTATIONS.append((side, pi, (old, new), None, n))
# 例：w('en', 0, 'jones', 'jones');  w('zh', 0, '上了瘾', 'jones')
# ═════════════════════════════════════════════════════════════════════════════

OUT = Path(__file__).resolve().parent / 'content.js'
STX, SEP, ETX = '\x02', '\x03', '\x04'
_TOKEN_RE = re.compile(STX + r'([a-z0-9_]+)' + SEP + r'(.*?)' + ETX)
_INITIAL_EN = re.compile(r'[.!?]+[”"\')]*\s+$')   # 句边界 ＋ 紧随的空白 → 之后即句首

def _token(find, tid):
    return STX + tid[::-1] + SEP + find[::-1] + ETX   # 倒序存放，后续 find 不会命中 token 内部

def _detokenize(text):
    text = _TOKEN_RE.sub(lambda m: f'[[{m.group(2)[::-1]}|{m.group(1)[::-1]}]]', text)
    assert STX not in text, f'残留未转换 token: {text[:80]!r}'
    return text

# ---------- 读取 ----------
def load_docx_paras(path):
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read('word/document.xml'))
    return [''.join(t.text or '' for t in p.iter(DOCX_W + 't'))
            for p in root.iter(DOCX_W + 'p')]

def load_pairs():
    if SOURCE == 'docx':
        raw = load_docx_paras(Path(__file__).resolve().parent / DOCX_PATH)
        end = DOCX_PAIR_START + DOCX_PAIR_COUNT * 2
        body = raw[DOCX_PAIR_START:end]
        assert len(body) == DOCX_PAIR_COUNT * 2, f'docx 可用段落数不足：{len(body)}'
        return [({'en': body[i], 'zh': body[i + 1]}) for i in range(0, len(body), 2)]
    data = json.loads((Path(__file__).resolve().parent / PAIRS_JSON).read_text(encoding='utf-8'))
    return [({'en': p['en'], 'zh': p['zh']}) for p in data]

# ---------- glossary.json 路径 ----------
def _allowed_paras(o, n_pairs, tid=''):
    """occurrence 的可落段集合（0 基）；None = 全篇。
    "pi": N 钉单段；"range": [lo, hi] 限定连载批次（1 基、闭区间）——外部 agent 只看到本批段落，
    它写的 n 是“本批内的处数”，若不限范围会从全篇开头数，落到早已审校过的旧段或巧合子串上。"""
    if 'pi' in o:
        assert isinstance(o['pi'], int) and 1 <= o['pi'] <= n_pairs, f'{tid}: pi={o["pi"]} 超出段落范围'
        return {o['pi'] - 1}
    if 'range' in o:
        lo, hi = o['range']
        assert 1 <= lo <= hi <= n_pairs, f'{tid}: range={o["range"]} 超出段落范围'
        return set(range(lo - 1, hi))
    return None

def load_terms(pairs):
    data = json.loads((Path(__file__).resolve().parent / GLOSSARY_JSON).read_text(encoding='utf-8'))
    terms = data['terms']
    seen = set()
    for t in terms:
        tid = t['id']
        assert re.fullmatch(r'[a-z][a-z0-9_]*', tid), f'illegal id: {tid!r}'
        assert tid not in seen, f'duplicate id: {tid}'
        seen.add(tid)
        assert t['tag'] and t['headword'] and t['desc'], f'{tid}: tag/headword/desc 不得为空'
        assert t['occurrences'], f'{tid}: 缺 occurrences'
        for o in t['occurrences']:
            assert o['side'] in ('en', 'zh'), f'{tid}: side 只能是 en/zh'
            assert o['find'], f'{tid}: find 不得为空'
            assert o['n'] >= 1, f'{tid}: n 须 ≥1'
            _allowed_paras(o, len(pairs), tid)            # pi / range 取值校验
    return terms

def resolve_annotations(pairs, terms):
    """glossary.json → 包裹接线（规则见 SKILL.md / pipeline.md §2–§3）：
    按段序走查、配额、最长匹配优先、pi 钉段 / range 限定批次、英文整词匹配、
    句首字面标注、句尾标点剥离。"""
    glossary = {t['id']: [t['tag'], t['headword'], t['desc']] for t in terms}
    remaining, keys_order, allowed = {}, [], {}
    for t in terms:
        for o in t['occurrences']:
            key = (o['side'], o['find'], t['id'])
            remaining[key] = remaining.get(key, 0) + o['n']
            keys_order.append(key)
            if 'pi' in o or 'range' in o:
                a = _allowed_paras(o, len(pairs), t['id'])
                allowed[key] = a if key not in allowed else allowed[key] | a

    def _ok(k, pi):                                          # 配额未尽，且该段在允许范围内
        return remaining[k] > 0 and (k not in allowed or pi in allowed[k])

    wraps, misses = [], []
    for side in ('en', 'zh'):
        for pi, p in enumerate(pairs):
            active = [k for k in keys_order if k[0] == side and _ok(k, pi)]
            if not active:
                continue
            active.sort(key=lambda k: -len(k[1]))          # 最长匹配优先
            alt = '|'.join(re.escape(k[1]) for k in active)
            if side == 'en':      # 英文整词匹配：避免 gaze 误中 gazes、rack 误中 racket
                alt = r'(?<![A-Za-z])(?:' + alt + r')(?![A-Za-z])'
            pat = re.compile(alt)
            text = p[side]

            def repl(m):
                find = m.group(0)
                for k in keys_order:
                    if k[0] == side and k[1] == find and _ok(k, pi):
                        remaining[k] -= 1
                        literal = (side == 'en'
                                   and (m.start() == 0 or _INITIAL_EN.search(text[:m.start()])))
                        # find 以句末标点结尾（整句标注）时，标点留在标记外，
                        # 否则分句正则会在标记内部的 。？！ 处把标记切碎
                        tail = ''
                        body = find
                        m2 = re.search(r'[。？！.!?]+[”"’)」]*$', find)
                        if m2:
                            body, tail = find[:m2.start()], find[m2.start():]
                        wraps.append((side, pi, find, k[2], literal))
                        if literal:
                            return f'[[{body}|{k[2]}]]' + tail
                        return _token(body, k[2]) + tail
                return m.group(0)                           # 配额尽 → 保持素文本

            p[side] = pat.sub(repl, text)

    for key, n in remaining.items():                        # 未消费配额 → 命中失败
        if n > 0:
            side, find, tid = key
            where = ''
            if key in allowed:
                a = sorted(x + 1 for x in allowed[key])
                where = f'（限定 #{a[0]}' + (f'–#{a[-1]}' if len(a) > 1 else '') + '）'
            misses.append(f'  [{tid}] {side} “{find}” {where}差 {n} 处未命中')
    assert not misses, '标注 find 未命中（须逐字复制原文）:\n' + '\n'.join(misses)
    return glossary, wraps

def anchor_asymmetry(wraps):
    """英中落点不在同一组段落的术语——悬浮卡两侧对不上，属定位错误（如英文误中子串、
    中文同词在别段先出现）。只数“英中各有几处”查不出这类问题，必须比落点。"""
    pos = {}
    for side, pi, find, tid, _ in wraps:
        pos.setdefault(tid, {'en': set(), 'zh': set()})[side].add(pi + 1)
    return {tid: (sorted(v['en']), sorted(v['zh'])) for tid, v in pos.items() if v['en'] != v['zh']}

# ---------- 手写表格路径 ----------
def apply_annotations(text, pi, side):
    for s, p, old, tid, n in ANNOTATIONS:
        if s != side or p != pi:
            continue
        if tid is None:                              # ax：显式替换串（含 [[..|..]]）
            o, new = old
            if text.count(o) < 1:
                raise AssertionError(f'NOT FOUND: side={side} pair={pi} find={o!r}')
            text = text.replace(o, new, n)
        else:
            if old not in text:
                raise AssertionError(f'NOT FOUND: side={side} pair={pi} find={old!r}')
            tok = _token(old, tid)
            text = re.sub(re.escape(old), lambda m: tok, text, count=n)
    return _detokenize(text)

# ---------- 分句（细节见 references/pipeline.md，勿凭记忆重写正则） ----------
def _protect(s, abbr):
    for k, a in enumerate(abbr):
        s = s.replace(a, f'\x00{k}\x01')
    return s
def _restore(s, abbr):
    return re.sub(r'\x00(\d+)\x01', lambda m: abbr[int(m.group(1))], s)

LATIN_ABBR = ['p.s.i.', 'i.e.', 'e.g.', 'C.D.', 'Mrs.', 'Mr.', 'Dr.', 'St.', 'Jr.']

def split_en(text, abbr=()):
    t = _protect(text, list(LATIN_ABBR) + list(abbr))
    ends = [m.end() for m in re.finditer(r'[.!?]+[”"\')]*\s+(?=[“"\'(\[]*[A-Z])', t)]
    segs, last = [], 0
    for e in ends:
        segs.append(t[last:e]); last = e
    segs.append(t[last:])
    return [_restore(x.strip(), list(LATIN_ABBR) + list(abbr)) for x in segs if x.strip()]

def split_zh(text):
    pat = re.compile(r'[。？！][”"]?(?!）)|[。？！][”"]?）(?![，、；：])')
    ends = [m.end() for m in pat.finditer(text)]
    segs, last = [], 0
    for e in ends:
        segs.append(text[last:e]); last = e
    segs.append(text[last:])
    return [x.strip() for x in segs if x.strip()]

def _merge(segs, ms, joiner):
    if not ms:
        return segs
    out = list(segs)
    for i, j in sorted(ms, reverse=True):
        out[i:i + 2] = [out[i] + joiner + out[j]]
    return out

def _auto_zh(segs):
    ms = [(i, i + 1) for i, s in enumerate(segs[:-1]) if s.endswith('）')]
    if len(segs) >= 2 and set(segs[-1]) <= set('….'):
        ms.append((len(segs) - 2, len(segs) - 1))
    return ms

def zh_merges(pi, zh_segs):
    """该段中文侧应采用的合并表（手工优先，其次自动）。
    构建、apply_translation_suggestions、任务书生成器共用——句行编号必须处处一致。"""
    if pi in MERGE_ZH:
        return MERGE_ZH[pi]
    if AUTO_MERGE_ZH:
        return _auto_zh(zh_segs)
    return []

def en_rows(pi, en_text):
    """英文侧最终句行（页面双栏逐行的呈现单位）。"""
    return _merge(split_en(en_text), MERGE_EN.get(pi, []), ' ')

def zh_rows(pi, zh_text):
    """中文侧最终句行——与 en_rows 等长（构建断言保证）。"""
    segs = split_zh(zh_text)
    return _merge(segs, zh_merges(pi, segs), '')

# ---------- 组装 ----------
def build(terms=None):
    """terms：直接给定术语表（merge_glossary 的试构建用）；None = 按 CONFIG 读取并校验。"""
    pairs = load_pairs()
    if GLOSSARY_JSON:
        glossary, wraps = resolve_annotations(pairs, terms if terms is not None else load_terms(pairs))
    else:
        glossary, wraps = GLOSSARY, []
        for pi, p in enumerate(pairs):
            p['en'] = apply_annotations(p['en'], pi, 'en')
            p['zh'] = apply_annotations(p['zh'], pi, 'zh')

    out, report = [], []
    for pi, p in enumerate(pairs):
        en_segs = en_rows(pi, _detokenize(p['en']))
        zh_segs = zh_rows(pi, _detokenize(p['zh']))
        if len(en_segs) != len(zh_segs):
            raise AssertionError(
                f'pair {pi} (#{pi + 1}): EN {len(en_segs)} vs ZH {len(zh_segs)} 段数不一致\n'
                f'EN: {[s[:60] for s in en_segs]}\nZH: {[s[:60] for s in zh_segs]}')
        report.append(len(en_segs))
        out.append({'en': en_segs, 'zh': zh_segs})
    return out, report, glossary, wraps

def dump_js(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':')) \
               .replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')

def main():
    paras, report, glossary, wraps = build()
    total = sum(report)
    marks = sum(1 for p in paras for side in 'en zh'.split() for s in p[side] if '[[' in s)
    print('句对统计:', list(enumerate(report)))
    src = 'glossary.json' if GLOSSARY_JSON else '手写表格'
    print(f'共 {len(paras)} 组段落，{total} 个句对，{len(glossary)} 条术语注释（{src}），'
          f'{len(wraps) if GLOSSARY_JSON else len(ANNOTATIONS)} 处标注（含标注段 {marks} 段）')
    loc = {}
    for s, p, f, t, _ in wraps:
        loc.setdefault((t, s), []).append(f'#{p + 1}')
    print('包裹位置:')
    for (tid, side), ps in loc.items():
        print(f'  [{tid}] {side}: ' + ' '.join(ps))
    asym = anchor_asymmetry(wraps)
    print('锚点对称性: ' + ('英中落点全部一致' if not asym else f'{len(asym)} 条术语英中落点不一致（见下）'))
    for tid, (e, z) in asym.items():
        print(f'  [锚点不对称] {tid}: en {e}  zh {z}')
    # 未知术语 id 检查（手写路径）
    used = set(re.findall(r'\[\[[^|\]]+\|([A-Za-z0-9_]+)\]\]', dump_js(paras)))
    unknown = used - set(glossary)
    assert not unknown, f'标注引用了 GLOSSARY 中不存在的 id: {sorted(unknown)}'
    pages = {}
    ppath = Path(__file__).resolve().parent / PAGES_JSON
    if ppath.exists():
        pages = {int(k): v for k, v in json.loads(ppath.read_text(encoding='utf-8')).items()}
    OUT.write_text('/* 自动生成：python build_content.py（句级对齐 + 术语标注） */\n'
                   'const TERMS = ' + dump_js(glossary) + ';\n'
                   'const PAGES = ' + dump_js(pages) + ';\n'
                   'const PARAS = ' + dump_js(paras) + ';\n', encoding='utf-8')
    print('已写出', OUT)
    print('提示：断言通过≠对齐正确。请按 references/pipeline.md §1 抽查几组段落的分段文本。')

if __name__ == '__main__':
    sys.exit(main())
