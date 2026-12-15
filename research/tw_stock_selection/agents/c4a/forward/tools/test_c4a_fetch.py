#!/usr/bin/env python3
"""c4a_fetch.py 合成測試（PREREG v1.7 13.3 抓取程式各項；1.4、1.2(c)、12.1；D-104 ③、D-105 ⑨、D-106、D-107 B2～B5、m4、m5、m7、m8、n2、n6、n9）。
全部用合成資料：合成鎖定檔、合成 DECISIONS／核准檔／pin／MON 簽核清單、合成休市日檔、假傳輸（不連網）；另有一項以本機假伺服器（127.0.0.1）測真實傳輸函式。
所有寫入都在系統暫存目錄內的測試 root；不寫 repo、不寫 raw/。測試期間 socket 只准連 loopback，其他連線一律 AssertionError。
唯讀的真實檔：核准必列七檔與 PREREG（複製到測試 root 算 sha）；1.2 鎖定之 F1～F3 匯率檔與 par_yield_2007～2026（只讀表頭與日期欄，m7／B3：
不拆值欄、不建立任何匯率或殖利率數值；F1～F3 只讀至 2026-11-20）；governance/DECISIONS.md（B2：只判定 OWNER-APPROVAL 是否成立）；
raw/tsd_extra/update_daily.py（只算 sha，不執行）。
python3 -I -B agents/c4a/forward/tools/test_c4a_fetch.py
"""
import contextlib, datetime as dt, gzip, hashlib, http.server, io, json, os, shutil, socket, subprocess, sys, tempfile, threading, unittest
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import c4a_fetch as F  # noqa: E402

# ---------------------------------------------------------------- 不連網防線
_LOOP = ('127.0.0.1', '::1', 'localhost')
_orig_connect = socket.socket.connect
_orig_cc = socket.create_connection


def _guard_connect(self, addr, *a, **k):
    if isinstance(addr, tuple) and addr[0] not in _LOOP:
        raise AssertionError('測試不得連網：%r' % (addr,))
    return _orig_connect(self, addr, *a, **k)


def _guard_cc(addr, *a, **k):
    if addr[0] not in _LOOP:
        raise AssertionError('測試不得連網：%r' % (addr,))
    return _orig_cc(addr, *a, **k)


socket.socket.connect = _guard_connect
socket.create_connection = _guard_cc

TPE = F.TPE


def wbytes(p, b):
    with open(p, 'wb') as f:
        f.write(b)


def rbytes(p):
    with open(p, 'rb') as f:
        return f.read()


def ts(y, m, d, h=18, mi=30, s=0):
    return dt.datetime(y, m, d, h, mi, s, tzinfo=TPE).timestamp()


class Clock:
    def __init__(self, t):
        self.t = float(t); self.slept = []

    def __call__(self):
        return self.t

    def sleep(self, d):
        assert d >= 0
        self.slept.append(d); self.t += d


def wdays(a, b):
    x, out = dt.date.fromisoformat(a), []
    e = dt.date.fromisoformat(b)
    while x <= e:
        if x.weekday() < 5:
            out.append(x.isoformat())
        x += dt.timedelta(days=1)
    return out


def fxv(d):
    return '30.%03d' % (dt.date.fromisoformat(d).toordinal() % 997)


def cmtv(d):
    return '4.%02d' % (dt.date.fromisoformat(d).toordinal() % 97)


F1_HDR = '日期,NTD/USD'
F2_HDR = ['日', '美元即期匯率-銀行與顧客間交易匯率-買進(%)', '美元即期匯率-銀行間收盤匯率(%)', '美元即期匯率-日平均(%)']
F3_HDR = ['期間', '新台幣NTD/USD', '日圓JPY/USD']
F4_HDR = ['Date', '1 Mo', '2 Mo', '3 Mo', '6 Mo']


def q(xs):
    return ','.join('"%s"' % x for x in xs)


def body_for(code, rows, header=None, keep_order=False):
    """rows＝[(ISO 日期, 值或 None)] → 原樣位元組（模仿各來源格式：F1 BOM＋CRLF；F2／F3 全引號；F4 MM/DD/YYYY 且新到舊，keep_order 時照給定順序）。"""
    if code == 'F1':
        lines = [header or F1_HDR] + ['%s,%s' % (d.replace('-', ''), v or '') for d, v in rows]
        return b'\xef\xbb\xbf' + ('\r\n'.join(lines) + '\r\n').encode('utf-8')
    if code == 'F2':
        lines = [q(header or F2_HDR)] + [q([d.replace('-', ''), '1.0', v if v is not None else '-', '-']) for d, v in rows]
        return b'\xef\xbb\xbf' + ('\r\n'.join(lines) + '\r\n\r\n').encode('utf-8')
    if code == 'F3':
        lines = [q(header or F3_HDR)] + [q([d.replace('-', ''), v or '', '150.0']) for d, v in rows]
        return b'\xef\xbb\xbf' + ('\r\n'.join(lines) + '\r\n').encode('utf-8')
    rows = sorted(rows, key=lambda r: r[0], reverse=True) if not keep_order else rows   # B3：財政部實檔為新到舊
    lines = [','.join(header or F4_HDR)] + ['%s/%s/%s,1.0,1.1,%s,1.2' % (d[5:7], d[8:10], d[:4], v or '') for d, v in rows]
    return ('\n'.join(lines) + '\n').encode('utf-8')


LOCK_F1 = [(d, fxv(d)) for d in wdays('2026-11-02', '2026-12-04')]
LOCK_F2 = [(d, fxv(d)) for d in wdays('2026-10-01', '2026-10-30')]
LOCK_F3 = [(d, fxv(d)) for d in wdays('2026-11-02', '2026-11-30')]


def lock_f4(y):
    if y < 2026:
        return [('%d-01-05' % y, cmtv('%d-01-05' % y))]
    return [(d, cmtv(d)) for d in wdays('2026-11-02', '2026-12-03')]


PO_OK = '| OWNER-APPROVAL | 2027-01-10 | C4-A | 產品擁有者核准美國財政部殖利率為本題可用來源 | 產品擁有者 |'


def tf_line(spec='U1', date='2027-01-28'):
    return '| %s | D-310 | C4-A 定版 | MON-C4A-F0 | C4-A 定版：PREREG sha256 %s；採 %s；config.json 依 4.0 | 總監 |' % (date, F.PREREG_SHA256, spec)


class Fx:
    """測試 root（系統暫存目錄內）：合成鎖定檔、休市日檔、必列七檔與 PREREG 複本、config、核准檔、pin、DECISIONS（po＝True 時另含 OWNER-APPROVAL 列與定版列）。"""
    def __init__(self, spec='U0', po=False, hol_years=(2026, 2027, 2028), holidays=(), approve=True):
        self.T = tempfile.mkdtemp(prefix='c4a_fetch_test_')
        self.spec = spec
        P = lambda rel: os.path.join(self.T, rel)
        self.P = P
        self.lsha = {}
        for code, rows in (('F1', LOCK_F1), ('F2', LOCK_F2), ('F3', LOCK_F3)):
            p = P(F.UNITS[code]['locked']); os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'wb') as f:
                f.write(gzip.compress(body_for(code, rows), mtime=0))
            self.lsha[code] = F.sha256_file(p)
        h = hashlib.sha256()
        os.makedirs(P(F.F4_LOCKED_DIR))
        for y in F.F4_LOCKED_YEARS:
            b = body_for('F4', lock_f4(y))
            with open(P('%s/par_yield_%d.csv' % (F.F4_LOCKED_DIR, y)), 'wb') as f:
                f.write(b)
            h.update(b)
        self.lsha['F4'] = h.hexdigest()
        hd = P(F.HOLIDAY_REL + '/20261207'); os.makedirs(hd)
        sums = []
        for y in hol_years:
            data = [[d, '休市', ''] for d in holidays if d.startswith(str(y))] + [['%d-01-04' % y, '開始交易日', '']]
            b = json.dumps(dict(stat='OK', fields=['日期', '名稱', '說明'], data=data), ensure_ascii=False).encode('utf-8')
            n = 'twse_holidaySchedule_%d.json' % y
            with open(os.path.join(hd, n), 'wb') as f:
                f.write(b)
            sums.append('%s  %s  %d' % (hashlib.sha256(b).hexdigest(), n, len(b)))
        with open(os.path.join(hd, 'SHA256SUMS'), 'w') as f:
            f.write('\n'.join(sums) + '\n')
        os.makedirs(P('agents/c4a/forward/tools')); os.makedirs(P('governance'))
        for rel in tuple(F.REQUIRED_LISTED) + (F.PREREG_REL,):
            shutil.copyfile(os.path.join(F.ROOT, rel), P(rel))
        self.write_config({'treasury_enabled': spec == 'U1'})
        self.dec_rows, self.post_rows = [], []
        if po:
            self.dec_rows.append(PO_OK); self.post_rows.append(tf_line('U1'))
        if approve:
            self.approve()
        self.clock = Clock(ts(2027, 3, 3))
        self.tr = FakeTransport(self)

    def write_config(self, obj, raw=None):
        with open(self.P(F.CONFIG_REL), 'w', encoding='utf-8') as f:
            f.write(raw if raw is not None else json.dumps(obj) + '\n')

    def approve(self, extra_rows=(), files=F.REQUIRED_LISTED):
        lines = ''.join('%s  %s\n' % (F.sha256_file(self.P(r)), r) for r in sorted(files))
        with open(self.P(F.APPROVAL_REL), 'w', newline='') as f:
            f.write(lines)
        pin = hashlib.sha256(lines.encode()).hexdigest()
        pb = ("APPROVAL_FILE_SHA256 = '%s'\n" % pin).encode()
        with open(self.P(F.PIN_REL), 'wb') as f:
            f.write(pb)
        rows = self.dec_rows + ['| 2027-01-20 | D-300 | C4-A MON-C4A-B 核准 | MON | 核准 CODE_C4A.sha256 %s；approval_pin %s | 總監 |'
                                % (pin, hashlib.sha256(pb).hexdigest())] + list(self.post_rows) + list(extra_rows)
        with open(self.P(F.DECISIONS_REL), 'w', encoding='utf-8') as f:
            f.write('# DECISIONS（合成）\n\n| 日期 | 編號 | 事項 | 依據 | 決定 | 決定者 |\n|---|---|---|---|---|---|\n' + '\n'.join(rows) + '\n')

    def env(self):
        return F.Env(root=self.T, transport=self.tr, clock=self.clock, sleep=self.clock.sleep, locked_sha=self.lsha)

    def manifest(self):
        return F.read_manifest(self.env())

    def sign_last(self, kind='FX-SIGNOFF'):
        """MON 本人動作之模擬：把 MANIFEST 最後一列 mon_ok 之簽核行追加至 MON 簽核清單（程式本身從不寫此檔）。"""
        ln = F.signoff_line_for_last(self.env(), kind)
        with open(self.P(F.SIGNOFF_FX_REL), 'a', encoding='ascii', newline='') as f:
            f.write(ln + '\n')
        return ln

    def approve_version(self, out_path, by='MON-C4A-T'):
        rep = F.mon_approve(self.env(), out_path, by)
        assert rep.get('approved') == 'pending_signoff', rep
        self.sign_last()
        return rep

    def close(self):
        shutil.rmtree(self.T, ignore_errors=True)


class FakeTransport:
    """假傳輸：依網址回合成 CSV；script＝{單位鍵: [回應或 None(預設)...]} 依序消耗。記錄 (時刻, 網址)。"""
    def __init__(self, fx):
        self.fx, self.calls, self.script = fx, [], {}

    def key(self, url):
        for c, u in F.UNITS.items():
            if url == u['enc']:
                return c
        for y in range(2000, 2040):
            if url == F.encode_url(F.f4_url(y)):
                return 'F4:%d' % y
        raise AssertionError('未知網址 %s' % url)

    def default(self, k):
        asof = F.tpe_date(dt.datetime.fromtimestamp(self.fx.clock(), dt.timezone.utc)).isoformat()
        if k == 'F1':
            rows = [(d, fxv(d)) for d in wdays('2026-11-02', asof)]
        elif k == 'F2':
            rows = [(d, fxv(d)) for d in wdays('2026-10-01', asof)][:-20]
        elif k == 'F3':
            rows = [(d, fxv(d)) for d in wdays('2026-11-02', asof)][:-3]
        else:
            y = int(k[3:])
            rows = [(d, cmtv(d)) for d in wdays('%d-01-01' % y, min(asof, '%d-12-31' % y))]
            if y == 2026:
                rows = [(d, cmtv(d)) for d in wdays('2026-11-02', '2026-12-31')]
        return dict(status=200, ctype='text/csv', body=body_for(k[:2], rows), kind=None, error=None)

    def __call__(self, url):
        self.calls.append((self.fx.clock(), url))
        k = self.key(url)
        lst = self.script.get(k)
        r = lst.pop(0) if lst else None
        return self.default(k) if r is None else r


def resp(status, body=b'', kind=None, ctype='text/plain'):
    return dict(status=status, ctype=ctype, body=body, kind=kind, error=None)


class Base(unittest.TestCase):
    spec, po = 'U0', False

    def setUp(self):
        self.fx = Fx(spec=self.spec, po=self.po)

    def tearDown(self):
        self.fx.close()

    def run_ok(self):
        return F.run(self.fx.env())

    def tree(self):
        out = {}
        for dp, dn, fn in os.walk(self.fx.T):
            for f in fn:
                p = os.path.join(dp, f)
                out[os.path.relpath(p, self.fx.T)] = F.sha256_file(p)
        return out


# ================================================================ 網址與編碼
class TestUrls(unittest.TestCase):
    def test_hardcoded_encoded_urls(self):
        self.assertEqual(F.UNITS['F1']['enc'], 'https://www.cbc.gov.tw/public/data/OpenData/%E5%A4%96%E5%8C%AF%E5%B1%80/FTDOpenData015.csv')
        self.assertEqual(F.UNITS['F2']['enc'], 'https://www.cbc.gov.tw/public/data/OpenData/%E7%B6%93%E7%A0%94%E8%99%95/EG51D01.csv')
        self.assertEqual(F.UNITS['F3']['enc'], 'https://www.cbc.gov.tw/public/data/OpenData/%E7%B6%93%E7%A0%94%E8%99%95/BP01D01.csv')
        self.assertEqual(F.unit_url('F4', 2027), 'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/'
                         'daily-treasury-rates.csv/2027/all?type=daily_treasury_yield_curve&field_tdr_date_value=2027&page&_format=csv')
        for c, u in F.UNITS.items():
            self.assertEqual(F.encode_url(u['url']), u['enc'])

    def test_no_twse_and_no_directory_reads(self):
        self.assertNotIn('www.twse.com.tw', F.ALLOWED_HOSTS)
        self.assertEqual(F.HOST_DAILY_CAP['www.twse.com.tw'], 3)
        src = rbytes(os.path.join(HERE, 'c4a_fetch.py')).decode('utf-8')
        self.assertNotIn('os.environ', src); self.assertNotIn('getenv', src)            # 模式不得由環境變數切換
        self.assertNotIn('datagov', src)                                                  # 不讀任何目錄檔


# ================================================================ 模式與核准
class TestModeU0(Base):
    def test_u0_never_requests_f4_and_records_encoded_url(self):
        rc, info = self.run_ok()
        self.assertEqual(rc, 0, info)
        self.assertEqual(info['spec'], 'U0'); self.assertEqual(info['schedule'], '例行')
        urls = [u for _, u in self.fx.tr.calls]
        self.assertEqual(urls, [F.UNITS[c]['enc'] for c in ('F1', 'F2', 'F3')])
        rows = self.fx.manifest()
        self.assertEqual([r['f_code'] for r in rows], ['F1', 'F2', 'F3'])
        self.assertEqual([r['url_encoded'] for r in rows], urls)
        self.assertTrue(all(r['result_code'] == 'OK' and r['row_type'] == 'fetch' and r['approval_mode'] == 'test' for r in rows))

    def test_env_var_and_cli_cannot_switch_mode(self):
        os.environ['C4A_TREASURY_ENABLED'] = '1'; os.environ['TREASURY_ENABLED'] = 'true'
        try:
            rc, info = self.run_ok()
        finally:
            os.environ.pop('C4A_TREASURY_ENABLED'); os.environ.pop('TREASURY_ENABLED')
        self.assertEqual(info['spec'], 'U0')
        self.assertFalse(any('treasury' in u for _, u in self.fx.tr.calls))
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                F.main(['run', '--treasury-enabled'])
            with self.assertRaises(SystemExit):
                F.main(['run', '--spec', 'U1'])

    def test_output_raw_bytes_name_and_confined_writes(self):
        before = self.tree()
        rc, _ = self.run_ok()
        after = self.tree()
        new = sorted(set(after) - set(before))
        self.assertTrue(all(p.startswith('agents/c4a/forward/') for p in new), new)
        self.assertFalse(any(p.startswith('raw/') for p in new))
        self.assertEqual({k: before[k] for k in before}, {k: after[k] for k in before})        # 既有檔不變
        r = self.fx.manifest()[0]
        self.assertRegex(r['out_path'], r'^agents/c4a/forward/data/F1/\d{8}T\d{6}Z_FTDOpenData015\.csv$')
        self.assertEqual(r['out_path'], 'agents/c4a/forward/data/F1/20270303T103000Z_FTDOpenData015.csv')
        with open(self.fx.P(r['out_path']), 'rb') as f:
            b = f.read()
        self.assertEqual(F.sha256_bytes(b), r['sha256']); self.assertEqual(str(len(b)), r['n_bytes'])
        self.assertEqual(b, self.fx.tr.default('F1')['body'])
        self.assertEqual(r['first_date'], '2026-11-02'); self.assertEqual(r['last_date'], '2027-03-03')

    def test_no_overwrite_existing_file(self):
        p = self.fx.P('agents/c4a/forward/data/F1/20270303T103000Z_FTDOpenData015.csv')
        os.makedirs(os.path.dirname(p)); wbytes(p, b'keep')
        with self.assertRaises(FileExistsError):
            self.run_ok()
        self.assertEqual(rbytes(p), b'keep')

    def test_config_tampered_refuses_before_any_request(self):
        self.fx.write_config({'treasury_enabled': True})
        with self.assertRaisesRegex(F.Refuse, 'config.json'):
            self.run_ok()
        self.assertEqual(self.fx.tr.calls, [])

    def test_config_schema_strict(self):
        for raw in ('{"treasury_enabled": "false"}\n', '{"treasury_enabled": false, "x": 1}\n', '[]\n', 'nope'):
            with self.subTest(raw=raw):
                self.fx.write_config(None, raw=raw); self.fx.approve()
                with self.assertRaisesRegex(F.Refuse, 'config.json'):
                    self.run_ok()
        self.assertEqual(self.fx.tr.calls, [])

    def test_approval_failures(self):
        for miss in (F.E50_REL, F.ENGINE_REL, 'agents/c4a/forward/tools/test_c4a_fetch.py'):  # n9：必列七檔缺一即拒跑
            with self.subTest(miss=miss):
                self.fx.approve(files=[r for r in F.REQUIRED_LISTED if r != miss])
                with self.assertRaisesRegex(F.Refuse, '未列'):
                    self.run_ok()
        self.fx.approve(extra_rows=['| 2027-02-01 | D-302 | x | MON | 核准 CODE_C4A.sha256 %s；駁回 | 總監 |' % ('0' * 64)])
        with self.assertRaisesRegex(F.Refuse, 'D-302'):                                # n2
            self.run_ok()
        self.fx.approve()
        with open(self.fx.P(F.PREREG_REL), 'a') as f:
            f.write('x')
        with self.assertRaisesRegex(F.Refuse, 'PREREG'):                               # m6
            self.run_ok()
        shutil.copyfile(os.path.join(F.ROOT, F.PREREG_REL), self.fx.P(F.PREREG_REL))
        os.remove(self.fx.P(F.PIN_REL))
        with self.assertRaisesRegex(F.Refuse, 'approval_pin'):
            self.run_ok()
        self.fx.approve(extra_rows=['| 2027-02-01 | D-301 | 撤銷 CODE_C4A.sha256 核准 | MON | 撤銷 | 總監 |'])
        with self.assertRaisesRegex(F.Refuse, 'D-301'):
            self.run_ok()
        self.fx.approve(files=(F.FETCH_REL,))
        with self.assertRaisesRegex(F.Refuse, 'config.json'):
            self.run_ok()
        self.fx.approve()
        with open(self.fx.P(F.FETCH_REL), 'a') as f:
            f.write('\n# changed\n')
        with self.assertRaisesRegex(F.Refuse, 'c4a_fetch.py'):
            self.run_ok()
        self.assertEqual(self.fx.tr.calls, [])

    def test_locked_file_sha_mismatch_refuses(self):
        with gzip.open(self.fx.P(F.UNITS['F2']['locked']), 'wb') as f:
            f.write(body_for('F2', LOCK_F2[:-1]))
        with self.assertRaisesRegex(F.Refuse, 'F2 鎖定檔'):
            self.run_ok()
        self.assertEqual(self.fx.tr.calls, [])

    def test_test_mode_blocks_real_network_even_if_wrapped(self):
        """m5：測試模式注入「包裝真實傳輸」之傳輸 → 呼叫期間 socket 全封鎖（含名稱解析與代理），不發任何連線。"""
        seen = []
        def wrapped(url):
            seen.append(url)
            return F.urllib_transport(url, timeout=1)
        env = F.Env(root=self.fx.T, transport=wrapped, clock=self.fx.clock, sleep=self.fx.clock.sleep, locked_sha=self.fx.lsha)
        with self.assertRaisesRegex(F.Refuse, '不得連網'):
            F.run(env)
        self.assertEqual(len(seen), 1)
        self.assertNotEqual(socket.getaddrinfo.__name__, '_deny')                       # 封鎖只在呼叫期間

    def test_env_guards(self):
        with self.assertRaises(F.Refuse):
            F.Env(transport=self.fx.tr)
        with self.assertRaises(F.Refuse):
            F.Env(locked_sha={'F1': '0' * 64})
        with self.assertRaises(F.Refuse):
            F.Env(root=self.fx.T)                                          # 測試模式須注入假傳輸
        with self.assertRaises(F.Refuse):
            F.Env(root=self.fx.T, transport=F.urllib_transport)
        with self.assertRaises(F.Refuse):
            F.Env(root=os.path.join(F.ROOT, 'agents'), transport=self.fx.tr)

    def test_real_repo_unapproved_refuses_cli(self):
        self.assertFalse(os.path.exists(os.path.join(F.ROOT, F.PIN_REL)))
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = F.main(['run'])
        self.assertEqual(rc, 2); self.assertIn('approval_pin', err.getvalue())
        self.assertFalse(os.path.exists(os.path.join(F.ROOT, F.MANIFEST_REL)))


class TestModeU1(Base):
    spec, po = 'U1', True

    def test_u1_requests_f4_current_and_previous_year_only(self):
        rc, info = self.run_ok()
        self.assertEqual(rc, 0, info); self.assertEqual(info['spec'], 'U1')
        urls = [u for _, u in self.fx.tr.calls]
        self.assertEqual(urls[3:], [F.unit_url('F4', 2026), F.unit_url('F4', 2027)])
        rows = self.fx.manifest()
        self.assertEqual([(r['f_code'], r['year']) for r in rows][3:], [('F4', '2026'), ('F4', '2027')])
        self.assertTrue(rows[4]['out_path'].endswith('_par_yield_2027.csv'))
        self.assertEqual(rows[4]['result_code'], 'OK')                                # B3：新到舊之 F4 照常可用
        self.assertEqual(F.startup(self.fx.env())['po_row'], 'OWNER-APPROVAL@5')

    def refuse_u1(self, dec_rows, post_rows=None, rx='產品擁有者'):
        self.fx.dec_rows = list(dec_rows)
        self.fx.post_rows = [tf_line('U1')] if post_rows is None else list(post_rows)
        self.fx.approve()
        with self.assertRaisesRegex(F.Refuse, rx):
            self.run_ok()
        self.assertEqual(self.fx.tr.calls, [])

    def test_u1_owner_approval_cases_refused(self):
        """D-107 B2：說明性 D 列（D-106 型、D-107 型）、晚於 T_F、同日、撤銷、無定版列、格式不符，一律不成立。"""
        d106 = ('| 2026-12-15 | D-106 | C4-A T3 | 資料組 | ① U1 核准列格式照實作（逐字「產品擁有者核准美國財政部殖利率為本題可用來源」＋「C4-A」、無否定字詞） | 總監 |')
        d107 = ('| 2026-12-16 | D-107 | C4-A | MON | B2 U1 核准改認專用格式列（列首欄位標「OWNER-APPROVAL」且含核准日期）；產品擁有者核准美國財政部殖利率為本題可用來源 | 總監 |')
        cases = {
            'no_row': ([], None),
            'd106_description_row': ([d106], None),
            'd107_description_row': ([d107], None),
            'owner_row_after_tf': ([], [tf_line('U1'), PO_OK.replace('2027-01-10', '2027-01-29')]),
            'owner_row_dated_after_tf_but_placed_before': ([PO_OK.replace('2027-01-10', '2027-01-29')], None),
            'owner_row_same_day_as_tf': ([PO_OK.replace('2027-01-10', '2027-01-28')], None),
            'approved_then_revoked': ([PO_OK, '| OWNER-APPROVAL | 2027-01-12 | C4-A | 產品擁有者撤銷美國財政部殖利率之核准 | 產品擁有者 |'], None),
            'negation_in_row': (['| OWNER-APPROVAL | 2027-01-10 | C4-A | 產品擁有者核准美國財政部殖利率為本題可用來源 | 尚未決定 |'], None),
            'other_topic_only': (['| OWNER-APPROVAL | 2027-01-10 | C4-B | 產品擁有者核准美國財政部殖利率為本題可用來源 | 產品擁有者 |'], None),
            'no_tf_row': ([PO_OK], []),
            'tf_row_states_u0': ([PO_OK], [tf_line('U0')]),
        }
        for name, (pre, post) in cases.items():
            with self.subTest(case=name):
                self.fx.tr.calls.clear()
                self.refuse_u1(pre, post, rx=('不一致' if name == 'tf_row_states_u0' else '產品擁有者'))

    def test_u1_malformed_owner_row_refused(self):
        self.refuse_u1(['| OWNER-APPROVAL | 2027/01/10 | C4-A | 產品擁有者核准美國財政部殖利率為本題可用來源 | 產品擁有者 |'], rx='格式不符')

    def test_real_decisions_owner_not_approved(self):
        """B2：以真實 governance/DECISIONS.md 判定，目前回傳「未核准」（D-106、D-107 等說明列皆不滿足）。"""
        real = os.path.join(F.ROOT, F.DECISIONS_REL)
        oa = F.owner_approval(real)
        self.assertFalse(oa['approved'])
        with open(real, encoding='utf-8') as f:
            txt = f.read()
        self.assertIn(F.PO_MARKER, txt); self.assertIn(F.OWNER_TAG, txt)               # 說明性文字含逐字句與標記，仍不得滿足
        self.assertFalse(any(ln.startswith('| OWNER-APPROVAL |') for ln in txt.splitlines()))
        # 真實 DECISIONS 全文＋合成核准列放入測試 root，config＝U1 → 拒跑
        self.fx.dec_rows = [ln for ln in txt.splitlines() if ln.startswith('| ')]
        self.fx.post_rows = []
        self.fx.approve()
        with self.assertRaisesRegex(F.Refuse, '產品擁有者'):
            self.run_ok()
        self.assertEqual(self.fx.tr.calls, [])

    def test_f4_descending_ok_and_duplicates_format_mismatch(self):
        rows = [(d, cmtv(d)) for d in wdays('2027-01-01', '2027-03-03')]
        p = F.parse_unit('F4', body_for('F4', rows))                                    # 新到舊 → 排序後嚴格遞增
        self.assertEqual([d for d, _ in p['rows']], [d for d, _ in rows])
        self.assertEqual((p['first_date'], p['last_date']), ('2027-01-01', '2027-03-03'))
        shuffled = rows[5:] + rows[:5]
        self.assertEqual(F.parse_unit('F4', body_for('F4', shuffled, keep_order=True))['rows'], rows)
        with self.assertRaisesRegex(F.FormatError, '重複'):
            F.parse_unit('F4', body_for('F4', rows + [rows[3]]))
        with self.assertRaisesRegex(F.FormatError, '遞增'):                             # F1～F3 仍依檔內順序須嚴格遞增
            F.parse_unit('F1', body_for('F1', rows[::-1]))
        self.fx.tr.script['F4:2027'] = [resp(200, body_for('F4', rows + [rows[3]]), ctype='text/csv')]
        rc, info = self.run_ok()
        self.assertEqual(rc, 3); self.assertEqual(info['result']['F4:2027'], 'FORMAT_MISMATCH')
        self.assertEqual(info['result']['F4:2026'], 'OK')

    def test_engine_and_fetch_parse_f4_identically(self):
        import c4a_engine as EN
        rows = [(d, cmtv(d)) for d in wdays('2027-01-01', '2027-02-26')]
        b = body_for('F4', rows)
        pe = EN.parse_par_yield_csv(b)
        pf = F.to_pandas(F.parse_unit('F4', b)['rows'])
        self.assertTrue(pe.index.equals(pf.index)); self.assertEqual(pe.to_numpy().tobytes(), pf.to_numpy().tobytes())


# ================================================================ 抓取紀律
class TestDiscipline(Base):
    def test_gap_at_least_3_2_seconds(self):
        self.run_ok()
        t = [c for c, _ in self.fx.tr.calls]
        self.assertTrue(all(b - a >= 3.2 - 1e-9 for a, b in zip(t, t[1:])), t)

    def test_block_codes_stop_immediately(self):
        cases = {'BLOCKED_401': resp(401), 'BLOCKED_407': resp(407),                     # m4：驗證 → 當日即停、不重試
                 'BLOCKED_403': resp(403), 'BLOCKED_429': resp(429), 'BLOCKED_307': resp(307),
                 'BLOCKED_3XX': resp(302), 'CHALLENGE': resp(200, b'<!DOCTYPE html><html>verify you are human</html>', ctype='text/html')}
        for code, r in cases.items():
            with self.subTest(code=code):
                fx = Fx(); self.addCleanup(fx.close)
                fx.tr.script['F2'] = [r]
                rc, info = F.run(fx.env())
                self.assertEqual(rc, 3); self.assertEqual(info['stopped'], code)
                self.assertEqual([F.UNITS[c]['enc'] for c in ('F1', 'F2')], [u for _, u in fx.tr.calls])   # F3 未請求、無重試
                rows = fx.manifest()
                self.assertEqual([(r['f_code'], r['row_type'], r['result_code']) for r in rows],
                                 [('F1', 'fetch', 'OK'), ('F2', 'fetch', code), ('F3', 'skip', 'SKIPPED_BLOCKED')])
                self.assertFalse(os.path.exists(fx.P('agents/c4a/forward/data/F2')))
                self.assertEqual(fx.clock.slept and max(fx.clock.slept) < 600, True)

    def test_retry_5xx_with_10_minute_gap_then_success(self):
        self.fx.tr.script['F2'] = [resp(503), resp(500), None]
        rc, info = self.run_ok()
        self.assertEqual(rc, 0, info)
        t2 = [c for c, u in self.fx.tr.calls if u == F.UNITS['F2']['enc']]
        self.assertEqual(len(t2), 3)
        self.assertTrue(all(b - a >= 600 for a, b in zip(t2, t2[1:])))
        self.assertEqual([r['attempt'] for r in self.fx.manifest() if r['f_code'] == 'F2'], ['0', '1', '2'])

    def test_retry_limit_three(self):
        self.fx.tr.script['F3'] = [resp(503)] * 10
        rc, info = self.run_ok()
        self.assertEqual(rc, 3)
        self.assertEqual(len([1 for _, u in self.fx.tr.calls if u == F.UNITS['F3']['enc']]), 4)    # 首次＋3 次重試
        self.assertEqual(info['result']['F3'], 'HTTP_5XX')

    def test_timeout_and_404_retry_but_format_mismatch_not(self):
        self.fx.tr.script['F1'] = [resp(None, kind='timeout'), None]
        self.fx.tr.script['F2'] = [resp(404), None]
        self.fx.tr.script['F3'] = [resp(200, body_for('F3', LOCK_F3, header=['期間', '新台幣NTD/USD', '韓元']), ctype='text/csv')]
        rc, info = self.run_ok()
        self.assertEqual(info['result'], {'F1': 'OK', 'F2': 'OK', 'F3': 'FORMAT_MISMATCH'})
        self.assertEqual(len([1 for _, u in self.fx.tr.calls if u == F.UNITS['F3']['enc']]), 1)

    def test_retry_deadline_two_hours(self):
        self.fx.clock.t = ts(2027, 3, 3, 20, 5)
        self.fx.tr.script['F2'] = [resp(503)] * 10
        rc, info = self.run_ok()
        t2 = [c for c, u in self.fx.tr.calls if u == F.UNITS['F2']['enc']]
        self.assertEqual(len(t2), 3)                                               # 20:05、20:15、20:25；20:35 超過 20:30
        self.assertTrue(all(c < ts(2027, 3, 3, 20, 30) for c in t2))
        self.assertEqual(info['result']['F2'], 'SKIPPED_DEADLINE')

    def test_once_per_taipei_day(self):
        self.run_ok()
        n = len(self.fx.tr.calls)
        self.fx.clock.t = ts(2027, 3, 3, 19, 0)
        with self.assertRaisesRegex(F.Refuse, '已執行過'):
            self.run_ok()
        self.assertEqual(len(self.fx.tr.calls), n)

    def test_host_whitelist_refuses_forged_url(self):
        old = F.UNITS['F1']['enc']
        F.UNITS['F1']['enc'] = 'https://www.twse.com.tw/rwd/zh/x'
        try:
            with self.assertRaisesRegex(F.Refuse, '白名單'):
                self.run_ok()
        finally:
            F.UNITS['F1']['enc'] = old
        self.assertEqual(self.fx.tr.calls, [])


class TestSchedule(Base):
    def refuse_at(self, t, rx):
        self.fx.clock.t = t
        with self.assertRaisesRegex(F.Refuse, rx):
            self.run_ok()
        self.assertEqual(self.fx.tr.calls, [])

    def test_not_trading_day(self):
        self.refuse_at(ts(2027, 3, 6), '不是市場交易日')

    def test_outside_time_window(self):
        self.refuse_at(ts(2027, 3, 3, 18, 29), '18:30')
        self.refuse_at(ts(2027, 3, 3, 20, 30), '18:30')

    def test_not_routine_day(self):
        self.refuse_at(ts(2027, 3, 4), '例行')

    def test_before_first_routine_month(self):
        self.refuse_at(ts(2027, 2, 3), '例行')

    def test_holiday_shifts_third_trading_day(self):
        fx = Fx(holidays=('2027-03-02',)); self.addCleanup(fx.close)
        fx.clock.t = ts(2027, 3, 3)
        with self.assertRaisesRegex(F.Refuse, '例行'):
            F.run(fx.env())
        fx.clock.t = ts(2027, 3, 4)
        rc, info = F.run(fx.env())
        self.assertEqual((rc, info['schedule']), (0, '例行'))

    def test_missing_holiday_year_or_bad_sums_refuses(self):
        fx = Fx(hol_years=(2026,)); self.addCleanup(fx.close)
        with self.assertRaisesRegex(F.Refuse, '休市日檔缺 2027'):
            F.run(fx.env())
        p = self.fx.P(F.HOLIDAY_REL + '/20261207/twse_holidaySchedule_2027.json')
        with open(p, 'a') as f:
            f.write(' ')
        with self.assertRaisesRegex(F.Refuse, 'SHA256SUMS'):
            self.run_ok()

    def test_eval_window_days_1_to_20(self):
        fx = self.fx
        fx.clock.t = ts(2028, 1, 3)                                                # 2027-12-31 之後第 1 個市場交易日
        rc, info = self.run_ok()
        self.assertEqual((info['schedule'], info['eval_date']), ('評估', '2027-12-31'))
        fx.clock.t = ts(2028, 1, 28)                                               # 第 20 個
        rc, info = self.run_ok()
        self.assertEqual(info['schedule'], '評估')
        n = len(fx.tr.calls)
        fx.clock.t = ts(2028, 1, 31)                                               # 第 21 個：不是例行日也不在評估窗
        with self.assertRaisesRegex(F.Refuse, '評估排程'):
            self.run_ok()
        self.assertEqual(len(fx.tr.calls), n)
        self.assertEqual({r['schedule'] for r in fx.manifest()}, {'評估'})

    def test_eval_takes_precedence_over_routine(self):
        self.fx.clock.t = ts(2028, 1, 5)                                           # 2028-01 第 3 個交易日，亦在評估窗
        rc, info = self.run_ok()
        self.assertEqual(info['schedule'], '評估')

    def test_u0_eval_stops_once_f1_approved_covers_window_end(self):
        fx = self.fx
        fx.clock.t = ts(2028, 1, 3)
        self.run_ok()
        r = [x for x in fx.manifest() if x['f_code'] == 'F1'][0]
        self.assertGreaterEqual(r['last_date'], '2027-12-31')
        fx.clock.t = ts(2028, 1, 3, 21, 0)
        fx.approve_version(r['out_path'])
        fx.clock.t = ts(2028, 1, 4)
        n = len(fx.tr.calls)
        with self.assertRaisesRegex(F.Refuse, '已完成'):
            self.run_ok()
        self.assertEqual(len(fx.tr.calls), n)


# ================================================================ MANIFEST_FX 與 MON
class TestManifestMon(Base):
    def test_append_only_across_runs(self):
        self.run_ok()
        b1 = rbytes(self.fx.P(F.MANIFEST_REL))
        self.assertTrue(b1.startswith((','.join(F.MANIFEST_COLS) + '\n').encode()))
        self.fx.clock.t = ts(2027, 4, 5)
        self.run_ok()
        b2 = rbytes(self.fx.P(F.MANIFEST_REL))
        self.assertTrue(b2.startswith(b1) and len(b2) > len(b1))
        self.assertEqual(F.manifest_sha256(self.fx.env()), hashlib.sha256(b2).hexdigest())

    def test_tampered_manifest_refuses(self):
        self.run_ok()
        p = self.fx.P(F.MANIFEST_REL)
        b = rbytes(p)
        wbytes(p, b.replace(b'f_code', b'F_code', 1))
        self.fx.clock.t = ts(2027, 4, 5)
        with self.assertRaisesRegex(F.Refuse, 'MANIFEST_FX'):
            self.run_ok()

    def test_mon_check_and_approve(self):
        self.run_ok()
        env = self.fx.env()
        r = self.fx.manifest()[0]
        rep = F.mon_check(env, r['out_path'])
        self.assertTrue(rep['ok'], rep); self.assertEqual(rep['incons_locked'], [])
        self.assertNotIn('30.', json.dumps(rep))                                   # 不輸出匯率數值
        with self.assertRaisesRegex(F.Refuse, 'MON'):
            F.mon_approve(env, r['out_path'], 'someone')
        rep = F.mon_approve(env, r['out_path'], 'MON-C4A-T')
        self.assertEqual(rep['approved'], 'pending_signoff')
        self.assertTrue(F.SIGNOFF_FX_RX.fullmatch(rep['signoff_line']))
        self.assertFalse(os.path.exists(self.fx.P(F.SIGNOFF_FX_REL)))                  # 程式從不寫簽核清單
        with self.assertRaisesRegex(F.Refuse, '簽核'):                                 # 未簽核前一律拒跑
            self.fx.manifest()
        self.fx.sign_last()
        last = self.fx.manifest()[-1]
        self.assertEqual((last['row_type'], last['result_code'], last['sha256'], last['mon_by']), ('mon_ok', 'MON_OK', r['sha256'], 'MON-C4A-T'))
        self.assertTrue(last['_signed'])
        self.assertIn((r['out_path'], r['sha256']), F.approved(self.fx.manifest()))
        rep2 = F.mon_approve(env, r['out_path'], 'MON-C4A-T')
        self.assertFalse(rep2['ok']); self.assertIn('已核可過', rep2['problems'])


class TestManifestChainB5(Base):
    """D-107 B5：雜湊鏈＋MON 簽核清單；刪列、改列、插列、截斷、偽造 mon_ok、偽造簽核行皆拒跑。"""
    def setUp(self):
        super().setUp()
        self.run_ok()
        self.rows = self.fx.manifest()
        self.fx.approve_version(self.rows[0]['out_path'])
        self.fx.clock.t = ts(2027, 4, 5)
        self.run_ok()                                                                  # 簽核後再一次例行抓取（未簽核列在後）
        self.p = self.fx.P(F.MANIFEST_REL)
        self.raw = rbytes(self.p)

    def lines(self):
        return self.raw.split(b'\n')[:-1]

    def put(self, lines):
        wbytes(self.p, b'\n'.join(lines) + b'\n')

    def refused(self, rx='拒跑'):
        with self.assertRaisesRegex(F.Refuse, rx):
            self.fx.manifest()
        self.fx.clock.t = ts(2027, 5, 5)
        n = len(self.fx.tr.calls)
        with self.assertRaises(F.Refuse):
            self.run_ok()
        self.assertEqual(len(self.fx.tr.calls), n)                                     # 拒跑：不發請求
        with self.assertRaises(F.Refuse):
            F.assemble(self.fx.env(), 'F1', '2030-01-01T00:00:00Z')

    def test_chain_ok_and_every_row_links(self):
        rows = self.fx.manifest()
        self.assertEqual(rows[0]['prev_sha256'], hashlib.sha256(self.lines()[0] + b'\n').hexdigest())
        self.assertEqual([r['row_type'] for r in rows], ['fetch'] * 3 + ['mon_ok'] + ['fetch'] * 3)
        off = len(self.lines()[0]) + 1
        for r, ln in zip(rows, self.lines()[1:]):
            self.assertEqual(r['prev_sha256'], hashlib.sha256(self.raw[:off]).hexdigest()); off += len(ln) + 1
        self.assertTrue(rows[3]['_signed'])

    def test_delete_middle_row_refused(self):
        L = self.lines(); self.put(L[:2] + L[3:])
        self.refused('雜湊鏈')

    def test_delete_signed_rows_by_truncation_refused(self):
        L = self.lines(); self.put(L[:4])                                              # 截掉 mon_ok 列（已簽核範圍）
        self.refused('簽核')

    def test_delete_last_row_after_signoff_not_used(self):
        L = self.lines(); self.put(L[:-1])                                             # 簽核範圍外之末列：鏈仍一致（殘餘風險，以 git 歷史補）
        self.assertEqual(len(self.fx.manifest()), len(L) - 2)

    def test_modify_fetch_row_sha_refused(self):
        L = self.lines(); r = L[1].decode()
        sha = self.rows[0]['sha256']
        L[1] = r.replace(sha, '0' * 64).encode(); self.put(L)
        self.refused('雜湊鏈')

    def test_modify_and_rechain_tail_still_refused_by_signoff(self):
        """改寫已簽核範圍內之列，並把其後各列 prev_sha256 全部重算（偽造整條鏈）→ 簽核清單之前綴 sha 不符 → 拒跑。"""
        rows = [dict(r) for r in self.fx.manifest()]
        rows[0]['n_rows'] = str(int(rows[0]['n_rows']) + 1)
        buf = io.StringIO(); w = F.csv.writer(buf, lineterminator='\n'); w.writerow(F.MANIFEST_COLS)
        out = buf.getvalue().encode()
        for r in rows:
            r['prev_sha256'] = hashlib.sha256(out).hexdigest()
            buf = io.StringIO(); w = F.csv.writer(buf, lineterminator='\n'); w.writerow([r[k] for k in F.MANIFEST_COLS])
            out += buf.getvalue().encode()
        wbytes(self.p, out)
        self.refused('簽核')

    def test_forged_mon_ok_refused(self):
        r = self.fx.manifest()[4]
        F.append_manifest(self.fx.env(), dict(f_code=r['f_code'], year=r['year'], url_encoded=r['url_encoded'], request_utc=r['request_utc'],
                                              schedule=r['schedule'], sha256=r['sha256'], out_path=r['out_path'], first_date=r['first_date'],
                                              last_date=r['last_date'], n_rows=r['n_rows'], header_sha256=r['header_sha256'],
                                              result_code='MON_OK', row_type='mon_ok', mon_utc='2027-04-05T12:00:00Z', mon_by='NOT-MON'))
        self.refused('偽造')

    def test_forged_signoff_line_refused(self):
        with open(self.fx.P(F.SIGNOFF_FX_REL), 'a') as f:
            f.write('FX-SIGNOFF 2027-04-05T12:00:00Z MON-X %s %s 5 %s\n' % (self.rows[0]['out_path'], self.rows[0]['sha256'], '0' * 64))
        self.refused('前綴')

    def test_deleted_signoff_line_makes_mon_ok_unsigned(self):
        wbytes(self.fx.P(F.SIGNOFF_FX_REL), b'')
        self.refused('偽造或未完成簽核')

    def test_prev_sha_cannot_be_supplied(self):
        with self.assertRaisesRegex(F.Refuse, 'prev_sha256'):
            F.append_manifest(self.fx.env(), dict(f_code='F1', row_type='skip', prev_sha256='0' * 64))

    def test_void_signoff_not_approved(self):
        r = self.fx.manifest()[4]
        F.mon_approve(self.fx.env(), r['out_path'], 'MON-C4A-T')
        self.fx.sign_last('FX-VOID')
        rows = self.fx.manifest()
        self.assertTrue(rows[-1]['_void'])
        self.assertNotIn((r['out_path'], r['sha256']), F.approved(rows))
        self.assertIn((self.rows[0]['out_path'], self.rows[0]['sha256']), F.approved(rows))

    def test_newline_in_note_cannot_break_rows(self):
        F.append_manifest(self.fx.env(), dict(f_code='F1', row_type='skip', note='a\nb\rc', request_utc='2027-04-05T11:00:00Z'))
        self.assertEqual(self.fx.manifest()[-1]['note'], 'a b c')


class TestManifestMonMore(Base):
    def test_mon_check_detects_altered_file_and_inconsistency(self):
        self.run_ok()
        env = self.fx.env()
        r = self.fx.manifest()[0]
        p = self.fx.P(r['out_path'])
        rows = F.parse_unit('F1', rbytes(p))['rows']
        rows = [(d, ('31.500' if d == '2026-11-03' else v)) for d, v in rows]
        os.chmod(p, 0o644); wbytes(p, body_for('F1', rows))
        rep = F.mon_check(env, r['out_path'])
        self.assertFalse(rep['ok'])
        self.assertIn('sha256 或位元組數與 MANIFEST_FX 不符', rep['problems'])
        self.assertEqual([d for d, _ in rep['incons_locked']], ['2026-11-03'])

    def test_format_mismatch_version_not_approvable(self):
        self.fx.tr.script['F1'] = [resp(200, body_for('F1', LOCK_F1, header='日期,USD/NTD'), ctype='text/csv')]
        rc, info = self.run_ok()
        self.assertEqual(info['result']['F1'], 'FORMAT_MISMATCH')
        r = self.fx.manifest()[0]
        self.assertTrue(os.path.exists(self.fx.P(r['out_path'])))                   # 原樣保存，但不可用
        rep = F.mon_approve(self.fx.env(), r['out_path'], 'MON-C4A-T')
        self.assertFalse(rep['ok'])

    def test_parse_unit_rejects_bad_dates_and_values(self):
        with self.assertRaises(F.FormatError):
            F.parse_unit('F1', body_for('F1', [('2027-01-05', '30.1'), ('2027-01-04', '30.2')]))
        with self.assertRaises(F.FormatError):
            F.parse_unit('F1', body_for('F1', [('2027-01-05', '30.1'), ('2027-01-05', '30.2')]))
        with self.assertRaises(F.FormatError):
            F.parse_unit('F1', body_for('F1', [('2027-01-05', 'abc')]))
        p = F.parse_unit('F2', body_for('F2', [('2027-01-04', None), ('2027-01-05', '30.1')]))
        self.assertEqual(p['rows'], [('2027-01-04', None), ('2027-01-05', '30.1')])
        with self.assertRaises(F.FormatError):
            F.parse_unit('F4', body_for('F4', [('2027-01-04', '4.1')], header=['Date', '13 Week']))


# ================================================================ 版本拼接（1.4(g)）、第二來源（12.1）、逾期（1.4(h)）
def add_version(fx, code, year, rows, req, mon=None):
    """直接寫入一份版本檔與 MANIFEST 列（合成；req／mon 為 UTC ISO）。"""
    env = fx.env()
    b = body_for(code, rows)
    stamp = req.replace('-', '').replace(':', '')
    rel = 'agents/c4a/forward/data/%s/%s_%s' % (code, stamp, F.unit_fname(code, year))
    os.makedirs(os.path.dirname(fx.P(rel)), exist_ok=True)
    wbytes(fx.P(rel), b)
    pr = F.parse_unit(code, b)
    base = dict(f_code=code, year=('' if year is None else year), url_encoded=F.unit_url(code, year), request_utc=req, schedule='例行',
                http_status=200, n_bytes=len(b), sha256=F.sha256_bytes(b), out_path=rel, first_date=pr['first_date'],
                last_date=pr['last_date'], n_rows=pr['n_rows'], header_sha256=pr['header_sha256'], result_code='OK', row_type='fetch')
    F.append_manifest(env, base)
    if mon:
        F.append_manifest(env, dict(base, row_type='mon_ok', result_code='MON_OK', mon_utc=mon, mon_by='MON-C4A-T'))
        fx.sign_last()                                                                 # MON 簽核清單（B5）
    return rel


def f1_rows(end, bump=None):
    bump = bump or {}
    return [(d, (str((Decimal(fxv(d)) * (1 + Decimal(bump[d]))).quantize(Decimal('0.0001'))) if d in bump else fxv(d)))
            for d in wdays('2026-11-02', end)]


class TestAssemble(Base):
    def test_latest_approved_before_cutoff_and_splice(self):
        fx = self.fx
        v1 = add_version(fx, 'F1', None, f1_rows('2027-03-03'), '2027-03-03T10:30:00Z', mon='2027-03-04T01:00:00Z')
        v2 = add_version(fx, 'F1', None, f1_rows('2027-04-05'), '2027-04-05T10:30:00Z', mon='2027-04-06T01:00:00Z')
        add_version(fx, 'F1', None, f1_rows('2027-05-05'), '2027-05-05T10:30:00Z')                              # 未核可
        add_version(fx, 'F1', None, f1_rows('2027-06-03'), '2027-06-03T10:30:00Z', mon='2028-01-10T00:00:00Z')  # 截止後才核可
        env = fx.env()
        a = F.assemble(env, 'F1', '2028-01-05T00:00:00Z')
        self.assertEqual(a['chosen'], [v2]); self.assertEqual(a['status'], 'ok')
        self.assertEqual(a['locked_end'], '2026-12-04'); self.assertEqual(a['last_date'], '2027-04-05')
        ser = dict(a['series'])
        self.assertEqual(ser['2026-12-04'], fxv('2026-12-04')); self.assertEqual(ser['2027-04-05'], fxv('2027-04-05'))
        self.assertEqual(F.assemble(env, 'F1', '2027-04-06T00:59:59Z')['chosen'], [v1])                      # 核可時點須早於截止
        self.assertEqual(F.assemble(env, 'F1', '2027-03-01T00:00:00Z')['chosen'], [])
        s = F.to_pandas(a['series'])
        self.assertEqual(str(s.dtype), 'float64'); self.assertEqual(str(s.index[0].date()), '2026-11-02')

    def test_locked_values_win_up_to_locked_end(self):
        fx = self.fx
        add_version(fx, 'F1', None, f1_rows('2027-03-03', {'2026-12-01': '0.0005'}), '2027-03-03T10:30:00Z', mon='2027-03-04T00:00:00Z')
        a = F.assemble(fx.env(), 'F1', '2027-03-05T00:00:00Z')
        self.assertEqual(dict(a['series'])['2026-12-01'], fxv('2026-12-01'))
        self.assertEqual(a['incons'], [])                                                                   # 0.05% 不超過 0.1%

    def test_inconsistency_gating(self):
        fx = self.fx
        days = wdays('2027-03-01', '2027-03-12')
        add_version(fx, 'F1', None, f1_rows('2027-03-31'), '2027-04-01T10:30:00Z', mon='2027-04-01T12:00:00Z')
        add_version(fx, 'F1', None, f1_rows('2027-04-30', {d: '0.002' for d in days[:5]} | {'2026-11-10': '0.002'}),
                    '2027-05-05T10:30:00Z', mon='2027-05-05T12:00:00Z')
        env = fx.env(); win = ('2027-03-01', '2027-12-31')
        a = F.assemble(env, 'F1', '2027-05-06T00:00:00Z', window=win)
        self.assertEqual(a['n_incons_window'], 5); self.assertEqual(a['status'], 'ok')                      # 5 日不超過
        self.assertEqual([d for d, _, _ in a['incons']], ['2026-11-10'] + days[:5])                         # 窗外的照列揭露
        add_version(fx, 'F1', None, f1_rows('2027-05-31', {d: '0.002' for d in days[:6]}), '2027-06-03T10:30:00Z', mon='2027-06-03T12:00:00Z')
        a = F.assemble(env, 'F1', '2027-06-04T00:00:00Z', window=win)
        self.assertEqual(a['status'], F.ST_INCOMPLETE); self.assertIn('＞5', a['reasons'][0])
        add_version(fx, 'F1', None, f1_rows('2027-06-30', {days[0]: '0.011'}), '2027-07-05T10:30:00Z', mon='2027-07-05T12:00:00Z')
        a = F.assemble(env, 'F1', '2027-07-06T00:00:00Z', window=win)
        self.assertEqual(a['status'], F.ST_INCOMPLETE); self.assertTrue(any('0.01' in x for x in a['reasons']))

    def test_f4_absolute_thresholds_and_year_units(self):
        fx = Fx(spec='U1', po=True); self.addCleanup(fx.close)
        r27 = [(d, cmtv(d)) for d in wdays('2027-01-04', '2027-03-31')]
        add_version(fx, 'F4', 2027, r27, '2027-04-01T10:30:00Z', mon='2027-04-01T12:00:00Z')
        bump = {d: str(Decimal(cmtv(d)) + Decimal('0.02')) for d in wdays('2027-03-01', '2027-03-05')}
        bump['2027-03-08'] = str(Decimal(cmtv('2027-03-08')) + Decimal('0.11'))
        r27b = [(d, bump.get(d, cmtv(d))) for d in wdays('2027-01-04', '2027-04-30')]
        add_version(fx, 'F4', 2027, r27b, '2027-05-05T10:30:00Z', mon='2027-05-05T12:00:00Z')
        add_version(fx, 'F4', 2026, [(d, cmtv(d)) for d in wdays('2026-11-02', '2026-12-31')], '2027-01-05T10:30:00Z', mon='2027-01-05T12:00:00Z')
        a = F.assemble(fx.env(), 'F4', '2027-05-06T00:00:00Z', window=('2027-03-01', '2027-12-31'))
        self.assertEqual(a['n_incons_window'], 6)
        self.assertEqual(a['status'], F.ST_INCOMPLETE)
        self.assertTrue(any('0.10' in x for x in a['reasons']))
        ser = dict(a['series'])
        self.assertIn('2026-12-31', ser); self.assertIn('2027-04-30', ser); self.assertIn('2007-01-05', ser)
        self.assertEqual(len(a['chosen']), 2)

    def test_second_source_rule(self):
        days = wdays('2027-03-01', '2027-07-30')                                  # 110 日
        main = [(d, '30.000') for d in days]
        other = [(d, '30.000') for d in days]
        other[0] = (days[0], None); other[1] = (days[1], None)
        r = F.second_source_check(main, other, ('2027-03-01', '2027-12-31'))
        self.assertEqual((r['n_both'], r['n_missing'], r['n_over'], r['status']), (108, 2, 0, 'ok'))
        o2 = list(other); o2[5] = (days[5], '30.040')                             # 0.133%
        r = F.second_source_check(main, o2, ('2027-03-01', '2027-12-31'))
        self.assertEqual((r['n_over'], r['status']), (1, 'ok'))                   # 1 ≤ 1.08
        o2[6] = (days[6], '29.960')
        r = F.second_source_check(main, o2, ('2027-03-01', '2027-12-31'))
        self.assertEqual((r['n_over'], r['status']), (2, F.ST_INCOMPLETE))
        o3 = list(other); o3[5] = (days[5], '30.030')                             # 0.1% 整：不超過
        self.assertEqual(F.second_source_check(main, o3, None)['n_over'], 0)
        r = F.second_source_check(main, [], ('2027-03-01', '2027-12-31'))         # F2／F3 落後：不影響執行，照實揭露
        self.assertEqual((r['n_both'], r['n_missing'], r['status']), (0, 110, 'ok'))

    def test_second_source_locked_synthetic(self):
        r = F.second_source_locked(self.fx.env(), window=('2026-10-01', '2026-12-04'))
        self.assertEqual(r['EG51D01']['n_both'], 0); self.assertEqual(r['BP01D01']['n_both'], len(LOCK_F3))
        self.assertEqual(r['BP01D01']['status'], 'ok')

    def test_readiness_and_overdue(self):
        fx = self.fx; env = fx.env()
        now = dt.datetime.fromtimestamp(ts(2028, 1, 10), dt.timezone.utc)
        r = F.eval_readiness(env, 'U0', '2027-12-31', now=now)
        self.assertEqual((r['status'], r['oos_end'], r['day20']), ('pending', '2027-12-31', '2028-01-28'))
        late = dt.datetime.fromtimestamp(ts(2028, 1, 31, 9, 0), dt.timezone.utc)
        self.assertTrue(F.eval_readiness(env, 'U0', '2027-12-31', now=late)['status'].startswith('overdue'))
        add_version(fx, 'F1', None, f1_rows('2027-12-31'), '2028-01-03T10:30:00Z', mon='2028-01-03T12:00:00Z')
        self.assertEqual(F.eval_readiness(env, 'U0', '2027-12-31', now=now)['status'], 'ready_fx')
        r = F.eval_readiness(env, 'U1', '2027-12-31', now=late)                   # U1：2027 年份檔無核可版 → 逾期
        self.assertEqual(r['f4_missing_years'], [2027]); self.assertTrue(r['status'].startswith('overdue'))
        # 核可版晚於截止時點（逾期後才取得）不得照用
        self.assertEqual(F.eval_readiness(env, 'U0', '2027-12-31', now=late, cutoff='2028-01-03T11:00:00Z')['status'].startswith('overdue'), True)


# ================================================================ 真實傳輸（本機假伺服器）、日 K 複本指令、實檔解析
class _H(http.server.BaseHTTPRequestHandler):
    seen = []

    def log_message(self, *a):
        pass

    def do_GET(self):
        _H.seen.append((self.path, dict(self.headers)))
        if self.path == '/ok':
            b = body_for('F1', LOCK_F1[:3]); self.send_response(200); self.send_header('Content-Type', 'text/csv')
        elif self.path == '/r307':
            b = b''; self.send_response(307); self.send_header('Location', '/ok')
        elif self.path == '/r429':
            b = b'slow down'; self.send_response(429)
        elif self.path == '/html':
            b = b'<html><body>challenge</body></html>'; self.send_response(200); self.send_header('Content-Type', 'text/html')
        else:
            b = b''; self.send_response(503)
        self.send_header('Set-Cookie', 'k=v'); self.send_header('Content-Length', str(len(b))); self.end_headers()
        self.wfile.write(b)


class TestRealTransportLocal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.HTTPServer(('127.0.0.1', 0), _H)
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True); cls.th.start()
        cls.base = 'http://127.0.0.1:%d' % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close()

    def get(self, path):
        return F.urllib_transport(self.base + path, timeout=5, proxies={})

    def test_statuses_no_redirect_no_cookie(self):
        _H.seen.clear()
        r = self.get('/ok'); self.assertEqual((r['status'], F.classify_response(r)), (200, 'OK'))
        r = self.get('/r307'); self.assertEqual((r['status'], F.classify_response(r)), (307, 'BLOCKED_307'))
        r = self.get('/ok')                                                          # 第二次 /ok：前面 307 沒有被跟隨
        self.assertEqual([p for p, _ in _H.seen], ['/ok', '/r307', '/ok'])
        self.assertEqual(F.classify_response(self.get('/r429')), 'BLOCKED_429')
        self.assertEqual(F.classify_response(self.get('/html')), 'CHALLENGE')
        self.assertEqual(F.classify_response(self.get('/x')), 'HTTP_5XX')
        for _, h in _H.seen:
            self.assertNotIn('Cookie', h); self.assertEqual(h.get('User-Agent'), F.UA)
            self.assertNotIn('Authorization', h)

    def test_connection_refused_is_net_error(self):
        s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
        r = F.urllib_transport('http://127.0.0.1:%d/' % port, timeout=2, proxies={})
        self.assertEqual(F.classify_response(r), 'NET_ERROR')


class TestDailyCopyCommand(unittest.TestCase):
    def test_command_only_not_executed(self):
        calls = []
        orig = subprocess.run, subprocess.Popen, os.system
        subprocess.run = subprocess.Popen = os.system = lambda *a, **k: calls.append(a) or (_ for _ in ()).throw(AssertionError('不得執行'))
        try:
            tsd = tempfile.mkdtemp(prefix='c4a_tsd_')
            c = F.daily_copy_command(tsd)
        finally:
            subprocess.run, subprocess.Popen, os.system = orig
            shutil.rmtree(tsd, ignore_errors=True)
        self.assertEqual(calls, [])
        a = c['argv']
        self.assertEqual(a[1:4], ['-I', '-B', os.path.join(F.ROOT, 'raw/tsd_extra/update_daily.py')])
        self.assertEqual(a[5:], ['--out', os.path.join(F.ROOT, 'agents/c4a/forward/data'), '--only', 'daily'])   # B4（D-106 ⑧）
        self.assertEqual(F.DAILY_DIR_REL, F.DAILY_COPY_OUT_REL + '/daily')
        self.assertEqual(c['env_add'], {'GIT_NO_LAZY_FETCH': '1'})
        self.assertFalse(os.path.exists(os.path.join(F.ROOT, 'agents/c4a/forward/data/daily')))

    def test_refuses_raw_clone(self):
        with self.assertRaisesRegex(F.Refuse, 'raw/'):
            F.daily_copy_command(os.path.join(F.ROOT, 'raw', 'some_clone'))

    def test_cli_prints_only(self):
        out = io.StringIO()
        tsd = tempfile.mkdtemp(prefix='c4a_tsd_'); self.addCleanup(shutil.rmtree, tsd, True)
        with contextlib.redirect_stdout(out):
            rc = F.main(['daily-copy-cmd', '--tsd', tsd])
        self.assertEqual(rc, 0); self.assertIn('--out', out.getvalue()); self.assertIn('不由 c4a_fetch 執行', out.getvalue())


class TestRealLockedParse(unittest.TestCase):
    """m7：1.2 鎖定之 F1～F3（只讀；sha 先核對）只驗表頭與日期欄，且只讀至 2026-11-20（之後之列不拆欄），不建立任何匯率數值。"""
    def test_locked_f1_f3_header_and_dates(self):
        for code in ('F1', 'F2', 'F3'):
            with self.subTest(code=code):
                p = os.path.join(F.ROOT, F.UNITS[code]['locked'])
                self.assertEqual(F.sha256_file(p), F.UNITS[code]['locked_sha'])
                with gzip.open(p, 'rt', encoding='utf-8-sig', newline='') as f:
                    hdr = next(F.csv.reader([f.readline().rstrip('\r\n')]))
                    self.assertEqual(hdr.count(F.UNITS[code]['col']), 1)
                    if code == 'F1':
                        self.assertEqual(hdr, ['日期', 'NTD/USD'])
                    ds = []
                    for ln in f:
                        d0 = ln.split(',', 1)[0].strip().strip('"')
                        if not d0:
                            continue
                        d = F._ymd(d0, code)
                        if d > '2026-11-20':
                            break
                        ds.append(d)
                self.assertGreater(len(ds), 1000)
                self.assertTrue(all(b > a for a, b in zip(ds, ds[1:])))


class TestRealF4HeaderAndOrderB3(unittest.TestCase):
    """B3：par_yield_2007～2026 實檔只讀表頭與 Date 欄（不拆值欄、不輸出任何殖利率）；實檔為新到舊；以實檔表頭＋實檔日期順序＋合成值，
    c4a_fetch.parse_unit 與 c4a_engine.parse_par_yield_csv 皆接受且日期一致。"""
    def test_real_f4_descending_and_parsers_accept(self):
        import c4a_engine as EN
        n_files = 0
        for y in F.F4_LOCKED_YEARS:
            p = os.path.join(F.ROOT, F.F4_LOCKED_DIR, 'par_yield_%d.csv' % y)
            with open(p, encoding='utf-8-sig', newline='') as f:
                hdr_line = f.readline().rstrip('\r\n')
                dates = [ln.split(',', 1)[0].strip() for ln in f if ln.strip()]
            hdr = [h.strip() for h in next(F.csv.reader([hdr_line]))]
            self.assertEqual(hdr[0], 'Date'); self.assertEqual(hdr.count('3 Mo'), 1)
            iso = [F._us_date(d, 'F4') for d in dates]
            self.assertTrue(all(b < a for a, b in zip(iso, iso[1:])), y)                  # 實檔新到舊
            body = (hdr_line + '\n' + ''.join('%s%s\n' % (d, ',1.00' * (len(hdr) - 1)) for d in dates)).encode('utf-8')
            pf = F.parse_unit('F4', body)
            self.assertEqual([d for d, _ in pf['rows']], sorted(iso))
            self.assertEqual((pf['first_date'], pf['last_date'], pf['n_rows']), (min(iso), max(iso), len(iso)))
            pe = EN.parse_par_yield_csv(body)
            self.assertEqual(list(pe.index.strftime('%Y-%m-%d')), sorted(iso))
            n_files += 1
        self.assertEqual(n_files, 20)


if __name__ == '__main__':
    unittest.main()
