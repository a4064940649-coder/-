#!/usr/bin/env python3
"""GOV07c 確認題　每日前推進入點　第一階段　合成資料產生器（只產假資料；不讀任何真實資料檔）。
用法：python3 -I -B synth_gen.py --out <目錄> [--seed 20261220] [--profile full|simple]
產出＝一包「封存輸入」（格式見 PROGRESS.txt 第三節；由 fwd_inputs.py 組成引擎可讀的目錄）：
  PACK.json、calendar.csv
  _init/        基準包：daily/<D>.csv（D ≤ init_end）、twt49u.csv、reduce.csv、deadline_exceptions.csv、ins15_list.csv、
                etf_0050_tr.csv、taiex_twii.csv、REV_BASE.csv、MANIFEST.sha256
  days/<D>/     每日包：daily_<D>.csv、e50_row_<D>.csv（0050 當日有成交才有）、twt49u_<D>.csv／reduce_<D>.csv（當日有事件才有）、
                rev_snap_<YYYY-MM>.csv 與 .meta.json（D 是該營收月的訊號日才有）、MANIFEST.sha256
  truth/        只供測試：REV_LEDGER.csv（合成首見帳）、REV_FINAL.csv（＝基準＋首見帳全部首見值）、SCENARIOS.json（情境表）
各檔欄位與引擎實際讀取的檔相同（日 K 17 欄、TWT49U 6 欄、減資 5 欄、例外表 7 欄、名單 7 欄、0050 含息 2 欄、加權指數 5 欄、營收 5 欄）。
profile＝full：含真下市、暫停後復牌、漲停買不到、跌停賣不掉、無開盤價、成交值 5% 上限、除息、現增除權（參考價落在 ±10.1% 外）、減資復牌、
  前一日無成交、新上市、上櫃、創新板、KY、TDR、0050 停牌與分割與除息、0050 前推期無開盤價日、營收遲報／更正／為 0／缺月／同月雙市場、
  期限例外表、15 日期限名單。
profile＝simple：供獨立對照程式用——無漲跌停、無停牌下市、流動性充足、只有少數除息。
同一 seed、同一 profile 重跑，全部檔案逐位元相同。"""
import sys, json, math, gzip, hashlib, argparse, datetime as dt
from pathlib import Path
import numpy as np

FIRST_DAY, LAST_DAY, CAL_LAST = dt.date(2025, 1, 2), dt.date(2027, 8, 31), dt.date(2027, 12, 31)
INIT_END = dt.date(2026, 12, 31)                # 基準包止日；其後每個交易日一包
BASE_DAY = dt.date(2027, 1, 29)                 # 合成資料上的「基期日」
REV_FIRST = (2021, 1)                           # 合成營收第一個月
REV_BASE_LAST = (2026, 12)                      # 基準營收檔最後一個月（＝登記值；第一個快照月 2027-01）
HOLIDAYS = """2025-01-27 2025-01-28 2025-01-29 2025-01-30 2025-01-31 2025-02-28 2025-04-03 2025-04-04 2025-05-01 2025-05-30 2025-10-06 2025-10-10
2026-01-01 2026-02-16 2026-02-17 2026-02-18 2026-02-19 2026-02-20 2026-02-27 2026-04-03 2026-04-06 2026-05-01 2026-06-19 2026-09-25 2026-10-09
2027-01-01 2027-02-02 2027-02-03 2027-02-04 2027-02-05 2027-02-08 2027-02-09 2027-02-10 2027-03-01 2027-04-05 2027-04-06 2027-06-09 2027-09-15 2027-10-11
2027-12-31""".split()
E50_SUSP = [dt.date(2025, 6, d) for d in (11, 12, 13, 16, 17)]      # 0050 停牌（引擎 s19lib.SUSP 寫死的區間）
E50_SPLIT_DAY = dt.date(2025, 6, 18)
HDR = 'key,date,stock_id,name,market,open,high,low,close,volume,amount,change,limit,shares,transactions,price_basis,last_price'


def tick(p):
    for lim, t in ((10, 0.01), (50, 0.05), (100, 0.1), (500, 0.5), (1000, 1.0)):
        if p < lim:
            return t
    return 5.0


def rnd(p):
    t = tick(p)
    return round(round(p / t) * t, 2)


def limits(ref):
    u = ref * 1.10; t = tick(u); up = round(math.floor(u / t + 1e-9) * t, 2)
    d = ref * 0.90; t = tick(d); dn = round(math.ceil(d / t - 1e-9) * t, 2)
    return up, dn


def calendar(first, last):
    hol = set(HOLIDAYS); out = []; d = first
    while d <= last:
        if d.weekday() < 5 and d.isoformat() not in hol:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


def ym_add(ym, n):
    y, m = ym; k = y * 12 + (m - 1) + n
    return (k // 12, k % 12 + 1)


def ym_s(ym):
    return f'{ym[0]:04d}-{ym[1]:02d}'


def sig_index(days, ym, ext):
    """營收月 ym 的訊號日在 days 中的位置（A10：次月 10 日（或例外表延後日）起第一個交易日的下一個交易日）。產生器自己算，只用來安排情境。"""
    ny, nm = ym_add(ym, 1)
    d10 = dt.date(ny, nm, 10)
    if ym_s(ym) in ext:
        d10 = max(d10, ext[ym_s(ym)])
    k = next((i for i, d in enumerate(days) if d >= d10), len(days))
    return k + 1


def sha256_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def write(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.encode('utf-8'))


def manifest(d):
    files = sorted(x for x in d.rglob('*') if x.is_file() and x.name != 'MANIFEST.sha256')
    write(d / 'MANIFEST.sha256', ''.join(f'{sha256_file(x)}  {x.relative_to(d).as_posix()}\n' for x in files))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True); ap.add_argument('--seed', type=int, default=20261220)
    ap.add_argument('--profile', choices=('full', 'simple'), default='full')
    a = ap.parse_args()
    OUT = Path(a.out)
    if OUT.exists():
        sys.exit('輸出目錄已存在；請指定不存在的目錄')
    FULL = a.profile == 'full'
    rng = np.random.default_rng(a.seed)
    days = calendar(FIRST_DAY, LAST_DAY); T = len(days); di = {d: i for i, d in enumerate(days)}
    ext = {'2026-01': dt.date(2026, 2, 23), '2027-03': dt.date(2027, 4, 14)} if FULL else {}     # 期限例外（apply＝1）

    # ---------------- 股票清單
    pool = [c for c in range(1101, 9000, 7) if not str(c).startswith('91')]
    pick = sorted(rng.choice(len(pool), size=112, replace=False).tolist())
    codes = [str(pool[i]) for i in pick]
    reserved = {'2881', '2882', '9105', '6901', '2888', '8801', '1234', '1235'}
    codes = [c for c in codes if c not in reserved]
    twse = codes[:100]; tpex = codes[100:108]
    S = {}                                                       # code → 設定

    def add(code, market, name=None, **kw):
        S[code] = dict(market=market, name=name or f'合成{code}', p0=float(np.exp(rng.uniform(math.log(18), math.log(400)))),
                       amt=float(np.exp(rng.normal(math.log(1.2e8), 0.7))), vol=float(rng.uniform(0.012, 0.028)), rev=True,
                       first=0, last=T - 1, shares=int(rng.integers(5, 400)) * 10_000_000)
        S[code].update(kw)
    for c in twse:
        add(c, 'twse')
    for c in tpex:
        add(c, 'tpex')
    add('2881', 'twse', '合成金甲'); add('2882', 'twse', '合成金乙')            # 15 日期限名單
    if FULL:
        add('9105', 'twse', '合成存託-DR', rev=False)                           # 91 開頭（TDR）：引擎股池排除
        add('6901', 'twse', '合成新創-創', rev=False)                           # 創新板：引擎股池排除
        add('2888', 'twse', '合成控股-KY', rev=False)                           # KY：在日 K 內、營收檔沒有
        add('8801', 'twse', '合成新上市甲', first=di[dt.date(2026, 3, 16)])      # 基期前新上市
        add('1234', 'twse', '合成新上市乙', first=di[dt.date(2027, 4, 20)], amt=3e8)    # 前推期新上市（代號排在很前面：欄位插入測試）
        add('1235', 'twse', '合成早年下市', last=di[dt.date(2025, 11, 14)])      # 基期前真下市
        for c in twse[90:96]:
            S[c]['amt'] = float(rng.uniform(2e6, 6e6))                          # 流動性不足（60 日均成交值 < 1,000 萬）
        S[twse[96]]['p0'] = 6.5; S[twse[97]]['p0'] = 8.2                        # 低價股（收盤 < 10）
    else:
        for c in S:
            S[c]['amt'] = float(rng.uniform(3e8, 9e8)); S[c]['vol'] = 0.012

    # ---------------- 情境（full）：以前推期訊號月安排
    F1, F2, F3 = (2027, 1), (2027, 2), (2027, 3)
    k1, k2, k3 = (sig_index(days, m, ext) for m in (F1, F2, F3))
    drift = {c: np.zeros(T) for c in S}
    for c in S:                                                  # 隨機走勢區段
        t = 0
        while t < T:
            n = int(rng.integers(25, 70))
            drift[c][t:t + n] = rng.choice([-0.004, -0.001, 0.0, 0.001, 0.004, 0.008] if FULL else [-0.002, 0.0, 0.001, 0.003, 0.006])
            t += n
    direct = {}                                                  # (code, t) → 指令 dict
    revmul = {}                                                  # (code, 'YYYY-MM') → 營收倍數
    late = {}                                                    # (code, 'YYYY-MM') → 首見日（晚於訊號日）
    scen = {}

    def D(c, t, **kw):
        direct.setdefault((c, t), {}).update(kw)

    def want_buy(c, k, ym, boost):
        """讓 c 在訊號列 k（營收月 ym）被選上：前 28 日穩定上漲、當月營收暴增。"""
        drift[c][k - 28:k + 1] = 0.009
        for t in range(k - 28, k + 2):
            D(c, t, calm=True)
        revmul[(c, ym_s(ym))] = boost

    def want_sell(c, k, ym):
        """讓 c 在訊號列 k（營收月 ym）被標記賣出：營收驟降、訊號日前轉弱。"""
        drift[c][k - 16:k + 1] = -0.012
        for t in range(k - 16, k + 1):
            D(c, t, calm=True)
        revmul[(c, ym_s(ym))] = 0.2

    eng = [c for c in twse[:60]]                                 # 情境用股（流動性正常的上市股）
    if FULL:
        A, B, C, Dv, E, F, G, H, I, J, K, L, M = eng[3:16]
        for n, c in enumerate((A, B, C, Dv, E, F, G, H)):
            want_buy(c, k1, F1, 6.0 - 0.3 * n)
        D(A, k1 + 1, open='up'); scen[A] = dict(type='LIMUP_BUY', exec=days[k1 + 1].isoformat())
        D(B, k1 + 1, notrade=True); scen[B] = dict(type='NOOPEN_BUY', exec=days[k1 + 1].isoformat())
        for t in range(k1 + 9, k1 + 16):
            D(C, t, absent=True)
        scen[C] = dict(type='SUSPEND_RESUME', entry=days[k1 + 1].isoformat(), absent_from=days[k1 + 9].isoformat(), absent_to=days[k1 + 15].isoformat(),
                       resume=days[k1 + 16].isoformat())
        D(Dv, k1 + 6, exdiv=0.03); scen[Dv] = dict(type='EXDIV_HELD', entry=days[k1 + 1].isoformat(), exdate=days[k1 + 6].isoformat())
        revmul[(E, ym_s(F2))] = 3.0; late[(E, ym_s(F2))] = days[k2 + 3]
        scen[E] = dict(type='REV_LATE', entry=days[k1 + 1].isoformat(), late_month=ym_s(F2), sig=days[k2].isoformat(), first_seen=days[k2 + 3].isoformat())
        for c in (F, G, H):
            want_sell(c, k2, F2)
        D(F, k2 + 1, open='dn'); scen[F] = dict(type='LIMDN_SELL', flag=days[k2].isoformat(), defer=days[k2 + 1].isoformat())
        D(G, k2 + 1, notrade=True); scen[G] = dict(type='NOOPEN_SELL', flag=days[k2].isoformat(), defer=days[k2 + 1].isoformat())
        D(H, k2 + 1, thin=3e5); D(H, k2 + 2, thin=5e5); scen[H] = dict(type='CAP_SELL', flag=days[k2].isoformat(), first_sell=days[k2 + 1].isoformat())
        for n, c in enumerate((I, J, K, L, M)):
            want_buy(c, k2, F2, 6.0 - 0.3 * n)
        S[I]['last'] = k2 + 7; scen[I] = dict(type='DELIST', entry=days[k2 + 1].isoformat(), last_day=days[k2 + 7].isoformat(), gone_from=days[k2 + 8].isoformat())
        for t in range(k2 + 8, k2 + 12):
            D(J, t, absent=True)
        D(J, k2 + 12, reduce=1.6)
        scen[J] = dict(type='REDUCE_RESUME', entry=days[k2 + 1].isoformat(), absent_from=days[k2 + 8].isoformat(), resume=days[k2 + 12].isoformat())
        D(K, k2 + 1, thin=1.2e6); scen[K] = dict(type='CAP_BUY', exec=days[k2 + 1].isoformat())
        D(L, k2 + 5, rights=0.80); scen[L] = dict(type='RIGHTS_FALLBACK', exdate=days[k2 + 5].isoformat())
        D(M, k2 + 4, notrade=True); scen[M] = dict(type='PREV_UNTRADED', notrade=days[k2 + 4].isoformat(), next=days[k2 + 5].isoformat())
        D(tpex[0], k2 + 3, exdiv=0.04); scen[tpex[0]] = dict(type='TPEX_EXDIV', exdate=days[k2 + 3].isoformat())
        for c in rng.choice(twse[16:90], size=40, replace=False):      # 隨機除息
            D(str(c), int(rng.integers(80, T - 5)), exdiv=float(rng.uniform(0.01, 0.05)))
    else:
        m1 = eng[3:11]                                           # 第一個前推訊號買 8 檔，隨後一路下跌 → 第二個成交日衛星占比低於 60%，觸發底倉下修
        for n, c in enumerate(m1):
            want_buy(c, k1, F1, 6.0 - 0.3 * n)
        for c in m1:
            drift[c][k1 + 3:k2 + 1] = -0.055
            for t in range(k1 + 3, k2 + 1):
                D(c, t, calm=True)
            revmul[(c, ym_s(F2))] = 0.2
        for n, c in enumerate(eng[11:15]):
            want_buy(c, k2, F2, 6.0 - 0.3 * n)
        for c in eng[11:13]:
            want_sell(c, k3, F3)
        D(eng[6], k1 + 6, exdiv=0.03); D(eng[12], k2 + 4, exdiv=0.02)
        scen['_simple'] = dict(bought_m1=m1, crash_m1=m1, bought_m2=eng[11:15], exdiv=[eng[6], eng[12]])

    # ---------------- 日 K
    rows = [[] for _ in range(T)]; tw49 = [[] for _ in range(T)]; red = [[] for _ in range(T)]
    for c in sorted(S):
        s = S[c]; cp = rnd(s['p0']); traded_prev = True
        for t in range(s['first'], s['last'] + 1):
            dd = direct.get((c, t), {}); day = days[t].isoformat()
            if dd.get('absent'):
                traded_prev = False; continue
            z1, z2, z3, shock = rng.standard_normal(), rng.standard_normal(), rng.standard_normal(), rng.random()
            if dd.get('notrade'):
                rows[t].append(f'{day}_{c},{day},{c},{s["name"]},{s["market"]},,,,,0,0,0.00,,{s["shares"]},0,,')
                traded_prev = False; continue
            ref = cp; printed0 = not traded_prev
            if 'exdiv' in dd:
                div = round(cp * dd['exdiv'], 2); ref = rnd(cp - div); printed0 = True
                tw49[t].append(f'{day},{c},{cp:.2f},{ref:.2f},{div:.2f},息')
            if 'rights' in dd:                                    # 現增除權：封存參考價含現增理論價（遠低於前收），市場實際照前收附近成交
                tw49[t].append(f'{day},{c},{cp:.2f},{rnd(cp * dd["rights"]):.2f},{cp - rnd(cp * dd["rights"]):.2f},權'); printed0 = True
            if 'reduce' in dd:
                ref = rnd(cp * dd['reduce']); printed0 = True
                red[t].append(f'{day},{c},{cp:.2f},{ref:.2f},彌補虧損')
            up, dn = limits(ref)
            calm = dd.get('calm', False) or not FULL
            r = drift[c][t] + (0.004 if calm else s['vol']) * z1
            if FULL and not calm and shock < 0.006:
                r = 0.25 if z2 > 0 else -0.25
            if not FULL:
                r = max(-0.06, min(0.06, r))
            cl = min(up, max(dn, rnd(ref * (1 + r))))
            op = min(up, max(dn, rnd(ref * (1 + 0.4 * r + 0.003 * z2))))
            if dd.get('open') == 'up':
                op = cl = up
            if dd.get('open') == 'dn':
                op = cl = dn
            hi = min(up, rnd(max(op, cl) * (1 + 0.004 * abs(z3)))); lo = max(dn, rnd(min(op, cl) * (1 - 0.004 * abs(z2))))
            hi, lo = max(hi, op, cl), min(lo, op, cl)
            amt = dd.get('thin', s['amt'] * math.exp(0.45 * z3))
            if FULL and 'thin' not in dd and not calm and shock > 0.985:
                amt *= 0.02                                       # 偶發冷清日
            vwap = (op + hi + lo + cl) / 4; vol = max(int(amt / vwap), 1); amt = int(vol * vwap)
            chg = 0.0 if printed0 else round(cl - ref, 2)
            lim = '+' if abs(cl - up) < 1e-9 else ('-' if abs(cl - dn) < 1e-9 else '')
            rows[t].append(f'{day}_{c},{day},{c},{s["name"]},{s["market"]},{op:.2f},{hi:.2f},{lo:.2f},{cl:.2f},{vol},{amt},{chg:.2f},{lim},{s["shares"]},{max(vol // 2000, 1)},,')
            cp = cl; traded_prev = True

    # ---------------- 0050（原始價、含息序列）與其他 ETF
    e50_div = {di[dt.date(2025, 1, 17)]: 0.012, di[dt.date(2025, 7, 21)]: 0.006, di[dt.date(2026, 1, 21)]: 0.011, di[dt.date(2026, 7, 20)]: 0.007,
               di[dt.date(2027, 1, 20)]: 0.010, di[dt.date(2027, 7, 19)]: 0.008}
    e50_noopen = {di[dt.date(2027, 5, 12)]} if FULL else set()   # 前推期 0050 無成交日（規則文字檔 16.9）
    susp = {di[d] for d in E50_SUSP} if FULL else set()
    cp = 190.0; adj = 190.0; e50_adj = {}; e50_events = []
    for t in range(T):
        day = days[t].isoformat(); z1, z2 = rng.standard_normal(), rng.standard_normal()
        if t in susp or t in e50_noopen:
            if days[t] not in (dt.date(2025, 6, 16), dt.date(2025, 6, 17)):          # 兩種寫法都放：有列無價、整列不在
                rows[t].append(f'{day}_0050,{day},0050,合成台灣50,twse,,,,,0,0,0.00,,1000000000,0,,')
            continue
        fac = 1.0; ref = cp
        if FULL and days[t] == E50_SPLIT_DAY:
            ref = round(cp / 4, 2); fac = 4.0; e50_events.append(f'{day},split,4')
        if t in e50_div:
            div = round(ref * e50_div[t], 2); fac *= ref / (ref - div); ref = round(ref - div, 2); e50_events.append(f'{day},dividend,{div:.2f}')
        r = 0.0006 + 0.011 * z1
        cl = round(round(ref * (1 + r) / 0.05) * 0.05, 2); op = round(round(ref * (1 + 0.4 * r + 0.002 * z2) / 0.05) * 0.05, 2)
        hi, lo = max(op, cl) + 0.05, min(op, cl) - 0.05
        adj = adj * cl / cp * fac
        e50_adj[t] = adj
        rows[t].append(f'{day}_0050,{day},0050,合成台灣50,twse,{op:.2f},{hi:.2f},{lo:.2f},{cl:.2f},9000000,{int(9e6 * cl)},{cl - ref:.2f},,1000000000,9000,,')
        rows[t].append(f'{day}_0056,{day},0056,合成高股息,twse,{30 + 0.01 * (t % 50):.2f},{30.6:.2f},{29.9:.2f},{30 + 0.01 * (t % 50):.2f},5000000,150000000,0.00,,500000000,3000,,')
        rows[t].append(f'{day}_00631L,{day},00631L,合成正2,twse,200.00,201.00,199.00,200.50,100000,20050000,0.50,,10000000,300,,')
        cp = cl

    # ---------------- 營收：基準檔、首見帳、逐訊號月快照
    months = []
    ym = REV_FIRST
    last_m = ym_add((LAST_DAY.year, LAST_DAY.month), -1)
    while ym <= last_m:
        months.append(ym); ym = ym_add(ym, 1)
    seas = [1.0, 0.82, 1.05, 0.98, 1.0, 1.02, 1.0, 1.03, 1.06, 1.04, 1.08, 1.12]
    rev_rows = []                                                # (ym, market, code, name, value, first_seen_date 或 None)
    zero_c, miss_c, dual_c, corr_c = (twse[40], twse[41], twse[42], twse[43]) if FULL else (None, None, None, None)
    for c in sorted(S):
        s = S[c]
        if not s['rev']:
            continue
        lvl = float(np.exp(rng.normal(13.0, 1.0))); g = float(rng.normal(0.006, 0.004)); mk = 'sii' if s['market'] == 'twse' else 'otc'
        for i, m in enumerate(months):
            v = lvl * (1 + g) ** i * seas[m[1] - 1] * math.exp(0.10 * rng.standard_normal()) * revmul.get((c, ym_s(m)), 1.0)
            v = float(round(v))
            if c == zero_c and m == (2026, 5):
                v = 0.0                                          # 營收為 0（引擎當缺值）
            if c == miss_c and m in ((2026, 3), (2026, 4)):
                continue                                         # 缺月
            ny, nm = ym_add(m, 1)
            seen = late.get((c, ym_s(m)), dt.date(ny, nm, int(rng.integers(3, 11))))
            rev_rows.append((m, mk, c, s['name'], v, seen))
            if c == dual_c and m[0] == 2026:
                rev_rows.append((m, 'otc', c, s['name'], float(round(v * 0.5)), seen))      # 同月雙市場：引擎取 sii
            if c == corr_c and m == (2027, 2):
                rev_rows.append((m, mk, c, s['name'], float(round(v * 1.8)), days[k2 + 6]))   # 事後更正：首見帳不回寫
    fmt = lambda r: f'{r[0][0]:04d}-{r[0][1]:02d}-01,{r[1]},{r[2]},{r[3]},{r[4]:.1f}'
    key = lambda r: (r[0], 0 if r[1] == 'sii' else 1, r[2])
    RH = 'month,market,code,name,revenue_k_twd\n'
    base = sorted((r for r in rev_rows if r[0] <= REV_BASE_LAST), key=key)
    seen_first = {}
    for r in sorted((r for r in rev_rows if r[0] > REV_BASE_LAST), key=lambda r: (r[5], key(r))):
        seen_first.setdefault((r[0], r[1], r[2]), r)             # 一個（月份、市場、代號）只收第一次看到的值
    ledger = sorted(seen_first.values(), key=key)

    # ---------------- 寫檔
    init = OUT / '_init'
    cal_all = calendar(FIRST_DAY, CAL_LAST)
    write(OUT / 'calendar.csv', 'date\n' + ''.join(d.isoformat() + '\n' for d in cal_all))
    e50_init = ['date,adj']; tw_init = ['date,code,prev_close,ref_price,value,type']; red_init = ['date,code,prev_close,ref_price,reason']
    twii = ['date,open,high,low,close']; x = 18000.0
    snap_days = {}
    m = ym_add(REV_BASE_LAST, 1)
    while m <= last_m:
        k = sig_index(days, m, ext)
        if k < T:
            snap_days[k] = m
        m = ym_add(m, 1)
    for t in range(T):
        day = days[t]; body = HDR + '\n' + '\n'.join(sorted(rows[t])) + '\n'
        if day <= INIT_END:
            write(init / 'daily' / f'{day.isoformat()}.csv', body)
            if t in e50_adj:
                e50_init.append(f'{day.isoformat()},{e50_adj[t]!r}')
            tw_init += tw49[t]; red_init += red[t]
            x *= 1 + 0.0005 + 0.01 * float(np.sin(t * 0.37)); twii.append(f'{day.isoformat()},{x:.2f},{x * 1.005:.2f},{x * 0.995:.2f},{x:.2f}')
        else:
            dp = OUT / 'days' / day.isoformat()
            write(dp / f'daily_{day.isoformat()}.csv', body)
            if t in e50_adj:
                write(dp / f'e50_row_{day.isoformat()}.csv', f'date,adj\n{day.isoformat()},{e50_adj[t]!r}\n')
            if tw49[t]:
                write(dp / f'twt49u_{day.isoformat()}.csv', tw_init[0] + '\n' + '\n'.join(tw49[t]) + '\n')
            if red[t]:
                write(dp / f'reduce_{day.isoformat()}.csv', red_init[0] + '\n' + '\n'.join(red[t]) + '\n')
            if t in snap_days:
                mm = snap_days[t]
                vis = [r for r in ledger if r[0] <= mm and r[5] <= day]           # 截止時點：訊號日當日（含）以前首見
                snap_txt = RH + ''.join(fmt(r) + '\n' for r in sorted(base + vis, key=key))
                write(dp / f'rev_snap_{ym_s(mm)}.csv', snap_txt)
                ds = day.isoformat()                                                 # N2：meta 與 fwd_revenue 的必要欄相同（讀法甲、截止＝訊號日 14:00Z）
                write(dp / f'rev_snap_{ym_s(mm)}.meta.json', json.dumps(dict(format='GOV07C-REVSNAP-1', month=ym_s(mm), read='A', signal_day=ds,
                      cutoff_utc=f'{ds}T14:00:00Z', receipt_deadline_utc=f'{ds}T14:30:00Z', snapshot_sha256=hashlib.sha256(snap_txt.encode('utf-8')).hexdigest(),
                      synthetic=True, generator='synth_gen.py'), ensure_ascii=False, indent=1, sort_keys=True) + '\n')
            manifest(dp)
    write(init / 'etf_0050_tr.csv', '\n'.join(e50_init) + '\n')
    write(init / 'twt49u.csv', '\n'.join(tw_init) + '\n')
    write(init / 'reduce.csv', '\n'.join(red_init) + '\n')
    write(init / 'taiex_twii.csv', '\n'.join(twii) + '\n')
    write(init / 'REV_BASE.csv', RH + ''.join(fmt(r) + '\n' for r in base))
    dl = ['rev_month,statutory_deadline,actual_deadline,apply,scope,note,source',
          '2025-08,2025-09-10,2025-09-15,0,經申請的受影響公司（非全體）,合成：只註記不適用,合成資料']
    dl += [f'{k},{ym_add(tuple(map(int, k.split("-"))), 1)[0]:04d}-{ym_add(tuple(map(int, k.split("-"))), 1)[1]:02d}-10,{v.isoformat()},1,全體,合成：延長,合成資料'
           for k, v in sorted(ext.items())]
    write(init / 'deadline_exceptions.csv', '\n'.join(dl) + '\n')
    write(init / 'ins15_list.csv', 'code,name,category,start_month,end_month,deadline_day,source\n'
          '2881,合成金甲,金控（具保險子公司）,2026-01,,15,合成資料\n2882,合成金乙,金控（具保險子公司）,2026-01,2027-03,15,合成資料\n')
    manifest(init)
    tr = OUT / 'truth'
    write(tr / 'REV_LEDGER.csv', 'month,market,code,name,revenue_k_twd,first_seen_date\n' + ''.join(f'{fmt(r)},{r[5].isoformat()}\n' for r in ledger))
    write(tr / 'REV_FINAL.csv', RH + ''.join(fmt(r) + '\n' for r in sorted(base + ledger, key=key)))
    write(tr / 'E50_EVENTS.csv', 'date,kind,value\n' + ''.join(e + '\n' for e in e50_events))
    scen['_meta'] = dict(sig_F1=days[k1].isoformat(), sig_F2=days[k2].isoformat(), sig_F3=days[k3].isoformat(),
                         e50_noopen=[days[t].isoformat() for t in sorted(e50_noopen)], e50_susp=[d.isoformat() for d in E50_SUSP] if FULL else [],
                         new_listing_forward='1234' if FULL else None, deadline_ext={k: v.isoformat() for k, v in ext.items()},
                         rev_zero=zero_c, rev_missing=miss_c, rev_dual=dual_c, rev_corrected=corr_c)
    write(tr / 'SCENARIOS.json', json.dumps(scen, ensure_ascii=False, indent=1, sort_keys=True) + '\n')
    write(OUT / 'PACK.json', json.dumps(dict(format='GOV07C-PACK-P1', synthetic=True, seed=a.seed, profile=a.profile, first_day=FIRST_DAY.isoformat(),
                                             last_day=LAST_DAY.isoformat(), init_end=INIT_END.isoformat(), base_day=BASE_DAY.isoformat(),
                                             n_days=T, n_codes=len(S), generator='synth_gen.py'), ensure_ascii=False, indent=1, sort_keys=True) + '\n')
    print('ok', OUT, 'days', T, 'codes', len(S))


if __name__ == '__main__':
    main()
