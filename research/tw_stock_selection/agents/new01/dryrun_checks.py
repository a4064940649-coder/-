#!/usr/bin/env python3
"""NEW-01 引擎不變式檢查（CHECKLIST A2c：只用合成資料；不讀任何真實可轉債、0050、SURGE、利率檔）。python3 -I -B dryrun_checks.py
兩種合成資料：(a) cblib.make_synth 隨機 90 檔；(b) 本檔手工小面板（數字可手算）。結果印出並寫 dry/dryrun_checks_log.txt（追加）。"""
import sys, math, time
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cblib as S

ok = {}
out = HERE / 'dry'; out.mkdir(exist_ok=True)


def hand_panel(n=80, price=None, opn=None, units=None, trade=None, life_end=None, extra=None):
    """一檔手工債 X0001（第 0～n−1 日），可覆寫價格、開盤、成交單位、是否成交；extra＝其他列。"""
    IDX = pd.bdate_range('2007-11-01', periods=n + 60)
    end = n if life_end is None else life_end
    rows = []
    for t in range(end):
        c = 100.0 if price is None else price[t]
        o = c if opn is None else opn[t]
        u = 1000.0 if units is None else units[t]
        tr = True if trade is None else trade[t]
        rows.append((IDX[t], 'X0001', c if tr else np.nan, o if tr else np.nan, u if tr else np.nan, c, round(c * 1.1, 2), round(c * 0.9, 2)))
    # 一檔永遠不符合條件、活到最後的填充債，讓交易日曆延伸
    for t in range(n + 60):
        rows.append((IDX[t], 'Z0001', 150.0, 150.0, 5.0, 150.0, 165.0, 135.0))
    if extra:
        rows += extra
    d = pd.DataFrame(rows, columns=['date', 'cb_id', 'close', 'open', 'units', 'next_ref', 'next_limit_up', 'next_limit_down'])
    D = S.finish_panel(S.build_panel(d, end=IDX[-1]))
    TT = len(D['IDX'])
    D['RATE'] = np.zeros(TT); D['E50C'] = np.full(TT, 50.0)
    return D


def jx(D, cid='X0001'):
    return int(np.flatnonzero(D['CBID'] == cid)[0])


T0 = 0  # 手工面板帳戶起點 t_start
# ---------------------------------------------------------------- (b) 手工面板
n = 80
px = np.full(n, 110.0); px[25] = 100.0; px[26:31] = 102.0; px[31] = 125.0; px[32:] = 126.0
D = hand_panel(n, price=px)
j = jx(D)
nav, lg, st, inv = S.simulate_cb(D, 101.0, 120.0, cost='zero', slots=1, t_start=T0, capital=1e6)
r = lg.iloc[0]
ok['手工：訊號日 25 → 第 26 日開盤買'] = int(r['ent_t']) == 26 and int(r['sig_t']) == 25
q = int(1e6 / (102.0 * 1000))
ok['手工：零成本單位＝無條件捨去(本金÷開盤價÷1000)'] = int(r['units']) == q
ok['手工：收盤 ≥ 停利 120（第 31 日）→ 第 32 日開盤賣'] = r['why'] == 'tp' and int(r['exit_t']) == 32
ok['手工：零成本損益＝單位×(賣價−買價)×1000'] = abs(r['pnl'] - q * (126.0 - 102.0) * 1000) < 1e-6
ok['手工：期末淨值＝本金＋損益（無利息）'] = abs(nav.iloc[-1] - (1e6 + r['pnl'])) < 1e-6
ok['手工：只交易一次（賣出後價格超出上限不再買）'] = len(lg) == 1
# 嚴成本手算
nav_s, lg_s, st_s, _ = S.simulate_cb(D, 101.0, 120.0, cost='strict', slots=1, t_start=T0, capital=1e6)
rs = lg_s.iloc[0]
sl_b = 0.5 * 0.05 / 102.0 + S.XSLIP_CB; pxb = 102.0 * (1 + sl_b)
qs = int(1e6 / (pxb * 1000 * (1 + S.FEE)))
cst = qs * pxb * 1000; cst += max(S.MINFEE, cst * S.FEE)
sl_s = 0.5 * 0.05 / 126.0 + S.XSLIP_CB
g = qs * 126.0 * 1000 * (1 - sl_s); net = g - max(S.MINFEE, g * S.FEE) - g * S.TAX_CB
ok['手工：嚴成本買進成本＝手算'] = abs(rs['cost'] - cst) < 1e-6 and int(rs['units']) == qs
ok['手工：嚴成本賣出淨額＝手算'] = abs(rs['proceeds'] - net) < 1e-6
nav_2, lg_2, st_2, _ = S.simulate_cb(D, 101.0, 120.0, cost='x2', slots=1, t_start=T0, capital=1e6)
ok['手工：成本單調（零 ≥ 嚴 ≥ ×2）'] = nav.iloc[-1] >= nav_s.iloc[-1] >= nav_2.iloc[-1]
ok['手工：成本×2 的費用約為嚴成本 2 倍'] = abs((st_2['fee'] + st_2['tax'] + st_2['slip']) / (st_s['fee'] + st_s['tax'] + st_s['slip']) - 2) < 0.05
# 開盤漲停不買：第 26 日開盤 ≥ 前一列（第 25 日）next_limit_up＝110 → 改第 27 日買
px2 = px.copy(); px2[26:31] = 100.0
op = px2.copy(); op[26] = 110.0
D2 = hand_panel(n, price=px2, opn=op)
nav2, lg2, st2, _ = S.simulate_cb(D2, 101.0, 120.0, cost='zero', slots=1, t_start=T0, capital=1e6)
ok['手工：開盤 ≥ 前一列漲停價不買，次日再買'] = st2['blk_limup'] >= 1 and int(lg2.iloc[0]['ent_t']) == 27
# 成交量上限：第 26 日只成交 20 單位 → 最多買 4（本金可買 9）
un = np.full(n, 1000.0); un[26] = 20.0
D3 = hand_panel(n, price=px, units=un)
nav3, lg3, st3, _ = S.simulate_cb(D3, 101.0, 120.0, cost='zero', slots=1, t_start=T0, capital=1e6)
ok['手工：買進單位 ≤ 當日成交單位×20%'] = int(lg3.iloc[0]['units']) == 4 and st3['n_buy_partial'] == 1
# 賣出成交量上限：第 32 日成交 20 單位 → 當日最多賣 4，其餘延後
un4 = np.full(n, 1000.0); un4[32] = 20.0
D4 = hand_panel(n, price=px, units=un4)
nav4, lg4, st4, _ = S.simulate_cb(D4, 101.0, 120.0, cost='zero', slots=1, t_start=T0, capital=1e6)
ok['手工：賣出單位 ≤ 當日成交單位×20%，餘量次日賣'] = st4['sell_partial_cap'] == 1 and int(lg4.iloc[0]['exit_t']) == 33 and \
    abs(lg4.iloc[0]['pnl'] - (4 * (126 - 102) + (q - 4) * (126 - 102)) * 1000) < 1e-6
# 賣出日無成交延後
trd = np.ones(n, bool); trd[32] = False
D5 = hand_panel(n, price=px, trade=trd)
nav5, lg5, st5, _ = S.simulate_cb(D5, 101.0, 120.0, cost='zero', slots=1, t_start=T0, capital=1e6)
ok['手工：出場日無成交 → 延後到下一個有成交日'] = int(lg5.iloc[0]['exit_t']) == 33 and st5['sell_defer_notrade'] >= 1
# 賣出日開盤 ≤ 前一列跌停價延後
op6 = px.copy(); op6[32] = 125.0 * 0.9
D6 = hand_panel(n, price=px, opn=op6)
nav6, lg6, st6, _ = S.simulate_cb(D6, 101.0, 120.0, cost='zero', slots=1, t_start=T0, capital=1e6)
ok['手工：開盤 ≤ 前一列跌停價延後賣'] = st6['sell_defer_limdn'] == 1 and int(lg6.iloc[0]['exit_t']) == 33
# 停損：第 35 日收盤 79 → 第 36 日開盤賣（不停利格）
px7 = np.full(n, 110.0); px7[25] = 100.0; px7[26:35] = 100.0; px7[35] = 79.0; px7[36:] = 78.0
D7 = hand_panel(n, price=px7)
nav7, lg7, st7, _ = S.simulate_cb(D7, 101.0, None, cost='zero', slots=1, t_start=T0, capital=1e6)
ok['手工：收盤 < 80 → 次日開盤停損'] = lg7.iloc[0]['why'] == 'stop' and int(lg7.iloc[0]['exit_t']) == 36
# 下櫃結清：生命段到第 45 日（最後一列 44），不停利格 → 第 45 日開盤以最後收盤結清
px8 = np.full(n, 110.0); px8[25:] = 100.0; px8[40:45] = 103.0
D8 = hand_panel(n, price=px8, life_end=45)
nav8, lg8, st8, _ = S.simulate_cb(D8, 101.0, None, cost='zero', slots=1, t_start=T0, capital=1e6)
r8 = lg8.iloc[0]
ok['手工：下櫃次日以最後收盤結清（零成本）'] = r8['why'] == 'settle' and int(r8['exit_t']) == 45 and abs(r8['proceeds'] - r8['units'] * 103.0 * 1000) < 1e-6
nav8b, lg8b, _, _ = S.simulate_cb(D8, 101.0, None, cost='zero', slots=1, t_start=T0, capital=1e6, settle_mult=0.9)
ok['手工：結清打 9 折（D1）'] = abs(lg8b.iloc[0]['proceeds'] - 0.9 * r8['units'] * 103.0 * 1000) < 1e-6
# 年齡與流動性：第 10 日價格 100，但生命段第 11 列 → 不可進場
px9 = np.full(n, 110.0); px9[10] = 100.0
D9 = hand_panel(n, price=px9)
_, lg9, _, _ = S.simulate_cb(D9, 101.0, None, cost='zero', slots=1, t_start=T0, capital=1e6)
ok['手工：生命段未滿 20 列不進場'] = len(lg9) == 0
un10 = np.full(n, 3.0)   # 近 20 日單位合計 60 < 100
D10 = hand_panel(n, price=px, units=un10)
_, lg10, _, _ = S.simulate_cb(D10, 101.0, 120.0, cost='zero', slots=1, t_start=T0, capital=1e6)
ok['手工：近 20 日成交單位 < 100 不進場'] = len(lg10) == 0
trd11 = np.zeros(n, bool); trd11[::4] = True; trd11[25] = True; trd11[26] = True   # 近 20 日成交日 < 8
D11 = hand_panel(n, price=px, trade=trd11)
_, lg11, _, _ = S.simulate_cb(D11, 101.0, 120.0, cost='zero', slots=1, t_start=T0, capital=1e6)
ok['手工：近 20 日成交日 < 8 不進場'] = len(lg11) == 0
# 現金利息
D12 = hand_panel(n, price=np.full(n, 110.0)); D12['RATE'] = np.full(len(D12['IDX']), 0.0001)
nav12, lg12, st12, _ = S.simulate_cb(D12, 101.0, None, cost='zero', slots=1, t_start=T0, capital=1e6)
ok['手工：無交易時淨值＝本金×Π(1＋日利率)'] = len(lg12) == 0 and abs(nav12.iloc[-1] - 1e6 * 1.0001 ** (len(nav12) - 1)) < 1e-4
nav12b, *_ = S.simulate_cb(D12, 101.0, None, cost='zero', slots=1, t_start=T0, capital=1e6, idle_rate=False)
ok['手工：閒置 0 利率（D2）時淨值不變'] = abs(nav12b.iloc[-1] - 1e6) < 1e-9
# 比較基準：0050 平盤、利率 r → 基準＝0.3＋0.7×複利（每月再平衡回 30/70）
bm = S.bench_mix(D12, t_start=T0, capital=1e6)
vv = 1e6; ve = 3e5; vc = 7e5; mon = D12['IDX'].to_period('M')
for t in range(1, len(D12['IDX'])):
    vc *= 1.0001; vv = ve + vc
    if mon[t] != mon[t - 1]:
        ve, vc = vv * 0.3, vv * 0.7
ok['手工：30/70 月再平衡基準＝手算'] = abs(bm.iloc[-1] - vv) < 1e-6
# 生命段切分：代號重複使用（相隔 > 10 交易日）→ 兩個生命段；相隔 ≤ 10 → 一個
IDXx = pd.bdate_range('2007-11-01', periods=200)
rows = [(IDXx[t], 'Y0001', 100.0, 100.0, 50.0, 100.0, 110.0, 90.0) for t in list(range(0, 30)) + list(range(36, 60)) + list(range(100, 140))]
rows += [(IDXx[t], 'Z0001', 150.0, 150.0, 5.0, 150.0, 165.0, 135.0) for t in range(200)]
dd = pd.DataFrame(rows, columns=['date', 'cb_id', 'close', 'open', 'units', 'next_ref', 'next_limit_up', 'next_limit_down'])
Dl = S.build_panel(dd, end=IDXx[-1])
ok['生命段：相隔 6 日不切、相隔 41 日切成新段'] = sorted(Dl['LIFE_ID'][Dl['CBID'] == 'Y0001'].tolist()) == ['Y0001#1', 'Y0001#2'] and \
    Dl['FIRST'][Dl['LIFE_ID'] == 'Y0001#2'][0] == 100 and Dl['LAST'][Dl['LIFE_ID'] == 'Y0001#1'][0] == 59

# ---------------------------------------------------------------- (a) 隨機合成 90 檔
DS = S.make_synth()
tS = int(np.searchsorted(DS['IDX'].values, np.datetime64(S.T_START), side='left'))
res = {}
for name, (U_hi, TP) in S.CELLS.items():
    v = {}
    for cost in ('zero', 'strict', 'x2'):
        v[cost] = S.simulate_cb(DS, U_hi, TP, cost=cost)
    res[name] = v
    ok[f'合成 {name}：成本單調（零 ≥ 嚴 ≥ ×2）'] = v['zero'][0].iloc[-1] >= v['strict'][0].iloc[-1] >= v['x2'][0].iloc[-1]
    nav, lg, st, inv = v['strict']
    ident = S.CAPITAL + st['interest'] + float(lg['pnl'].sum())
    ok[f'合成 {name}：期末淨值＝本金＋利息＋全部交易損益'] = abs(nav.iloc[-1] - ident) < 1e-3
    held = np.zeros(len(DS['IDX']), int)
    for a, b, w in zip(lg['ent_t'], lg['exit_t'], lg['why']):
        held[int(a):int(b) + (1 if w == 'open_end' else 0)] += 1
    ok[f'合成 {name}：同時持有 ≤ {S.SLOTS} 檔'] = held.max() <= S.SLOTS
    ok[f'合成 {name}：單位為正整數'] = bool((lg['units'] >= 1).all() and (lg['units'] == lg['units'].round()).all())
    sg = lg['sig_t'].to_numpy().astype(int); jj = lg['j'].to_numpy().astype(int)
    csig = DS['C'][sg, jj]
    ok[f'合成 {name}：訊號日收盤在 [95, U] 且符合年齡／流動性'] = bool(((csig >= 95 - 1e-9) & (csig <= U_hi + 1e-9)).all() and
                                                          (DS['AGE'][sg, jj] >= 20).all() and (DS['NTR20'][sg, jj] >= 8).all() and (DS['U20'][sg, jj] >= 100).all())
    ok[f'合成 {name}：進場日當天有成交、成交日＝訊號日＋1'] = bool(DS['TR'][lg['ent_t'].to_numpy().astype(int), jj].all() and (lg['ent_t'] == lg['sig_t'] + 1).all())
    if TP is not None:
        x = lg[lg['why'] == 'tp']
        ok[f'合成 {name}：停利出場前持有期間有成交收盤 ≥ TP'] = bool(len(x) > 0 and all(
            np.nanmax(DS['C'][int(e0):int(e1), int(jq)]) >= TP - 1e-9 for e0, e1, jq in zip(x['ent_t'], x['exit_t'], x['j'])))
# 無訊號（上限 < 95）＝現金複利
nav0, lg0, st0, _ = S.simulate_cb(DS, 90.0, None, cost='strict')
ok['合成：無訊號時淨值＝定存複利'] = len(lg0) == 0 and float((nav0 - S.cash_nav(DS)).abs().max()) < 1e-4
# 前視檢查：把 t* 之後的價格全部打亂，t* 以前的淨值與進場紀錄不變
ts = tS + 2500
DP = dict(DS)
rng = np.random.default_rng(99)
for k in ('C', 'O', 'P'):
    A = DS[k].copy(); A[ts + 1:] = A[ts + 1:] * rng.uniform(0.8, 1.2, A[ts + 1:].shape); DP[k] = A
DP['U'] = DS['U'].copy(); DP['U'][ts + 1:] = np.round(DS['U'][ts + 1:] * rng.uniform(0, 2, DS['U'][ts + 1:].shape))
DP = S.finish_panel({k: DP[k] for k in ('IDX', 'C', 'O', 'U', 'ROW', 'TR', 'NREF', 'NLU', 'NLD', 'FIRST', 'LAST', 'LIFE_ID', 'CBID')})
DP['RATE'] = DS['RATE']; DP['E50C'] = DS['E50C']
for name in ('P101_TP120', 'P105_HOLD'):
    U_hi, TP = S.CELLS[name]
    a = res[name]['strict']; b = S.simulate_cb(DP, U_hi, TP, cost='strict')
    na, nb = a[0], b[0]
    ea = a[1][a[1]['ent_t'] <= ts][['j', 'ent_t', 'units', 'cost']].sort_values(['ent_t', 'j']).reset_index(drop=True)
    eb = b[1][b[1]['ent_t'] <= ts][['j', 'ent_t', 'units', 'cost']].sort_values(['ent_t', 'j']).reset_index(drop=True)
    ok[f'合成 {name}：改動 t* 之後的資料，t* 以前淨值與進場不變（無前視）'] = float((na.loc[:DS['IDX'][ts]] - nb.loc[:DS['IDX'][ts]]).abs().max()) < 1e-6 and ea.equals(eb)
# 禁買遮罩：禁買期間不進場、名額遞補
nav, lg, st, inv = res['P105_TP130']['strict']
top = lg.sort_values('pnl', ascending=False).head(5)
B = np.zeros(DS['C'].shape, bool)
for jq, a, b2 in zip(top['j'], top['ent_t'], top['exit_t']):
    B[int(a) - 1:int(b2) + 1, int(jq)] = True
navb, lgb, stb, _ = S.simulate_cb(DS, 105.0, 130.0, cost='strict', ban=B)
viol = 0
for jq, a, b2 in zip(top['j'], top['ent_t'], top['exit_t']):
    viol += int(((lgb['j'] == jq) & (lgb['ent_t'] >= a) & (lgb['ent_t'] <= b2 + 1)).sum())
ok['合成：D4 禁買遮罩期間不進場'] = viol == 0 and stb['n_buy'] > 0
# 比較基準與 CB 等權指數基本性質
bm = S.bench_mix(DS); cw = S.cb_ew_index(DS)
ok['合成：基準與 CB 等權指數起點＝本金、無缺值'] = abs(bm.iloc[0] - S.CAPITAL) < 1e-9 and abs(cw.iloc[0] - S.CAPITAL) < 1e-6 and bm.notna().all() and cw.notna().all()

nf = sum(1 for v in ok.values() if not v)
lines = [f'NEW-01 dryrun_checks {time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())} UTC：{len(ok)} 項，{len(ok) - nf} 過、{nf} 不過（全部合成資料）']
lines += [f'  {"過  " if v else "FAIL"} {k}' for k, v in ok.items()]
txt = '\n'.join(lines)
print(txt)
with open(out / 'dryrun_checks_log.txt', 'a', encoding='utf-8') as f:
    f.write(txt + '\n')
sys.exit(1 if nf else 0)
