#!/usr/bin/env python3
"""MON-SITE-20Y 數字獨立核對（數據稽核部）。不使用、不 import 資料組的 check_draft.py／make_longrun.py。只讀檔、不連網、不寫正式目錄。
用法：python3 -I -B verify_numbers.py → verify_A_structured.tsv、verify_B_text_numbers.tsv、verify_summary.txt
A. 結構化核對：longrun.json 每個數字欄 ↔ 由來源「結果檔」重新取值或由淨值檔重算（不是比對文字）。
B. 文字數字核對：longrun.json 的說明／複核／meta、index.html.patch 與 build_site_data.py.patch 新增行裡出現的每個數字
   ↔ 來源文字檔（FINDINGS、兩份 REPLICATION、稽核 log、DECISIONS D-150～D-161、會議紀錄、long_s42）與 A 的重算值。
"""
import csv, gzip, json, re, statistics
from pathlib import Path
from datetime import date
HERE = Path(__file__).resolve().parent
AG = HERE.parent; TW = AG.parent; ROOT = TW.parents[1]
DR = ROOT / 'xq_scripts/site/draft_20y'
def load(p):
    with gzip.open(p, 'rt', encoding='utf-8') as f: rows = list(csv.DictReader(f))
    return [date.fromisoformat(r['date']) for r in rows], {k: [float(r[k]) for r in rows] for k in rows[0] if k != 'date'}
def cagr(d, v): return (v[-1] / v[0]) ** (365.25 / (d[-1] - d[0]).days) - 1
def mdd(v):
    pk = v[0]; m = 0.0
    for y in v:
        pk = max(pk, y); m = min(m, y / pk - 1)
    return m
def yearly(d, v):
    out = {}; base = v[0]
    for i, x in enumerate(d):
        if i + 1 == len(d) or d[i + 1].year != x.year: out[x.year] = v[i] / base - 1; base = v[i]
    return out
def cut(d, c, a, b):
    i = d.index(date.fromisoformat(a)); j = d.index(date.fromisoformat(b)) + 1
    return d[i:j], {k: v[i:j] for k, v in c.items()}
def wins(d, s, e):
    ys, ye = yearly(d, s), yearly(d, e); return sum(ys[y] > ye[y] for y in ys), len(ys)

# ---------- 來源 ----------
d_rep, c_rep = load(AG / 'rep_s154/nav_rep_2006_2026.csv.gz')
d_s, c_s = load(AG / 's154_long_horizon/nav_ext_2006_2026.csv.gz')
d75, c75 = load(AG / 's75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz')
ext = json.loads((AG / 'rep_s154/out_extend.json').read_text())['results']
outb = json.loads((AG / 'rep_s154b/out_b.json').read_text())
log = (AG / 'rep_s154/audit_3_coverage_exdiv.log').read_text().strip().split('\n')[-1]
m = re.search(r"cagr ([\d.]+) \{'maxdd': (-[\d.]+).*final ([\d.]+) years win (\d+)", log)
STRICT = dict(cagr=float(m[1]), mdd=float(m[2]), final=float(m[3]), win=int(m[4]))
lr = json.loads((DR / 'longrun.json').read_text(encoding='utf-8'))
rows = {r['項目']: r for r in lr['rows']}

A = []   # (項目, 欄位, 草稿值, 稽核重取值, 來源, 結果)
def chk(item, field, exp, src, tol=0.005):
    got = rows[item][field]
    if isinstance(exp, str): ok = (got == exp)
    elif got is None or exp is None: ok = (got is None and exp is None)
    else: ok = abs(float(got) - exp) <= tol + 1e-9
    A.append((item, field, got, exp if isinstance(exp, str) or exp is None else round(exp, 4), src, '相符' if ok else '不符'))
def pct(x): return x * 100

W0, W1 = '2006-10-20', '2026-10-22'
dw, cw = cut(d_rep, c_rep, W0, W1); ds_, cs_ = cut(d_s, c_s, W0, W1)
# 整體：嚴格版
S = 'rep_s154/audit_3_coverage_exdiv.log 最後一行（唯一來源；淨值未存檔，無法重算）'
chk('整體20年_嚴格版', '現行策略', pct(STRICT['cagr']), S); chk('整體20年_嚴格版', '策略最大回撤', pct(STRICT['mdd']), S)
chk('整體20年_嚴格版', '贏0050', '%d／21' % STRICT['win'], S)
chk('整體20年_嚴格版', '0050', pct(cagr(dw, cw['0050'])), '由 rep_s154 淨值檔重算'); chk('整體20年_嚴格版', '0050最大回撤', pct(mdd(cw['0050'])), '由 rep_s154 淨值檔重算')
# 整體：2006-01 開張版
S = '由 rep_s154/nav_rep_2006_2026.csv.gz 重算'
w, n = wins(dw, cw['V_BRIDGE'], cw['0050'])
chk('整體20年_帳戶2006-01開張版', '現行策略', pct(cagr(dw, cw['V_BRIDGE'])), S); chk('整體20年_帳戶2006-01開張版', '策略最大回撤', pct(mdd(cw['V_BRIDGE'])), S)
chk('整體20年_帳戶2006-01開張版', '0050', pct(cagr(dw, cw['0050'])), S); chk('整體20年_帳戶2006-01開張版', '0050最大回撤', pct(mdd(cw['0050'])), S)
chk('整體20年_帳戶2006-01開張版', '贏0050', f'{w}／{n}', S)
chk('整體20年_帳戶2006-01開張版', '凍結規則版', pct(cagr(ds_, cs_['V_MASK'])), '由 s154_long_horizon/nav_ext_2006_2026.csv.gz 的 V_MASK 欄重算')
# 2008 連續帳戶與分段（S75 v3 淨值檔）
S = '由 s75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz 重算'
SEG = {'2008年起連續帳戶': ('2008-01-02', '2026-10-22'), '2008～2012': ('2008-01-02', '2012-12-28'), '2013～2018': ('2012-12-28', '2018-12-28'),
       '2019～2026': ('2018-12-28', '2026-10-22'), '2008～2018合併': ('2008-01-02', '2018-12-28')}
for it, (a, b) in SEG.items():
    dd, cc = cut(d75, c75, a, b)
    chk(it, '現行策略', pct(cagr(dd, cc['V_BRIDGE'])), S); chk(it, '凍結規則版', pct(cagr(dd, cc['V_MASK'])), S); chk(it, '0050', pct(cagr(dd, cc['0050'])), S)
    chk(it, '策略最大回撤', pct(mdd(cc['V_BRIDGE'])), S); chk(it, '0050最大回撤', pct(mdd(cc['0050'])), S)
    # 段內曆年勝負：段起點若是前一年最後交易日，該日不算一年
    yv, ye = yearly(d75, c75['V_BRIDGE']), yearly(d75, c75['0050'])
    ya = int(a[:4]) + (1 if a[5:] != '01-02' else 0); yb = int(b[:4])
    ys = [y for y in yv if ya <= y <= yb]
    chk(it, '贏0050', '%d／%d' % (sum(yv[y] > ye[y] for y in ys), len(ys)), S + '（曆年）')
    chk(it, '期間', f'{a}～{b}', '段界')
# 延伸段
dd, cc = cut(d_rep, c_rep, W0, '2007-12-31'); S = '由 rep_s154 淨值檔重算（2006-10-20～2007-12-31）'
chk('2006-10～2007延伸段', '現行策略', pct(cagr(dd, cc['V_BRIDGE'])), S); chk('2006-10～2007延伸段', '0050', pct(cagr(dd, cc['0050'])), S)
chk('2006-10～2007延伸段', '策略最大回撤', pct(mdd(cc['V_BRIDGE'])), S); chk('2006-10～2007延伸段', '0050最大回撤', pct(mdd(cc['0050'])), S)
w, n = wins(dd, cc['V_BRIDGE'], cc['0050']); chk('2006-10～2007延伸段', '贏0050', f'{w}／{n}', S)
# 逐年
ya, ym, yb = yearly(dw, cw['V_BRIDGE']), yearly(ds_, cs_['V_MASK']), yearly(dw, cw['0050'])
for y in ya:
    chk(str(y), '現行策略', pct(ya[y]), 'rep_s154 淨值檔重算'); chk(str(y), '凍結規則版', pct(ym[y]), 's154 淨值檔 V_MASK 重算'); chk(str(y), '0050', pct(yb[y]), 'rep_s154 淨值檔重算')
    chk(str(y), '贏0050', '是' if ya[y] > yb[y] else '否', 'rep_s154 淨值檔重算')
A.append(('逐年', '列數', sum(1 for r in lr['rows'] if r['區塊'] == '逐年'), len(ya), '曆年數', '相符' if sum(1 for r in lr['rows'] if r['區塊'] == '逐年') == len(ya) else '不符'))
# 路徑
pv = [p['cagr_20y'] for p in ext['V_BRIDGE']['paths'].values()]; S = 'rep_s154/out_extend.json results.V_BRIDGE.paths（20 條原值重取 min／median／max）'
A.append(('20條路徑_20年年化', '路徑條數', 20, len(pv), S, '相符' if len(pv) == 20 else '不符'))
chk('20條路徑_20年年化', '現行策略', pct(statistics.median(pv)), S); chk('20條路徑_20年年化', '範圍低', pct(min(pv)), S); chk('20條路徑_20年年化', '範圍高', pct(max(pv)), S)
# 回撤機率（REP-S154B out_b.json 原值）
B1 = outb['main']['B1']; H = outb['main']['H']; S = 'rep_s154b/out_b.json main（21／63／126 日區塊原值）'
v = [B1[b]['mdd_deep95'] for b in ('21', '63', '126')]; chk('壞情況回撤_持有約20年', '範圍低', pct(min(v)), S, 0.05); chk('壞情況回撤_持有約20年', '範圍高', pct(max(v)), S, 0.05)
v = [B1[b]['p_deeper_50'] for b in ('21', '63', '126')]; chk('至少腰斬一次機率_持有約20年', '範圍低', pct(min(v)), S, 0.05); chk('至少腰斬一次機率_持有約20年', '範圍高', pct(max(v)), S, 0.05)
for it, h in (('腰斬機率_未來5年', '5'), ('腰斬機率_未來10年', '10')):
    v = [H[b][h]['p_deeper_50'] for b in ('21', '63', '126')]; chk(it, '範圍低', pct(min(v)), S + f' H[{h} 年]', 0.05); chk(it, '範圍高', pct(max(v)), S + f' H[{h} 年]', 0.05)
v = [B1[b]['e50_mdd_deep95'] for b in ('21', '63', '126')]; chk('0050_壞情況回撤', '範圍低', pct(min(v)), S, 0.05); chk('0050_壞情況回撤', '範圍高', pct(max(v)), S, 0.05)
# 有沒有漏核的數字欄
NUMF = ('現行策略', '凍結規則版', '0050', '策略最大回撤', '0050最大回撤', '贏0050', '範圍低', '範圍高')
done = {(a[0], a[1]) for a in A}
for r in lr['rows']:
    for f in NUMF:
        if r[f] is not None and (r['項目'], f) not in done: A.append((r['項目'], f, r[f], None, '（稽核程式未涵蓋）', '找不到來源'))
with open(HERE / 'verify_A_structured.tsv', 'w', encoding='utf-8', newline='') as f:
    w_ = csv.writer(f, delimiter='\t'); w_.writerow(['項目', '欄位', '草稿值', '稽核重取／重算值', '來源', '結果']); w_.writerows(A)

# ---------- B. 文字數字 ----------
def norm(s): return s.replace('−', '-').replace('－', '-').replace('，', ',').replace('％', '%')
def strip_tags(s): return re.sub(r'<[^>]+>', ' ', s)
dec = (TW / 'governance/DECISIONS.md').read_text(encoding='utf-8').split('\n')
CORP = {
 'rep_s154/REPLICATION.txt': (AG / 'rep_s154/REPLICATION.txt').read_text(encoding='utf-8'),
 'rep_s154b/REPLICATION.txt': (AG / 'rep_s154b/REPLICATION.txt').read_text(encoding='utf-8'),
 's154_long_horizon/FINDINGS.md': (AG / 's154_long_horizon/FINDINGS.md').read_text(encoding='utf-8'),
 'rep_s154/audit_3_coverage_exdiv.log': (AG / 'rep_s154/audit_3_coverage_exdiv.log').read_text(encoding='utf-8'),
 'DECISIONS D-150～D-161': '\n'.join(l for l in dec if re.search(r'\| D-1(5\d|6[01]) \|', l)),
 'meetings/2026-12-18/MINUTES.md': (AG / 'meetings/2026-12-18/MINUTES.md').read_text(encoding='utf-8'),
 'long_s42/ERRATA.txt＋FINDINGS.md': (AG / 'long_s42/ERRATA.txt').read_text(encoding='utf-8') + (AG / 'long_s42/FINDINGS.md').read_text(encoding='utf-8'),
 'site/data/risk.json（既有）': (ROOT / 'xq_scripts/site/data/risk.json').read_text(encoding='utf-8'),
 'site/index.html（既有頁面原文）': strip_tags((ROOT / 'xq_scripts/site/index.html').read_text(encoding='utf-8')),
}
CORP = {k: norm(v) for k, v in CORP.items()}
AVALS = set()
for a in A:
    for x in (a[2], a[3]):
        if isinstance(x, (int, float)): AVALS.add('%.2f' % abs(x)); AVALS.add('%.1f' % abs(x)); AVALS.add(str(abs(x)))
TOK = re.compile(r'(?<![\d.A-Za-z_])-?\d[\d,]*(?:\.\d+)?%?')
def find(tok):
    t = tok.rstrip('%'); bare = t.lstrip('-')
    pat = re.compile(r'(?<![\d.,])' + re.escape(bare) + r'(?![\d]|\.\d|,\d)')
    for k, v in CORP.items():
        mm = pat.search(v)
        if mm: return '相符（來源文字）', k, v[max(0, mm.start() - 14):mm.end() + 10].replace('\n', ' ')
    if bare.replace(',', '') in AVALS: return '相符（A 重算值）', 'verify_A', ''
    return '找不到來源', '', ''
texts = []
for r in lr['rows']:
    for f in ('期間', '說明', '複核'):
        if r.get(f): texts.append((f'longrun.json｜{r["項目"]}｜{f}', r[f]))
for mm in lr['meta']:
    if mm.get('type') != 'code': texts.append((f'longrun.json｜meta｜{mm["label"]}', str(mm['value'])))
for name in ('index.html.patch', 'build_site_data.py.patch'):
    for i, l in enumerate((DR / name).read_text(encoding='utf-8').split('\n'), 1):
        if l.startswith('+') and not l.startswith('+++'):
            t = strip_tags(l[1:]) if name.startswith('index') else l[1:]
            if name.startswith('index') and re.match(r'\s*(\.mx|const |dash\.|\[|\(tr|if |el\.|show\(|\}\)|//)', t.strip()): continue   # CSS／JS 行不是對外文字
            if t.strip(): texts.append((f'{name}｜第 {i} 行', t))
B = []; seen = set()
for where, t in texts:
    t = norm(t); t = re.sub(r'L\d+(～L\d+)?', ' ', t); t = re.sub(r'D-\d+', ' ', t); t = re.sub(r'[SR]\d+', ' ', t)
    for mt in TOK.finditer(t):
        tok = mt.group(0).rstrip(',')
        if re.fullmatch(r'-?\d', tok.rstrip('%')): continue          # 個位整數（序號等）不核
        ctx = t[max(0, mt.start() - 16):mt.end() + 12].replace('\n', ' ')
        key = (tok, where.split('｜')[0])
        if key in seen: continue
        seen.add(key); res, src, sctx = find(tok); B.append((tok, where, ctx.strip(), res, src, sctx.strip()))
with open(HERE / 'verify_B_text_numbers.tsv', 'w', encoding='utf-8', newline='') as f:
    w_ = csv.writer(f, delimiter='\t'); w_.writerow(['數字', '出現位置（每個檔第一次）', '上下文', '結果', '找到的來源', '來源上下文']); w_.writerows(B)
out = []
ca = {k: sum(1 for a in A if a[5] == k) for k in ('相符', '不符', '找不到來源')}
cb = {}
for b in B: cb[b[3]] = cb.get(b[3], 0) + 1
out.append(f'A 結構化核對：{len(A)} 項 → 相符 {ca["相符"]}、不符 {ca["不符"]}、找不到來源 {ca["找不到來源"]}')
for a in A:
    if a[5] != '相符': out.append('  ' + ' | '.join(str(x) for x in a))
out.append(f'B 文字數字核對：{len(B)} 個（每檔去重）→ ' + '、'.join(f'{k} {v}' for k, v in cb.items()))
for b in B:
    if b[3] == '找不到來源': out.append(f'  找不到來源：{b[0]}　｜{b[1]}｜…{b[2]}…')
(HERE / 'verify_summary.txt').write_text('\n'.join(out) + '\n', encoding='utf-8'); print('\n'.join(out))
