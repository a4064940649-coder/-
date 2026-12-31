#!/usr/bin/env python3
"""20 年主要帳戶（2006-10-20 開張）三項敏感度。定義見同資料夾 PLAN.md 第二節；引擎＝agents/rep_s154/replib.py（只 import、不改）。
python3 -I -B strict20.py <快取資料夾> <輸出資料夾>
關卡全過以前只印「過／不過」與日期；任一不過就停（結束碼 2），不留任何成績。主跑對上之後、算第一條新序列之前寫 STARTED.txt；
輸出資料夾已有這個檔就拒絕（正式只跑一次）。
需要 governance/trial_registry.csv 已有登記列（題目代號＝STRICT20-SENS）。"""
import sys, json, csv, hashlib, time, platform
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent; AG = HERE.parent; RS = AG.parent
CAPS, SHIFTS, DELAYS, MAIN = (6e5, 8e5, 1e6, 1.5e6, 2e6), (0, 1, 2, 3), (1, 2), 1e6
START, TASK = pd.Timestamp('2006-10-20'), 'STRICT20-SENS'
REFS = {'rep_s154/replib.py': '53cedab6cceb', 's7_locked_base/s7lib.py': 'a8efbc8c47db', 's2_surge_strict_details/s2lib.py': 'c1636326d081',
        's10_exit_details/s10lib.py': 'bcefa250c1d1', 'rep_s154c/nav_strict_2006_10_20.csv.gz': 'f072decfbf82', 'rep_s154c/trades_strict.csv.gz': '8642a19058ac'}


class Stop(Exception):
    pass


def gate(ok, name, note=''):
    print(('過　' if ok else '不過　') + name + (f'（{note}）' if note else ''), flush=True)
    if not ok:
        raise Stop(name)


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


# ------------------------------------------------------------ 三項的作法（只改 signals 的輸出）
def delay_sg(SG, d, T):
    """名單、名次、續抱清單整組由訊號列 k 搬到 k＋d；k＋d ≥ T 的月份丟掉（同 s7lib.delay_signal）。"""
    return {k + d: v for k, v in SG.items() if k + d < T}


def block_from(tr, n=5):
    """已出場、賺最多錢的 n 筆 → {欄號: [(進場列, 出場列)]}（同 s2lib.block_from）。"""
    x = tr[tr['why'] != 'open_end'].sort_values('pnl', ascending=False).head(n); out = {}
    for r in x.itertuples():
        out.setdefault(int(r.j), []).append((int(r.ent_t), int(r.exit_t)))
    return out, x


def ban_sg(SG, block):
    """訊號列 k 的成交列是 k＋1；成交列落在禁買期間（頭尾都含）就從當月買進名單拿掉，不補（同 s10lib 的 banned）。"""
    hit = lambda j, t: any(a <= t <= b for a, b in block.get(j, ()))
    return {k: dict(v, buy=[j for j in v['buy'] if not hit(j, k + 1)]) for k, v in SG.items()}


def crossed(base_keys, moved_keys, t0):
    """原訊號列在開張日之前、往後移之後落到開張日當天或之後的月份（應為空）。"""
    return [(a, b) for a, b in zip(base_keys, moved_keys) if a < t0 <= b]


def sim_delay(L, P, SG, d, cap):
    """股池只在訊號日篩過，模擬時全開；跑完還原。"""
    U = P.U
    P.U = np.ones_like(U)
    try:
        return L.simulate(P, delay_sg(SG, d, P.T), capital=cap)
    finally:
        P.U = U


def same_nav(a, b):
    return a.index.equals(b.index) and np.array_equal(a.to_numpy(), b.to_numpy(), equal_nan=True)


TKEY = ['code', 'sig_t', 'ent_t', 'exit_t', 'shares', 'cost', 'proceeds', 'why']


def same_trades(a, b):
    f = lambda t, c: (t[c].astype(str) if c in ('code', 'why') else t[c].astype(float)).to_numpy().tolist()
    return len(a) == len(b) and all(f(a, c) == f(b, c) for c in TKEY)


# ------------------------------------------------------------ 關卡與計算
def compute(L, P, sig, ref=None, on_start=lambda: None):
    """sig(shift) → SG。ref＝主跑的存檔（nav、trades、cagr、maxdd、final、cagr_0050、top5）；合成測試時可為 None。
    on_start 在主跑各關都過、算第一條新序列之前呼叫一次。全部關卡過了才回傳成績。"""
    T, t0, I = P.T, P.t0, P.IDX
    S = {s: sig(s) for s in SHIFTS}; SG = S[0]; ks = sorted(SG)
    month = {k: v['month'] for k, v in SG.items()}
    for s in SHIFTS[1:]:
        by = {v['month']: k for k, v in S[s].items()}; both = [k for k in ks if month[k] in by]
        gate(all(by[month[k]] == k + s for k in both) and len(both) == sum(k + s < T for k in ks), f'出名單晚 {s} 天：每月剛好晚 {s} 個交易日')
        c = crossed(both, [by[month[k]] for k in both], t0)
        gate(not c, f'出名單晚 {s} 天：沒有開張前的名單落到開張日之後', ' '.join(f'{I[a].date()}→{I[b].date()}' for a, b in c))
    for d in DELAYS:
        D = delay_sg(SG, d, T); kept = [k for k in ks if k + d < T]
        gate(sorted(D) == [k + d for k in kept] and all(D[k + d] is SG[k] for k in kept), f'下單晚 {d} 天：名單不變、每個換股執行日剛好晚 {d} 個交易日',
             f'{len(kept)} 個月，最後一次執行 {I[kept[-1] + d + 1].date() if kept[-1] + d + 1 < T else "超出資料"}')
        c = crossed(kept, [k + d for k in kept], t0)
        gate(not c, f'下單晚 {d} 天：沒有開張前的名單落到開張日之後', ' '.join(f'{I[a].date()}→{I[b].date()}' for a, b in c))

    run = {}; name = lambda k, s, cap: f'{k}{s}_{int(cap / 1e4)}'
    main, mtr, _ = L.simulate(P, SG, capital=MAIN)
    if ref is not None:
        dd = L.drawdown(main)
        gate(same_nav(main, ref['nav']), '主跑每日淨值和存檔逐位相同')
        gate(same_trades(mtr, ref['trades']), '主跑交易明細和存檔相同', f'{len(mtr)} 筆')
        gate(L.cagr(main) == ref['cagr'] and dd['maxdd'] == ref['maxdd'] and float(main.iloc[-1]) == ref['final'], '主跑三個主要數字和存檔逐位相同')
        gate(L.cagr(pd.Series(P.E50, index=I).reindex(main.index)) == ref['cagr_0050'], '0050 對照和存檔逐位相同')
    blk, top = block_from(mtr)
    five = [(str(r.code), str(I[r.ent_t].date()), str(I[r.exit_t].date())) for r in top.itertuples()]
    if ref is not None:
        gate(five == ref['top5'], '最賺 5 筆和 strict_stats 相同')
    on_start()                                                      # 之後任何停止都算用掉一次，報總監
    for s in SHIFTS:
        for cap in CAPS:
            n, t, _ = L.simulate(P, S[s], capital=cap); run[name('s', s, cap)] = (n, t)
    gate(same_nav(run[name('s', 0, MAIN)][0], main), '20 條路徑裡的主跑和主跑逐日相同')
    for cap in CAPS:
        n, t, _ = sim_delay(L, P, SG, 0, cap); a = run[name('s', 0, cap)]
        gate(same_nav(n, a[0]) and same_trades(t, a[1]), f'下單晚 0 天和準時逐日相同，{int(cap / 1e4)} 萬')
    n, t, _ = L.simulate(P, ban_sg(SG, {}), capital=MAIN)
    gate(same_nav(n, main) and same_trades(t, mtr), '禁買清單空白和主跑逐日相同')
    for d in DELAYS:
        ok = {k + d + 1 for k in ks}
        for cap in CAPS:
            n, t, _ = sim_delay(L, P, SG, d, cap); run[name('d', d, cap)] = (n, t)
            gate(set(t['ent_t'].astype(int)) <= ok, f'下單晚 {d} 天：每筆進場都在晚 {d} 天的執行日，{int(cap / 1e4)} 萬')
    bn, bt, _ = L.simulate(P, ban_sg(SG, blk), capital=MAIN); run['ban5_100'] = (bn, bt)
    first = min(a for v in blk.values() for a, _ in v)
    gate(same_nav(bn[bn.index < I[first]], main[main.index < I[first]]), '不買最賺 5 筆：最早那筆進場日以前和主跑逐日相同', str(I[first].date()))
    gate(not any(a <= int(r.ent_t) <= b for r in bt.itertuples() for a, b in blk.get(int(r.j), ())), '不買最賺 5 筆：禁買期間內沒有買進那幾檔')
    gate(len(run) == 31 and all(n.notna().all() and (n > 0).all() for n, _ in run.values()), '31 條都有完整的每日淨值')

    # 以下才算成績
    b = pd.Series(P.E50, index=I).reindex(main.index); e50 = L.cagr(b) * 100
    y = {k: L.cagr(n) * 100 for k, (n, _) in run.items()}; dd = {k: L.drawdown(n)['maxdd'] * 100 for k, (n, _) in run.items()}
    p = [name('s', s, c) for s in SHIFTS for c in CAPS]; base = [name('s', 0, c) for c in CAPS]; m = name('s', 0, MAIN)
    med = lambda keys: float(np.median([y[k] for k in keys]))
    res = dict(主跑=dict(年化=y[m], 最大回撤=dd[m], 期末=float(main.iloc[-1]), 年化0050=e50),
               路徑20=dict(條數=len(p), 年化最低=min(y[k] for k in p), 年化中位數=med(p), 年化最高=max(y[k] for k in p),
                         最大回撤最淺=max(dd[k] for k in p), 最大回撤最深=min(dd[k] for k in p), 贏0050條數=sum(y[k] > e50 for k in p)), 晚下單={})
    for d in DELAYS:
        dk = [name('d', d, c) for c in CAPS]
        res['晚下單'][f'晚{d}天'] = dict(年化中位數=med(dk), 準時中位數=med(base), 中位數相減=med(dk) - med(base),
                                      配對差={f'{int(c / 1e4)}萬': y[a] - y[z] for c, a, z in zip(CAPS, dk, base)}, 最大回撤_100萬=dd[name('d', d, MAIN)])
    res['不買最賺5筆'] = dict(年化=y['ban5_100'], 減主跑=y['ban5_100'] - y[m], 最大回撤=dd['ban5_100'], 期末=float(bn.iloc[-1]), 五筆=five)
    return res, run


def extra_inputs(rs):
    """replib 在 18 個檔以外還會讀的檔（同它的 glob 與路徑）。"""
    one = lambda p: [p] if p.exists() else []
    return dict(除權息=sorted((rs / 'raw/twt49u/twse-exright').glob('*/*.csv.gz')), 減資=one(rs / 'raw/twse_reduce/twse_reduce_events.csv'),
                營收期限例外=one(rs / 'raw/rev_deadline_exceptions/deadline_exceptions.csv'), 期限15日名單=one(rs / 'raw/rev_deadline_exceptions/ins15_list.csv'),
                早期營收=sorted((rs / 'raw/tsd_extra/revenue_raw/first/early/revenue').glob('*.csv.gz')))


def load_real(cache):
    """核雜湊、組面板與名單；不模擬、不算任何報酬。"""
    rec = {}
    for f, h in REFS.items():
        rec[f] = sha(AG / f); gate(rec[f].startswith(h), f'參照檔雜湊 {f}')
    strict = json.loads((AG / 'rep_s154c/out_strict.json').read_text()); gate(len(strict['inputs']) == 18, '輸入檔 18 個')
    for p, v in strict['inputs'].items():
        q = cache / Path(p).name if '/scratchpad/eng/cache/' in p else Path(p)
        rec[str(q)] = sha(q) if q.exists() else None
        gate(rec[str(q)] == v['sha256'], f'輸入檔雜湊 {Path(p).name}')
    for f in ('strict20.py', 'PLAN.md'):
        rec[f] = sha(HERE / f)
    extra = extra_inputs(RS); gate(all(extra.values()), '引擎另外會讀的檔都在', '、'.join(f'{k} {len(v)} 個' for k, v in extra.items()))
    for v in extra.values():
        rec.update({str(p): sha(p) for p in v})                     # 只記錄；有沒有影響由主跑逐位相同擋
    rec['版本'] = dict(python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__)
    sys.path.insert(0, str(AG / 'rep_s154'))
    import replib as L
    L.OFF = cache
    P = L.derive(L.assemble('2005-01-03'), '2006-01-02'); Z, _ = L.surge(P, 'B2', '2006-01', True)
    P.t0 = int(P.IDX.searchsorted(START)); gate(P.IDX[P.t0] == START, '帳戶 2006-10-20 開張')
    nav = pd.read_csv(AG / 'rep_s154c/nav_strict_2006_10_20.csv.gz', parse_dates=['date'], float_precision='round_trip').set_index('date')['strict_nav'].astype(float)
    tr = pd.read_csv(AG / 'rep_s154c/trades_strict.csv.gz', dtype={'code': str}, float_precision='round_trip')
    five = json.loads((AG / 'data_ops/strict_stats/result.json').read_text())['已出場']['最賺5筆']; s = strict['strict']
    ref = dict(nav=nav, trades=tr, cagr=s['cagr'], maxdd=s['dd']['maxdd'], final=s['final'], cagr_0050=s['cagr_0050'], top5=[tuple(x) for x in five])
    return L, P, (lambda s_: L.signals(P, Z, shift=s_)), ref, rec


def save(out, res, run, rec):
    gz = {'method': 'gzip', 'mtime': 0}
    pd.DataFrame({k: n for k, (n, _) in run.items()}).rename_axis('date').to_csv(out / 'navs.csv.gz', float_format='%.17g', compression=gz)
    pd.concat([t.drop(columns=['j']).assign(run=k) for k, (_, t) in run.items()]).to_csv(out / 'trades.csv.gz', index=False, compression=gz)
    (out / 'results.json').write_text(json.dumps(dict(res, 雜湊=rec), ensure_ascii=False, indent=1) + '\n')


def registered(path=RS / 'governance/trial_registry.csv'):
    with open(path, encoding='utf-8') as f:
        return any(r['題目代號'] == TASK for r in csv.DictReader(f))


def main(argv):
    if len(argv) != 2:
        print(__doc__); return 1
    cache, out = Path(argv[0]).resolve(), Path(argv[1]).resolve(); t = time.time()
    if (out / 'STARTED.txt').exists():
        print('停：已經開始過一次，不能再跑，先報總監'); return 2
    try:
        gate(registered(), f'帳本已有登記列 {TASK}')
        L, P, sig, ref, rec = load_real(cache)

        def start():
            out.mkdir(parents=True, exist_ok=True)
            with open(out / 'STARTED.txt', 'x') as f:
                f.write(pd.Timestamp.now(tz='UTC').isoformat() + '\n')
        res, run = compute(L, P, sig, ref, start)
    except Stop as e:
        print('停：關卡不過，沒有印出或存下任何成績：', e); print('這次', '算用掉，先報總監' if (out / 'STARTED.txt').exists() else '不算用掉（還沒算新序列）'); return 2
    save(out, res, run, rec); print(json.dumps(res, ensure_ascii=False, indent=1)); print(f'完成，{time.time() - t:.0f} 秒'); return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
