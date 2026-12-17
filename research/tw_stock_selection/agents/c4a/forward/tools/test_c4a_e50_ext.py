#!/usr/bin/env python3
"""c4a_e50_ext.py 合成測試（PREREG v1.7 13.3 之 c4a_e50_ext.py 全部案例；D-107 B1／B4 修正後）。
合成資料：虛構收盤、虛構事件；日 K、除息、減資封存、官方快照、核准檔、pin、DECISIONS、日 K 核可清單皆在系統暫存目錄內之測試 root（E.Ctx(test_root)，
唯一替身入口）。不連網、不寫 raw/、不寫 repo（含正式 E50 目錄）。
錨檔（e50_spliced.csv、trading_days.txt）為 1.1 鎖定之真實檔，只讀（路徑寫死）；測試不印任何錨值。測試 root 內另複製核准必列九檔（含 PREREG、SRC_NAMING_15_1_0.txt）（只算 sha）。
另含一項實檔核對（13.3、D-100 m2）：raw/twse_reduce/twse_reduce_events.csv 表頭逐字與「面額變更」reason 逐字值（只看表頭與 2026-11-20 以前各列之 reason 欄）。
python3 -I -B -W error::ResourceWarning agents/c4a/forward/tools/test_c4a_e50_ext.py
"""
import contextlib, csv, datetime as dt, gzip, hashlib, inspect, io, json, os, shutil, sys, tempfile, unittest
from unittest import mock
from decimal import Decimal, localcontext, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import c4a_e50_ext as E  # noqa: E402
F = E.F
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


def approve_root(T, files=F.REQUIRED_LISTED, dec_extra=(), copy=True, dec_pre=()):
    """測試 root 內：複製必列九檔（含 PREREG、SRC_NAMING_15_1_0.txt）（原樣位元組），寫核准檔、pin、DECISIONS 核定列。"""
    if copy:
        for rel in tuple(F.REQUIRED_LISTED) + (F.PREREG_REL,):
            d = os.path.join(T, rel); os.makedirs(os.path.dirname(d), exist_ok=True)
            shutil.copyfile(os.path.join(E.ROOT, rel), d)
    lines = ''.join('%s  %s\n' % (E.sha256_file(os.path.join(T, r)), r) for r in sorted(files))
    os.makedirs(os.path.join(T, 'agents/c4a/forward/tools'), exist_ok=True); os.makedirs(os.path.join(T, 'governance'), exist_ok=True)
    with open(os.path.join(T, F.APPROVAL_REL), 'w', newline='') as fh:
        fh.write(lines)
    pin = hashlib.sha256(lines.encode()).hexdigest()
    pb = ("APPROVAL_FILE_SHA256 = '%s'\n" % pin).encode()
    with open(os.path.join(T, F.PIN_REL), 'wb') as fh:
        fh.write(pb)
    rows = list(dec_pre) + ['| 2027-01-20 | D-300 | C4-A 核准 CODE_C4A.sha256 | MON | 核准 CODE_C4A.sha256 %s；approval_pin %s | 總監 |'
                            % (pin, hashlib.sha256(pb).hexdigest())]
    with open(os.path.join(T, F.DECISIONS_REL), 'w', encoding='utf-8') as fh:
        fh.write('# DECISIONS（合成）\n\n' + '\n'.join(rows + list(dec_extra)) + '\n')
    return pin, hashlib.sha256(pb).hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='c4a_e50_test_')
        self.ctx = E.Ctx(self.d)
        self.daily = self.ctx.daily
        self.out = self.ctx.out
        self.paths = self.ctx.paths
        approve_root(self.d)
        # 預設：每日小幅變動、無停牌、無事件
        self.close = {d: round(60.0 + 0.05 * i, 2) for i, d in enumerate(DAYS)}
        self.days = list(DAYS)
        self.divs, self.reds = [], []
        self.sign_skip = set()                                                         # 不簽核之月檔（B1 測試）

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
        sign = []
        for ym, rs in sorted(rows.items()):
            yd = os.path.join(self.daily, ym[:4]); os.makedirs(yd, exist_ok=True)
            rs.sort()
            t = pa.table({'date': pa.array([dt.date.fromisoformat(r[0]) for r in rs], pa.date32()),
                          'code': [r[1] for r in rs], 'name': ['x'] * len(rs), 'market': [r[2] for r in rs],
                          'close': pa.array([r[3] for r in rs], pa.float64()), 'price_basis': [r[4] for r in rs]})
            f = os.path.join(yd, ym + '.parquet')
            pq.write_table(t, f)
            if ym not in self.sign_skip:
                sign.append('DAILY-SIGNOFF 2031-01-01T00:00:00Z MON-C4A-T %s %s/%s.parquet\n' % (E.sha256_file(f), ym[:4], ym))
        with open(self.ctx.signoff_daily, 'w', encoding='utf-8', newline='') as fh:
            fh.write(''.join(sign))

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

    def write_all(self):
        self.write_daily(); self.write_twt49u(); self.write_reduce()
        os.makedirs(self.paths['snap_twt49u'], exist_ok=True); os.makedirs(self.paths['snap_twtauu'], exist_ok=True)

    def call(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                E.run(self.ctx, now=NOW); rc = 0
            except E.Stop as e:
                print(f'停止（{e.code}）：{e}'); rc = e.code
        self.msg = buf.getvalue()
        return rc

    def go(self, write=True):
        if write:
            self.write_all()
        ins = lambda: tree_sha(os.path.join(self.d, 'raw')) + tree_sha(self.daily)
        self.before = ins()
        rc = self.call()
        self.assertEqual(self.before, ins())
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

    def assert_stop(self, code, needle=None, write=True):
        rc = self.go(write)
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
        self.assertEqual(s['approval_mode'], 'test'); self.assertEqual(s['approval']['approval_mode'], 'test')   # B1：測試模式輸出標 test
        self.assertTrue(m['version'].startswith('C4A-E50-TEST-'))
        self.assertIn(os.path.join(self.d, F.SIGNOFF_DAILY_REL), [x['path'] for x in s['inputs']])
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
        self.write_all()
        with open(self.paths['reduce'], 'a', encoding='utf-8') as fh:
            fh.write('2026-12-08,9999,10.00,9.00,退還股款\n')
        self.assert_stop(2, 'SHA256SUMS', write=False)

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


class TestApprovalGateB1(Base):
    """D-107 B1：核准閘門（與引擎、抓取程式共用）、上游路徑寫死不可注入、日 K 只認本題複本＋MON 核可清單。"""
    def test_unapproved_refused_before_reading_anything(self):
        os.remove(os.path.join(self.d, F.PIN_REL))
        self.assert_stop(2, 'approval_pin')

    def test_program_changed_refused(self):
        with open(os.path.join(self.d, F.E50_REL), 'a', encoding='utf-8') as fh:
            fh.write('\n# changed\n')
        self.assert_stop(2, 'c4a_e50_ext.py')

    def test_approval_file_must_list_e50(self):
        approve_root(self.d, files=[r for r in F.REQUIRED_LISTED if r != F.E50_REL], copy=False)
        self.assert_stop(2, 'c4a_e50_ext.py')

    def test_decisions_revoked_or_rejected_refused(self):
        for extra in ('| 2027-02-01 | D-301 | 撤銷 CODE_C4A.sha256 核准 | MON | 撤銷 | 總監 |',
                      '| 2027-02-01 | D-301 | x | MON | 核准 CODE_C4A.sha256 %s 不予核准 | 總監 |' % ('0' * 64)):
            with self.subTest(extra=extra[:30]):
                approve_root(self.d, dec_extra=(extra,), copy=False)
                self.assert_stop(2, 'D-301')

    def test_prereg_sha_checked(self):
        with open(os.path.join(self.d, F.PREREG_REL), 'a', encoding='utf-8') as fh:
            fh.write('x')
        self.assert_stop(2, 'PREREG')

    def test_config_strict_shared(self):
        with open(os.path.join(self.d, F.CONFIG_REL), 'w', encoding='utf-8') as fh:
            fh.write('{"treasury_enabled": false, "x": 1}\n')
        approve_root(self.d, copy=False)                                              # 即使重新核准，設定檔口徑同抓取程式（m8）
        self.assert_stop(2, 'config.json')

    def test_daily_month_not_signed_refused(self):
        self.sign_skip = {'2026-12'}
        self.assert_stop(2, '核可清單')

    def test_daily_self_certified_sha256sums_not_accepted(self):
        self.write_all()
        sums = []
        for y in os.listdir(self.daily):
            for fn in sorted(os.listdir(os.path.join(self.daily, y))):
                sums.append('%s  %s\n' % (E.sha256_file(os.path.join(self.daily, y, fn)), fn))
            with open(os.path.join(self.daily, y, 'SHA256SUMS'), 'w', encoding='utf-8') as fh:
                fh.write(''.join(sums))
        with open(self.ctx.signoff_daily, 'w', encoding='utf-8') as fh:
            fh.write('')
        self.assert_stop(2, '核可清單', write=False)

    def test_daily_changed_after_signoff_refused(self):
        self.write_all()
        f = os.path.join(self.daily, '2026', '2026-12.parquet')
        t = pq.read_table(f); pq.write_table(t.slice(0, t.num_rows - 1), f)
        self.assert_stop(2, '2026/2026-12.parquet', write=False)

    def test_missing_signoff_list_refused(self):
        self.write_all(); os.remove(self.ctx.signoff_daily)
        self.assert_stop(2, 'MON 日 K 核可清單', write=False)

    def test_daily_symlink_redirect_refused(self):
        self.write_all()
        alt = os.path.join(self.d, 'elsewhere'); shutil.move(self.daily, alt); os.symlink(alt, self.daily)
        rc = self.call()
        self.assertEqual(rc, 2, self.msg); self.assertIn('實體資料夾', self.msg)

    def test_test_root_must_be_tmp_outside_repo(self):
        for bad in (E.ROOT, os.path.join(E.ROOT, 'agents'), os.path.join(E.C4A, 'forward', 'data'), tempfile.gettempdir()):
            with self.subTest(bad=bad):
                with self.assertRaises(E.Stop):
                    E.Ctx(bad)

    def test_no_path_injection(self):
        self.assertEqual(list(inspect.signature(E.run).parameters), ['ctx', 'now'])
        self.assertEqual(list(inspect.signature(E.main).parameters), ['argv'])
        with self.assertRaises(E.Stop):
            E.run(object())                                                            # 非 Ctx 一律拒絕
        with contextlib.redirect_stderr(io.StringIO()):
            for argv in (['run', '--daily', self.daily], ['run', '--out', self.out], ['--daily', self.daily]):
                with self.assertRaises(SystemExit):
                    E.main(argv)

    def test_production_unapproved_refuses_and_writes_nothing(self):
        self.assertFalse(os.path.exists(os.path.join(E.ROOT, F.PIN_REL)))
        formal = os.path.join(E.ROOT, E.OUT_REL)
        existed = os.path.exists(formal)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = E.main(['run'])
        self.assertEqual(rc, 2, buf.getvalue()); self.assertIn('approval_pin', buf.getvalue())
        self.assertEqual(os.path.exists(formal), existed)

    def test_daily_path_matches_copy_command_b4(self):
        self.assertEqual(E.DAILY_REL, 'agents/c4a/forward/data/daily')
        self.assertEqual(F.DAILY_COPY_OUT_REL + '/daily', E.DAILY_REL)
        self.assertEqual(E.Ctx().daily, os.path.join(os.path.realpath(E.ROOT), 'agents/c4a/forward/data/daily'))

    def test_daily_check_lists_signoff_lines_only(self):
        self.write_all()
        lines = E.daily_check(self.ctx, 'MON-C4A-T', now=NOW)
        self.assertEqual([ln.split()[-1] for ln in lines], ['2026/2026-11.parquet', '2026/2026-12.parquet'])
        self.assertTrue(all(E.DAILY_SIGNOFF_RX.fullmatch(ln) for ln in lines))
        with self.assertRaises(E.Stop):
            E.daily_check(self.ctx, 'someone')


class TestFixP8Gate(Base):
    """FIX_P8：P5（gate 傳 ctx.mode；正式模式無定版列拒跑）、P7／D-116 ①（核定列前綴與撤銷列）、P11（閘門回傳核定列類別）、P12（SRC_NAMING）。"""
    def test_p5_gate_passes_ctx_mode(self):
        seen = []
        orig = F.spec_gate
        def spy(root, mode, listed=None):
            seen.append(mode); return orig(root, mode, listed)
        with mock.patch.object(F, 'spec_gate', spy):
            self.assert_ok()
        self.assertEqual(seen, [F.MODE_TEST])

    def test_p5_production_without_tf_refused(self):
        ap = F.gate_verify(self.d, F.MODE_TEST, F.E50_REL, os.path.join(self.d, F.E50_REL))   # 只借核准檔所列 sha（測試 root）
        self.ctx.mode = F.MODE_PROD                                                           # 模擬正式模式（仍在測試 root、不讀真實上游）
        with mock.patch.object(F, 'gate_verify', lambda *a, **k: ap):
            self.assert_stop(2, '定版列')

    def test_p7_prefix_and_d116_revoke_in_ruling_refused(self):
        approve_root(self.d, copy=False)
        dec = os.path.join(self.d, F.DECISIONS_REL)
        txt = open(dec, encoding='utf-8').read()
        for name, new in (('wrong_prefix', txt.replace('C4-A 核准 CODE_C4A.sha256', 'C4-A MON-C4A-B 核准 CODE_C4A.sha256')),
                          ('ruling_revoke_after', txt + '| 2027-02-01 | D-301 | C4-A 程式 | MON | 撤銷 CODE_C4A.sha256 之核准 | 總監 |\n')):
            with self.subTest(case=name):
                with open(dec, 'w', encoding='utf-8') as fh:
                    fh.write(new)
                self.assert_stop(2, 'D-30')

    def test_p11_gate_reports_decision_row_and_class(self):
        self.assert_ok()
        with open(self.f('e50_ext_sources.json'), encoding='utf-8') as fh:
            s = json.load(fh)
        self.assertEqual((s['approval']['decisions_row'], s['approval']['approval_class']), ('D-300', F.CLS_GENERAL))
        self.assertEqual(s['approval']['src_naming_sha256'], F.SRC_NAMING_SHA256)

    def test_p12_src_naming_changed_refused(self):
        p = os.path.join(self.d, F.SRC_NAMING_REL)
        with open(p, 'a', encoding='utf-8') as fh:
            fh.write(' ')
        approve_root(self.d, copy=False)
        self.assert_stop(2, 'SRC_NAMING')


    def test_n16_benchlib_sha_checked_before_reading(self):
        self.assertEqual(E.BENCHLIB_SHA, '063fab08d449c3b2c93905f7997e8a32e6512e9248cb2074f0e1cb42b2ed71e9')
        self.assertEqual(E.check_benchlib(benchlib), E.BENCHLIB_SHA)                         # 正向對照（已載入之模組即鎖定檔）
        with mock.patch.object(E, 'BENCHLIB_SHA', '0' * 64):
            self.assert_stop(2, 'benchlib')
        fake = type('M', (), {'__file__': os.path.join(self.d, 'benchlib.py')})
        with open(fake.__file__, 'w') as fh:
            fh.write('# fake\n')
        with self.assertRaises(E.Stop):
            E.check_benchlib(fake)

    def test_n16_benchlib_module_checked_after_import_and_files_removed(self):
        orig = E.check_benchlib
        def second_fails(module=None):
            if module is not None:
                raise E.Stop(2, 'benchlib 模組不符（模擬）')
            return orig()
        with mock.patch.object(E, 'check_benchlib', second_fails):
            self.assert_stop(2, 'benchlib')                                               # 載入後核對失敗 → 已寫檔全部刪除

    def test_n17_docstring_no_pending(self):
        self.assertNotIn('待裁決', inspect.getsource(E))
        self.assertIn('D-104 ①', E.tick.__doc__)

    def test_n18_pycache_refused(self):
        os.makedirs(os.path.join(self.d, F.TOOLS_REL, '__pycache__'))
        self.assert_stop(2, '__pycache__')

    def test_m4h_benchlib_checked_before_reading_upstream(self):
        """m4 (h)：讀上游（read_anchor、read_daily）前即核 benchlib sha；不符 → 結束碼 2，上游未讀、未寫檔。"""
        calls = []
        with mock.patch.object(E, 'BENCHLIB_SHA', '0' * 64), \
                mock.patch.object(E, 'read_anchor', lambda *a, **k: calls.append('anchor')), \
                mock.patch.object(E, 'read_daily', lambda *a, **k: calls.append('daily')):
            self.assert_stop(2, 'benchlib')
        self.assertEqual(calls, [])

    def test_m3_benchmark_pycache_refused(self):
        td = os.path.join(self.d, 'bm'); os.makedirs(td)
        shutil.copyfile(E.BENCHLIB_PATH, os.path.join(td, 'benchlib.py'))
        with mock.patch.object(E, 'BENCHLIB_PATH', os.path.join(td, 'benchlib.py')):
            self.assertEqual(E.check_benchlib(), E.BENCHLIB_SHA)                                # 正向對照
            os.symlink(os.path.join(td, 'nowhere'), os.path.join(td, '__pycache__'))             # 懸空連結亦拒
            with self.assertRaisesRegex(E.Stop, '__pycache__'):
                E.check_benchlib()
        os.makedirs(os.path.join(self.d, 'benchmark', '__pycache__'))                          # 測試 root 之 benchmark/__pycache__ → 閘門拒跑
        self.assert_stop(2, '__pycache__')

    def test_m3_pycache_prefix_set_before_local_imports(self):
        import ast
        self.assertEqual(E.PYCACHE_PREFIX, F.PYCACHE_PREFIX); self.assertEqual(sys.pycache_prefix, F.PYCACHE_PREFIX)
        tree = ast.parse(open(E.__file__, encoding='utf-8').read())
        idx = [i for i, n in enumerate(tree.body) if isinstance(n, ast.Assign)
               and any(isinstance(t, ast.Attribute) and t.attr == 'pycache_prefix' for t in n.targets)]
        local = [i for i, n in enumerate(tree.body) if isinstance(n, (ast.Import, ast.ImportFrom))
                 and any(a.name.split('.')[0] in ('c4a_fetch', 'benchlib') for a in n.names)]
        self.assertEqual(len(idx), 1); self.assertTrue(local); self.assertTrue(all(i > idx[0] for i in local))



class TestRealReduceHeader(unittest.TestCase):
    def test_real_twse_reduce_columns_and_parvalue_reason(self):
        """只解析表頭與 2026-11-20 以前各列之 reason 欄（之後之列先以行首日期略過，不拆欄）。"""
        with open(E.PATHS['reduce'], encoding='utf-8-sig', newline='') as fh:
            hdr = next(csv.reader([fh.readline()]))
            self.assertEqual(hdr, ['date', 'code', 'prev_close', 'ref_price', 'reason'])
            reasons = set()
            for ln in fh:
                if ln[:10] > E.ANCHOR_DATE:
                    continue
                reasons.add(next(csv.reader([ln]))[4])
        self.assertIn('面額變更', reasons)


if __name__ == '__main__':
    unittest.main()
