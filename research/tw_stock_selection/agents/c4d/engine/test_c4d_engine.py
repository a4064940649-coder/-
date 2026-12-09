#!/usr/bin/env python3
"""C4-D 逐日引擎合成測試（PREREG v1.7 第 7.5 節）。只用本檔產生的合成資料（日期在 2031 年、代號與價格皆虛構），不讀任何真實價格或處置事件。
執行：TMPDIR=<scratchpad> python3 -I -B -W error::ResourceWarning test_c4d_engine.py -v
"""
import contextlib, csv, datetime as dt, hashlib, io, json, math, os, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import c4d_engine as E

SPEC = E.load_spec(E.DEFAULT_SPEC)      # 凍結模型參數檔（非價格資料），sha 已核對


def weekdays(start, n):
    d = dt.date.fromisoformat(start); out = []
    while len(out) < n:
        if d.weekday() < 5: out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


class Syn:
    """合成市場：日曆、價格、處置公告、全額交割名單。"""
    H = 70        # 基期前歷史日數

    def __init__(self, n=200):
        self.cal = weekdays('2031-01-06', n)
        self.start = self.cal[self.H]; self.base = self.cal[self.H - 1]
        self.stocks = {E.ETF: (100.0, 5e9, 'TWSE')}
        for i in range(25):                       # 名次用的填充股
            self.stocks[f'9{i:03d}'] = (30.0 + i, 5e7 + i * 1e7, 'TWSE')
        self.ov = {}; self.disp = []; self.list_add = {}; self.list_drop = set(); self.list_late = set()
        self.divs = []; self.coverage_start = self.cal[0]

    def d(self, k): return self.cal[self.H + k]       # strategy_start 起第 k 個交易日

    def add_stock(self, code, price=50.0, value=2e8, market='TWSE'):
        self.stocks[code] = (price, value, market)

    def set(self, day, code, **kw): self.ov.setdefault((day, code), {}).update(kw)

    def disposal(self, code, ann, start, end, recv=None, src=None, upstream=None, reason='', name=None,
                 sec_kind='普通股', market=None):
        self.disp.append({'code': code, 'name': name or f'合成{code}', 'market': market or self.stocks[code][2],
                          'sec_kind': sec_kind, 'announce_date': ann, 'start': start, 'end': end, 'reason': reason,
                          'measure': '', 'content': '', 'upstream_reason': '',
                          'received_utc': recv if recv is not None else ann + 'T10:30:00Z',
                          'upstream_first_seen_utc': upstream or '', '_src': src or ann})

    def prices(self):
        """回傳 {day: {code: row}}；收盤依 sin 擺動，開盤＝前收（可被覆寫）。"""
        out = {}; last = {}
        for i, day in enumerate(self.cal):
            rows = {}
            for code, (p0, v, mk) in self.stocks.items():
                pc = last.get(code, p0)
                close = round(p0 * (1 + 0.01 * math.sin(i + len(code))), 2)
                r = {'code': code, 'market': mk, 'open': pc, 'close': close, 'prev_close': pc, 'value': v, 'traded': 1}
                r.update(self.ov.get((day, code), {}))
                rows[code] = r
                if r['traded']: last[code] = r['close']
            out[day] = rows
        return out

    def write(self, root, until=None, gaps=()):
        root = Path(root); until = until or self.cal[-1]
        root.mkdir(parents=True)
        (root / 'calendar.txt').write_text('\n'.join(self.cal) + '\n', encoding='utf-8')
        px = self.prices()
        ini = root / '_init'; ini.mkdir(parents=True)
        fields = ['code', 'market', 'open', 'close', 'prev_close', 'value', 'traded', 'limit_up', 'limit_down', 'delisted']
        with open(ini / 'prices_hist.csv', 'w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, ['date'] + fields, extrasaction='ignore'); w.writeheader()
            for day in self.cal[:self.H]:
                for r in px[day].values(): w.writerow(dict(r, date=day))
        dfields = ['code', 'name', 'market', 'sec_kind', 'announce_date', 'start', 'end', 'reason', 'measure', 'content',
                   'upstream_reason', 'received_utc', 'upstream_first_seen_utc']
        with open(ini / 'disposal_history.csv', 'w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, dfields, extrasaction='ignore'); w.writeheader()
            for o in self.disp:
                if o['_src'] < self.start: w.writerow(o)
        (ini / 'fulldelivery.json').write_text(json.dumps([
            {'market': m, 'data_date': self.base, 'acquired_utc': self.base + 'T10:00:00Z', 'codes': []} for m in ('TWSE', 'TPEX')]),
            encoding='utf-8')
        (ini / 'coverage.json').write_text(json.dumps({'start': self.coverage_start, 'end': self.base}), encoding='utf-8')
        for day in self.cal[self.H:]:
            if day > until or day in gaps: continue
            dd = root / day; dd.mkdir()
            with open(dd / 'prices.csv', 'w', encoding='utf-8', newline='') as f:
                w = csv.DictWriter(f, fields, extrasaction='ignore'); w.writeheader()
                for r in px[day].values(): w.writerow(r)
            with open(dd / 'disposal.csv', 'w', encoding='utf-8', newline='') as f:
                w = csv.DictWriter(f, dfields, extrasaction='ignore'); w.writeheader()
                for o in self.disp:
                    if o['_src'] == day: w.writerow(o)
            lists = []
            for m in ('TWSE', 'TPEX'):
                if (m, day) in self.list_drop: continue
                acq = day + ('T02:00:00Z' if (m, day) in self.list_late else 'T10:00:00Z')
                lists.append({'market': m, 'data_date': day, 'acquired_utc': acq, 'codes': sorted(self.list_add.get((m, day), []))})
            (dd / 'fulldelivery.json').write_text(json.dumps(lists), encoding='utf-8')
            with open(dd / 'div_0050.csv', 'w', encoding='utf-8', newline='') as f:
                f.write('ex_date,cash\n')
                for ex, cash, src in self.divs:
                    if src == day: f.write(f'{ex},{cash}\n')
            files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(dd.iterdir())}
            (dd / 'MANIFEST.json').write_text(json.dumps({'files': files}), encoding='utf-8')
        return root

    def cfg(self, **kw):
        c = {'base_date': self.base, 'strategy_start': self.start, 'markets': ['TWSE', 'TPEX'], 'rf_annual': {'default': 0.017}}
        c.update(kw); return c


def run(syn, until, gaps=(), variant='base', **cfgkw):
    with tempfile.TemporaryDirectory() as td:
        root = syn.write(Path(td) / 'in', until, gaps)
        return E.replay(root, syn.cfg(**cfgkw), SPEC, until, variant)


def trades(out, pid, code=None):
    return [t for d in out['days'] for t in d['paths'][pid]['trades'] if code is None or t[1] == code]


def logs(out, pid):
    return [(d['day'], l[0], l[1]) for d in out['days'] for l in d['paths'][pid]['log']]


def nav(out, pid, day):
    for d in out['days']:
        if d['day'] == day: return d['paths'][pid]['nav']


def ev(syn, code, k_ann, length=5, **kw):
    """公告於 d(k_ann)，起日 d(k_ann+1)，迄日＝起日起第 length 個交易日。"""
    syn.disposal(code, syn.d(k_ann), syn.d(k_ann + 1), syn.d(k_ann + length), **kw)


class TestBasics(unittest.TestCase):
    def test_eight_paths_baseline(self):
        s = Syn(); out = run(s, s.d(10))
        self.assertEqual(sorted(out['days'][0]['paths']), sorted(E.PATHS))
        self.assertEqual(len(E.PATHS), 8)
        for pid in E.PATHS:
            t = trades(out, pid)
            self.assertEqual([x[1] for x in t], [E.ETF])                     # strategy_start 開盤買 0050
            self.assertIsInstance(t[0][3], int)
            st = out['state']['paths'][pid]
            if pid.startswith('A'):
                days = (dt.date.fromisoformat(s.d(10)) - dt.date.fromisoformat(s.start)).days
                self.assertAlmostEqual(st['reserve'], 7e4 * 1.017 ** (days / 365), places=6)   # 準備金 7%、計息
                self.assertLess(st['cash'], 100 * 1.0015 + 20)
            else:
                self.assertLess(st['cash'], 100 * 1.0015 + 20)                  # 只剩零頭

    def test_split_orders_and_fees(self):
        self.assertEqual(E.split_orders(25_500, 1), [9000, 9000, 7000, 500])
        self.assertEqual(E.split_orders(25_500, -1), [25000, 500])
        self.assertEqual(E.split_orders(466, 1), [466])
        self.assertAlmostEqual(E.fee_of([9000, 9000, 7000, 500], 10.0, 1.0),
                               E.FEE_RATE * 9e4 * 2 + E.FEE_RATE * 7e4 + 20.0)

    def test_limit_prices(self):
        self.assertEqual(E.limit_prices(50.0), (55.0, 45.0))
        self.assertEqual(E.limit_prices(10.0), (11.0, 9.0))
        up, dn = E.limit_prices(99.0)
        self.assertEqual((up, dn), (108.5, 89.1))

    def test_manifest_sha_mismatch(self):
        s = Syn()
        with tempfile.TemporaryDirectory() as td:
            root = s.write(Path(td) / 'in', s.d(3))
            p = root / s.d(2) / 'prices.csv'; p.write_text(p.read_text(encoding='utf-8') + '\n', encoding='utf-8')
            with self.assertRaises(E.EngineError) as cm:
                E.replay(root, s.cfg(), SPEC, s.d(3))
            self.assertEqual(cm.exception.code, E.ERR_SHA)


class TestEntryExit(unittest.TestCase):
    def test_basic_P_N_L_A(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)          # 起日 d4、迄日 d8 → d9 開盤出場
        out = run(s, s.d(15))
        for c in E.COSTS:
            tp = trades(out, f'P|{c}', '1101')
            self.assertEqual([(t[0], t[2]) for t in tp], [(s.d(4), 'B'), (s.d(9), 'S')])
            self.assertEqual(tp[0][3], tp[1][3])
            open_px = tp[0][4]
            self.assertEqual(tp[0][3], math.floor(0.07 * nav(out, f'P|{c}', s.d(3)) / open_px + 1e-9))   # 1 股單位
            tl = trades(out, f'L|{c}', '1101')
            self.assertEqual([(t[0], t[2]) for t in tl], [(s.d(6), 'B'), (s.d(9), 'S')])                 # 第 3 個營業日進場
            self.assertEqual([t[0] for t in trades(out, f'N|{c}', '1101')], [s.d(4), s.d(9)])
            self.assertEqual([t[0] for t in trades(out, f'A|{c}', '1101')], [s.d(4), s.d(9)])

    def test_extension_and_N(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)                                  # 迄日 d8
        s.disposal('1101', s.d(8), s.d(9), s.d(13))                                       # 新起日＝迄日下一營業日 → 延長
        out = run(s, s.d(20))
        self.assertEqual([t[0] for t in trades(out, 'P|4.1', '1101')], [s.d(4), s.d(14)])
        self.assertEqual([t[0] for t in trades(out, 'N|4.1', '1101')], [s.d(4), s.d(9)])
        self.assertTrue(any('R-05 延長' in l[2] for l in logs(out, 'P|4.1')))

    def test_no_extension_when_gap(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)                                  # 迄日 d8
        s.disposal('1101', s.d(9), s.d(10), s.d(14))                                      # 新起日 d10 > d9 → 不延長
        out = run(s, s.d(20))
        self.assertEqual([t[0] for t in trades(out, 'P|4.1', '1101')], [s.d(4), s.d(9)])

    def test_end_correction(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)
        s.disposal('1101', s.d(3), s.d(4), s.d(7), recv=s.d(5) + 'T10:30:00Z', src=s.d(5))   # 迄日更正為 d7
        out = run(s, s.d(15))
        self.assertEqual([t[0] for t in trades(out, 'P|4.1', '1101')], [s.d(4), s.d(8)])

    def test_same_day_exit_then_entry_and_slots(self):
        s = Syn()
        codes = [f'2{i:03d}' for i in range(11)]
        for i, c in enumerate(codes): s.add_stock(c, price=20.0, value=2e8 + i * 1e6)
        for c in codes: ev(s, c, 3)                                   # 11 檔同日起；10 名額
        s.add_stock('3001'); s.disposal('3001', s.d(8), s.d(9), s.d(13))   # 出場日 d9 同日進場
        out = run(s, s.d(16))
        pid = 'P|4.1'
        buys_d4 = [t[1] for t in trades(out, pid) if t[0] == s.d(4) and t[2] == 'B' and t[1] != E.ETF]
        self.assertEqual(len(buys_d4), 10)
        self.assertNotIn('2000', buys_d4)                             # 20 日均值最小者被擠掉（R-03(a)）
        self.assertTrue(any(l[1].endswith('2000:' + s.d(4)) and 'R-03 名額不足' in l[2] for l in logs(out, pid)))
        d9 = [t for t in trades(out, pid) if t[0] == s.d(9)]
        kinds = [(t[1], t[2]) for t in d9]
        last_sell = max(i for i, k in enumerate(kinds) if k[1] == 'S' and k[0] != E.ETF)
        buy_i = kinds.index(('3001', 'B'))
        self.assertLess(last_sell, buy_i)                             # 先出後進
        self.assertEqual(kinds[-1], (E.ETF, 'B'))                     # 出場款買回 0050

    def test_limit_up_entry_skipped(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)
        pc = s.prices()[s.d(4)]['1101']['prev_close']
        s.set(s.d(4), '1101', open=E.limit_prices(pc)[0])
        out = run(s, s.d(12))
        self.assertEqual(trades(out, 'P|4.1', '1101'), [])
        self.assertTrue(any('開盤漲停' in l[2] for l in logs(out, 'P|4.1')))

    def test_limit_down_deferral_with_redisposal(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)                                  # 迄日 d8、出場 d9
        pc = s.prices()[s.d(9)]['1101']['prev_close']
        s.set(s.d(9), '1101', open=E.limit_prices(pc)[1])                                 # d9 開盤跌停 → 順延
        # 新處置 d8 公告、起日 d9（＝迄日下一營業日），但 d9 09:00 後才收到 → d9 不知；d10 已知 → 延長
        s.disposal('1101', s.d(8), s.d(9), s.d(13), recv=s.d(9) + 'T03:00:00Z', src=s.d(9))
        out = run(s, s.d(20))
        self.assertEqual([t[0] for t in trades(out, 'P|4.1', '1101')], [s.d(4), s.d(14)])
        self.assertEqual([t[0] for t in trades(out, 'N|4.1', '1101')], [s.d(4), s.d(10)])
        self.assertTrue(any('開盤跌停' in l[2] for l in logs(out, 'P|4.1')))

    def test_changed_method_exit(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3, length=10)                       # 迄日 d13
        s.list_add[('TWSE', s.d(6))] = ['1101']                                           # d6 名單命中 → d7 開盤出場
        out = run(s, s.d(16))
        for a in E.ACCOUNTS:
            if a == 'L': continue
            self.assertEqual([t[0] for t in trades(out, f'{a}|4.2', '1101')], [s.d(4), s.d(7)])

    def test_supervisory_and_changed(self):
        s = Syn(); s.add_stock('1101'); s.add_stock('1102'); s.add_stock('1103')
        ev(s, '1101', 3, reason='經' + E.SUPERVISORY + '決議')
        s.list_add[('TWSE', s.d(3))] = ['1101', '1102']
        ev(s, '1102', 3); ev(s, '1103', 3, reason=E.SUPERVISORY)
        out = run(s, s.d(10))
        lg = {l[1].split(':')[1]: l[2] for l in logs(out, 'P|4.1') if l[0] == s.d(4) and ':' in l[1]}
        self.assertEqual(lg['1101'], 'changed_method')               # 變更交易方法優先
        self.assertEqual(lg['1102'], 'changed_method')
        self.assertEqual(lg['1103'], 'supervisory')
        self.assertEqual([t for t in trades(out, 'A|4.1') if t[1] != E.ETF], [])

    def test_list_missing(self):
        s2 = Syn(); s2.add_stock('1101'); ev(s2, '1101', 3)
        s2.list_drop.add(('TWSE', s2.d(3)))                           # 公告日的名單檔缺 → 進場日無資料日期 ≥ 公告日之檔
        out = run(s2, s2.d(10))
        self.assertEqual(trades(out, 'P|4.1', '1101'), [])
        self.assertTrue(any('U-03 名單缺' in l[2] for l in logs(out, 'P|4.1')))

    def test_list_acquired_after_0900(self):
        s = Syn(); s.add_stock('1101'); s.disposal('1101', s.d(3), s.d(4), s.d(8))
        s.list_drop.add(('TWSE', s.d(3)))
        s.list_late.add(('TWSE', s.d(4)))                             # d4 的檔台北 10:00 才取得 → d4 開盤不可用
        out = run(s, s.d(10))
        self.assertEqual(trades(out, 'P|4.1', '1101'), [])

    def test_not_received_and_upstream(self):
        s = Syn(); s.add_stock('1101'); s.add_stock('1102')
        ev(s, '1101', 3, recv=Syn().d(4) + 'T01:30:00Z', src=Syn().d(4))                          # 起日台北 09:30 才收到
        ev(s, '1102', 3, recv=Syn().d(4) + 'T01:30:00Z', src=Syn().d(4), upstream=Syn().d(3) + 'T12:00:00Z')  # 上游首見前一晚
        out = run(s, s.d(10))
        self.assertEqual(trades(out, 'P|4.1', '1101'), [])
        self.assertTrue(any(l[1].startswith('TWSE:1101') and l[2] == '未及收到' for l in logs(out, 'P|4.1')))
        self.assertEqual(trades(out, 'P|4.1', '1102')[0][0], s.d(4))

    def test_lookback_missing(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)
        s.coverage_start = s.cal[60]                                  # 回看 30 營業日超出涵蓋
        out = run(s, s.d(12))
        self.assertEqual(trades(out, 'P|4.1', '1101'), [])
        self.assertTrue(any('回看資料缺' in l[2] for l in logs(out, 'P|4.1')))
        ta = trades(out, 'A|4.1', '1101')                             # A：視為第二次以上，以準備金進場
        self.assertEqual(ta[0][0], s.d(4))
        self.assertFalse(any(t[0] == s.d(4) and t[1] == E.ETF and t[2] == 'S' for t in trades(out, 'A|4.1')))

    def test_not_first_and_reserve_replenish(self):
        s = Syn(); s.add_stock('1101')
        s.disposal('1101', s.cal[s.H - 10], s.cal[s.H - 9], s.cal[s.H - 5])           # 30 營業日內已有處置（_init）
        ev(s, '1101', 3)
        out = run(s, s.d(16))
        self.assertEqual(trades(out, 'P|4.1', '1101'), [])
        ta = trades(out, 'A|4.1', '1101')
        self.assertEqual([t[0] for t in ta], [s.d(4), s.d(9)])
        # 出場款先補準備金，T+2（d11）才計入已交割準備金
        out9 = run(s, s.d(9)); out10 = run(s, s.d(10)); out11 = run(s, s.d(11))
        self.assertGreater(len(out9['state']['paths']['A|4.1']['pending']), 0)
        self.assertEqual(out9['state']['paths']['A|4.1']['pending'][0][0], s.d(11))
        self.assertGreater(len(out10['state']['paths']['A|4.1']['pending']), 0)
        self.assertEqual(out11['state']['paths']['A|4.1']['pending'], [])
        sell = [t for t in trades(out9, 'A|4.1', '1101') if t[2] == 'S'][0]
        net = sell[3] * sell[4] - sell[5] - sell[6] - sell[7]
        res9 = out9['state']['paths']['A|4.1']['reserve']
        top = min(0.07 * nav(out9, 'A|4.1', s.d(8)) - res9, net)
        self.assertAlmostEqual(out9['state']['paths']['A|4.1']['pending'][0][1], top, places=6)
        self.assertGreater(out11['state']['paths']['A|4.1']['reserve'], res9 + top - 1e-6)   # T+2 併入（另含利息）


class TestCostsUnits(unittest.TestCase):
    def test_price_over_70_odd_lot(self):
        s = Syn(); s.add_stock('1101', price=150.0, value=3e8); ev(s, '1101', 3)
        out = run(s, s.d(12))
        for c in E.COSTS:
            b = trades(out, f'P|{c}', '1101')[0]
            self.assertLess(b[3], 1000)                                # 買不到 1 張，只有零股
            self.assertEqual(b[3], math.floor(0.07 * nav(out, f'P|{c}', s.d(3)) / b[4] + 1e-9))
            self.assertAlmostEqual(b[5], max(20.0, E.FEE_RATE * b[3] * b[4]), places=6)   # 零股一筆
        b41 = trades(out, 'P|4.1', '1101')[0]; b42 = trades(out, 'P|4.2', '1101')[0]
        self.assertGreater(b41[7] / (b41[3] * b41[4]), 0.001 + 0.004)  # 4.1 含零股價差表（≥ 100 元列）

    def test_cap_29000_and_split_fees(self):
        old = E.BASE_NAV
        try:
            E.BASE_NAV = 5e7
            s = Syn(); s.add_stock('1101', price=100.0, value=2e10); ev(s, '1101', 3)
            out = run(s, s.d(12))
            b = trades(out, 'P|4.2', '1101')[0]
            self.assertEqual(b[3], 29000)
            self.assertAlmostEqual(b[5], E.FEE_RATE * b[4] * (9000 * 3 + 2000), places=4)
            s_ = trades(out, 'P|4.2', '1101')[1]
            self.assertAlmostEqual(s_[6], 0.003 * 29000 * s_[4], places=4)
            self.assertTrue(any('29,000' in l[2] for l in logs(out, 'P|4.2')))
        finally:
            E.BASE_NAV = old

    def test_42_tiers_and_D_exit(self):
        s = Syn(); s.add_stock('1101', value=2e8); s.add_stock('1102', price=45.0, value=6e8); s.add_stock('1103', value=4e7)
        s.add_stock('1104', value=1e7)
        with tempfile.TemporaryDirectory() as td:
            root = s.write(Path(td) / 'in', s.d(5))
            inp = E.Inputs(root, s.d(5), s.start); st = E.Stats(inp, SPEC)
            c = E.Cost('4.2', SPEC, st, inp)
            day = s.d(5)
            self.assertAlmostEqual(c.stock_slip_rate('1101', day, 1000, 50.0, 1, 'pick'), 0.003)
            self.assertAlmostEqual(c.stock_slip_rate('1102', day, 1000, 45.0, 1, 'pick'), 0.0015)
            self.assertAlmostEqual(c.stock_slip_rate('1103', day, 1000, 50.0, 1, 'pick'), 0.005)
            self.assertIsNone(c.stock_slip_rate('1104', day, 1000, 50.0, 1, 'pick'))     # D 級買進不可交易
            self.assertAlmostEqual(c.stock_slip_rate('1104', day, 1000, 50.0, -1, 'drop'), 0.007)
            c41 = E.Cost('4.1', SPEC, st, inp)
            r_small = c41.stock_slip_rate('1101', day, 1000, 50.0, 1, 'pick')
            r_big = c41.stock_slip_rate('1101', day, 100000, 50.0, 1, 'pick')
            self.assertGreaterEqual(r_small, 0.001); self.assertGreater(r_big, r_small)
            cs = E.Cost('4.2', SPEC, st, inp, 1.0, 0.002)
            self.assertAlmostEqual(cs.stock_slip_rate('1101', day, 1000, 50.0, 1, 'pick'), 0.005)

    def test_residual_cash_merged(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)
        out4 = run(s, s.d(4)); out9 = run(s, s.d(9))
        a4 = out4['state']['paths']['P|4.1']; a9 = out9['state']['paths']['P|4.1']
        self.assertGreaterEqual(a4['cash'], 0.0)
        self.assertLess(a4['cash'], 200.0)                             # 0050 ceil 賣出後的零頭
        self.assertLess(a9['cash'], 101.0 * 1.0015 + 20)                # 出場買回 0050 時併入
        self.assertGreater(a9['etf'], a4['etf'])

    def test_stress_and_x2_worse(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)
        base = run(s, s.d(12)); stress = run(s, s.d(12), variant='stress'); x2 = run(s, s.d(12), variant='x2')
        for pid in E.PATHS:
            self.assertLess(nav(stress, pid, s.d(12)), nav(base, pid, s.d(12)))
            self.assertLess(nav(x2, pid, s.d(12)), nav(base, pid, s.d(12)))

    def test_dividend_0050(self):
        s = Syn(); s.divs.append((Syn().d(5), 1.5, Syn().d(2)))
        out = run(s, s.d(7))
        self.assertTrue(any('除息' in l[2] for l in logs(out, 'P|4.1')))
        self.assertEqual(len([t for t in trades(out, 'P|4.1') if t[1] == E.ETF and t[2] == 'B']), 2)   # 起始＋股利再投入


class TestGapAndReplay(unittest.TestCase):
    def test_gap_exit_deferred_entry_skipped(self):
        s = Syn(); s.add_stock('1101'); s.add_stock('1102')
        ev(s, '1101', 3)                                              # 出場 d9
        s.disposal('1102', s.d(8), s.d(9), s.d(13))                   # 起日 d9
        out = run(s, s.d(14), gaps=(s.d(9),))
        self.assertEqual([t[0] for t in trades(out, 'P|4.1', '1101')], [s.d(4), s.d(10)])   # 順延至下一封存日
        self.assertEqual(trades(out, 'P|4.1', '1102'), [])                                   # 進場不順延
        d9 = [d for d in out['days'] if d['day'] == s.d(9)][0]
        self.assertTrue(d9['gap'])
        for pid in E.PATHS:
            self.assertEqual(d9['paths'][pid]['trades'], [])
            if not pid.startswith('A'):
                self.assertEqual(nav(out, pid, s.d(9)), nav(out, pid, s.d(8)))           # 以最近封存價評價

    def test_gap_v60_counts_zero(self):
        s = Syn(); s.add_stock('1101', value=3.2e7)
        gaps = tuple(s.d(k) for k in range(0, 4))
        with tempfile.TemporaryDirectory() as td:
            root = s.write(Path(td) / 'in', s.d(8), gaps)
            inp = E.Inputs(root, s.d(8), s.start); st = E.Stats(inp, SPEC)
            v60, cnt, _ = st.vol('1101', s.d(5))
            self.assertEqual(cnt, 56)
            self.assertAlmostEqual(v60, 3.2e7 * 56 / 60)

    def test_daily_equals_replay(self):
        s = Syn()
        for c in ('1101', '1102', '1103', '1104'): s.add_stock(c, price=40.0 + int(c[-1]) * 25)
        ev(s, '1101', 3); s.disposal('1101', s.d(8), s.d(9), s.d(13))
        ev(s, '1102', 5)
        pc = s.prices()[s.d(11)]['1102']['prev_close']; s.set(s.d(11), '1102', open=E.limit_prices(pc)[1])
        ev(s, '1103', 12); s.list_add[('TPEX', s.d(14))] = []; s.list_add[('TWSE', s.d(15))] = ['1103']
        ev(s, '1104', 2)
        s.divs.append((s.d(16), 2.0, s.d(10)))
        until = s.d(25); gaps = (s.d(7), s.d(18))
        with tempfile.TemporaryDirectory() as td:
            root = s.write(Path(td) / 'in', until, gaps)
            cfgp = Path(td) / 'cfg.json'; cfgp.write_text(json.dumps(s.cfg()), encoding='utf-8')
            sealed = Path(td) / 'sealed'
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                for d in s.cal[s.H:]:
                    if d > until: break
                    if d in gaps: continue
                    rc = E.main(['daily', '--inputs', str(root), '--config', str(cfgp), '--sealed', str(sealed), '--date', d])
                    self.assertEqual(rc, 0)
            lines = buf.getvalue().splitlines()
            self.assertTrue(all(l.startswith('written ') and ' sha256 ' in l for l in lines))   # 終端只印已寫入與 sha
            out = E.replay(root, s.cfg(), SPEC, until, sealed_dir=sealed)
            issues, worst = E.compare(out, sealed)
            self.assertEqual(issues, []); self.assertLessEqual(worst, 1.0)
            self.assertGreater(len(trades(out, 'P|4.1')), 4)
            # 竄改偵測：改一筆股數 → 不一致
            bad = json.loads(json.dumps(out))
            for d in bad['days']:
                for t in d['paths']['P|4.1']['trades']:
                    if t[1] == '1101': t[3] += 1; break
            self.assertNotEqual(E.compare(bad, sealed)[0], [])
            # 淨值差 > 1 元 → 不一致
            bad2 = json.loads(json.dumps(out)); bad2['days'][-1]['paths']['N|4.2']['nav'] += 1.5
            self.assertNotEqual(E.compare(bad2, sealed)[0], [])
            # 引擎輸出缺日：刪除某日 .bin → replay（帶 --sealed）視為封存缺，仍與剩餘 sealed 一致的判定不在此測；只測已存在時不得重寫
            with contextlib.redirect_stdout(io.StringIO()):
                rc = E.main(['daily', '--inputs', str(root), '--config', str(cfgp), '--sealed', str(sealed), '--date', s.d(20)])
            self.assertEqual(rc, E.ERR_ORDER)
            log = (sealed / 'SEALED_LOG.csv').read_text(encoding='utf-8').splitlines()
            self.assertEqual(len(log), 1 + len([d for d in s.cal[s.H:] if d <= until and d not in gaps]))

    def test_missing_engine_output_is_gap(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)
        until = s.d(12)
        with tempfile.TemporaryDirectory() as td:
            root = s.write(Path(td) / 'in', until)
            cfgp = Path(td) / 'cfg.json'; cfgp.write_text(json.dumps(s.cfg()), encoding='utf-8')
            sealed = Path(td) / 'sealed'
            with contextlib.redirect_stdout(io.StringIO()):
                for d in s.cal[s.H:]:
                    if d > until: break
                    if d == s.d(9): continue                          # 輸入在，但當日引擎未執行 → 封存缺
                    self.assertEqual(E.main(['daily', '--inputs', str(root), '--config', str(cfgp), '--sealed', str(sealed), '--date', d]), 0)
            out = E.replay(root, s.cfg(), SPEC, until, sealed_dir=sealed)
            self.assertEqual(E.compare(out, sealed)[0], [])
            self.assertTrue([d for d in out['days'] if d['day'] == s.d(9)][0]['gap'])
            self.assertEqual([t[0] for t in trades(out, 'P|4.1', '1101')], [s.d(4), s.d(10)])


if __name__ == '__main__':
    unittest.main()
