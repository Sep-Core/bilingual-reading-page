#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 pairs.json 生成 glossary_request.md：编号双语原文 + 选词/写卡要求 + 输出 JSON 格式。

把 glossary_request.md 交给注释 agent（或自己照做），它按文件内固定的 JSON 格式返回单批答卷
glossary_reply.json（不要覆盖全篇累积的 glossary.json），由 merge_glossary.py 校验合并后，
build_content.py 会自动完成全部标注接线，无需再手写 w()/ax() 表格。

用法：
  python make_glossary_request.py                     # 全文
  python make_glossary_request.py --from 213          # 从 #213 到末尾
  python make_glossary_request.py --from 213 --to 260 # 指定范围
范围模式下段号仍是全篇编号（glossary.json 的 pi 直接可用），文件名带范围后缀
（如 glossary_request_213-260.md），连载续作时只把新段落发给注释 agent。
"""
import json, re, sys
from pathlib import Path

INSTRUCTIONS = """# 术语注释卡任务（双语交互阅读页）

## 任务
通读下方编号双语原文，挑出值得做注释卡的词句，按本文件末尾的 JSON 格式把结果保存为
`glossary_reply.json`（UTF-8）——这是单批答卷，不要覆盖全篇累积的 `glossary.json`。本地脚本
会把你列出的 find 字符串在英/中两侧文本中自动包成虚线注释（悬浮显示卡片），并把
id/tag/headword/desc 组装成注释卡。

## 选词要求
1. 密度：每 1000 词正文约 3–5 条（本篇约 {WORDS} 词，建议 {LO}-{HI} 条），宁缺毋滥。
2. 选什么：俚语口语、作者自造词、术语/行话、品牌与器物、历史文学典故、双关、值得说明的
   翻译选词；语义自明的普通词不选。
3. 每条术语必须给出英/中两侧的 find（从对应侧原文**逐字复制**的子串，含大小写与标点）；
   每侧配额 n 为包裹次数（跨段落计），只在本文件列出的段落范围内按段序计数，一般 1–2 即可，
   最多 4。
4. 同一 find 在多个段落出现、只想包其中一处时，用可选的 "pi" 字段钉住段落号
   （即下方各段的 # 编号，1 基）。
5. 译文已知扫描讹误可在 desc 里提及，表述为“见译注”。

## 写卡要求（desc）
- 中文 2–3 句：它字面是什么 → 典故或来源 → 作者为何用在这里/达到什么效果。
- 目标是替在这个词上磕绊的认真读者扫障；不要复述情节，不要写百科长文。

## 标签（tag）
从这些里选（也可自造，页面会给中性色）：俚语·口语 / 自造词 / 数学 / 气象·地理 / 历史 /
文学·宗教 / 品牌·器物 / 网球·棒球 / 术语 / 双关 / 罕见词 / 农学 / 心理学 / 哲学 / 拉丁语

## 输出格式（保存为 glossary_reply.json）
```json
{{
  "terms": [
    {{
      "id": "barbedienne",
      "tag": "品牌·器物",
      "headword": "Barbedienne（巴伯迪耶纳）",
      "desc": "费迪南·巴伯迪耶纳（1810–1892），巴黎著名青铜铸造商……（2–3 句中文）",
      "occurrences": [
        {{"side": "en", "find": "Barbedienne", "n": 1}},
        {{"side": "zh", "find": "巴伯迪耶纳", "n": 1}}
      ]
    }}
  ]
}}
```
- id：小写字母/数字/下划线，唯一；一个概念一个 id，英中两侧包同一个 id。
- find：从对应侧原文逐字复制；本地合并脚本逐条校验，找不到、或与已有术语重复的条目会被
  剔除并警告，不影响其余条目。
- 同侧多个 find 时较长的优先匹配（如 toothbrushes 不会被 toothbrush 吞掉）。
"""

def main():
    args = sys.argv[1:]
    def opt(name):
        return int(args[args.index(name) + 1]) if name in args else None
    lo, hi = opt('--from'), opt('--to')
    pairs = json.loads(Path('pairs.json').read_text(encoding='utf-8'))
    full = lo is None and hi is None
    lo = lo or 1
    if full:
        hi = len(pairs)
        scope, outname = pairs, 'glossary_request.md'
        scope_note = ''
    else:
        hi = hi or len(pairs)
        assert 1 <= lo <= hi <= len(pairs), f'范围越界：{lo}-{hi}，全文 {len(pairs)} 段'
        scope, outname = pairs[lo - 1:hi], f'glossary_request_{lo}-{hi}.md'
        scope_note = (f'\n> 本任务书只覆盖全篇 #{lo}–#{hi} 段（连载续作部分；此前的段落已注释完毕，'
                      f'无需重复）。段号保持全篇编号，JSON 的 pi 字段直接使用这些编号。\n')
    words = sum(len(re.findall(r"[A-Za-z']+", p['en'])) for p in scope)
    lo_n, hi_n = max(3, round(words / 1000 * 3)), max(5, round(words / 1000 * 5))
    head = INSTRUCTIONS.format(WORDS=words, LO=lo_n, HI=hi_n)
    lines = [head, scope_note, '', '---', '',
             '# 原文（# = 段落号，即 JSON occurrences 里可选 pi 字段的值，1 基）', '']
    for i, p in enumerate(scope, lo):
        lines.append(f'## #{i}')
        lines.append(f'> {p["en"]}')
        lines.append('')
        lines.append(p['zh'])
        lines.append('')
    Path(outname).write_text('\n'.join(lines), encoding='utf-8')
    print(f'已写出 {outname}：#{lo or 1}–#{hi or len(pairs)} 共 {len(scope)} 段，'
          f'约 {words} 词，建议注释 {lo_n}-{hi_n} 条')

if __name__ == '__main__':
    main()
