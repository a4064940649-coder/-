#!/usr/bin/env python3
"""NEW-07 執行：python3 -I -B run.py --synthetic dry（乾跑，合成資料，輸出到 dry/）｜python3 -I -B run.py --real（正式，只跑一次）。
正式執行先核對 PREREG.sha256、CODE.sha256；results.json 已存在就拒跑。run_log.txt 一律追加。結構改寫自 agents/new04/run.py。"""
import sys, json, hashlib, time, resource, argparse
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import giftlib as GL  # noqa: E402
E = GL.E

N_TRIALS = 4563        # PREREG 第九節：trial_ledger 末列 NEW-06-POST 累計 4,556 ＋ 本題 7（6 主格＋閒置現金描述格）
CODE_FILES = ['giftlib.py', 'run.py', 'dryrun_checks.py', 'evlib_orig_copy.py']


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
    d0, w0, w1 = E._bounds(s.index, *seg)
    s = s.loc[w0:w1]
    return float(s.corr().iloc[0, 1]) if len(s) > 10 else None


def seg_mask(dates, seg):
    a = pd.Period(seg[0], 'M').to_timestamp(); b = pd.Period(seg[1], 'M').to_timestamp(how='end')
    return (dates >= a) & (dates <= b)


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
    log(f'NEW-07 run.py 開始 {pd.Timestamp.now("UTC")}  模式＝{"正式（真實資料）" if a.real else "乾跑（合成資料）"}')
    if a.real:
        pr = (HERE / 'PREREG.sha256').read_text().split()[0]
        assert pr == sha(HERE / 'PREREG.txt'), 'PREREG.txt 與 PREREG.sha256 不符'
        cs = dict(l.split()[::-1] for l in (HERE / 'CODE.sha256').read_text().strip().splitlines())
        for f in CODE_FILES:
            assert cs[f] == sha(HERE / f), f'{f} 與 CODE.sha256 不符'
        assert sha(HERE / 'evlib_orig_copy.py') == sha(HERE.parent / 'new04/evlib.py'), 'evlib_orig_copy.py 與 new04/evlib.py 不同'
        assert not (HERE / 'results.json').exists(), 'results.json 已存在：正式執行只跑一次'
        log('PREREG／CODE sha256 核對通過', pr[:12])
        D = GL.load_real(); surge = E.load_surge()
    else:
        D = GL.make_synth(); surge = E.synth_surge(D['IDX'])
    IDX = D['IDX']; G = D['GIFT']
    log(f'載入完成 {time.time() - t0:.1f}s  面板 {len(IDX)} 日（{IDX[0].date()}～{IDX[-1].date()}）×{len(D["COLS"])} 檔  贈與事件（公司×申報日）{len(G)}'
        f'（pct 缺值 {int(G["pct"].isna().sum())}）')
    log('價格修正', json.dumps(to_jsonable(D['info']), ensure_ascii=False))
    U = GL.universe(D)
    t_start = int(np.searchsorted(IDX.values, np.datetime64(E.T_START), side='left'))
    e50 = pd.Series(D['E50C'], index=IDX).iloc[t_start:]
    e50nav = e50 / e50.iloc[0] * GL.CAPITAL
    surge = surge.reindex(IDX[t_start:]).ffill()
    R = dict(meta=dict(mode='real' if a.real else 'synthetic', n_trials=N_TRIALS, capital=GL.CAPITAL, slots=GL.SLOTS, liq_min=GL.LIQ_MIN,
                       train=E.TRAIN, valid=E.VALID, time_utc=str(pd.Timestamp.now('UTC'))),
             data_check=dict(info=D['info'], n_gift_events=len(G), n_pct_missing=int(G['pct'].isna().sum()),
                             calendar=dict(first=str(IDX[0].date()), last=str(IDX[-1].date()), n=len(IDX))),
             e50=dict(train=E.win(e50nav, *E.TRAIN, N_TRIALS), valid=E.win(e50nav, *E.VALID, N_TRIALS), full=E.win(e50nav, *E.FULL, N_TRIALS),
                      bears=E.bears(e50nav), yearly=E.yearly(e50nav)),
             cells={})
    navs, lgs, sigs, dets = {}, {}, {}, {}
    for name, (cond, H) in GL.CELLS.items():
        sig, rank, det = GL.sig_gift(D, U, G, cond)
        sigs[name] = (sig, rank, H); dets[name] = det
        ed = det['entry_date']
        inwin = (ed >= pd.Timestamp('2008-01-02')) & (ed <= E.END)
        ev_cnt = {}
        for sn, seg in (('train', E.TRAIN), ('valid', E.VALID)):
            m = inwin & seg_mask(ed, seg)
            ev_cnt[sn] = dict(cond=int((m & det['cond']).sum()), cond_in_universe=int((m & det['cond'] & det['in_universe']).sum()),
                              kept=int((m & det['kept']).sum()), kept_stocks=int(det[m & det['kept']]['stock_id'].nunique()))
        rep = {}
        for cost in ('strict', 'x2'):
            nav, lg, st = E.simulate(D, sig, rank, H, GL.STOP_NONE, capital=GL.CAPITAL, cost=cost, slots=GL.SLOTS)
            rep[cost] = E.cell_report(nav, lg, st, e50nav, N_TRIALS)
            if cost == 'strict':
                navs[name], lgs[name] = nav, lg
            else:
                navs[name + '_x2'] = nav
        rep['events'] = ev_cnt
        R['cells'][name] = rep
        s, v = rep['strict']['train'], rep['strict']['valid']
        log(f'{name:11s} 事件(保留) 訓練 {ev_cnt["train"]["kept"]} 驗證 {ev_cnt["valid"]["kept"]} ｜訓練 年化 {s["CAGR"]:+.2%} Sharpe {s["sharpe"]:.2f} MDD {s["maxDD"]:.1%}'
            f' 交易 {rep["strict"]["trades"]["train"].get("n", 0)} ｜驗證 年化 {v["CAGR"]:+.2%} Sharpe {v["sharpe"]:.2f} MDD {v["maxDD"]:.1%}'
            f' 交易 {rep["strict"]["trades"]["valid"].get("n", 0)} ｜成本×2 驗證 {rep["x2"]["valid"]["CAGR"]:+.2%}'
            f'  股票部位 {rep["strict"]["engine"]["avg_stockfrac"]:.1%} 平均檔數 {rep["strict"]["engine"]["avg_npos"]:.1f}'
            f' 年周轉 {rep["strict"]["turnover_per_year"]:.2f} 成本/年 {rep["strict"]["cost_pct_nav_per_year"]:.2%}')
    e = R['e50']
    log(f'0050 含息   訓練 年化 {e["train"]["CAGR"]:+.2%} Sharpe {e["train"]["sharpe"]:.2f} MDD {e["train"]["maxDD"]:.1%}'
        f' ｜驗證 年化 {e["valid"]["CAGR"]:+.2%} Sharpe {e["valid"]["sharpe"]:.2f} MDD {e["valid"]["maxDD"]:.1%}')

    # ---- 選格（只看訓練段、嚴成本）
    ok = {k: v['strict'] for k, v in R['cells'].items() if v['strict']['trades']['train'].get('n', 0) >= GL.MIN_TRAIN_TRADES}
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
            kw2 = dict(capital=GL.CAPITAL); kw2.update(kw)
            nv, lgx, stx = E.simulate(D, sig, rank, H, GL.STOP_NONE, slots=GL.SLOTS, **kw2)
            base = e50nav / e50nav.iloc[0] * kw2['capital']
            extra[k] = E.cell_report(nv, lgx, stx, base, N_TRIALS)
            if k == 'cash_idle':
                navs[sel + '_cash'] = nv
            log(f'  {k:10s} 訓練 {extra[k]["train"]["CAGR"]:+.2%} 驗證 {extra[k]["valid"]["CAGR"]:+.2%} 全期 {extra[k]["full"]["CAGR"]:+.2%} MDD全期 {extra[k]["full"]["maxDD"]:.1%}'
                f'  股票部位 {extra[k]["engine"]["avg_stockfrac"]:.1%}  成交值上限少買 {extra[k]["engine"]["blk_cap"]}  分批賣 {extra[k]["engine"]["sell_partial_cap"]}')
        R['selected_extra'] = extra
        # D4：禁買驗證段前 5／10 大贏家（新台幣損益、報酬率），原持有期間全程禁買、名單遞補
        vb = pd.Period(E.VALID[0], 'M').to_timestamp()
        lv = lg[lg['ent_date'] >= vb]
        d4 = {}
        for key in ('pnl', 'ret'):
            for k in (5, 10):
                top = lv.sort_values(key, ascending=False).head(k)
                ban = np.zeros_like(sig)
                for j, s0, x0 in zip(top['j'], top['sig_t'], top['exit_t']):
                    ban[int(s0):int(x0) + 1, int(j)] = True
                nv, lgx, stx = E.simulate(D, sig, rank, H, GL.STOP_NONE, capital=GL.CAPITAL, slots=GL.SLOTS, ban=ban)
                hit = sum(bool(ban[int(s0), int(j)]) for j, s0 in zip(lgx['j'], lgx['sig_t']))
                d4[f'ban_top{k}_{key}'] = dict(valid=E.win(nv, *E.VALID, N_TRIALS)['CAGR'], full=E.win(nv, *E.FULL, N_TRIALS)['CAGR'],
                                               valid_sharpe=E.win(nv, *E.VALID, N_TRIALS)['sharpe'], n_entries_in_ban=int(hit),
                                               banned=[f'{c}@{str(d.date())}' for c, d in zip(top['code'], top['ent_date'])])
                log(f'  D4 禁買前 {k} 大（{key}）驗證 {d4[f"ban_top{k}_{key}"]["valid"]:+.2%} 全期 {d4[f"ban_top{k}_{key}"]["full"]:+.2%}（禁買期內進場 {hit}）')
        d4['note'] = '0050 基準沒有交易，D4 不適用'
        R['D4'] = d4
        # 同日同池等權對照（描述）
        pe = E.pool_excess(D, U, lg)
        pe_out = {}
        for nm, seg in (('train', E.TRAIN), ('valid', E.VALID), ('full', E.FULL)):
            x = pe[seg_mask(pe['ent_date'], seg)]
            if len(x):
                pe_out[nm] = dict(n=len(x), ev_mean=float(x['ev_ret'].mean()), pool_mean=float(x['pool_ret'].mean()), excess_mean=float(x['excess'].mean()),
                                  excess_median=float(x['excess'].median()), share_beat=float((x['excess'] > 0).mean()),
                                  t_cluster=E.clustered_t(x['excess'], x['ent_date']))
        R['pool_excess'] = pe_out
        log('  同日同池等權對照', json.dumps(to_jsonable(pe_out), ensure_ascii=False))
        # 交易明細附加：事件屬性
        det = dets[sel]
        K_ = det[det['kept']].set_index(['t', 'j'])
        lg = lg.copy()
        att = [K_.loc[(t, j)] if (t, j) in K_.index else None for t, j in zip(lg['sig_t'], lg['j'])]
        lg['declare_date'] = [x['declare_date'] if x is not None else pd.NaT for x in att]
        lg['pct'] = [x['pct'] if x is not None else np.nan for x in att]
        lg['n30'] = [x['n30'] if x is not None else np.nan for x in att]
        lgs[sel] = lg
        dec = pd.to_datetime(lg['declare_date']).dt.month == 12
        sub = {}
        for nm, seg in (('train', E.TRAIN), ('valid', E.VALID), ('full', E.FULL)):
            sub[nm] = dict(dec=E.trade_stats(lg[dec], *seg), not_dec=E.trade_stats(lg[~dec], *seg),
                           big=E.trade_stats(lg[lg['pct'] >= GL.BIG_PCT], *seg), not_big=E.trade_stats(lg[~(lg['pct'] >= GL.BIG_PCT)], *seg))
        R['subsets'] = sub
        tv = lg[lg['ent_date'] >= vb].sort_values('pnl', ascending=False).head(10)
        R['valid_top10_trades'] = tv[['code', 'ent_date', 'exit_date', 'pnl', 'ret', 'why', 'pct']].assign(
            ent_date=tv['ent_date'].astype(str), exit_date=tv['exit_date'].astype(str)).to_dict('records')
        R['concentration'] = dict(valid=dict(top10_share_pnl=cs['trades']['valid'].get('top10_share'), top10_share_ret=cs['trades']['valid'].get('top10_share_ret')),
                                  full=dict(top10_share_pnl=cs['trades']['full'].get('top10_share'), top10_share_ret=cs['trades']['full'].get('top10_share_ret')))
        cc = lg[lg['ent_date'] >= vb].groupby('code')['pnl'].sum().sort_values(ascending=False)
        R['valid_by_company'] = dict(n_companies=int(len(cc)), top1=str(cc.index[0]) if len(cc) else None,
                                     top1_share=float(cc.iloc[0] / cc.sum()) if len(cc) and cc.sum() > 0 else None)
    # ---- 相關（描述）
    corr = {}
    for nm, seg in (('train', E.TRAIN), ('valid', E.VALID), ('full', E.FULL)):
        c = {}
        for k in GL.CELLS:
            c[k] = dict(vs_0050=seg_corr(navs[k], e50nav, seg), vs_surge=seg_corr(navs[k], surge, seg))
        c['0050_vs_surge'] = seg_corr(e50nav, surge, seg)
        if sel:
            ex1 = (navs[sel].pct_change() - e50nav.pct_change()); ex2 = (surge.pct_change() - e50nav.pct_change())
            s = pd.concat([ex1, ex2], axis=1).dropna(); d0, w0, w1 = E._bounds(s.index, *seg); s = s.loc[w0:w1]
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
    ev = dets['ALL_H60'][['stock_id', 'declare_date', 'q', 'n_holder', 'issued_shares', 'pct', 'n30', 'entry_date', 'in_universe']].copy()
    for name in GL.CELLS:
        ev['kept_' + GL.CELLS[name][0]] = dets[name]['kept'].to_numpy()
    ev = ev.loc[:, ~ev.columns.duplicated()]
    ev.to_csv(out / 'events_gift.csv.gz', index=False, float_format='%.6f')
    R['runtime_s'] = time.time() - t0
    R['peak_rss_mb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    (out / 'results.json').write_text(json.dumps(to_jsonable(R), ensure_ascii=False, indent=1))
    log(f'完成 {R["runtime_s"]:.1f}s  峰值記憶體 {R["peak_rss_mb"]:.0f} MB  判定通過＝{R["verdict"]["pass_"]}')


if __name__ == '__main__':
    main()
