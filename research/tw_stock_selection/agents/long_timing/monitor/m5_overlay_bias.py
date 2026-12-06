# MON-24：疊加法偏差評估
# (1) 引擎實際滑價：嚴成本無掛勾 run 的 stats（slip／成交值）→ 個股半檔平均，對照研究員固定 0.1%（合計 0.4%）
# (2) 「可在引擎裡做」的近似全引擎：account 掛勾在 off 日開盤 flag='all'＋block_buys＋idle='cash'（個股真的在引擎裡賣、整股／跌停順延／成本照引擎），
#     on 日 idle='e50'；引擎不能月中買股，所以回場要等下一個換股日（比疊加法慢），底倉 0050 簿記 B 仍在 → 再在外面把 off 期間 0050 部位的報酬拿掉（近似全帳戶現金，
#     0050 賣出成本以 0.19% 單邊補扣）。決策用 t−1 收盤的 TAIEX 狀態（＝疊加法「第 i 天收盤成交」的同一個狀態，但引擎在第 i 天開盤成交，早半天）。
import sys, numpy as np, pandas as pd, gc, json
AG = '/home/user/-/research/tw_stock_selection/agents/'
sys.path.insert(0, AG + 'long_tool'); import longtool as T
P, U = T.panel()
r0 = T.run(); st = r0.stats; tr = r0.trades
print('引擎 stats 鍵', sorted(k for k in st if isinstance(st[k], (int, float)))[:40])
val = st['buy_val'] + st['sell_val']
print(f"個股成交值 {val:,.0f}；slip 合計 {st['slip']:,.0f} → 平均單邊滑價 {st['slip']/val*100:.3f}%（含額外 0.3%）；半檔 {st['slip']/val*100-0.3:.3f}%")
print(f"fee/成交值 {st['fee']/val*100:.4f}%；tax/賣出值 {st['tax']/st['sell_val']*100:.4f}%")
BIDX = r0.daily.index
base = r0.daily.copy(); base.index = pd.DatetimeIndex(base.index)
# TAIEX S3 / S1 訊號（自寫，同 m3）
tw = pd.read_csv(AG + 'integrate_o6/data/taiex_twii.csv', parse_dates=['date']).set_index('date')['close']
bidx = pd.DatetimeIndex(base.index); b0 = bidx[bidx >= '2008-01-02'][0]
tw = tw.drop(tw.index[(tw.index >= b0) & ~tw.index.isin(bidx)])
c = tw.values; m200 = tw.rolling(200).mean().values; D = tw.index; n = len(c)
s3 = np.ones(n, bool); cur = None
for i in range(n):
    if np.isnan(m200[i]): continue
    if cur is None: cur = c[i] >= m200[i]
    elif cur and c[i] < 0.98 * m200[i]: cur = False
    elif not cur and c[i] > 1.02 * m200[i]: cur = True
    s3[i] = cur
ym = D.year * 100 + D.month; s1 = np.ones(n, bool); cur = True; done = set()
for i in range(n):
    if D[i].day >= 11 and ym[i] not in done:
        done.add(ym[i]); cur = c[i] >= m200[i]
    s1[i] = cur
IDX = pd.DatetimeIndex(P.IDX)
def state_prev(sig):   # 第 t 列開盤可用：最後一個嚴格早於 t 的 TAIEX 日狀態
    p = np.searchsorted(D.values, IDX.values, side='left') - 1
    return np.where(p >= 0, sig[np.maximum(p, 0)], True)
def window(nav, a, b):
    idx = nav.index; lo = pd.Period(a, 'M').to_timestamp(); hi = pd.Period(b, 'M').to_timestamp(how='end')
    w = np.flatnonzero((idx >= lo) & (idx <= hi)); i0 = max(w[0] - 1, 0); s = nav.values[i0:w[-1] + 1]
    g = (s[-1] / s[0]) ** (245 / (len(s) - 1)) - 1; m = (s / np.maximum.accumulate(s) - 1).min(); return g, m
rr = pd.read_csv(AG + 'long_timing/nav_main.csv.gz', parse_dates=['date']).set_index('date')
out = {}
for nm, sig in (('D_MA200B', s3), ('M_MA200', s1)):
    on = state_prev(sig)
    def mk():
        def h(cx):
            return {'idle': 'e50'} if on[cx.t] else {'flag': 'all', 'why': 'timing', 'block_buys': True, 'idle': 'cash'}
        return h
    r = T.run(account=mk()); d = r.daily.copy(); d.index = pd.DatetimeIndex(d.index); d = d.loc['2008-01-02':]
    nav = d.navC.values; e = d.e50C.values; Bk = d.B.values; sfr = np.nan_to_num(d.stockfrac.values)
    offd = ~on[np.searchsorted(IDX.values, d.index.values)]
    # 外部把 off 日 0050 部位報酬拿掉：w50 ≈ min(B/nav, 1−stockfrac)（前一日收盤）
    radj = np.r_[0, nav[1:] / nav[:-1] - 1]
    w50 = np.minimum(Bk / nav, 1 - sfr)
    adj = radj.copy()
    for i in range(1, len(nav)):
        if offd[i]:
            adj[i] = radj[i] - w50[i - 1] * (e[i] / e[i - 1] - 1)
    # 0050 出場／回場成本（off 段起點、終點各一次，0.19%／0.09% × w50）
    nsw = 0
    for i in range(1, len(nav)):
        if offd[i] and not offd[i - 1]: adj[i] -= w50[i - 1] * 0.001899; nsw += 1
        if (not offd[i]) and offd[i - 1]: adj[i] -= w50[i - 1] * 0.000899; nsw += 1
    eng_hold_b = pd.Series(nav, index=d.index)          # 引擎原樣（底倉 0050 不動，像 SAT＋延後回場）
    eng_cash = pd.Series(1e6 * np.cumprod(1 + adj), index=d.index)
    ov = rr[nm]; bs = rr['BASE']
    rows = {}
    for lab, s in (('overlay(研究員)', ov), ('engine_cash近似', eng_cash), ('engine_底倉不動', eng_hold_b), ('base', bs)):
        rows[lab] = {seg: tuple(round(x * 100, 2) for x in window(s, *ab)) for seg, ab in (('train', ('2008-01', '2018-12')), ('valid', ('2019-01', '2026-10')), ('full', ('2008-01', '2026-10')))}
        rows[lab]['2008'] = round(float((s.loc['2008'].values / np.maximum.accumulate(s.loc['2008'].values) - 1).min()) * 100, 2)
    out[nm] = rows
    print('==', nm, f"引擎 account 掛勾 flag 次數 {len(r.account_log)}，off 日比例 {offd.mean():.3f}，stats blk_lot {r.stats.get('blk_lot')} sell_defer_limdn {r.stats.get('sell_defer_limdn')}")
    for k, v in rows.items(): print('  ', k, v)
    del r; gc.collect()
json.dump(out, open('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon24/m5_out.json', 'w'), ensure_ascii=False, indent=1)
