#!/usr/bin/env python3
"""IDEA-02 查重：掃 agents/ 全部資料夾，抽出題目與結論一句話 → tested_index.json（只讀，不改別人的檔）。"""
import os, re, json, glob
A = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = {'idea02_candidates'}
def clean(s):
    s = re.sub(r'[*`#>]', '', s).strip(' -　\t')
    return re.sub(r'\s+', ' ', s)
def pick(path):
    try: L = open(path, encoding='utf-8', errors='replace').read().split('\n')
    except Exception: return None, None
    title = next((clean(x) for x in L if x.strip()), '')
    concl = ''
    for i, x in enumerate(L[:120]):
        if re.search(r'結論|一句話|總結|判定|TL;?DR', x) and i > 0:
            body = clean(re.sub(r'^.*?(結論|一句話|總結|判定)[^：:]*[：:]?', '', x))
            nxt = [clean(y) for y in L[i+1:i+6] if clean(y)]
            concl = (body + ' ' + (nxt[0] if nxt and len(body) < 40 else '')).strip()
            if concl: break
    if not concl:
        for x in L[1:60]:
            if re.search(r'不通過|不可用|通過|可用|不採用|採用|待觀察|成立|不成立', x):
                concl = clean(x); break
    if not concl:
        concl = next((clean(x) for x in L[1:15] if len(clean(x)) > 15), '')
    return title[:160], concl[:260]
out = []
for d in sorted(os.listdir(A)):
    p = os.path.join(A, d)
    if not os.path.isdir(p) or d in SKIP: continue
    f = None
    for pat in ('FINDINGS.md', 'FINDINGS.txt', 'REPORT.md', 'REPORT.txt', 'README.md', 'summary.txt'):
        if os.path.exists(os.path.join(p, pat)): f = os.path.join(p, pat); break
    if f: t, c = pick(f)
    else: t, c = '', '（無 FINDINGS 檔，只有 ' + ','.join(sorted(os.listdir(p))[:4]) + '）'
    verdict = '不通過／不可用' if re.search(r'不通過|不可用|不採用|不成立|不建議|失敗|無效', c or '') else (
              '通過／可用（含待觀察）' if re.search(r'通過|可用|採用|成立|待觀察', c or '') else '基礎建設／稽核／描述或未能自動判讀')
    out.append({'folder': d, 'topic': t, 'conclusion_one_line': c, 'verdict_auto': verdict, 'source_file': os.path.basename(f) if f else None})
# BACKLOG 的 S/R 行（總監紀錄，比資料夾內文權威）
B = os.path.join(os.path.dirname(A), 'BACKLOG.md'); bl = []
for x in open(B, encoding='utf-8', errors='replace'):
    m = re.match(r'^- (\d{4}-\d\d-\d\d) ((?:S|R|IDEA|AUD|EXEC|W|O)[-\w]*) ?([^：:]{0,60})[：:](.*)$', x.strip())
    if m: bl.append({'date': m.group(1), 'id': m.group(2), 'topic': clean(m.group(3)), 'conclusion_one_line': clean(m.group(4))[:260]})
json.dump({'id': 'IDEA-02', 'note': '自動抽取（題目＝FINDINGS 第一行；結論＝含「結論／一句話」的那行或第一個判定句，截 260 字）；verdict_auto 是關鍵字判讀，僅供查重，精確結論以各資料夾 FINDINGS 與 BACKLOG 為準。',
           'n_folders': len(out), 'folders': out, 'backlog_entries': bl}, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tested_index.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(len(out), len(bl))
