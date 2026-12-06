"""NEW-10 US23-01 事後評估程式（定版；PREREG.txt 第四～六節的唯一執行方式）。

用法：
  乾跑（只用合成資料，絕不讀任何真實檔）：
    python3 -I -B eval_post.py --mode synthetic --scenario null   --reps 100 --seed 1 2>&1 | tee -a run_log.txt
    python3 -I -B eval_post.py --mode synthetic --scenario effect --reps 100 --seed 2 2>&1 | tee -a run_log.txt
  正式（日後；3m 窗最早 2027-03-07、6m 窗最早 2027-06-07 才准跑）：
    python3 -I -B eval_post.py --mode real --window 3m 2>&1 | tee -a run_log.txt
    python3 -I -B eval_post.py --mode real --window 6m 2>&1 | tee -a run_log.txt
  正式模式先把新資料放進原登錄位置（raw/ext_usmkt/tables/by_source/TAIEX__cnyes.csv.gz、raw/tsd_extra/daily/、
  raw/twt49u/、raw/twse_reduce/），程式只讀到該窗結束日（max_date＝窗末），並先核對新制前基準指紋（PREREG 第五節）。
輸出：results_<window>.json（正式）／dry/synthetic_<scenario>.json（乾跑）。
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import u23lib as U  # noqa: E402

FROZEN = json.load(open(U.OUT / 'placebo_frozen.json'))
FP_TOL = 1e-6


# ------------------------------------------------------------------ 共用：原始價 → 逐日指標
def build_all(taiex, px, ev, ind, cal):
    px = U.add_liq(px)
    m = U.add_metrics(px, cal, ev)
    series = {'TAIEX': U.index_metrics(taiex)}
    for c in ['2330', '0050']:
        series[c] = m[(m['code'] == c) & (~m['limit_drop'])][['date', 'code', 'open', 'high', 'low', 'close', 'ref', 'g', 'i', 'r', 'rng', 'event']]
    grp = U.group_series(m[m['date'] >= pd.Timestamp('2015-02-01')], ind, cal)
    series['AI'], series['NE'] = grp['AI'], grp['NE']
    return U.build_frame(series)


# ------------------------------------------------------------------ 評估
def evaluate(frame, window, thresholds, cal, do_placebo=False, boot_reps=999, seed=20261207):
    end = U.WIN_END[window]
    out = dict(window=window, window_end=str(end.date()), cells={})
    for h in U.HYPOTHESES:
        if window not in h['windows']:
            continue
        key = f"{h['id']}_{window}"
        df = frame[h['series']]
        n_post = int(((df['date'] >= U.BREAK) & (df['date'] <= end)).sum())
        main = U.run_test(df, h['y'], U.MAIN_BASE_START, U.BREAK, end, did=h['did'])
        r1 = U.run_test(df, h['y'], U.MAIN_BASE_START, U.BREAK, end, did=h['did'], first_k_drop=10)
        r2 = U.run_test(df, h['y'], U.MAIN_BASE_START, U.BREAK, end, did=h['did'], drop_dates=U.US_HOLIDAYS_POST)
        r3 = U.run_test(df, h['y'], pd.Timestamp('2019-01-01'), U.BREAK, end, did=h['did'], trend=True)
        boot = U.block_boot(df, h['y'], U.MAIN_BASE_START, U.BREAK, end, did=h['did'], reps=boot_reps, seed=seed)
        thr = thresholds[key]['threshold_t']
        if n_post < U.MIN_POST_DAYS[window]:
            verdict = '無法評估'
        else:
            verdict = U.decide(h, main, r1, boot, thr)
        cell = dict(hyp=h['id'], text=h['text'], series=h['series'], y=h['y'], sign=h['sign'], n_post_days=n_post,
                    main=main, threshold_t=thr, signed_t=(h['sign'] * main['t']) if np.isfinite(main['t']) else None,
                    p_one_sided_normal=float(1 - __import__('scipy').stats.norm.cdf(h['sign'] * main['t'])) if np.isfinite(main['t']) else None,
                    R1_drop_first10=r1, R2_drop_us_holidays=r2, R3_full2019_trend=r3,
                    R4_boot=dict(reps=int(len(boot)), mean=float(np.mean(boot)) if len(boot) else None,
                                 p_wrong_sign=float(np.mean(h['sign'] * boot <= 0)) if len(boot) else None,
                                 ci90=[float(np.quantile(boot, 0.05)), float(np.quantile(boot, 0.95))] if len(boot) else None),
                    verdict=verdict)
        if do_placebo:
            p = U.placebo_t(frame, h, window, cal)
            ts = (h['sign'] * p['t']).dropna()
            cell['placebo_recomputed'] = dict(n=int(len(ts)), q95=float(np.quantile(ts, 0.95)) if len(ts) else None)
        out['cells'][key] = cell
    # 綜合（只在 6m 判）：H1～H5 中 >=2 個「支持」且沒有任何「反向」→ 新制對台股日資料有可測影響
    if window == '6m':
        v = [out['cells'][f'H{k}_6m']['verdict'] for k in range(1, 6)]
        if any(x == '無法評估' for x in v):
            overall = '無法評估'
        elif sum(x == '支持' for x in v) >= 2 and not any(x == '反向' for x in v):
            overall = '有可測影響'
        elif any(x == '反向' for x in v):
            overall = '與預期方向相反（需另案檢討）'
        else:
            overall = '未見可測影響'
        out['overall_6m'] = overall
    return out


# ------------------------------------------------------------------ 合成資料
def synth_world(seed, scenario):
    """合成：2014-11～2027-06 平日當交易日。市場波動 log-AR(1)；開盤跳空與盤中各自乘上波動。
    effect 情境：新制後 2330／0050／AI 股 gap 標準差 ×0.75、盤中 ×1.35；2330／0050 夏令盤中再 ×1.15；NE 不變。"""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range('2014-11-03', '2027-06-30')
    T = len(dates)
    h = np.zeros(T)
    for t in range(1, T):
        h[t] = 0.97 * h[t - 1] + 0.18 * rng.standard_normal()
    sig = 0.012 * np.exp(h - h.mean())
    post = np.asarray(dates >= U.BREAK)
    summer = np.array([U.is_us_dst(d) for d in dates])
    eff = scenario == 'effect'
    mkt_g = rng.standard_normal(T)
    mkt_i = rng.standard_normal(T)

    def path(code, sg, si, beta, treated, summer_boost=1.0):
        gs = np.full(T, sg)
        is_ = np.full(T, si)
        if eff and treated:
            gs = np.where(post, sg * 0.75, sg)
            is_ = np.where(post, si * 1.35, si)
            is_ = np.where(post & summer, is_ * summer_boost, is_)
        g = sig * (beta * gs * mkt_g + np.sqrt(max(1 - beta ** 2, 0)) * gs * rng.standard_normal(T))
        i = sig * (beta * is_ * mkt_i + np.sqrt(max(1 - beta ** 2, 0)) * is_ * rng.standard_normal(T))
        c = 100 * np.exp(np.cumsum(g + i))
        pc = np.concatenate([[100.0], c[:-1]])
        o = pc * np.exp(g)
        wick = sig * is_ * 0.5
        hi = np.maximum(o, c) * np.exp(np.abs(wick * rng.standard_normal(T)))
        lo = np.minimum(o, c) * np.exp(-np.abs(wick * rng.standard_normal(T)))
        return pd.DataFrame(dict(date=dates, code=code, open=o, high=hi, low=lo, close=c, amount=2e8))

    taiex = path('TAIEX', 0.55, 0.75, 0.98, treated=True, summer_boost=1.15).drop(columns=['code', 'amount'])
    parts = [path('2330', 1.2, 0.9, 0.8, True, 1.15), path('0050', 0.9, 0.7, 0.95, True, 1.15)]
    ind_rows = []
    for j in range(60):
        code = str(6000 + j)
        parts.append(path(code, 1.0, 1.1, 0.6, True))
        ind_rows.append(dict(code=code, start=pd.Timestamp('2004-01-01'), end=pd.Timestamp('2100-01-01'), industry='半導體業'))
    for j in range(60):
        code = str(1100 + j)
        parts.append(path(code, 0.8, 1.1, 0.5, False))
        ind_rows.append(dict(code=code, start=pd.Timestamp('2004-01-01'), end=pd.Timestamp('2100-01-01'), industry='食品工業'))
    px = pd.concat(parts, ignore_index=True)
    ind = pd.DataFrame(ind_rows)
    cal = pd.DatetimeIndex(dates)
    return taiex, px, ind, cal


def _forbid_real(*a, **k):
    raise RuntimeError('乾跑模式禁止讀任何真實資料檔')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', choices=['synthetic', 'real'], required=True)
    ap.add_argument('--scenario', choices=['null', 'effect'], default='null')
    ap.add_argument('--reps', type=int, default=20)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--window', choices=['3m', '6m'], default='6m')
    ap.add_argument('--boot', type=int, default=999)
    a = ap.parse_args()
    now = pd.Timestamp.now(tz='Asia/Taipei')
    print('=== eval_post.py', vars(a), now)

    if a.mode == 'synthetic':
        for f in ['load_taiex', 'load_tsd', 'load_asoul', 'load_events', 'load_industry_pit', 'calendar']:
            setattr(U, f, _forbid_real)
        thr = FROZEN['cells']
        tally = {}
        reps_out = []
        for r in range(a.reps):
            taiex, px, ind, cal = synth_world(a.seed * 100000 + r, a.scenario)
            frame = build_all(taiex, px, None, ind, cal)
            res = {}
            for w in ['3m', '6m']:
                res[w] = evaluate(frame, w, thr, cal, do_placebo=(r == 0), boot_reps=a.boot, seed=r)
                for k, c in res[w]['cells'].items():
                    tally.setdefault(k, {}).setdefault(c['verdict'], 0)
                    tally[k][c['verdict']] += 1
            tally.setdefault('overall_6m', {}).setdefault(res['6m']['overall_6m'], 0)
            tally['overall_6m'][res['6m']['overall_6m']] += 1
            if r == 0:
                reps_out.append(res)
            if r % 10 == 0:
                print('rep', r, {k: v['verdict'] for k, v in res['6m']['cells'].items()}, res['6m']['overall_6m'])
        out = dict(mode='synthetic', scenario=a.scenario, reps=a.reps, seed=a.seed, boot=a.boot,
                   tally=tally, first_rep_detail=reps_out[0], note='全部為合成資料；未讀任何真實檔')
        (U.OUT / 'dry').mkdir(exist_ok=True)
        fn = U.OUT / 'dry' / f'synthetic_{a.scenario}.json'
        json.dump(out, open(fn, 'w'), ensure_ascii=False, indent=1, default=str)
        print('tally', json.dumps(tally, ensure_ascii=False))
        print('寫出', fn)
        return

    # ---------------- 正式模式
    w = a.window
    earliest = U.WIN_END[w] + pd.Timedelta(days=1)
    if now.tz_localize(None).normalize() < earliest:
        raise SystemExit(f'拒絕：{w} 窗最早 {earliest.date()} 才可評估（今天 {now.date()}）')
    mx = U.WIN_END[w]
    cal = U.calendar(mx)
    taiex = U.load_taiex(mx)
    ev = U.load_events(mx)
    tsd = U.load_tsd(mx, start='2014-11-01')
    px = tsd.assign(xflag=0)
    # 日曆核對：新制後加權指數日期須與官方日K 2330 有成交的日期完全相同（加權指數檔未更新就停）
    d_tx = set(taiex.loc[taiex['date'] >= U.BREAK, 'date'])
    d_23 = set(tsd.loc[(tsd['code'] == '2330') & (tsd['date'] >= U.BREAK), 'date'])
    if d_tx != d_23:
        raise SystemExit(f'停止：新制後日曆不一致（只在加權指數 {len(d_tx - d_23)} 天、只在 2330 {len(d_23 - d_tx)} 天）；'
                         '先請資料席更新 TAIEX__cnyes 或查明停牌')
    ind = U.load_industry_pit()
    frame = build_all(taiex[taiex['date'] >= pd.Timestamp('2014-06-01')], px, ev, ind, cal)
    # 基準指紋核對
    fp_ok = True
    fp_rep = {}
    for k, ref in FROZEN['baseline_fingerprint'].items():
        f = frame[k]
        x = f[(f['date'] >= U.MAIN_BASE_START) & (f['date'] <= U.BASE_END)]
        col = 'share_diff' if k == 'AI_minus_NE' else 'share'
        now_v = dict(n=int(len(x)), sum_y=float(x[col].sum()), sum_ln_rv20=float(x['ln_rv20'].sum()),
                     sum_ln_rvc=float(x['ln_rvc'].sum()))
        ok = now_v['n'] == ref['n'] and all(abs(now_v[c] - ref[c]) < FP_TOL * max(1, abs(ref[c]))
                                            for c in ['sum_y', 'sum_ln_rv20', 'sum_ln_rvc'])
        fp_rep[k] = dict(now=now_v, frozen=ref, ok=ok)
        fp_ok &= ok
    res = evaluate(frame, w, FROZEN['cells'], cal, do_placebo=True, boot_reps=a.boot)
    res['baseline_fingerprint_check'] = fp_rep
    res['baseline_fingerprint_ok'] = bool(fp_ok)
    if not fp_ok:
        res['note'] = '基準指紋不符：新制前資料被改版，依 PREREG 第五節先查明原因、判定暫停'
    # 描述：新制後窗 vs 基準年同月份
    desc = {}
    for k in ['TAIEX', '2330', '0050', 'AI', 'NE']:
        f = frame[k]
        p = f[(f['date'] >= U.BREAK) & (f['date'] <= mx)]
        months = sorted(p['month'].unique())
        b = f[(f['date'] >= U.MAIN_BASE_START) & (f['date'] <= U.BASE_END) & (f['month'].isin(months))]
        desc[k] = dict(post=U.describe(p) if len(p) > 10 else None, base_same_months=U.describe(b))
    res['describe'] = desc
    res['read_log'] = U.READ_LOG
    json.dump(res, open(U.OUT / f'results_{w}.json', 'w'), ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: v['verdict'] for k, v in res['cells'].items()}, ensure_ascii=False), res.get('overall_6m'))


if __name__ == '__main__':
    main()
