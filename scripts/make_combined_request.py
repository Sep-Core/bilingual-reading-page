#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 combined_request[_N-M].md：一次外部请求同时完成「翻译优化建议 + 术语注释卡」。

适用：连载新段落翻译定稿、构建（MERGE 跑通）之后，把两个 pass 合成一份任务书发出去，
agent 返回**单个 JSON**：
  {"suggestions": [ {para, seg, en, old, new, reason}, … ],
   "terms":       [ {id, tag, headword, desc, occurrences}, … ]}
把该 JSON 保存为 suggestions.json 后运行 `python -I apply_translation_suggestions.py`：
脚本会应用建议并自动重建，随后发现 terms 自动拆出 glossary_reply.json 并串联合并
（未命中的锚点会被剔除并警告，不会弄崩构建）。

与分开路径的关系：任务书内容 = 翻译任务书 + 术语任务书拼接（约束条款各自保留）。
一次性路径的取舍：锚点基于 agent 自己修正后的最终译文（任务书已注明），即使个别
锚点失手也有合并端的存在性校验兜底；术语与建议的取舍由同一 agent 内部协调，一致性更好。

用法：
  python make_combined_request.py                     # 全文
  python make_combined_request.py --from 296          # 连载新段落
  python make_combined_request.py --from 296 --to 340
"""
import json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_content as bc

MARK = re.compile(r'\[\[([^|\]]+)\|([A-Za-z0-9_]+)\]\]')

INSTRUCTIONS = """# 双语阅读页 · 翻译优化 + 术语注释 联合任务

一次完成两件事：先审校译文（Part A），再在**你修正后的译文**基础上挑术语写注释卡（Part B）。
两部分的成果放进同一个 JSON 返回（格式见文末）。

## Part A 翻译优化建议
下面是已成稿的句级双语对照文本（# = 段号，段内 1. 2. 3. = 句行，即页面双栏逐行顺序）。
挑出值得改进的译文句行。

- 挑选标准：忠实（语义出入/漏译/语气错位）、语体（符合说话人身份场合）、通顺（翻译腔、
  歧义）、一致（称谓/术语全文统一）
- 条数不设指标，只提真正值得改的句子，不要为显得认真而硬凑；每条附一句中文理由；每条只对应一个句行，new 必须整句替换
  （含句内括注与结尾标点）；en/old 从下方文本**逐字复制**（含标点），对不上会被拒绝
- 句行里《》括起的是已有注释的锚点词：new 中必须原样保留该词；en/old/new 里都不要写《》符号
- 不要动已经足够好的句子；不合并/拆分句子

## Part B 术语注释卡
在**你修正后的最终译文**（即你各条 new，未改动的句行用现译文）基础上，挑选值得做
悬浮注释卡的词句：俚语口语、自造词、术语行话、品牌器物、历史文学典故、双关、值得说明
的翻译选词。按实际阅读需要选择，不设条数、密度或重复标注指标，宁缺毋滥。

- 每条给出英/中两侧 find（**从原文/你的最终译文逐字复制**，含大小写标点）；occurrences
  的 n 是实际需要包裹的次数，不设上限或目标，只在本任务书列出的段落范围内按段序计数；同一
  字符串多处出现只想包一处时用可选 pi 钉住段号
- **若你建议改写了某句行，该句行上的术语锚点必须取你 new 里的措辞**；锚点落点无法
  迁移的宁可不选
- desc 按已确认的解释语言和深度撰写，长度由理解需要决定；可解释字面含义、来源和语境，不复述情节或凑长度
- tag 从下列选择（可自造）：俚语·口语 / 自造词 / 数学 / 气象·地理 / 历史 / 文学·宗教 /
  品牌·器物 / 网球·棒球 / 术语 / 双关 / 罕见词 / 农学 / 心理学 / 哲学 / 拉丁语
- id 用小写字母数字下划线，一个概念一个 id，英中两侧包同一个 id

## 输出格式（单个 JSON，保存为 suggestions.json，UTF-8）
```json
{{
  "suggestions": [
    {{"para": 25, "seg": 6, "en": "该句行英文（逐字复制）", "old": "该句行现译文（逐字复制）",
      "new": "新译文（整行替换）", "reason": "一句话中文理由"}}
  ],
  "terms": [
    {{"id": "barbedienne", "tag": "品牌·器物", "headword": "Barbedienne（巴伯迪耶纳）",
      "desc": "……（按阅读需要解释）",
      "occurrences": [
        {{"side": "en", "find": "Barbedienne", "n": 1}},
        {{"side": "zh", "find": "巴伯迪耶纳", "n": 1}}
      ]}}
  ]
}}
```
suggestions 可以为空数组（译文已够好）；terms 也可以为空（无值得注释的词）。返回后由
本地脚本校验、应用、重建页面——未逐字复制的条目会被拒绝，未命中的锚点会被剔除，均不影响
其余条目。
"""

def main():
    args = sys.argv[1:]
    def opt(name):
        return int(args[args.index(name) + 1]) if name in args else None
    lo, hi = opt('--from'), opt('--to')
    pairs = json.loads(Path('pairs.json').read_text(encoding='utf-8'))
    if lo is None and hi is None:
        scope, outname = pairs, 'combined_request.md'
        scope_note = ''
    else:
        lo = lo or 1
        hi = hi or len(pairs)
        assert 1 <= lo <= hi <= len(pairs), f'范围越界：{lo}-{hi}，全文 {len(pairs)} 段'
        scope, outname = pairs[lo - 1:hi], f'combined_request_{lo}-{hi}.md'
        scope_note = (f'\n> 本任务书只覆盖全篇 #{lo}–#{hi} 段（连载续作部分；此前的段落已审校'
                      f'并注释完毕，无需重复）。段号保持全篇编号，JSON 的 para/pi 字段直接'
                      f'使用这些编号。\n')
    words = sum(len(re.findall(r"[A-Za-z']+", p['en'])) for p in scope)
    built = bc.build()[0]            # 页面实际句行（含已有注释的 [[锚点|id]] 标记）
    lines = [INSTRUCTIONS.format(), scope_note, '', '---', '',
             '# 原文（#para.seg 即 suggestions 的 para/seg；术语 pi 用段号 #，均 1 基）', '']
    nsegs = 0
    for i, p in enumerate(scope, lo or 1):
        pi0 = i - 1
        en_segs, zh_segs = built[pi0]['en'], built[pi0]['zh']
        nsegs += len(en_segs)
        lines.append(f'## #{i}')
        for k, (en, zh) in enumerate(zip(en_segs, zh_segs), 1):
            lines.append(f'{k}. {MARK.sub(r"《\1》", en)}')
            lines.append(f'   {MARK.sub(r"《\1》", zh)}')
        lines.append('')
    Path(outname).write_text('\n'.join(lines), encoding='utf-8')
    print(f'已写出 {outname}：#{lo or 1}–#{hi or len(pairs)} 共 {len(scope)} 段 / {nsegs} 句行，'
          f'约 {words} 词')

if __name__ == '__main__':
    main()
