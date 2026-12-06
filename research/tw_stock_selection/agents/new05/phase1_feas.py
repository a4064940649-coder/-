# -*- coding: utf-8 -*-
"""NEW-05 第一階段可行性：事件日（被收購方或收購方較早者）、後續公告（條件成就／期間屆滿／失敗／延長／超額比例）涵蓋、
收購價在主旨出現的件數、進場日開盤是否漲停（只計數）、持有窗內除權息與停牌、成交值（件數統計）。不算任何報酬。
用法：python3 -I -B phase1_feas.py   （先跑 phase1_events.py）
輸出：phase1_cases.csv（每案）、phase1_followups.csv（每則後續）、phase1_feas.json
"""
import glob, json, os, re
import numpy as np, pandas as pd

ROOT = '/home/user/-/research/tw_stock_selection'
OUT = os.path.join(ROOT, 'agents/new05')
S = pd.read_csv(os.path.join(OUT, 'tender_subjects.csv.gz'), dtype=str)
S['dtt'] = pd.to_datetime(S.date)
M = pd.read_csv(os.path.join(OUT, 'events_tender.csv'), dtype=str)
M = M[(M.has_sig == 'True') & (M.entry_has_open == 'True')]
M = M[(M.entry_date >= '2008-01-02') & (M.entry_date <= '2026-10-22')].copy()

PARTIC = r'應賣|參與|參加|代子公司.{0,20}公告參|澄清'
CAT = {'COND': r'條件(均)?(已)?(經)?成就|已達最低|已達預定|條件成就',
       'END': r'期間(已)?屆滿|期間屆至|將於.{0,12}截止',
       'FAIL': r'未達最低|未成就|不成就|撤回|撤銷|停止(辦理)?公開收購|終止|未通過|不予|未獲|不核准|否准',
       'EXT': r'延長',
       'PRORATE': r'超過預定(收購)?最高|按比例|超過預定收購數量',
       'APPROVE': r'核准'}


def short(nm):
    return str(nm).replace('*', '').replace('-KY', '').replace('F-', '').strip()


cases = []; fol = []
for _, r in M.iterrows():
    nm = short(r['name']); d0 = pd.Timestamp(r.date)
    w = S[(S.dtt >= d0 - pd.Timedelta(days=30)) & (S.dtt <= d0 + pd.Timedelta(days=200))]
    own = w.stock_id == r.stock_id
    acq = (w.stock_id != r.stock_id) & w.s.str.contains(re.escape(nm)) & ~w.s.str.contains(PARTIC) if len(nm) >= 2 else own & False
    w = w[own | acq].copy(); w['side'] = np.where(w.stock_id == r.stock_id, 'target', 'acquirer')
    # 事件日：主事件與收購方較早公告（前 30 日內、收購方自己的「公開收購〇〇」公告）
    pre = w[(w.side == 'acquirer') & (w.dtt <= d0)]
    first = pre.sort_values(['date', 'time']).iloc[0] if len(pre) else None
    ev_date, ev_time, ev_avail, ev_src = r.date, r.time, r.avail_date, 'target'
    if first is not None and (first.date, first.time) < (r.date, r.time):
        ev_date, ev_time, ev_avail, ev_src = first.date, first.time, first.avail_date, 'acquirer'
    post = w[(w.date + w.time.fillna('')) > (r.date + str(r.time))]
    info = dict(case_id=r.case_id, stock_id=r.stock_id, name=r['name'], mkt=r.sig_mkt, tgt_date=r.date, tgt_time=r.time,
                ev_date=ev_date, ev_time=ev_time, ev_avail=ev_avail, ev_src=ev_src, n_post=len(post))
    for k, pat in CAT.items():
        x = post[post.s.str.contains(pat, regex=True)]
        if k == 'FAIL':
            x = x[~x.s.str.contains(r'要求|函請|請求|呼籲')]   # v2：被收購方要求主管機關停止的防禦性公告不算失敗
        if k == 'APPROVE':
            x = x[~x.s.str.contains(CAT['FAIL'])]
        info['first_' + k] = x.avail_date.min() if len(x) else ''
        info['n_' + k] = int(len(x))
    info['price_in_subject'] = int(w.s.str.contains(r'每股(新台幣|新臺幣)?\d').any())
    cases.append(info)
    for _, x in post.iterrows():
        cats = [k for k, pat in CAT.items() if re.search(pat, x.s) and not (k == 'FAIL' and re.search(r'要求|函請|請求|呼籲', x.s))]
        fol.append(dict(case_id=r.case_id, date=x.date, time=x.time, avail_date=x.avail_date, side=x.side, cats='|'.join(cats), s=x.s))
C = pd.DataFrame(cases); F = pd.DataFrame(fol)
F.to_csv(os.path.join(OUT, 'phase1_followups.csv'), index=False)

# ---- 價格存在性、開盤漲停（只計數）、窗內除權息／停牌、成交值
codes = set(C.stock_id)
import sys
sys.path.insert(0, OUT)
import talib  # noqa: E402
P = talib.load_px_long(codes)
P['date'] = P.date.dt.strftime('%Y-%m-%d')
P['change'] = P.close - P.ref
cal = sorted(set(P.date))


def tick(p):
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)


def limup(ref, d):
    pct = 0.07 if d < '2015-06-01' else 0.10
    u = ref * (1 + pct); t = tick(u); return np.floor(u / t + 1e-9) * t


out = []
for i, r in C.iterrows():
    g = P[P.code == r.stock_id].reset_index(drop=True)
    e = g.index[g.date >= r.ev_avail]
    k_first = None; n_lu = 0
    if len(e):
        e0 = e[0]
        for k in range(0, 10):
            if e0 + k >= len(g):
                break
            x = g.iloc[e0 + k]
            ref = x.close - x.change if pd.notna(x.change) else np.nan
            if not (pd.notna(x.open) and x.open > 0 and pd.notna(ref) and ref > 0):
                continue
            if x.open >= limup(ref, x.date) - 1e-9:
                n_lu += 1; continue
            k_first = k; break
        win = g.iloc[e0:e0 + 60]
        prevc = g.close.shift(1).iloc[e0:e0 + 60]
        refw = win.close - win.change
        exr = int(((refw - prevc).abs() > 0.0051 * prevc).sum())
        tv_post = float(g.amount.iloc[e0:e0 + 20].fillna(0).mean())
        # 停牌：窗內日曆交易日 vs 有列數
        if len(win):
            ci = [c for c in cal if win.date.iloc[0] <= c <= win.date.iloc[-1]]
            miss = len(ci) - len(win)
        else:
            miss = 0
        rows_after = int((g.date >= r.ev_avail).sum())
    else:
        exr = tv_post = miss = rows_after = np.nan
    out.append(dict(case_id=r.case_id, k_first_buyable=k_first, n_limup_open_first10=n_lu, exright_days_60=exr,
                    tv20_post=tv_post, halt_rows_missing_60=miss, rows_after_entry=rows_after,
                    last_row=g.date.max() if len(g) else ''))
C = C.merge(pd.DataFrame(out), on='case_id')
C['entry_date'] = C.case_id.map(dict(zip(M.case_id, M.entry_date)))
C['tv20_pre'] = C.case_id.map(dict(zip(M.case_id, M.tv20.astype(float))))
C.to_csv(os.path.join(OUT, 'phase1_cases.csv'), index=False)

tr = C[C.entry_date <= '2019-03-31']; va = C[C.entry_date >= '2019-04-01']


def summ(x):
    kf = x.k_first_buyable
    return dict(n=int(len(x)), sii=int((x.mkt == 'twse').sum()), otc=int((x.mkt == 'tpex').sum()),
                ev_src_acquirer=int((x.ev_src == 'acquirer').sum()),
                has_COND=int((x.first_COND != '').sum()), has_END=int((x.first_END != '').sum()), has_FAIL=int((x.first_FAIL != '').sum()),
                has_EXT=int((x.first_EXT != '').sum()), has_PRORATE=int((x.first_PRORATE != '').sum()),
                has_COND_or_END_or_FAIL=int(((x.first_COND != '') | (x.first_END != '') | (x.first_FAIL != '')).sum()),
                price_in_subject=int(x.price_in_subject.sum()),
                buyable_day0=int((kf == 0).sum()), buyable_day1_4=int(((kf >= 1) & (kf <= 4)).sum()), buyable_day5_9=int(((kf >= 5) & (kf <= 9)).sum()),
                not_buyable_10d=int(kf.isna().sum()),
                tv20_pre_ge_5m=int((x.tv20_pre >= 5e6).sum()), tv20_post_ge_5m=int((x.tv20_post >= 5e6).sum()), tv20_post_ge_20m=int((x.tv20_post >= 2e7).sum()),
                exright_in_60=int((x.exright_days_60 > 0).sum()), halt_missing_in_60=int((x.halt_rows_missing_60 > 0).sum()),
                rows_after_lt60=int((x.rows_after_entry < 60).sum()),
                entry_before_2015_08=int((x.entry_date < '2015-08-24').sum()))


J = dict(train=summ(tr), valid=summ(va))
J['cond_to_entry_days_median_train'] = None
json.dump(J, open(os.path.join(OUT, 'phase1_feas.json'), 'w'), ensure_ascii=False, indent=1)
print(json.dumps(J, ensure_ascii=False, indent=1))
