#!/usr/bin/env python3
"""NEW-07 乾跑不變式檢查（只用 giftlib.make_synth 合成資料；不讀任何真實價格、0050、SURGE、真實申報）。
python3 -I -B dryrun_checks.py → dry/dryrun_checks_log.txt（追加）。全部通過才可正式執行（PREREG 第十二節）。"""
import sys, hashlib
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import giftlib as GL  # noqa: E402
E = GL.E
RES = []


def ck(name, cond, info=''):
    RES.append((name, bool(cond), info))
    print(('PASS ' if cond else 'FAIL ') + name + (f'  [{info}]' if info else ''))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    ck('evlib_orig_copy.py 與 new04/evlib.py sha256 相同', sha(HERE / 'evlib_orig_copy.py') == sha(HERE.parent / 'new04/evlib.py'))
    D = GL.make_synth()
    IDX, ci = D['IDX'], D['ci']
    P = D['SYN_P']; G = D['GIFT']
    # ---- 解析
    pg = P[(P.market == 'sii') & (P.method == 'gift') & P.stock_id.str.fullmatch(r'\d{4}')].copy()
    pg['declare_date'] = pd.to_datetime(pg.declare_date)
    exp = pg.groupby(['stock_id', 'declare_date']).apply(lambda x: (x.plan_own + x.plan_trust).sum())
    got = G.set_index(['stock_id', 'declare_date'])['q']
    ck('事件＝純 gift、上市、4 碼；股數＝plan_own＋plan_trust 同日合計', len(exp) == len(got) and np.allclose(exp.sort_index().to_numpy(), got.sort_index().to_numpy()),
       f'{len(got)} 事件，雜訊列 {len(P) - len(pg)} 列全排除')
    sh = D['SYN']['shares']
    okp = all((not np.isfinite(r.pct)) or (pd.Timestamp(r.sh_date) < r.declare_date) for r in G.itertuples())
    ck('pct 只用嚴格早於申報日的股本快照', okp)
    # 手算 3 筆 pct
    bad = 0
    for r in G.dropna(subset=['pct']).sample(20, random_state=1).itertuples():
        s = sh[(sh.code == r.stock_id) & (sh.date < r.declare_date)].sort_values('date')
        if not np.isclose(r.q / s.issued_shares.iloc[-1] * 100, r.pct):
            bad += 1
    ck('pct 手算 20 筆相符', bad == 0)
    bad = 0
    for r in G.sample(30, random_state=2).itertuples():
        w = pg[(pg.stock_id == r.stock_id) & (pg.declare_date >= r.declare_date - pd.Timedelta(days=30)) & (pg.declare_date <= r.declare_date)]
        if w.holder_key.nunique() != r.n30:
            bad += 1
    ck('n30 只用 [d−30, d] 且手算 30 筆相符', bad == 0)
    # ---- 訊號
    U = GL.universe(D)
    amt60 = E.roll_mean(D['AMT0'], 60)
    s_all, r_all, d_all = GL.sig_gift(D, U, G, 'ALL')
    s_big, r_big, d_big = GL.sig_gift(D, U, G, 'BIG')
    s_mul, r_mul, d_mul = GL.sig_gift(D, U, G, 'MULTI')
    ck('訊號只在股池', not (s_all & ~U).any() and not (s_big & ~U).any() and not (s_mul & ~U).any())
    ck('股池門檻 60 日均成交值 ≥ 3,000 萬', np.all(amt60[U] >= 3e7))
    K = d_all[d_all.kept]
    ck('進場日嚴格晚於申報日', all(IDX[e] > d for e, d in zip(K.e, K.declare_date)), f'{len(K)} 保留事件')
    ck('進場日是申報日後第一個交易日', all((IDX[e - 1] <= d) for e, d in zip(K.e, K.declare_date)))
    ck('BIG、MULTI 條件為 ALL 的子集合（去重前）', set(d_big[d_big.cond & d_big.in_universe].index) <= set(d_all[d_all.cond & d_all.in_universe].index)
       and set(d_mul[d_mul.cond & d_mul.in_universe].index) <= set(d_all[d_all.in_universe].index))
    okd = True
    for dd in (d_all, d_big, d_mul):
        k = dd[dd.kept].sort_values(['stock_id', 'declare_date'])
        gaps = k.groupby('stock_id').declare_date.diff().dt.days.dropna()
        okd &= bool((gaps > 365).all())
    ck('去重後同公司保留事件間距 > 365 日', okd)
    ck('BIG 保留事件 pct ≥ 0.05', bool((d_big[d_big.kept].pct >= 0.05).all()))
    ck('MULTI 保留事件 n30 ≥ 2', bool((d_mul[d_mul.kept].n30 >= 2).all()))
    ck('訊號數＝保留事件數', int(s_all.sum()) == int(d_all.kept.sum()))
    # ---- 引擎
    t0 = int(np.searchsorted(IDX.values, np.datetime64(E.T_START), side='left'))
    for H in (60, 120, 250):
        nav, lg, st = E.simulate(D, s_all, r_all, H, GL.STOP_NONE, capital=GL.CAPITAL, slots=GL.SLOTS)
        npos = np.zeros(len(IDX), int)
        for e, x in zip(lg.ent_t, lg.exit_t):
            npos[e:x] += 1
        ck(f'H{H} 持股檔數 ≤ 20', npos.max() <= 20, f'最大 {npos.max()}，交易 {len(lg)}')
        navO = nav.shift(1)  # 近似：進場金額 ≤ 前一日收盤淨值 ÷ 20 ×(1＋隔夜容差)
        okb = all(c <= navO.loc[IDX[e]] / 20 * 1.12 + 1e-6 for c, e in zip(lg.cost, lg.ent_t) if np.isfinite(navO.loc[IDX[e]]))
        ck(f'H{H} 每筆進場金額 ≤ 淨值 ÷ 20（含隔夜容差 12%）', okb)
        tm = lg[lg.why == 'time']
        hd = (tm.exit_t - tm.ent_t)
        ck(f'H{H} 時間出場持有 ≥ H 日、未延後者＝H', bool((hd >= H).all()) and (hd == H).mean() > 0.9, f'＝H 比例 {(hd == H).mean():.2f}')
        ck(f'H{H} 進場都在訊號日次日', all(s_all[s, j] for s, j in zip(lg.sig_t, lg.j)) and bool((lg.ent_t == lg.sig_t + 1).all()))
    nav_s, _, _ = E.simulate(D, s_all, r_all, 120, GL.STOP_NONE, capital=GL.CAPITAL, slots=GL.SLOTS, cost='strict')
    nav_x, _, _ = E.simulate(D, s_all, r_all, 120, GL.STOP_NONE, capital=GL.CAPITAL, slots=GL.SLOTS, cost='x2')
    nav_z, _, _ = E.simulate(D, s_all, r_all, 120, GL.STOP_NONE, capital=GL.CAPITAL, slots=GL.SLOTS, cost='zero')
    ck('成本×2 ≤ 嚴成本 ≤ 零成本（期末淨值）', nav_x.iloc[-1] <= nav_s.iloc[-1] <= nav_z.iloc[-1],
       f'{nav_x.iloc[-1]:.0f} / {nav_s.iloc[-1]:.0f} / {nav_z.iloc[-1]:.0f}（合成）')
    z = np.zeros_like(s_all)
    nv0, lg0, _ = E.simulate(D, z, r_all, 120, GL.STOP_NONE, capital=GL.CAPITAL, slots=GL.SLOTS, idle='cash')
    ck('無訊號、閒置現金：淨值恆等於本金', np.allclose(nv0.to_numpy(), GL.CAPITAL) and len(lg0) == 0)
    nav, lg, st = E.simulate(D, s_all, r_all, 120, GL.STOP_NONE, capital=GL.CAPITAL, slots=GL.SLOTS)
    top = lg.sort_values('pnl', ascending=False).head(5)
    ban = np.zeros_like(s_all)
    for j, s0, x0 in zip(top.j, top.sig_t, top.exit_t):
        ban[int(s0):int(x0) + 1, int(j)] = True
    nvb, lgb, _ = E.simulate(D, s_all, r_all, 120, GL.STOP_NONE, capital=GL.CAPITAL, slots=GL.SLOTS, ban=ban)
    ck('D4 禁買遮罩生效（禁買期間沒有進場）', not any(ban[s, j] for s, j in zip(lgb.sig_t, lgb.j)), f'原 {len(lg)} 筆、禁買後 {len(lgb)} 筆')
    pe = E.pool_excess(D, U, lg)
    t = E.clustered_t(pe.excess, pe.ent_date)
    ck('同池對照與叢集 t 可算', len(pe) > 0 and np.isfinite(t), f'n={len(pe)} t={t:.2f}（合成）')
    n_ok = sum(1 for r in RES if r[1])
    print(f'合計 {n_ok}／{len(RES)} 通過')
    out = HERE / 'dry'; out.mkdir(exist_ok=True)
    with open(out / 'dryrun_checks_log.txt', 'a') as f:
        f.write(f'==== {pd.Timestamp.now("UTC")}  {n_ok}／{len(RES)} 通過\n')
        for n, c, i in RES:
            f.write(('PASS ' if c else 'FAIL ') + n + (f'  [{i}]' if i else '') + '\n')


if __name__ == '__main__':
    main()
