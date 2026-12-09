#!/usr/bin/env python3
"""C4-D 逐日引擎合成測試（PREREG v2.0 第 7.5 節；D-085 ④、D-086 H-1～H-4、D-087 ②③④、D-088 ①、D-089；ARCHIVE_FORMAT C4D-ARCHIVE-1）。
只用本檔產生的合成資料（日期在 2031 年、代號與價格皆虛構），不讀任何真實價格或處置事件。
執行：TMPDIR=<scratchpad> python3 -I -B -W error::ResourceWarning test_c4d_engine.py -v
"""
import contextlib, csv, datetime as dt, gzip, hashlib, io, json, math, os, platform, sys, tempfile, unittest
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


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class Syn:
    """合成市場，輸出 ARCHIVE_PROPOSAL（去加密）格式的封存輸入。"""
    H = 70        # 基期前歷史日數

    def __init__(self, n=200, first='2031-01-06'):
        self.cal = weekdays(first, n)
        self.start = self.cal[self.H]; self.base = self.cal[self.H - 1]
        self.stocks = {E.ETF: (100.0, 5e9, 'TWSE')}
        for i in range(25):
            self.stocks[f'9{i:03d}'] = (30.0 + i, 5e7 + i * 1e7, 'TWSE')
        self.ov = {}; self.drop_rows = set(); self.disp = []; self.list_add = {}; self.list_drop = set(); self.list_late = set()
        self.etf_events = []; self.coverage_start = self.cal[0]; self.missing_cat = {}
        self.init_cal_year = None; self.cal_deliver = None; self.no_ref = set()
        self.no_cmp = set(); self.refs = []; self.splits = {}

    def d(self, k): return self.cal[self.H + k]

    def add_stock(self, code, price=50.0, value=2e8, market='TWSE'):
        self.stocks[code] = (price, value, market)

    def set(self, day, code, **kw): self.ov.setdefault((day, code), {}).update(kw)

    def disposal(self, code, ann, start, end, recv=None, src=None, upstream=None, reason='', name=None,
                 sec_kind='普通股', market=None, hist_no_ts=False):
        self.disp.append({'code': code, 'name': name or f'合成{code}', 'market': (market or self.stocks.get(code, (0, 0, 'TWSE'))[2]).lower(),
                          'sec_kind': sec_kind, 'announce_date': ann, 'start_date': start, 'end_date': end, 'reason': reason,
                          'measure': '', 'content': '', 'recv': recv if recv is not None else ann + 'T10:30:00Z',
                          'upstream': upstream, '_src': src or ann, 'no_ts': hist_no_ts})

    def prices(self):
        out = {}; last = {}
        for i, day in enumerate(self.cal):
            rows = {}
            for code, (p0, v, mk) in self.stocks.items():
                pc = last.get(code, p0)
                close = round(p0 * (1 + 0.01 * math.sin(i + len(code) + int(code) % 7)), 2)
                sp = self.splits.get(code)                           # (分割日, 倍數)：當日起價格除以倍數
                if sp and day >= sp[0]:
                    close = round(close / sp[1], 2)
                    if day == sp[0]: pc = round(pc / sp[1], 2)
                r = {'code': code, 'market': mk.lower(), 'open': pc, 'close': close, 'ref_price': pc, 'limit': '',
                     'value': v, 'no_compare': 0, 'delisted': 0}
                if (day, code) in self.no_ref: r['ref_price'] = ''
                if (day, code) in self.no_cmp: r['no_compare'] = 1
                r.update(self.ov.get((day, code), {}))
                if (day, code) in self.drop_rows: continue
                rows[code] = r
                if r['close'] not in ('', None) and r['open'] not in ('', None): last[code] = r['close']
            out[day] = rows
        return out

    PCOLS = ['code', 'market', 'open', 'close', 'value', 'ref_price', 'limit', 'no_compare', 'delisted']   # ARCHIVE_FORMAT 三-1＋假設 A1
    DCOLS = ['market', 'code', 'name', 'announce_date', 'start_date', 'end_date', 'cumulative', 'reason', 'measure', 'content',
             'first_seen_utc', 'received_utc']
    UCOLS = ['market', 'code', 'announce_date', 'start_date', 'end_date', 'name', 'sec_kind', 'count', 'reason',
             'upstream_commit', 'upstream_commit_time', 'received_utc', 'baseline', 'run_id']

    def _write_csv(self, p, cols, rows, gz=False):
        p.parent.mkdir(parents=True, exist_ok=True)
        buf = io.StringIO(); w = csv.DictWriter(buf, cols, extrasaction='ignore', lineterminator='\n'); w.writeheader()
        for r in rows: w.writerow(r)
        b = buf.getvalue().encode('utf-8')
        if gz:
            bio = io.BytesIO()
            with gzip.GzipFile(fileobj=bio, mode='wb', mtime=0) as g: g.write(b)
            b = bio.getvalue()
        p.write_bytes(b)

    def _lists(self, dd, day, acq_default):
        files = []
        for feed, mk in (('fulldelivery_twse', 'TWSE'), ('chtm_tpex', 'TPEX')):
            if (mk, day) in self.list_drop: continue
            acq = day + ('T02:00:00Z' if (mk, day) in self.list_late else acq_default)
            codes = sorted(self.list_add.get((mk, day), []))
            rel = f'lists/{feed}/{day}__abc123.csv'
            if feed == 'chtm_tpex':
                self._write_csv(dd / rel, ['date', 'stock_id', 'name', 'changed', 'split_auction', 'managed', 'match_cycle_min', 'halted', 'fin_watch'],
                                [{'date': day, 'stock_id': c, 'name': 'x', 'changed': 1, 'managed': 0} for c in codes]
                                + [{'date': day, 'stock_id': '8888', 'name': 'y', 'changed': 0, 'managed': 0}])
            else:
                self._write_csv(dd / rel, ['date', 'stock_id', 'name', 'split_auction'], [{'date': day, 'stock_id': c, 'name': 'x'} for c in codes])
            files.append((rel, acq))
        return files

    def _etf_file(self, dd, upto):
        rows = [{'date': ex, 'kind': k, 'value': v, 'factor': f, 'source': 'syn'} for ex, k, v, f, src in self.etf_events if src <= upto]
        self._write_csv(dd / 'etf_0050_events.csv', ['date', 'kind', 'prev_close', 'ref_price', 'value', 'factor', 'source',
                                                     'prev_close_matches_daily'], rows)

    def _manifest(self, dd, day, files, prev, missing=()):
        ent = [{'path': rel, 'sha256': sha(dd / rel), 'bytes': (dd / rel).stat().st_size, 'acquired_utc': acq} for rel, acq in sorted(files)]
        (dd / 'MANIFEST.json').write_text(json.dumps({'format': 'C4D-ARCHIVE-1', 'date': day, 'prev_manifest_sha256': prev, 'missing': list(missing), 'files': ent}),
                                          encoding='utf-8')
        return sha(dd / 'MANIFEST.json')

    def write(self, root, until=None, gaps=()):
        root = Path(root); until = until or self.cal[-1]; root.mkdir(parents=True)
        px = self.prices()
        ini = root / '_init'; ini.mkdir()
        files = []
        icals = [d for d in self.cal if self.init_cal_year is None or int(d[:4]) <= self.init_cal_year]
        (ini / 'calendar.txt').write_text('\n'.join(icals) + '\n', encoding='utf-8'); files.append(('calendar.txt', ''))
        self._write_csv(ini / 'prices_hist.csv.gz', ['date'] + self.PCOLS,
                        [dict(r, date=day) for day in self.cal[:self.H] for r in px[day].values()], gz=True)
        files.append(('prices_hist.csv.gz', ''))
        hist = []
        for o in self.disp:
            if o['_src'] < self.start:
                hist.append(dict(o, received_utc='' if o['no_ts'] else o['recv'], upstream_commit_time='', baseline=1 if o['no_ts'] else 0))
        self._write_csv(ini / 'disposal_history.csv', self.UCOLS, hist); files.append(('disposal_history.csv', ''))
        files += self._lists(ini, self.base, 'T10:00:00Z')
        (ini / 'coverage.json').write_text(json.dumps({mk: {'start': self.coverage_start, 'end': self.base} for mk in ('TWSE', 'TPEX')}),
                                           encoding='utf-8')
        files.append(('coverage.json', ''))
        self._etf_file(ini, self.base); files.append(('etf_0050_events.csv', ''))
        prev = self._manifest(ini, '_init', files, None)
        for day in self.cal[self.H:]:
            if day > until or day in gaps: continue
            dd = root / day; dd.mkdir(); files = []
            self._write_csv(dd / f'prices_{day}.csv.gz', self.PCOLS, list(px[day].values()), gz=True)
            files.append((f'prices_{day}.csv.gz', day + 'T08:00:00Z'))
            # 管道快照：每市場每日 18:30 一份（涵蓋用），另依各列收到時間分檔
            snaps = {}
            for mk in ('twse', 'tpex'): snaps[(day + 'T10:30:00Z', mk)] = []
            ups = []
            for o in self.disp:
                if o['_src'] != day: continue
                snaps.setdefault((o['recv'], o['market']), []).append(dict(o, received_utc=o['recv'], first_seen_utc=o['recv']))
                if o['upstream']:
                    ups.append(dict(o, received_utc=o['recv'], upstream_commit_time=o['upstream'], baseline=0))
            for (rc, mk), rows in sorted(snaps.items()):
                ts = dt.datetime.strptime(rc, '%Y-%m-%dT%H:%M:%SZ').strftime('%Y%m%dT%H%M%S000Z')
                rel = f'disp/{ts}_{mk}.csv'
                self._write_csv(dd / rel, self.DCOLS, rows); files.append((rel, rc))
            if ups:
                self._write_csv(dd / 'disp_upstream_firstseen.csv', self.UCOLS, ups); files.append(('disp_upstream_firstseen.csv', day + 'T10:40:00Z'))
            files += self._lists(dd, day, 'T10:00:00Z')
            miss = self.missing_cat.get(day, ())
            if 'etf_0050_events' not in miss:
                self._etf_file(dd, day); files.append(('etf_0050_events.csv', day + 'T10:00:00Z'))
            rr = [{'date': dd_, 'code': c, 'market': mk, 'ref_price': v, 'kind': '除權息', 'source': 'syn'}
                  for dd_, c, mk, v, src in self.refs if src == day]
            if rr:
                self._write_csv(dd / 'ref_official.csv', ['date', 'code', 'market', 'ref_price', 'kind', 'source'], rr)
                files.append(('ref_official.csv', day + 'T10:00:00Z'))
            if self.cal_deliver == day:                       # D-087 ②：後續年度日曆隨封存追加
                for y in sorted({int(d[:4]) for d in self.cal} - {int(d[:4]) for d in icals}):
                    rel = f'calendar_{y}.txt'
                    (dd / rel).write_text('\n'.join(d for d in self.cal if int(d[:4]) == y) + '\n', encoding='utf-8')
                    files.append((rel, day + 'T10:00:00Z'))
            prev = self._manifest(dd, day, files, prev, miss)
        return root

    def cfg(self, **kw):
        c = {'base_date': self.base, 'strategy_start': self.start, 'markets': ['TWSE', 'TPEX'], 'rf_annual': {'default': 0.017},
             'eval_dates': [self.cal[-1]], 'python_version': platform.python_version()}
        c.update(kw); return c


def run(syn, until, gaps=(), variant='base', late_gaps=(), **cfgkw):
    with tempfile.TemporaryDirectory() as td:
        root = syn.write(Path(td) / 'in', until, gaps)
        return E.replay(root, syn.cfg(**cfgkw), SPEC, until, variant, late_gaps)


def trades(out, pid, code=None):
    return [t for d in out['days'] for t in d['paths'][pid]['trades'] if code is None or t[1] == code]


def logs(out, pid):
    return [(d['day'], l[0], l[1]) for d in out['days'] for l in d['paths'][pid]['log']]


def nav(out, pid, day):
    for d in out['days']:
        if d['day'] == day: return d['paths'][pid]['nav']


def state(out, pid, day):
    for d in out['days']:
        if d['day'] == day: return d['paths'][pid]


def ev(syn, code, k_ann, length=5, **kw):
    """公告於 d(k_ann)，起日 d(k_ann+1)，迄日＝起日起第 length 個交易日。"""
    syn.disposal(code, syn.d(k_ann), syn.d(k_ann + 1), syn.d(k_ann + length), **kw)


@contextlib.contextmanager
def clock(utc):
    old = E.NOW
    E.NOW = lambda: dt.datetime.fromisoformat(utc).replace(tzinfo=dt.timezone.utc)
    try: yield
    finally: E.NOW = old


class TestBasics(unittest.TestCase):
    def test_eight_paths_baseline(self):
        s = Syn(); out = run(s, s.d(10))
        self.assertEqual(sorted(out['days'][0]['paths']), sorted(E.PATHS))
        for pid in E.PATHS:
            t = trades(out, pid)
            self.assertEqual([x[1] for x in t], [E.ETF]); self.assertIsInstance(t[0][3], int)
            st = state(out, pid, s.d(10))
            self.assertLess(st['cash'], 100 * 1.0015 + 20)
            if pid.startswith('A'):
                days = (dt.date.fromisoformat(s.d(10)) - dt.date.fromisoformat(s.start)).days
                self.assertAlmostEqual(st['reserve'], 7e4 * 1.017 ** (days / 365), places=6)

    def test_split_orders_and_fees(self):
        self.assertEqual(E.split_orders(25_500, 1), [9000, 9000, 7000, 500])
        self.assertEqual(E.split_orders(25_500, -1), [25000, 500])
        self.assertAlmostEqual(E.fee_of([9000, 9000, 7000, 500], 10.0, 1.0), E.FEE_RATE * 9e4 * 2 + E.FEE_RATE * 7e4 + 20.0)

    def test_limit_prices(self):
        self.assertEqual(E.limit_prices(50.0), (55.0, 45.0))
        self.assertEqual(E.limit_prices(99.0), (108.5, 89.1))

    def test_manifest_sha_and_chain(self):
        s = Syn()
        with tempfile.TemporaryDirectory() as td:
            root = s.write(Path(td) / 'in', s.d(3))
            p = root / s.d(2) / f'prices_{s.d(2)}.csv.gz'; p.write_bytes(p.read_bytes() + b'\0')
            with self.assertRaises(E.EngineError) as cm: E.replay(root, s.cfg(), SPEC, s.d(3))
            self.assertEqual(cm.exception.code, E.ERR_SHA)
        with tempfile.TemporaryDirectory() as td:
            root = s.write(Path(td) / 'in', s.d(3))
            m = root / s.d(2) / 'MANIFEST.json'; j = json.loads(m.read_text(encoding='utf-8')); j['prev_manifest_sha256'] = '0' * 64
            m.write_text(json.dumps(j), encoding='utf-8')
            with self.assertRaises(E.EngineError) as cm: E.replay(root, s.cfg(), SPEC, s.d(3))
            self.assertEqual(cm.exception.code, E.ERR_SHA)

    def test_manifest_missing_category_is_gap(self):
        s = Syn(); s.missing_cat[Syn().d(3)] = ['prices']
        out = run(s, s.d(5))
        self.assertTrue([d for d in out['days'] if d['day'] == s.d(3)][0]['gap'])


class TestEntryExit(unittest.TestCase):
    def test_basic_P_N_L_A(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)
        out = run(s, s.d(15))
        for c in E.COSTS:
            tp = trades(out, f'P|{c}', '1101')
            self.assertEqual([(t[0], t[2]) for t in tp], [(s.d(4), 'B'), (s.d(9), 'S')])
            self.assertEqual(tp[0][3], math.floor(0.07 * nav(out, f'P|{c}', s.d(3)) / tp[0][4] + 1e-9))
            self.assertEqual([(t[0], t[2]) for t in trades(out, f'L|{c}', '1101')], [(s.d(6), 'B'), (s.d(9), 'S')])
            self.assertEqual([t[0] for t in trades(out, f'N|{c}', '1101')], [s.d(4), s.d(9)])
            self.assertEqual([t[0] for t in trades(out, f'A|{c}', '1101')], [s.d(4), s.d(9)])

    def test_code_rule_and_ky(self):
        s = Syn(); s.add_stock('0080'); s.add_stock('1102'); s.add_stock('1103')
        ev(s, '0080', 3); ev(s, '1102', 3, name='合成-KY'); ev(s, '1103', 3, name='合成-DR')
        out = run(s, s.d(6))
        self.assertEqual(trades(out, 'P|4.1', '0080'), [])
        self.assertEqual(len(trades(out, 'P|4.1', '1102')), 1)          # -KY 保留
        self.assertEqual(trades(out, 'P|4.1', '1103'), [])

    def test_extension_and_N(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)
        s.disposal('1101', s.d(8), s.d(9), s.d(13))
        out = run(s, s.d(20))
        self.assertEqual([t[0] for t in trades(out, 'P|4.1', '1101')], [s.d(4), s.d(14)])
        self.assertEqual([t[0] for t in trades(out, 'N|4.1', '1101')], [s.d(4), s.d(9)])

    def test_no_extension_when_gap(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)
        s.disposal('1101', s.d(9), s.d(10), s.d(14))
        out = run(s, s.d(20))
        self.assertEqual([t[0] for t in trades(out, 'P|4.1', '1101')], [s.d(4), s.d(9)])

    def test_end_correction(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)
        s.disposal('1101', s.d(3), s.d(4), s.d(7), recv=s.d(5) + 'T10:30:00Z', src=s.d(5))
        out = run(s, s.d(15))
        self.assertEqual([t[0] for t in trades(out, 'P|4.1', '1101')], [s.d(4), s.d(8)])

    def test_same_day_exit_then_entry_and_slots(self):
        s = Syn()
        codes = [f'2{i:03d}' for i in range(11)]
        for i, c in enumerate(codes): s.add_stock(c, price=20.0, value=2e8 + i * 1e6)
        for c in codes: ev(s, c, 3)
        s.add_stock('3001'); s.disposal('3001', s.d(8), s.d(9), s.d(13))
        out = run(s, s.d(16)); pid = 'P|4.1'
        buys_d4 = [t[1] for t in trades(out, pid) if t[0] == s.d(4) and t[2] == 'B' and t[1] != E.ETF]
        self.assertEqual(len(buys_d4), 10); self.assertNotIn('2000', buys_d4)
        self.assertTrue(any(l[1].endswith('2000:' + s.d(4)) and 'R-03 名額不足' in l[2] for l in logs(out, pid)))
        kinds = [(t[1], t[2]) for t in trades(out, pid) if t[0] == s.d(9)]
        last_sell = max(i for i, k in enumerate(kinds) if k[1] == 'S' and k[0] != E.ETF)
        self.assertLess(last_sell, kinds.index(('3001', 'B')))
        self.assertEqual(kinds[-1], (E.ETF, 'B'))

    def test_limit_up_entry_skipped(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)
        pc = s.prices()[s.d(4)]['1101']['ref_price']; s.set(s.d(4), '1101', open=E.limit_prices(pc)[0])
        out = run(s, s.d(12))
        self.assertEqual(trades(out, 'P|4.1', '1101'), [])

    def test_limit_down_deferral_with_redisposal(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)
        pc = s.prices()[s.d(9)]['1101']['ref_price']; s.set(s.d(9), '1101', open=E.limit_prices(pc)[1])
        s.disposal('1101', s.d(8), s.d(9), s.d(13), recv=s.d(9) + 'T03:00:00Z', src=s.d(9))
        out = run(s, s.d(20))
        self.assertEqual([t[0] for t in trades(out, 'P|4.1', '1101')], [s.d(4), s.d(14)])
        self.assertEqual([t[0] for t in trades(out, 'N|4.1', '1101')], [s.d(4), s.d(10)])

    def test_changed_method_exit(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3, length=10)
        s.list_add[('TWSE', s.d(6))] = ['1101']
        out = run(s, s.d(16))
        for a in ('P', 'N', 'A'):
            self.assertEqual([t[0] for t in trades(out, f'{a}|4.2', '1101')], [s.d(4), s.d(7)])

    def test_changed_method_tpex_chtm(self):
        s = Syn(); s.add_stock('5101', market='TPEX'); ev(s, '5101', 3, length=10)
        s.list_add[('TPEX', s.d(6))] = ['5101']
        out = run(s, s.d(16))
        self.assertEqual([t[0] for t in trades(out, 'P|4.1', '5101')], [s.d(4), s.d(7)])

    def test_supervisory_and_changed(self):
        s = Syn(); s.add_stock('1101'); s.add_stock('1102'); s.add_stock('1103'); s.add_stock('1104')
        ev(s, '1101', 3, reason='經' + E.SUPERVISORY + '決議'); s.list_add[('TWSE', s.d(3))] = ['1101', '1102']
        ev(s, '1102', 3); ev(s, '1103', 3, reason=E.SUPERVISORY)
        ev(s, '1104', 3, upstream=Syn().d(3) + 'T10:00:00Z')          # 上游列另有督導會報字樣
        s.disp[-1]['reason'] = ''
        s.disposal('1104', s.d(3), s.d(4), s.d(8), recv=s.d(3) + 'T10:35:00Z', reason=E.SUPERVISORY + '（上游）')
        out = run(s, s.d(10))
        lg = {l[1].split(':')[1]: l[2] for l in logs(out, 'P|4.1') if l[0] == s.d(4) and ':' in l[1]}
        self.assertEqual(lg['1101'], 'changed_method'); self.assertEqual(lg['1102'], 'changed_method')
        self.assertEqual(lg['1103'], 'supervisory'); self.assertEqual(lg['1104'], 'supervisory')

    def test_list_missing(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3); s.list_drop.add(('TWSE', s.d(3)))
        out = run(s, s.d(10))
        self.assertEqual(trades(out, 'P|4.1', '1101'), [])
        self.assertTrue(any('U-03 名單缺' in l[2] for l in logs(out, 'P|4.1')))

    def test_list_acquired_after_0900(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)
        s.list_drop.add(('TWSE', s.d(3))); s.list_late.add(('TWSE', s.d(4)))
        self.assertEqual(trades(run(s, s.d(10)), 'P|4.1', '1101'), [])

    def test_not_received_and_upstream(self):
        s = Syn(); s.add_stock('1101'); s.add_stock('1102')
        ev(s, '1101', 3, recv=Syn().d(4) + 'T01:30:00Z', src=Syn().d(4))
        ev(s, '1102', 3, recv=Syn().d(4) + 'T01:30:00Z', src=Syn().d(4), upstream=Syn().d(3) + 'T12:00:00Z')
        out = run(s, s.d(10))
        self.assertEqual(trades(out, 'P|4.1', '1101'), [])
        self.assertTrue(any(l[1].startswith('TWSE:1101') and l[2] == '未及收到' for l in logs(out, 'P|4.1')))
        self.assertEqual(trades(out, 'P|4.1', '1102')[0][0], s.d(4))

    def test_lookback_missing_no_entry_any_account(self):       # D-086 H-2
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3); s.coverage_start = s.cal[60]
        out = run(s, s.d(12))
        for pid in E.PATHS: self.assertEqual(trades(out, pid, '1101'), [])
        self.assertTrue(any('回看資料缺' in l[2] for l in logs(out, 'A|4.1')))

    def test_init_history_without_timestamp_counts(self):       # D-086 _init 缺時間戳 → 非第一次
        s = Syn(); s.add_stock('1101')
        s.disposal('1101', s.cal[s.H - 10], s.cal[s.H - 9], s.cal[s.H - 5], hist_no_ts=True)
        ev(s, '1101', 3)
        out = run(s, s.d(12))
        self.assertEqual(trades(out, 'P|4.1', '1101'), [])
        self.assertEqual(trades(out, 'A|4.1', '1101')[0][0], s.d(4))      # A：第二次以上，用準備金

    def test_not_first_and_reserve_replenish(self):
        s = Syn(); s.add_stock('1101')
        s.disposal('1101', s.cal[s.H - 10], s.cal[s.H - 9], s.cal[s.H - 5]); ev(s, '1101', 3)
        out = run(s, s.d(12))
        self.assertEqual(trades(out, 'P|4.1', '1101'), [])
        ta = trades(out, 'A|4.1', '1101'); self.assertEqual([t[0] for t in ta], [s.d(4), s.d(9)])
        self.assertFalse(any(t[0] == s.d(4) and t[1] == E.ETF and t[2] == 'S' for t in trades(out, 'A|4.1')))
        sell = ta[1]; net = sell[3] * sell[4] - sell[5] - sell[6] - sell[7]
        r8 = state(out, 'A|4.1', s.d(8))['reserve']
        r9 = state(out, 'A|4.1', s.d(9))['reserve']                      # 含待交割
        top = min(0.07 * nav(out, 'A|4.1', s.d(8)) - r8 * (1.017 ** (1 / 365)), net)
        self.assertAlmostEqual(r9 - r8 * (1.017 ** (1 / 365)), top, delta=1e-6)


class TestCostsUnits(unittest.TestCase):
    def test_price_over_70_odd_lot(self):
        s = Syn(); s.add_stock('1101', price=150.0, value=3e8); ev(s, '1101', 3)
        out = run(s, s.d(12))
        for c in E.COSTS:
            b = trades(out, f'P|{c}', '1101')[0]
            self.assertLess(b[3], 1000)
            self.assertAlmostEqual(b[5], max(20.0, E.FEE_RATE * b[3] * b[4]), places=6)
        b41 = trades(out, 'P|4.1', '1101')[0]
        self.assertGreater(b41[7] / (b41[3] * b41[4]), 0.005)

    def test_cap_29000_and_split_fees(self):
        old = E.BASE_NAV
        try:
            E.BASE_NAV = 5e7
            s = Syn(); s.add_stock('1101', price=100.0, value=2e10); ev(s, '1101', 3)
            out = run(s, s.d(12))
            b = trades(out, 'P|4.2', '1101')[0]
            self.assertEqual(b[3], 29000)
            self.assertAlmostEqual(b[5], E.FEE_RATE * b[4] * (9000 * 3 + 2000), places=4)
        finally:
            E.BASE_NAV = old

    def test_42_tiers_and_sigma_fallback(self):
        s = Syn(); s.add_stock('1101', value=2e8); s.add_stock('1102', price=45.0, value=6e8); s.add_stock('1103', value=4e7)
        s.add_stock('1104', value=1e7)
        with tempfile.TemporaryDirectory() as td:
            root = s.write(Path(td) / 'in', s.d(5))
            inp = E.Inputs(root, s.d(5), s.start); st = E.Stats(inp)
            c = E.Cost('4.2', SPEC, st, inp); day = s.d(5)
            self.assertAlmostEqual(c.stock_slip_rate('1101', day, 1000, 50.0, 1, 'pick'), 0.003)
            self.assertAlmostEqual(c.stock_slip_rate('1102', day, 1000, 45.0, 1, 'pick'), 0.0015)
            self.assertAlmostEqual(c.stock_slip_rate('1103', day, 1000, 50.0, 1, 'pick'), 0.005)
            self.assertIsNone(c.stock_slip_rate('1104', day, 1000, 50.0, 1, 'pick'))
            self.assertAlmostEqual(c.stock_slip_rate('1104', day, 1000, 50.0, -1, 'drop'), 0.007)
            c41 = E.Cost('4.1', SPEC, st, inp)
            self.assertGreater(c41.stock_slip_rate('1101', day, 100000, 50.0, 1, 'pick'), c41.stock_slip_rate('1101', day, 1000, 50.0, 1, 'pick'))
            n0 = c41.sigma_fallbacks
            c41.stock_slip_rate('7777', day, 1000, 50.0, -1, None)        # 無歷史 → σ 以 0.05 代入
            self.assertEqual(c41.sigma_fallbacks, n0 + 1)

    def test_residual_cash_merged(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)
        out = run(s, s.d(9))
        a4 = state(out, 'P|4.1', s.d(4)); a9 = state(out, 'P|4.1', s.d(9))
        self.assertGreaterEqual(a4['cash'], 0.0); self.assertLess(a4['cash'], 200.0)
        self.assertLess(a9['cash'], 101.0 * 1.0015 + 20); self.assertGreater(a9['etf'], a4['etf'])

    def test_stress_and_x2_worse(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)
        base = run(s, s.d(12)); stress = run(s, s.d(12), variant='stress'); x2 = run(s, s.d(12), variant='x2')
        for pid in E.PATHS:
            self.assertLess(nav(stress, pid, s.d(12)), nav(base, pid, s.d(12)))
            self.assertLess(nav(x2, pid, s.d(12)), nav(base, pid, s.d(12)))


class TestDividend(unittest.TestCase):          # D-086 H-1
    def _div_case(self, ex_k, src_k, gaps_k=()):
        s = Syn(); s.etf_events.append((s.d(ex_k), '息', 1.5, '', s.d(src_k)))
        out = run(s, s.d(10), gaps=tuple(s.d(k) for k in gaps_k))
        return s, out

    def test_normal(self):
        s, out = self._div_case(5, 2)
        sh = state(out, 'P|4.1', s.d(4))['etf']
        cr = [l for l in logs(out, 'P|4.1') if '除息' in l[2]]
        self.assertEqual(cr[0][0], s.d(5)); self.assertIn(f'× {sh} 股', cr[0][2])

    def test_ex_date_on_gap(self):
        s, out = self._div_case(5, 2, gaps_k=(5,))
        sh = state(out, 'P|4.1', s.d(4))['etf']
        cr = [l for l in logs(out, 'P|4.1') if '除息' in l[2]]
        self.assertEqual(cr[0][0], s.d(6)); self.assertIn(f'× {sh} 股', cr[0][2]); self.assertIn('補入帳', cr[0][2])
        s2, ok = self._div_case(5, 2)
        self.assertAlmostEqual(nav(out, 'P|4.1', s.d(10)), nav(ok, 'P|4.1', s.d(10)), delta=sh * 1.5 * 0.01 + 50)

    def test_late_data(self):
        s, out = self._div_case(5, 7)
        cr = [l for l in logs(out, 'P|4.1') if '除息' in l[2]]
        self.assertEqual(len(cr), 1); self.assertEqual(cr[0][0], s.d(7))
        self.assertIn(f"× {state(out, 'P|4.1', s.d(4))['etf']} 股", cr[0][2])

    def test_no_double_credit_and_pre_start(self):
        s = Syn(); s.etf_events += [(s.d(5), '息', 1.5, '', s.d(2)), (s.cal[10], '息', 9.9, '', '_init')]
        out = run(s, s.d(12))
        self.assertEqual(len([l for l in logs(out, 'P|4.1') if '除息' in l[2]]), 1)


class TestDelist(unittest.TestCase):            # D-086 H-4
    def _held(self):
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3, length=15)      # 持有 d4～
        return s

    def _flag(self, s, k_from, k_to):
        for k in range(k_from, k_to + 1): s.set(s.d(k), '1101', open='', close='', value=0, delisted=1)

    def test_normal_delist(self):
        s = self._held(); self._flag(s, 7, 30)
        out = run(s, s.d(10))
        last_close = s.prices()[s.d(6)]['1101']['close']
        for pid in E.PATHS:
            if pid.startswith('L'): continue
            t = trades(out, pid, '1101')
            self.assertEqual([(x[0], x[2]) for x in t], [(s.d(4), 'B'), (s.d(7), 'S')])
            self.assertEqual(t[1][4], last_close); self.assertGreater(t[1][7], 0.0)       # 照出場成本收滑價
            self.assertAlmostEqual(t[1][6], 0.003 * t[1][3] * last_close, places=6)
        d7 = [t for t in trades(out, 'P|4.1') if t[0] == s.d(7)]
        self.assertEqual(d7[-2][1], '1101'); self.assertEqual(d7[-1][:3], [s.d(7), E.ETF, 'B'])

    def test_settlement_after_entries(self):
        s = self._held(); self._flag(s, 9, 30)
        s.add_stock('1102'); s.disposal('1102', s.d(8), s.d(9), s.d(13))
        out = run(s, s.d(10))
        d9 = [(t[1], t[2]) for t in trades(out, 'P|4.1') if t[0] == s.d(9)]
        self.assertLess(d9.index(('1102', 'B')), d9.index(('1101', 'S')))

    def test_flag_on_gap_day(self):
        s = self._held(); self._flag(s, 7, 30)
        out = run(s, s.d(10), gaps=(s.d(7),))
        self.assertEqual([t[0] for t in trades(out, 'P|4.1', '1101')], [s.d(4), s.d(8)])

    def test_norow_20_days(self):
        s = self._held()
        for k in range(7, 40): s.drop_rows.add((s.d(k), '1101'))
        s2 = Syn(); s2.add_stock('1101'); s2.disposal('1101', s2.d(3), s2.d(4), s2.d(60))
        for k in range(7, 60): s2.drop_rows.add((s2.d(k), '1101'))
        out = run(s2, s2.d(30))
        t = trades(out, 'P|4.1', '1101')
        self.assertEqual([x[0] for x in t], [s2.d(4), s2.d(27)])                       # d7～d26 共 20 日無列 → d27 結算
        self.assertEqual(t[1][4], s2.prices()[s2.d(6)]['1101']['close'])

    def test_delist_A_reserve_and_costs(self):
        s = Syn(); s.add_stock('1101')
        s.disposal('1101', s.cal[s.H - 10], s.cal[s.H - 9], s.cal[s.H - 5]); ev(s, '1101', 3, length=15)
        self._flag(s, 7, 30)
        out = run(s, s.d(10)); st = run(s, s.d(10), variant='stress')
        r6 = state(out, 'A|4.1', s.d(6))['reserve']; r7 = state(out, 'A|4.1', s.d(7))['reserve']
        self.assertGreater(r7, r6 + 1000)                                              # 結算款先補準備金
        for c in E.COSTS:                                                              # 非第一次：只有 A 持有
            ta, ts = trades(out, f'A|{c}', '1101'), trades(st, f'A|{c}', '1101')
            self.assertEqual([x[0] for x in ta], [s.d(4), s.d(7)]); self.assertGreater(ta[1][7], 0.0)
            self.assertGreater(ts[1][7], ta[1][7])


class TestGapReplayAndGuards(unittest.TestCase):
    def test_gap_exit_deferred_entry_skipped(self):
        s = Syn(); s.add_stock('1101'); s.add_stock('1102')
        ev(s, '1101', 3); s.disposal('1102', s.d(8), s.d(9), s.d(13))
        out = run(s, s.d(14), gaps=(s.d(9),))
        self.assertEqual([t[0] for t in trades(out, 'P|4.1', '1101')], [s.d(4), s.d(10)])
        self.assertEqual(trades(out, 'P|4.1', '1102'), [])
        d9 = [d for d in out['days'] if d['day'] == s.d(9)][0]
        self.assertTrue(d9['gap'])
        for pid in E.PATHS:
            self.assertEqual(d9['paths'][pid]['trades'], [])
            if not pid.startswith('A'): self.assertEqual(nav(out, pid, s.d(9)), nav(out, pid, s.d(8)))

    def test_gap_v60_counts_zero(self):
        s = Syn(); s.add_stock('1101', value=3.2e7)
        with tempfile.TemporaryDirectory() as td:
            root = s.write(Path(td) / 'in', s.d(8), tuple(s.d(k) for k in range(0, 4)))
            inp = E.Inputs(root, s.d(8), s.start); st = E.Stats(inp)
            v60, cnt, _ = st.vol('1101', s.d(5))
            self.assertEqual(cnt, 56); self.assertAlmostEqual(v60, 3.2e7 * 56 / 60)

    def _scenario(self):
        s = Syn()
        for c in ('1101', '1102', '1103', '1104'): s.add_stock(c, price=40.0 + int(c[-1]) * 25)
        ev(s, '1101', 3); s.disposal('1101', s.d(8), s.d(9), s.d(13)); ev(s, '1102', 5)
        pc = s.prices()[s.d(11)]['1102']['ref_price']; s.set(s.d(11), '1102', open=E.limit_prices(pc)[1])
        ev(s, '1103', 12); s.list_add[('TWSE', s.d(15))] = ['1103']; ev(s, '1104', 2)
        s.etf_events.append((s.d(16), '息', 2.0, '', s.d(10)))
        return s

    def test_daily_sha_chain_and_two_replays(self):
        s = self._scenario(); until = s.d(25); gaps = (s.d(7), s.d(18))
        with tempfile.TemporaryDirectory() as td:
            root = s.write(Path(td) / 'in', until, gaps)
            cfgp = Path(td) / 'cfg.json'; cfgp.write_text(json.dumps(s.cfg()), encoding='utf-8')
            slog = Path(td) / 'SEALED_LOG.csv'; olog = Path(td) / 'OPS_LOG.csv'
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                for d in s.cal[s.H:]:
                    if d > until: break
                    if d in gaps: continue
                    self.assertEqual(E.main(['daily', '--inputs', str(root), '--config', str(cfgp), '--sealed-log', str(slog),
                                             '--ops-log', str(olog), '--date', d]), 0)
            lines = buf.getvalue().splitlines()
            self.assertTrue(all(l.startswith('written ') and ' sha256 ' in l and len(l.split()) == 4 for l in lines))   # 不印數值
            # 評估日前拒絕 replay（並記入 OPS_LOG）
            with clock('2031-03-01T00:00:00'), contextlib.redirect_stdout(io.StringIO()):
                rc = E.main(['replay', '--inputs', str(root), '--config', str(cfgp), '--ops-log', str(olog), '--until', until,
                             '--out', str(Path(td) / 'r0.bin')])
            self.assertEqual(rc, E.ERR_EVAL); self.assertFalse((Path(td) / 'r0.bin').exists())
            # 評估日：一致性重播（不加逾時缺日）
            with clock(s.cal[-1] + 'T02:00:00'), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(E.main(['replay', '--inputs', str(root), '--config', str(cfgp), '--ops-log', str(olog), '--until', until,
                                         '--out', str(Path(td) / 'r1.bin')]), 0)
                self.assertEqual(E.main(['compare', '--config', str(cfgp), '--ops-log', str(olog), '--replay', str(Path(td) / 'r1.bin'),
                                         '--sealed-log', str(slog)]), 0)
                lg = Path(td) / 'late.txt'; lg.write_text(s.d(9) + '\n', encoding='utf-8')
                self.assertEqual(E.main(['replay', '--inputs', str(root), '--config', str(cfgp), '--ops-log', str(olog), '--until', until,
                                         '--out', str(Path(td) / 'r2.bin'), '--late-gaps', str(lg)]), 0)
                self.assertEqual(E.main(['compare', '--config', str(cfgp), '--ops-log', str(olog), '--replay', str(Path(td) / 'r2.bin'),
                                         '--sealed-log', str(slog)]), E.ERR_ORDER)      # 判定用重播不得作一致性比對
            r1 = E.load((Path(td) / 'r1.bin').read_bytes()); r2 = E.load((Path(td) / 'r2.bin').read_bytes())
            self.assertFalse([d for d in r1['days'] if d['day'] == s.d(9)][0]['gap'])
            self.assertTrue([d for d in r2['days'] if d['day'] == s.d(9)][0]['gap'])
            self.assertNotEqual(trades(r1, 'P|4.1', '1101'), trades(r2, 'P|4.1', '1101'))   # d9 出場順延到 d10
            with open(olog, encoding='utf-8') as fh: ops = list(csv.DictReader(fh))
            self.assertEqual(sum(1 for r in ops if r['cmd'] == 'replay' and r['note'] == 'refused'), 1)
            self.assertEqual(sum(1 for r in ops if r['cmd'] == 'daily' and r['exit_code'] == '0'), len(lines))
            # 重寫當日 → error 5；竄改 SEALED_LOG 舊列 → error 6
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(E.main(['daily', '--inputs', str(root), '--config', str(cfgp), '--sealed-log', str(slog),
                                         '--ops-log', str(olog), '--date', s.d(20)]), E.ERR_ORDER)
            txt = slog.read_text(encoding='utf-8').splitlines()
            row = txt[3].split(','); row[2] = 'f' * 64; txt[3] = ','.join(row)     # 股數 sha 被改 → error 6
            txt = [l for l in txt if not l.startswith(until + ',')]
            slog.write_text('\n'.join(txt) + '\n', encoding='utf-8')
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(E.main(['daily', '--inputs', str(root), '--config', str(cfgp), '--sealed-log', str(slog),
                                         '--ops-log', str(olog), '--date', until]), E.ERR_CHAIN)

    def test_daily_equals_replay_shas(self):
        s = self._scenario(); until = s.d(20)
        with tempfile.TemporaryDirectory() as td:
            root = s.write(Path(td) / 'in', until, (s.d(12),))
            cfgp = Path(td) / 'cfg.json'; cfgp.write_text(json.dumps(s.cfg()), encoding='utf-8')
            slog = Path(td) / 'S.csv'; olog = Path(td) / 'O.csv'
            with contextlib.redirect_stdout(io.StringIO()):
                for d in s.cal[s.H:]:
                    if d > until: break
                    if d == s.d(12) or d == s.d(15): continue          # d15：輸入在但當日引擎未執行
                    E.main(['daily', '--inputs', str(root), '--config', str(cfgp), '--sealed-log', str(slog), '--ops-log', str(olog), '--date', d])
            out = E.replay(root, s.cfg(), SPEC, until)
            res = E.compare(out, slog)
            self.assertFalse(E.compare_failed(res)); self.assertEqual(res['money_diff'], [])
            self.assertEqual(res['missing'], [s.d(12), s.d(15)])
            self.assertGreater(len(trades(out, 'P|4.1')), 4)
            # 竄改偵測：重播輸出改一股 → sha 不符
            bad = json.loads(json.dumps(out))
            for d in bad['days']:
                for t in d['paths']['P|4.1']['trades']:
                    if t[1] == '1101': t[3] += 1
            bad['day_sha'] = {d['day']: E.day_sha(d) for d in bad['days']}
            bad['day_sha_shares'] = {d['day']: E.day_sha_shares(d) for d in bad['days']}
            self.assertNotEqual(E.compare(bad, slog)['shares_mismatch'], [])

    def test_tm_paths_filter(self):
        s = self._scenario()
        with tempfile.TemporaryDirectory() as td:
            root = s.write(Path(td) / 'in', s.d(10))
            out = E.replay(root, s.cfg(), SPEC, s.d(10), paths=['P'])
            self.assertEqual(sorted(out['days'][-1]['paths']), ['P|4.1', 'P|4.2'])
            with self.assertRaises(E.EngineError): E.compare(out, Path(td) / 'none.csv')


class TestArchiveFormatV03(unittest.TestCase):            # ARCHIVE_FORMAT、D-087
    def test_format_field_checked(self):
        s = Syn()
        with tempfile.TemporaryDirectory() as td:
            root = s.write(Path(td) / 'in', s.d(3))
            m = root / '_init' / 'MANIFEST.json'; j = json.loads(m.read_text(encoding='utf-8')); j['format'] = 'X'
            m.write_text(json.dumps(j), encoding='utf-8')
            with self.assertRaises(E.EngineError) as cm: E.replay(root, s.cfg(), SPEC, s.d(3))
            self.assertEqual(cm.exception.code, E.ERR_INPUT)

    def test_price_columns_required(self):
        s = Syn(); s.PCOLS = [c for c in Syn.PCOLS if c != 'ref_price']
        with tempfile.TemporaryDirectory() as td:
            root = s.write(Path(td) / 'in', s.d(3))
            with self.assertRaises(E.EngineError) as cm: E.replay(root, s.cfg(), SPEC, s.d(3))
            self.assertEqual(cm.exception.code, E.ERR_INPUT)

    def test_missing_prices_is_gap_unknown_too(self):           # D-087 ③
        s = Syn(); s.missing_cat[Syn().d(3)] = ['prices', 'etf_0050_events']; s.missing_cat[Syn().d(4)] = ['xyz']
        out = run(s, s.d(6))
        g = {d['day']: d['gap'] for d in out['days']}
        self.assertTrue(g[s.d(3)]); self.assertTrue(g[s.d(4)]); self.assertFalse(g[s.d(5)])

    def test_missing_etf_only_trades_and_defers_dividend(self):  # D-087 ③
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3)
        s.etf_events.append((s.d(4), '息', 1.5, '', s.d(4)))
        s.missing_cat[s.d(4)] = ['etf_0050_events']
        out = run(s, s.d(8))
        d4 = [d for d in out['days'] if d['day'] == s.d(4)][0]
        self.assertFalse(d4['gap'])
        self.assertEqual(trades(out, 'P|4.1', '1101')[0][0], s.d(4))              # 照常交易
        cr = [l for l in logs(out, 'P|4.1') if '除息' in l[2]]
        self.assertEqual(cr[0][0], s.d(5)); self.assertIn('補入帳', cr[0][2])
        self.assertIn(f"× {state(out, 'P|4.1', s.d(3))['etf']} 股", cr[0][2])       # 除息前一交易日收盤持股

    def test_ref_blank_no_entry(self):                           # D-089 B-3：參考價取不到 → 不進場（v0.3 的前收備援已刪）
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3); s.no_ref.add((s.d(4), '1101'))
        out = run(s, s.d(8))
        self.assertEqual(trades(out, 'P|4.1', '1101'), [])
        self.assertTrue(any('無官方參考價' in l[2] for l in logs(out, 'P|4.1')))

    def test_split_factor_definition(self):
        s = Syn(); s.etf_events.append((s.d(5), '分割', '', 4.0, s.d(2)))
        out = run(s, s.d(6))
        self.assertEqual(state(out, 'P|4.1', s.d(5))['etf'], 4 * state(out, 'P|4.1', s.d(4))['etf'])
        s2 = Syn(); s2.etf_events.append((s2.d(5), '分割', '', 0.25, s2.d(2)))
        with self.assertRaises(E.EngineError) as cm: run(s2, s2.d(6))
        self.assertEqual(cm.exception.code, E.ERR_INPUT)


class TestCalendarAppend(unittest.TestCase):              # D-087 ②
    def _syn(self):
        s = Syn(n=200, first='2031-06-02'); s.init_cal_year = 2031
        self.ye = max(k for k in range(-s.H, len(s.cal) - s.H) if s.d(k).startswith('2031'))
        return s

    def _hold_to_year_end(self, s):
        s.add_stock('1101'); s.disposal('1101', s.d(self.ye - 5), s.d(self.ye - 4), s.d(self.ye))

    def test_delivered_in_december_equals_full_calendar(self):
        s = self._syn(); self._hold_to_year_end(s); s.cal_deliver = s.d(self.ye - 3)
        a = run(s, s.d(self.ye + 6))
        s.init_cal_year = None; s.cal_deliver = None
        b = run(s, s.d(self.ye + 6))
        self.assertEqual([d['day'] for d in a['days']], [d['day'] for d in b['days']])
        for pid in E.PATHS: self.assertEqual(trades(a, pid), trades(b, pid))
        self.assertEqual(a['day_sha'], b['day_sha'])
        self.assertEqual([t[0] for t in trades(a, 'P|4.1', '1101')], [s.d(self.ye - 4), s.d(self.ye + 1)])

    def test_late_calendar_days_are_gaps(self):
        s = self._syn(); self._hold_to_year_end(s); s.cal_deliver = s.d(self.ye + 3)
        out = run(s, s.d(self.ye + 6))
        g = {d['day']: d['gap'] for d in out['days']}
        self.assertTrue(g[s.d(self.ye + 1)]); self.assertTrue(g[s.d(self.ye + 2)]); self.assertFalse(g[s.d(self.ye + 3)])
        self.assertEqual([t[0] for t in trades(out, 'P|4.1', '1101')], [s.d(self.ye - 4), s.d(self.ye + 3)])
        with tempfile.TemporaryDirectory() as td:          # 逐日：缺年度日曆當日 → error 2（封存缺，不寫 SEALED_LOG）
            root = s.write(Path(td) / 'in', s.d(self.ye + 3))
            cfgp = Path(td) / 'c.json'; cfgp.write_text(json.dumps(s.cfg()), encoding='utf-8')
            a = ['--inputs', str(root), '--config', str(cfgp), '--sealed-log', str(Path(td) / 'S.csv'), '--ops-log', str(Path(td) / 'O.csv')]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(E.main(['daily'] + a + ['--date', s.d(self.ye + 1)]), E.ERR_INPUT)
                self.assertEqual(E.main(['daily'] + a + ['--date', s.d(self.ye + 3)]), 0)

    def test_never_delivered_stops_at_year_end(self):
        s = self._syn(); out = run(s, s.d(self.ye + 6))
        self.assertEqual(out['days'][-1]['day'], s.d(self.ye))

    def test_extension_needs_next_year_calendar(self):
        s = self._syn(); self._hold_to_year_end(s)
        s.disposal('1101', s.d(self.ye - 1), s.d(self.ye + 1), s.d(self.ye + 5))
        s.cal_deliver = s.d(self.ye + 1)
        out = run(s, s.d(self.ye + 8))
        self.assertTrue(any(l[0] == s.d(self.ye) and '日曆不足' in l[2] for l in logs(out, 'P|4.1')))
        self.assertEqual([t[0] for t in trades(out, 'P|4.1', '1101')], [s.d(self.ye - 4), s.d(self.ye + 6)])

    def test_calendar_file_must_be_contiguous(self):
        s = self._syn(); s.cal_deliver = s.d(self.ye - 3)
        with tempfile.TemporaryDirectory() as td:
            root = s.write(Path(td) / 'in', s.d(self.ye - 3))
            dd = root / s.d(self.ye - 3); bad = dd / 'calendar_2033.txt'; (dd / 'calendar_2032.txt').rename(bad)
            m = dd / 'MANIFEST.json'; j = json.loads(m.read_text(encoding='utf-8'))
            for e in j['files']:
                if e['path'] == 'calendar_2032.txt': e['path'] = 'calendar_2033.txt'
            m.write_text(json.dumps(j), encoding='utf-8')
            with self.assertRaises(E.EngineError) as cm: E.replay(root, s.cfg(), SPEC, s.d(self.ye - 3))
            self.assertIn(cm.exception.code, (E.ERR_INPUT,))


class TestToleranceCompare(unittest.TestCase):            # D-087 ④
    def test_tolerance_and_ref_replay(self):
        s = TestGapReplayAndGuards()._scenario(); until = s.d(18)
        with tempfile.TemporaryDirectory() as td:
            root = s.write(Path(td) / 'in', until)
            cfgp = Path(td) / 'cfg.json'; cfgp.write_text(json.dumps(s.cfg()), encoding='utf-8')
            slog = Path(td) / 'S.csv'; olog = Path(td) / 'O.csv'
            with contextlib.redirect_stdout(io.StringIO()):
                for d in s.cal[s.H:]:
                    if d > until: break
                    E.main(['daily', '--inputs', str(root), '--config', str(cfgp), '--sealed-log', str(slog), '--ops-log', str(olog), '--date', d])
            ref = E.replay(root, s.cfg(), SPEC, until)

            def perturb(delta, shares=False):
                o = json.loads(json.dumps(ref))
                d = o['days'][8]
                d['paths']['P|4.1']['nav'] += delta
                if shares: d['paths']['P|4.1']['etf'] += 1
                o['day_sha'] = {x['day']: E.day_sha(x) for x in o['days']}
                o['day_sha_shares'] = {x['day']: E.day_sha_shares(x) for x in o['days']}
                return o, d['day']
            ok, day = perturb(0.6)                          # 模擬跨平台浮點：金額差 < 1 元
            r = E.compare(ok, slog)
            self.assertEqual(r['money_diff'], [day]); self.assertEqual(r['money_unverified'], [day]); self.assertTrue(E.compare_failed(r))
            r = E.compare(ok, slog, ref)
            self.assertFalse(E.compare_failed(r)); self.assertEqual(r['tol_fail'], [])
            r = E.compare(ok, slog, dict(ref, python='0.0.0'), platform.python_version())     # D-088 ①：參照重播須在鎖定版本
            self.assertEqual(r['money_unverified'], [day]); self.assertTrue(E.compare_failed(r))
            big, _ = perturb(1.5)
            r = E.compare(big, slog, ref); self.assertEqual(r['tol_fail'], [day]); self.assertTrue(E.compare_failed(r))
            sh, _ = perturb(0.0, shares=True)
            r = E.compare(sh, slog, ref); self.assertEqual(r['shares_mismatch'], [day]); self.assertTrue(E.compare_failed(r))
            self.assertEqual(E.compare_tol(ok, ref), []); self.assertEqual(E.compare_tol(big, ref), [day])
            # ref 必須重現 SEALED_LOG（證明是逐日執行的結果）
            r = E.compare(ok, slog, ok); self.assertEqual(r['ref_mismatch'], [day]); self.assertTrue(E.compare_failed(r))
            # CLI：--ref-replay
            p1 = Path(td) / 'ev.bin'; p2 = Path(td) / 'ref.bin'; p1.write_bytes(E.dump(ok)); p2.write_bytes(E.dump(ref))
            with clock(s.cal[-1] + 'T02:00:00'), contextlib.redirect_stdout(io.StringIO()):
                base = ['compare', '--config', str(cfgp), '--ops-log', str(olog), '--replay', str(p1), '--sealed-log', str(slog)]
                self.assertEqual(E.main(base), 1)
                self.assertEqual(E.main(base + ['--ref-replay', str(p2)]), 0)

    def test_daily_money_only_diff_does_not_halt(self):
        s = TestGapReplayAndGuards()._scenario(); until = s.d(12)
        with tempfile.TemporaryDirectory() as td:
            root = s.write(Path(td) / 'in', until)
            cfgp = Path(td) / 'cfg.json'; cfgp.write_text(json.dumps(s.cfg()), encoding='utf-8')
            slog = Path(td) / 'S.csv'; olog = Path(td) / 'O.csv'
            a = ['--inputs', str(root), '--config', str(cfgp), '--sealed-log', str(slog), '--ops-log', str(olog)]
            with contextlib.redirect_stdout(io.StringIO()):
                for d in s.cal[s.H:]:
                    if d >= until: break
                    E.main(['daily'] + a + ['--date', d])
                txt = slog.read_text(encoding='utf-8').splitlines()
                row = txt[2].split(','); row[1] = 'e' * 64; txt[2] = ','.join(row)      # 只改完整 sha（模擬浮點差）
                slog.write_text('\n'.join(txt) + '\n', encoding='utf-8')
                self.assertEqual(E.main(['daily'] + a + ['--date', until]), 0)
            with open(olog, encoding='utf-8') as fh: last = list(csv.DictReader(fh))[-1]
            self.assertIn('金額 sha 不同', last['note'])


class TestV04(unittest.TestCase):                         # MON_AUDIT10、D-088、D-089
    def _split(self, src_k, entry=False):
        s = Syn(); s.splits[E.ETF] = (s.d(5), 4)
        s.etf_events.append((s.d(5), '分割', '', 4.0, s.d(src_k)))
        if entry: s.add_stock('1101'); ev(s, '1101', 4)               # 分割日進場，須賣 0050
        return s, run(s, s.d(10))

    def test_split_on_time_with_entry(self):                    # A-1：補股只對除權前一日持股
        s, out = self._split(2, entry=True)
        e4 = state(out, 'P|4.1', s.d(4))['etf']
        sold = sum(t[3] for t in trades(out, 'P|4.1', E.ETF) if t[0] == s.d(5) and t[2] == 'S')
        bought = sum(t[3] for t in trades(out, 'P|4.1', E.ETF) if t[0] == s.d(5) and t[2] == 'B')
        self.assertGreater(sold, 0)
        self.assertEqual(state(out, 'P|4.1', s.d(5))['etf'], 4 * e4 - sold + bought)
        for k in range(5, 11): self.assertLess(abs(nav(out, 'P|4.1', s.d(k)) / nav(out, 'P|4.1', s.d(4)) - 1), 0.05)

    def test_split_late_days_are_gaps(self):                    # A-1／B-5：分割資料未及時封存 → 封存缺至資料到
        s, out = self._split(7, entry=True)
        g = {d['day']: d['gap'] for d in out['days']}
        self.assertTrue(g[s.d(5)]); self.assertTrue(g[s.d(6)]); self.assertFalse(g[s.d(7)])
        self.assertEqual(trades(out, 'P|4.1', '1101'), [])                         # 分割日進場未發生（封存缺不順延）
        e4 = state(out, 'P|4.1', s.d(4))['etf']
        self.assertEqual(state(out, 'P|4.1', s.d(7))['etf'], 4 * e4)
        for k in range(5, 11): self.assertLess(abs(nav(out, 'P|4.1', s.d(k)) / nav(out, 'P|4.1', s.d(4)) - 1), 0.05)

    def test_official_ref_used_on_no_compare_day(self):        # B-3
        s = Syn(); s.add_stock('1101'); s.add_stock('1102'); ev(s, '1101', 3); ev(s, '1102', 3)
        for c in ('1101', '1102'): s.no_cmp.add((s.d(4), c))
        pc = s.prices()[s.d(4)]['1101']['ref_price']
        s.refs.append((s.d(4), '1101', 'twse', round(pc * 0.9, 2), s.d(3)))           # 官方除權息參考價（低於前收）
        s.set(s.d(4), '1101', open=E.limit_prices(round(pc * 0.9, 2))[0])               # 以官方參考價計為漲停
        out = run(s, s.d(8))
        self.assertEqual(trades(out, 'P|4.1', '1101'), [])
        self.assertTrue(any(l[1].startswith('TWSE:1101') and l[2] == 'R-02 開盤漲停' for l in logs(out, 'P|4.1')))
        self.assertEqual(trades(out, 'P|4.1', '1102'), [])                               # 不比價、官方檔無 → 不進場
        self.assertTrue(any(l[1].startswith('TWSE:1102') and '無官方參考價' in l[2] for l in logs(out, 'P|4.1')))

    def test_official_ref_late_not_used(self):                 # 官方檔封存日 > 當日 → 當日不可用
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3); s.no_cmp.add((s.d(4), '1101'))
        pc = s.prices()[s.d(4)]['1101']['ref_price']
        s.refs.append((s.d(4), '1101', 'twse', pc, s.d(5)))
        self.assertEqual(trades(run(s, s.d(8)), 'P|4.1', '1101'), [])

    def test_exit_deferred_without_ref(self):                   # B-3：出場順延
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3); s.no_cmp.add((s.d(9), '1101'))
        out = run(s, s.d(12))
        self.assertEqual([t[0] for t in trades(out, 'P|4.1', '1101')], [s.d(4), s.d(10)])
        self.assertTrue(any(l[0] == s.d(9) and '無官方參考價' in l[2] for l in logs(out, 'P|4.1')))

    def test_delist_after_suspension(self):                     # B-4
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3, length=15)
        for k in range(7, 10): s.drop_rows.add((s.d(k), '1101'))             # 停止買賣 d7～d9（無價格列）
        for k in range(10, 20): s.set(s.d(k), '1101', open='', close='', value=0, delisted=1)   # 終止上市日 d10 起帶標示
        out = run(s, s.d(12))
        t = trades(out, 'P|4.1', '1101')
        self.assertEqual([x[0] for x in t], [s.d(4), s.d(10)])
        self.assertEqual(t[1][4], s.prices()[s.d(6)]['1101']['close'])
        lg = [l[2] for l in logs(out, 'P|4.1') if l[0] == s.d(10) and '下市結算' in l[2]][0]
        self.assertIn(f'結算基準日 {s.d(7)}', lg)
        for k in (7, 8, 9):                                                   # 停止買賣期間：照持有、以最後收盤評價（報酬 0）
            self.assertEqual(dict(state(out, 'P|4.1', s.d(k))['hold'])['1101'], t[0][3])
            self.assertFalse(any(x[0] == s.d(k) and x[1] == '1101' for x in t))

    def test_delisted_flag_with_price_ignored(self):           # N-2／C-3
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3, length=10); s.set(s.d(6), '1101', delisted=1)
        out = run(s, s.d(16))
        self.assertEqual([t[0] for t in trades(out, 'P|4.1', '1101')], [s.d(4), s.d(14)])
        self.assertEqual(out['anomalies'], [[s.d(6), '1101', '下市標示但有價格列：不認標示']])

    def test_nonordinary_any_version(self):                    # N-1
        s = Syn(); s.add_stock('1101'); ev(s, '1101', 3, sec_kind='特別股', upstream=Syn().d(3) + 'T10:00:00Z')
        s.disposal('1101', s.d(3), s.d(4), s.d(8), recv=s.d(3) + 'T10:35:00Z', sec_kind='')
        out = run(s, s.d(8))
        self.assertEqual(trades(out, 'P|4.1', '1101'), [])
        self.assertTrue(any('U-02' in l[2] for l in logs(out, 'P|4.1')))

    def test_env_lock(self):                                    # D-088 ①
        s = TestGapReplayAndGuards()._scenario(); until = s.d(8)
        with tempfile.TemporaryDirectory() as td:
            root = s.write(Path(td) / 'in', until)
            cfgp = Path(td) / 'cfg.json'; cfgp.write_text(json.dumps(s.cfg(python_version='0.0.0')), encoding='utf-8')
            slog = Path(td) / 'S.csv'; olog = Path(td) / 'O.csv'
            with contextlib.redirect_stdout(io.StringIO()):
                for d in s.cal[s.H:]:
                    if d > until: break
                    self.assertEqual(E.main(['daily', '--inputs', str(root), '--config', str(cfgp), '--sealed-log', str(slog),
                                             '--ops-log', str(olog), '--date', d]), 0)
            with open(slog, encoding='utf-8') as fh: st = {r['status'] for r in csv.DictReader(fh)}
            self.assertEqual(st, {'env_mismatch'})
            r = E.compare(E.replay(root, s.cfg(), SPEC, until), slog)
            self.assertEqual(len(r['env_mismatch']), 9); self.assertTrue(E.compare_failed(r))
            with open(olog, encoding='utf-8') as fh: self.assertIn('鎖定版本不符', list(csv.DictReader(fh))[-1]['note'])


if __name__ == '__main__':
    unittest.main()
