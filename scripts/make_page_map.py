#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描源 PDF，生成 pages.json：{“1基段号”: 原书页码}，只记录每页的首段。

构建脚本读取后在换页段的 ¶ 标记旁渲染“原书 p.N”。匹配策略：段 en 开头（规范化后）
在页面文本中单调向后查找；跨页段按其开头所在页计。规范化吸收 OCR 讹误
（GARClN/l↔I/1↔I/连字符断词/空白差异）——两侧同样归一后比对。

用法（按需改 PDF_PATH 与 PAGE_OFFSET）：
  python -I make_page_map.py
输出 pages.json 与每页首段对照表（供人工抽查）。
"""
import json, re, sys
from pathlib import Path

import fitz

PDF_PATH = r'C:\Users\enigm\.zcode\cli\pdf-cache\sess_58182f88-2525-4ebe-b4d9-a866d53af6f4\pdf-3ff5168a6d46eafb70f507b0bb9c56ad.pdf'
PAGE_OFFSET = -4          # PDF 页号 + 偏移 = 原书页码（本册 PDF 7 = 原书 3）
SKIP_PAGES = 6            # 跳过的 PDF 前置页数（封面/版权/目录）

def norm(s):
    s = s.replace('-\n', '')              # 连字符断词
    s = re.sub(r'\s+', '', s).lower()     # 去空白
    s = re.sub(r'[^a-z0-9]', '', s)       # 去标点
    return s.replace('l', 'i').replace('1', 'i')   # OCR: l/I/1 混同

def main():
    try: sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception: pass
    doc = fitz.open(PDF_PATH)
    pages = [norm(p.get_text()) for p in doc]
    pairs = json.loads(Path('pairs.json').read_text(encoding='utf-8'))

    marks, p = {}, SKIP_PAGES
    for idx, pair in enumerate(pairs, 1):
        head = norm(pair['en'])[:40]
        found = p
        while found < len(pages) and head not in pages[found]:
            found += 1
        if found >= len(pages):          # 找不到（跨页切断等）：沿用当前页，不记页首
            continue
        if found > p:                    # 段落进入了新页 → 记页首段
            marks[idx] = found + 1 + PAGE_OFFSET
        p = found                        # 单调推进，不回退
    marks.setdefault(1, SKIP_PAGES + 1 + PAGE_OFFSET)   # 首段 = 第一个正文页
    marks = dict(sorted(marks.items()))

    Path('pages.json').write_text(json.dumps(marks, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'pages.json：{len(marks)} 个页首段（原书页 {min(marks.values())}–{max(marks.values())}）')
    prev = None
    for k in sorted(marks):
        v = marks[k]
        if v != prev:
            print(f'  原书 p.{v:<3} ← ¶{k}  {pairs[k-1]["en"][:48]}')
            prev = v

if __name__ == '__main__':
    main()
