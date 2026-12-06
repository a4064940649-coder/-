#!/usr/bin/env python3
"""MIX-05 前推評估（PREREG 第六、七節）。只在中期 2027-12-31、主評估 2028-12-31（及延長日 2029-12-31、2030-12-31）各跑一次。
python3 -I -B -W ignore forward_eval.py --real --eval-date 2028-12-31 --data-end YYYY-MM-DD [--tracker forward/forward_tracker.csv]
python3 -I -B forward_eval.py --synthetic 輸出資料夾        （乾跑：合成資料，起點改 2023-12-29 只為測試）
規則、引擎、成本、判定全部凍結；只有資料載入層可因延伸面板結構改寫（須另存 sha 並揭露）。不連網、不下單。"""
import sys, json, time, hashlib, argparse
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mix05lib as M  # noqa: E402
L = M.L
MX = M.MX
ANN = 245
INTERIM = pd.Timestamp('2027-12-31')
MAIN_DATES = [pd.Timestamp('2028-12-31'), pd.Timestamp('2029-12-31'), pd.Timestamp('2030-12-31')]


def st(nav):
    r = nav.pct_change().dropna()
    n = len(r)
    cagr = float((nav.iloc[-1] / nav.iloc[0]) ** (ANN / n) - 1) if n else float('nan')
    sd = r.std()
    sh = float(r.mean() / sd * np.sqrt(ANN)) if sd > 0 else float('nan')
    return dict(cagr=cagr, mdd=float((nav / nav.cummax() - 1).min()), sharpe=sh, n=n)


def kchk(s, sb):
    return dict(K1=bool(s['sharpe'] > sb['sharpe']), K2=bool(s['mdd'] >= sb['mdd'] + 0.10), K3=bool(s['cagr'] >= sb['cagr'] - 0.05))


def boot_sharpe_diff(ra, rb, block=20, n=10000, seed=20261231):
    ra = np.asarray(ra); rb = np.asarray(rb); T = len(ra)
    if T < 2 * block:
        return None
    rng = np.random.default_rng(seed)
    nb = int(np.ceil(T / block)); out = np.empty(n)
    for i in range(n):
        st_ = rng.integers(0, T - block + 1, nb)
        ix = (st_[:, None] + np.arange(block)[None, :]).ravel()[:T]
        a, b = ra[ix], rb[ix]
        out[i] = a.mean() / a.std() * np.sqrt(ANN) - b.mean() / b.std() * np.sqrt(ANN)
    return [float(np.quantile(out, 0.05)), float(np.quantile(out, 0.95))]


def evaluate(D, eval_date, start=M.FWD_START, tracker=None, interim=None):
    IDX = D['IDX']
    eval_date = pd.Timestamp(eval_date)
    assert IDX[-1] >= eval_date or (IDX[-1].to_period('M') == eval_date.to_period('M')), f'資料只到 {IDX[-1].date()}，未涵蓋評估日 {eval_date.date()}'
    P = MX.prepare(D)
    SC = L.sel_scores(P)
    g = L.regime_daily(D['E50C'])
    me = M.complete_month_end_pos(IDX, 0)
    h = M.held_regime(g, me)
    t0 = int(np.searchsorted(IDX.values, np.datetime64(pd.Timestamp(start))))
    tE = int(np.searchsorted(IDX.values, np.datetime64(eval_date), side='right')) - 1
    sl = lambda nav: nav.loc[IDX[t0]:IDX[tE]]
    e50 = pd.Series(D['E50C'], index=IDX)
    nb = sl(e50 / e50.iloc[t0])
    sb = st(nb)
    res = {}
    runs = {}
    for c, W in (('M3', M.CELLS['M3']), ('M4', M.CELLS['M4']), ('C_SEL', M.C_SEL)):
        for ck in (1.0, 2.0):
            runs[(c, ck)] = M.simulate_from(D, P, SC, W, h, start=IDX[t0], cost_k=ck)
    dec_in = [t for t in me if t0 <= t < tE]
    nonbull = int(sum(1 for t in dec_in if g[t] != M.BULL))
    for c in ('M3', 'M4', 'C_SEL'):
        n1 = sl(runs[(c, 1.0)]['nav']); n2 = sl(runs[(c, 2.0)]['nav'])
        s1, s2 = st(n1), st(n2)
        sw = runs[(c, 1.0)]['swlog']
        nsw = int(((sw['t'] > t0) & (sw['t'] <= tE)).sum()) if len(sw) else 0
        E = dict(E1=bool(s1['n'] >= 400), E2=bool(nsw >= 3 and nonbull >= 1), E3=bool(sb['mdd'] <= -0.15))
        k1, k2 = kchk(s1, sb), kchk(s2, sb)
        K = dict(K1=k1['K1'], K2=k1['K2'], K3=k1['K3'], K4=all(k2.values()))
        if c == 'C_SEL':
            verdict = '對照（不判定）'
        elif interim:
            verdict = '中期檢視：只描述，不判定'
        elif not all(E.values()):
            verdict = '無法評估'
        else:
            verdict = '通過' if all(K.values()) else '不通過'
        ra = n1.pct_change().dropna(); rb_ = nb.pct_change().dropna().reindex(ra.index)
        res[c] = dict(strict=s1, x2=s2, n_switch=nsw, evaluable=E, K=K, K_x2=k2, verdict=verdict,
                      sharpe_diff_ci90=boot_sharpe_diff(ra.to_numpy(), rb_.to_numpy()))
    for c in ('M3', 'M4'):
        res[c]['vs_C_SEL'] = dict(d_sharpe=res[c]['strict']['sharpe'] - res['C_SEL']['strict']['sharpe'],
                                  d_cagr_pp=(res[c]['strict']['cagr'] - res['C_SEL']['strict']['cagr']) * 100,
                                  d_mdd_pp=(res[c]['strict']['mdd'] - res['C_SEL']['strict']['mdd']) * 100)
    # 稽核：引擎月底環境 vs forward_tracker decision 列
    audit = []
    if tracker and Path(tracker).exists():
        tk = pd.read_csv(tracker, dtype=str)
        tk = tk[(tk['row_type'] == 'decision') & (tk['counted'] == 'True')]
        for _, r in tk.iterrows():
            d = pd.Timestamp(r['decision_date'])
            if d in IDX:
                t = IDX.get_loc(d)
                audit.append(dict(date=r['decision_date'], tracker=r['regime'], engine=MX.REG_NAMES[int(g[t])],
                                  engine_is_month_end=bool(t in set(me.tolist())), same=r['regime'] == MX.REG_NAMES[int(g[t])]))
            else:
                audit.append(dict(date=r['decision_date'], tracker=r['regime'], engine=None, same=False, note='日期不在面板日曆'))
    # 選股名單（季訊號日 ≥ 起點；凍結分數排序前 10；實際成交另受漲停／無開盤影響，見引擎）
    picks = {}
    for k, s in enumerate(P['S']):
        if s >= t0 and s <= tE and IDX[s].month in (3, 6, 9, 12):
            sc = SC[k]; ok = np.isfinite(sc)
            order = np.where(ok)[0][np.argsort(-sc[ok], kind='stable')][:10]
            picks[str(IDX[s].date())] = [dict(rank=i + 1, code=str(D['COLS'][j]), score=float(sc[j])) for i, j in enumerate(order)]
    overall = None
    if not interim:
        v = [res[c]['verdict'] for c in ('M3', 'M4')]
        overall = '成立' if v.count('通過') == 2 else ('部分成立' if '通過' in v else ('無法評估' if '無法評估' in v and '不通過' not in v else '不成立'))
        if '無法評估' in v and '不通過' in v:
            overall = '不成立／無法評估（逐格見 verdict）'
    return dict(window=dict(start=str(IDX[t0].date()), end=str(IDX[tE].date()), n_days=int(tE - t0)), e50=sb, cells=res, n_monthend_decisions=len(dec_in),
                n_nonbull_decisions=nonbull, tracker_audit=audit, picks=picks, overall=overall, interim=bool(interim))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--real', action='store_true')
    ap.add_argument('--synthetic', default=None)
    ap.add_argument('--eval-date', default=None)
    ap.add_argument('--data-end', default=None)
    ap.add_argument('--tracker', default=str(HERE / 'forward' / 'forward_tracker.csv'))
    a = ap.parse_args()
    if a.synthetic:
        out = Path(a.synthetic); out.mkdir(parents=True, exist_ok=True)
        D = L.make_synth()
        R = evaluate(D, '2026-10-22', start='2023-12-29', tracker=None, interim=False)
        R['note'] = '合成資料乾跑，數字與真實市場無關'
        fn = out / 'forward_eval_synthetic.json'
    else:
        assert a.real and a.eval_date and a.data_end
        ed = pd.Timestamp(a.eval_date)
        assert ed == INTERIM or ed in MAIN_DATES, '評估日只能是 2027-12-31、2028-12-31、2029-12-31、2030-12-31'
        fn = HERE / 'forward' / f'forward_eval_{ed.date()}.json'
        assert not fn.exists(), f'{fn} 已存在，拒跑（每個評估日只跑一次）'
        L.SL.END = MX.END = pd.Timestamp(a.data_end)
        D = L.load_real()
        R = evaluate(D, ed, tracker=a.tracker, interim=(ed == INTERIM))
        R['code_sha256'] = {f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in ('forward_eval.py', 'mix05lib.py', 'mix04lib_copy.py', 'mix02_mixlib_copy.py')}
    R['run_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    fn.parent.mkdir(parents=True, exist_ok=True)
    json.dump(R, open(fn, 'w'), ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o))
    for c in ('M3', 'M4', 'C_SEL'):
        x = R['cells'][c]
        print(f"{c}：{x['strict']['cagr']*100:.2f}%／{x['strict']['mdd']*100:.1f}%／{x['strict']['sharpe']:.3f}；切換 {x['n_switch']}；可評估 {x['evaluable']}；K {x['K']} → {x['verdict']}")
    print(f"0050：{R['e50']['cagr']*100:.2f}%／{R['e50']['mdd']*100:.1f}%／{R['e50']['sharpe']:.3f}；整體 {R['overall']} → {fn}")


if __name__ == '__main__':
    main()
