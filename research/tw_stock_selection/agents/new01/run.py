#!/usr/bin/env python3
"""NEW-01（CB-01 可轉債近平價債底組合）正式執行（只跑一次）與合成資料乾跑共用同一支程式。一律 python3 -I -B。
  python3 -I -B run.py --synthetic <輸出資料夾>   合成資料乾跑（不讀任何真實可轉債、0050、SURGE、利率檔）
  python3 -I -B run.py --real                      正式執行：先核對 PREREG.sha256、CODE.sha256；results.json 已存在就拒跑；輸出寫本資料夾
run_log.txt 一律追加（D5）。輸出：results.json、nav_main.csv.gz、trades_main.csv.gz、run_log.txt"""
import sys, json, time, hashlib, resource
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cblib as S  # noqa: E402

N_TRIALS = 4517            # PREREG 第九節：寫 PREREG 當下 trial_ledger.csv 末列（SWING-02）累計 4509 ＋ 本題 8（6 主格＋2 描述性）
MIN_TRAIN_TRADES = 60
MDD_TOL_PP = 5.0
TOP10_MAX = 0.50
DSR_MIN = 0.95
CAP_BIG = 3e7


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def wmask(idx, a, b):
    return (idx >= pd.Period(a, 'M').to_timestamp()) & (idx <= pd.Period(b, 'M').to_timestamp(how='end'))


def corr_windows(a, b):
    ra, rb = a.pct_change(), b.reindex(a.index).pct_change()
    out = {}
    for lab, (x0, x1) in (('train', S.TRAIN), ('valid', S.VALID), ('full', S.FULL)):
        m = wmask(ra.index, x0, x1)
        x = pd.concat([ra[m], rb[m]], axis=1).dropna()
        out[lab] = float(x.corr().iloc[0, 1]) if len(x) > 20 else None
    return out


def combo5050(a, b):
    ra, rb = a.pct_change(), b.reindex(a.index).pct_change()
    x = pd.concat([ra, rb], axis=1).dropna()
    c = (1 + 0.5 * x.iloc[:, 0] + 0.5 * x.iloc[:, 1]).cumprod() * 1e6
    return pd.concat([pd.Series([1e6], index=[x.index[0] - pd.Timedelta(days=1)]), c])


def ban_mask(D, lg, k, by):
    """D4：驗證段進場交易依 by（'pnl' 新台幣／'ret' 報酬率）取前 k 大贏家，於原持有期間全程禁買（訊號日 t 遮罩＝t+1 不買）。"""
    v = lg[lg['ent_date'] >= pd.Period(S.VALID[0], 'M').to_timestamp()].sort_values(by, ascending=False).head(k)
    T, M = D['C'].shape
    B = np.zeros((T, M), bool)
    for j, a, b in zip(v['j'], v['ent_t'], v['exit_t']):
        B[max(int(a) - 1, 0):int(b) + 1, int(j)] = True
    rec = v[['code', 'ent_date', 'exit_date', 'ret', 'pnl']].copy()
    rec['ent_date'] = rec['ent_date'].astype(str); rec['exit_date'] = rec['exit_date'].astype(str)
    return B, rec.to_dict('records')


def cell_report(nav, lg, st, inv, bench, n_trials):
    rep = dict(train=S.win(nav, *S.TRAIN, n_trials), valid=S.win(nav, *S.VALID, n_trials), full=S.win(nav, *S.FULL, n_trials),
               bears=S.bears(nav), yearly=S.yearly(nav),
               trades=dict(train=S.trade_stats(lg, *S.TRAIN), valid=S.trade_stats(lg, *S.VALID), full=S.trade_stats(lg, *S.FULL)))
    yrs = (len(nav) - 1) / S.ANN
    avgnav = float(nav.mean())
    costs = st['fee'] + st['tax'] + st['slip']
    rep['turnover_per_year'] = st['buy_val'] / avgnav / yrs
    rep['cost_pct_nav_per_year'] = costs / avgnav / yrs
    rep['cost_total'] = costs
    rep['interest_total'] = st['interest']
    pnl_gross = (float(lg['pnl'].sum()) if len(lg) else 0.0) + costs
    rep['cost_share_of_gross_trade_pnl'] = costs / pnl_gross if pnl_gross > 0 else float('nan')
    rep['avg_invested'] = {lab: float(inv[wmask(inv.index, a, b)].mean()) for lab, (a, b) in (('train', S.TRAIN), ('valid', S.VALID), ('full', S.FULL))}
    rep['engine'] = {k: (float(v) if isinstance(v, (float, np.floating)) else int(v)) for k, v in st.items()}
    yb = S.yearly(bench.loc[nav.index[0]:]); yy = rep['yearly']
    rep['yearly_vs_bench_pp'] = {y: (yy[y] - yb[y]) * 100 for y in yy if y in yb}
    return rep


def settle_stats(lg):
    x = lg[lg['why'] == 'settle']
    if not len(x):
        return dict(n=0)
    return dict(n=int(len(x)), exit_px_min=float(x['exit_px'].min()), exit_px_p10=float(x['exit_px'].quantile(0.1)),
                exit_px_median=float(x['exit_px'].median()), n_exit_px_lt95=int((x['exit_px'] < 95).sum()),
                n_exit_px_lt90=int((x['exit_px'] < 90).sum()), pnl_sum=float(x['pnl'].sum()),
                by_year=x.groupby(x['exit_date'].dt.year).size().astype(int).to_dict())


def main():
    mode = sys.argv[1]
    t0 = time.time()
    if mode == '--real':
        out = HERE
        assert (HERE / 'PREREG.sha256').exists() and (HERE / 'CODE.sha256').exists(), '缺 PREREG.sha256／CODE.sha256'
        want = (HERE / 'PREREG.sha256').read_text().split()[0]
        assert sha(HERE / 'PREREG.txt') == want, 'PREREG.txt 與 PREREG.sha256 不符'
        for line in (HERE / 'CODE.sha256').read_text().splitlines():
            h, f = line.split()[:2]
            assert sha(HERE / f) == h, f'{f} 與 CODE.sha256 不符'
        assert not (out / 'results.json').exists(), 'results.json 已存在：正式執行只能跑一次'
    elif mode == '--synthetic':
        out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
    else:
        raise SystemExit('用法：--synthetic <dir> | --real')
    logf = open(out / 'run_log.txt', 'a', encoding='utf-8')

    def log(*a):
        s = ' '.join(str(x) for x in a)
        print(s, flush=True); logf.write(s + '\n'); logf.flush()

    log('=' * 100)
    log(f'NEW-01 run.py {mode}  開始 {time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())} UTC')
    if mode == '--real':
        D = S.load_real(); surge = S.load_surge(D['IDX'])
    else:
        D = S.make_synth(); surge = S.synth_surge(D['IDX'])
    log(f'資料：{len(D["IDX"])} 個交易日 {D["IDX"][0].date()}～{D["IDX"][-1].date()}，生命段 {D["C"].shape[1]} 個；載入 {time.time() - t0:.1f}s')

    bench = S.bench_mix(D); cash = S.cash_nav(D); e50 = S.e50_nav(D); cbew = S.cb_ew_index(D)
    R = dict(meta=dict(mode=mode, n_trials=N_TRIALS, cells=S.CELLS, capital=S.CAPITAL, slots=S.SLOTS, end=str(S.END.date()),
                       train=S.TRAIN, valid=S.VALID, full=S.FULL, costs=dict(fee=S.FEE, minfee=S.MINFEE, tax_cb=S.TAX_CB, xslip_cb=S.XSLIP_CB)))
    R['bench'] = {}
    for lab, s in (('mix30_70', bench), ('cash', cash), ('e50', e50), ('cb_ew_index', cbew)):
        R['bench'][lab] = dict(train=S.win(s, *S.TRAIN, N_TRIALS), valid=S.win(s, *S.VALID, N_TRIALS), full=S.win(s, *S.FULL, N_TRIALS),
                               bears=S.bears(s), yearly=S.yearly(s))
    R['cells'] = {}; navs = {}; lgs = {}; invs = {}
    for name, (U_hi, TP) in S.CELLS.items():
        R['cells'][name] = {}
        for cost in ('strict', 'x2', 'zero'):
            nav, lg, st, inv = S.simulate_cb(D, U_hi, TP, cost=cost)
            rep = cell_report(nav, lg, st, inv, bench, N_TRIALS)
            R['cells'][name][cost] = rep
            navs[(name, cost)] = nav; lgs[(name, cost)] = lg; invs[(name, cost)] = inv
            if cost != 'zero':
                log(f'{name:11s} {cost:6s} 訓練 {rep["train"]["CAGR"]*100:6.2f}% Sh {rep["train"]["sharpe"]:5.2f} MDD {rep["train"]["maxDD"]*100:6.2f}% 交易 {rep["trades"]["train"].get("n", 0):4d} | '
                    f'驗證 {rep["valid"]["CAGR"]*100:6.2f}% Sh {rep["valid"]["sharpe"]:5.2f} MDD {rep["valid"]["maxDD"]*100:6.2f}% DSR {rep["valid"]["dsr"]:.3f} | '
                    f'全期 {rep["full"]["CAGR"]*100:6.2f}% 投入 {rep["avg_invested"]["full"]*100:5.1f}%')
        R['cells'][name]['settle_strict'] = settle_stats(lgs[(name, 'strict')])
        R['cells'][name]['corr'] = dict(e50=corr_windows(navs[(name, 'strict')], e50), surge=corr_windows(navs[(name, 'strict')], surge),
                                        bench=corr_windows(navs[(name, 'strict')], bench), cb_ew=corr_windows(navs[(name, 'strict')], cbew))
    b = R['bench']['mix30_70']
    log(f'基準 30/70  訓練 {b["train"]["CAGR"]*100:6.2f}% Sh {b["train"]["sharpe"]:5.2f} MDD {b["train"]["maxDD"]*100:6.2f}% | 驗證 {b["valid"]["CAGR"]*100:6.2f}% Sh {b["valid"]["sharpe"]:5.2f} MDD {b["valid"]["maxDD"]*100:6.2f}%')

    # ---- 選格（只看訓練段、嚴成本）
    elig = {n: R['cells'][n]['strict'] for n in S.CELLS if R['cells'][n]['strict']['trades']['train'].get('n', 0) >= MIN_TRAIN_TRADES}
    if not elig:
        R['selection'] = dict(selected=None, reason='沒有格訓練段交易數 ≥ 60'); R['verdict'] = '不通過'
        log('選格：沒有格符合 → 不通過')
        sel = None
    else:
        sel = sorted(elig, key=lambda n: (-elig[n]['train']['sharpe'], -elig[n]['train']['CAGR']))[0]
        R['selection'] = dict(selected=sel, eligible=list(elig), train_sharpe={n: elig[n]['train']['sharpe'] for n in elig})
        log(f'選格：{sel}（訓練 Sharpe {elig[sel]["train"]["sharpe"]:.3f}）')
    if sel is not None:
        s1 = R['cells'][sel]['strict']; s2 = R['cells'][sel]['x2']
        bv = b['valid']
        tv = s1['trades']['valid']
        K = dict(
            K1=dict(val=s1['valid']['CAGR'], bench=bv['CAGR'], ok=bool(s1['valid']['CAGR'] > bv['CAGR'])),
            K2=dict(val=s2['valid']['CAGR'], bench=bv['CAGR'], diff_pp=(s2['valid']['CAGR'] - bv['CAGR']) * 100, ok=bool(s2['valid']['CAGR'] - bv['CAGR'] > 0)),
            K3=dict(val=s1['valid']['maxDD'], bench=bv['maxDD'], ok=bool(s1['valid']['maxDD'] >= bv['maxDD'] - MDD_TOL_PP / 100)),
            K4=dict(val=s1['valid']['dsr'], n_trials=N_TRIALS, ok=bool(s1['valid']['dsr'] >= DSR_MIN)),
            K5=dict(total_pnl=tv.get('total_pnl'), top10_share=tv.get('top10_share'), top10_share_ret=tv.get('top10_share_ret'),
                    ok=bool(tv.get('n', 0) > 0 and tv['total_pnl'] > 0 and tv['top10_share'] <= TOP10_MAX)))
        R['K'] = K
        R['verdict'] = '通過' if all(v['ok'] for v in K.values()) else '不通過'
        for k, v in K.items():
            log(f'  {k}: {"過" if v["ok"] else "不過"}  {json.dumps({a: b2 for a, b2 in v.items() if a != "ok"}, ensure_ascii=False)}')
        log(f'判定：{R["verdict"]}')
        U_hi, TP = S.CELLS[sel]
        # ---- 描述性（計入試驗數）：D1 下櫃結清打 9 折、D2 閒置現金 0 利率
        desc = {}
        for lab, kw in (('D1_settle90', dict(settle_mult=0.9)), ('D2_cash0', dict(idle_rate=False))):
            nav, lg, st, inv = S.simulate_cb(D, U_hi, TP, cost='strict', **kw)
            desc[lab] = cell_report(nav, lg, st, inv, bench, N_TRIALS)
            desc[lab]['corr_surge'] = corr_windows(nav, surge)
            log(f'{lab:12s} 驗證 {desc[lab]["valid"]["CAGR"]*100:6.2f}% MDD {desc[lab]["valid"]["maxDD"]*100:6.2f}% 全期 {desc[lab]["full"]["CAGR"]*100:6.2f}%')
        R['descriptive'] = desc
        # ---- 容量：3,000 萬帳戶（同規則，不計試驗）
        nav, lg, st, inv = S.simulate_cb(D, U_hi, TP, capital=CAP_BIG, cost='strict')
        R['capacity_30m'] = cell_report(nav, lg, st, inv, bench * (CAP_BIG / S.CAPITAL), N_TRIALS)
        log(f'3000萬帳戶  驗證 {R["capacity_30m"]["valid"]["CAGR"]*100:6.2f}% 全期 {R["capacity_30m"]["full"]["CAGR"]*100:6.2f}% 部分成交 {st["n_buy_partial"]} 次')
        # ---- D4：禁買前 5／10 大贏家（新台幣與報酬率口徑）
        lg0 = lgs[(sel, 'strict')]
        d4 = {}
        for by in ('pnl', 'ret'):
            for k in (5, 10):
                B, rec = ban_mask(D, lg0, k, by)
                nav, lg, st, inv = S.simulate_cb(D, U_hi, TP, cost='strict', ban=B)
                d4[f'{by}_top{k}'] = dict(banned=rec, valid=S.win(nav, *S.VALID, N_TRIALS), full=S.win(nav, *S.FULL, N_TRIALS))
                log(f'D4 禁買 {by} 前 {k:2d}：驗證 {d4[f"{by}_top{k}"]["valid"]["CAGR"]*100:6.2f}% 全期 {d4[f"{by}_top{k}"]["full"]["CAGR"]*100:6.2f}%')
        R['D4'] = d4
        # ---- 與 SURGE 50/50（只描述）
        cmb = combo5050(navs[(sel, 'strict')], surge)
        R['combo_surge_5050'] = dict(valid=S.win(cmb, *S.VALID, 1), full=S.win(cmb, *S.FULL, 1),
                                     surge_valid=S.win(surge.dropna(), *S.VALID, 1), surge_full=S.win(surge.dropna(), *S.FULL, 1))
        R['corr_e50_surge'] = corr_windows(e50, surge)
        R['corr_bench_surge'] = corr_windows(bench, surge)
        # ---- 輸出
        nm = pd.DataFrame(dict(nav_strict=navs[(sel, 'strict')], nav_x2=navs[(sel, 'x2')], nav_zero=navs[(sel, 'zero')], invested=invs[(sel, 'strict')],
                               bench_30_70=bench, e50=e50, cash=cash, cb_ew_index=cbew))
        nm.index.name = 'date'
        nm.to_csv(out / 'nav_main.csv.gz', float_format='%.4f')
        tr = lg0.drop(columns=['j']).copy()
        for c in ('sig_date', 'ent_date', 'exit_date'):
            tr[c] = tr[c].dt.strftime('%Y-%m-%d')
        tr.to_csv(out / 'trades_main.csv.gz', index=False, float_format='%.6f')
    R['runtime_sec'] = time.time() - t0
    R['peak_rss_mb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    with open(out / 'results.json', 'w', encoding='utf-8') as f:
        json.dump(R, f, ensure_ascii=False, indent=1, default=lambda o: (o.item() if hasattr(o, 'item') else str(o)))
    log(f'結束 {time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())} UTC；{R["runtime_sec"]:.1f}s；峰值記憶體 {R["peak_rss_mb"]:.0f}MB')
    logf.close()


if __name__ == '__main__':
    main()
