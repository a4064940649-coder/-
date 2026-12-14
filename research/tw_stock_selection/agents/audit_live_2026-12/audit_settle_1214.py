#!/usr/bin/env python3
"""稽核第 2、3 項：執行日 2026-12-14 結算與網站資料（live／holdings／actions／trades／status）獨立重算。
不 import、不執行 make_list.py、monthly_rebalance.py、build_site_data.py、ledger.py、live_tr.py。

做法（依 xq_scripts/site/state/README.md 的文字規則自寫）：
- 價格：官方日 K 倉庫 HEAD 的 data/universe/daily（12/14 開盤＝成交價；每日收盤算淨值）。
- 嚴成本：成交價＝開盤 ±（半個跳動點＋每邊 0.3% 滑價），0050 只算半個跳動點；手續費 0.1425% × 0.28、最低 20 元；證交稅個股 0.3%、0050 0.1%。
- W10_70：衛星＝總資產 − 底倉 1,995 股 × 0050 價；每檔目標＝衛星 ÷ 10；剩下現金 ≥ 2 萬買 0050。
- 帳戶：持股檔口徑 × 換算倍數 f＝100 萬 ÷ 2026-11-12 開盤（持股＋現金 12,126）；各段：段內每日＝持股 × 收盤＋現金；換股日收盤用新持股。
- 帳本：移動平均成本；已實現價差＝賣出股數 ×（開盤 − 平均成本）；交易成本＝換股前開盤總值 − 換股後開盤總值。
- 網站的逐列金額：另用「各列各自四捨五入」與「最大餘數法（含現金列／現金列先四捨五入）」三種做法比對，判斷 build_site_data.py 的修正。
輸出 audit_settle_1214.json。用法：GIT_NO_LAZY_FETCH=1 python3 -I -B audit_settle_1214.py"""
import io, json, math, os, subprocess
from pathlib import Path
import pandas as pd

os.environ['GIT_NO_LAZY_FETCH'] = '1'
HERE = Path(__file__).resolve().parent
TSD = '/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/tsd'
SITE = Path('/home/user/-/xq_scripts/site')
ST = SITE / 'state'; DATA = SITE / 'data'
LISTS = HERE.parent / 's18_live_list' / 'lists'
START = '2026-11-12'; SIG = '2026-12-11'; EXE = '2026-12-14'
FEE, TAXS, TAXE, SLIP, MINF = 0.001425 * 0.28, 0.003, 0.001, 0.003, 20.0
res = {'checks': []}


def chk(item, site, mine, ok, src='', note=''):
    d = None
    if isinstance(site, (int, float)) and isinstance(mine, (int, float)) and not isinstance(site, bool):
        d = round(mine - site, 6)
    res['checks'].append(dict(item=item, site=site, recomputed=mine, diff=d, verdict='一致' if ok else '不一致', source=src, note=note))


def near(a, b, tol=1):
    return a is not None and b is not None and abs(a - b) <= tol + 1e-9


def git(*a, inp=None):
    return subprocess.run(['git', '-c', 'gc.auto=0', '-C', TSD, *a], input=inp, capture_output=True, check=True).stdout


tree = {}
for line in git('ls-tree', 'HEAD', 'data/universe/daily/').decode().split('\n'):
    if line.endswith('.csv'):
        m, p = line.split('\t'); tree[p.rsplit('/', 1)[1][:10]] = m.split()[2]
DAYS = sorted(tree)
period = [d for d in DAYS if START <= d <= EXE]
CODES = ['3311', '4938', '2480', '1802', '6614', '0050']
PX = {}
for d in period:
    df = pd.read_csv(io.BytesIO(git('cat-file', 'blob', tree[d])), dtype={'stock_id': str})
    df = df[df['stock_id'].isin(CODES)].drop_duplicates('stock_id', keep='last').set_index('stock_id')
    PX[d] = {c: dict(open=float(df.loc[c, 'open']), close=float(df.loc[c, 'close']), change=float(df.loc[c, 'change'])) for c in CODES if c in df.index}
res['period_days'] = period


def tk(p):
    return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1.0 if p < 1000 else 5.0


def etk(p):
    return 0.01 if p < 50 else 0.05


def rd(path):
    return {r['代號']: float(r['股數']) for r in pd.read_csv(path, dtype={'代號': str}).to_dict('records')}


def rcash(path):
    return float([l for l in open(path, encoding='utf-8') if l.strip() and not l.startswith('#')][0])


H11 = rd(ST / 'holdings_after_2026-11.csv'); C11 = rcash(ST / 'cash_after_2026-11.txt')
H12 = rd(ST / 'holdings_after_2026-12.csv'); C12 = rcash(ST / 'cash_after_2026-12.txt')
RB = json.load(open(ST / 'rebalance_2026-12.json', encoding='utf-8'))
SEG = pd.read_csv(ST / 'segments.csv', dtype=str)

# ---------------------------------------------------------------- 第 2 項：12/14 開盤結算
o = {c: PX[EXE][c]['open'] for c in CODES}
prevc = {c: PX[SIG][c]['close'] for c in CODES}
lim = {}
for c in CODES:
    r = prevc[c]; up = r * 1.1; dn = r * 0.9
    t_up = etk(up) if c == '0050' else tk(up); t_dn = etk(dn) if c == '0050' else tk(dn)
    lim[c] = dict(ref=r, limit_up=round(math.floor(up / t_up + 1e-9) * t_up, 2), limit_down=round(math.ceil(dn / t_dn - 1e-9) * t_dn, 2), open=o[c])
    lim[c]['at_limit'] = o[c] >= lim[c]['limit_up'] - 1e-9 or o[c] <= lim[c]['limit_down'] + 1e-9
res['exec_open_limits'] = lim
chk('12/14 開盤沒有漲跌停（賣出 4 檔、買進 6614、0050）', 0, sum(v['at_limit'] for v in lim.values()), not any(v['at_limit'] for v in lim.values()), '官方日 K')

sells = {c: H11[c] for c in ('3311', '4938', '2480', '1802')}
base = 1995.0; p50 = o['0050']; e50sh = H11['0050']
cost_rows = []; proceeds = {}
for c, s in sells.items():
    p = o[c]; gross = s * p; slip_amt = gross * (0.5 * tk(p) / p + SLIP); g = gross - slip_amt
    fee = max(MINF, g * FEE); tax = g * TAXS
    proceeds[c] = g - fee - tax
    cost_rows.append(dict(code=c, side='賣出', shares=s, open=p, value=gross, slip=slip_amt, fee=fee, tax=tax, net=proceeds[c]))
cash1 = C11 + sum(proceeds.values())
eq = cash1 + e50sh * p50
sat = eq - base * p50; frac = sat / eq
assert abs(frac - 0.7) <= 0.1
unit = sat / 10
e50liq = e50sh * p50 * (1 - 0.5 * etk(p50) / p50) * (1 - FEE - TAXE) - MINF
p = o['6614']; pp = p * (1 + 0.5 * tk(p) / p + SLIP)
sh = int(min(unit, cash1 + e50liq) / (pp * (1 + FEE)))
fee_b = max(MINF, sh * pp * FEE)
while sh * pp + fee_b > cash1 + e50liq:
    sh -= 1; fee_b = max(MINF, sh * pp * FEE)
assert sh * p >= 0.5 * unit
buy_cost = sh * pp + fee_b
cost_rows.append(dict(code='6614', side='買進', shares=sh, open=p, value=sh * p, slip=sh * (pp - p), fee=fee_b, tax=0.0, net=-buy_cost))
av = cash1 - buy_cost
add = int((av - max(MINF, av * FEE)) / (p50 * (1 + 0.5 * etk(p50) / p50) * (1 + FEE)))
fee50 = max(MINF, add * p50 * FEE)
left = av - add * p50 * (1 + 0.5 * etk(p50) / p50) - fee50
cost_rows.append(dict(code='0050', side='買進', shares=add, open=p50, value=add * p50, slip=add * 0.5 * etk(p50), fee=fee50, tax=0.0, net=-(add * p50 + add * 0.5 * etk(p50) + fee50)))
tc = sum(r['slip'] + r['fee'] + r['tax'] for r in cost_rows)
val_before = sum(H11[c] * o[c] for c in H11) + C11
val_after_exact = sh * o['6614'] + (e50sh + add) * p50 + left
val_after_file = sh * o['6614'] + (e50sh + add) * p50 + C12
turnover = sum(r['value'] for r in cost_rows)
res['settle'] = dict(open=o, proceeds=proceeds, cash_after_sells=cash1, equity=eq, satellite_frac=frac, unit=unit, buy_6614=sh, buy_cost=buy_cost,
                     e50_add=add, e50_after=e50sh + add, cash_left=left, cost_rows=cost_rows, trade_cost=tc, value_before=val_before,
                     value_after_exact=val_after_exact, value_after_cashfile=val_after_file, turnover=turnover)
chk('換股前開盤總值', RB['換股前開盤總值'], round(val_before, 2), near(RB['換股前開盤總值'], val_before, 0.01), 'rebalance_2026-12.json')
for c in sells:
    s0 = next(x for x in RB['plan']['sells'] if x['code'] == c)
    chk(f'賣出 {c} {sells[c]:.0f} 股 × 開盤 {o[c]} 實得', round(s0['est_proceeds'], 2), round(proceeds[c], 2), near(s0['est_proceeds'], proceeds[c], 0.01), 'rebalance plan.sells')
    chk(f'賣出 {c} 成交價＝12/14 開盤', s0['close'], o[c], s0['close'] == o[c], 'rebalance plan.sells')
chk('每檔目標（12/14 開盤淨值）', round(RB['plan']['unit'], 2), round(unit, 2), near(RB['plan']['unit'], unit, 0.01), 'rebalance plan.unit')
chk('衛星占比 %（60～80% 內不動底倉）', round(RB['plan']['band']['satellite_frac'] * 100, 3), round(frac * 100, 3), abs(RB['plan']['band']['satellite_frac'] - frac) < 1e-6, 'rebalance plan.band')
chk('6614 買進股數', H12['6614'], sh, H12['6614'] == sh, 'holdings_after_2026-12.csv')
chk('6614 買進含成本金額', round(RB['plan']['buys'][0]['est_cost'], 2), round(buy_cost, 2), near(RB['plan']['buys'][0]['est_cost'], buy_cost, 0.01), 'rebalance plan.buys')
chk('0050 加買股數', RB['plan']['e50']['shares_after'] - RB['plan']['e50']['shares_before'], add, RB['plan']['e50']['shares_after'] - RB['plan']['e50']['shares_before'] == add, 'rebalance plan.e50')
chk('0050 換股後股數', H12['0050'], e50sh + add, H12['0050'] == e50sh + add, 'holdings_after_2026-12.csv')
chk('換股後現金', C12, round(left, 2), near(C12, left, 0.01), 'cash_after_2026-12.txt', f'json 未四捨五入 {RB["換股後"]["現金"]:.4f}')
chk('換股後開盤總值', RB['換股後開盤總值'], round(val_after_file, 2), near(RB['換股後開盤總值'], val_after_file, 0.01), 'rebalance_2026-12.json')
chk('交易成本（嚴成本逐筆加總）', round(RB['交易成本'], 2), round(tc, 2), near(RB['交易成本'], tc, 0.01), 'rebalance_2026-12.json（＝換股前 − 換股後開盤總值）',
    f'逐筆＝滑價＋半檔 {sum(r["slip"] for r in cost_rows):.2f}、手續費 {sum(r["fee"] for r in cost_rows):.2f}、證交稅 {sum(r["tax"] for r in cost_rows):.2f}；'
    f'換股前 − 換股後（現金用 146.23）＝{val_before - val_after_file:.2f}')
chk('成交金額合計', RB['成交金額合計'], round(turnover, 2), near(RB['成交金額合計'], turnover, 0.01), 'rebalance_2026-12.json')
chk('期間現金股利', RB['換股前']['其中期間現金股利'], 0.0, RB['換股前']['其中期間現金股利'] == 0, 'rebalance_2026-12.json', '見 audit_list_1211.json：持股與 0050 在 11/12～12/14 沒有事件')
last_seg = SEG.iloc[-1].to_dict()
chk('segments.csv 新增列', f"{last_seg['月份']},{last_seg['生效日']},{last_seg['持股檔']},{last_seg['現金檔']},{float(last_seg['底倉股數']):g}",
    f'2026-12,{EXE},holdings_after_2026-12.csv,cash_after_2026-12.txt,{base:g}',
    last_seg['月份'] == '2026-12' and last_seg['生效日'] == EXE and float(last_seg['底倉股數']) == base, 'segments.csv')

# ---------------------------------------------------------------- 第 3 項：live.json
f = 1e6 / (sum(H11[c] * PX[START][c]['open'] for c in H11) + C11)
res['f'] = f; res['start_open_value'] = sum(H11[c] * PX[START][c]['open'] for c in H11) + C11
live_mine = []
for d in period:
    h, cash = (H12, C12) if d >= EXE else (H11, C11)
    nav = sum(h[c] * PX[d][c]['close'] for c in h) + cash
    live_mine.append(dict(date=d, nav_raw=nav, strat=round(nav * f), e50=round(1e6 * PX[d]['0050']['close'] / PX[START]['0050']['open'])))
LV = json.load(open(DATA / 'live.json', encoding='utf-8'))['rows']
mx = max(abs(a['策略'] - b['strat']) for a, b in zip(LV, live_mine)); mx50 = max(abs(a['0050'] - b['e50']) for a, b in zip(LV, live_mine))
chk('live.json 天數與日期', len(LV), len(live_mine), [a['日期'] for a in LV] == [b['date'] for b in live_mine], 'live.json')
chk('live.json 每日策略淨值最大差（元）', 0, mx, mx <= 1, 'live.json')
chk('live.json 每日 0050 最大差（元）', 0, mx50, mx50 <= 1, 'live.json')
chk('live.json 最後一筆 2026-12-14 策略', LV[-1]['策略'], live_mine[-1]['strat'], near(LV[-1]['策略'], live_mine[-1]['strat']), 'live.json', f"未四捨五入 {live_mine[-1]['nav_raw'] * f:.3f}")
chk('live.json 最後一筆 2026-12-14 0050', LV[-1]['0050'], live_mine[-1]['e50'], near(LV[-1]['0050'], live_mine[-1]['e50']), 'live.json')
res['live'] = live_mine
# 換股日連續性：12/14 開盤前後
res['switch_values_f'] = dict(before=val_before * f, after=val_after_file * f, cost=(val_before - val_after_file) * f)

# ---------------------------------------------------------------- 帳本
cb = {'6614': H12['6614'] * o['6614'], '0050': H11['0050'] * PX[START]['0050']['open'] + add * p50}
avg = {k: cb[k] / H12[k] for k in cb}
gross = {c: s * (o[c] - PX[START][c]['open']) for c, s in sells.items()}
costs = val_before - val_after_file
real_raw = sum(gross.values()) - costs
total_raw = live_mine[-1]['nav_raw']; total_i = round(total_raw * f)
res['ledger'] = dict(cost_basis=cb, avg_cost=avg, gross=gross, real_gross=sum(gross.values()), costs=costs, real_raw=real_raw,
                     real_f=real_raw * f, total_f=total_raw * f)


def lrm(vals, total):
    fl = [math.floor(v) for v in vals]; left = int(total) - sum(fl)
    if not 0 <= left <= len(vals):
        return None
    for i in sorted(range(len(vals)), key=lambda i: -(vals[i] - fl[i]))[:left]:
        fl[i] += 1
    return fl


REAL_i = round(real_raw * f)
codes_h = ['6614', '0050']
cost_x = [cb[k] * f for k in codes_h] + [C12 * f]
mv_x = [H12[k] * PX[EXE][k]['close'] * f for k in codes_h] + [C12 * f]
old_cost = lrm(cost_x, 1e6 + REAL_i); old_mv = lrm(mv_x, total_i)
ci_ = round(C12 * f)
new_cost = lrm(cost_x[:-1], 1e6 + REAL_i - ci_) + [ci_]; new_mv = lrm(mv_x[:-1], total_i - ci_) + [ci_]
naive_cost = [round(v) for v in cost_x]; naive_mv = [round(v) for v in mv_x]
res['alloc'] = dict(exact_cost=cost_x, exact_mv=mv_x, target_cost=1e6 + REAL_i, target_mv=total_i,
                    old_cost=old_cost, old_mv=old_mv, old_cash_diff=old_mv[-1] - old_cost[-1],
                    new_cost=new_cost, new_mv=new_mv, naive_cost=naive_cost, naive_mv=naive_mv,
                    naive_sums=(sum(naive_cost), sum(naive_mv)),
                    new_max_dev_from_exact=max(max(abs(a - b) for a, b in zip(new_cost, cost_x)), max(abs(a - b) for a, b in zip(new_mv, mv_x))))
HJ = json.load(open(DATA / 'holdings.json', encoding='utf-8'))['rows']
hr = {r['代號']: r for r in HJ}
for i, k in enumerate(codes_h + ['現金']):
    r = hr[k]
    chk(f'holdings {k} 成本金額', r['成本金額'], new_cost[i], r['成本金額'] == new_cost[i], 'holdings.json', f'未四捨五入 {cost_x[i]:.3f}')
    chk(f'holdings {k} 最新市值', r['最新市值'], new_mv[i], r['最新市值'] == new_mv[i], 'holdings.json', f'未四捨五入 {mv_x[i]:.3f}')
for k in codes_h:
    r = hr[k]; cl = PX[EXE][k]['close']
    chk(f'holdings {k} 股數／帳戶股數', f"{r['股數']:g}／{r['帳戶股數']}", f"{H12[k]:g}／{round(H12[k] * f)}", r['股數'] == H12[k] and r['帳戶股數'] == round(H12[k] * f), 'holdings.json')
    chk(f'holdings {k} 起始價（平均成本）', r['起始價'], round(avg[k], 4), abs(r['起始價'] - avg[k]) < 5e-5, 'holdings.json')
    chk(f'holdings {k} 最新收盤', r['最新收盤'], cl, r['最新收盤'] == cl, 'holdings.json')
    chk(f'holdings {k} 本月以來%（對 12/14 開盤）', r['本月以來%'], round((cl / o[k] - 1) * 100, 2), abs(r['本月以來%'] - round((cl / o[k] - 1) * 100, 2)) < 1e-9, 'holdings.json')
    chk(f'holdings {k} 損益%（對平均成本）', r['損益%'], round((H12[k] * cl / cb[k] - 1) * 100, 2), abs(r['損益%'] - round((H12[k] * cl / cb[k] - 1) * 100, 2)) < 1e-9, 'holdings.json')
    chk(f'holdings {k} 損益金額＝市值 − 成本', r['損益金額'], r['最新市值'] - r['成本金額'], r['損益金額'] == r['最新市值'] - r['成本金額'], 'holdings.json',
        f'未四捨五入 {mv_x[codes_h.index(k)] - cost_x[codes_h.index(k)]:.3f}')
    chk(f'holdings {k} 占總資產%', r['占總資產%'], round(H12[k] * cl * f / (total_raw * f) * 100, 2), abs(r['占總資產%'] - round(H12[k] * cl / total_raw * 100, 2)) < 1e-9, 'holdings.json')
tot = hr['合計']; rl = hr['已實現']
chk('holdings 合計 最新市值＝live 最後一筆', tot['最新市值'], live_mine[-1]['strat'], tot['最新市值'] == live_mine[-1]['strat'] == LV[-1]['策略'], 'holdings.json')
chk('holdings 個股＋0050＋現金市值＝合計', tot['最新市值'], sum(hr[k]['最新市值'] for k in codes_h + ['現金']), tot['最新市值'] == sum(hr[k]['最新市值'] for k in codes_h + ['現金']), 'holdings.json')
chk('holdings 已實現列', rl['損益金額'], REAL_i, rl['損益金額'] == REAL_i, 'holdings.json', f'未四捨五入 {real_raw * f:.3f}（價差 {sum(gross.values()) * f:.3f}、交易成本 {costs * f:.3f}）')
chk('holdings 已實現%', rl['損益%'], round(REAL_i / 1e4, 2), abs(rl['損益%'] - round(REAL_i / 1e4, 2)) < 1e-9, 'holdings.json')
s_cost = sum(hr[k]['成本金額'] for k in codes_h + ['現金'])
chk('holdings 個股＋0050＋現金 成本 −（已實現）＝起始資金 1,000,000', 1000000, s_cost - rl['損益金額'], s_cost - rl['損益金額'] == 1000000, 'holdings.json',
    f'成本合計 {s_cost:,}＝1,000,000 ＋ 已實現 {rl["損益金額"]:,}（任務寫的「成本＋已實現」應理解為成本＝起始資金＋已實現）')
chk('holdings 合計 成本金額', tot['成本金額'], 1000000, tot['成本金額'] == 1000000, 'holdings.json')
pnl_sum = sum(hr[k]['損益金額'] for k in codes_h + ['現金', '已實現'])
chk('holdings 各列損益加總＝合計損益＝市值 − 100 萬', tot['損益金額'], pnl_sum, tot['損益金額'] == pnl_sum == tot['最新市值'] - 1000000, 'holdings.json')
chk('holdings 現金列 成本＝市值（沒有股利）', f"{hr['現金']['成本金額']}／{hr['現金']['最新市值']}", f'{ci_}／{ci_}', hr['現金']['成本金額'] == hr['現金']['最新市值'] == ci_, 'holdings.json',
    f'現金 {C12} × f＝{C12 * f:.3f}；修正前（最大餘數法含現金列）會是 成本 {old_cost[-1]}、市值 {old_mv[-1]}')

# ---------------------------------------------------------------- actions.json／trades.json
AJ = json.load(open(DATA / 'actions.json', encoding='utf-8'))['rows']
LS = json.load(open(LISTS / '2026-12_strategy.json', encoding='utf-8'))
sigc = {x['code']: x['close'] for x in LS['top20']}; sigc.update({x['code']: x['close'] for x in LS['plan']['sells']})
for a in AJ:
    c = a['代號']; s = a['股數']
    amt = round(s * f * o[c])
    chk(f"actions {c} {a['動作']} 成交價＝12/14 開盤", a['成交價'], o[c], a['成交價'] == o[c] and a['成交日'] == EXE, 'actions.json')
    chk(f"actions {c} 股數／帳戶股數", f"{s:g}／{a['帳戶股數']}", f"{(sells.get(c) or H12.get(c)):g}／{round((sells.get(c) or H12.get(c)) * f)}",
        s == (sells.get(c) or H12.get(c)) and a['帳戶股數'] == round(s * f), 'actions.json')
    chk(f"actions {c} 金額（未含費用）", a['金額'], amt, a['金額'] == amt, 'actions.json', f'未四捨五入 {s * f * o[c]:.3f}')
    chk(f"actions {c} 最新收盤／訊號日以來%", f"{a['最新收盤']}／{a['訊號日以來%']}", f"{PX[EXE][c]['close']}／{round((PX[EXE][c]['close'] / prevc[c] - 1) * 100, 2)}",
        a['最新收盤'] == PX[EXE][c]['close'] and abs(a['訊號日以來%'] - round((PX[EXE][c]['close'] / prevc[c] - 1) * 100, 2)) < 1e-9 and a['訊號日收盤'] == prevc[c], 'actions.json')
    if a['動作'] == '賣出':
        p0 = PX[START][c]['open']; cm = round(s * p0 * f)
        chk(f"actions {c} 買進成本／成本金額", f"{a['買進成本']}／{a['成本金額']}", f'{p0}／{cm}', a['買進成本'] == p0 and a['成本金額'] == cm, 'actions.json')
        chk(f"actions {c} 已實現損益（＝金額 − 成本金額）", a['已實現損益'], amt - cm, a['已實現損益'] == amt - cm, 'actions.json', f'未四捨五入 {gross[c] * f:.3f}')
        chk(f"actions {c} 已實現損益%", a['已實現損益%'], round((o[c] / p0 - 1) * 100, 2), abs(a['已實現損益%'] - round((o[c] / p0 - 1) * 100, 2)) < 1e-9, 'actions.json')
TJ = json.load(open(DATA / 'trades.json', encoding='utf-8'))['rows']
t1 = [t for t in TJ if t['換股序'] == 1]
t50 = next(t for t in t1 if t['代號'] == '0050')
chk('trades 0050 買進 2,286 股 金額', t50['金額'], round(add * f * p50), t50['股數'] == add and t50['金額'] == round(add * f * p50), 'trades.json')
tco = next(t for t in t1 if t['動作'] == '交易成本')
chk('trades 交易成本（100 萬口徑）', tco['金額'], round(costs * f), tco['金額'] == round(costs * f), 'trades.json', f'未四捨五入 {costs * f:.3f}')
rsum = sum(t['已實現損益'] for t in t1 if t['已實現損益'] is not None)
chk('trades 已實現損益欄加總＝持股表已實現列', rl['損益金額'], rsum, rsum == rl['損益金額'], 'trades.json')
t0 = [t for t in TJ if t['換股序'] == 0]
chk('trades 起始 5 列（11/12 開盤、股數）', ','.join(f"{t['代號']}:{t['股數']:g}@{t['成交價']}" for t in t0),
    ','.join(f"{c}:{H11[c]:g}@{PX[START][c]['open']}" for c in [t['代號'] for t in t0]),
    all(t['股數'] == H11[t['代號']] and t['成交價'] == PX[START][t['代號']]['open'] for t in t0) and len(t0) == 5, 'trades.json')

# ---------------------------------------------------------------- status.json
S = json.load(open(DATA / 'status.json', encoding='utf-8'))['rows'][0]
e50nav = live_mine[-1]['e50']
exp = {'目前總資產': total_i, '累計損益金額': total_i - 1000000, '累計損益%': round((total_i / 1e6 - 1) * 100, 2), '個股市值合計': new_mv[0], '0050市值': new_mv[1],
       '現金': ci_, '同期只買0050總資產': e50nav, '同期只買0050損益%': round((e50nav / 1e6 - 1) * 100, 2),
       '領先0050_個百分點': round((total_i - e50nav) / 1e4, 2), '帳戶換算倍數': round(f, 6), '持股檔起始日開盤總值': round(res['start_open_value'], 1),
       '換股次數': 1, '最近換股日': EXE, '累計已實現損益': REAL_i, '累計已實現價差': round(sum(gross.values()) * f), '換股前已領現金股利': 0,
       '累計交易成本': round(costs * f), '目前持股損益': (new_mv[0] - new_cost[0]) + (new_mv[1] - new_cost[1]),
       '本月以來損益金額': round((total_raw - val_after_file) * f), '本月訊號日': SIG, '本月執行日': EXE, '營收月份': '2026-11', '資料最後一天': EXE}
for k, v in exp.items():
    sv = S.get(k)
    ok = (sv == v) if isinstance(v, str) else (sv is not None and abs(sv - v) <= (0.0051 if isinstance(v, float) and abs(v) < 100 else 1))
    chk(f'status {k}', sv, v, ok, 'status.json')
res['status_notes'] = dict(下次訊號日=S.get('下次訊號日'), 下次執行日=S.get('下次執行日'), note='2027-01 日期是只扣週末的預估（make_list 的 est_signal_day），2027-01 尚無日 K，非本次稽核範圍')

json.dump(res, open(HERE / 'audit_settle_1214.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
bad = [c for c in res['checks'] if c['verdict'] != '一致']
print('檢查', len(res['checks']), '不一致', len(bad))
for c in bad:
    print(' ✗', c['item'], '| 網站', c['site'], '| 重算', c['recomputed'], '|', c['note'])
print(json.dumps(res['alloc'], ensure_ascii=False))
