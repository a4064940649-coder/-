#!/usr/bin/env python3
"""LONG-S27B：現行警戒線 A、E 的誤報率與抓到率，用 2008 年起的長期帳戶重驗。規格：PREREG（草稿 r3，6dfa8ff85ed3）。

現況：只供審查與合成資料測試。正式執行 `python3 -I -B s27b.py --formal` 會先檢查 PERMIT.json（見 load_permit），
缺任何一項就結束碼 3，在讀任何帳戶檔之前停下。畫面與紀錄只寫狀態，不印任何機率或報酬。
結束碼：0 完成；2 參數錯；3 未准許執行；4 雜湊不符；5 驗收不過；6 已執行過；7 禁跑時段。
"""
import datetime as dt, hashlib, json, math, os, resource, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

H = Path(__file__).resolve().parent
ROOT = H.parent.parent                       # research/tw_stock_selection

# ---------------------------------------------------------------- PREREG 寫死的設定
L = 96                                       # 模擬月數；前 36 個月當已知歷史
KNOWN = 36
LAST = {1: 48, 3: 72, 5: 96}                 # 監看期末月；起月都是第 37 月
NSIM = 10_000
TH = {'A': -0.08, 'B': -0.26, 'C': -0.2991, 'D': 50, 'E': -0.24}
KEYS = 'ABCDE'
SCEN = ('EFF', 'HALF', 'ZERO', 'ZERO_LATE')
SCEN_S27 = ('EFF', 'HALF', 'ZERO')
SEED0 = 20270113
SEED_S27 = 20261127
BLOCKS = {'B6_12': (6, 12), 'B12': (12, 12), 'B24': (24, 24), 'B60': (60, 60)}
SEEDS = {'B6_12': SEED0, 'B12': SEED0 + 1, 'B24': SEED0 + 2, 'B60': SEED0 + 3}
READ_BLOCKS = ('B6_12', 'B12', 'B24')        # 進讀法的三種段長
SEED_P1602, SEED_P0815 = SEED0 + 10, SEED0 + 11
LIMIT, CATCH = 0.20, 0.50
DIGITS = 1                                   # 對外小數位（D-459 ②）
STD = '100萬|+0'
COLS = [f'{c}萬|+{s}' for s in range(4) for c in (60, 80, 100, 150, 200)]   # 兩個輸入檔原本的欄位次序；次序影響抽樣結果
PREF = '衛星70｜0050占100|'
EPS = 1 - 1e-12                              # S27 run_under 的容差

# 正式執行要核雜湊的輸入（相對 ROOT；PREREG 第四節）
INPUTS = {
    'agents/long_s38/nav_paths_v3.csv.gz': '9d7bc7a16164f970c57909116fb5dc90fbd789fbcc33722a2b4291fd6aeefa91',
    'agents/s27_expectation_ranges/monthly_paths.csv.gz': 'e18bed7f0368da4038d2d1d696233f43560ca31437dbc11b236de7517e1cef4f',
    'agents/s27_expectation_ranges/results.json': 'be23c5ef8976e715be61c8cc2f04289fe04c9a3fa2d009af25af6f69ea1cbf18',
    'agents/long_s38/results.json': '901ce61ec5892a6100323c82ce537cc00cc784b2d7627c2898f3caa9c5b7f01e',
    'agents/long_base_v3/longlib.py': 'f58b2860e35f8c835df4c8b309a72ac074b8012f1807a6034fd74ba071093c8d',
    'agents/long_base_v3/base_daily_v3.csv.gz': 'b35f48f5c823dad8f774e6a2d95f8260641e94f359d8eb1d47308f22ba18f4f8',
    'agents/long_base_v3/base_daily_v3_x2.csv.gz': '7492672ddf5ef406dfd275c4dae213587be5c681b7f4b48f772d1a8107a2a458',
    'agents/long_base_v3/base_daily_v2.csv.gz': '76109193f3bfdbd3a9726c1a650f12a26e42e798aca32618b8b985db590b2e32',
}


class Stop(Exception):
    def __init__(self, code, msg):
        super().__init__(msg); self.code = code


# ---------------------------------------------------------------- 抽樣（寫法與抽取次序同 S27 analyze.py）
def returns(m):
    """m：月底淨值表（第一列＝基準）。回傳 (20, T) 策略月報酬、(T,) 0050 月報酬。"""
    assert list(m.columns) == COLS + ['0050'], '欄位或次序不符'
    v = m.to_numpy(float)
    assert np.isfinite(v).all() and (v > 0).all(), '有缺值或非正值'
    r = m.pct_change().iloc[1:]
    return r[COLS].to_numpy(float).T, r['0050'].to_numpy(float)


def boot_idx(T, nsim, rng, bmin, bmax):
    idx = np.empty((nsim, L), dtype=np.int32)
    for i in range(nsim):
        pos = 0
        while pos < L:
            bl = int(rng.integers(bmin, bmax + 1)); st = int(rng.integers(0, T))
            k = min(bl, L - pos)
            idx[i, pos:pos + k] = (st + np.arange(k)) % T
            pos += k
    return idx


def draw(m, block, seed, nsim=NSIM):
    """平均月超額用 m 這段期間自己算（D-459 ①）。"""
    RS, RB = returns(m)
    d = (RS - RB[None, :]).mean(axis=1)
    rng = np.random.default_rng(seed)
    pi = rng.integers(0, len(COLS), nsim)
    idx = boot_idx(RB.shape[0], nsim, rng, *block)
    return RS[pi[:, None], idx], RB[idx], d[pi]


def scenario(rs0, d, sc):
    if sc == 'EFF':
        return rs0
    if sc in ('HALF', 'ZERO'):
        return rs0 - {'HALF': 0.5, 'ZERO': 1.0}[sc] * d[:, None]
    if sc == 'ZERO_LATE':                    # 第 1～36 月原樣，第 37 月起扣
        rs = rs0.copy(); rs[:, KNOWN:] -= d[:, None]
        return rs
    raise ValueError(sc)


# ---------------------------------------------------------------- 警戒線
def dd(N):
    return N / np.maximum.accumulate(N, axis=-1) - 1


def run_under(W):
    under = W < np.maximum.accumulate(W, axis=-1) * EPS
    out = np.zeros(W.shape, dtype=np.int32)
    for t in range(1, W.shape[-1]):
        out[..., t] = np.where(under[..., t], out[..., t - 1] + 1, 0)
    return out


def series(NS, NB):
    """NS、NB：(..., 月數+1)，第 0 欄＝起點。五條線每個月底的值；視窗不足處為 NaN。"""
    W = NS / NB
    A = np.full(NS.shape, np.nan); B = np.full(NS.shape, np.nan)
    A[..., 36:] = (NS[..., 36:] / NS[..., :-36]) ** (1 / 3) - (NB[..., 36:] / NB[..., :-36]) ** (1 / 3)
    B[..., 12:] = NS[..., 12:] / NS[..., :-12] - NB[..., 12:] / NB[..., :-12]
    return dict(A=A, B=B, C=dd(NS), D=run_under(W), E=dd(W))


def hits(x):
    """A、B、C、E 嚴格小於門檻才響；D 大於等於門檻就響（同 S27）。"""
    return {k: (x[k] >= TH[k]) if k == 'D' else (np.nan_to_num(x[k], nan=np.inf) < TH[k]) for k in KEYS}


def alert_probs(rs, rb):
    one = np.ones((rs.shape[0], 1))
    h = hits(series(np.concatenate([one, np.cumprod(1 + rs, axis=1)], axis=1),
                    np.concatenate([one, np.cumprod(1 + rb, axis=1)], axis=1)))
    ev = dict(h)
    ev['A_or_E'] = h['A'] | h['E']
    ev['TWO_OR_MORE'] = sum(h[k].astype(np.int8) for k in KEYS) >= 2
    n = rs.shape[0]; out = {}
    for name, x in ev.items():
        out[name] = {}
        for y, last in LAST.items():
            p = float(x[:, KNOWN + 1:last + 1].any(axis=1).mean())
            out[name][f'{y}y'] = dict(p=p, se=math.sqrt(p * (1 - p) / n))
    return out


def run_group(m, block, seed, scens=SCEN, nsim=NSIM):
    """只回傳觸發機率（治理組條件 1：情境不輸出報酬統計）。"""
    rs0, rb, d = draw(m, block, seed, nsim)
    return {sc: alert_probs(scenario(rs0, d, sc), rb) for sc in scens}


# ---------------------------------------------------------------- 月底表與期間
def month_table(daily):
    """日淨值 → 第一列＝第一個交易日，其後每月最後一個交易日（同 LONG-S27 的 FULL）。"""
    p = daily.index.to_period('M')
    return pd.concat([daily.iloc[[0]], daily.groupby(p).tail(1)])


def sub_period(full, base, end):
    """base＝None 用第一列當基準；否則用該月月底當基準。end＝最後一個月。"""
    p = full.index.to_period('M')
    lo = 0 if base is None else int(np.where(p == pd.Period(base, 'M'))[0][-1])
    hi = int(np.where(p == pd.Period(end, 'M'))[0][-1])
    out = full.iloc[lo:hi + 1]
    q = out.index.to_period('M')[1:]
    assert list(q) == list(pd.period_range(q[0], q[-1], freq='M')), '月份不連續'
    return out


# ---------------------------------------------------------------- 歷史實際
def history(full):
    lab = [str(x) for x in full.index.to_period('M')]; lab[0] = str(full.index[0].date())
    v = full[COLS].to_numpy(float).T
    b = np.broadcast_to(full['0050'].to_numpy(float), v.shape)
    x = series(v / v[:, :1], b / b[:, :1]); h = hits(x)
    out = {}
    for i, c in enumerate(COLS):
        out[c] = {}
        for k in 'AE':
            t = np.where(h[k][i])[0]
            runs = [] if len(t) == 0 else np.split(t, np.where(np.diff(t) > 1)[0] + 1)
            j = int(np.nanargmin(x[k][i]))
            out[c][k] = dict(n_months=int(len(t)), n_episodes=len(runs), episodes=[[lab[r[0]], lab[r[-1]]] for r in runs],
                             worst=float(x[k][i][j]), worst_month=lab[j])
    return out


# ---------------------------------------------------------------- 讀法（PREREG 第七節；只用 5 年）
def fmt(q):
    """小數 1 位；四捨五入後剛好顯示成 20% 或 50%、但原值不是，就多寫一位，直到看得出在哪一邊。"""
    for n in range(DIGITS, 13):
        s = f'{100 * q:.{n}f}'
        if not any(float(s) == round(100 * b, 6) and q != b for b in (LIMIT, CATCH)):
            break
    return s + '%'


def cause(a, e):
    """a、e：A、E 各自的最大值。只在主數字 ≥ 20% 時使用（D-459 ③、D-460 ②）。"""
    who = [k for k, q in (('A', a), ('E', e)) if q >= LIMIT]
    return {0: '兩條合起來才超過', 1: f'是 {"".join(who)} 線造成', 2: '是 A、E 兩條線造成'}[len(who)]


def reading(long, p0815):
    g = lambda grp, sc, k: grp[sc][k]['5y']['p']
    mx = {k: max(g(long[b], 'EFF', k) for b in READ_BLOCKS) for k in ('A_or_E', 'A', 'E')}
    low = {k: min(g(long[b], 'ZERO_LATE', k) for b in READ_BLOCKS) for k in 'AE'}
    low0 = {k: min(g(long[b], 'ZERO', k) for b in READ_BLOCKS) for k in 'AE'}
    out = dict(main=mx['A_or_E'], A_max=mx['A'], E_max=mx['E'], limit=LIMIT, main_below_limit=bool(mx['A_or_E'] < LIMIT),
               B60_any=g(long['B60'], 'EFF', 'A_or_E'), P0815_any=g(p0815, 'EFF', 'A_or_E'), zero_late_min=low, zero_min=low0)
    f = fmt
    out['display'] = {k: {i: f(q) for i, q in v.items()} if isinstance(v, dict) else f(v) for k, v in out.items()
                      if k not in ('limit', 'main_below_limit')}
    if out['main_below_limit']:
        t = [f'警戒線維持；用較長的資料算，5 年內至少響一次的誤報約 {f(mx["A_or_E"])}（兩條分開約 {f(mx["A"])}、{f(mx["E"])}）']
        if out['B60_any'] >= LIMIT or out['P0815_any'] >= LIMIT:
            t.append('如果遇到像 2008～2015 年那樣連續多年沒有優勢，誤報會更高。')
    else:
        t = ['警戒線在規則沒壞時也常會響；響了先檢查資料與執行，不等於規則壞了',
             f'5 年內至少響一次的誤報約 {f(mx["A_or_E"])}（A 線約 {f(mx["A"])}、E 線約 {f(mx["E"])}）；{cause(mx["A"], mx["E"])}']
    for k in 'AE':
        if low[k] < CATCH:
            t.append(f'【{k} 線】規則真的失效時，也有一半以上機會沒響')
    out['sentences'] = t
    return out


# ---------------------------------------------------------------- 全部計算（正式與合成測試共用）
def compute(full, s27, nsim=NSIM):
    """full：長期月底表；s27：S27 月底表（2016-01 起）。"""
    long = {b: run_group(full, BLOCKS[b], SEEDS[b], nsim=nsim) for b in BLOCKS}
    p1602 = run_group(sub_period(full, '2016-01', '2026-10'), BLOCKS['B6_12'], SEED_P1602, nsim=nsim)
    p0815 = run_group(sub_period(full, None, '2015-06'), BLOCKS['B6_12'], SEED_P0815, nsim=nsim)
    base = run_group(s27, BLOCKS['B6_12'], SEED_S27, SCEN_S27, nsim)
    return dict(thresholds=TH, nsim=nsim, long=long, P1602=p1602, P0815=p0815,
                S27_any={sc: base[sc]['A_or_E'] for sc in SCEN_S27},
                history=history(full), reading=reading(long, p0815))


# ---------------------------------------------------------------- 驗收
def r4(x):
    return round(float(x), 4)


def check_k2(s27, ref, nsim=NSIM):
    """ref：S27 results.json 的 part2_simulation.main_2016_b6to12.alerts.fa10。45 個數字四位小數全同。"""
    got = run_group(s27, BLOCKS['B6_12'], SEED_S27, SCEN_S27, nsim)
    bad, n = [], 0
    for k in KEYS:
        if ref[k]['threshold'] != TH[k]:
            bad.append(f'{k} 門檻')
        for sc in SCEN_S27:
            for y in LAST:
                n += 1
                if r4(got[sc][k][f'{y}y']['p']) != ref[k]['prob'][sc][f'{y}y']:
                    bad.append(f'{k}/{sc}/{y}y')
    return dict(n=n, bad=bad, ok=(n == 45 and not bad))


def acceptance(LB, PP, nav3, b2, bx, s38, full, s27, ref):
    """K1（內含 LONG-S27 的 K1、K2、K3、K5，寫法照 run_long_s27.py）、K2、K3。"""
    acc = {}
    w = LB.window(nav3, '2008-01', '2026-10')
    acc['L27_K1'] = bool(abs(w['CAGR'] - 0.2344) < 1e-4 and abs(w['maxDD'] + 0.4991) < 1e-4
                         and w['dd_peak'] == '2008-05-19' and w['dd_trough'] == '2008-11-20')
    same = len(PP) == len(nav3) and bool((PP.index == nav3.index).all())
    acc['L27_K2'] = bool(same and float((PP[STD] / nav3 - 1).abs().max()) < 1e-8)
    acc['L27_K3'] = bool(PP.shape[1] == 20 and int(PP.isna().sum().sum()) == 0 and b2.index.equals(nav3.index)
                         and bx.index.equals(nav3.index) and len(nav3) == 4618)
    pth = s38['paths'][PREF[:-1]]; diff = []
    for p in PP.columns:
        kk = [k for k in pth[p]['win'] if '全期' in k]
        diff.append(abs(LB.window(PP[p], '2008-01', '2026-10')['CAGR'] - pth[p]['win'][kk[0]]['CAGR']))
    acc['L27_K5'] = bool(len(diff) == 20 and max(diff) < 1e-6)
    k2 = check_k2(s27, ref); acc['K2'] = k2['ok']; acc['K2_mismatch'] = k2['bad']
    acc['K3'] = bool(list(full.columns) == COLS + ['0050'] and int(full.isna().sum().sum()) == 0 and len(full) - 1 == 226)
    acc['ok'] = all(v for k, v in acc.items() if k != 'K2_mismatch')
    return acc


# ---------------------------------------------------------------- 正式執行的關卡
def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_permit(here=H, root=ROOT):
    """PERMIT.json 必要欄位：decision（D-xxx）、prereg_sha256、code_sha256。
    對應決策列須在 DECISIONS.md，內文含 LONG-S27B 與「准予執行」。"""
    p = here / 'PERMIT.json'
    if not p.exists():
        raise Stop(3, '沒有 PERMIT.json：尚未准許執行')
    q = json.loads(p.read_text(encoding='utf-8'))
    need = ('decision', 'prereg_sha256', 'code_sha256')
    miss = [k for k in need if q.get(k) is None]
    if miss:
        raise Stop(3, 'PERMIT.json 缺欄位：' + '、'.join(miss))
    rows = [x for x in (root / 'governance/DECISIONS.md').read_text(encoding='utf-8').splitlines()
            if len(x.split('|')) > 3 and x.split('|')[2].strip() == q['decision']]
    if len(rows) != 1 or 'LONG-S27B' not in rows[0] or '准予執行' not in rows[0]:
        raise Stop(3, '找不到對應的執行決策列')
    if not (here / 'PREREG.txt').exists() or sha(here / 'PREREG.txt') != q['prereg_sha256']:
        raise Stop(4, '定版登記不存在或雜湊不符')
    if sha(here / 's27b.py') != q['code_sha256']:
        raise Stop(4, '程式雜湊不符')
    for rel, want in INPUTS.items():
        if sha(root / rel) != want:
            raise Stop(4, f'輸入雜湊不符：{rel}')
    return q


def quiet_hours(now=None):
    """台北禁跑時段。"""
    now = now or dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
    t = now.hour * 60 + now.minute
    return any(a <= t <= b for a, b in ((385, 415), (480, 530), (1095, 1150), (1285, 1305)))


def dump_new(path, obj):
    """已存在就不覆寫。"""
    with open(path, 'x', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, allow_nan=False)
        f.flush(); os.fsync(f.fileno())


def formal(here=H, root=ROOT):
    if quiet_hours():
        raise Stop(7, '台北禁跑時段')
    q = load_permit(here, root)
    if any((here / n).exists() for n in ('RUN_STARTED.json', 'results.json')):
        raise Stop(6, '已執行過；要重跑須由總監裁定')
    t0 = time.time()
    dump_new(here / 'RUN_STARTED.json', dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'), decision=q['decision'],
                                             prereg_sha256=q['prereg_sha256'], code_sha256=q['code_sha256']))
    sys.path.insert(0, str(root / 'agents/long_base_v3'))
    import longlib as LB
    b3 = LB.load_base('v3', 'strict'); b2 = LB.load_base('v2', 'strict'); bx = LB.load_base('v3', 'x2')
    PP = pd.read_csv(root / 'agents/long_s38/nav_paths_v3.csv.gz', parse_dates=['date']).set_index('date')
    PP = PP[[c for c in PP.columns if c.startswith(PREF)]].astype(float)
    PP.columns = [c[len(PREF):] for c in PP.columns]
    if list(PP.columns) != COLS or not PP.index.equals(b3.index):
        raise Stop(5, '驗收不過：路徑欄位次序或日期不符')
    full = month_table(PP.assign(**{'0050': b3['e50C'].astype(float)}))
    s = pd.read_csv(root / 'agents/s27_expectation_ranges/monthly_paths.csv.gz', index_col='month').loc['2016-01':]
    if [c for c in s.columns if c != '0050'] != COLS:
        raise Stop(5, '驗收不過：S27 的路徑次序與本程式不同')
    s = s[COLS + ['0050']]
    ref = json.loads((root / 'agents/s27_expectation_ranges/results.json').read_text(encoding='utf-8'))
    s38 = json.loads((root / 'agents/long_s38/results.json').read_text(encoding='utf-8'))
    acc = acceptance(LB, PP, b3['navC'].astype(float), b2, bx, s38, full, s, ref['part2_simulation']['main_2016_b6to12']['alerts']['fa10'])
    dump_new(here / 'ACCEPTANCE.json', acc)
    if not acc['ok']:
        raise Stop(5, '驗收不過，沒有計算主結果；見 ACCEPTANCE.json')
    res = compute(full, s)
    res['meta'] = dict(decision=q['decision'], prereg_sha256=q['prereg_sha256'], code_sha256=q['code_sha256'], input_sha256=INPUTS,
                       numpy=np.__version__, pandas=pd.__version__, acceptance=acc,
                       secs=round(time.time() - t0, 1), peak_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
    dump_new(here / 'results.json', res)
    return sha(here / 'results.json'), res['meta']


def main(argv):
    if argv != ['--formal']:
        print('用法：python3 -I -B s27b.py --formal（須先有總監決策列與 PERMIT.json）'); return 2
    try:
        h, meta = formal()
    except Stop as e:
        print(f'停止（{e.code}）：{e}'); return e.code
    line = f'完成：results.json sha256 {h}；{meta["secs"]} 秒、{meta["peak_mb"]} MB。先提交，再打開。'
    with open(H / 'RUN_LOG.txt', 'x', encoding='utf-8') as f:
        f.write(line + '\n')
    print(line); return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
