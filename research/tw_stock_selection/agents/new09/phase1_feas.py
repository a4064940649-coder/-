#!/usr/bin/env python3
"""NEW-09 第一階段：重複性查核（grep）＋私募事件建表＋可交易件數（只算件數、成交值門檻，不算任何報酬）。
執行：cd agents/new09 && python3 -I -B phase1_feas.py 2>&1 | tee -a run_log.txt
輸出：events_pp.csv（事件表）、phase1_feas.json（件數）。不讀 0050、不讀 SURGE、不計算任何持有報酬。"""
import os, re, glob, json, datetime
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
RS = AG.parent
RAW = RS / 'raw'
out = {'run_utc': datetime.datetime.utcnow().isoformat(timespec='seconds')}

# ------------------------------------------------------------------ 一、重複性 grep
KW = {
    'C1_attention_disposal': r'注意股|處置|attention|disposal',
    'C2a_seo': r'現金增資|現增|\bseo\b|rights_issue',
    'C2b_private_placement': r'私募|private_placement|placement_detail',
    'C3_calendar': r'農曆|春節|lunar|turn_of_month|月初|pre_holiday|假期前|假日前|季節|seasonal|財報季|earnings_season|一月效應|january|五窮|除權息旺季|年底',
}
dup = {}
for k, pat in KW.items():
    rx = re.compile(pat, re.I); hits = {}
    for d in sorted(os.listdir(AG)):
        if d in ('new07', 'new09') or not (AG / d).is_dir():
            continue
        n = 0
        for dp, dn, fn in os.walk(AG / d):
            for f in fn:
                if not f.endswith(('.txt', '.md', '.py', '.json')):
                    continue
                fp = os.path.join(dp, f)
                try:
                    if os.path.getsize(fp) > 5_000_000:
                        continue
                    n += len(rx.findall(open(fp, encoding='utf-8', errors='ignore').read()))
                except Exception:
                    pass
        if n:
            hits[d] = n
    dup[k] = {'n_folders': len(hits), 'top': sorted(hits.items(), key=lambda x: -x[1])[:25]}
    print(k, '命中資料夾', len(hits))
bl = open(RS / 'BACKLOG.md', encoding='utf-8').read()
dup['backlog_hits'] = {k: len(re.findall(p, bl, re.I)) for k, p in KW.items()}
out['dupcheck'] = dup
print('BACKLOG 命中', dup['backlog_hits'])

# ------------------------------------------------------------------ 二、私募董事會決議事件（重大訊息主旨）
PP = '私募'
BOARD = '董事會'
ACT = '決議|通過|擬'
EQ = '普通股|現金增資|現增|新股|有價證券|策略性?投資人|增資'
EXCL = ('公司債|可轉換|轉換公司|存託|海外|子公司|孫公司|代子|代.{0,10}公告|參與|認購|投資[^人者]|收購|定價|價格|價款|基準日|繳款|不繼續|不再|不在繼續|'
        '撤銷|撤回|停止|終止|取消|更正|修正|補充|擇一|召開|股東.{0,6}會.{0,4}通過|換發|收回|註銷|提高|股數由|變更|應募人|剩餘期限|未能|延長|'
        '資金用途|執行|情形|完成|收足|生效|核准|重整|說明|澄清|媒體|報導|減少|調整|次數|股東臨時會通過|股東常會通過|'
        '補辦|訂價|取得|或私募|私募或|兩者|搭配|登錄|申請上市|申請上櫃')  # 第 2 版（13:28）：加補辦公開發行、訂價、取得他公司私募、公募／私募擇一


def classify(s):
    m = s.str.contains(PP) & (s.str.contains(BOARD) | s.str.contains('擬')) & s.str.contains(ACT) & s.str.contains(EQ) & ~s.str.contains(EXCL)
    pref_only = s.str.contains('特別股') & ~s.str.contains('普通股')
    return m & ~pref_only


N = pd.concat([pd.read_csv(f, dtype=str) for f in sorted(glob.glob(str(RAW / 'ext_events/news_subjects/news_*.csv.gz')))], ignore_index=True)
N['s'] = N.subject.fillna('').str.replace(r'\s+', '', regex=True)
N = N[N.stock_id.str.fullmatch(r'\d{4}') & N.market.isin(['sii', 'otc', 'pub'])]
ev = N[classify(N.s)].copy()
ev['date'] = pd.to_datetime(ev.date)
ev = ev.sort_values(['stock_id', 'date', 'time'], kind='mergesort')
keep, f12, f36, last = [], [], [], {}
lastkeep = {}
for i, c, d in zip(ev.index, ev.stock_id, ev.date):
    lk = lastkeep.get(c)
    if lk is not None and (d - lk).days <= 30:
        keep.append(False); f12.append(False); f36.append(False); continue
    keep.append(True)
    f12.append(lk is None or (d - lk).days > 365)
    f36.append(lk is None or (d - lk).days > 1095)
    lastkeep[c] = d
ev['keep'] = keep; ev['new12'] = f12; ev['first36'] = f36
evk = ev[ev.keep].copy()
print('私募事件（30 日去重後）', len(evk), '市場別', evk.market.value_counts().to_dict())

# 與 E3（上游分類，sii／otc）比對：±3 日同代號
E3 = pd.read_csv(RAW / 'ext_events/events/ev_takeover.csv.gz', dtype=str)
E3 = E3[E3['class'] == 'E3'].copy(); E3['date'] = pd.to_datetime(E3.date)
def match(a, b, tol=3):
    bd = b.groupby('stock_id').date.apply(list).to_dict(); n = 0
    for c, d in zip(a.stock_id, a.date):
        n += any(abs((x - d).days) <= tol for x in bd.get(c, []))
    return n
mine_si = evk[evk.market.isin(['sii', 'otc'])]
out['e3_compare'] = dict(e3_n=len(E3), mine_sii_otc=len(mine_si), e3_found_in_mine=match(E3, mine_si), mine_found_in_e3=match(mine_si, E3),
                         mine_pub=int((evk.market == 'pub').sum()))
print('E3 比對', out['e3_compare'])

# ------------------------------------------------------------------ 三、交易日曆、可交易件數（只用有無成交列與成交值）
codes = set(evk.stock_id)
P = []
for f in sorted(glob.glob(str(RAW / 'tsd_extra/daily/20*/*.parquet'))):
    d = pd.read_parquet(f, columns=['date', 'code', 'market', 'amount', 'close'])
    P.append(d[d.market.isin(['twse', 'tpex'])].assign(src='tsd'))
for f in sorted(glob.glob(str(RAW / 'ext_tpex_hist/tables/daily/20*/*.parquet'))):
    d = pd.read_parquet(f, columns=['date', 'code', 'market', 'amount', 'close'])
    P.append(d[d.market == 'tpex'].assign(src='tpexh'))
a = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, usecols=['date', 'code', 'amount', 'close'])
P.append(a.assign(market='twse', src='asoul'))
P = pd.concat(P, ignore_index=True); P['date'] = pd.to_datetime(P.date.astype(str)); P['code'] = P.code.astype(str)
P = P[~((P.src != 'tsd') & (P.date >= pd.Timestamp('2015-01-01')))]
cal = pd.DatetimeIndex(sorted(set(P.loc[P.market == 'twse', 'date'])))
cal = cal[(cal >= pd.Timestamp('2007-01-02')) & (cal <= pd.Timestamp('2026-10-22'))]
e50d = pd.DatetimeIndex(pd.read_csv(AG / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', usecols=['date'], parse_dates=['date'])['date'])
out['calendar'] = dict(n=len(cal), first=str(cal[0].date()), last=str(cal[-1].date()),
                       missing_in_e50=[str(x.date()) for x in cal.difference(e50d)][:20], e50_not_in_cal=[str(x.date()) for x in e50d[(e50d >= cal[0]) & (e50d <= cal[-1])].difference(cal)][:20])
print('日曆', out['calendar'])
P = P[P.code.isin(codes)].sort_values(['code', 'date', 'src']).drop_duplicates(['code', 'date'])
P = P[(P.close > 0)]
ci = {c: j for j, c in enumerate(sorted(codes))}; di = {d: i for i, d in enumerate(cal)}
T, Nn = len(cal), len(ci)
AMT = np.zeros((T, Nn)); ROW = np.zeros((T, Nn), bool); MKT = np.full((T, Nn), '', dtype=object)
Q = P[P.date.isin(di)]
ti = Q.date.map(di).to_numpy(); tj = Q.code.map(ci).to_numpy()
AMT[ti, tj] = Q.amount.fillna(0).to_numpy(float); ROW[ti, tj] = True; MKT[ti, tj] = Q.market.to_numpy()
TV60 = pd.DataFrame(AMT).rolling(60, min_periods=60).mean().to_numpy()
NR = np.cumsum(ROW, 0)

rows = []
for _, r in evk.iterrows():
    av = pd.Timestamp(r.avail_date)
    te = int(np.searchsorted(cal.values, np.datetime64(av), 'left'))   # 進場日（可得日起第一個交易日）
    if te >= T or te < 1:
        continue
    ts = te - 1; j = ci[r.stock_id]
    rows.append(dict(stock_id=r.stock_id, name=r['name'], news_market=r.market, date=str(r.date.date()), time=r.time, avail_date=r.avail_date,
                     entry_date=str(cal[te].date()), signal_date=str(cal[ts].date()), new12=bool(r.new12), first36=bool(r.first36),
                     row_sig=bool(ROW[ts, j]), nrows=int(NR[ts, j]), tv60=float(TV60[ts, j]) if np.isfinite(TV60[ts, j]) else np.nan,
                     px_mkt=MKT[ts, j], subject=r.subject))
R = pd.DataFrame(rows)
R['tradable'] = R.row_sig & (R.nrows >= 60) & (R.tv60 >= 5e6)
R['year'] = R.entry_date.str[:4]
R['seg'] = np.where(R.entry_date < '2019-04-01', 'train', 'valid')
R = R[(R.entry_date >= '2008-01-02') & (R.entry_date <= '2026-10-22')]
R.to_csv(HERE / 'events_pp.csv', index=False)
def cnt(x):
    return dict(n=len(x), tradable=int(x.tradable.sum()))
out['counts'] = {
    'all_2008_2026': cnt(R), 'new12': cnt(R[R.new12]), 'first36': cnt(R[R.first36]),
    'new12_train': cnt(R[R.new12 & (R.seg == 'train')]), 'new12_valid': cnt(R[R.new12 & (R.seg == 'valid')]),
    'first36_train': cnt(R[R.first36 & (R.seg == 'train')]), 'first36_valid': cnt(R[R.first36 & (R.seg == 'valid')]),
    'new12_tradable_by_pxmkt': R[R.new12 & R.tradable].px_mkt.value_counts().to_dict(),
    'new12_tradable_news_pub': int((R.new12 & R.tradable & (R.news_market == 'pub')).sum()),
    'new12_tradable_by_year': R[R.new12 & R.tradable].groupby('year').size().to_dict(),
    'first36_tradable_by_year': R[R.first36 & R.tradable].groupby('year').size().to_dict(),
    'new12_tv60_ge_3000w_tradable': int((R.new12 & R.tradable & (R.tv60 >= 3e7)).sum()),
    'new12_no_row_at_signal': int((R.new12 & ~R.row_sig).sum()),
}
# 私募明細表對 pub（已下市／不在現行市場）事件的覆蓋：描述倖存者偏誤
PD = pd.read_csv(RAW / 'ext_events/events/ev_placement_detail.csv.gz', dtype=str)
pdc = set(PD.stock_id)
x = R[R.new12 & R.tradable]
out['detail_coverage'] = dict(sii_otc=float(x[x.news_market != 'pub'].stock_id.isin(pdc).mean()), pub=float(x[x.news_market == 'pub'].stock_id.isin(pdc).mean()),
                              n_pub=int((x.news_market == 'pub').sum()))
print(json.dumps(out['counts'], ensure_ascii=False, indent=1))
print('明細覆蓋', out['detail_coverage'])
json.dump(out, open(HERE / 'phase1_feas.json', 'w'), ensure_ascii=False, indent=1, default=str)
print('寫出 events_pp.csv、phase1_feas.json')
