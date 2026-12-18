#!/usr/bin/env python3
"""盤點 xq_scripts/ 對外說明檔中的績效敘述位置。只讀原檔，只寫本資料夾的 INVENTORY.tsv。
用法：python3 -I -B xq_scripts/draft_report_20y/make_inventory.py
HTML：去掉 <style>、標籤與 40 字元以上的連續編碼字串後再比對（內嵌圖片／圖表編碼中的巧合字樣不算）。"""
import re, html
from pathlib import Path
HERE = Path(__file__).resolve().parent
XQ = HERE.parent
FILES = sorted([p for p in XQ.glob('*.md')] + [p for p in XQ.glob('*.html')]) + [XQ / 'site' / 'index.html']
PAT = [
    ('48.86', r'48\.86'),
    ('34.46', r'34\.46'),
    ('2019年起', r'2019 ?年?起'),
    ('WFE', r'WFE|滾動推進|樣本外效率'),
    ('容量', r'容量'),
    ('最大回撤', r'最大回撤|MaxDD|MDD'),
    ('回撤準備', r'回撤準備|回撤[^。\n]{0,12}−3\d%'),
    ('年化', r'年化'),
    ('夏普', r'夏普|Sharpe'),
]
def visible(line):
    """去掉 <style>、標籤與長編碼字串；<script> 內的短字串保留（有些頁面的文字由程式組出來）。"""
    s = re.sub(r'<style\b.*?</style>', ' ', line, flags=re.S | re.I)
    s = re.sub(r'[A-Za-z0-9+/=\\]{40,}', ' ', s)          # 內嵌圖片／圖表編碼
    s = re.sub(r'<[^>]+>', ' ', s)
    return re.sub(r'\s+', ' ', html.unescape(s)).strip()
rows = []
for p in FILES:
    ishtml = p.suffix == '.html'
    instyle = False
    for n, line in enumerate(p.read_text(encoding='utf-8').split('\n'), 1):
        if ishtml:
            if instyle:
                if '</style>' in line.lower():
                    instyle = False
                continue
            if '<style' in line.lower() and '</style>' not in line.lower():
                instyle = True
                continue
            txt = visible(line)
        else:
            txt = line.strip()
        for cat, pat in PAT:
            for m in re.finditer(pat, txt):
                a = max(0, m.start() - 110); b = min(len(txt), m.end() + 150)
                rows.append((str(p.relative_to(XQ)), n, cat, m.group(0), txt[a:b].replace('\t', ' ')))
out = HERE / 'INVENTORY.tsv'
with out.open('w', encoding='utf-8') as f:
    f.write('檔\t行\t類別\t命中\t原文（前後文）\n')
    for r in rows:
        f.write('\t'.join(map(str, r)) + '\n')
from collections import Counter
c = Counter((r[0], r[2]) for r in rows)
for k in sorted(c): print(k[0], k[1], c[k], sep='\t')
print('合計', len(rows), '處；', len({(r[0], r[1]) for r in rows}), '行；', len({r[0] for r in rows}), '檔')
