# -*- coding: utf-8 -*-
"""NEW-05 第一階段：被公開收購事件表（重建，含後來下市、市場別被標成 pub 的被收購公司）。
只讀重大訊息主旨與日 K 是否「存在」（有無成交列、成交值），不算任何報酬。
用法：python3 -I -B phase1_events.py
輸出：tender_subjects.csv.gz（含「公開收購」全部主旨）、events_tender.csv（主事件＋後續）、phase1_counts.json
"""
import glob, json, os, re, sys
import pandas as pd
import numpy as np

ROOT = '/home/user/-/research/tw_stock_selection'
OUT = os.path.join(ROOT, 'agents/new05')
NEWS = os.path.join(ROOT, 'raw/ext_events/news_subjects/news_*.csv.gz')

# ---- 1. 主旨 ----
L = []
for f in sorted(glob.glob(NEWS)):
    d = pd.read_csv(f, dtype=str)
    s = d.subject.fillna('').str.replace(r'\s', '', regex=True)
    d = d[s.str.contains('公開收購')].copy()
    d['s'] = d.subject.fillna('').str.replace(r'\s', '', regex=True)
    L.append(d)
S = pd.concat(L, ignore_index=True)
S.to_csv(os.path.join(OUT, 'tender_subjects.csv.gz'), index=False)

# ---- 2. 被收購方（本公司被公開收購）主旨分類；規則寫死 ----
EXC = r'應賣|參與|參加|以公開收購方式取得|公告之「|子公司|孫公司|母公司|澄清|媒體報|公司債|債券|次順位|庫藏|買回|特別股|存託憑證之|代.{0,12}公告|投資.{0,6}公司公開收購(?!本公司)'
FOLLOW = r'期間屆滿|屆滿|條件已成就|條件成就|已達|延長|更正|補充|修正|核准|未通過|不予|對價|匯入|交割|當然解任|三分之一|二分之一|結果公告|撤回|撤銷|停止|終止|順延|變更|取得本公司已發行'


def is_target(row):
    s = row.s
    if '公開收購' not in s:
        return False
    if re.search(EXC, s):
        return False
    nm = str(row['name']).replace('*', '').replace('-KY', '').replace('F-', '')
    # v2（12:3x 看過主旨清單後加；不涉報酬）：收購方自己的公告一律排除
    if re.match(r'^(公告)?本公司(董事會)?(決議)?(通過)?(擬)?(以)?公開收購(?!本公司|本行)', s):
        return False
    pats = [r'接獲.{0,120}公開收購', r'公開收購本公司', r'公開收購本行', r'對.{0,120}公開收購(本公司|本行)',
            r'公開收購之回應', r'公開收購.{0,30}審議', r'擬公開收購本公', r'公開收購本公']
    if any(re.search(p, s) for p in pats):
        # 排除「本公司公開收購XX公司」型（收購方自己的公告）
        if re.match(r'^(公告)?本公司(董事會決議(通過)?)?公開收購(?!本公司)', s) and '接獲' not in s and '對' not in s[:6]:
            return False
        return True
    if len(nm) >= 2 and re.search('公開收購.{0,6}' + re.escape(nm), s) and nm not in s.split('公開收購')[0]:
        return True
    return False


S['tgt'] = S.apply(is_target, axis=1)
T = S[S.tgt].copy()
T['follow_kw'] = T.s.str.contains(FOLLOW)
T = T.sort_values(['stock_id', 'date', 'time']).reset_index(drop=True)
# 主事件：同代號 120 個日曆日內第一則（不論是否為後續字樣；若第一則就是後續字樣，標 first_is_follow=1）
T['dtt'] = pd.to_datetime(T.date)
rows = []
for sid, g in T.groupby('stock_id'):
    last = None; case = 0
    for i, r in g.iterrows():
        if last is None or (r.dtt - last).days > 120:
            case += 1; main = 1
        else:
            main = 0
        last = r.dtt if main else last
        rows.append((i, case, main))
idx = pd.DataFrame(rows, columns=['i', 'case', 'main']).set_index('i')
T = T.join(idx)
T['case_id'] = T.stock_id + '_' + T.case.astype(str)
# v2：前 365 個日曆日內同代號已有主事件者（同案延長、再申報）不算新事件
T['first12m'] = 1
for sid, g in T[T.main == 1].groupby('stock_id'):
    dd = g.dtt.tolist(); ii = g.index.tolist()
    for k in range(1, len(dd)):
        if (dd[k] - dd[k - 1]).days <= 365:
            T.loc[ii[k], 'first12m'] = 0
T.loc[T.main == 0, 'first12m'] = 0
T.drop(columns=['dtt']).to_csv(os.path.join(OUT, 'events_tender_all_subjects.csv'), index=False)

# 後續公告（全部「公開收購」主旨中，案號窗口內同代號者；含收購方公告不在此）——結果欄（事後）
M = T[(T.main == 1) & (T.first12m == 1)].copy()
S['dt'] = pd.to_datetime(S.date)
res = []
for _, r in M.iterrows():
    w = S[(S.stock_id == r.stock_id) & (S.dt >= pd.Timestamp(r.date)) & (S.dt <= pd.Timestamp(r.date) + pd.Timedelta(days=150))]
    ss = ' | '.join(w.s.tolist())
    res.append(dict(case_id=r.case_id,
                    n_follow=len(w) - 1,
                    kw_success=int(bool(re.search(r'條件已成就|條件成就|已達最低|已達預定', ss))),
                    kw_extend=int('延長' in ss),
                    kw_end=int('屆滿' in ss),
                    kw_fail=int(bool(re.search(r'未達|不成就|未成就|撤回|撤銷|停止|終止|未通過|不予', ss))),
                    kw_prorate=int(bool(re.search(r'超過預定|按比例|比例', ss)))))
M = M.merge(pd.DataFrame(res), on='case_id')

# ---- 3. 日 K 存在性（上市＋上櫃；含已下市）：v3 改用 talib.load_px_long（tsd_extra／tpex_hist／asoul＋data_panel 補 asoul 缺列）
codes = set(M.stock_id)
sys.path.insert(0, OUT)
import talib  # noqa: E402
P = talib.load_px_long(codes)
P['date'] = P.date.dt.strftime('%Y-%m-%d')
P = P.rename(columns={'mkt': 'market'})
cal = pd.read_csv(os.path.join(ROOT, 'raw/ext_ownership/trading_days.txt'), header=None, names=['d']).d.astype(str).tolist() \
    if os.path.exists(os.path.join(ROOT, 'raw/ext_ownership/trading_days.txt')) else None

out = []
for _, r in M.iterrows():
    g = P[P.code == r.stock_id]
    ad = r.avail_date if isinstance(r.avail_date, str) else r.date
    # 進場日 e＝avail_date（盤前公告＝當日開盤；其餘＝次一交易日）；訊號日＝e 之前最後一個有列的交易日
    pre = g[g.date < ad]
    post = g[g.date >= ad]
    sig = pre.iloc[-1] if len(pre) else None
    ent = post.iloc[0] if len(post) else None
    tv20 = pre.tail(20).amount.fillna(0).mean() if len(pre) else np.nan
    out.append(dict(case_id=r.case_id, has_sig=sig is not None and str(sig.date) >= str(pd.Timestamp(ad) - pd.Timedelta(days=10))[:10],
                    sig_date=None if sig is None else sig.date, sig_mkt=None if sig is None else sig.market,
                    entry_date=None if ent is None else ent.date,
                    entry_has_open=bool(ent is not None and pd.notna(ent.open) and ent.open > 0),
                    tv20=tv20, last_px_date=g.date.max() if len(g) else None))
M = M.merge(pd.DataFrame(out), on='case_id')
M.to_csv(os.path.join(OUT, 'events_tender.csv'), index=False)

# ---- 4. 計數 ----
def cnt(df):
    return dict(n=int(len(df)), sii=int((df.sig_mkt == 'twse').sum()), otc=int((df.sig_mkt == 'tpex').sum()))

M['entry_date'] = M.entry_date.fillna('')
trd = M[M.has_sig & M.entry_has_open]
tr = trd[(trd.entry_date >= '2008-01-02') & (trd.entry_date <= '2019-03-31')]
va = trd[(trd.entry_date >= '2019-04-01') & (trd.entry_date <= '2026-10-22')]
C = dict(main_events_all=int(len(M)), main_by_market_label=M.market.value_counts().to_dict(),
         first_is_follow=int(M.follow_kw.sum()),
         tradable_train=cnt(tr), tradable_valid=cnt(va),
         train_tv_ge_5m=int((tr.tv20 >= 5e6).sum()), train_tv_ge_10m=int((tr.tv20 >= 1e7).sum()),
         train_tv_ge_30m=int((tr.tv20 >= 3e7).sum()),
         valid_tv_ge_5m=int((va.tv20 >= 5e6).sum()), valid_tv_ge_10m=int((va.tv20 >= 1e7).sum()),
         train_by_year=tr.entry_date.str[:4].value_counts().sort_index().to_dict(),
         valid_by_year=va.entry_date.str[:4].value_counts().sort_index().to_dict(),
         train_no_price=int(((M.date >= '2008-01-01') & (M.date <= '2019-03-31') & ~(M.has_sig & M.entry_has_open)).sum()))
json.dump(C, open(os.path.join(OUT, 'phase1_counts.json'), 'w'), ensure_ascii=False, indent=1)
print(json.dumps(C, ensure_ascii=False, indent=1))
