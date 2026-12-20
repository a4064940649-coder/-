#!/usr/bin/env python3
"""N05 TREND-CB 可行性關卡（PREREG 第八節 F1～F4＋LONG-TIMING 事件驗收）。
零試驗：只用 TAIEX 收盤（訊號狀態）、CB 的價格帶、成交單位、參考價欄是否有值；不算任何報酬。
用法：python3 -I -B feasibility.py   （輸出 FEASIBILITY.json；FEASIBILITY.txt 由人工依 json 撰寫）
"""
import glob, hashlib, json, math, os
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
TAIEX = os.path.join(ROOT, 'agents/integrate_o6/data/taiex_twii.csv')
TAIEX_SHA = '648adb5c8c60cf20615403f38659d4d59d8cc6e51bfd3280a3d9199a15c10b20'
LT_RES = os.path.join(ROOT, 'agents/long_timing/results.json')
CB_GLOB = os.path.join(ROOT, 'raw/ext_cb/cb_daily/cb_daily_20*.csv.gz')
PREREG = os.path.join(HERE, 'PREREG.txt')
START, END = '2016-02-01', '2026-10-22'
TRAIN = ('2016-02-01', '2021-12-30'); VALID = ('2021-12-30', '2026-10-22')
BANDS = {'R1_NP': (95.0, 103.0), 'R2_BAL': (100.0, 120.0)}
CAPS = [600_000, 800_000, 1_000_000, 1_500_000, 2_000_000]
MAIN_CAP = 1_000_000


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def taiex_state():
    assert sha(TAIEX) == TAIEX_SHA, 'TAIEX sha256 不符'
    t = pd.read_csv(TAIEX, parse_dates=['date']).sort_values('date')
    t = t[t.date != '2026-09-20'].reset_index(drop=True)        # LONG-TIMING 事前寫死刪除（星期日）
    c = t.close.values.astype(float)
    ma = pd.Series(c).rolling(200).mean().values
    st = np.zeros(len(c), dtype=bool); first = int(np.argmax(~np.isnan(ma)))
    s = c[first] >= ma[first]
    for i in range(len(c)):
        if i < first:
            st[i] = False; continue
        if s and c[i] < ma[i] * 0.98: s = False
        elif (not s) and c[i] > ma[i] * 1.02: s = True
        st[i] = s
    dates = t.date.dt.strftime('%Y-%m-%d').values
    tgt = np.r_[False, st[:-1]]                                   # 第 i 天目標＝嚴格早於第 i 天的最後一個 TAIEX 日狀態
    return dates, tgt


def check_long_timing(dates, tgt):
    ev_lt = json.load(open(LT_RES))['main']['D_MA200B']['events']
    ev_lt = [(e['date'], e['dir']) for e in ev_lt]              # 只取日期與方向
    i0 = int(np.searchsorted(dates, '2008-01-02'))
    ev = [(dates[i], 'entry' if tgt[i] else 'exit') for i in range(i0 + 1, len(dates)) if tgt[i] != tgt[i - 1]]
    return dict(n_ours=len(ev), n_long_timing=len(ev_lt), start_state_on_2008_01_02=bool(tgt[i0]),
                identical=ev == ev_lt, first_mismatch=next(((a, b) for a, b in zip(ev, ev_lt) if a != b), None))


def off_periods(dates, tgt):
    out, i = [], 0
    n = len(dates)
    while i < n:
        if not tgt[i]:
            j = i
            while j + 1 < n and not tgt[j + 1]: j += 1
            out.append((i, j)); i = j + 1
        else:
            i += 1
    res = []
    s_idx = int(np.searchsorted(dates, START)); e_idx = int(np.searchsorted(dates, END, side='right')) - 1
    for a, b in out:
        if b < s_idx or a > e_idx: continue
        i0 = a if a >= s_idx else s_idx                           # 2016-02-01 已是 off：從該日起算
        if i0 + 1 > e_idx: continue
        res.append(dict(i0=i0, end=min(b, e_idx), started_before_window=a < s_idx))
    return res


def load_cb():
    fs = sorted(f for f in glob.glob(CB_GLOB) if int(os.path.basename(f)[9:13]) >= 2014)
    d = pd.concat([pd.read_csv(f, dtype={'cb_id': str}, usecols=['date', 'cb_id', 'name', 'trade_type', 'close', 'open', 'units', 'next_ref'])
                   for f in fs], ignore_index=True)
    d = d[d.trade_type == '等價'].copy()
    d['units'] = d.units.fillna(0)
    d['traded'] = (d.units > 0) & d.close.notna()
    return d


def main():
    dates, tgt = taiex_state()
    lt = check_long_timing(dates, tgt)
    per = off_periods(dates, tgt)
    cb = load_cb()
    cb_max_date = cb.date.max()
    first_row = cb.groupby('cb_id').date.min()
    last_row = cb.sort_values('date').groupby('cb_id').tail(1).set_index('cb_id')
    pos = {d: k for k, d in enumerate(dates)}
    cb = cb[cb.date.isin(pos)]
    cb['k'] = cb.date.map(pos)
    by_day = {k: g.set_index('cb_id') for k, g in cb.groupby('k')}
    traded = cb[cb.traded]
    fpos = {cid: pos.get(dt) for cid, dt in first_row.items()}

    def eligible(k, band):
        g = by_day.get(k)
        if g is None: return []
        lo, hi = band
        cand = g[g.traded & (g.close >= lo) & (g.close <= hi) & ~g.name.str.contains('交換', na=False)]
        w = traded[(traded.k > k - 20) & (traded.k <= k)].groupby('cb_id').units.agg(['count', 'sum'])
        rows = []
        for cid, r in cand.iterrows():
            fp = fpos.get(cid)
            if fp is None or k - fp < 20: continue
            if cid not in w.index or w.loc[cid, 'count'] < 8 or w.loc[cid, 'sum'] < 100: continue
            rows.append((float(r.close), -float(r.units), cid))
        rows.sort()
        return [cid for _, _, cid in rows]

    out = dict(taiex_sha256=TAIEX_SHA, prereg_sha256=sha(PREREG), cb_max_date=cb_max_date, long_timing_check=lt, periods=[])
    for p in per:
        k0, kend = p['i0'], p['end']
        rec = dict(formation=dates[k0], off_end=dates[kend], off_days=int(kend - k0 + 1), started_before_window=p['started_before_window'])
        for nm, band in BANDS.items():
            el = eligible(k0, band)
            top = el[:20]
            fills = {}
            delist = []
            for cap in CAPS:
                tgt_each = cap / 20.0; spent = {c: 0.0 for c in top}; units_b = {c: 0 for c in top}
                for kk in range(k0 + 1, min(k0 + 5, kend) + 1):
                    g = by_day.get(kk)
                    if g is None: continue
                    for c in top:
                        if c not in g.index: continue
                        r = g.loc[c]
                        if not (r.units > 0) or pd.isna(r.open): continue
                        px = float(r.open) * 1000.0
                        lim = int(math.floor(0.2 * float(r.units)))
                        n = min(lim, int(math.floor((tgt_each - spent[c]) / px)))
                        if n > 0: spent[c] += n * px; units_b[c] += n
                fills[str(cap)] = sum(spent.values()) / cap
                if cap == MAIN_CAP:
                    for c in top:
                        if units_b[c] > 0:
                            ld = last_row.loc[c, 'date']
                            if dates[k0] <= ld <= dates[kend] and ld < cb_max_date:
                                nr = last_row.loc[c, 'next_ref']
                                delist.append(dict(cb_id=c, last_date=ld, ref_ok=bool(pd.notna(nr) and float(nr) > 0)))
                    n_bonds_bought = sum(1 for c in top if units_b[c] > 0)
            rec[nm] = dict(n_eligible=len(el), n_top=len(top), fill_by_capital=fills, n_bonds_bought_1m=n_bonds_bought, delist_events_1m=delist)
        out['periods'].append(rec)

    P = out['periods']; G = {}
    for nm in BANDS:
        ne = [r[nm]['n_eligible'] for r in P]
        f1 = dict(median=float(np.median(ne)) if ne else None, min=int(min(ne)) if ne else None)
        f1['pass'] = bool(ne) and f1['median'] >= 20 and f1['min'] >= 10
        fr = [r[nm]['fill_by_capital'][str(MAIN_CAP)] for r in P]
        share = float(np.mean([x >= 0.8 for x in fr])) if fr else None
        f2 = dict(share_periods_fill_ge_80pct=share, pass_=bool(fr) and share >= 0.8,
                  other_capitals={str(c): float(np.mean([r[nm]['fill_by_capital'][str(c)] >= 0.8 for r in P])) for c in CAPS})
        dl = [e for r in P for e in r[nm]['delist_events_1m']]
        f3 = dict(n_events=len(dl), ref_ok_rate=(float(np.mean([e['ref_ok'] for e in dl])) if dl else None))
        f3['pass'] = True if not dl else f3['ref_ok_rate'] >= 0.95
        f3['note'] = '無事件、不適用' if not dl else ''
        G[nm] = dict(F1=f1, F2=f2, F3=f3)

    def run_ok(lo, hi):
        best = 0
        for r in P:
            a, b = max(r['formation'], lo), min(r['off_end'], hi)
            if a <= b:
                best = max(best, int(np.searchsorted(dates, b, side='right') - np.searchsorted(dates, a)))
        return best
    f4 = dict(train_longest_off_days=run_ok(*TRAIN), valid_longest_off_days=run_ok(*VALID))
    f4['pass'] = f4['train_longest_off_days'] >= 20 and f4['valid_longest_off_days'] >= 20
    out['gate'] = dict(per_cell=G, F4=f4,
                       all_pass=bool(f4['pass'] and all(G[nm]['F1']['pass'] and G[nm]['F2']['pass_'] and G[nm]['F3']['pass'] for nm in BANDS)))
    json.dump(out, open(os.path.join(HERE, 'FEASIBILITY.json'), 'w'), ensure_ascii=False, indent=1, default=str)
    print(json.dumps(dict(long_timing_check=lt, n_periods=len(P), gate=out['gate']), ensure_ascii=False, indent=1, default=str))
    for r in P:
        print(r['formation'], r['off_end'], r['off_days'], {nm: (r[nm]['n_eligible'], round(r[nm]['fill_by_capital'][str(MAIN_CAP)], 3), r[nm]['n_bonds_bought_1m']) for nm in BANDS})


if __name__ == '__main__':
    main()
