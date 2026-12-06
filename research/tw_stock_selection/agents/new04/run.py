#!/usr/bin/env python3
"""NEW-04 執行：python3 -I -B run.py --synthetic dry（乾跑，合成資料，輸出到 dry/）｜python3 -I -B run.py --real（正式，只跑一次）。
正式執行先核對 PREREG.sha256、CODE.sha256；results.json 已存在就拒跑。run_log.txt 一律追加。"""
import sys, json, hashlib, time, resource, argparse
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import evlib as L  # noqa: E402

N_TRIALS = 4532        # PREREG 第九節：trial_ledger 末列 NEW-03 累計 4,525 ＋ 本題 7（6 主格＋閒置現金描述格）
CODE_FILES = ['evlib.py', 'run.py', 'dryrun_checks.py', 'evlib_src.py', 'assemble.py', 'uslib_orig_copy.py']


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class Log:
    def __init__(self, f):
        self.f = open(f, 'a')

    def __call__(self, *a):
        s = ' '.join(str(x) for x in a)
        print(s, flush=True); self.f.write(s + '\n'); self.f.flush()


def to_jsonable(o):
    if isinstance(o, dict):
        return {str(k): to_jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [to_jsonable(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, pd.Timestamp):
        return str(o.date())
    return o


def seg_corr(a, b, seg):
    s = pd.concat([a.pct_change(), b.pct_change()], axis=1).dropna()
    d0, w0, w1 = L._bounds(s.index, *seg)
    s = s.loc[w0:w1]
    return float(s.corr().iloc[0, 1]) if len(s) > 10 else None


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--synthetic'); g.add_argument('--real', action='store_true')
    a = ap.parse_args()
    out = HERE if a.real else HERE / a.synthetic
    out.mkdir(exist_ok=True)
    log = Log(out / 'run_log.txt')
    t0 = time.time()
    log('=' * 100)
    log(f'NEW-04 run.py 開始 {pd.Timestamp.now("UTC")}  模式＝{"正式（真實資料）" if a.real else "乾跑（合成資料）"}')
    if a.real:
        pr = (HERE / 'PREREG.sha256').read_text().split()[0]
        assert pr == sha(HERE / 'PREREG.txt'), 'PREREG.txt 與 PREREG.sha256 不符'
        cs = dict(l.split()[::-1] for l in (HERE / 'CODE.sha256').read_text().strip().splitlines())
        for f in CODE_FILES:
            assert cs[f] == sha(HERE / f), f'{f} 與 CODE.sha256 不符'
        assert not (HERE / 'results.json').exists(), 'results.json 已存在：正式執行只跑一次'
        log('PREREG／CODE sha256 核對通過', pr[:12])
        D = L.load_real(); surge = L.load_surge()
    else:
        D = L.make_synth(); surge = L.synth_surge(D['IDX'])
    IDX = D['IDX']
    log(f'載入完成 {time.time() - t0:.1f}s  面板 {len(IDX)} 日×{len(D["COLS"])} 檔  事件 {len(D["EV"])}（首次 {int(D["EV"]["first"].sum())}）')
    log('價格修正', json.dumps(to_jsonable(D['info']), ensure_ascii=False))
    rb = D['REBUILT']
    log(f'重建參考價 {len(rb)} 件：合格 {int(rb["ok"].sum())}、不合格 {int((~rb["ok"].astype(bool)).sum())}')
    U = L.universe(D)
    t_start = int(np.searchsorted(IDX.values, np.datetime64(L.T_START), side='left'))
    e50 = pd.Series(D['E50C'], index=IDX).iloc[t_start:]
    e50nav = e50 / e50.iloc[0] * L.CAPITAL
    surge = surge.reindex(IDX[t_start:]).ffill()
    R = dict(meta=dict(mode='real' if a.real else 'synthetic', n_trials=N_TRIALS, capital=L.CAPITAL, slots=L.SLOTS, train=L.TRAIN, valid=L.VALID,
                       time_utc=str(pd.Timestamp.now('UTC'))),
             data_check=dict(info=D['info'], n_events=len(D['EV']), n_first=int(D['EV']['first'].sum()), n_halts=len(D['HALTS']),
                             rebuilt=rb.drop(columns=[]).assign(date=rb['date'].astype(str)).to_dict('records')),
             e50=dict(train=L.win(e50nav, *L.TRAIN), valid=L.win(e50nav, *L.VALID), full=L.win(e50nav, *L.FULL), bears=L.bears(e50nav), yearly=L.yearly(e50nav)),
             cells={})
    navs, lgs, sigs = {}, {}, {}
    for name, (mode, H) in L.CELLS.items():
        sig, rank, det = L.sig_ev(D, U, D['EV'], mode)
        sigs[name] = (sig, rank, H)
        cnt = det.assign(seg=np.where(det['entry_date'] <= pd.Period(L.TRAIN[1], 'M').to_timestamp(how='end'), 'train', 'valid'))
        cnt = cnt[(cnt['entry_date'] >= pd.Timestamp('2008-01-02')) & (cnt['entry_date'] <= L.END)]
        ev_cnt = dict(in_universe=cnt[cnt['in_universe']].groupby('seg').size().to_dict(), listed_or_not=cnt.groupby('seg').size().to_dict())
        rep = {}
        for cost in ('strict', 'x2'):
            nav, lg, st = L.simulate(D, sig, rank, H, L.STOP_NONE, capital=L.CAPITAL, cost=cost)
            rep[cost] = L.cell_report(nav, lg, st, e50nav, N_TRIALS)
            if cost == 'strict':
                navs[name], lgs[name] = nav, lg
            else:
                navs[name + '_x2'] = nav
        rep['events'] = ev_cnt
        R['cells'][name] = rep
        s, v = rep['strict']['train'], rep['strict']['valid']
        log(f'{name:11s} 訓練 年化 {s["CAGR"]:+.2%} Sharpe {s["sharpe"]:.2f} MDD {s["maxDD"]:.1%} 交易 {rep["strict"]["trades"]["train"].get("n", 0)}'
            f' ｜驗證 年化 {v["CAGR"]:+.2%} Sharpe {v["sharpe"]:.2f} MDD {v["maxDD"]:.1%} 交易 {rep["strict"]["trades"]["valid"].get("n", 0)}'
            f' ｜成本×2 驗證 {rep["x2"]["valid"]["CAGR"]:+.2%}  股票部位 {rep["strict"]["engine"]["avg_stockfrac"]:.1%}')
    e = R['e50']
    log(f'0050 含息   訓練 年化 {e["train"]["CAGR"]:+.2%} Sharpe {e["train"]["sharpe"]:.2f} MDD {e["train"]["maxDD"]:.1%}'
        f' ｜驗證 年化 {e["valid"]["CAGR"]:+.2%} Sharpe {e["valid"]["sharpe"]:.2f} MDD {e["valid"]["maxDD"]:.1%}')

    # ---- 選格（只看訓練段、嚴成本）
    ok = {k: v['strict'] for k, v in R['cells'].items() if v['strict']['trades']['train'].get('n', 0) >= L.MIN_TRAIN_TRADES}
    sel = max(ok, key=lambda k: (ok[k]['train']['sharpe'], ok[k]['train']['CAGR'])) if ok else None
    R['selected'] = sel
    log('選中格（訓練 Sharpe 最高、訓練交易 ≥ 40）：', sel)
    if sel is None:
        R['verdict'] = dict(pass_=False, reason='沒有格符合訓練交易數門檻')
    else:
        cs, cx = R['cells'][sel]['strict'], R['cells'][sel]['x2']
        K = dict(K1=cs['valid']['CAGR'] > e['valid']['CAGR'],
                 K2=cx['valid']['CAGR'] - e['valid']['CAGR'] > 0,
                 K3=cs['valid']['maxDD'] >= e['valid']['maxDD'] - 0.05,
                 K4=(cs['valid']['dsr'] or 0) >= 0.95,
                 K5=(cs['trades']['valid'].get('total_pnl', -1) > 0) and (cs['trades']['valid'].get('top10_share', 9) <= 0.5))
        R['verdict'] = dict(K=K, pass_=all(K.values()),
                            numbers=dict(valid_cagr=cs['valid']['CAGR'], e50_valid_cagr=e['valid']['CAGR'], x2_valid_cagr=cx['valid']['CAGR'],
                                         valid_mdd=cs['valid']['maxDD'], e50_valid_mdd=e['valid']['maxDD'], valid_dsr=cs['valid']['dsr'],
                                         valid_pnl=cs['trades']['valid'].get('total_pnl'), top10_share=cs['trades']['valid'].get('top10_share')))
        log('判定', json.dumps(to_jsonable(R['verdict']), ensure_ascii=False))
        sig, rank, H = sigs[sel]
        lg = lgs[sel]
        # 描述：零成本、閒置現金（描述格，計入試驗數）、容量
        extra = {}
        for k, kw in dict(zero=dict(cost='zero'), cash_idle=dict(idle='cash'), cap_3e7=dict(capital=3e7), cap_1e8=dict(capital=1e8)).items():
            kw2 = dict(capital=L.CAPITAL); kw2.update(kw)
            nv, lgx, stx = L.simulate(D, sig, rank, H, L.STOP_NONE, **kw2)
            base = e50nav / e50nav.iloc[0] * kw2['capital']
            extra[k] = L.cell_report(nv, lgx, stx, base, N_TRIALS)
            if k == 'cash_idle':
                navs[sel + '_cash'] = nv
            log(f'  {k:10s} 訓練 {extra[k]["train"]["CAGR"]:+.2%} 驗證 {extra[k]["valid"]["CAGR"]:+.2%} 全期 {extra[k]["full"]["CAGR"]:+.2%} MDD全期 {extra[k]["full"]["maxDD"]:.1%}'
                f'  股票部位 {extra[k]["engine"]["avg_stockfrac"]:.1%}  未成交（容量）{extra[k]["engine"]["blk_cap"]}')
        R['selected_extra'] = extra
        # D4：禁買驗證段前 5／10 大贏家（新台幣損益、報酬率），原持有期間全程禁買
        vb = pd.Period(L.VALID[0], 'M').to_timestamp()
        lv = lg[lg['ent_date'] >= vb]
        d4 = {}
        for key in ('pnl', 'ret'):
            for k in (5, 10):
                top = lv.sort_values(key, ascending=False).head(k)
                ban = np.zeros_like(sig)
                for j, s0, x0 in zip(top['j'], top['sig_t'], top['exit_t']):
                    ban[int(s0):int(x0) + 1, int(j)] = True
                nv, lgx, stx = L.simulate(D, sig, rank, H, L.STOP_NONE, capital=L.CAPITAL, ban=ban)
                d4[f'ban_top{k}_{key}'] = dict(valid=L.win(nv, *L.VALID, N_TRIALS)['CAGR'], full=L.win(nv, *L.FULL, N_TRIALS)['CAGR'],
                                               banned=[f'{c}@{str(d.date())}' for c, d in zip(top['code'], top['ent_date'])])
                log(f'  D4 禁買前 {k} 大（{key}）驗證 {d4[f"ban_top{k}_{key}"]["valid"]:+.2%} 全期 {d4[f"ban_top{k}_{key}"]["full"]:+.2%}')
        R['D4'] = d4
        # 同日同池等權對照（描述）
        pe = L.pool_excess(D, U, lg)
        pe_out = {}
        for nm, seg in (('train', L.TRAIN), ('valid', L.VALID), ('full', L.FULL)):
            x = pe[(pe['ent_date'] >= pd.Period(seg[0], 'M').to_timestamp()) & (pe['ent_date'] <= pd.Period(seg[1], 'M').to_timestamp(how='end'))]
            if len(x):
                pe_out[nm] = dict(n=len(x), ev_mean=float(x['ev_ret'].mean()), pool_mean=float(x['pool_ret'].mean()), excess_mean=float(x['excess'].mean()),
                                  excess_median=float(x['excess'].median()), share_beat=float((x['excess'] > 0).mean()),
                                  t_cluster=L.clustered_t(x['excess'], x['ent_date']))
        R['pool_excess'] = pe_out
        log('  同日同池等權對照', json.dumps(to_jsonable(pe_out), ensure_ascii=False))
        # 交易明細附加：訊號日 60 日均成交值、是否跨停止買賣、恢復日參考價來源
        amt60 = L.roll_mean(D['AMT0'], 60)
        lg = lg.copy()
        lg['amt60_sig'] = [amt60[t, j] for t, j in zip(lg['sig_t'], lg['j'])]
        hal = D['HALTS']; rbk = {(c, d): (ok_, src) for c, d, ok_, src in zip(rb['code'], rb['date'], rb['ok'], rb['src'])}
        cross, srcs = [], []
        for c, ed, xd in zip(lg['code'], lg['ent_date'], lg['exit_date']):
            h = hal[(hal['code'] == c) & (hal['gap_start'] > ed) & (hal['gap_start'] <= xd)]
            if len(h):
                ge = h['gap_end'].iloc[0]
                cross.append(True)
                if ge >= L.REDUCE_OFFICIAL_FROM:
                    srcs.append('official')
                elif (c, ge) in rbk:
                    srcs.append('rebuilt_ok' if rbk[(c, ge)][0] else 'rebuilt_fail_panel_kept')
                else:
                    srcs.append('official_tail_or_other')
            else:
                cross.append(False); srcs.append('')
        lg['cross_halt'] = cross; lg['halt_ref_src'] = srcs
        lgs[sel] = lg
        sub = {}
        for nm, seg in (('train', L.TRAIN), ('valid', L.VALID), ('full', L.FULL)):
            sub[nm] = dict(liq30=L.trade_stats(lg[lg['amt60_sig'] >= 3e7], *seg), liq_lt30=L.trade_stats(lg[lg['amt60_sig'] < 3e7], *seg),
                           cross_halt=L.trade_stats(lg[lg['cross_halt']], *seg))
        R['subsets'] = sub
        R['halt_trades'] = dict(n_cross=int(lg['cross_halt'].sum()), src=lg.loc[lg['cross_halt'], 'halt_ref_src'].value_counts().to_dict())
        log('  跨停止買賣的交易', json.dumps(to_jsonable(R['halt_trades']), ensure_ascii=False))
        # 集中度：報酬率口徑前 10
        R['concentration'] = dict(valid=dict(top10_share_pnl=cs['trades']['valid'].get('top10_share'), top10_share_ret=cs['trades']['valid'].get('top10_share_ret')),
                                  full=dict(top10_share_pnl=cs['trades']['full'].get('top10_share'), top10_share_ret=cs['trades']['full'].get('top10_share_ret')))
    # ---- 相關（描述）
    corr = {}
    for nm, seg in (('train', L.TRAIN), ('valid', L.VALID), ('full', L.FULL)):
        c = {}
        for k in L.CELLS:
            c[k] = dict(vs_0050=seg_corr(navs[k], e50nav, seg), vs_surge=seg_corr(navs[k], surge, seg))
        c['0050_vs_surge'] = seg_corr(e50nav, surge, seg)
        if sel:
            ex1 = (navs[sel].pct_change() - e50nav.pct_change()); ex2 = (surge.pct_change() - e50nav.pct_change())
            s = pd.concat([ex1, ex2], axis=1).dropna(); d0, w0, w1 = L._bounds(s.index, *seg); s = s.loc[w0:w1]
            c['sel_excess_vs_surge_excess'] = float(s.corr().iloc[0, 1])
        corr[nm] = c
    R['corr'] = corr
    log('相關（全期）', json.dumps(to_jsonable(corr['full']), ensure_ascii=False))
    # ---- 寫檔
    nv = pd.DataFrame({k: v for k, v in navs.items()}); nv['e50'] = e50nav; nv['surge'] = surge
    nv.index.name = 'date'
    nv.to_csv(out / 'nav_main.csv.gz', float_format='%.2f')
    if sel:
        tl = lgs[sel].drop(columns=['j']).copy()
        tl.to_csv(out / 'trades_main.csv.gz', index=False, float_format='%.6f')
    R['runtime_s'] = time.time() - t0
    R['peak_rss_mb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    (out / 'results.json').write_text(json.dumps(to_jsonable(R), ensure_ascii=False, indent=1))
    log(f'完成 {R["runtime_s"]:.1f}s  峰值記憶體 {R["peak_rss_mb"]:.0f} MB  判定通過＝{R["verdict"]["pass_"]}')


if __name__ == '__main__':
    main()
