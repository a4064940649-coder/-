#!/usr/bin/env python3
"""C4-D 逐日引擎 v0.4（PREREG v2.0 草稿第 7.4、7.5 節；R-01～R-10、5.2 候選、第六節成本；D-085 ④、D-086 H-1～H-4、D-087 ②③④、D-088 ①、D-089）。

只讀封存輸入 agents/c4d/forward/inputs/（明文＋MANIFEST sha 鏈；格式 agents/c4d/ARCHIVE_FORMAT.txt「C4D-ARCHIVE-1」），不連網、不讀其他資料、不讀任何先前輸出。
路徑＝4 帳戶（P、N、L、A）× 2 成本版本（COST_RULES 4.1、4.2）＝8 條；壓力（+0.2%）與成本×2 只在 replay 以 --variant 產生。

指令（每次執行都追加 --ops-log）：
  daily    每日例行程序：自 strategy_start 只用 inputs/ 全部重播到 --date，把 --date 當日正規化輸出的完整 sha256 與股數 sha256 追加到 SEALED_LOG；
           核對先前各日：股數 sha 不符 → error 6；只有完整 sha 不同（金額浮點）→ 照寫並記 OPS_LOG。不存、不印任何數值。
  replay   評估日（MON）：重播到 --until（--late-gaps 加逾時缺日 → 判定用；不加 → 一致性用）。
  compare  評估日（MON）：7.4(d) 容差（D-087 ④）：股數 sha 須與 SEALED_LOG 全等；只有金額 sha 不同的日子，以 --ref-replay（逐日執行機器上的重播，
           完整 sha 須與 SEALED_LOG 全等）核對每日淨值差 ≤ 1 元。sha 只作完整性。
  replay／compare 只在 config 的評估日表允許的日子執行（D-085 ④），否則 error 7。

封存缺日：無 MANIFEST、MANIFEST missing 含 prices（或未知類別）、所在年度日曆尚未封存（D-087 ②）、或列在 --late-gaps。
只缺 etf_0050_events → 照常交易，除息待資料封存後補入帳（D-087 ③、H-1）。日曆可由封存日追加 calendar_<年>.txt（列入 MANIFEST）。
v0.4：0050 分割只對除權前一日持股補股；0050 開盤 < 前一封存收盤×0.6 而分割事件未封存 → 封存缺（D-089 A-1）。
參考價：官方參考價檔 ref_official.csv → 比價日 ref_price；不比價（no_compare＝1）而無官方值 → 不進場、出場順延（D-089 B-3）。
下市：第一個帶標示的封存日以最後有價格列收盤結算，記結算基準日（D-089 B-4）；標示但有價格列 → 不認標示並記 anomalies（N-2）。
config.python_version 鎖定執行環境，不符 → SEALED_LOG status env_mismatch（D-088 ①）。
"""
import argparse, csv, gzip, hashlib, io, json, math, os, platform, re, sys, datetime as dt
from bisect import bisect_left
from pathlib import Path

ENGINE_VERSION = 'c4d-engine 0.4 (PREREG v2.0)'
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
SIGMA_FALLBACK = 0.05            # 6.3（v1.8）：σ60 不足 40 個報酬時取嚴
DELIST_NOROW_DAYS = 20           # R-09 下市細則 (4)
CODE_RE = re.compile(r'^[1-9]\d{3}$')   # U-02（D-085 ①）
TIERS_42 = ((5e8, 0.0015), (1e8, 0.0030), (3e7, 0.0050))   # COST_RULES 4.2
D_EXIT_42 = 0.0070               # 6.3：4.2 出場遇 D 級
MODEL_SPEC_SHA = '3f313582e11d6eb34dcd8e99fcc01914dd130f2d81fe97c9a62d3008c5d27b76'
DEFAULT_SPEC = Path(__file__).resolve().parents[2] / 'o_exec_capacity_tiers' / 'data' / 'model_spec.json'
MARKETS = {'twse': 'TWSE', 'tpex': 'TPEX', 'TWSE': 'TWSE', 'TPEX': 'TPEX'}
FEEDS = {'fulldelivery_twse': 'TWSE', 'chtm_tpex': 'TPEX'}
NO_TS = '0000-00-00T00:00:00Z'   # _init 歷史紀錄缺時間戳：仍計入回看（D-086）
FORMAT = 'C4D-ARCHIVE-1'          # ARCHIVE_FORMAT.txt（D-087）
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
CAL_RE = re.compile(r'^calendar_(\d{4})\.txt$')     # D-087 ②：封存日追加的年度日曆
PRICE_COLS = ('code', 'market', 'open', 'close', 'value', 'ref_price', 'no_compare', 'delisted')   # no_compare：README 假設 A1
REF_FILE = 'ref_official.csv'    # 官方不比價日參考價檔（README 假設 A2；D-089 B-3）
REF_COLS = ('date', 'code', 'market', 'ref_price', 'kind', 'source')
SPLIT_GUARD = 0.6                # D-089 A-1：0050 開盤 < 前一封存收盤 × 0.6 且無已封存分割事件 → 封存缺
NONGAP_MISSING = {'etf_0050_events', 'ref_official'}   # 只缺這些 → 照常交易（D-087 ③；參考價缺依 B-3 逐檔不進場、出場順延）
NAV_TOL = 1.0                    # 7.4(d) 容差：每日淨值差 ≤ 1 元（D-087 ④）

ERR_INPUT, ERR_SHA, ERR_ORDER, ERR_CHAIN, ERR_EVAL = 2, 3, 5, 6, 7
NOW = lambda: dt.datetime.now(dt.timezone.utc)      # 測試可替換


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
    """ISO 時間 → 'YYYY-MM-DDTHH:MM:SSZ'（UTC）；也接受 20261209T051610219Z。空值回 None。"""
    if s is None: return None
    s = str(s).strip()
    if not s: return None
    m = re.match(r'^(\d{8})T(\d{6})\d*Z$', s)
    if m:
        t = dt.datetime.strptime(m.group(1) + m.group(2), '%Y%m%d%H%M%S').replace(tzinfo=dt.timezone.utc)
    else:
        t = dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
        if t.tzinfo is None: raise EngineError(ERR_INPUT, f'時間缺時區：{s}')
    return t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def taipei_date(utc):
    t = dt.datetime.strptime(utc, '%Y-%m-%dT%H:%M:%SZ') + dt.timedelta(hours=8)
    return t.date().isoformat()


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


def fnum(v):
    v = (v or '').strip() if isinstance(v, str) else v
    if v in ('', None, 'nan', 'NaN', '--', '-'): return None
    return float(str(v).replace(',', ''))


# ---------------------------------------------------------------- 封存輸入
class Inputs:
    def __init__(self, root, until, first_day, late_gaps=()):
        self.root = Path(root)
        self.until = until
        self.prices = {}          # day -> {code: row}
        self.disp = []            # 處置公告列（src＝封存日或 '_init'）
        self.lists = []           # 全額交割／變更交易方法名單檔
        self.etf_events = {}      # (date, kind) -> {'cash' 或 'ratio', 'src'}
        self.coverage = []        # (market 或 None, 起, 迄, recv, src)
        self.sealed_days = set()
        self.manifest_sha = {}
        self.late_gaps = set(late_gaps)
        self.gap_reason = {}      # day -> 封存缺原因（只供記錄）
        self.etf_missing_days = set()
        self.ref_off = {}         # (date, market, code) -> [(src, ref)]（D-089 B-3）
        self.anomalies = []       # [day, code, 說明]：資料不一致（不印數值）
        self.asof = None          # 引擎逐日設定；向前查日曆只用 asof 當時已封存的年度（D-087 ②）
        prev_sha = self._load_init()
        # 依目錄日期走訪（MANIFEST 鏈＝上一個存在者）；日曆可由封存日追加（calendar_<年>.txt）
        dirs = sorted(p.name for p in self.root.iterdir() if p.is_dir() and DATE_RE.match(p.name)
                      and first_day <= p.name <= until)
        for d in dirs:
            dd = self.root / d
            man = dd / 'MANIFEST.json'
            if not man.exists(): continue       # 輸入缺 → 封存缺日
            m = json.loads(man.read_text(encoding='utf-8'))
            if m.get('format', FORMAT) != FORMAT: raise EngineError(ERR_INPUT, f'{d} MANIFEST format 不符')
            if m.get('prev_manifest_sha256') != prev_sha:
                raise EngineError(ERR_SHA, f'{d} MANIFEST 鏈不符')
            prev_sha = sha256_file(man); self.manifest_sha[d] = prev_sha
            self._verify(dd, m)
            if d in self.late_gaps: self.gap_reason[d] = '逾時（--late-gaps）'; continue
            self._calendar_from(dd, m, d)                       # 先讀日曆（同日到者當日可用）
            if int(d[:4]) > self.cal_year_end:
                self.gap_reason[d] = '缺年度日曆'; continue      # D-087 ②
            if d not in self.idx: raise EngineError(ERR_INPUT, f'{d} 不是交易日')
            miss = set(m.get('missing') or [])
            if miss - NONGAP_MISSING:                            # D-087 ③：價格缺（或未知類別）→ 整日封存缺
                self.gap_reason[d] = '缺：' + ','.join(sorted(miss)); continue
            self._load_day(d, dd, m, etf='etf_0050_events' not in miss)
            if 'etf_0050_events' in miss: self.etf_missing_days.add(d)   # 只缺 0050 事件 → 照常交易、除息延後（H-1）
            self.sealed_days.add(d)
        self._dedupe()
        self._split_guard(first_day)

    # ---- 共用
    def _csv(self, p):
        if str(p).endswith('.gz'):
            with gzip.open(p, 'rt', encoding='utf-8', newline='') as f: return list(csv.DictReader(f))
        with open(p, encoding='utf-8', newline='') as f: return list(csv.DictReader(f))

    def _verify(self, d, m):
        for e in m.get('files', []):
            p = d / e['path']
            if not p.exists() or sha256_file(p) != e['sha256']:
                raise EngineError(ERR_SHA, f'sha 不符：{p}')

    def _acq(self, m):
        return {e['path']: norm_utc(e.get('acquired_utc')) for e in m.get('files', [])}

    def _price_row(self, r):
        """ARCHIVE_FORMAT 三-1：code,market,open,close,value,ref_price,limit,delisted。ref_price＝close − change（官方參考價，
        除權息日即除權息參考價）；漲跌停價由引擎以 ref_price ±10% 依跳動自算；limit 欄不讀。"""
        for c in PRICE_COLS:
            if c not in r: raise EngineError(ERR_INPUT, f'價格檔缺 {c} 欄')
        o = {'code': r['code'].strip(), 'market': MARKETS.get(r.get('market', '').strip(), r.get('market', '').strip())}
        for k in ('open', 'close', 'value'): o[k] = fnum(r.get(k))
        o['prev_close'] = fnum(r.get('ref_price'))
        o['no_compare'] = (r.get('no_compare') or '0').strip() == '1'
        o['delisted'] = (r.get('delisted') or '0').strip() == '1'
        has_px = o['open'] is not None and o['close'] is not None
        o['anomaly'] = o['delisted'] and has_px       # MON N-2／D-089 C-3：旗標日之後不得有價格列 → 不認旗標、記錄
        if o['anomaly']: o['delisted'] = False
        o['traded'] = has_px and not o['delisted']
        return o

    def _rows(self, rows, day):
        out = {}
        for r in rows:
            o = self._price_row(r); out[o['code']] = o
            if o['anomaly']: self.anomalies.append([day, o['code'], '下市標示但有價格列：不認標示'])
        return out

    def ref(self, day, code):
        """D-089 B-3 當日參考價：(1) 官方參考價檔（封存日 ≤ day）有該股 → 用之；(2) 不比價（no_compare＝1）而官方檔沒有 → None；
        (3) 比價日 → ref_price（＝收盤 − 漲跌價差＝前一日收盤）；空白 → None。None → 不進場、出場順延（取嚴）。"""
        r = self.row(day, code)
        if r is None: return None
        off = [(src, v) for src, v in self.ref_off.get((day, r['market'], code), []) if available(src, day)]
        if off: return max(off, key=lambda x: '' if x[0] == '_init' else x[0])[1]
        if r['no_compare']: return None
        return r['prev_close']

    def _refs_from(self, p, src):
        if not p.exists(): return
        rows = self._csv(p)
        if rows and any(c not in rows[0] for c in REF_COLS): raise EngineError(ERR_INPUT, f'{REF_FILE} 欄位不符')
        for r in rows:
            v = fnum(r['ref_price'])
            if v is None or v <= 0: raise EngineError(ERR_INPUT, f'{REF_FILE} 參考價空白或非正：{r["date"]} {r["code"]}')
            k = (r['date'].strip(), MARKETS.get(r['market'].strip(), r['market'].strip()), r['code'].strip())
            self.ref_off.setdefault(k, []).append((src, v))

    def _split_guard(self, first_day):
        """D-089 A-1：0050 開盤 < 前一個已接受封存日收盤 × 0.6，而 (前一封存日, 當日] 內沒有已封存（src ≤ 當日）的分割事件
        → 當日記封存缺（分割資料未及時封存），直到分割事件封存為止。"""
        last = last_day = None
        for d in self.cal:
            if d >= first_day: break
            r = self.row(d, ETF)
            if r and r['traded']: last, last_day = r['close'], d
        for d in sorted(self.sealed_days):
            r = self.row(d, ETF)
            if not (r and r['traded']): continue
            if last is not None and r['open'] < SPLIT_GUARD * last:
                known = [ex for (ex, k), e in self.etf_events.items()
                         if k == '分割' and available(e['src'], d) and (last_day is None or last_day < ex <= d)]
                if not known:
                    # 價格不用（評價停在最近封存價、V60 計 0）；同日已及時封存的公告與名單照用（非封存失敗，不是 7.4(c) 的缺檔）
                    self.sealed_days.discard(d); self.prices.pop(d, None); self.gap_reason[d] = '0050 疑似分割、分割資料未封存'; continue
            last, last_day = r['close'], d

    def _calendar_from(self, base, m, src):
        """D-087 ②：封存日可追加 calendar_<年>.txt（列入 MANIFEST）；只能接在現有日曆最後一年之後；已涵蓋年度須逐字相同。"""
        for rel in sorted(e['path'] for e in m.get('files', [])):
            mm = CAL_RE.match(rel)
            if not mm: continue
            y = int(mm.group(1))
            days = [l.strip() for l in (base / rel).read_text(encoding='utf-8').splitlines() if l.strip()]
            if not days or days != sorted(set(days)) or any(not DATE_RE.match(x) or int(x[:4]) != y for x in days):
                raise EngineError(ERR_INPUT, f'{rel} 格式錯')
            if y <= self.cal_year_end:
                if [x for x in self.cal if int(x[:4]) == y] != days: raise EngineError(ERR_INPUT, f'{rel} 與已封存日曆不同')
                continue
            if y != self.cal_year_end + 1: raise EngineError(ERR_INPUT, f'{rel} 年度不連續')
            self.cal += days; self.idx = {d: i for i, d in enumerate(self.cal)}
            self.cal_year_end = y; self.cal_years.append((y, days[-1], src))

    def cal_end_at(self, day):
        """day 當時（封存日 ≤ day）已可用的日曆最後一日。"""
        return max(last for y, last, src in self.cal_years if available(src, day))

    def _disp(self, r, recvs, src, no_ts_ok=False):
        o = {'market': MARKETS.get(r.get('market', '').strip(), r.get('market', '').strip()),
             'code': (r.get('code') or r.get('stock_id') or '').strip(), 'name': (r.get('name') or '').strip(),
             'sec_kind': (r.get('sec_kind') or '').strip(), 'announce_date': (r.get('announce_date') or '').strip(),
             'start': (r.get('start_date') or r.get('start') or '').strip(), 'end': (r.get('end_date') or r.get('end') or '').strip(),
             'text': ' '.join((r.get(f) or '') for f in ('reason', 'measure', 'content', 'upstream_reason'))}
        rec = [x for x in recvs if x]
        if not rec:
            if not no_ts_ok: raise EngineError(ERR_INPUT, f'處置列缺時間戳：{o["code"]} {o["start"]}')
            rec = [NO_TS]                         # D-086：_init 缺時間戳仍計入回看
        o['recv'] = min(rec); o['src'] = src
        return o

    def _lists_from(self, base, m, src):
        acq = self._acq(m)
        for rel, a in sorted(acq.items()):
            parts = Path(rel).parts
            if len(parts) != 3 or parts[0] != 'lists': continue
            feed = parts[1]
            if feed not in FEEDS: raise EngineError(ERR_INPUT, f'未知名單 feed：{feed}')
            if a is None: raise EngineError(ERR_INPUT, f'名單檔缺取得時間戳：{rel}')
            rows = self._csv(base / rel)
            dd = parts[2].split('__')[0]
            if feed == 'chtm_tpex':
                codes = [x['stock_id'].strip() for x in rows if (x.get('changed') or '').strip() == '1' or (x.get('managed') or '').strip() == '1']
            else:
                codes = [x['stock_id'].strip() for x in rows]
            self.lists.append({'market': FEEDS[feed], 'data_date': dd, 'acq': a, 'codes': frozenset(codes), 'src': src})

    def _etf_events_from(self, p, src):
        """ARCHIVE_FORMAT 三-5：息 → value＝每股息值；分割 → factor＝每 1 股變成 factor 股（取最接近整數，須 ≥ 2）。"""
        if not p.exists(): return
        for r in self._csv(p):
            k = (r['date'].strip(), r['kind'].strip())
            if k in self.etf_events: continue
            if k[1] == '息':
                self.etf_events[k] = {'cash': float(r['value']), 'src': src}
            elif k[1] == '分割':
                f = float(r['factor'])
                if f < 2 - 1e-9 or abs(f - round(f)) > 1e-6: raise EngineError(ERR_INPUT, f'0050 分割 factor 非整數倍：{k[0]}')
                self.etf_events[k] = {'ratio': int(round(f)), 'src': src}
            else:
                raise EngineError(ERR_INPUT, f'0050 事件 kind 未知：{k[1]}')

    # ---- _init
    def _load_init(self):
        ini = self.root / '_init'
        man = ini / 'MANIFEST.json'
        if not man.exists(): raise EngineError(ERR_INPUT, '_init/MANIFEST.json 缺')
        m = json.loads(man.read_text(encoding='utf-8')); self._verify(ini, m)
        if m.get('format', FORMAT) != FORMAT: raise EngineError(ERR_INPUT, '_init MANIFEST format 不符')
        cal = ini / 'calendar.txt'
        if not cal.exists(): raise EngineError(ERR_INPUT, '_init/calendar.txt 缺')
        self.cal = [l.strip() for l in cal.read_text(encoding='utf-8').splitlines() if l.strip()]
        if not self.cal or self.cal != sorted(set(self.cal)): raise EngineError(ERR_INPUT, 'calendar.txt 未排序或重複')
        self.idx = {d: i for i, d in enumerate(self.cal)}
        self.cal_year_end = int(self.cal[-1][:4])       # _init 日曆涵蓋到最後一年 12/31（ARCHIVE_FORMAT 三-6）
        self.cal_years = [(self.cal_year_end, self.cal[-1], '_init')]
        p = ini / 'prices_hist.csv.gz'
        if p.exists():
            for r in self._csv(p):
                o = self._price_row(r); self.prices.setdefault(r['date'].strip(), {})[o['code']] = o
        p = ini / 'disposal_history.csv'
        if p.exists():
            for r in self._csv(p):
                bl = (r.get('baseline') or '').strip() == '1'
                self.disp.append(self._disp(r, [norm_utc(r.get('received_utc')),
                                                None if bl else norm_utc(r.get('upstream_commit_time'))], '_init', no_ts_ok=True))
        self._lists_from(ini, m, '_init')
        p = ini / 'coverage.json'
        if p.exists():
            c = json.loads(p.read_text(encoding='utf-8'))
            for mk in ('TWSE', 'TPEX'):
                cc = c.get(mk)                          # ARCHIVE_FORMAT 三-9：{"TWSE": {start, end}, "TPEX": {...}}
                if cc: self.coverage.append((mk, cc['start'], cc['end'], NO_TS, '_init'))
        self._etf_events_from(ini / 'etf_0050_events.csv', '_init')
        self._refs_from(ini / REF_FILE, '_init')
        return sha256_file(man)

    # ---- 每日
    def _load_day(self, d, dd, m, etf=True):
        pf = dd / f'prices_{d}.csv.gz'
        if not pf.exists(): raise EngineError(ERR_INPUT, f'{d} 價格檔缺')
        self.prices[d] = self._rows(self._csv(pf), d)
        for rel in sorted(e['path'] for e in m.get('files', [])):
            parts = Path(rel).parts
            if parts[0] == 'disp' and len(parts) == 2:
                stem = Path(parts[1]).stem
                ts, mk = stem.split('_', 1)
                snap_recv = norm_utc(ts); mk = MARKETS[mk]
                for r in self._csv(dd / rel):
                    self.disp.append(self._disp(r, [norm_utc(r.get('received_utc')) or snap_recv], d))
                # 14.1(1)：快照涵蓋 [基準日 − 30 日曆日, 基準日]，基準日＝收到時的台北日期
                base = taipei_date(snap_recv)
                start = (dt.date.fromisoformat(base) - dt.timedelta(days=30)).isoformat()
                self.coverage.append((mk, start, base, snap_recv, d))
        p = dd / 'disp_upstream_firstseen.csv'
        if p.exists():
            for r in self._csv(p):
                bl = (r.get('baseline') or '').strip() == '1'
                self.disp.append(self._disp(r, [norm_utc(r.get('received_utc')),
                                                None if bl else norm_utc(r.get('upstream_commit_time'))], d))
        self._lists_from(dd, m, d)
        if etf: self._etf_events_from(dd / 'etf_0050_events.csv', d)
        self._refs_from(dd / REF_FILE, d)

    def _dedupe(self):
        seen = {}
        srck = lambda o: '' if o['src'] == '_init' else o['src']
        for o in self.disp:
            k = tuple(sorted((kk, vv) for kk, vv in o.items() if kk != 'src'))
            if k not in seen or srck(o) < srck(seen[k]): seen[k] = o
        self.disp = sorted(seen.values(), key=lambda o: (o['recv'], o['market'], o['code'], o['start'], o['end'], o['text']))

    # ---- 日曆
    def td(self, day, k):
        i = self.idx.get(day)
        if i is None:
            i = bisect_left(self.cal, day)
            if k > 0: k -= 1
        j = i + k
        if j < 0 or j >= len(self.cal): raise EngineError(ERR_INPUT, f'日曆不足：{day}{k:+d}')
        return self.cal[j]

    def prev_td(self, day): return self.td(day, -1)

    def next_td_pit(self, day):
        """向前一個交易日，只用 asof 當時已封存的日曆（D-087 ②）；超出 → None。"""
        i = self.idx.get(day)
        j = (i + 1) if i is not None else bisect_left(self.cal, day)
        if j >= len(self.cal) or self.cal[j] > self.cal_end_at(self.asof): return None
        return self.cal[j]

    def row(self, day, code):
        return self.prices.get(day, {}).get(code)


def available(src, day):
    return src == '_init' or src <= day


# ---------------------------------------------------------------- 統計（V60、σ60、名次）
class Stats:
    def __init__(self, inp):
        self.inp = inp; self._vol = {}; self._rank = {}; self._sig = {}

    def window(self, end_day, n):
        i = self.inp.idx.get(end_day)
        if i is None: i = bisect_left(self.inp.cal, end_day) - 1
        if i - n + 1 < 0: return None
        return self.inp.cal[i - n + 1:i + 1]

    def vol(self, code, end_day):
        """(V60, 有成交日數, 20 日均值)；缺日成交值 0、不算有成交（C-S3）。"""
        k = (code, end_day)
        if k not in self._vol:
            win = self.window(end_day, 60)
            if win is None: self._vol[k] = (None, 0, None)
            else:
                vals, cnt = [], 0
                for d in win:
                    r = self.inp.row(d, code)
                    if r and r['traded'] and r['value']: vals.append(r['value']); cnt += 1
                    else: vals.append(0.0)
                self._vol[k] = (sum(vals) / 60.0, cnt, sum(vals[-20:]) / 20.0)
        return self._vol[k]

    def sigma(self, code, end_day):
        k = (code, end_day)
        if k not in self._sig:
            rs = []
            for d in self.window(end_day, 60) or []:
                r = self.inp.row(d, code)
                pc = self.inp.ref(d, code) if r and r['traded'] else None
                if pc and r['close']: rs.append(r['close'] / pc - 1)      # 不比價且無官方參考價 → 該日報酬不計
            if len(rs) >= 40:
                m = sum(rs) / len(rs)
                self._sig[k] = math.sqrt(sum((x - m) ** 2 for x in rs) / (len(rs) - 1))
            else:
                self._sig[k] = None
        return self._sig[k]

    def rank(self, code, day):
        if day not in self._rank:
            vs = []
            for c, r in self.inp.prices.get(day, {}).items():
                if c == ETF or not r['traded'] or not r['close'] or r['close'] < 10: continue
                v = self.vol(c, day)[0]
                if v is not None and v >= 1e7: vs.append((-v, c))
            vs.sort()
            self._rank[day] = {c: i + 1 for i, (_, c) in enumerate(vs)}
        return self._rank[day].get(code)


# ---------------------------------------------------------------- 成本
class Cost:
    def __init__(self, model, spec, stats, inp, mult=1.0, extra=0.0):
        self.model, self.stats, self.inp, self.mult, self.extra = model, stats, inp, mult, extra
        self.B = spec['oa']['coef']; self.K = spec['oa']['kappa']
        od = spec['odd']; self.ope, self.ore, self.obuy = od['price_edges'], od['rank_edges'], od['buy']
        self.sigma_fallbacks = 0

    def _odd(self, pc, rk):
        i = sum(1 for e in self.ope if pc >= e)
        j = sum(1 for e in self.ore if (rk if rk is not None else 1e9) >= e)
        return self.obuy[i][j]

    def stock_slip_rate(self, code, day, shares, price, side, flag):
        """單邊滑價率；flag：'pick'、'drop' 或 None（順延日）。回傳 None ＝ 4.2 D 級買進不可交易。"""
        prev = self.inp.prev_td(day)
        r = self.inp.row(day, code)
        pc = self.inp.ref(day, code) or price
        v60 = self.stats.vol(code, prev)[0] or 0.0
        tk = tick(pc) / pc
        oddfrac = 1.0 if shares < LOT else (shares % LOT) / shares
        if self.model == '4.1':
            rk = self.stats.rank(code, prev)
            sg = self.stats.sigma(code, prev)
            if sg is None: sg = SIGMA_FALLBACK; self.sigma_fallbacks += 1
            gap = abs(price / pc - 1) if pc else 0.0
            x = [1.0, math.log(max(rk if rk is not None else 1e4, 1)), math.log(pc), math.log(max(sg, 1e-4)), gap,
                 1.0 if flag == 'pick' else 0.0, 1.0 if flag == 'drop' else 0.0]
            oa = max(v60, 0.0) * self.K * math.exp(sum(b * xx for b, xx in zip(self.B, x)))
            imp = max(0.001 + 0.5 * sg * math.sqrt(shares * price / max(oa, 1.0)), tk)
            imp += self._odd(pc, rk) * oddfrac            # T6：零股賣出比照買邊表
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
        rate = self.stock_slip_rate(code, day, shares, price, side, flag)
        if rate is None: return None
        v = shares * price
        fee = fee_of(split_orders(shares, side), price, self.mult)
        tax = TAX_STOCK * v * self.mult if side < 0 else 0.0
        return fee, tax, rate * v * self.mult

    def etf(self, shares, price, side):
        v = shares * price
        fee = fee_of(split_orders(shares, -1), price, self.mult)
        tax = TAX_ETF * v * self.mult if side < 0 else 0.0
        return fee, tax, (SLIP_ETF + self.extra) * v * self.mult

    def etf_sell_rate(self):
        return (FEE_RATE + TAX_ETF + SLIP_ETF + self.extra) * self.mult


# ---------------------------------------------------------------- 事件判定（帳戶共用）
class Events:
    def __init__(self, inp, stats, cfg):
        self.inp, self.stats, self.cfg = inp, stats, cfg
        self.markets = set(cfg['markets'])
        self.excl = tuple(cfg.get('exclude_name_strings', ['-創', '-DR']))
        self._kc, self._ac, self._lc = {}, {}, {}

    def known(self, day):
        """day 台北 09:00 前收到、且封存日 ≤ day 的公告；同一（市場, 代號, 起日）取最後收到者的迄日，督導會報字樣任一列出現即記。"""
        if day in self._kc: return self._kc[day]
        cut = cutoff_utc(day); best = {}
        for o in self.inp.disp:
            if not available(o['src'], day) or o['recv'] >= cut: continue
            k = (o['market'], o['code'], o['start'])
            b = best.get(k)
            sup = SUPERVISORY in o['text']
            nk = bool(o['sec_kind']) and o['sec_kind'] != '普通股'          # MON N-1：任一版本非普通股即排除
            if b is None:
                best[k] = dict(o, sup=sup, nonord=nk)
            else:
                sup = sup or b['sup']; nk = nk or b['nonord']
                if o['recv'] >= b['recv']: best[k] = dict(o, sup=sup, nonord=nk)
                else: b['sup'] = sup; b['nonord'] = nk
        self._kc[day] = best
        return best

    def all_records(self, day):
        if day in self._ac: return self._ac[day]
        out = {}
        for o in self.inp.disp:
            if not available(o['src'], day): continue
            k = (o['market'], o['code'], o['start'])
            if k not in out or o['recv'] < out[k]['recv']: out[k] = o
        self._ac[day] = out
        return out

    def pick_list(self, market, day, min_data_date):
        """U-03／R-09：取得時間 < day 台北 09:00、資料日期 ≥ min_data_date 的最近一份名單檔；無 → None。"""
        ck = (market, day, min_data_date)
        if ck in self._lc: return self._lc[ck]
        cut = cutoff_utc(day); best = None
        for L in self.inp.lists:
            if L['market'] != market or not available(L['src'], day): continue
            if L['acq'] >= cut or L['data_date'] < min_data_date: continue
            if best is None or (L['data_date'], L['acq']) > (best['data_date'], best['acq']): best = L
        self._lc[ck] = best
        return best

    def lookback_ok(self, market, ann, day):
        """R-10(b)：公告日前 30 個營業日每一天都須被「day 台北 09:00 前已收到」的快照涵蓋（PIT）。"""
        cut = cutoff_utc(day)
        lo = self.inp.td(ann, -LOOKBACK_BD); hi = self.inp.prev_td(ann)
        cov = [(s, e) for mk, s, e, rc, src in self.inp.coverage if mk == market and available(src, day) and rc < cut]
        for d in self.inp.cal[self.inp.idx[lo]:self.inp.idx[hi] + 1]:
            if not any(s <= d <= e for s, e in cov): return False
        return True

    def is_first(self, ev, known):
        lo = self.inp.td(ev['announce_date'], -LOOKBACK_BD)
        for o in known.values():
            if o['code'] != ev['code'] or o['market'] != ev['market'] or o['start'] == ev['start']: continue
            if lo <= o['announce_date'] < ev['announce_date']: return False
        return True

    def candidates(self, day, kind):
        """回傳 (合格事件, 記錄)。kind：'S'（P、N、A：起日進場）或 'L'（第 3 日進場）。"""
        log = []
        try:
            start_day = day if kind == 'S' else self.inp.td(day, -L_OFFSET)
        except EngineError:
            return [], log
        known = self.known(start_day)            # U-07：以起日 09:00 為準（L 亦同）
        known_day = self.known(day)
        out = []
        for k, o in sorted(self.all_records(day).items()):
            if o['start'] != start_day: continue
            tag = f"{o['market']}:{o['code']}:{o['start']}"
            if k not in known: log.append((tag, '未及收到')); continue
            ev = dict(known_day.get(k, known[k]))
            ev['sup'] = known[k]['sup'] or ev.get('sup', False)
            if ev['market'] not in self.markets: log.append((tag, 'U-01 市場')); continue
            if ev['announce_date'] < self.cfg['strategy_start']: log.append((tag, 'U-08 公告日早於起點')); continue
            if not ev['announce_date'] < ev['start']: log.append((tag, 'U-07 公告日不早於起日')); continue
            ev['nonord'] = known[k]['nonord'] or ev.get('nonord', False)
            if not CODE_RE.match(ev['code']) or ev['nonord'] or any(s in ev['name'] for s in self.excl):
                log.append((tag, 'U-02 非普通股')); continue
            if kind == 'L' and self.inp.td(ev['start'], L_OFFSET) > ev['end']: log.append((tag, 'L 處置已結束')); continue
            v60, cnt, avg20 = self.stats.vol(ev['code'], ev['announce_date'])
            r = self.inp.row(ev['announce_date'], ev['code'])
            if v60 is None or v60 < V60_MIN or cnt < TRADED_MIN: log.append((tag, 'U-05 流動性')); continue
            if not r or not r['traded'] or r['close'] is None or r['close'] < PRICE_MIN: log.append((tag, 'U-06 股價')); continue
            L = self.pick_list(ev['market'], day, ev['announce_date'])
            if L is None: log.append((tag, 'U-03 名單缺')); continue
            if ev['code'] in L['codes']: log.append((tag, 'changed_method')); continue
            if ev['sup']: log.append((tag, 'supervisory')); continue
            if not self.lookback_ok(ev['market'], ev['announce_date'], day):
                log.append((tag, '回看資料缺（全部帳戶不進場）')); continue          # D-086 H-2
            ev['first'] = self.is_first(ev, known); ev['avg20'] = avg20
            out.append(ev)
        out.sort(key=lambda e: (-e['avg20'], e['code']))      # R-03(a)
        return out, log


# ---------------------------------------------------------------- 帳戶與引擎
def new_account():
    return {'cash': 0.0, 'reserve': 0.0, 'pending': [], 'etf': 0, 'hold': {}, 'nav': BASE_NAV, 'nav_prev': BASE_NAV,
            'last_px': {}, 'buy_etf': False, 'etf_hist': [], 'etf_done': []}


class Engine:
    def __init__(self, inp, cfg, spec, variant='base'):
        self.inp, self.cfg = inp, cfg
        self.stats = Stats(inp)
        self.events = Events(inp, self.stats, cfg)
        mult, extra = VARIANTS[variant]
        self.cost = {c: Cost(c, spec, self.stats, inp, mult, extra) for c in COSTS}
        self.rf = cfg.get('rf_annual', {})

    def init_state(self):
        st = {'engine': ENGINE_VERSION, 'last_day': self.cfg['base_date'], 'paths': {}}
        for p in PATHS:
            a = new_account(); a['cash'] = BASE_NAV; st['paths'][p] = a
        return st

    def rf_rate(self, day):
        y, m = int(day[:4]), int(day[5:7])
        pm = f'{y - 1}-12' if m == 1 else f'{y}-{m - 1:02d}'
        return self.rf.get(pm, self.rf.get('default', 0.0))

    def step(self, st, day):
        if day <= st['last_day']: raise EngineError(ERR_ORDER, f'{day} 已推進過')
        prev = st['last_day']
        sealed = day in self.inp.sealed_days
        self.inp.asof = day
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
            if acct == 'A':
                days = (dt.date.fromisoformat(day) - dt.date.fromisoformat(prev)).days
                a['reserve'] *= (1 + self.rf_rate(prev)) ** (days / 365.0)
                keep = []
                for left, amt in a['pending']:            # T+2：以經過的交易日數計（不向前查日曆）
                    if left <= 1: a['reserve'] += amt
                    else: keep.append([left - 1, amt])
                a['pending'] = keep
            if sealed:
                self._open(a, acct, cm, day, rec, cands)
            else:
                rec['log'].append(['*', '封存缺：不成交、出場順延、進場不順延'])
                for code, h in a['hold'].items():          # MON O-1：順延日 drop＝0
                    if h['changed'] or day > h['end']: h['tried'] = True
            self._close(a, day)
            rec['nav'] = a['nav']
            rec['hold'] = sorted([c, h['shares']] for c, h in a['hold'].items())
            rec['etf'] = a['etf']; rec['cash'] = a['cash']
            rec['reserve'] = a['reserve'] + sum(x for _, x in a['pending'])
            out['paths'][pid] = rec
        st['last_day'] = day
        return out

    def _etf_px(self, day):
        r = self.inp.row(day, ETF)
        return r['open'] if r and r['traded'] else None

    def _etf_shares_at(self, a, day):
        """day 收盤後的 0050 持股（day 早於帳戶起點 → 0）。"""
        n = 0
        for d, s in a['etf_hist']:
            if d <= day: n = s
            else: break
        return n

    def _etf_corporate(self, a, day, rec):
        """D-086 H-1：除息日 ≤ day 且資料已封存、尚未入帳者，於本開盤入帳；金額照除息日前一交易日收盤後持股。"""
        for (ex, kind), e in sorted(self.inp.etf_events.items()):
            key = f'{ex}|{kind}'
            if ex > day or key in a['etf_done'] or not available(e['src'], day): continue
            if ex <= self.cfg['strategy_start']:
                a['etf_done'].append(key); continue
            sh = self._etf_shares_at(a, self.inp.prev_td(ex))
            if kind == '息':
                if sh > 0:
                    a['cash'] += sh * e['cash']; a['buy_etf'] = True
                    rec['log'].append([ETF, f'除息 {ex} 每股 {e["cash"]} × {sh} 股' + ('（補入帳）' if ex < day else '')])
            else:                                                # D-089 A-1：只對除權前一日收盤後持股補股
                add = sh * (e['ratio'] - 1)
                a['etf'] += add
                rec['log'].append([ETF, f'分割 {ex} × {e["ratio"]}：{sh} 股補 {add} 股'])
            a['etf_done'].append(key)

    def _open(self, a, acct, cm, day, rec, cands):
        cost = self.cost[cm]
        start = self.cfg['strategy_start']
        p_etf = self._etf_px(day)
        self._etf_corporate(a, day, rec)
        settle = []
        if day == start:
            if acct == 'A':
                a['reserve'] = BASE_NAV * RESERVE_W; a['cash'] -= a['reserve']
            a['buy_etf'] = True
        if day > start:
            settle = self._exits(a, acct, cm, day, rec, cost)
            evs, log = cands['L' if acct == 'L' else 'S']
            for t, why in log: rec['log'].append([t, why])
            self._entries(a, acct, cm, day, rec, cost, evs, p_etf)
            for code in settle:                                  # R-09 (3)：結算款於進場處理後入帳
                h = a['hold'][code]
                base = self.inp.td(h['last_day'], 1)              # D-089 B-4：結算基準日＝最後有價格列交易日的次一交易日
                self._sell(a, acct, code, h, day, h['last'], rec, cost, flag=None if h['tried'] else 'drop',
                           why=f'下市結算（結算基準日 {base}，以 {h["last_day"]} 收盤；入帳於本封存日）')
        if a['buy_etf'] and p_etf:
            self._buy_etf(a, day, rec, cost, p_etf)

    def _exits(self, a, acct, cm, day, rec, cost):
        known = self.events.known(day)
        settle = []
        for code in sorted(a['hold']):
            h = a['hold'][code]
            r = self.inp.row(day, code)
            # R-09 下市細則：下市標示，或連續 20 個封存日無價格列
            if (r is not None and r['delisted']) or (r is None and h['norow'] >= DELIST_NOROW_DAYS):
                settle.append(code); continue
            h['norow'] = h['norow'] + 1 if r is None else 0
            k0 = (h['market'], code, h['start'])
            if k0 in known and known[k0]['end'] != h['orig_end']:
                h['orig_end'] = known[k0]['end']
                h['end'] = max([h['orig_end']] + h['ext_ends']) if acct != 'N' else h['orig_end']
            if acct != 'N':
                changed = True
                while changed:
                    changed = False
                    for k, o in sorted(known.items()):
                        if k[0] != h['market'] or k[1] != code or o['start'] <= h['start'] or k[2] in h['ext_keys']: continue
                        nx = self.inp.next_td_pit(h['end'])
                        if nx is None and o['start'] > h['end']:      # 下一年度日曆未封存：只認重疊（D-087 ②）
                            rec['log'].append([code, f"R-05 日曆不足，未判延長（新起日 {o['start']}）"]); continue
                        if o['start'] <= (nx or h['end']):
                            h['ext_keys'].append(k[2]); h['ext_ends'].append(o['end'])
                            if o['end'] > h['end']: h['end'] = o['end']
                            rec['log'].append([code, f"R-05 延長至 {h['end']}（新起日 {o['start']}）"])
                            changed = True
            L = self.events.pick_list(h['market'], day, self.inp.prev_td(day))
            if L is None:
                rec['log'].append([code, 'R-09 名單缺，不據以出場'])
            elif code in L['codes'] and not h['changed']:
                h['changed'] = True; rec['log'].append([code, 'R-09 變更交易方法 → 出場'])
            due = h['changed'] or day > h['end']
            if not due: continue
            if r is None or not r['traded']:
                rec['log'].append([code, '出場順延：無成交']); h['tried'] = True; continue
            ref = self.inp.ref(day, code)
            if ref is None:
                rec['log'].append([code, '出場順延：無官方參考價（D-089 B-3）']); h['tried'] = True; continue
            lu, ld = limit_prices(ref)
            if r['open'] <= ld + 1e-9:
                rec['log'].append([code, '出場順延：開盤跌停']); h['tried'] = True; continue
            self._sell(a, acct, code, h, day, r['open'], rec, cost, flag=None if h['tried'] else 'drop')
        return settle

    def _sell(self, a, acct, code, h, day, px, rec, cost, flag, why=None):
        sh = h['shares']
        fee, tax, slip = cost.stock(code, day, sh, px, -1, flag)
        net = sh * px - fee - tax - slip
        del a['hold'][code]
        rec['trades'].append([day, code, 'S', sh, px, fee, tax, slip])
        if why: rec['log'].append([code, why])
        if acct == 'A':
            need = max(0.0, RESERVE_W * a['nav_prev'] - a['reserve'] - sum(x for _, x in a['pending']))
            top = min(need, net)
            if top > 0: a['pending'].append([2, top])
            net -= top
        a['cash'] += net
        a['buy_etf'] = True

    def _entries(self, a, acct, cm, day, rec, cost, evs, p_etf):
        for ev in evs:
            code = ev['code']; tag = f"{ev['market']}:{code}:{ev['start']}"
            if acct in ('P', 'N', 'L') and not ev['first']: continue
            if code in a['hold']: rec['log'].append([tag, 'R-06(a) 已持有']); continue
            if len(a['hold']) >= SLOTS: rec['log'].append([tag, 'R-03 名額不足']); continue
            r = self.inp.row(day, code)
            if not r or not r['traded']: rec['log'].append([tag, 'R-02 無開盤價／停牌']); continue
            ref = self.inp.ref(day, code)
            if ref is None: rec['log'].append([tag, 'R-02 無官方參考價（D-089 B-3）']); continue
            lu, ld = limit_prices(ref)
            if r['open'] >= lu - 1e-9: rec['log'].append([tag, 'R-02 開盤漲停']); continue
            px = r['open']
            target = W * a['nav_prev']
            cap_b = PART * min(ev['avg20'], r['value'] or 0.0)
            second = (acct == 'A' and not ev['first'])
            avail = a['reserve'] if second else a['cash'] + (a['etf'] * p_etf * (1 - cost.etf_sell_rate()) if p_etf else 0.0)
            approved = min(target, cap_b, DAY_CAP_SH * px, avail)
            if approved < 0.5 * target: rec['log'].append([tag, 'R-06(c) 不到一半']); continue
            sh = min(int(math.floor(approved / px + 1e-9)), DAY_CAP_SH)
            if sh <= 0: rec['log'].append([tag, '股價高於核定金額']); continue
            if cost.stock(code, day, sh, px, 1, 'pick') is None: rec['log'].append([tag, '4.2 D 級不可交易']); continue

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
                    rec['trades'].append([day, ETF, 'S', k, p_etf, f, t_, s])
                while sh > 0 and need > a['cash'] + 1e-9:
                    sh -= 1
                    if sh: need, parts = need_of(sh)
                if sh <= 0:
                    rec['log'].append([tag, '資金不足']); a['buy_etf'] = True; continue
                a['cash'] -= need
            f, t_, s = parts
            a['hold'][code] = {'market': ev['market'], 'start': ev['start'], 'orig_end': ev['end'], 'end': ev['end'],
                               'shares': sh, 'entry': day, 'ext_keys': [], 'ext_ends': [], 'changed': False,
                               'tried': False, 'last': px, 'last_day': day, 'second': second, 'norow': 0}
            rec['trades'].append([day, code, 'B', sh, px, f, t_, s])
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
            rec['trades'].append([day, ETF, 'B', n, p, f, 0.0, s])
        a['buy_etf'] = False

    def _close(self, a, day):
        v = a['cash'] + a['reserve'] + sum(x for _, x in a['pending'])
        r = self.inp.row(day, ETF)
        if r and r['traded'] and r['close']: a['last_px'][ETF] = r['close']
        v += a['etf'] * a['last_px'].get(ETF, 0.0)
        for code, h in a['hold'].items():
            rr = self.inp.row(day, code)
            if rr and rr['traded'] and rr['close']: h['last'] = rr['close']; h['last_day'] = day
            v += h['shares'] * h['last']
        a['nav_prev'] = v; a['nav'] = v
        a['etf_hist'].append([day, a['etf']])
        if len(a['etf_hist']) > 400: del a['etf_hist'][:-400]


# ---------------------------------------------------------------- 正規化、記錄
def r2(x): return round(x + 0.0, 2)


def canon_day(d):
    """每日正規化輸出（金額四捨五入至 0.01 元、價格 0.0001）→ sha256 的對象。"""
    paths = {}
    for pid, rec in d['paths'].items():
        paths[pid] = {'nav': r2(rec['nav']), 'cash': r2(rec['cash']), 'reserve': r2(rec['reserve']), 'etf': rec['etf'],
                      'hold': rec['hold'],
                      'trades': [[t[0], t[1], t[2], t[3], round(t[4], 4), r2(t[5]), r2(t[6]), r2(t[7])] for t in rec['trades']],
                      'log': rec['log']}
    return {'day': d['day'], 'gap': d['gap'], 'paths': paths}


def canon_shares(d):
    """股數層正規化（7.4(d) 須完全一致的部分）：每筆成交的日期、代號、方向、股數；持股；0050 股數；封存缺旗標。"""
    return {'day': d['day'], 'gap': d['gap'],
            'paths': {pid: {'hold': rec['hold'], 'etf': rec['etf'], 'trades': [[t[0], t[1], t[2], t[3]] for t in rec['trades']]}
                      for pid, rec in d['paths'].items()}}


def _h(obj): return sha256_bytes(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8'))
def day_sha(d): return _h(canon_day(d))              # 完整性（金額取至 0.01 元）
def day_sha_shares(d): return _h(canon_shares(d))    # 股數一致性


def dump(obj):
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode='wb', mtime=0) as g: g.write(raw)
    return buf.getvalue()


def load(b): return json.loads(gzip.decompress(b).decode('utf-8'))


def load_cfg(p):
    cfg = json.loads(Path(p).read_text(encoding='utf-8'))
    for k in ('base_date', 'strategy_start', 'markets', 'eval_dates', 'python_version'):
        if k not in cfg: raise EngineError(ERR_INPUT, f'config 缺 {k}')
    return cfg


def load_spec(p):
    p = Path(p)
    if sha256_file(p) != MODEL_SPEC_SHA: raise EngineError(ERR_SHA, 'model_spec.json sha 不符')
    return json.loads(p.read_text(encoding='utf-8'))


def engine_sha(): return sha256_file(__file__)


def run_engine(inputs, cfg, spec, until, variant='base', late_gaps=()):
    inp = Inputs(inputs, until, cfg['strategy_start'], late_gaps)
    eng = Engine(inp, cfg, spec, variant)
    st = eng.init_state()
    days = [eng.step(st, d) for d in inp.cal if cfg['base_date'] < d <= until and d >= cfg['strategy_start']]
    fb = {c: eng.cost[c].sigma_fallbacks for c in COSTS}
    return days, st, inp, fb


def replay(inputs, cfg, spec, until, variant='base', late_gaps=(), paths=None):
    days, st, inp, fb = run_engine(inputs, cfg, spec, until, variant, late_gaps)
    if paths:
        for d in days: d['paths'] = {p: v for p, v in d['paths'].items() if p.split('|')[0] in paths}
    return {'engine': ENGINE_VERSION, 'engine_sha': engine_sha(), 'python': platform.python_version(),
            'anomalies': inp.anomalies, 'variant': variant, 'until': until,
            'late_gaps': sorted(late_gaps), 'sigma_fallbacks': fb, 'paths': sorted(paths) if paths else list(ACCOUNTS),
            'days': days, 'day_sha': {d['day']: day_sha(d) for d in days} if not paths else {},
            'day_sha_shares': {d['day']: day_sha_shares(d) for d in days} if not paths else {}}


SEALED_COLS = ['date', 'sha256', 'sha256_shares', 'engine_sha256', 'manifest_sha256', 'written_utc', 'status', 'error_code']


def read_sealed_log(p):
    """{date: (sha256, sha256_shares)}（status＝ok 者）。status 為 env_mismatch 者另由 read_env_mismatch 取。"""
    rows = {}
    if Path(p).exists():
        with open(p, encoding='utf-8', newline='') as f:
            rd = csv.DictReader(f)
            if rd.fieldnames != SEALED_COLS: raise EngineError(ERR_INPUT, 'SEALED_LOG 欄位不符')
            for r in rd:
                if r['status'] == 'ok': rows[r['date']] = (r['sha256'], r['sha256_shares'])
    return rows


def read_env_mismatch(p):
    if not Path(p).exists(): return []
    with open(p, encoding='utf-8', newline='') as f:
        return sorted(r['date'] for r in csv.DictReader(f) if r['status'] == 'env_mismatch')


def eval_allowed(cfg, until):
    today = (NOW() + dt.timedelta(hours=8)).date().isoformat()
    return any(e <= today and until <= e for e in cfg['eval_dates'])


def ops_log(path, cmd, arg, code, note=''):
    p = Path(path); new = not p.exists()
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, 'a', encoding='utf-8', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        if new: w.writerow(['utc', 'cmd', 'arg', 'engine_sha256', 'python', 'exit_code', 'note'])
        w.writerow([NOW().strftime('%Y-%m-%dT%H:%M:%SZ'), cmd, arg, engine_sha(), platform.python_version(), code, note])


# ---------------------------------------------------------------- 指令
def cmd_daily(args):
    cfg = load_cfg(args.config); spec = load_spec(args.model_spec)
    log = Path(args.sealed_log)
    prior = read_sealed_log(log)
    if args.date in prior or args.date in read_env_mismatch(log): raise EngineError(ERR_ORDER, '當日已寫過')
    days, st, inp, _ = run_engine(args.inputs, cfg, spec, args.date)
    if args.date not in inp.sealed_days: raise EngineError(ERR_INPUT, f'{args.date} 封存輸入缺')
    full = {d['day']: day_sha(d) for d in days}; sh = {d['day']: day_sha_shares(d) for d in days}
    # D-087 ④：股數層不符 → error 6；只有金額 sha 不同（跨平台浮點）→ 照寫，記 OPS_LOG note
    bad = [d for d, (_, s2) in prior.items() if d < args.date and sh.get(d) != s2]
    if bad: raise EngineError(ERR_CHAIN, f'先前 {len(bad)} 日股數 sha 不符')
    money = [d for d, (s1, _) in prior.items() if d < args.date and full.get(d) != s1]
    new = not log.exists()
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, 'a', encoding='utf-8', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        if new: w.writerow(SEALED_COLS)
        env_ok = platform.python_version() == cfg['python_version']      # D-088 ①：鎖定執行環境
        w.writerow([args.date, full[args.date], sh[args.date], engine_sha(), inp.manifest_sha.get(args.date, ''),
                    NOW().strftime('%Y-%m-%dT%H:%M:%SZ'), 'ok' if env_ok else 'env_mismatch', '' if env_ok else 'python'])
    print(f'written {args.date} sha256 {full[args.date]}')
    notes = [f'先前 {len(money)} 日金額 sha 不同（股數相同）'] if money else []
    if not env_ok: notes.append('執行環境與 config 鎖定版本不符')
    if inp.anomalies: notes.append(f'資料不一致 {len(inp.anomalies)} 列')
    return '；'.join(notes)


def _gaps(p):
    return [l.strip() for l in Path(p).read_text(encoding='utf-8').splitlines() if l.strip()] if p else []


def cmd_replay(args):
    cfg = load_cfg(args.config)
    if not eval_allowed(cfg, args.until): raise EngineError(ERR_EVAL, '非評估日')
    spec = load_spec(args.model_spec)
    out = replay(args.inputs, cfg, spec, args.until, args.variant, _gaps(args.late_gaps),
                 args.paths.split(',') if args.paths else None)
    blob = dump(out)
    with open(args.out, 'xb') as f: f.write(blob)
    print(f'written {args.out} sha256 {sha256_bytes(blob)}')


def _check_consistency_replay(o):
    if o['late_gaps']: raise EngineError(ERR_ORDER, '一致性比對須用不加逾時缺日的重播（7.4(d)）')
    if o['variant'] != 'base' or not o['day_sha']: raise EngineError(ERR_ORDER, '一致性比對須用 base、全部路徑的重播')


def compare_tol(a, b, days=None):
    """7.4(d) 容差（D-078 M1、D-087 ④）：兩份重播逐日逐路徑，成交（日期、代號、方向、股數）、持股、0050 股數完全一致，淨值差 ≤ 1 元。
    回傳不符日期（不回傳數值）。"""
    A = {d['day']: d for d in a['days']}; B = {d['day']: d for d in b['days']}
    bad = []
    for day in sorted(set(A) & set(B) if days is None else days):
        x, y = A.get(day), B.get(day)
        if x is None or y is None or canon_shares(x) != canon_shares(y): bad.append(day); continue
        if any(abs(x['paths'][p]['nav'] - y['paths'][p]['nav']) > NAV_TOL for p in x['paths']): bad.append(day)
    return bad


def compare(replay_out, sealed_log, ref=None, python_lock=None):
    """D-087 ④：sha 只作完整性，一致性依 7.4(d) 容差。
    - 股數 sha（sha256_shares）與 SEALED_LOG 不同 → 不符（股數須完全一致）。
    - 只有完整 sha 不同（股數相同）→ 金額差異，須以 ref（在 config 鎖定的執行環境下重播，D-088 ①；其完整 sha 須與 SEALED_LOG 全等）
      依容差核對淨值差 ≤ 1 元；沒有 ref 或 ref 的 Python 版本不符鎖定 → 列為「待核」。
    - SEALED_LOG 中 status＝env_mismatch 的日子 → env_mismatch（7.4(d)：未完成，揭露）。
    回傳 dict：shares_mismatch、money_diff、money_unverified、ref_mismatch、tol_fail、missing（皆為日期清單）。"""
    _check_consistency_replay(replay_out)
    logged = {d: v for d, v in read_sealed_log(sealed_log).items() if d <= replay_out['until']}
    S, S2 = replay_out['day_sha'], replay_out['day_sha_shares']
    res = {'shares_mismatch': sorted(d for d, (_, s2) in logged.items() if S2.get(d) != s2)}
    res['money_diff'] = sorted(d for d, (s1, s2) in logged.items() if S2.get(d) == s2 and S.get(d) != s1)
    res['missing'] = sorted(d for d in S if d not in logged)
    res['env_mismatch'] = [d for d in read_env_mismatch(sealed_log) if d <= replay_out['until']]
    res['ref_mismatch'], res['tol_fail'], res['money_unverified'] = [], [], []
    if res['money_diff']:
        if ref is None or (python_lock and ref.get('python') != python_lock):
            res['money_unverified'] = list(res['money_diff'])
        else:
            _check_consistency_replay(ref)
            res['ref_mismatch'] = sorted(d for d, (s1, _) in logged.items() if ref['day_sha'].get(d) != s1)
            res['tol_fail'] = compare_tol(replay_out, ref, res['money_diff'])
    return res


def compare_failed(res):
    return bool(res['shares_mismatch'] or res['money_unverified'] or res['ref_mismatch'] or res['tol_fail'] or res['env_mismatch'])


def cmd_compare(args):
    cfg = load_cfg(args.config)
    out = load(Path(args.replay).read_bytes())
    if not eval_allowed(cfg, out['until']): raise EngineError(ERR_EVAL, '非評估日')
    ref = load(Path(args.ref_replay).read_bytes()) if args.ref_replay else None
    res = compare(out, args.sealed_log, ref, cfg['python_version'])
    print('；'.join(f'{k} {len(v)} 日' + (f'：{",".join(v)}' if v and k != 'missing' else '') for k, v in sorted(res.items())))
    return 1 if compare_failed(res) else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description='C4-D 逐日引擎')
    sp = ap.add_subparsers(dest='cmd', required=True)
    d = sp.add_parser('daily'); r = sp.add_parser('replay'); c = sp.add_parser('compare')
    for s in (d, r, c):
        s.add_argument('--config', required=True); s.add_argument('--ops-log', required=True)
    for s in (d, r):
        s.add_argument('--inputs', required=True); s.add_argument('--model-spec', default=str(DEFAULT_SPEC))
    d.add_argument('--sealed-log', required=True); d.add_argument('--date', required=True)
    r.add_argument('--until', required=True); r.add_argument('--out', required=True)
    r.add_argument('--variant', default='base', choices=sorted(VARIANTS))
    r.add_argument('--late-gaps', default=None, help='逾時缺日清單（FREEZE_C4D.txt 所列；判定用重播）')
    r.add_argument('--paths', default=None, help='只輸出這些帳戶，例 P（8.6(b) t_m）')
    c.add_argument('--replay', required=True); c.add_argument('--sealed-log', required=True)
    c.add_argument('--ref-replay', default=None, help='逐日執行機器上的重播（金額 sha 不同時依容差核對）')
    args = ap.parse_args(argv)
    arg = getattr(args, 'date', None) or getattr(args, 'until', None) or getattr(args, 'replay', '')
    try:
        note = ''
        if args.cmd == 'daily': note = cmd_daily(args); rc = 0
        elif args.cmd == 'replay': cmd_replay(args); rc = 0
        else: rc = cmd_compare(args)
        ops_log(args.ops_log, args.cmd, arg, rc, note)
        return rc
    except EngineError as e:
        ops_log(args.ops_log, args.cmd, arg, e.code, 'refused' if e.code == ERR_EVAL else 'error')
        print(f'error {e.code}'); return e.code


if __name__ == '__main__':
    sys.exit(main())
