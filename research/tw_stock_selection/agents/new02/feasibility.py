# -*- coding: utf-8 -*-
"""NEW-02 第一階段可行性關卡：歷史轉換價（PIT）能否重建。
只讀：cb_daily（只用「哪天有列」判斷存續，不讀任何價格欄）、ev_news_keyword、news_subjects、ISSBD5 最新一份。
不計算任何價格報酬。執行：python3 -I -B feasibility.py
輸出：feas_out/coverage_by_year.csv、feas_out/sample10.csv、feas_out/numeric_subjects.csv、feas_out/summary.json
"""
import glob, json, os, re, random
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
RAW = os.path.join(ROOT, 'raw')
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'feas_out')
os.makedirs(OUT, exist_ok=True)

NUM_RE = re.compile(r'(\d+(?:\.\d+)?)元')
NOCHG_RE = re.compile(r'不予|毋需|毋須|無需|不需|免調整|不調整|維持|仍為|不重設')
ADJ_RE = re.compile(r'調整|重設|重新訂定|變更|修正|恢復')

# ---------- 1. CB 生命段（只用日期存在與否；與 NEW-01 相同：相隔 >10 個交易日切段） ----------
frames = []
for f in sorted(glob.glob(os.path.join(RAW, 'ext_cb', 'cb_daily', 'cb_daily_*.csv.gz'))):
    d = pd.read_csv(f, dtype=str, usecols=['date', 'cb_id', 'trade_type'])
    frames.append(d[d.trade_type == '等價'][['date', 'cb_id']])
cb = pd.concat(frames, ignore_index=True)
days = sorted(cb.date.unique())
didx = {x: i for i, x in enumerate(days)}
cb['di'] = cb.date.map(didx)
cb = cb.sort_values(['cb_id', 'di'])
cb['gap'] = cb.groupby('cb_id').di.diff().fillna(999)
cb['seg'] = (cb.gap > 10).astype(int).groupby(cb.cb_id).cumsum()
segs = cb.groupby(['cb_id', 'seg']).agg(first=('date', 'min'), last=('date', 'max')).reset_index()
segs['stock_id'] = segs.cb_id.str[:4]
del cb

# ---------- 2. 主旨：轉換價相關公告（關鍵字表 cb_conv_price_adj ＋ 全主旨中含「轉換＋價＋公司債」者） ----------
ns = []
for f in sorted(glob.glob(os.path.join(RAW, 'ext_events', 'news_subjects', 'news_*.csv.gz'))):
    d = pd.read_csv(f, dtype=str, usecols=['stock_id', 'date', 'avail_date', 'subject'])
    s = d.subject.fillna('').str.replace(r'\s+', '', regex=True)
    m = s.str.contains('轉換') & s.str.contains('價') & s.str.contains('公司債')
    d = d[m].copy(); d['subj'] = s[m]
    ns.append(d)
ns = pd.concat(ns, ignore_index=True)
ns = ns[~ns.subj.str.contains('海外|私募')]   # 只看國內公開發行（櫃買掛牌）CB
ns['num'] = ns.subj.str.extract(NUM_RE, expand=False)
ns['has_num'] = ns.num.notna()
ns['nochg'] = ns.subj.str.contains(NOCHG_RE)
ns['is_adj'] = ns.subj.str.contains(ADJ_RE)
ns['is_issue'] = (~ns.is_adj) & ns.subj.str.contains('轉換價格為|轉換價格及溢價率|完成訂價|訂價|定價|訂定')
kw = pd.read_csv(os.path.join(RAW, 'ext_events', 'events', 'ev_news_keyword.csv.gz'), dtype=str)
kw = kw[kw.category == 'cb_conv_price_adj']
ns[ns.has_num][['stock_id', 'date', 'subj', 'num']].to_csv(os.path.join(OUT, 'numeric_subjects.csv'), index=False)

# ---------- 3. ISSBD5（最新一份；檢查轉換價欄性質） ----------
iss = pd.read_csv(os.path.join(RAW, 'ext_cb', 'issue_terms', 'tpex_ISSBD5_2026-12-05.csv.gz'), dtype=str)
iss_pub = iss[iss.BondCode.notna()].copy()
iss_map = dict(zip(iss_pub.BondCode, iss_pub['Conversion/ExchangePriceAtIssuance']))

# ---------- 4. 逐生命段判斷（寬鬆上限：只用代號層級配對，不要求能對到第幾次債） ----------
adj_ev = ns[ns.is_adj & ~ns.nochg]           # 實際會改變轉換價的調整公告
iss_ev = ns[ns.is_issue & ns.has_num]
rows = []
for r in segs.itertuples(index=False):
    st = r.stock_id
    f0 = pd.Timestamp(r.first)
    # 發行轉換價（PIT）：掛牌前 365 天～掛牌後 5 天內、該代號有含數字的訂價主旨
    ie = iss_ev[(iss_ev.stock_id == st) & (pd.to_datetime(iss_ev.date) >= f0 - pd.Timedelta(days=365)) &
                (pd.to_datetime(iss_ev.date) <= f0 + pd.Timedelta(days=5))]
    init_subj = len(ie) > 0
    init_iss = (r.cb_id in iss_map) and (r.last >= '2026-12-01')
    ae = adj_ev[(adj_ev.stock_id == st) & (adj_ev.date > r.first) & (adj_ev.date <= r.last)]
    for y in range(int(r.first[:4]), int(r.last[:4]) + 1):
        ye = f'{y}-12-31'
        a = ae[ae.date <= ye]
        rows.append(dict(cb_id=r.cb_id, seg=r.seg, year=y, init_subj=init_subj, init_iss=init_iss,
                         n_adj=len(a), n_adj_num=int(a.has_num.sum())))
cov = pd.DataFrame(rows)
cov['adj_ok'] = cov.n_adj == cov.n_adj_num
cov['A_subject_only'] = cov.init_subj & cov.adj_ok
cov['B_plus_issbd5'] = (cov.init_subj | cov.init_iss) & cov.adj_ok
cov['C_if_init_known'] = cov.adj_ok   # 假設發行轉換價全部補到、且調整公告沒有漏收
by = cov.groupby('year').agg(n=('cb_id', 'size'), A=('A_subject_only', 'sum'), B=('B_plus_issbd5', 'sum'),
                             C=('C_if_init_known', 'sum'), has_adj=('n_adj', lambda x: int((x > 0).sum())))
for k in 'ABC':
    by[k + '_pct'] = (by[k] / by.n * 100).round(1)
by.to_csv(os.path.join(OUT, 'coverage_by_year.csv'))

# ---------- 5. 抽 10 檔（2026-12-05 仍掛牌、ISSBD5 有轉換價）核對 ----------
alive = segs[segs['last'] >= '2026-12-01']
alive = alive[alive.cb_id.isin(iss_map)]
random.seed(20261206)
pick = random.sample(sorted(alive.cb_id), 10)
srows = []
for c in pick:
    st = c[:4]; s0 = alive[alive.cb_id == c].iloc[0]
    ie = iss_ev[(iss_ev.stock_id == st) & (iss_ev.date >= str(pd.Timestamp(s0['first']) - pd.Timedelta(days=365))[:10])]
    a = adj_ev[(adj_ev.stock_id == st) & (adj_ev.date > s0['first'])]
    an = a[a.has_num]
    recon = an.num.iloc[-1] if len(an) else (ie.num.iloc[-1] if len(ie) else '')
    kwn = kw[(kw.stock_id == st) & (kw.date > s0['first'])]
    srows.append(dict(cb_id=c, name=iss_pub[iss_pub.BondCode == c].ShortName.iloc[0], first=s0['first'],
                      issbd5_price=iss_map[c], init_from_subject=(ie.num.iloc[-1] if len(ie) else ''),
                      n_adj_events=len(a), n_adj_with_number=len(an), n_kw_cb_conv_adj=len(kwn),
                      reconstructed=recon, match=(recon != '' and abs(float(recon) - float(iss_map[c])) < 1e-6)))
pd.DataFrame(srows).to_csv(os.path.join(OUT, 'sample10.csv'), index=False)

# ---------- 6. ISSBD5 轉換價欄性質：發行後有「調整」公告的掛牌債，欄值是否仍等於發行值（無法直接證，列出件數） ----------
lst = iss_pub[iss_pub.ListingStatus == '2'].copy()
n_with_adj = 0
for r in lst.itertuples(index=False):
    if len(kw[(kw.stock_id == str(r.IssuerCode)) & (kw.date > f'{r.IssueDate[:4]}-{r.IssueDate[4:6]}-{r.IssueDate[6:]}')
              & ~kw.subject.fillna('').str.contains('不予')]):
        n_with_adj += 1

yr = ns.copy(); yr['y'] = yr.date.str[:4]
summ = dict(
    segments=int(len(segs)),
    conv_subjects_domestic=int(len(ns)), conv_subjects_with_number=int(ns.has_num.sum()),
    adj_change_subjects=int(len(adj_ev)), adj_change_with_number=int(adj_ev.has_num.sum()),
    issue_subjects_with_number=int(len(iss_ev)),
    numeric_by_year=yr.groupby('y').has_num.agg(['size', 'sum']).astype(int).to_dict('index'),
    kw_cb_conv_price_adj_rows=int(len(kw)),
    issbd5_rows=int(len(iss)), issbd5_public_with_code=int(len(iss_pub)), issbd5_listed=int(len(lst)),
    issbd5_listed_with_post_issue_adj_kw=int(n_with_adj),
    coverage_2008_2026_mean_A=float(by.loc[2008:2026, 'A_pct'].mean()),
    coverage_2008_2026_mean_B=float(by.loc[2008:2026, 'B_pct'].mean()),
    coverage_2008_2026_mean_C=float(by.loc[2008:2026, 'C_pct'].mean()),
)
json.dump(summ, open(os.path.join(OUT, 'summary.json'), 'w'), ensure_ascii=False, indent=1)
print(by.to_string())
print(json.dumps({k: v for k, v in summ.items() if k != 'numeric_by_year'}, ensure_ascii=False))
print(pd.DataFrame(srows).to_string())
