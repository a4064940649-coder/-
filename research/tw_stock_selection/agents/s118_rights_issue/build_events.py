#!/usr/bin/env python3
"""S118 步驟 1：除權事件分類＋資料檢查（不計算任何策略報酬）。輸出 events_classified.csv.gz、data_check.json。"""
import json, hashlib, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s118lib as L

E = L.load_exright()
E = E[E['type'].isin(['權', '權息'])].copy()
news = L.load_news(); fsc = L.load_fsc()
C = L.classify(E, news, fsc)
C = C[C['date'] >= '2014-01-01'].reset_index(drop=True)
P = L.Prices(set(C['code']))

# 發行股數變化（除權前一日 → 除權後 40 個交易日），與交易日距離
gro, lead_td, ex_open_vs_ref = [], [], []
for r in C.itertuples():
    g = P.D.get((r.code, r.mkt))
    if g is None or r.date not in g.index:
        gro.append(np.nan); lead_td.append(np.nan); ex_open_vs_ref.append(np.nan); continue
    x = g.index.get_loc(r.date)
    sh = g['shares'].to_numpy(float)
    gro.append(sh[min(x + 40, len(sh) - 1)] / sh[x - 1] - 1 if x >= 1 and sh[x - 1] > 0 else np.nan)
    ex_open_vs_ref.append(g['open'].iloc[x] / r.ref_price - 1 if r.ref_price > 0 else np.nan)
    if pd.notna(r.ann_date):
        cal = P.cal[r.mkt]
        lead_td.append(int(cal.searchsorted(r.date) - cal.searchsorted(r.ann_date)))
    else:
        lead_td.append(np.nan)
C['shares_growth_40'] = gro; C['ann_lead_td'] = lead_td; C['ex_open_vs_ref'] = ex_open_vs_ref
C.to_csv(L.HERE / 'events_classified.csv.gz', index=False)

dc = {}
dc['sources'] = {
    'twse_exright': 'raw/twt49u/twse-exright（TWT49U 封存 2014-01-16～2026-11-20）',
    'tpex_exright': 'raw/tsd_extra/otc_exright（2008～2026-12-04；本研究只用 2014 起）',
    'daily': 'raw/tsd_extra/daily（上市＋上櫃未還原日 K、發行股數，2015-01-05～2026-12-03）',
    'mops_news': '官方日 K 倉庫 tsd 的 data/mops/news（MOPS 重大訊息主旨 1999～2026）；抽出含「增資／除權／認股／配股／基準日／承銷／認購」的列存於 scratchpad/s118/mops_news_sel.csv（119,029 列）。'
                 '注意：tsd 本機是 partial clone，這 30 個年檔的內容是本次 git show 時由 git 自動向該倉庫的 GitHub 遠端補抓的（不是官方網站，也沒有 curl）；早年 data/early/exright 未補抓、未使用。',
    'fsc': 'agents/o_issuance_avoid/fsc_cases_all.csv（金管會申報案件彙總表鏡像；2016 整年與 2025-08 以後缺）',
    'sha256': {k: hashlib.sha256(open(p, 'rb').read()).hexdigest() for k, p in [('mops_news_sel.csv', L.NEWS), ('fsc_cases_all.csv', L.FSC)]},
}
dc['rules'] = dict(
    seo_news='除權日前 60 天內（不含當天）同代號 MOPS 主旨同時含（現金增資|現增）與（認股基準日|認購基準日|除權），且不含（私募|收足股款|初次上|上市前|上櫃前|子公司|特別股|存託憑證|減資）',
    bonus_news='除權日前 60 天內主旨含（盈餘轉增資|資本公積轉增資|配股基準日|配股率|股票股利|無償配|除權（息）基準日|除權（息）交易日）且不含（現金增資|現增|子公司|私募|減資）',
    fsc='除權日前 240 天內生效的金管會案件：現增（item 以「現金」開頭、非減資／特別股）、盈餘／公積轉增資',
    cls='RIGHTS＝seo_news 且非 bonus_news；BONUS＝bonus_news 且非 seo_news；MIXED＝兩者；NONE＝都沒有。策略只用 RIGHTS。')
tab = C.groupby([C['date'].dt.year, 'mkt', 'cls']).size().unstack(['mkt', 'cls']).fillna(0).astype(int)
dc['class_counts_by_year'] = {str(y): {f'{m}|{c}': int(v) for (m, c), v in row.items() if v} for y, row in tab.iterrows()}
dc['class_total'] = C['cls'].value_counts().to_dict()
dc['class_by_type'] = {f'{a}|{b}': int(v) for (a, b), v in C.groupby(['type', 'cls']).size().items()}
xt = pd.crosstab(C['cls'], C['cls_fsc'])
dc['news_vs_fsc_crosstab'] = {r: {c: int(xt.loc[r, c]) for c in xt.columns} for r in xt.index}
# 金管會有涵蓋的期間（排除 2016、2025-08 之後）才比一致率
cov = (C['date'].dt.year != 2016) & (C['date'] < '2025-08-01') & (C['date'] >= '2014-06-01')
cc = C[cov]
dc['agreement_in_fsc_coverage'] = dict(
    n_rights_news=int((cc['cls'] == 'RIGHTS').sum()),
    rights_news_with_fsc_seo=float(cc.loc[cc['cls'] == 'RIGHTS', 'fsc_seo'].mean()),
    rights_news_with_fsc_sdiv=float(cc.loc[cc['cls'] == 'RIGHTS', 'fsc_sdiv'].mean()),
    bonus_news_with_fsc_seo=float(cc.loc[cc['cls'] == 'BONUS', 'fsc_seo'].mean()),
    fsc_rights_classified_news_rights=float((cc.loc[cc['cls_fsc'] == 'RIGHTS', 'cls'] == 'RIGHTS').mean()))
# 發行股數檢查：純權事件
def q(s):
    s = pd.Series(s).dropna()
    return {k: float(v) for k, v in s.quantile([.1, .25, .5, .75, .9]).items()} | dict(n=int(len(s)))
pure = C[C['type'] == '權']
dc['shares_check'] = dict(
    note='純「權」事件：無償配股的發行股數成長應約等於參考價隱含配股率 s＝P/R−1；現增的發行股數成長（含員工認購與公開承銷）通常 ≥ 隱含原股東認股率 r＝(P−R)/(R−p)，且與 s 不同。',
    bonus_ratio_growth_over_impl_s=q(pure.loc[pure['cls'] == 'BONUS', 'shares_growth_40'] / pure.loc[pure['cls'] == 'BONUS', 'impl_s']),
    rights_ratio_growth_over_impl_s=q(pure.loc[pure['cls'] == 'RIGHTS', 'shares_growth_40'] / pure.loc[pure['cls'] == 'RIGHTS', 'impl_s']),
    rights_ratio_growth_over_impl_r=q(pure.loc[pure['cls'] == 'RIGHTS', 'shares_growth_40'] / pure.loc[pure['cls'] == 'RIGHTS', 'impl_r']),
    none_ratio_growth_over_impl_s=q(pure.loc[pure['cls'] == 'NONE', 'shares_growth_40'] / pure.loc[pure['cls'] == 'NONE', 'impl_s']))
def ratio_cls(sub):
    x = sub['shares_growth_40'] / sub['impl_s']
    return dict(n=int(len(sub)), rights_like_gt2=int((x > 2).sum()), bonus_like_0p9_1p1=int(((x > 0.9) & (x < 1.1)).sum()), no_shares=int(x.isna().sum()))
dc['accuracy'] = dict(
    method='只用純「權」事件（無現金股利，參考價只反映增資或配股）：除權後 40 個交易日發行股數成長 g 對參考價隱含配股率 s＝P/R−1。'
           '無償配股 g/s≈1；現增因為認購價高於 0、r 遠大於 s，g/s 通常 >3。以 g/s>2 當「實為現增」、0.9～1.1 當「實為配股」的獨立判準（日 K 發行股數，與分類用的 MOPS／金管會無關）。',
    RIGHTS=ratio_cls(pure[pure['cls'] == 'RIGHTS']), BONUS=ratio_cls(pure[pure['cls'] == 'BONUS']),
    NONE=ratio_cls(pure[pure['cls'] == 'NONE']), MIXED=ratio_cls(pure[pure['cls'] == 'MIXED']))
a = dc['accuracy']
tp = a['RIGHTS']['rights_like_gt2']; fp = a['RIGHTS']['bonus_like_0p9_1p1']; fn = a['NONE']['rights_like_gt2'] + a['MIXED']['rights_like_gt2'] + a['BONUS']['rights_like_gt2']
a['precision_pure'] = tp / (tp + fp) if tp + fp else None
a['recall_pure'] = tp / (tp + fn) if tp + fn else None
rr = C[C['cls'] == 'RIGHTS']
dc['timing'] = dict(
    note='ann_lead_td＝第一則認股基準日公告日到除權日的交易日數（公告日當天算第 0 日）。進場日 e＝除權前 k 日，規則要求公告日（日曆日）早於 e，即 lead ≥ k+1。',
    lead_td_quantiles=q(rr['ann_lead_td']),
    share_eligible={f'k{k}': float((rr['ann_lead_td'] >= k + 1).mean()) for k in (5, 10, 15)},
    fsc_eff_to_ex_days=q((rr['date'] - rr['fsc_eff']).dt.days))
dc['discount_check_no_returns'] = dict(note='認購價（金管會申報暫定價）對除權日前 11 日收盤（約 k=10 進場前一日）的折價；只看分布，不看報酬。',
                                       has_fsc_price=float(rr['fsc_price'].notna().mean()))
disc = []
for r in rr.itertuples():
    g = P.D.get((r.code, r.mkt))
    if g is None or r.date not in g.index or not np.isfinite(r.fsc_price):
        continue
    x = g.index.get_loc(r.date)
    if x >= 11 and g['close'].iloc[x - 11] > 0:
        disc.append(1 - r.fsc_price / g['close'].iloc[x - 11])
dc['discount_check_no_returns']['quantiles'] = q(disc)
dc['discount_check_no_returns']['share_ge_20pct'] = float((np.array(disc) >= 0.2).mean())
dc['price_check'] = dict(note='除權日開盤相對除權參考價（價格資料與事件檔是否對得上）', rights=q(rr['ex_open_vs_ref']),
                         share_within_10pct=float((rr['ex_open_vs_ref'].abs() <= 0.1).mean()))
# 抽查 20 筆 RIGHTS（固定種子）＋ 10 筆 BONUS
cols = ['code', 'mkt', 'date', 'type', 'prev_close', 'ref_price', 'ann_date', 'ann_subject', 'bonus_subject', 'fsc_seo', 'fsc_price', 'fsc_sdiv', 'impl_s', 'impl_r', 'shares_growth_40']
samp = rr.sample(20, random_state=118)[cols]
dc['spot_check_rights_20'] = [{k: (str(v) if isinstance(v, pd.Timestamp) else (None if (isinstance(v, float) and not np.isfinite(v)) else v)) for k, v in r.items()} for r in samp.to_dict('records')]
sb = C[C['cls'] == 'BONUS'].sample(10, random_state=118)[cols]
dc['spot_check_bonus_10'] = [{k: (str(v) if isinstance(v, pd.Timestamp) else (None if (isinstance(v, float) and not np.isfinite(v)) else v)) for k, v in r.items()} for r in sb.to_dict('records')]
json.dump(dc, open(L.HERE / 'data_check.json', 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps({k: dc[k] for k in ('accuracy', 'class_total', 'news_vs_fsc_crosstab', 'agreement_in_fsc_coverage', 'shares_check', 'timing', 'discount_check_no_returns', 'price_check')}, ensure_ascii=False, indent=1, default=str))
