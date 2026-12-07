#!/usr/bin/env python3
"""MON-56：D1（含息檔前推段核對）／D7（無成交列）在真實 tsd 上的誤擋／漏擋檢驗（函式層級，不寫任何正式紀錄）。
python3 -I -B -W ignore mon56_d1_data.py → d1_data_results.csv（stdout 另存 d1_data_stdout.txt）。"""
import sys, csv, glob, importlib.util
from pathlib import Path
import numpy as np, pandas as pd

sys.pycache_prefix = '/nonexistent/mon56_no_pyc'
RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'; FWD = MIX5 / 'forward'
OUT = Path(__file__).resolve().parent
_s = importlib.util.spec_from_file_location('fwdv5lib', str(FWD / 'v5' / 'fwdv5lib.py')); F = importlib.util.module_from_spec(_s)
sys.modules['fwdv5lib'] = F; _s.loader.exec_module(F)
M = F.load_frozen('mix05lib')
RES = []


def rec(i, what, expect, got, defect, detail):
    RES.append(dict(id=i, attack=what, expect=expect, observed=got, defect=bool(defect), detail=str(detail).replace('\n', ' ｜ ')[:1500]))
    print(f"[{'★缺陷' if defect else '通過／防住'}] {i} {what} → {got}；{str(detail)[:400]}", flush=True)


# ---------------------------------------------------------------- 真實 tsd 0050（2015～2026-12-04）
parts = []
for f in sorted(glob.glob(str(F.TSD_DAILY / '*' / '*.parquet'))):
    x = pd.read_parquet(f, columns=['date', 'code', 'market', 'open', 'high', 'low', 'close', 'change', 'volume'])
    parts.append(x[x['code'].astype(str) == '0050'])
t = pd.concat(parts, ignore_index=True)
t['date'] = pd.to_datetime(t['date'].astype(str).str[:10])
for c in ('open', 'high', 'low', 'close', 'change', 'volume'):
    t[c] = pd.to_numeric(t[c], errors='coerce')
tw = t[t['market'] == 'twse']
dup = tw[tw['date'].duplicated(keep=False)]
notr = tw[~(tw['close'].gt(0) & tw['volume'].gt(0))]
tr = tw[tw['close'].gt(0) & tw['volume'].gt(0)].drop_duplicates('date').set_index('date').sort_index()
chg_nan = tr[~np.isfinite(tr['change'])]
rec('S01', 'tsd 0050（twse）列概況 2015～2026-12-04', '無重複、無缺 change', f'{len(tw)} 列；重複日 {dup["date"].nunique()}；無成交列 {len(notr)}；有成交但 change 缺 {len(chg_nan)}',
    len(chg_nan) > 0, f'無成交列日期 {sorted(set(notr["date"].dt.strftime("%Y-%m-%d")))[:10]}；change 缺 {list(chg_nan.index.strftime("%Y-%m-%d"))[:10]}')
# D1 的除權息判定（close_p＋change_x ≠ close_x）與事件檔比對
ev = pd.read_csv(RS / 'raw/e50_tr_official/etf_0050_events.csv')
evd = set(pd.to_datetime(ev.iloc[:, 0]).dt.strftime('%Y-%m-%d'))
cp = tr['close'].shift(1)
flag = (cp + tr['change'] - tr['close']).abs() > 1e-6
flag.iloc[0] = False
fd = set(tr.index[flag].strftime('%Y-%m-%d'))
fp = sorted(fd - evd); fn = sorted(evd & set(tr.index.strftime('%Y-%m-%d')) - fd)
rec('S02', 'D1 除權息判定（tsd：close_p＋change_x≠close_x）對照事件檔 23 筆（2015～2026）', '判定集合＝事件日',
    f'判定 {len(fd)} 日；非事件卻判為除權息 {len(fp)}；事件卻未判出 {len(fn)}', bool(fn), f'多判 {fp[:12]}；漏判 {fn}')
# 2025-01～2026-12-04 每日：官方含息序列日報酬 vs tsd 收盤比（D1 的 1e-9 規則在真實歷史的誤擋率）
off = pd.read_csv(RS / 'raw/e50_tr_official/etf_0050_tr.csv', parse_dates=['date']).set_index('date')['adj']
fz = pd.read_csv(F.E50_REF, parse_dates=['date']).set_index('date')['adj']
win = off[(off.index >= '2025-01-01')]
bad, exs = [], []
for x in win.index[1:]:
    p = off.index[off.index < x][-1]
    re_ = off[x] / off[p]
    if x not in tr.index or p not in tr.index:
        bad.append((str(x.date()), 'tsd 無列')); continue
    rt = tr.loc[x, 'close'] / tr.loc[p, 'close']
    ex = abs(tr.loc[p, 'close'] + tr.loc[x, 'change'] - tr.loc[x, 'close']) > 1e-6
    if ex:
        refp = tr.loc[x, 'close'] - tr.loc[x, 'change']
        exs.append((str(x.date()), round(re_ / (tr.loc[x, 'close'] / refp) - 1, 8), round(re_ / rt - 1, 6)))
    elif abs(re_ - rt) > F.RATIO_TOL:
        bad.append((str(x.date()), f'{re_ - rt:+.2e}'))
rec('S03', '官方含息序列（資料組延伸來源）2025-01～2026-12-04：非除權息日日報酬＝tsd 收盤比（1e-9）', '0 日不符', f'{len(win) - 1} 日中不符 {len(bad)}',
    bool(bad), f'不符 {bad[:8]}')
rec('S04', '除權息日：官方含息日報酬÷（close_x／參考價）−1（D1 只要求 ≤10%）', '真實偏差遠小於 10%', f'{len(exs)} 個除權息／分割日；最大 |偏差| {max(abs(e[1]) for e in exs):.2e}',
    max(abs(e[1]) for e in exs) > 0.01, f'（日期, 對參考價偏差, 對收盤比偏差）={exs}')
# ---------------------------------------------------------------- 真實延伸檔：凍結檔逐字＋官方序列 11-23 起（12-31 實際交付格式）
fz_raw = F.E50_REF.read_bytes()
ext = off[off.index > fz.index[-1]]
ext_raw = fz_raw + ''.join(f'{d.date()},{v!r}\n' for d, v in ext.items()).encode()
e50x = F.read_strict('ext', ['adj'], data=ext_raw)
src = F.live_tsd()
try:
    m1 = F.e50_ref_check(e50x, F.read_strict('ref', ['adj'], data=fz_raw), ext_raw, fz_raw)
    m2 = F.e50_fwd_check(e50x, fz.index[-1], src)
    rec('S05', '真實延伸含息檔（凍結檔逐字＋官方序列 2026-11-23～12-04 repr）過 N2／D13／D1', '通過', '通過', False, f'{m1}｜{m2}')
except Exception as e:
    rec('S05', '真實延伸含息檔過 N2／D13／D1', '通過', f'{type(e).__name__}', True, str(e)[:600])
# 官方序列若以 10 位小數輸出（凍結檔的格式）
ext10 = fz_raw + ''.join(f'{d.date()},{v:.10f}\n' for d, v in ext.items()).encode()
try:
    F.e50_fwd_check(F.read_strict('ext', ['adj'], data=ext10), fz.index[-1], src)
    rec('S06', '延伸列以 10 位小數（與凍結檔同格式）輸出', '通過（1e-9 容差足以容納 1e-10 捨入）', '通過', False, '')
except Exception as e:
    rec('S06', '延伸列以 10 位小數輸出', '通過', type(e).__name__, True, str(e)[:500])
# ---------------------------------------------------------------- D1 除權息日寬鬆界限（10%）的漏擋：以 2026-07-21 真實除息日為例
ref_last = pd.Timestamp('2026-06-30')
s = off.copy()
cut = s[s.index <= '2026-11-20']


def chk(series):
    df = pd.DataFrame({'adj': series})
    try:
        return 'pass', F.e50_fwd_check(df, ref_last, src)
    except F.DataError as e:
        return 'rc4', str(e)
    except F.NotReady as e:
        return 'rc2', str(e)


g0, m0 = chk(cut)
fake = cut.copy()
k = fake.index >= '2026-07-21'
fake[k] = fake[k] * 1.09
g1, m1 = chk(fake)
fake2 = cut.copy(); fake2[k] = fake2[k] / 1.0059     # 少算整筆股利（含息報酬＝價格報酬，仍 ≥ rt）
g2, m2 = chk(fake2)
fake3 = cut.copy(); fake3[k] = fake3[k] * 1.05
g3, m3 = chk(fake3)
xd = tr.loc[['2025-01-17', '2025-07-21', '2026-01-22', '2026-07-21'], ['close', 'change']]
rec('S07b', 'tsd 在除息日的 change 欄', '應為 close−參考價', f"change＝{list(xd['change'])}（4 個除息日全為 0）", True,
    'tsd 除息日 change 一律 0 → D1 的「參考價＝close−change」退化為 close，寬鬆界限實際上是 |含息日報酬−1|≤10%，與股利大小無關')
rec('S08b', 'D1 漏擋：07-21 除息日含息報酬 ×1.05（其後各列同比例放大）', '應 rc4', g3, g3 == 'pass', m3[:300])
rec('S07', 'D1 基準：官方序列 2026-07-01～11-20（含 07-21 除息）', '通過', g0, g0 != 'pass', m0[:300])
rec('S08', 'D1 漏擋：07-21 除息日含息報酬 ×1.09（其後各列同比例放大，日報酬仍＝tsd 收盤比）', '應 rc4（真實偏差 <1e-4）', g1, g1 == 'pass', m1[:300])
rec('S09', 'D1 漏擋：07-21 除息日「漏算股利」（含息報酬＝價格報酬，少 0.6%）', '應 rc4', g2, g2 == 'pass', m2[:300])


# 對環境判斷的影響：以凍結 regime_on_rows 計算 2026-07-31～11-30 各月底環境（真實 vs ×1.09 偽造）
def regime_at(series, d):
    x = series[series.index <= d].to_numpy()
    g, m, r = M.regime_on_rows(x)
    return ('bull', 'range', 'bear')[int(g[-1])], round(float(m[-1]), 2), round(float(r[-1]) * 100, 2)


full = pd.concat([fz[fz.index < '2026-06-30'], cut[cut.index >= '2026-06-30']])
fullf = pd.concat([fz[fz.index < '2026-06-30'], fake[fake.index >= '2026-06-30']])
ends = ['2026-07-31', '2026-08-31', '2026-09-30', '2026-10-30', '2026-11-20']
fullf = pd.concat([fz[fz.index < '2026-06-30'], fake3[fake3.index >= '2026-06-30']])
cmp = [(d, regime_at(full, pd.Timestamp(d)), regime_at(fullf, pd.Timestamp(d))) for d in ends]
flips = [c for c in cmp if c[1][0] != c[2][0]]
rec('S10', 'S08b（×1.05，D1 放行）的偽造對月底環境的影響（凍結 regime_on_rows）', '無環境改變才算無害', f'{len(flips)} 個月底環境改變', bool(flips), cmp)

# ---------------------------------------------------------------- 延伸列的小數位數（SPEC_v5 四-1 未規定）→ 1e-9 容差下的誤擋
for nd in (4, 6, 7, 8, 9):
    raw_n = fz_raw + ''.join(f'{d.date()},{v:.{nd}f}\n' for d, v in ext.items()).encode()
    try:
        F.e50_fwd_check(F.read_strict('ext', ['adj'], data=raw_n), fz.index[-1], src)
        g = 'pass'; msg = ''
    except F.DataError as e:
        g = 'rc4'; msg = str(e)
    rec(f'S11-{nd}', f'延伸列以 {nd} 位小數輸出（真實官方序列 11-23～12-04；SPEC_v5 四-1 未規定位數）', '通過（數值無誤，只是捨入）', g, g != 'pass', msg[:300])
with open(OUT / 'd1_data_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0])); w.writeheader(); w.writerows(RES)
print(f'完成：缺陷 {sum(r["defect"] for r in RES)}／{len(RES)}')
