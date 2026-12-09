#!/usr/bin/env python3
"""c4d_archive_inputs.py 單元測試（合成資料；不連網、不讀真實價格；另以引擎 v0.2 的 Inputs 讀檔層核對格式相容，只讀不改引擎）。
python3 -I -B -W error::ResourceWarning agents/c4d/tools/test_c4d_archive.py
"""
import csv, datetime as dt, glob, gzip, hashlib, io, json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import c4d_archive_inputs as A  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'engine'))
import c4d_engine as ENG  # noqa: E402

UTC = dt.timezone.utc
TPE = A.TPE
S = '2027-01-05'
SNAP_COLS = ['market', 'code', 'name', 'announce_date', 'start_date', 'end_date', 'cumulative', 'reason', 'measure', 'content',
             'first_seen_utc', 'received_utc']


def tp(y, m, d, hh, mm):
    return dt.datetime(y, m, d, hh, mm, tzinfo=TPE)


def wcsv(path, cols, rows, mode='w'):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = mode == 'w' or not os.path.exists(path)
    with open(path, mode, encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator='\n')
        if new:
            w.writeheader()
        w.writerows(rows)


class Clock:
    def __init__(self):
        self.t = 0.0

    def set(self, t):
        self.t = t.timestamp()

    def __call__(self):
        return self.t


def syn_raw(d, extra=()):
    """合成日 K 列（虛構代號與價格）。"""
    rows = [dict(date=d, code='1101', market='twse', open=20.0, close=21.0, amount=5_000_000, change=0.0, limit=''),
            dict(date=d, code='0050', market='twse', open=50.0, close=50.5, amount=9_000_000, change=0.0, limit=''),
            dict(date=d, code='6999', market='tpex', open=None, close=None, amount=0, change=None, limit=''),
            dict(date=d, code='123456', market='tpex', open=1.0, close=1.0, amount=1, change=0.0, limit=''),    # 非四碼
            dict(date=d, code='7777', market='emerging', open=1.0, close=1.0, amount=1, change=0.0, limit='')]  # 興櫃
    return rows + list(extra)


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='c4d_arch_test_')
        self.dirs = dict(forward=os.path.join(self.d, 'forward'), disp=os.path.join(self.d, 'disp'), lists=os.path.join(self.d, 'lists'),
                         daily=os.path.join(self.d, 'daily'), e50=os.path.join(self.d, 'e50', 'etf_0050_events.csv'))
        for k in ('forward', 'disp', 'lists'):
            os.makedirs(self.dirs[k])
        wcsv(self.dirs['e50'], ['date', 'kind', 'prev_close', 'ref_price', 'value', 'factor', 'source', 'prev_close_matches_daily'],
             [dict(date='2025-06-18', kind='分割', prev_close='4', ref_price='1', value='', factor='4.0', source='x', prev_close_matches_daily='1'),
              dict(date='2026-07-21', kind='息', prev_close='2', ref_price='1', value='0.6', factor='1.1', source='x', prev_close_matches_daily='1')])
        self.clk = Clock()
        self.raw = {}
        self.n = 0
        self.refrows = []

    def refl(self, repo, since):
        return [r for r in self.refrows if r['date'] >= since], 'f' * 40, 0

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def loader(self, daily_dir, days):
        return {d: [dict(r) for r in self.raw.get(d, [])] for d in days}

    def arch(self):
        return A.Archiver(self.dirs, self.clk, self.loader, self.refl)

    def iso(self, t):
        return A.iso(t)

    def disp_snap(self, t, market='twse', code='2330', ann='2027-01-04', start='2027-01-05', end='2027-01-11', reason='連續3次'):
        stamp = t.astimezone(UTC).strftime('%Y%m%dT%H%M%S') + f'{self.n:03d}Z'; self.n += 1
        rel = f'snapshots/{stamp}_{market}.csv'
        body = io.StringIO(); w = csv.DictWriter(body, fieldnames=SNAP_COLS, lineterminator='\n'); w.writeheader()
        w.writerow(dict(market=market, code=code, name='虛構', announce_date=ann, start_date=start, end_date=end, cumulative='1', reason=reason,
                        measure='第一次處置', content='', first_seen_utc=self.iso(t), received_utc=self.iso(t)))
        b = body.getvalue().encode('utf-8')
        os.makedirs(os.path.join(self.dirs['disp'], 'snapshots'), exist_ok=True)
        with open(os.path.join(self.dirs['disp'], rel), 'wb') as fh:
            fh.write(b)
        with open(os.path.join(self.dirs['disp'], 'runs.jsonl'), 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(dict(status='ok', market=market, received_utc=self.iso(t), snapshot=rel,
                                     snapshot_sha256=hashlib.sha256(b).hexdigest())) + '\n')
        return rel

    def list_file(self, feed, data_date, t, body, market):
        blob = hashlib.sha1(body + str(t).encode()).hexdigest()
        rel = f'snapshots/{feed}/{data_date}__{blob[:12]}.csv'
        p = os.path.join(self.dirs['lists'], rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as fh:
            fh.write(body)
        wcsv(os.path.join(self.dirs['lists'], 'first_seen.csv'),
             ['feed', 'market', 'data_date', 'upstream_path', 'blob_sha', 'snapshot', 'sha256', 'rows', 'received_utc', 'upstream_commit',
              'upstream_commit_time', 'upstream_time_ok', 'run_id'],
             [dict(feed=feed, market=market, data_date=data_date, upstream_path='x', blob_sha=blob, snapshot=rel,
                   sha256=hashlib.sha256(body).hexdigest(), rows=1, received_utc=self.iso(t), upstream_commit='c' * 40,
                   upstream_commit_time='', upstream_time_ok=1, run_id='r')], mode='a')
        return rel

    def upstream(self, t, rows):
        cols = ['market', 'code', 'announce_date', 'start_date', 'end_date', 'name', 'sec_kind', 'count', 'reason', 'upstream_commit',
                'upstream_commit_time', 'received_utc', 'baseline', 'run_id']
        wcsv(os.path.join(self.dirs['lists'], 'disp_upstream_firstseen.csv'), cols,
             [dict(r, received_utc=self.iso(t), run_id='r') for r in rows], mode='a')
        with open(os.path.join(self.dirs['lists'], 'runs.jsonl'), 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(dict(status='ok', received_utc=self.iso(t))) + '\n')

    def seed_init(self):
        t0 = tp(2026, 12, 30, 8, 20)
        self.upstream(t0, [dict(market='twse', code='1101', announce_date='2016-01-04', start_date='2016-01-05', end_date='2016-01-11',
                                name='虛構', sec_kind='普通股', count='1', reason='x', upstream_commit='', upstream_commit_time='', baseline='1'),
                           dict(market='tpex', code='6999', announce_date='2016-02-04', start_date='2016-02-05', end_date='2016-02-11',
                                name='虛構', sec_kind='普通股', count='1', reason='x', upstream_commit='', upstream_commit_time='', baseline='1')])
        self.list_file('fulldelivery_twse', '2026-12-31', t0, b'date,stock_id,name,split_auction\n2026-12-31,1234,x,0\n', 'twse')
        self.list_file('delisted_meta', '2026-12-30', t0, b'delist_date,stock_id,name,asof,market\n2026-12-01,5555,y,2026-12-30,tpex\n', '')
        self.disp_snap(tp(2026, 12, 31, 18, 31))
        for d in ('2026-12-30', '2026-12-31', '2027-01-04'):
            self.raw[d] = syn_raw(d)
        self.clk.set(tp(2027, 1, 4, 20, 0))
        return self.arch().init(S)

    def engine_inputs(self, until):
        return ENG.Inputs(os.path.join(self.dirs['forward'], 'inputs'), until, S)

    def man(self, d):
        with open(os.path.join(self.dirs['forward'], 'inputs', d, 'MANIFEST.json'), encoding='utf-8') as fh:
            return json.load(fh)

    def prices(self, d):
        with gzip.open(os.path.join(self.dirs['forward'], 'inputs', d, f'prices_{d}.csv.gz'), 'rt', encoding='utf-8') as fh:
            return {r['code']: r for r in csv.DictReader(fh)}


class TestArchive(Base):
    def test_init_and_daily_engine_compatible(self):
        self.seed_init()
        m0 = self.man('_init')
        self.assertIsNone(m0['prev_manifest_sha256'])
        self.assertEqual({f['path'] for f in m0['files']} >= {'calendar.txt', 'prices_hist.csv.gz', 'disposal_history.csv', 'coverage.json',
                                                                'etf_0050_events.csv'}, True)
        snap = self.disp_snap(tp(2027, 1, 5, 18, 31), code='2454', ann='2027-01-05', start='2027-01-06', end='2027-01-12')
        self.list_file('chtm_tpex', '2027-01-05', tp(2027, 1, 6, 8, 20),
                       b'date,stock_id,name,changed,split_auction,managed,match_cycle_min,halted,fin_watch\n2027-01-05,6999,z,1,0,0,10,0,0\n', 'tpex')
        self.upstream(tp(2027, 1, 6, 8, 20), [dict(market='twse', code='2454', announce_date='2027-01-05', start_date='2027-01-06',
                                                   end_date='2027-01-12', name='虛構', sec_kind='普通股', count='1', reason='x',
                                                   upstream_commit='d' * 40, upstream_commit_time='2027-01-05T10:50:00+00:00', baseline='0')])
        self.raw[S] = syn_raw(S)
        self.clk.set(tp(2027, 1, 6, 8, 47))
        msha, ents, missing = self.arch().daily(S)
        self.assertEqual(missing, [])
        m = self.man(S)
        with open(os.path.join(self.dirs['forward'], 'inputs', '_init', 'MANIFEST.json'), 'rb') as fh:
            self.assertEqual(m['prev_manifest_sha256'], hashlib.sha256(fh.read()).hexdigest())
        paths = {f['path']: f for f in m['files']}
        self.assertIn('disp/' + os.path.basename(snap), paths)
        self.assertEqual(paths['disp/' + os.path.basename(snap)]['acquired_utc'], '2027-01-05T10:31:00.000Z')
        self.assertTrue(any(p.startswith('lists/chtm_tpex/2027-01-05__') for p in paths))
        self.assertIn('disp_upstream_firstseen.csv', paths)
        self.assertIn(f'prices_{S}.csv.gz', paths)
        log = A.rd_csv(os.path.join(self.dirs['forward'], 'INPUT_LOG.csv'))
        self.assertEqual(sum(1 for r in log if r['date'] == S), len(m['files']) + 1)
        inp = self.engine_inputs(S)                                            # 引擎讀檔層：鏈、sha、欄位皆可讀
        self.assertIn(S, inp.sealed_days)
        self.assertEqual(inp.row(S, '1101')['prev_close'], 21.0)               # ref_price＝前一有成交日收盤（D-089 B-3）
        self.assertIn('ref_official.csv', paths)
        self.assertTrue(any(l['market'] == 'TPEX' and l['data_date'] == '2027-01-05' and '6999' in l['codes'] for l in inp.lists))
        self.assertTrue(any(o['code'] == '2454' and o['src'] == S for o in inp.disp))
        self.assertIn(('2025-06-18', '分割'), inp.etf_events)
        self.assertEqual(inp.etf_events[('2025-06-18', '分割')]['ratio'], 4)

    def test_price_filter_and_delisted(self):
        self.seed_init()
        self.raw[S] = syn_raw(S)
        self.clk.set(tp(2027, 1, 6, 8, 47))
        self.arch().daily(S)
        p = self.prices(S)
        self.assertEqual(set(p), {'1101', '0050', '6999', '5555'})            # 非四碼、興櫃不收；下市股每日帶一列
        self.assertEqual(p['5555']['delisted'], '1'); self.assertEqual(p['5555']['close'], '')
        self.assertEqual((p['6999']['open'], p['6999']['ref_price'], p['6999']['delisted']), ('', '', '0'))   # 無成交
        self.assertEqual(list(p['1101']), A.PRICE_COLS)

    def test_delisted_pit_uses_list_before_0900(self):
        self.seed_init()
        self.list_file('delisted_meta', '2027-01-05', tp(2027, 1, 5, 9, 0),    # 恰 09:00 收到 → D 日不可用
                       b'delist_date,stock_id,name,asof,market\n2027-01-05,1101,y,2027-01-05,twse\n', '')
        self.raw[S] = syn_raw(S)
        self.clk.set(tp(2027, 1, 6, 8, 47))
        self.arch().daily(S)
        self.assertEqual(self.prices(S)['1101']['delisted'], '0')
        self.raw['2027-01-06'] = [r for r in syn_raw('2027-01-06') if r['code'] != '1101']   # 下市後無價格列（D-089 C-3）
        self.clk.set(tp(2027, 1, 7, 8, 47))
        self.arch().daily('2027-01-06')
        self.assertEqual((self.prices('2027-01-06')['1101']['delisted'], self.prices('2027-01-06')['1101']['close']), ('1', ''))

    def test_window_moves_late_items_to_next_day(self):
        self.seed_init()
        self.raw[S] = syn_raw(S); self.raw['2027-01-06'] = syn_raw('2027-01-06')
        self.clk.set(tp(2027, 1, 6, 8, 47))
        self.arch().daily(S)
        late = self.disp_snap(tp(2027, 1, 6, 8, 50))                           # 封存之後收到（例：08:45 retry 晚回）
        self.clk.set(tp(2027, 1, 7, 8, 47))
        self.arch().daily('2027-01-06')
        self.assertNotIn('disp/' + os.path.basename(late), {f['path'] for f in self.man(S)['files']})
        self.assertIn('disp/' + os.path.basename(late), {f['path'] for f in self.man('2027-01-06')['files']})
        self.assertEqual(self.man('2027-01-06')['window_start_utc'], self.man(S)['window_end_utc'])
        inp = self.engine_inputs('2027-01-06')
        self.assertEqual(inp.sealed_days, {S, '2027-01-06'})

    def test_refusals(self):
        self.seed_init()
        self.raw[S] = syn_raw(S)
        self.clk.set(tp(2027, 1, 6, 9, 0))                                     # 次一交易日 09:00 → 逾時
        with self.assertRaises(A.Refuse):
            self.arch().daily(S)
        self.clk.set(tp(2027, 1, 6, 8, 47))
        self.arch().daily(S)
        with self.assertRaises(A.Refuse):
            self.arch().daily(S)                                               # 不得重寫
        self.clk.set(tp(2027, 1, 9, 8, 47))
        with self.assertRaises(A.Refuse):
            self.arch().daily('2027-01-09')                                    # 週六
        with self.assertRaises(A.Refuse):
            self.arch().init(S)                                                # _init 不得重寫
        self.assertEqual(A.main(['--date', '2027-01-09'], self.dirs, self.clk, self.loader, self.refl), 2)

    def test_missing_prices_is_gap_day(self):
        self.seed_init()
        self.clk.set(tp(2027, 1, 6, 8, 47))
        _, _, missing = self.arch().daily(S)
        self.assertEqual(missing, ['prices'])
        self.assertNotIn(S, self.engine_inputs(S).sealed_days)                  # 引擎視為封存缺日

    def test_tampered_snapshot_refused(self):
        self.seed_init()
        rel = self.disp_snap(tp(2027, 1, 5, 18, 31))
        with open(os.path.join(self.dirs['disp'], rel), 'ab') as fh:
            fh.write(b'x')
        self.raw[S] = syn_raw(S)
        self.clk.set(tp(2027, 1, 6, 8, 47))
        with self.assertRaises(A.Refuse):
            self.arch().daily(S)
        self.assertFalse(os.path.exists(os.path.join(self.dirs['forward'], 'inputs', S)))
        self.assertEqual([x for x in os.listdir(os.path.join(self.dirs['forward'], 'inputs')) if x.startswith('.tmp')], [])

    def test_init_disposal_history_and_coverage(self):
        self.seed_init()
        ini = os.path.join(self.dirs['forward'], 'inputs', '_init')
        with open(os.path.join(ini, 'coverage.json'), encoding='utf-8') as fh:
            cov = json.load(fh)
        self.assertEqual(cov['TWSE'], dict(start='2016-01-04', end='2026-12-30'))
        dh = A.rd_csv(os.path.join(ini, 'disposal_history.csv'))
        self.assertEqual(sorted(r['source'] for r in dh), ['pipeline', 'upstream', 'upstream'])
        inp = self.engine_inputs('2027-01-04')
        self.assertEqual(sum(1 for o in inp.disp if o['recv'] == ENG.NO_TS), 0)  # baseline 列仍有本程式收到時間
        with gzip.open(os.path.join(ini, 'prices_hist.csv.gz'), 'rt', encoding='utf-8') as fh:
            h = list(csv.DictReader(fh))
        self.assertEqual(sorted({r['date'] for r in h}), ['2026-12-30', '2026-12-31', '2027-01-04'])

    def test_load_daily_parquet(self):
        import pyarrow as pa, pyarrow.parquet as pq
        p = os.path.join(self.dirs['daily'], '2027', '2027-01.parquet'); os.makedirs(os.path.dirname(p))
        t = pa.table(dict(date=pa.array([dt.date(2027, 1, 5), dt.date(2027, 1, 6)], pa.date32()), code=['1101', '1101'], name=['x', 'x'],
                          market=['twse', 'twse'], open=[1.0, 2.0], high=[1.0, 2.0], low=[1.0, 2.0], close=[1.5, 2.5],
                          volume=pa.array([1, 1], pa.int32()), amount=[10, 20], change=[0.5, 1.0], limit=['', 'up'],
                          shares=[1, 1], transactions=pa.array([1, 1], pa.int32()), price_basis=['', ''], last_price=[None, None]))
        pq.write_table(t, p)
        got = A.load_daily(self.dirs['daily'], ['2027-01-06'])
        self.assertEqual([(r['code'], r['close'], r['limit']) for r in got['2027-01-06']], [('1101', 2.5, 'up')])

    def test_no_compare_and_official_ref(self):
        """D-089 B-3：上市 X（change＝0、收盤≠前收）、上櫃 change 空白 → no_compare＝1、ref_price 空白；官方參考價檔優先。"""
        self.seed_init()
        self.refrows = [dict(date=S, code='1101', market='twse', ref_price='22', kind='除權息', source='data/universe/exright/2027-01-05.csv',
                             prev_close='21', upstream_blob='b' * 40)]
        self.raw[S] = [r for r in syn_raw(S) if r['code'] != '1101'] + [
            dict(date=S, code='1101', market='twse', open=22.0, close=23.0, amount=1_000_000, change=0.0, limit=''),
            dict(date=S, code='6111', market='tpex', open=10.0, close=10.5, amount=1_000_000, change=None, limit=''),     # 上櫃除權息日 change 空白
            dict(date=S, code='6222', market='tpex', open=10.0, close=10.5, amount=1_000_000, change=0.5, limit='')]      # 新上市：無前收
        self.clk.set(tp(2027, 1, 6, 8, 47))
        _, _, missing = self.arch().daily(S)
        self.assertEqual(missing, [])
        p = self.prices(S)
        self.assertEqual((p['1101']['no_compare'], p['1101']['ref_price']), ('1', ''))
        self.assertEqual((p['6111']['no_compare'], p['6222']['no_compare'], p['0050']['no_compare']), ('1', '1', '0'))
        self.assertEqual(p['0050']['ref_price'], '50.5')
        self.assertEqual(p['6999']['no_compare'], '0')                          # 無成交不判
        ref = A.rd_csv(os.path.join(self.dirs['forward'], 'inputs', S, 'ref_official.csv'))
        self.assertEqual([(r['date'], r['code'], r['market'], r['ref_price']) for r in ref], [(S, '1101', 'twse', '22')])
        inp = self.engine_inputs(S)
        self.assertEqual(inp.ref(S, '1101'), 22.0)
        self.assertIsNone(inp.ref(S, '6111'))
        self.assertEqual(inp.ref(S, '0050'), 50.5)

    def test_ref_unavailable_is_nongap(self):
        self.seed_init()
        self.raw[S] = syn_raw(S)
        self.clk.set(tp(2027, 1, 6, 8, 47))
        dirs = dict(self.dirs, upstream=os.path.join(self.d, 'no_clone'))
        _, _, missing = A.Archiver(dirs, self.clk, self.loader).daily(S)          # 預設 loader：clone 不存在
        self.assertEqual(missing, ['ref_official'])
        self.assertTrue(any(n.startswith('ref_official_unavailable') for n in self.man(S)['notes']))
        self.assertIn(S, self.engine_inputs(S).sealed_days)                    # 只缺參考價檔 → 照常交易

    def test_upstream_under_raw_refused(self):
        self.seed_init()
        self.raw[S] = syn_raw(S)
        self.clk.set(tp(2027, 1, 6, 8, 47))
        dirs = dict(self.dirs, upstream=os.path.join(A.ROOT, 'raw', 'jb7k6295r7-bot_tw-stock-data'))
        with self.assertRaises(A.Refuse):
            A.Archiver(dirs, self.clk, self.loader).daily(S)                    # 不執行任何 git 指令
        self.assertFalse(os.path.exists(os.path.join(self.dirs['forward'], 'inputs', S)))

    def test_delisted_market_window_conflict(self):
        """D-089 C-3：代號＋市場、400 日窗、旗標日之後有價格列者不標示。"""
        self.seed_init()
        self.list_file('delisted_meta', '2027-01-04', tp(2027, 1, 4, 20, 0),
                       b'delist_date,stock_id,name,asof,market\n2026-12-20,1101,a,x,twse\n2026-12-20,6999,b,x,twse\n'
                       b'2002-11-04,2301,c,x,twse\n2026-12-28,4444,d,x,tpex\n', '')
        self.raw[S] = syn_raw(S) + [dict(date=S, code='2301', market='twse', open=5.0, close=5.0, amount=1, change=0.0, limit='')]
        self.clk.set(tp(2027, 1, 6, 8, 47))
        self.arch().daily(S)
        p = self.prices(S)
        self.assertEqual(p['1101']['delisted'], '0')                            # 旗標日後仍有價格列
        self.assertEqual(p['2301']['delisted'], '0')                            # 超過 400 日
        self.assertEqual((p['6999']['market'], p['6999']['delisted']), ('tpex', '0'))   # 市場不符；不另帶 twse 列
        self.assertEqual(p['4444']['delisted'], '1')
        notes = self.man(S)['notes']
        self.assertTrue(any('delisted_conflict' in n and '1101' in n for n in notes))
        self.assertTrue(any('delisted_skip' in n and '6999' in n for n in notes))

    def test_calendar_year_appended(self):
        """D-089 C-2：次年休市日檔出現後，當日封存附 calendar_<年>.txt（只附一次），引擎可讀。"""
        hd = os.path.join(self.d, 'hol')
        src = sorted(glob.glob(os.path.join(A.FX.HOLIDAY_DIR, '*')))[-1]
        os.makedirs(os.path.join(hd, '20260101'))
        for y in (2026, 2027):
            shutil.copy(os.path.join(src, f'twse_holidaySchedule_{y}.json'), os.path.join(hd, '20260101'))
        self.dirs['holidays'] = hd
        self.seed_init()
        self.assertEqual(self.man('_init')['calendar_last'][:4], '2027')
        self.raw[S] = syn_raw(S)
        self.clk.set(tp(2027, 1, 6, 8, 47))
        self.arch().daily(S)
        self.assertNotIn('calendar_2028.txt', {f['path'] for f in self.man(S)['files']})
        os.makedirs(os.path.join(hd, '20270102'))
        with open(os.path.join(hd, '20270102', 'twse_holidaySchedule_2028.json'), 'w', encoding='utf-8') as fh:
            json.dump(dict(data=[['2028-01-03', '虛構休市']]), fh)
        self.raw['2027-01-06'] = syn_raw('2027-01-06'); self.raw['2027-01-07'] = syn_raw('2027-01-07')
        self.clk.set(tp(2027, 1, 7, 8, 47))
        self.arch().daily('2027-01-06')
        self.assertIn('calendar_2028.txt', {f['path'] for f in self.man('2027-01-06')['files']})
        with open(os.path.join(self.dirs['forward'], 'inputs', '2027-01-06', 'calendar_2028.txt'), encoding='utf-8') as fh:
            c = fh.read().split()
        self.assertEqual((c[0], c[-1], '2028-01-03' in c), ('2028-01-04', '2028-12-29', False))
        self.clk.set(tp(2027, 1, 8, 8, 47))
        self.arch().daily('2027-01-07')
        self.assertNotIn('calendar_2028.txt', {f['path'] for f in self.man('2027-01-07')['files']})
        inp = self.engine_inputs('2027-01-07')
        self.assertEqual(inp.cal_year_end, 2028)

    def test_load_ref_official_git(self):
        import subprocess
        up, cl = os.path.join(self.d, 'up'), os.path.join(self.d, 'cl')
        g = lambda *a, cwd=None: subprocess.run(['git', *a], cwd=cwd, check=True, capture_output=True)
        os.makedirs(os.path.join(up, 'data/universe/exright')); os.makedirs(os.path.join(up, 'data/universe/otcparvalue'))
        with open(os.path.join(up, 'data/universe/exright/2027-01-05.csv'), 'w') as fh:
            fh.write('stock_id,date,pre_close,ref_price,value\n1101,2027-01-05,21,20.5,0.5\n123456,2027-01-05,1,1,0\n')
        with open(os.path.join(up, 'data/universe/exright/2027-01-04.csv'), 'w') as fh:
            fh.write('stock_id,date,pre_close,ref_price,value\n1102,2027-01-04,21,20.5,0.5\n')
        with open(os.path.join(up, 'data/universe/otcparvalue/2027-01-05.csv'), 'w') as fh:
            fh.write('stock_id,date,pre_close,ref_price,derived_from\n6111,2027-01-05,10,100,shares_ratio\n6112,2027-01-05,10,100,\n')
        g('init', '-q', '-b', 'main', cwd=up); g('add', '.', cwd=up)
        g('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'x', cwd=up)
        g('config', 'uploadpack.allowFilter', 'true', cwd=up)
        g('clone', '-q', '--no-checkout', 'file://' + up, cl)
        rows, tip, nmiss = A.load_ref_official(cl, '2027-01-05')
        self.assertEqual(nmiss, 0); self.assertEqual(len(tip), 40)
        self.assertEqual([(r['code'], r['market'], r['ref_price'], r['kind']) for r in rows],
                         [('6112', 'tpex', '100', '面額變更'), ('1101', 'twse', '20.5', '除權息')])
        cl2 = os.path.join(self.d, 'cl2')
        g('clone', '-q', '--no-checkout', '--filter=blob:none', 'file://' + up, cl2)
        rows, _, nmiss = A.load_ref_official(cl2, '2027-01-05')                # 內容未補抓：不連網、回報缺檔數
        self.assertEqual((rows, nmiss), ([], 2))

    def test_gzip_deterministic(self):
        self.assertEqual(A.gz('a,b\n1,2\n'), A.gz('a,b\n1,2\n'))


if __name__ == '__main__':
    unittest.main()
