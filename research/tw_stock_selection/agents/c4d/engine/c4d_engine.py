#!/usr/bin/env python3
"""C4-D 逐日引擎（PREREG v1.7 第 7.4、7.5 節；R-01～R-10、5.2 候選、第六節成本）。

只讀封存輸入（inputs/<日期>/ 的名單快照、價格快照、全額交割名單、0050 除息），不連網、不讀任何其他資料。
路徑＝4 帳戶（P、N、L、A）× 2 成本版本（COST_RULES 4.1、4.2）＝8 條；壓力情境（+0.2%）與成本×2 只在 replay 用 --variant 產生。

指令：
  daily   每日例行程序：讀前一份 sealed 狀態，逐日推進到 --date，寫 sealed/<日期>.bin（gzip JSON）並追加 SEALED_LOG.csv；
          終端只印「written <檔> sha256 <sha>」或「error <碼>」。
  replay  評估日（MON）：只用封存輸入從基期重播到 --until，輸出全部成交與每日淨值（JSON）。
  compare 評估日（MON）：比對 replay 輸出與 sealed/ 逐日輸出：成交（日期、路徑、代號、方向、股數）須完全一致，每日淨值差 ≤ 1 元。

封存輸入格式（暫定；待資料組提案、MON 核定封存格式後對齊，見 README）：
  <inputs>/calendar.txt            市場交易日（YYYY-MM-DD，一行一日；須涵蓋到評估日之後至少 15 個交易日）
  <inputs>/_init/                  基期前封存一次：prices_hist.csv（同 prices.csv 加 date 欄）、disposal_history.csv、fulldelivery.json、coverage.json
  <inputs>/<D>/MANIFEST.json       {"files": {"<檔名>": "<sha256>", ...}}；任一檔 sha 不符 → error 3
  <inputs>/<D>/prices.csv          code,market,open,close,prev_close,value,traded[,limit_up,limit_down,delisted]（含 0050 一列）
  <inputs>/<D>/disposal.csv        code,name,market,sec_kind,announce_date,start,end,reason,measure,content,upstream_reason,received_utc,upstream_first_seen_utc
  <inputs>/<D>/fulldelivery.json   [{"market":"TWSE"|"TPEX","data_date":"YYYY-MM-DD","acquired_utc":"...Z","codes":[...]}, ...]
  <inputs>/<D>/div_0050.csv        ex_date,cash（可缺）
"""
import argparse, csv, gzip, hashlib, io, json, math, os, sys, datetime as dt
from bisect import bisect_left
from pathlib import Path

ENGINE_VERSION = 'c4d-engine 0.1 (PREREG v1.7)'
ACCOUNTS = ('P', 'N', 'L', 'A')
COSTS = ('4.1', '4.2')
PATHS = tuple(f'{a}|{c}' for a in ACCOUNTS for c in COSTS)
VARIANTS = {'base': (1.0, 0.0), 'stress': (1.0, 0.002), 'x2': (2.0, 0.0), 'stress_x2': (2.0, 0.002)}

FEE_RATE = 0.001425 * 0.28       # 6.1
MIN_FEE = 20.0                   # 6.1，每筆委託
TAX_STOCK = 0.003                # 6.2
TAX_ETF = 0.001                  # 6.2、6.4
SLIP_ETF = 0.001                 # 6.4
ETF = '0050'
BASE_NAV = 1_000_000.0           # R-01
SLOTS = 10                       # R-01
W = 0.07                         # R-01
RESERVE_W = 0.07                 # 5.2 A
V60_MIN = 3e7                    # U-05
TRADED_MIN = 50                  # U-05
PRICE_MIN = 10.0                 # U-06
LOT = 1000
MAX_ORDER_SH = 9000              # R-07 每筆 ≤ 9 張
DAY_CAP_SH = 29000               # R-07 同檔同日上限
PART = 0.05                      # R-06(b)
LOOKBACK_BD = 30                 # R-10(b)
SUPERVISORY = '監視業務督導會報'   # R-10(c)(2)
L_OFFSET = 2                     # 候選 L：處置第 3 個營業日
TIERS_42 = ((5e8, 0.0015), (1e8, 0.0030), (3e7, 0.0050))   # COST_RULES 4.2
D_EXIT_42 = 0.0070               # 6.3：4.2 出場遇 D 級
MODEL_SPEC_SHA = '3f313582e11d6eb34dcd8e99fcc01914dd130f2d81fe97c9a62d3008c5d27b76'
DEFAULT_SPEC = Path(__file__).resolve().parents[2] / 'o_exec_capacity_tiers' / 'data' / 'model_spec.json'

ERR_INPUT, ERR_SHA, ERR_STATE, ERR_ORDER = 2, 3, 4, 5


class EngineError(Exception):
    def __init__(self, code, msg):
        super().__init__(msg); self.code = code


# ---------------------------------------------------------------- 工具函式
def sha256_bytes(b): return hashlib.sha256(b).hexdigest()
def sha256_file(p): return sha256_bytes(Path(p).read_bytes())


def cutoff_utc(day):
    """台北 day 09:00 ＝ UTC day 01:00（台北無夏令時間）。"""
    return day + 'T01:00:00Z'


def norm_utc(s):
    """把 ISO 時間正規化成 'YYYY-MM-DDTHH:MM:SSZ'（UTC），空值回 None。"""
    if not s: return None
    s = s.strip()
    if not s: return None
    t = dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
    if t.tzinfo is None: raise EngineError(ERR_INPUT, f'時間缺時區：{s}')
    return t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def tick(p):
    for lim, t in ((10, 0.01), (50, 0.05), (100, 0.1), (500, 0.5), (1000, 1.0)):
        if p < lim: return t
    return 5.0


def limit_prices(ref):
    """漲跌停價（10%，依跳動單位：漲停向下取整、跌停向上取整）。"""
    up_raw, dn_raw = ref * 1.1, ref * 0.9
    tu, td = tick(up_raw), tick(dn_raw)
    up = math.floor(up_raw / tu + 1e-9) * tu
    dn = math.ceil(dn_raw / td - 1e-9) * td
    return round(up, 4), round(dn, 4)


def split_orders(shares, side):
    """R-07／T6：買進整股每筆 ≤ 9,000 股、零股一筆；賣出整股一筆、零股一筆。回傳各筆股數。"""
    whole, odd = (shares // LOT) * LOT, shares % LOT
    orders = []
    if whole:
        if side > 0:
            while whole > 0:
                q = min(MAX_ORDER_SH, whole); orders.append(q); whole -= q
        else:
            orders.append(whole)
    if odd: orders.append(odd)
    return orders


def fee_of(orders, price, mult):
    return sum(max(MIN_FEE, FEE_RATE * q * price) for q in orders) * mult


# ---------------------------------------------------------------- 封存輸入
class Inputs:
    PRICE_NUM = ('open', 'close', 'prev_close', 'value', 'limit_up', 'limit_down')

    def __init__(self, root, until, first_day, extra_gaps=(), sealed_dir=None, daily_target=None):
        self.root = Path(root)
        cal = self.root / 'calendar.txt'
        if not cal.exists(): raise EngineError(ERR_INPUT, 'calendar.txt 缺')
        self.cal = [l.strip() for l in cal.read_text(encoding='utf-8').splitlines() if l.strip()]
        if self.cal != sorted(set(self.cal)): raise EngineError(ERR_INPUT, 'calendar.txt 未排序或重複')
        self.idx = {d: i for i, d in enumerate(self.cal)}
        self.until = until
        self.prices = {}          # day -> {code: row}
        self.disp = []            # 處置公告列（含 src＝封存日）
        self.lists = []           # 全額交割名單檔
        self.divs = {}            # ex_date -> cash
        self.coverage = []        # [(起, 迄, src)] 名單回看涵蓋區間
        self.sealed_days = set()
        self._load_init()
        extra = set(extra_gaps)
        for d in self.cal:
            if d > until: break
            if d < first_day or d in extra: continue      # strategy_start 前的資料只取自 _init/
            dd = self.root / d
            if not (dd / 'MANIFEST.json').exists(): continue
            if sealed_dir is not None and d != daily_target and not (Path(sealed_dir) / f'{d}.bin').exists():
                continue          # 7.4(c)：引擎輸出缺 → 封存缺日
            self._load_day(d, dd)
            self.sealed_days.add(d)
        # 同一則公告在多份快照重複出現：保留最早封存者（其餘欄位全同）
        seen = {}
        srck = lambda o: '' if o['src'] == '_init' else o['src']
        for o in self.disp:
            k = tuple(sorted((kk, vv) for kk, vv in o.items() if kk != 'src'))
            if k not in seen or srck(o) < srck(seen[k]): seen[k] = o
        self.disp = sorted(seen.values(), key=lambda o: (o['recv'], o['market'], o['code'], o['start'], o['end']))

    # ---- 讀檔
    def _csv(self, p):
        with open(p, encoding='utf-8', newline='') as f:
            return list(csv.DictReader(f))

    def _price_row(self, r):
        o = {'code': r['code'].strip(), 'market': r.get('market', '').strip()}
        for k in self.PRICE_NUM:
            v = (r.get(k) or '').strip()
            o[k] = float(v) if v not in ('', 'nan', 'NaN') else None
        o['traded'] = (r.get('traded', '1').strip() or '1') == '1'
        o['delisted'] = (r.get('delisted', '0').strip() or '0') == '1'
        if o['open'] is None: o['traded'] = False
        return o

    def _disp_row(self, r, src):
        o = {k: (r.get(k) or '').strip() for k in ('code', 'name', 'market', 'sec_kind', 'announce_date', 'start', 'end',
                                                   'reason', 'measure', 'content', 'upstream_reason')}
        rec = [x for x in (norm_utc(r.get('received_utc')), norm_utc(r.get('upstream_first_seen_utc'))) if x]
        if not rec: return None
        o['recv'] = min(rec)      # D-078 M2：上游首見早者視為管道已收到
        o['src'] = src
        return o

    def _load_init(self):
        ini = self.root / '_init'
        if not ini.exists(): raise EngineError(ERR_INPUT, '_init/ 缺')
        man = ini / 'MANIFEST.json'
        if man.exists(): self._verify(ini, man)
        p = ini / 'prices_hist.csv'
        if p.exists():
            for r in self._csv(p):
                self.prices.setdefault(r['date'].strip(), {})[r['code'].strip()] = self._price_row(r)
        p = ini / 'disposal_history.csv'
        if p.exists():
            for r in self._csv(p):
                o = self._disp_row(r, '_init')
                if o: self.disp.append(o)
        p = ini / 'fulldelivery.json'
        if p.exists():
            for L in json.loads(p.read_text(encoding='utf-8')):
                self.lists.append(self._list(L, '_init'))
        p = ini / 'coverage.json'
        if p.exists():
            c = json.loads(p.read_text(encoding='utf-8'))
            self.coverage.append((c['start'], c['end'], '_init'))

    def _list(self, L, src):
        return {'market': L['market'], 'data_date': L['data_date'], 'acq': norm_utc(L['acquired_utc']),
                'codes': frozenset(str(c) for c in L['codes']), 'src': src}

    def _verify(self, d, man):
        m = json.loads(man.read_text(encoding='utf-8'))
        for fn, sh in m.get('files', {}).items():
            p = d / fn
            if not p.exists() or sha256_file(p) != sh:
                raise EngineError(ERR_SHA, f'sha 不符：{p}')

    def _load_day(self, d, dd):
        self._verify(dd, dd / 'MANIFEST.json')
        p = dd / 'prices.csv'
        if not p.exists(): raise EngineError(ERR_INPUT, f'{d} prices.csv 缺')
        self.prices[d] = {r['code'].strip(): self._price_row(r) for r in self._csv(p)}
        p = dd / 'disposal.csv'
        if p.exists():
            for r in self._csv(p):
                o = self._disp_row(r, d)
                if o: self.disp.append(o)
        # 每日管道快照的回看涵蓋：基準日 − 30 日曆日 ～ 基準日（14.1(1) 查詢區間）
        start = (dt.date.fromisoformat(d) - dt.timedelta(days=30)).isoformat()
        self.coverage.append((start, d, d))
        p = dd / 'fulldelivery.json'
        if p.exists():
            for L in json.loads(p.read_text(encoding='utf-8')):
                self.lists.append(self._list(L, d))
        p = dd / 'div_0050.csv'
        if p.exists():
            for r in self._csv(p):
                self.divs[r['ex_date'].strip()] = (float(r['cash']), d)

    # ---- 日曆
    def td(self, day, k):
        i = self.idx.get(day)
        if i is None:
            i = bisect_left(self.cal, day)
            if k > 0: k -= 1          # day 非交易日：第 1 個交易日為其後第一個
        j = i + k
        if j < 0 or j >= len(self.cal): raise EngineError(ERR_INPUT, f'日曆不足：{day}{k:+d}')
        return self.cal[j]

    def prev_td(self, day): return self.td(day, -1)
    def next_td(self, day): return self.td(day, 1)

    # ---- 價格
    def row(self, day, code):
        return self.prices.get(day, {}).get(code)


# ---------------------------------------------------------------- 統計（V60、σ60、名次）
class Stats:
    def __init__(self, inp, model_spec):
        self.inp = inp; self.spec = model_spec
        self._vol = {}; self._rank = {}; self._sig = {}

    def window(self, end_day, n):
        i = self.inp.idx.get(end_day)
        if i is None: i = bisect_left(self.inp.cal, end_day) - 1
        if i - n + 1 < 0: return None
        return self.inp.cal[i - n + 1:i + 1]

    def vol(self, code, end_day):
        """(V60, 有成交日數, 20 日均值)：end_day（含）往前 60／20 個市場交易日；缺日成交值 0、不算有成交（C-S3）。"""
        k = (code, end_day)
        if k not in self._vol:
            win = self.window(end_day, 60)
            if win is None: self._vol[k] = (None, 0, None)
            else:
                vals, cnt = [], 0
                for d in win:
                    r = self.inp.row(d, code)
                    if r and r['traded'] and r['value']:
                        vals.append(r['value']); cnt += 1
                    else:
                        vals.append(0.0)
                self._vol[k] = (sum(vals) / 60.0, cnt, sum(vals[-20:]) / 20.0)
        return self._vol[k]

    def sigma(self, code, end_day):
        k = (code, end_day)
        if k not in self._sig:
            win = self.window(end_day, 60) or []
            rs = []
            for d in win:
                r = self.inp.row(d, code)
                if r and r['traded'] and r['close'] and r['prev_close']:
                    rs.append(r['close'] / r['prev_close'] - 1)
            if len(rs) >= 40:
                m = sum(rs) / len(rs)
                self._sig[k] = math.sqrt(sum((x - m) ** 2 for x in rs) / (len(rs) - 1))
            else:
                self._sig[k] = None
        return self._sig[k]

    def rank(self, code, day):
        """o5：day 收盤時 V60 ≥ 1,000 萬且收盤 ≥ 10 元之股票中，V60 由大到小的名次。"""
        if day not in self._rank:
            px = self.inp.prices.get(day, {})
            vs = []
            for c, r in px.items():
                if c == ETF or not r['traded'] or not r['close'] or r['close'] < 10: continue
                v = self.vol(c, day)[0]
                if v is not None and v >= 1e7: vs.append((-v, c))
            vs.sort()
            self._rank[day] = {c: i + 1 for i, (_, c) in enumerate(vs)}
        return self._rank[day].get(code)


# ---------------------------------------------------------------- 成本
class Cost:
    def __init__(self, model, spec, stats, inp, mult=1.0, extra=0.0):
        self.model, self.spec, self.stats, self.inp = model, spec, stats, inp
        self.mult, self.extra = mult, extra
        oa = spec['oa']; self.B = oa['coef']; self.K = oa['kappa']
        od = spec['odd']; self.ope, self.ore, self.obuy = od['price_edges'], od['rank_edges'], od['buy']

    def _odd(self, pc, rk):
        i = sum(1 for e in self.ope if pc >= e)
        j = sum(1 for e in self.ore if (rk if rk is not None else 1e9) >= e)
        return self.obuy[i][j]

    def stock_slip_rate(self, code, day, shares, price, side, flag):
        """單邊滑價率；flag：'pick'、'drop' 或 None（順延日）。回傳 None ＝ 4.2 D 級買進不可交易。"""
        prev = self.inp.prev_td(day)
        r = self.inp.row(day, code)
        pc = (r['prev_close'] if r and r['prev_close'] else None) or price
        v60 = self.stats.vol(code, prev)[0] or 0.0
        tk = tick(pc) / pc
        oddfrac = 1.0 if shares < LOT else (shares % LOT) / shares
        if self.model == '4.1':
            Q = shares * price
            rk = self.stats.rank(code, prev)
            sg = self.stats.sigma(code, prev)
            sg = sg if sg is not None else 0.02
            gap = abs(price / pc - 1) if pc else 0.0
            x = [1.0, math.log(max(rk if rk is not None else 1e4, 1)), math.log(pc), math.log(max(sg, 1e-4)), gap,
                 1.0 if flag == 'pick' else 0.0, 1.0 if flag == 'drop' else 0.0]
            oa = max(v60, 0.0) * self.K * math.exp(sum(b * xx for b, xx in zip(self.B, x)))
            imp = max(0.001 + 0.5 * sg * math.sqrt(Q / max(oa, 1.0)), tk)
            # T6：零股賣出比照買邊表（取嚴）
            imp += self._odd(pc, rk) * oddfrac
        else:
            lvl = None
            for th, s in TIERS_42:
                if v60 >= th: lvl = s; break
            if lvl is None:
                if side > 0: return None
                lvl = D_EXIT_42
            imp = max(lvl, tk)
        return imp + self.extra

    def stock(self, code, day, shares, price, side, flag):
        """回傳 (手續費, 稅, 滑價金額) 或 None（不可交易）。"""
        rate = self.stock_slip_rate(code, day, shares, price, side, flag)
        if rate is None: return None
        v = shares * price
        fee = fee_of(split_orders(shares, side), price, self.mult)
        tax = TAX_STOCK * v * self.mult if side < 0 else 0.0
        return fee, tax, rate * v * self.mult

    def etf(self, shares, price, side):
        v = shares * price
        fee = fee_of(split_orders(shares, -1), price, self.mult)      # 0050 不受預收限制：整股一筆、零股一筆
        tax = TAX_ETF * v * self.mult if side < 0 else 0.0
        return fee, tax, (SLIP_ETF + self.extra) * v * self.mult

    def etf_sell_rate(self):
        return (FEE_RATE + TAX_ETF + SLIP_ETF + self.extra) * self.mult


# ---------------------------------------------------------------- 事件判定（帳戶共用，不含部位）
class Events:
    def __init__(self, inp, stats, cfg):
        self.inp, self.stats, self.cfg = inp, stats, cfg
        self.markets = set(cfg['markets'])
        self._kc, self._ac, self._lc = {}, {}, {}
        self.excl = tuple(cfg.get('exclude_name_strings', ['-創', '-DR']))

    def known(self, day):
        """day 開盤前（台北 09:00 前收到、且封存日 ≤ day）可用的公告；同一（市場, 代號, 起日）取最後收到者的迄日。"""
        if day in self._kc: return self._kc[day]
        cut = cutoff_utc(day)
        best = {}
        for o in self.inp.disp:
            if o['src'] != '_init' and o['src'] > day: continue
            if o['recv'] >= cut: continue
            k = (o['market'], o['code'], o['start'])
            b = best.get(k)
            if b is None:
                best[k] = dict(o, first_recv=o['recv'])
            else:
                fr = min(b['first_recv'], o['recv'])
                if o['recv'] >= b['recv']: best[k] = dict(o, first_recv=fr)
                else: b['first_recv'] = fr
        self._kc[day] = best
        return best

    def all_records(self, upto_day):
        """不論收到時間：用於判定「未及收到」（只記錄，不進場）。"""
        if upto_day in self._ac: return self._ac[upto_day]
        out = {}
        for o in self.inp.disp:
            if o['src'] != '_init' and o['src'] > upto_day: continue
            k = (o['market'], o['code'], o['start'])
            if k not in out or o['recv'] < out[k]['recv']: out[k] = o
        self._ac[upto_day] = out
        return out

    def pick_list(self, market, day, min_data_date):
        """U-03／R-09：取得時間戳早於 day 台北 09:00、資料日期 ≥ min_data_date 的最近一份名單檔；無 → None。"""
        ck = (market, day, min_data_date)
        if ck in self._lc: return self._lc[ck]
        cut = cutoff_utc(day); best = None
        for L in self.inp.lists:
            if L['market'] != market: continue
            if L['src'] != '_init' and L['src'] > day: continue
            if L['acq'] is None or L['acq'] >= cut or L['data_date'] < min_data_date: continue
            if best is None or (L['data_date'], L['acq']) > (best['data_date'], best['acq']): best = L
        self._lc[ck] = best
        return best

    def lookback_ok(self, ann, day):
        lo = self.inp.td(ann, -LOOKBACK_BD)
        hi = self.inp.prev_td(ann)
        for d in self.inp.cal[self.inp.idx[lo]:self.inp.idx[hi] + 1]:
            if not any(s <= d <= e and (src == '_init' or src <= day) for s, e, src in self.inp.coverage):
                return False
        return True

    def is_first(self, ev, known_all):
        lo = self.inp.td(ev['announce_date'], -LOOKBACK_BD)
        for k, o in known_all.items():
            if o['code'] != ev['code'] or o['market'] != ev['market'] or o['start'] == ev['start']: continue
            if lo <= o['announce_date'] < ev['announce_date']: return False
        return True

    def candidates(self, day, account_kind):
        """回傳 (合格事件列表, 記錄)。account_kind：'S'（P、N、A：起日進場）或 'L'（第 3 日進場）。"""
        log = []
        try:
            start_day = day if account_kind == 'S' else self.inp.td(day, -L_OFFSET)
        except EngineError:
            return [], log
        cut_start = cutoff_utc(start_day)
        known = self.known(start_day)            # U-07：以起日 09:00 為準（L 亦同）
        known_day = self.known(day)
        allrec = self.all_records(day)
        out = []
        for k, o in sorted(allrec.items()):
            if o['start'] != start_day: continue
            tag = f"{o['market']}:{o['code']}:{o['start']}"
            if k not in known:
                log.append((tag, '未及收到')); continue
            ev = dict(known_day.get(k, known[k]))
            if ev['market'] not in self.markets: log.append((tag, 'U-01 市場')); continue
            if ev['announce_date'] < self.cfg['strategy_start']: log.append((tag, 'U-08 公告日早於起點')); continue
            if not ev['announce_date'] < ev['start']: log.append((tag, 'U-07 公告日不早於起日')); continue
            if ev['sec_kind'] != '普通股' or any(s in ev['name'] for s in self.excl):
                log.append((tag, 'U-02 非普通股')); continue
            if account_kind == 'L':
                if self.inp.td(ev['start'], L_OFFSET) > ev['end']: log.append((tag, 'L 處置已結束')); continue
            v60, cnt, avg20 = self.stats.vol(ev['code'], ev['announce_date'])
            r = self.inp.row(ev['announce_date'], ev['code'])
            if v60 is None or v60 < V60_MIN or cnt < TRADED_MIN: log.append((tag, 'U-05 流動性')); continue
            if not r or not r['traded'] or r['close'] is None or r['close'] < PRICE_MIN: log.append((tag, 'U-06 股價')); continue
            L = self.pick_list(ev['market'], day, ev['announce_date'])
            if L is None: log.append((tag, 'U-03 名單缺')); continue
            if ev['code'] in L['codes']: log.append((tag, 'changed_method')); continue
            if any(SUPERVISORY in (ev.get(f) or '') for f in ('reason', 'measure', 'content', 'upstream_reason')):
                log.append((tag, 'supervisory')); continue
            first = self.lookback_ok(ev['announce_date'], day) and self.is_first(ev, known)
            if not self.lookback_ok(ev['announce_date'], day): log.append((tag, '回看資料缺（不判為第一次）'))
            ev['first'] = first; ev['avg20'] = avg20
            out.append(ev)
        out.sort(key=lambda e: (-e['avg20'], e['code']))      # R-03(a)
        return out, log


# ---------------------------------------------------------------- 帳戶
def new_account(acct):
    return {'cash': 0.0, 'reserve': 0.0, 'pending': [], 'etf': 0, 'hold': {}, 'nav': BASE_NAV,
            'nav_prev': BASE_NAV, 'last_px': {}, 'buy_etf': False}


class Engine:
    def __init__(self, inp, cfg, spec, variant='base'):
        self.inp, self.cfg, self.spec = inp, cfg, spec
        self.stats = Stats(inp, spec)
        self.events = Events(inp, self.stats, cfg)
        mult, extra = VARIANTS[variant]
        self.cost = {c: Cost(c, spec, self.stats, inp, mult, extra) for c in COSTS}
        self.rf = cfg.get('rf_annual', {})

    # ---- 初始狀態：基期收盤全現金
    def init_state(self):
        st = {'engine': ENGINE_VERSION, 'base_date': self.cfg['base_date'], 'last_day': self.cfg['base_date'], 'paths': {}}
        for p in PATHS:
            a = new_account(p.split('|')[0]); a['cash'] = BASE_NAV
            st['paths'][p] = a
        return st

    def rf_rate(self, day):
        """COST_RULES 7.3 v1.3：取區間起點所屬月份的前一個月牌告；未給月份用 'default'。"""
        y, m = int(day[:4]), int(day[5:7])
        pm = f'{y - 1}-12' if m == 1 else f'{y}-{m - 1:02d}'
        return self.rf.get(pm, self.rf.get('default', 0.0))

    # ---- 推進一個交易日
    def step(self, st, day):
        if day <= st['last_day']: raise EngineError(ERR_ORDER, f'{day} 已推進過')
        prev = st['last_day']
        sealed = day in self.inp.sealed_days
        out = {'day': day, 'gap': not sealed, 'paths': {}}
        start = self.cfg['strategy_start']
        cands = {}
        if sealed and day > start:
            cands['S'] = self.events.candidates(day, 'S')
            cands['L'] = self.events.candidates(day, 'L')
        for pid in PATHS:
            acct, cm = pid.split('|')
            a = st['paths'][pid]
            rec = {'trades': [], 'log': []}
            # A 的準備金計息（日曆天、已交割部分）與交割
            if acct == 'A':
                days = (dt.date.fromisoformat(day) - dt.date.fromisoformat(prev)).days
                a['reserve'] *= (1 + self.rf_rate(prev)) ** (days / 365.0)
                keep = []
                for av, amt in a['pending']:
                    if av <= day: a['reserve'] += amt
                    else: keep.append([av, amt])
                a['pending'] = keep
            if sealed:
                self._open(a, acct, cm, day, rec, cands)
            else:
                rec['log'].append(['*', '封存缺：不成交、出場順延、進場不順延'])
            self._close(a, day)
            rec['nav'] = a['nav']
            out['paths'][pid] = rec
        st['last_day'] = day
        return out

    def _etf_px(self, day):
        r = self.inp.row(day, ETF)
        return r['open'] if r and r['traded'] else None

    def _open(self, a, acct, cm, day, rec, cands):
        cost = self.cost[cm]
        start = self.cfg['strategy_start']
        p_etf = self._etf_px(day)
        # 0050 除息：除息日開盤前持有者入帳現金（下一次買 0050 時併入）
        dv = self.inp.divs.get(day)
        if dv and dv[1] <= day and a['etf'] > 0:
            a['cash'] += a['etf'] * dv[0]; a['buy_etf'] = True
            rec['log'].append([ETF, f"除息 {dv[0]}"])
        if day == start:
            if acct == 'A':
                a['reserve'] = BASE_NAV * RESERVE_W; a['cash'] -= a['reserve']
            a['buy_etf'] = True
        if day > start:
            self._exits(a, acct, cm, day, rec, cost)
            kind = 'L' if acct == 'L' else 'S'
            evs, log = cands[kind]
            for t, why in log: rec['log'].append([t, why])
            self._entries(a, acct, cm, day, rec, cost, evs, p_etf)
        if a['buy_etf'] and p_etf:
            self._buy_etf(a, day, rec, cost, p_etf)

    # ---- R-04／R-05／R-09 出場
    def _exits(self, a, acct, cm, day, rec, cost):
        known = None
        for code in sorted(a['hold']):
            h = a['hold'][code]
            if known is None: known = self.events.known(day)
            # 迄日更正：同一（市場, 代號, 起日）以 day 09:00 前最後收到者為準
            k0 = (h['market'], code, h['start'])
            if k0 in known and known[k0]['end'] != h['orig_end']:
                h['orig_end'] = known[k0]['end']
                h['end'] = max([h['orig_end']] + h['ext_ends']) if acct != 'N' else h['orig_end']
            # R-05(a)：延長（N 不適用）；不動點迴圈，新起日 ≤ 現行迄日下一營業日
            if acct != 'N':
                changed = True
                while changed:
                    changed = False
                    for k, o in sorted(known.items()):
                        if k[0] != h['market'] or k[1] != code or o['start'] <= h['start']: continue
                        if k[2] in h['ext_keys']: continue
                        if o['start'] <= self.inp.next_td(h['end']):
                            h['ext_keys'].append(k[2]); h['ext_ends'].append(o['end'])
                            if o['end'] > h['end']: h['end'] = o['end']
                            rec['log'].append([code, f"R-05 延長至 {h['end']}（新起日 {o['start']}）"])
                            changed = True
            # R-09／R-05(b)：最近一份合格全額交割名單命中 → 本開盤出場
            L = self.events.pick_list(h['market'], day, self.inp.prev_td(day))
            if L is None:
                rec['log'].append([code, 'R-09 名單缺，不據以出場'])
            elif code in L['codes'] and not h['changed']:
                h['changed'] = True; rec['log'].append([code, 'R-09 變更交易方法 → 出場'])
            r = self.inp.row(day, code)
            if r and r['delisted']:
                px = r['close'] if r['close'] else h['last']
                self._sell(a, acct, code, h, day, px, rec, cost, settle=True); continue
            due = h['changed'] or day >= self.inp.next_td(h['end'])
            if not due: continue
            if not r or not r['traded']:
                rec['log'].append([code, '出場順延：無成交']); h['tried'] = True; continue
            lu, ld = (r['limit_up'], r['limit_down']) if r['limit_up'] else limit_prices(r['prev_close'] or h['last'])
            if r['open'] <= ld + 1e-9:
                rec['log'].append([code, '出場順延：開盤跌停']); h['tried'] = True; continue
            self._sell(a, acct, code, h, day, r['open'], rec, cost)

    def _sell(self, a, acct, code, h, day, px, rec, cost, settle=False):
        sh = h['shares']
        if settle:
            fee = fee_of(split_orders(sh, -1), px, cost.mult); tax = TAX_STOCK * sh * px * cost.mult; slip = 0.0
        else:
            fee, tax, slip = cost.stock(code, day, sh, px, -1, None if h['tried'] else 'drop')
        net = sh * px - fee - tax - slip
        del a['hold'][code]
        rec['trades'].append([day, code, 'S', sh, px, round(fee, 6), round(tax, 6), round(slip, 6)])
        if acct == 'A':
            need = max(0.0, RESERVE_W * a['nav_prev'] - a['reserve'] - sum(x for _, x in a['pending']))
            top = min(need, net)
            if top > 0: a['pending'].append([self.inp.td(day, 2), top])      # T+2 才可用
            net -= top
        a['cash'] += net
        a['buy_etf'] = True

    # ---- R-02／R-03／R-06／R-07 進場
    def _entries(self, a, acct, cm, day, rec, cost, evs, p_etf):
        for ev in evs:
            code = ev['code']; tag = f"{ev['market']}:{code}:{ev['start']}"
            if acct in ('P', 'N', 'L') and not ev['first']:
                continue
            if code in a['hold']: rec['log'].append([tag, 'R-06(a) 已持有']); continue
            if len(a['hold']) >= SLOTS: rec['log'].append([tag, 'R-03 名額不足']); continue
            r = self.inp.row(day, code)
            if not r or not r['traded']: rec['log'].append([tag, 'R-02 無開盤價／停牌']); continue
            lu, ld = (r['limit_up'], r['limit_down']) if r['limit_up'] else limit_prices(r['prev_close'] or r['open'])
            if r['open'] >= lu - 1e-9: rec['log'].append([tag, 'R-02 開盤漲停']); continue
            px = r['open']
            target = W * a['nav_prev']
            cap_b = PART * min(ev['avg20'], r['value'] or 0.0)
            second = (acct == 'A' and not ev['first'])
            if second:
                avail = a['reserve']
            else:
                avail = a['cash'] + (a['etf'] * p_etf * (1 - cost.etf_sell_rate()) if p_etf else 0.0)
            approved = min(target, cap_b, DAY_CAP_SH * px, avail)
            if approved < 0.5 * target: rec['log'].append([tag, 'R-06(c) 不到一半']); continue
            sh = min(int(math.floor(approved / px + 1e-9)), DAY_CAP_SH)
            if sh <= 0: rec['log'].append([tag, '股價高於核定金額']); continue
            c = cost.stock(code, day, sh, px, 1, 'pick')
            if c is None: rec['log'].append([tag, '4.2 D 級不可交易']); continue

            def need_of(n):
                f, t_, s = cost.stock(code, day, n, px, 1, 'pick'); return n * px + f + t_ + s, (f, t_, s)
            need, parts = need_of(sh)
            if second:
                while sh > 0 and need > a['reserve'] + 1e-9:
                    sh -= 1
                    if sh: need, parts = need_of(sh)
                if sh <= 0: rec['log'].append([tag, '準備金不足']); continue
                a['reserve'] -= need
            else:
                if a['cash'] < need and p_etf and a['etf'] > 0:
                    k = int(math.ceil((need - a['cash']) / (p_etf * (1 - cost.etf_sell_rate())) - 1e-12))
                    k = min(max(k, 1), a['etf'])
                    f, t_, s = cost.etf(k, p_etf, -1)
                    a['etf'] -= k; a['cash'] += k * p_etf - f - t_ - s
                    rec['trades'].append([day, ETF, 'S', k, p_etf, round(f, 6), round(t_, 6), round(s, 6)])
                while sh > 0 and need > a['cash'] + 1e-9:
                    sh -= 1
                    if sh: need, parts = need_of(sh)
                if sh <= 0:
                    rec['log'].append([tag, '資金不足']); a['buy_etf'] = True; continue
                a['cash'] -= need
            f, t_, s = parts
            a['hold'][code] = {'market': ev['market'], 'start': ev['start'], 'orig_end': ev['end'], 'end': ev['end'],
                               'shares': sh, 'entry': day, 'ext_keys': [], 'ext_ends': [], 'changed': False,
                               'tried': False, 'last': px, 'second': second}
            rec['trades'].append([day, code, 'B', sh, px, round(f, 6), round(t_, 6), round(s, 6)])
            if sh >= DAY_CAP_SH: rec['log'].append([tag, 'R-07 達 29,000 股上限'])

    def _buy_etf(self, a, day, rec, cost, p):
        cash = a['cash']
        n = int(math.floor(cash / (p * (1 + FEE_RATE + SLIP_ETF + cost.extra) * cost.mult + 1e-12)))
        while n > 0:
            f, t_, s = cost.etf(n, p, 1)
            if n * p + f + s <= cash + 1e-9: break
            n -= 1
        if n > 0:
            a['etf'] += n; a['cash'] -= n * p + f + s
            rec['trades'].append([day, ETF, 'B', n, p, round(f, 6), 0.0, round(s, 6)])
        a['buy_etf'] = False

    def _close(self, a, day):
        v = a['cash'] + a['reserve'] + sum(x for _, x in a['pending'])
        r = self.inp.row(day, ETF)
        if r and r['traded'] and r['close']: a['last_px'][ETF] = r['close']
        v += a['etf'] * a['last_px'].get(ETF, 0.0)
        for code, h in a['hold'].items():
            rr = self.inp.row(day, code)
            if rr and rr['traded'] and rr['close']: h['last'] = rr['close']
            v += h['shares'] * h['last']
        a['nav_prev'] = v; a['nav'] = v


# ---------------------------------------------------------------- 序列化
def dump(obj):
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode='wb', mtime=0) as g: g.write(raw)
    return buf.getvalue()


def load(b): return json.loads(gzip.decompress(b).decode('utf-8'))


def load_cfg(p):
    cfg = json.loads(Path(p).read_text(encoding='utf-8'))
    for k in ('base_date', 'strategy_start', 'markets'):
        if k not in cfg: raise EngineError(ERR_INPUT, f'config 缺 {k}')
    return cfg


def load_spec(p):
    p = Path(p)
    if sha256_file(p) != MODEL_SPEC_SHA: raise EngineError(ERR_SHA, 'model_spec.json sha 不符')
    return json.loads(p.read_text(encoding='utf-8'))


def days_between(inp, a, b):
    return [d for d in inp.cal if a < d <= b]


def engine_sha(): return sha256_file(__file__)


# ---------------------------------------------------------------- 指令
def cmd_daily(args):
    cfg = load_cfg(args.config); spec = load_spec(args.model_spec)
    sealed = Path(args.sealed); sealed.mkdir(parents=True, exist_ok=True)
    inp = Inputs(args.inputs, args.date, cfg['strategy_start'], sealed_dir=sealed, daily_target=args.date)
    if args.date not in inp.sealed_days: raise EngineError(ERR_INPUT, f'{args.date} 封存輸入缺')
    prior = sorted(p.stem for p in sealed.glob('*.bin') if p.stem < args.date)
    if (sealed / f'{args.date}.bin').exists(): raise EngineError(ERR_ORDER, '當日輸出已存在')
    eng = Engine(inp, cfg, spec)
    if prior:
        st = load((sealed / f'{prior[-1]}.bin').read_bytes())['state']
        if st['engine'] != ENGINE_VERSION: raise EngineError(ERR_STATE, '狀態檔引擎版本不符')
    else:
        if args.date < cfg['strategy_start']: raise EngineError(ERR_ORDER, '早於 strategy_start')
        st = eng.init_state()
    days = []
    for d in days_between(inp, st['last_day'], args.date):
        days.append(eng.step(st, d))
    blob = dump({'engine': ENGINE_VERSION, 'engine_sha': engine_sha(), 'day': args.date, 'days': days, 'state': st})
    p = sealed / f'{args.date}.bin'
    with open(p, 'xb') as f: f.write(blob)
    sh = sha256_bytes(blob)
    log = sealed / 'SEALED_LOG.csv'
    new = not log.exists()
    with open(log, 'a', encoding='utf-8', newline='') as f:
        if new: f.write('day,sha256,engine_sha\n')
        f.write(f'{args.date},{sh},{engine_sha()}\n')
    print(f'written {p.name} sha256 {sh}')


def replay(inputs, cfg, spec, until, variant='base', sealed_dir=None, extra_gaps=()):
    inp = Inputs(inputs, until, cfg['strategy_start'], extra_gaps=extra_gaps, sealed_dir=sealed_dir)
    eng = Engine(inp, cfg, spec, variant)
    st = eng.init_state()
    days = [eng.step(st, d) for d in days_between(inp, st['last_day'], until) if d >= cfg['strategy_start']]
    return {'engine': ENGINE_VERSION, 'engine_sha': engine_sha(), 'variant': variant, 'until': until, 'days': days, 'state': st}


def cmd_replay(args):
    cfg = load_cfg(args.config); spec = load_spec(args.model_spec)
    gaps = []
    if args.extra_gaps: gaps = [l.strip() for l in Path(args.extra_gaps).read_text(encoding='utf-8').splitlines() if l.strip()]
    out = replay(args.inputs, cfg, spec, args.until, args.variant, args.sealed, gaps)
    blob = dump(out)
    with open(args.out, 'xb') as f: f.write(blob)
    print(f'written {args.out} sha256 {sha256_bytes(blob)}')


def flatten(days):
    tr, nav = [], {}
    for d in days:
        for pid, rec in d['paths'].items():
            for t in rec['trades']: tr.append((t[0], pid, t[1], t[2], t[3]))
            nav[(d['day'], pid)] = rec['nav']
    return sorted(tr), nav


def compare(replay_out, sealed_dir):
    days = []
    for p in sorted(Path(sealed_dir).glob('*.bin')):
        if p.stem > replay_out['until']: continue
        days.extend(load(p.read_bytes())['days'])
    t1, n1 = flatten(replay_out['days']); t2, n2 = flatten(days)
    issues = []
    if t1 != t2: issues.append(f'成交不一致：replay {len(t1)} 筆、逐日 {len(t2)} 筆')
    if set(n1) != set(n2): issues.append('淨值日期／路徑不一致')
    worst = max((abs(n1[k] - n2[k]) for k in n1.keys() & n2.keys()), default=0.0)
    if worst > 1.0: issues.append(f'淨值差 {worst:.4f} > 1 元')
    return issues, worst


def cmd_compare(args):
    out = load(Path(args.replay).read_bytes())
    issues, worst = compare(out, args.sealed)
    if issues:
        print('不一致：' + '；'.join(issues)); return 1
    print(f'一致：成交完全相同，最大淨值差 {worst:.6f} 元'); return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description='C4-D 逐日引擎')
    sp = ap.add_subparsers(dest='cmd', required=True)
    for name in ('daily', 'replay'):
        s = sp.add_parser(name)
        s.add_argument('--inputs', required=True); s.add_argument('--config', required=True)
        s.add_argument('--model-spec', default=str(DEFAULT_SPEC))
    sp.choices['daily'].add_argument('--sealed', required=True); sp.choices['daily'].add_argument('--date', required=True)
    r = sp.choices['replay']
    r.add_argument('--until', required=True); r.add_argument('--out', required=True)
    r.add_argument('--variant', default='base', choices=sorted(VARIANTS))
    r.add_argument('--sealed', default=None, help='用於判定引擎輸出缺日（只檢查檔案存在，不開啟）')
    r.add_argument('--extra-gaps', default=None)
    c = sp.add_parser('compare'); c.add_argument('--replay', required=True); c.add_argument('--sealed', required=True)
    args = ap.parse_args(argv)
    try:
        if args.cmd == 'daily': cmd_daily(args); return 0
        if args.cmd == 'replay': cmd_replay(args); return 0
        return cmd_compare(args)
    except EngineError as e:
        print(f'error {e.code}'); return e.code


if __name__ == '__main__':
    sys.exit(main())
