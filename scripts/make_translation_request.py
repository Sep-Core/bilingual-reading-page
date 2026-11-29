#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 pairs.json 生成 translation_request.md：编号句级双语原文 + 挑选/改写要求 + 输出格式。

句行由本目录 build_content.py 的同款分句/合并规则派生（import 复用），与页面呈现一致，
不依赖 content.js——翻译定稿、MERGE 表跑通构建后即可生成（推荐顺序：翻译 → 本任务书 →
应用建议 → glossary 任务书，见技能 SKILL.md）。此时译文尚未加注释标记，任务书为干净文本；
若在注释已应用后复审（句行可能带《》锚点标记），改写时须保留锚点词本身。

用法：
  python make_translation_request.py                     # 全文
  python make_translation_request.py --from 213          # 从 #213 到末尾
  python make_translation_request.py --from 213 --to 260
范围模式下段号仍是全篇编号（suggestions.json 的 para 直接可用），文件名带范围后缀
（如 translation_request_213-260.md），连载续作时只把新段落发给建议 agent。
"""
import json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_content as bc   # 复用同目录构建脚本的分句/合并规则与 MERGE 表

MARK = re.compile(r'\[\[([^|\]]+)\|([A-Za-z0-9_]+)\]\]')
INSTRUCTIONS = """# 翻译优化建议任务（双语交互阅读页）

## 任务
下面是已成稿的句级双语对照文本（# = 段号，段内 1. 2. 3. = 句号，即页面双栏里逐行的呈现
顺序）。请通读，挑出值得改进的译文句子，按本文件末尾的 JSON 格式把结果保存为
`suggestions.json`（UTF-8）。只提“确实更好”的建议，每条附一句中文理由；不做无差别润色。

## 挑选标准
- 忠实：译文与原文语义有出入、漏译、语气错位（谁在说话、对谁说）
- 语体：措辞不符合说话人身份或场合（如侍者的促狭、贵妇的造作、舞台指示的客观简练）
- 通顺：中文生硬、翻译腔、歧义
- 一致：称谓/术语与全文不一致

## 不要动
- 已经足够好的句子；条数不设指标，不要为显得认真而硬凑
- 需要合并或拆分句子的场合——每条建议只对应一个句行，new 必须整句替换
- 若句行中出现《》括起的词（页面悬浮注释的锚点，仅后期复审的任务书才有）：改写时
  《》内词语必须原样保留在新译文里，且 en/old/new 不要复制《》符号本身

## 改写约束
- new 替换整个句行（含句内括注与结尾标点），不要只改半句
- en / old 字段从下方文本**逐字复制**（含标点），用于定位校验；对不上的建议会被拒绝

## 输出格式（保存为 suggestions.json）
```json
{{
  "suggestions": [
    {{
      "para": 25,
      "seg": 6,
      "en": "该句行英文（逐字复制）",
      "old": "该句行现译文（逐字复制）",
      "new": "新译文（整行替换）",
      "reason": "一句话中文理由"
    }}
  ]
}}
```
- para：段号（下方 # 编号，1 基）；seg：段内句行号（1 基）
"""

def main():
    args = sys.argv[1:]
    def opt(name):
        return int(args[args.index(name) + 1]) if name in args else None
    lo, hi = opt('--from'), opt('--to')
    pairs = json.loads(Path('pairs.json').read_text(encoding='utf-8'))
    if lo is None and hi is None:
        scope, outname = pairs, 'translation_request.md'
        scope_note = ''
    else:
        lo = lo or 1
        hi = hi or len(pairs)
        assert 1 <= lo <= hi <= len(pairs), f'范围越界：{lo}-{hi}，全文 {len(pairs)} 段'
        scope, outname = pairs[lo - 1:hi], f'translation_request_{lo}-{hi}.md'
        scope_note = (f'\n> 本任务书只覆盖全篇 #{lo}–#{hi} 段（连载续作部分；此前的段落已审校完毕，'
                      f'无需重复）。段号保持全篇编号，JSON 的 para 字段直接使用这些编号。\n')
    words = sum(len(re.findall(r"[A-Za-z']+", p['en'])) for p in scope)
    built = bc.build()[0]            # 页面实际句行（含已有注释的 [[锚点|id]] 标记）
    head = INSTRUCTIONS.format(WORDS=words)
    lines = [head, scope_note, '', '---', '',
             '# 原文（#para.seg = JSON 里 para / seg 字段的取值，均 1 基）', '']
    for i, p in enumerate(scope, lo or 1):
        pi0 = i - 1                                   # pairs 内 0 基索引（全篇编号 − 1）
        en_segs, zh_segs = built[pi0]['en'], built[pi0]['zh']
        lines.append(f'## #{i}')
        for k, (en, zh) in enumerate(zip(en_segs, zh_segs), 1):
            lines.append(f'{k}. {MARK.sub(r"《\\1》", en)}')
            lines.append(f'   {MARK.sub(r"《\\1》", zh)}')
        lines.append('')
    Path(outname).write_text('\n'.join(lines), encoding='utf-8')
    total_segs = sum(
        len(built[(lo or 1) - 1 + j]['en'])
        for j in range(len(scope)))
    print(f'已写出 {outname}：#{lo or 1}–#{hi or len(pairs)} 共 {len(scope)} 段 / {total_segs} 句行，'
          f'约 {words} 词')

if __name__ == '__main__':
    main()
