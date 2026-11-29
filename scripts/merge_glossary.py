#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把外部注释 agent 的单次答卷（glossary_reply.json）合并进全篇累积的 glossary.json。

角色分工（glossary.json 只做“全篇累积、构建输入”这一个角色）：
  glossary.json        全篇累积术语表（构建脚本的唯一输入，外部 agent 永不覆盖）
  glossary_reply.json  单次外部答卷（{"terms": [...]}，格式同任务书契约）

合并规则：
  - id 重复 → 跳过（同一概念应修旧条目而非新增）
  - 范围限定：未钉 pi 的锚点自动打上本批的 "range": [lo, hi]（取自工作目录里待回收的请求
    文件名，如 combined_request_296-416.md）。agent 只看到本批段落，它写的 n 是“本批内的
    处数”；不限范围的话解析器会从全篇开头数，落到早已审校过的旧段或巧合子串上
    （实战事故：gaze 落到 "gaze at each other"、nincompoop 落到别段的“傻瓜”）
  - 存在性校验：find 必须在当前 pairs.json 的允许范围内出现，未命中则剔除并警告
  - 逐条试构建：新术语必须能构建，且不改动任何已接受术语的落点，否则只跳过这一条。
    与已有术语争抢同一处文本（同一概念的重复标注、find 互相包含）时，要么配额落空构建
    失败，要么把旧术语挤到别处——两种都在这里被拦下。不按“find 字符串互含”猜重复：
    那会把只是译文中共用一个词的无关术语误删（“傻瓜”误伤“傻瓜才干的事”），留下残卡
  - 试构建通过才落盘（行数、锚点失配都在试构建里断言），不会留下半合并状态
  - 合并后报告锚点对称性：英中落点不在同一组段落的术语逐条列出

用法：
  python -I merge_glossary.py                      # 读 glossary_reply.json，范围自动推断
  python -I merge_glossary.py 答卷.json --range 296-416
  python -I merge_glossary.py --audit              # 只审计现有 glossary.json，不合并
"""
import json, re, subprocess, sys
from pathlib import Path

try:                                   # Windows GBK 控制台防崩：进程级转 UTF-8 输出
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_content as bc

ID_RE = re.compile(r'[a-z][a-z0-9_]*')
RANGE_RE = re.compile(r'_(\d+)-(\d+)\.md$')
ANCHOR_ASYMMETRY = {}                   # 最近一次合并/审计发现的英中落点不一致（id → (en, zh)）


def infer_range(here):
    """从待回收的请求文件名取本批范围；没有或不止一个则返回 None（提示后不限定）。"""
    found = set()
    for pat in ('combined_request_*.md', 'glossary_request_*.md'):
        for f in here.glob(pat):
            m = RANGE_RE.search(f.name)
            if m:
                found.add((int(m.group(1)), int(m.group(2))))
    if len(found) == 1:
        return found.pop()
    if len(found) > 1:
        print(f'[提示] 工作目录里有多个不同范围的待回收请求 {sorted(found)}，无法自动限定；'
              f'如需限定请加 --range LO-HI')
    return None


def _scope_texts(pairs, o):
    """该 occurrence 允许落到的文本（存在性校验用）。"""
    allowed = bc._allowed_paras(o, len(pairs))
    idxs = range(len(pairs)) if allowed is None else sorted(allowed)
    return [pairs[i][o['side']] for i in idxs]


def _validate_build(terms):
    """用候选术语表试构建（不落盘）。失配在此抛出构建脚本的断言。
    走正式接口 build(terms=…)——不要替换 load_terms：项目版与 skill 版的签名不同，会崩。"""
    return bc.build(terms=terms)       # (paras, report, glossary, wraps)


def _landing(wraps):
    """术语 → 两侧落点段落集合 {'en': {pi…}, 'zh': {pi…}}（pi 为 0 基）。"""
    pos = {}
    for side, pi, _find, tid, _lit in wraps:
        pos.setdefault(tid, {'en': set(), 'zh': set()})[side].add(pi)
    return pos


def report_asymmetry(wraps):
    """打印英中落点不一致的术语；返回不一致条数。"""
    global ANCHOR_ASYMMETRY
    ANCHOR_ASYMMETRY = bc.anchor_asymmetry(wraps)
    if ANCHOR_ASYMMETRY:
        print(f'[锚点不对称] {len(ANCHOR_ASYMMETRY)} 条术语的英中落点不在同一组段落（悬浮卡两侧对不上）:')
        for tid, (e, z) in ANCHOR_ASYMMETRY.items():
            print(f'  [{tid}] en {e}  zh {z}')
    else:
        print('锚点对称性: 英中落点全部一致')
    return len(ANCHOR_ASYMMETRY)


def validate_and_merge(reply_path='glossary_reply.json', run_build=True,
                       archive_patterns=('glossary_request*.md',), rng=None):
    """archive_patterns：处理成功后要归档的请求文件 glob（apply 串联调用时传 ()，
    由 apply 统一归档 combined/translation 请求）。rng：(lo, hi) 或 None=自动推断。"""
    here = Path(__file__).resolve().parent
    pairs = json.loads((here / 'pairs.json').read_text(encoding='utf-8'))
    gloss = json.loads((here / 'glossary.json').read_text(encoding='utf-8'))

    try:                                # 基线：现有术语表本身必须能构建，否则先修它
        _, _, _, base_wraps = _validate_build(gloss['terms'])
    except AssertionError as e:
        print('现有 glossary.json 无法通过构建，先修复再合并:\n' + str(e))
        return gloss, False
    landing = _landing(base_wraps)      # 已接受术语的落点；新术语不得改动其中任何一条

    rp = Path(reply_path)
    if not rp.is_absolute():
        rp = here / rp
    reply = json.loads(rp.read_text(encoding='utf-8'))
    terms = reply.get('terms', [])
    if not terms:
        print(f'[跳过] {rp.name} 无 terms，未做合并')
        return gloss, True

    if rng is None:
        rng = infer_range(here)
    print('本批锚点范围: ' + (f'#{rng[0]}–#{rng[1]}（未钉 pi 的锚点只在此范围内落点）' if rng else '未限定（全篇）'))

    known = {t['id'] for t in gloss['terms']}
    accepted, skipped = [], []
    for t in terms:
        tid = t.get('id', '')
        if not ID_RE.fullmatch(tid or ''):
            skipped.append((tid, 'id 不合法')); continue
        if tid in known:
            skipped.append((tid, 'id 已存在（同一概念请修旧条目，不要新增）')); continue
        if not (t.get('tag') and t.get('headword') and t.get('desc')):
            skipped.append((tid, 'tag/headword/desc 不得为空')); continue
        occ, bad = [], []
        for o in t.get('occurrences', []):
            side, find = o.get('side'), o.get('find', '')
            if side not in ('en', 'zh') or not find:
                bad.append(f'{side}“{find}”格式非法'); continue
            if rng and 'pi' not in o and 'range' not in o:
                o['range'] = list(rng)          # 配额限定在 agent 看到的范围内
            try:
                texts = _scope_texts(pairs, o)
            except AssertionError as e:         # pi/range 越界
                bad.append(f'{side}“{find}” {e}'); continue
            if any(find in s for s in texts):
                occ.append(o)
            else:
                where = f'#{o["pi"]} ' if o.get('pi') else (f'#{o["range"][0]}–#{o["range"][1]} ' if o.get('range') else '')
                bad.append(f'{where}{side}“{find}”未命中（译文可能已被建议改写）')
        for b in bad:
            print(f'[警告] [{tid}] 剔除未命中锚点: {b}')
        if not occ:
            skipped.append((tid, '没有可用锚点')); continue
        t['occurrences'] = occ

        try:
            _, _, _, wraps = _validate_build(gloss['terms'] + accepted + [t])
        except AssertionError as e:
            skipped.append((tid, '加入后构建不通过（多半与已有术语争抢同一处文本）: '
                               + str(e).strip().splitlines()[-1].strip())); continue
        new_landing = _landing(wraps)
        moved = sorted(k for k, v in landing.items() if new_landing.get(k) != v)
        if moved:
            skipped.append((tid, '会改动已有术语的落点（争抢同一处文本）: ' + ', '.join(moved))); continue
        accepted.append(t)
        landing = new_landing
        known.add(tid)

    for tid, why in skipped:
        print(f'[跳过] {tid}: {why}')
    if not accepted:
        print('没有新术语被合并')
        return gloss, True

    gloss['terms'] = gloss['terms'] + accepted
    _, _, _, wraps = _validate_build(gloss['terms'])     # 逐条试构建已验证；这里只取 wraps 供审计
    (here / 'glossary.json.bak').write_bytes((here / 'glossary.json').read_bytes())
    (here / 'glossary.json').write_text(json.dumps(gloss, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'已合并 {len(accepted)} 条术语: ' + ', '.join(t['id'] for t in accepted)
          + f'（glossary.json 现 {len(gloss["terms"])} 条；旧表备份 glossary.json.bak）')
    report_asymmetry(wraps)

    if run_build:
        r = subprocess.run([sys.executable, '-I', '-X', 'utf8', 'build_content.py'],
                           cwd=here, capture_output=True, text=True, encoding='utf-8', errors='replace')
        if r.returncode != 0 or '已写出' not in (r.stdout or ''):
            print('重建 content.js 失败:\n' + ((r.stdout or '') + (r.stderr or ''))[-800:])
            return gloss, False
        print('已重建 content.js')
    if archive_patterns:
        import apply_translation_suggestions as _ats
        _ats.archive_requests(*archive_patterns)
    return gloss, True


def audit_only():
    try:
        _, _, _, wraps = _validate_build(
            json.loads((HERE / 'glossary.json').read_text(encoding='utf-8'))['terms'])
    except AssertionError as e:
        print('当前 glossary.json 无法通过构建:\n' + str(e))
        return 1
    return 1 if report_asymmetry(wraps) else 0


def main():
    args = sys.argv[1:]
    rng = None
    if '--range' in args:
        i = args.index('--range')
        lo, hi = args[i + 1].split('-')
        args[i:i + 2] = []
        rng = (int(lo), int(hi))
    if '--audit' in args:
        return audit_only()
    reply = args[0] if args else 'glossary_reply.json'
    _, ok = validate_and_merge(reply, rng=rng)
    return 0 if (ok and not ANCHOR_ASYMMETRY) else 1


if __name__ == '__main__':
    sys.exit(main())
