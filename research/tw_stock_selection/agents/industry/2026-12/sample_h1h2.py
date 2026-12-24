# -*- coding: utf-8 -*-
"""H1、H2 資料可行性檢查的抽樣名單（r2；依 MON_FEASIBILITY_H1H2.txt G1、G2、G5）。
不連網、不讀任何價格或報酬。只用：現用月營收檔（數家數與營收規模）、產業別檔、下市原因分類表。
用法：python3 sample_h1h2.py <研究倉庫根目錄> <tw_revenue.csv 路徑>
亂數：Python random.Random(字串種子)；H1 用 '20261228-H1'，H2 用 '20261228-H2'，下市層與子公司抽查各用自己的子流。
抽樣前一律先依代號字串排序。輸出的名單檔才是準據（換 Python 版本若結果不同，以已入庫名單為準）。
"""
import csv, sys, random, collections, hashlib
root, revp = sys.argv[1], sys.argv[2]
YEARS = ['2012', '2016', '2020', '2024']
EXCL = {'6614'}
def ok(code): return len(code) == 4 and code.isdigit() and not code.startswith('91') and code not in EXCL
rev = collections.defaultdict(dict)   # code -> {yyyy-mm: (market, rev)}
name = {}
for r in csv.DictReader(open(revp, encoding='utf-8')):
    if ok(r['code']):
        rev[r['code']][r['month'][:7]] = (r['market'], float(r['revenue_k_twd'] or 0)); name[r['code']] = r['name']
dl = [r for r in csv.DictReader(open(f'{root}/agents/industry/delist_reason/DELIST_REASON.csv', encoding='utf-8'))]
dl_date = {r['代號']: r['終止上市日'] for r in dl}
dl_name = {r['代號']: r['名稱'] for r in dl}
def pop(year):
    """當年 12 月存在的公司：現用檔該年 12 月有營收者；加上分類表內終止日晚於該年底、且現用檔在該年底以前出現過的公司。"""
    out = {}
    for c, m in rev.items():
        if f'{year}-12' in m: out[c] = m[f'{year}-12'][0]
    for c, d in dl_date.items():
        if ok(c) and d > f'{year}-12-31' and c not in out and any(k <= f'{year}-12' for k in rev.get(c, {})):
            out[c] = 'sii'
    return out
def ttm(c, year):
    return sum(v[1] for k, v in rev.get(c, {}).items() if f'{year}-01' <= k <= f'{year}-12')
ind = {}
for r in csv.DictReader(open(f'{root}/agents/o_lc_sector_rotation_pit/raw/industry_pit.csv', encoding='utf-8')):
    ind[r['code']] = r['industry']
WIDE = {'建材營造業', '綠能環保', '電器電纜', '資訊服務業', '數位雲端', '電機機械', '通信網路業', '其他電子業', '其他業'}
POP = {y: pop(y) for y in YEARS}
delisted81 = sorted(r['代號'] for r in dl if r['終止上市日'] >= '2013-01-01' and ok(r['代號']))

# ---------- H1 ----------
R = random.Random('20261228-H1')
frame = {}
for y in YEARS:
    for c, m in POP[y].items(): frame[c] = m          # 最後出現年的市場別
frame = {c: m for c, m in frame.items() if c not in dl_date}   # 下市公司另成一層
proj = sorted(c for c, m in frame.items() if m == 'sii' and ind.get(c) in WIDE)
s_proj = R.sample(proj, 30)
rest_sii = sorted(c for c, m in frame.items() if m == 'sii' and c not in s_proj)
rest_otc = sorted(c for c, m in frame.items() if m == 'otc')
s_sii, s_otc = R.sample(rest_sii, 15), R.sample(rest_otc, 15)
Rd = random.Random('20261228-H1-delisted'); s_dl = Rd.sample(delisted81, 20)
Rs = random.Random('20261228-H1-subsidiary'); sub = set(Rs.sample(sorted(s_proj + s_sii + s_otc), 20))
rows1 = []
for layer, lst in [('專案型（上市）', s_proj), ('一般（上市）', s_sii), ('一般（上櫃）', s_otc), ('下市（2013 年以後）', s_dl)]:
    for i, c in enumerate(lst, 1):
        if layer.startswith('下市'):
            yrs = [y for y in YEARS if f'{y}-12-31' < dl_date[c]]
            nm, extra = dl_name[c], dl_date[c]
        else:
            yrs = [y for y in YEARS if c in POP[y]]
            nm, extra = name[c], ''
        rows1.append([layer, i, c, nm, ind.get(c, '（無產業別）'), '、'.join(yrs), len(yrs), extra, '是' if c in sub else ''])
with open('SAMPLE_H1.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f); w.writerow(['層', '層內順序', '代號', '名稱', '現行產業別（非時點）', '要查的年份', '公司年數', '終止上市日', '子公司抽查']); w.writerows(rows1)

# ---------- H2 ----------
R2 = random.Random('20261228-H2')
rows2 = []
for y in YEARS:
    p = POP[y]
    n_sii = round(25 * sum(1 for m in p.values() if m == 'sii') / len(p)); alloc = {'sii': n_sii, 'otc': 25 - n_sii}
    k = 0
    for mk in ['sii', 'otc']:
        cs = sorted((c for c, m in p.items() if m == mk), key=lambda c: (-ttm(c, y), c))
        n = len(cs); ter = {'大': cs[:n // 3], '中': cs[n // 3:2 * n // 3], '小': cs[2 * n // 3:]}
        base, rem = divmod(alloc[mk], 3)
        for j, t in enumerate(['大', '中', '小']):
            take = base + (1 if j < rem else 0)
            for c in R2.sample(sorted(ter[t]), take):
                k += 1
                rows2.append([y, k, c, name.get(c, dl_name.get(c, '')), '上市' if mk == 'sii' else '上櫃', t, '現存或當年存在', dl_date.get(c, '')])
Rd2 = random.Random('20261228-H2-delisted')
for i, c in enumerate(Rd2.sample(delisted81, 20), 1):
    rows2.append([str(int(dl_date[c][:4]) - 1), i, c, dl_name[c], '上市', '', '下市（2013 年以後）；取下市前一年度的年報', dl_date[c]])
with open('SAMPLE_H2.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f); w.writerow(['年報年度', '層內順序', '代號', '名稱', '市場', '營收規模組', '層', '終止上市日']); w.writerows(rows2)
print('母體', {y: (len(POP[y]), sum(1 for m in POP[y].values() if m == 'sii')) for y in YEARS})
print('H1 專案型母體', len(proj), '一般上市', len(rest_sii), '一般上櫃', len(rest_otc), '下市母體', len(delisted81))
print('H1 公司年', sum(r[6] for r in rows1 if not r[0].startswith('下市')), '專案型公司年', sum(r[6] for r in rows1 if r[0].startswith('專案型')), '下市公司年', sum(r[6] for r in rows1 if r[0].startswith('下市')))
print('H2 份數', len(rows2), collections.Counter((r[0], r[4]) for r in rows2 if r[6].startswith('現存')))
print('H2 下市層年度', sorted(collections.Counter(r[0] for r in rows2 if r[6].startswith('下市')).items()))
print('重疊6614', any(r[2] == '6614' for r in rows1 + rows2))
