#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把翻译建议 agent 返回的 suggestions.json 校验并应用到 pairs.json。

单一事实源：校验与定位都基于 pairs.json 按构建脚本同款分句/合并规则派生的句行
（import 本目录 build_content 的 split_zh/split_en 与 MERGE 表），不依赖 content.js
的新旧——重复运行、漏重建都不会造成双重应用（已应用条目会因 old 不符被拒）。

校验（逐条）：para/seg 越界拒绝；en/old 与派生句行逐字一致（自动剥除 agent 复制进的
《》标记）；new 不得等于 old、不得含 [[；new 须保留该句行已有的注释锚点词
（丢了会让构建 find 未命中——写盘前就拒绝）。
应用：按派生句行在段内的偏移定位，整行替换为 new；
写盘前备份 pairs.json → pairs.json.bak。有应用则自动重跑 build_content.py 重建页面
（重建失败——如句行边界变化导致 MERGE 失配——会提示按报错修 MERGE 后重跑构建）。
建议全部被拒（典型的“上一批旧答卷尚未替换”）视为过期答卷：不合并 terms、不归档
请求文件、非零退出——不成功的答卷不留任何痕迹。

用法：`python -I apply_translation_suggestions.py`
退出码：0 = 全部处理完且锚点英中落点一致；1 = 有被整体拒绝的答卷、合并失败或锚点不对称
（后面两种请求文件照常归档，按输出提示修复即可）。
"""
import json, re, shutil, subprocess, sys
from pathlib import Path

try:                                   # Windows GBK 控制台防崩：进程级转 UTF-8 输出
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_content as bc   # 复用同目录构建脚本的分句/合并规则与 MERGE 表

unmark = lambda s: s.replace('《', '').replace('》', '')
MARK = re.compile(r'\[\[([^|\]]+)\|([A-Za-z0-9_]+)\]\]')

def archive_requests(*patterns):
    """答卷处理成功后把对应请求文件移入 archive/——工作目录里只留当前待发的请求，
    防止把旧段落的任务书误发给外部 agent（真实事故：新旧 translation_request 混放）。"""
    here = Path(__file__).resolve().parent
    arc = here / 'archive'
    arc.mkdir(exist_ok=True)
    import time
    moved = []
    for pat in patterns:
        for f in here.glob(pat):
            dest = arc / f.name
            if dest.exists():                       # 同名旧档 → 加时间戳防覆盖
                dest = arc / f'{f.stem}_{time.strftime("%Y%m%d-%H%M%S")}{f.suffix}'
            f.rename(dest)
            moved.append(f'{f.name} → archive/{dest.name}')
    if moved:
        print('已归档请求文件（防误发旧文件）:')
        for m in moved:
            print(' ', m)

def derived_rows(pairs):
    """pairs.json → 与页面呈现一致的句行（无注释标记）。"""
    return [bc.zh_rows(pi, p['zh']) for pi, p in enumerate(pairs)]

def row_anchor_words(pairs):
    """每个中文句行里已有的注释锚点词（取自带标记的页面句行）。
    构建当前跑不通、或某段带标记句行拼不回原文时，对应位置为 None（只做基本校验）。"""
    try:
        built = bc.build()[0]
    except Exception as e:
        print(f'[提示] 当前构建未通过（{type(e).__name__}），跳过锚点词保留检查')
        return [None] * len(pairs)
    out = []
    for pi, p in enumerate(pairs):
        rows = built[pi]['zh']
        aligned = MARK.sub(r'\1', ''.join(rows)) == p['zh']
        out.append([set(m.group(1) for m in MARK.finditer(r)) for r in rows] if aligned else None)
    return out

def main():
    here = Path(__file__).resolve().parent
    raw = json.loads((here / 'suggestions.json').read_text(encoding='utf-8'))
    sugg = raw['suggestions']
    # 一次性路径：联合答卷同时带 terms → 拆出到 glossary_reply.json，
    # 建议+重建成功后自动串联合并（merge_glossary 负责存在性校验与兜底构建）
    pending_terms = raw.get('terms')
    if pending_terms is not None:
        (here / 'glossary_reply.json').write_text(
            json.dumps({'terms': pending_terms}, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f'答卷含 terms（{len(pending_terms)} 条）→ 已拆出 glossary_reply.json，'
              f'将在建议应用后自动合并')
    pairs = json.loads((here / 'pairs.json').read_text(encoding='utf-8'))
    rows = derived_rows(pairs)
    anchors = row_anchor_words(pairs)

    applied, rejected = [], []
    for s in sugg:
        tag = f"#{s.get('para')}-{s.get('seg')}"
        pi, si = s.get('para', 0) - 1, s.get('seg', 0) - 1
        why = None
        if not (0 <= pi < len(rows)) or not (0 <= si < len(rows[pi])):
            why = 'para/seg 越界'
        else:
            s['en'], s['old'], s['new'] = unmark(s.get('en', '')), unmark(s.get('old', '')), unmark(s.get('new', ''))
            en_rows = bc.en_rows(pi, pairs[pi]['en'])
            if s['en'] != en_rows[si]:
                why = 'en 与当前文本不符（建议已过期或未逐字复制）'
            elif s['old'] != rows[pi][si]:
                why = 'old 与当前译文不符（建议已过期或未逐字复制）'
            elif s['new'] == s['old']:
                why = 'new 与 old 相同'
            elif '[[' in s['new']:
                why = 'new 含标记符号'
            else:
                # 已有注释的锚点词必须留在 new 里，否则下一次构建 find 未命中
                words = anchors[pi][si] if (anchors[pi] is not None and si < len(anchors[pi])) else ()
                lost = [w for w in sorted(words) if w not in s['new']]
                if lost:
                    why = 'new 丢掉了已有注释的锚点词（须原样保留）：' + '、'.join(f'《{w}》' for w in lost)
        if why:
            rejected.append((tag, why))
            continue

        # 按派生句行位置精确定位：派生行由原文分句/合并而来，中文 join 后与段原文
        # 逐字相同（无标记态），故句行 si 的起点 = 前缀各行长度和；替换直接落在该处。
        # （旧法“第 k 次出现”在 MERGE 合并掉某个同名句行时会错位——同名句行越过多处时
        #   曾把修改打到段内前一处出现，见 ¶417 两处“（她停下舞步。）”事故。）
        concat = ''.join(rows[pi])
        text = pairs[pi]['zh']
        if concat == text:
            idx = sum(len(rows[pi][j]) for j in range(si))
        else:                                   # 兜底：罕见空白差异时退回顺序查找
            idx = -1
            for _ in range(si + 1):
                idx = text.find(s['old'], idx + 1)
            print(f'[警告] {tag}: 派生拼接与段原文不一致，退回顺序查找')
        assert idx >= 0 and text[idx:idx + len(s['old'])] == s['old'], \
            f'{tag}: 在段落中定位 old 失败'
        pairs[pi]['zh'] = text[:idx] + s['new'] + text[idx + len(s['old']):]
        rows[pi][si] = s['new']        # 保持快照同步：同段后续建议的前缀定位才不失准
        applied.append((tag, s))

    for tag, why in rejected:
        print(f'[拒绝] {tag}: {why}')
    for tag, s in applied:
        print(f'[应用] {tag}: {s["old"][:28]} -> {s["new"][:28]}  （{s["reason"]}）')
    print(f'完成：应用 {len(applied)} 条，拒绝 {len(rejected)} 条')

    def merge_pending():
        """合并答卷里的 terms。返回 (退出码, 请求是否已处理完)。"""
        if pending_terms is None:
            return 0, True
        import merge_glossary
        _, ok = merge_glossary.validate_and_merge('glossary_reply.json', archive_patterns=())
        asym = merge_glossary.ANCHOR_ASYMMETRY
        if ok and asym:
            print(f'注意：{len(asym)} 条术语的英中落点不一致（见上方 [锚点不对称] 各行）——'
                  '在 glossary.json 里给这些术语两侧的 occurrences 钉上 "pi"，'
                  '再重跑 python build_content.py')
        return (0 if ok and not asym else 1), ok

    def finish(result):
        # 请求“处理完”就归档——包括合并成功但锚点不对称（只需钉 pi，不必再合并）的情况；
        # 合并失败则保留请求文件（重跑 merge_glossary.py 要靠它的文件名推断本批范围）。
        rc, done = result
        if done:
            pats = ['translation_request*.md']
            if pending_terms is not None:
                pats.append('combined_request*.md')
            archive_requests(*pats)
        return rc

    if not applied and rejected:
        # 建议全部对不上当前文本 → 多半是上一批的旧答卷还没替换。此处必须停住且不留痕：
        # 既不合并它的 terms，也不归档请求文件——否则待发的请求会被当成“已处理”收走。
        print('答卷已过期或未逐字复制：所有建议都被拒绝（见上方原因）。'
              '多半 suggestions.json 还是上一批的旧答卷——未合并术语，未归档请求文件；'
              '替换答卷后重跑。')
        return 1
    if not applied:
        return finish(merge_pending())
    shutil.copy(here / 'pairs.json', here / 'pairs.json.bak')
    (here / 'pairs.json').write_text(
        json.dumps(pairs, ensure_ascii=False, indent=2), encoding='utf-8')
    print('pairs.json 已更新（备份 pairs.json.bak），自动重建页面…')
    r = subprocess.run([sys.executable, '-I', '-X', 'utf8', 'build_content.py'],
                       cwd=here, capture_output=True, text=True, encoding='utf-8', errors='replace')
    report = (r.stdout or '') + (r.stderr or '')
    last = report.strip().splitlines()[-1] if report.strip() else '(构建无输出)'
    enc = sys.stdout.encoding or 'utf-8'
    print(last.encode(enc, 'replace').decode(enc))
    if r.returncode != 0 or '已写出' not in (r.stdout or ''):
        print('重建失败：若报“段数不一致”，说明建议改变了句行边界——按上方 EN/ZH 对照'
              '调整 build_content.py 的 MERGE 表后，重跑 python build_content.py。'
              '（术语合并未执行：修好构建后运行 python -I merge_glossary.py）')
        return 1
    # 构建报告里的锚点审计段原样转出（其余包裹位置清单从略）
    show = False
    for line in (r.stdout or '').splitlines():
        if '锚点对称性' in line or line.startswith('[锚点不对称]'):
            show = True
        if line.startswith('已写出'):
            show = False
        if show:
            print('  ' + line)
    print('重建成功。注意：若建议改变了句行边界，请抽查该段 EN/ZH 逐行是否仍对齐。')
    rc, done = merge_pending()
    return finish((1 if (rc or '[锚点不对称]' in (r.stdout or '')) else 0, done))

if __name__ == '__main__':
    sys.exit(main())
