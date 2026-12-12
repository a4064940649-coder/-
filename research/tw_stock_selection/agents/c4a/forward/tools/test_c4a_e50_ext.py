#!/usr/bin/env python3
"""c4a_e50_ext.py 合成測試（PREREG v1.7 13.3 之 c4a_e50_ext.py 全部案例）。
合成資料：虛構收盤、虛構事件；日 K、除息、減資封存與官方快照皆為暫存目錄內之合成檔。不連網、不寫 raw/、不寫正式 E50 目錄。
錨檔（e50_spliced.csv、trading_days.txt）為 1.1 鎖定之真實檔，只讀（程式路徑寫死、無測試旁路）；測試不印任何錨值。
另含一項實檔核對（13.3、D-100 m2）：raw/twse_reduce/twse_reduce_events.csv 表頭逐字與「面額變更」reason 逐字值（只讀表頭與 reason 欄）。
python3 -I -B -W error::ResourceWarning agents/c4a/forward/tools/test_c4a_e50_ext.py
"""
import contextlib, csv, datetime as dt, gzip, hashlib, io, json, os, shutil, sys, tempfile, unittest
from decimal import Decimal, localcontext, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import c4a_e50_ext as E  # noqa: E402
sys.path.insert(0, os.path.join(E.ROOT, 'benchmark'))
import benchlib  # noqa: E402

import pyarrow as pa  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402

NOW = dt.datetime(2031, 1, 2, 3, 4, 5, tzinfo=dt.timezone.utc)
TS = '20310102T030405Z'


def real_overlap_days():
    with open(E.TD_FILE, encoding='utf-8') as fh:
        return [ln.strip() for ln in fh if ln.strip() >= E.ANCHOR_DATE]


def anchor_adj():
    with open(E.E50_SPLICED, encoding='utf-8') as fh:
        return Decimal(fh.read().strip().splitlines()[-1].split(',')[1])


OV = real_overlap_days()                                       # 2026-11-20～trading_days.txt 末日（只取日期）
NEW = ['2026-12-04', '2026-12-07', '2026-12-08', '2026-12-09', '2026-12-10', '2026-12-11',
       '2026-12-14', '2026-12-15', '2026-12-16', '2026-12-17', '2026-12-18', '2026-12-21']
DAYS = OV + NEW


def expect(prev, num, den):
    with localcontext() as c:
        c.prec = 28
        return (prev * num / den).quantize(Decimal('1E-10'), rounding=ROUND_HALF_UP)


def tree_sha(root):
    h = hashlib.sha256()
    for dp, dn, fn in sorted(os.walk(root)):
        dn.sort()
        for f in sorted(fn):
            p = os.path.join(dp, f)
            with open(p, 'rb') as fh:
                h.update(p.encode() + fh.read())
    return h.hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='c4a_e50_test_')
        self.daily = os.path.join(self.d, 'tsd_copy', 'daily')
        self.out = os.path.join(self.d, 'out')
        self.paths = dict(twt49u=os.path.join(self.d, 'twt49u', 'twse-exright'), twt49u_sums=os.path.join(self.d, 'twt49u', 'SHA256SUMS'),
                          reduce=os.path.join(self.d, 'twse_reduce', 'twse_reduce_events.csv'),
                          reduce_sums=os.path.join(self.d, 'twse_reduce', 'SHA256SUMS'),
                          reduce_build=os.path.join(self.d, 'twse_reduce', 'build_info.json'),
                          snap_twt49u=os.path.join(self.d, 'snap', 'twt49u'), snap_twtauu=os.path.join(self.d, 'snap', 'twtauu'))
        # 預設：每日小幅變動、無停牌、無事件
        self.close = {d: round(60.0 + 0.05 * i, 2) for i, d in enumerate(DAYS)}
        self.days = list(DAYS)
        self.divs, self.reds = [], []

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    # ---- 合成上游
    def write_daily(self):
        rows = {}
        for d in self.days:
            ym = d[:7]
            rows.setdefault(ym, []).append((d, '2330', 'twse', 100.0, ''))
            rows[ym].append((d, '6488', 'tpex', 50.0, ''))
            c = self.close.get(d, 'missing')
            if c == 'missing':
                continue
            if c is None:
                rows[ym].append((d, '0050', 'twse', None, '無成交'))
            elif isinstance(c, tuple):
                rows[ym].append((d, '0050') + c)
            else:
                rows[ym].append((d, '0050', 'twse', c, ''))
        rows.setdefault('2026-11', []).append(('2026-11-19', '0050', 'twse', 1.0, ''))   # 錨日前資料（應忽略）
        sums = {}
        for ym, rs in sorted(rows.items()):
            yd = os.path.join(self.daily, ym[:4]); os.makedirs(yd, exist_ok=True)
            rs.sort()
            t = pa.table({'date': pa.array([dt.date.fromisoformat(r[0]) for r in rs], pa.date32()),
                          'code': [r[1] for r in rs], 'name': ['x'] * len(rs), 'market': [r[2] for r in rs],
                          'close': pa.array([r[3] for r in rs], pa.float64()), 'price_basis': [r[4] for r in rs]})
            f = os.path.join(yd, ym + '.parquet')
            pq.write_table(t, f)
            sums.setdefault(yd, []).append(f'{E.sha256_file(f)}  {ym}.parquet\n')
        for yd, ls in sums.items():
            with open(os.path.join(yd, 'SHA256SUMS'), 'w', encoding='utf-8') as fh:
                fh.write(''.join(ls))

    def write_twt49u(self):
        base = self.paths['twt49u']
        lines = []
        for ym in E.months_between(E.ANCHOR_DATE, self.days[-1]):
            f = os.path.join(base, ym[:4], ym + '.csv.gz'); os.makedirs(os.path.dirname(f), exist_ok=True)
            body = 'date,code,prev_close,ref_price,value,type\n' + f'{ym}-01,1101,10,9,1,息\n' + \
                ''.join(','.join(r) + '\n' for r in self.divs if r[0][:7] == ym)
            with gzip.GzipFile(f, 'wb', mtime=0) as fh:
                fh.write(body.encode('utf-8'))
            lines.append(f'{E.sha256_file(f)}  twse-exright/{ym[:4]}/{ym}.csv.gz\n')
        with open(self.paths['twt49u_sums'], 'w', encoding='utf-8') as fh:
            fh.write(''.join(lines))

    def write_reduce(self):
        f = self.paths['reduce']; os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, 'w', encoding='utf-8', newline='') as fh:
            fh.write('date,code,prev_close,ref_price,reason\n2020-08-17,8070,190.00,19.00,面額變更\n' +
                     ''.join(','.join(r) + '\n' for r in self.reds))
        with open(self.paths['reduce_sums'], 'w', encoding='utf-8') as fh:
            fh.write(f'{E.sha256_file(f)}  twse_reduce_events.csv\n')
        with open(self.paths['reduce_build'], 'w', encoding='utf-8') as fh:
            json.dump({'heads': {'tsd': 'synthetic'}}, fh)

    def go(self, out=None, daily=None):
        self.write_daily(); self.write_twt49u(); self.write_reduce()
        os.makedirs(self.paths['snap_twt49u'], exist_ok=True); os.makedirs(self.paths['snap_twtauu'], exist_ok=True)
        self.before = tree_sha(os.path.join(self.d, 'twt49u')) + tree_sha(os.path.join(self.d, 'twse_reduce')) + tree_sha(self.daily)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = E.main(['--daily', daily or self.daily, '--out', out or self.out], _paths=self.paths, _now=NOW)
        self.msg = buf.getvalue()
        self.assertEqual(self.before, tree_sha(os.path.join(self.d, 'twt49u')) + tree_sha(os.path.join(self.d, 'twse_reduce')) + tree_sha(self.daily))
        return rc

    def f(self, suffix):
        return os.path.join(self.out, f'{TS}_{suffix}')

    def e50(self):
        with open(self.f('e50_ext.csv'), encoding='utf-8') as fh:
            return [ln.rstrip('\n').split(',') for ln in fh][1:]

    def adj(self):
        return {d: Decimal(v) for d, v in self.e50()}

    def assert_ok(self):
        rc = self.go()
        self.assertEqual(rc, 0, self.msg)
        X = benchlib.load_extension(self.f('MANIFEST_D_C4A.json'))                   # 實際載入
        return X

    def assert_stop(self, code, needle=None):
        rc = self.go()
        self.assertEqual(rc, code, self.msg)
        self.assertFalse(os.path.exists(self.out) and os.listdir(self.out), '失敗時不得留下任何檔')
        if needle:
            self.assertIn(needle, self.msg)


class TestPlain(Base):
    def test_load_extension_anchor_cumulative_manifest(self):
        X = self.assert_ok()
        with open(E.E50_SPLICED, encoding='utf-8') as fh:
            src = fh.read().splitlines()
        with open(self.f('e50_ext.csv'), encoding='utf-8') as fh:
            got = fh.read().splitlines()
        self.assertEqual(got[0], 'date,adj')
        self.assertEqual(got[1], src[-1])                                              # 錨列逐字
        self.assertEqual([r[0] for r in self.e50()], DAYS)                             # 累積全檔：錨日起每個成交日
        with open(self.f('trading_days_ext.txt'), encoding='utf-8') as fh:
            td = fh.read().splitlines()
        self.assertEqual(td, DAYS)
        self.assertEqual(td[:len(OV)], OV)                                             # 重疊段逐行抄 trading_days.txt
        with open(self.f('MANIFEST_D_C4A.json'), encoding='utf-8') as fh:
            m = json.load(fh)
        self.assertEqual(list(m), ['version', 'e50', 'trading_days', 'halt_days'])   # 不得加欄
        self.assertEqual(set(m['e50']), {'path', 'sha256'}); self.assertEqual(set(m['trading_days']), {'path', 'sha256'})
        self.assertEqual(m['halt_days'], [])
        self.assertEqual([str(d.date()) for d, _ in X['e50_rows']], DAYS[1:])
        self.assertEqual(X['info']['e50']['overlap_days'], 1)
        self.assertEqual(sorted(os.listdir(self.out)),
                         sorted(f'{TS}_{s}' for s in ('e50_ext.csv', 'trading_days_ext.txt', 'MANIFEST_D_C4A.json', 'e50_ext_sources.json')))
        with open(self.f('e50_ext_sources.json'), encoding='utf-8') as fh:
            s = json.load(fh)
        self.assertTrue(all(len(x['sha256']) == 64 for x in s['inputs']))
        self.assertFalse(s['daily_is_shared_raw'])
        # 一般日遞推（逐位元獨立重算）
        a, prev = anchor_adj(), E.ANCHOR_DATE
        for d, v in self.e50()[1:]:
            a = expect(a, Decimal(repr(self.close[d])), Decimal(repr(self.close[prev])))
            self.assertEqual(v, format(a, 'f')); self.assertRegex(v, r'^\d+\.\d{10}$')
            prev = d

    def test_no_overwrite_and_inputs_readonly(self):
        self.assertEqual(self.go(), 0, self.msg)
        sha = tree_sha(self.out)
        self.assertEqual(self.go(), 2)                                                 # 同時戳再跑 → 拒絕覆寫
        self.assertEqual(tree_sha(self.out), sha)


class TestDividend(Base):
    def test_dividend_day_recursion(self):
        self.divs = [('2026-12-08', '0050', '61.00', '60.25', '0.75', '息')]
        self.close['2026-12-08'] = 60.40
        self.assert_ok()
        a = self.adj()
        exp = expect(a['2026-12-07'], Decimal('60.4') + Decimal('0.75'), Decimal(repr(self.close['2026-12-07'])))
        self.assertEqual(a['2026-12-08'], exp)
        with open(self.f('e50_ext_sources.json'), encoding='utf-8') as fh:
            ev = json.load(fh)['events']
        self.assertEqual(ev['dividends'][0]['effective'], '2026-12-08')

    def test_halt_skip_halt_days_and_dividend_merged(self):
        self.close['2026-12-09'] = None                                                # 無成交
        self.close['2026-12-10'] = 'missing'                                           # 0050 無列
        self.divs = [('2026-12-09', '0050', '61.00', '60.50', '0.50', '息'), ('2026-12-10', '0050', '61.00', '60.70', '0.30', '息')]
        X = self.assert_ok()
        self.assertEqual([str(h.date()) for h in X['halt_days']], ['2026-12-09', '2026-12-10'])
        a = self.adj()
        self.assertNotIn('2026-12-09', a); self.assertNotIn('2026-12-10', a)
        exp = expect(a['2026-12-08'], Decimal(repr(self.close['2026-12-11'])) + Decimal('0.80'), Decimal(repr(self.close['2026-12-08'])))
        self.assertEqual(a['2026-12-11'], exp)                                         # t′ 跳過停牌、息值併入其後第一個成交日（多筆相加）

    def test_stock_dividend_type_incomplete(self):
        self.divs = [('2026-12-08', '0050', '61.00', '60.25', '0.75', '權息')]
        self.assert_stop(3, '非現金息')

    def test_trailing_halt_truncates_version(self):
        self.close['2026-12-18'] = None; self.close['2026-12-21'] = None
        X = self.assert_ok()
        self.assertEqual(str(X['e50_rows'][-1][0].date()), '2026-12-17')
        self.assertEqual(X['halt_days'], [])
        with open(self.f('trading_days_ext.txt'), encoding='utf-8') as fh:
            self.assertEqual(fh.read().splitlines()[-1], '2026-12-17')


class TestEquityChange(Base):
    def test_parvalue_split_derived_no_fake_return(self):
        # 1 拆 4：prev_close 240、ref 60 → n＝4、k＝0.25；分母＝R＋k×C＝60
        for d in DAYS:
            self.close[d] = 240.0 if d < '2026-12-08' else 60.0
        self.reds = [('2026-12-08', '0050', '240.00', '60.00', '面額變更')]
        self.assert_ok()
        a = self.adj()
        self.assertEqual(a['2026-12-08'], a['2026-12-07'])                             # 收盤 60 ÷ 參考價 60 → 無假報酬
        with open(self.f('e50_ext_sources.json'), encoding='utf-8') as fh:
            s = json.load(fh)
        self.assertEqual(s['events']['reduces'][0]['n'], '4'); self.assertEqual(Decimal(s['events']['reduces'][0]['k']), Decimal('0.25'))
        self.assertEqual([x['date'] for x in s['limit_check']['exceeded_with_announcement']], ['2026-12-08'])

    def test_reverse_split_and_nontraded_effective_day(self):
        # 4 併 1：prev 10、ref 40 → n＝1/4、k＝4；生效日 12-09 停牌 → 其後第一個成交日 12-10
        for d in DAYS:
            self.close[d] = 10.0 if d < '2026-12-10' else 40.4
        self.close['2026-12-09'] = None
        self.reds = [('2026-12-09', '0050', '10.00', '40.00', '面額變更')]
        self.assert_ok()
        a = self.adj()
        self.assertEqual(a['2026-12-10'], expect(a['2026-12-08'], Decimal('40.4'), Decimal('40.00')))
        with open(self.f('e50_ext_sources.json'), encoding='utf-8') as fh:
            r = json.load(fh)['events']['reduces'][0]
        self.assertEqual((r['n'], r['k'], r['effective']), ('1/4', '4', '2026-12-10'))

    def test_k_check_fail_incomplete(self):
        for d in DAYS:
            self.close[d] = 100.0 if d < '2026-12-08' else 25.0
        self.reds = [('2026-12-08', '0050', '100.00', '25.02', '面額變更')]       # 25.02×4−100＝0.08 ＞ 0.05
        self.assert_stop(3, '升降單位')

    def test_k_check_within_one_tick_ok(self):
        for d in DAYS:
            self.close[d] = 100.0 if d < '2026-12-08' else 25.0
        self.reds = [('2026-12-08', '0050', '100.00', '25.01', '面額變更')]       # 差 0.04 ≤ 0.05
        self.assert_ok()

    def test_split_reason_not_parvalue_incomplete(self):
        for d in DAYS:
            self.close[d] = 100.0 if d < '2026-12-08' else 25.0
        self.reds = [('2026-12-08', '0050', '100.00', '25.00', '分割')]
        self.assert_stop(3, '非「面額變更」')

    def test_split_same_day_dividend_incomplete(self):
        for d in DAYS:
            self.close[d] = 100.0 if d < '2026-12-08' else 25.0
        self.reds = [('2026-12-08', '0050', '100.00', '25.00', '面額變更')]
        self.divs = [('2026-12-08', '0050', '100.00', '99.00', '1.00', '息')]
        self.assert_stop(3, '同日有息值')

    def test_dividend_during_halt_merged_into_effective_day_incomplete(self):
        for d in DAYS:
            self.close[d] = 100.0 if d < '2026-12-08' else 25.0
        self.close['2026-12-08'] = None; self.close['2026-12-09'] = None              # 停止買賣
        self.divs = [('2026-12-08', '0050', '100.00', '99.00', '1.00', '息')]       # 停牌期間除息 → 併入生效日 12-10
        self.reds = [('2026-12-10', '0050', '100.00', '25.00', '面額變更')]
        self.assert_stop(3, '同日有息值')

    def test_cash_capital_reduction_incomplete(self):
        for d in DAYS:
            self.close[d] = 60.0 if d < '2026-12-08' else 54.0
        self.reds = [('2026-12-08', '0050', '60.00', '54.00', '退還股款')]
        self.assert_stop(3, '退還股款')

    def test_etf_split_not_in_archives_unusable(self):
        # ETF 受益權單位分割不在 twse_reduce／twt49u（D-100）：1 拆 4 只能由漲跌幅檢查偵出 → 該版不可用（D-102 m1）
        for d in DAYS:
            self.close[d] = 200.0 if d < '2026-12-08' else 50.0
        self.assert_stop(5, '2026-12-08(m=1)')


class TestLimitCheck(Base):
    def test_unannounced_limit_breach_unusable(self):
        self.close['2026-12-08'] = round(self.close['2026-12-07'] * 1.15, 2)
        self.assert_stop(5, '該版不可用')

    def test_legal_cumulative_move_after_halt_ok(self):
        # 停牌 2 日後首日：m＝3，上漲門檻 1.1^3−1＝33.1%；+25% 合法
        self.close['2026-12-08'] = None; self.close['2026-12-09'] = None
        self.close['2026-12-10'] = round(self.close['2026-12-07'] * 1.25, 2)
        for d in NEW[5:]:
            self.close[d] = self.close['2026-12-10']
        self.assert_ok()

    def test_cumulative_move_after_halt_too_big_unusable(self):
        self.close['2026-12-08'] = None; self.close['2026-12-09'] = None
        self.close['2026-12-10'] = round(self.close['2026-12-07'] * 0.70, 2)          # −30% ＞ 1−0.9^3＝27.1%
        for d in NEW[5:]:
            self.close[d] = self.close['2026-12-10']
        self.assert_stop(5, '2026-12-10(m=3)')

    def test_threshold_exact_boundary_ok(self):
        for d in DAYS:                                                                  # 12-08 恰 +10%：不大於門檻 → 可用
            self.close[d] = 50.0 if d < '2026-12-08' else 55.0
        self.assert_ok()


class TestRefusals(Base):
    def test_overlap_trading_days_mismatch_refused(self):
        self.days = [d for d in DAYS if d != OV[3]]                                    # 上游缺一個重疊交易日
        self.close.pop(OV[3])
        self.assert_stop(3, '不一致')

    def test_tampered_overlap_rejected_by_load_extension(self):
        self.assertEqual(self.go(), 0, self.msg)
        alt = os.path.join(self.d, 'alt'); os.makedirs(alt)
        with open(self.f('e50_ext.csv'), encoding='utf-8') as fh:
            ln = fh.read().splitlines()
        last = ln[1][-1]
        ln[1] = ln[1][:-1] + ('1' if last != '1' else '2')                             # 錨列（重疊日）改一位
        e = os.path.join(alt, 'e.csv')
        with open(e, 'w', encoding='utf-8') as fh:
            fh.write('\n'.join(ln) + '\n')
        with open(self.f('trading_days_ext.txt'), encoding='utf-8') as fh:
            td = fh.read().splitlines()
        t = os.path.join(alt, 't.txt')
        with open(t, 'w', encoding='utf-8') as fh:
            fh.write('\n'.join(td[:2] + td[3:]) + '\n')                                # 重疊段少一日
        for case in (dict(e50=dict(path=e, sha256=E.sha256_file(e))), dict(trading_days=dict(path=t, sha256=E.sha256_file(t)))):
            m = os.path.join(alt, 'm.json')
            with open(m, 'w', encoding='utf-8') as fh:
                json.dump(dict(version='x', **case), fh)
            with self.assertRaises(benchlib.BenchInputError):
                benchlib.load_extension(m)

    def test_halt_not_listed_rejected_by_load_extension(self):
        self.close['2026-12-09'] = None
        self.assert_ok()
        with open(self.f('MANIFEST_D_C4A.json'), encoding='utf-8') as fh:
            m = json.load(fh)
        self.assertEqual(m['halt_days'], ['2026-12-09'])
        m['halt_days'] = []
        p = os.path.join(self.d, 'm2.json')
        with open(p, 'w', encoding='utf-8') as fh:
            json.dump(m, fh)
        with self.assertRaises(benchlib.BenchInputError):
            benchlib.load_extension(p)                                                 # 漏列 halt_days 即載入失敗

    def test_unknown_price_basis_incomplete(self):
        self.close['2026-12-08'] = ('twse', 60.5, '均價/額推算')
        self.assert_stop(3, 'price_basis')

    def test_sha256sums_mismatch_refused(self):
        self.write_daily(); self.write_twt49u(); self.write_reduce()
        with open(self.paths['reduce'], 'a', encoding='utf-8') as fh:
            fh.write('2026-12-08,9999,10.00,9.00,退還股款\n')
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            os.makedirs(self.paths['snap_twt49u'], exist_ok=True); os.makedirs(self.paths['snap_twtauu'], exist_ok=True)
            rc = E.main(['--daily', self.daily, '--out', self.out], _paths=self.paths, _now=NOW)
        self.assertEqual(rc, 2, buf.getvalue()); self.assertFalse(os.path.exists(self.out))

    def test_refuse_output_under_raw(self):
        tgt = os.path.join(E.ROOT, 'raw', 'x_c4a_test_never')
        self.assertEqual(self.go(out=tgt), 2)
        self.assertFalse(os.path.exists(tgt))

    def test_refuse_shared_daily_into_formal_area(self):
        tgt = os.path.join(E.C4A, 'forward', 'data', 'E50_test_never')
        self.assertEqual(self.go(out=tgt, daily=os.path.join(E.ROOT, 'raw', 'tsd_extra', 'daily')), 2)
        self.assertIn('D-103', self.msg)
        self.assertFalse(os.path.exists(tgt))

    def test_snapshot_mismatch_recorded_not_gated(self):
        self.divs = [('2026-12-08', '0050', '61.00', '60.25', '0.75', '息')]
        self.close['2026-12-08'] = 60.4
        os.makedirs(self.paths['snap_twt49u'], exist_ok=True)
        with open(os.path.join(self.paths['snap_twt49u'], '2026-12-01_2026-12-11.csv'), 'w', encoding='utf-8') as fh:
            fh.write('date,code,prev_close,ref_price,value,type\n2026-12-08,0050,61.00,60.20,0.80,息\n')
        self.assert_ok()
        with open(self.f('e50_ext_sources.json'), encoding='utf-8') as fh:
            s = json.load(fh)
        self.assertEqual(len(s['snapshot_check']), 1)


class TestRealReduceHeader(unittest.TestCase):
    def test_real_twse_reduce_columns_and_parvalue_reason(self):
        with open(E.PATHS['reduce'], encoding='utf-8-sig', newline='') as fh:
            r = csv.reader(fh)
            self.assertEqual(next(r), ['date', 'code', 'prev_close', 'ref_price', 'reason'])
            reasons = {row[4] for row in r}
        self.assertIn('面額變更', reasons)


if __name__ == '__main__':
    unittest.main()
