#!/usr/bin/env python3
"""c4a_fetch.py 合成測試（PREREG v1.7 13.3 抓取程式各項；FIX_P8：PREREG v1.12 CHANGES 第三節 P1、P2、P5～P12 與 D-116 ①②；1.4、1.2(c)、12.1；D-104 ③、D-105 ⑨、D-106、D-107 B2～B5、m4、m5、m7、m8、n2、n6、n9）。
全部用合成資料：合成鎖定檔、合成 DECISIONS／核准檔／pin／MON 簽核清單、合成休市日檔、假傳輸（不連網）；另有一項以本機假伺服器（127.0.0.1）測真實傳輸函式。
所有寫入都在系統暫存目錄內的測試 root；不寫 repo、不寫 raw/。測試期間 socket 只准連 loopback，其他連線一律 AssertionError。
唯讀的真實檔：核准必列九檔（含 PREREG、SRC_NAMING_15_1_0.txt）（複製到測試 root 算 sha）；1.2 鎖定之 F1～F3 匯率檔與 par_yield_2007～2026（只讀表頭與日期欄，m7／B3：
不拆值欄、不建立任何匯率或殖利率數值；F1～F3 只讀至 2026-11-20）；governance/DECISIONS.md（B2：只判定 OWNER-APPROVAL 是否成立）；
raw/tsd_extra/update_daily.py（只算 sha，不執行）。
python3 -I -B agents/c4a/forward/tools/test_c4a_fetch.py
"""
import contextlib, datetime as dt, gzip, hashlib, http.server, io, json, os, shutil, socket, subprocess, sys, tempfile, threading, unittest
import unittest.mock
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


def cfg_sha(spec):
    return hashlib.sha256((json.dumps({'treasury_enabled': spec == 'U1'}) + '\n').encode()).hexdigest()


def tf_line(spec='U1', date='2027-01-28', did='D-310', body=None):
    """P1／P2（4.0 (iv)）：議題欄以「C4-A 定版列」起首；含 PREREG sha256 全長、config.json sha256 與「美元腿：U0／U1」恰一次。"""
    if body is None:
        body = 'PREREG sha256 %s；config.json sha256 %s；美元腿：%s' % (F.PREREG_SHA256, cfg_sha(spec), spec)
    return '| %s | %s | C4-A 定版列 | MON-C4A-F0 | %s | 總監 |' % (date, did, body)


def appr_line(pin, pin_sha, date='2027-01-20', did='D-300', topic='C4-A 核准 CODE_C4A.sha256', extra=''):
    """13.3 一般核定列（議題欄前綴）；topic／extra 可改作其他類別。"""
    return '| %s | %s | %s | MON | 核准 CODE_C4A.sha256 %s；approval_pin %s%s | 總監 |' % (date, did, topic, pin, pin_sha, extra)


class Fx:
    """測試 root（系統暫存目錄內）：合成鎖定檔、休市日檔、必列九檔（含 PREREG、SRC_NAMING_15_1_0.txt） 複本、config、核准檔、pin、DECISIONS（po＝True 時另含 OWNER-APPROVAL 列與定版列）。"""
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
        self.pin, self.pin_sha = pin, hashlib.sha256(pb).hexdigest()
        rows = self.dec_rows + [appr_line(pin, self.pin_sha)] + list(self.post_rows) + list(extra_rows)
        self.write_decisions(rows)
        return pin, self.pin_sha

    def write_decisions(self, rows):
        with open(self.P(F.DECISIONS_REL), 'w', encoding='utf-8') as f:
            f.write('# DECISIONS（合成）\n\n| 日期 | 編號 | 議題 | 各方意見 | 裁決 | 決定者 |\n|---|---|---|---|---|---|\n' + '\n'.join(rows) + '\n')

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
        for miss in (F.E50_REL, F.ENGINE_REL, 'agents/c4a/forward/tools/test_c4a_fetch.py'):  # n9：必列九檔缺一即拒跑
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
            'tf_row_states_u0': ([PO_OK], [tf_line('U0', body='PREREG sha256 %s；config.json sha256 %s；美元腿：U0' % (F.PREREG_SHA256, cfg_sha('U1')))]),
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


# ================================================================ FIX_P8：PREREG v1.12 CHANGES 第三節 P1、P2、P5～P12 與 D-116 ①②
RPT = 'agents/c4a/MON_AUDIT_FIX1.txt'


def rv_line(did, date, topic='C4-A 撤銷 CODE_C4A.sha256', ruling='暫停程式核准'):
    return '| %s | %s | %s | MON | %s | 總監 |' % (date, did, topic, ruling)


class GateBase(unittest.TestCase):
    """正式模式閘門之合成情境：在測試 root 內以 F.gate_verify(root, MODE_PROD, FETCH_REL, <root 內之 c4a_fetch.py 複本>) 核對
    （純函式；不讀真實 DECISIONS、不連網、不抓資料）。各列日期：一般核定列 01-20、定版列 01-28、其後 02-xx。"""
    spec = 'U0'

    def setUp(self):
        self.fx = Fx(spec=self.spec)
        self.pin, self.ps = self.fx.approve()
        with open(self.fx.P(RPT), 'w', encoding='utf-8') as f:
            f.write('MON-C4A-FIX1：只修正錯誤、未改規則或數字（合成）\n')
        self.rpt12 = F.sha256_file(self.fx.P(RPT))[:12]

    def tearDown(self):
        self.fx.close()

    def A(self, did='D-300', date='2027-01-20', pin=None, ps=None, topic='C4-A 核准 CODE_C4A.sha256', extra=''):
        return appr_line(pin or self.pin, ps or self.ps, date=date, did=did, topic=topic, extra=extra)

    def PF(self, did='D-320', date='2027-02-10', pin=None, ps=None, rpt=RPT, pre=None, tail='只修正錯誤，不改規則、門檻或數字'):
        return appr_line(pin or self.pin, ps or self.ps, date=date, did=did, topic='C4-A 定版後修正核准 CODE_C4A.sha256',
                         extra='；MON 報告 %s sha256 %s；%s' % (rpt, pre or self.rpt12, tail))

    def RS(self, did='D-330', date='2027-02-20', pin=None, ref='D-300'):
        return self.PF(did=did, date=date, pin=pin, tail='無程式差異，恢復執行，核准檔內容與 %s 相同' % ref)

    def TF(self, **k):
        k.setdefault('spec', self.spec)
        return tf_line(**k)

    def prod(self, rows):
        self.fx.write_decisions(rows)
        return F.gate_verify(self.fx.T, F.MODE_PROD, F.FETCH_REL, self.fx.P(F.FETCH_REL))

    def prod_full(self, rows):
        ap = self.prod(rows)
        sg = F.spec_gate(self.fx.T, F.MODE_PROD, ap['listed'])
        return ap, sg

    def refused(self, rows, rx, full=False):
        with self.assertRaisesRegex(F.Refuse, rx):
            (self.prod_full if full else self.prod)(rows)


class TestP1P2TfRow(GateBase):
    """P1（tf_row 規格只認「美元腿：U0／U1」、定版列加嚴）與 P2（T_F 列＝議題欄以「C4-A 定版列」起首且含 PREREG_SHA256；兩列以上拒跑）。"""
    def test_p1_usd_leg_u0_with_config_u0_ok(self):
        ap, sg = self.prod_full([self.A(), self.TF()])
        self.assertEqual(sg['spec'], 'U0'); self.assertEqual(sg['tf'], 'D-310')
        self.assertEqual((ap['decisions_row'], ap['approval_class']), ('D-300', F.CLS_GENERAL))
        tf = F.tf_row(self.fx.P(F.DECISIONS_REL))
        self.assertEqual((tf['spec_stated'], tf['config_sha'], tf['problems']), ('U0', cfg_sha('U0'), []))

    def test_p1_usd_leg_u1_with_config_u0_refused(self):
        body = 'PREREG sha256 %s；config.json sha256 %s；美元腿：U1' % (F.PREREG_SHA256, cfg_sha('U0'))
        self.refused([self.A(), self.TF(body=body)], '不一致', full=True)

    def test_p1_only_cai_u0_refused_in_production(self):
        body = 'PREREG sha256 %s；config.json sha256 %s；採 U0' % (F.PREREG_SHA256, cfg_sha('U0'))
        self.refused([self.A(), self.TF(body=body)], '美元腿', full=True)
        body2 = 'PREREG sha256 %s；config.json sha256 %s；美元腿：U0；採 U0' % (F.PREREG_SHA256, cfg_sha('U0'))
        self.refused([self.A(), self.TF(body=body2)], '採 U0', full=True)

    def test_p1_both_or_repeated_or_halfwidth_refused(self):
        for leg in ('美元腿：U0；美元腿：U1', '美元腿：U0；美元腿：U0', '美元腿:U0', '美元腿：U0（美元腿不計息）'):
            with self.subTest(leg=leg):
                body = 'PREREG sha256 %s；config.json sha256 %s；%s' % (F.PREREG_SHA256, cfg_sha('U0'), leg)
                self.refused([self.A(), self.TF(body=body)], '美元腿', full=True)

    def test_p1_tf_row_negation_code_mention_refused(self):
        base = 'PREREG sha256 %s；config.json sha256 %s；美元腿：U0' % (F.PREREG_SHA256, cfg_sha('U0'))
        for add, rx in (('；產品擁有者尚未回覆', '否定詞'), ('；查無核准', '否定詞'), ('；見 CODE_C4A.sha256', 'CODE_C4A')):
            with self.subTest(add=add):
                rx2 = rx if 'CODE' not in add else '提到 CODE_C4A.sha256'                 # 提及 CODE_C4A.sha256 之定版列在核定列之後 → D-116 ① 先擋
                self.refused([self.A(), self.TF(body=base + add)], rx2, full=True)
        self.fx.write_decisions([self.A(), self.TF(body=base + '；見 CODE_C4A.sha256')])
        self.assertIn('提及 CODE_C4A.sha256', F.tf_row(self.fx.P(F.DECISIONS_REL))['problems'])
        # 測試模式：定版列存在即同樣核對（不比現行寬）
        self.fx.write_decisions([self.A(), self.TF(body=base + '；尚未')])
        with self.assertRaisesRegex(F.Refuse, '否定詞'):
            F.run(self.fx.env())

    def test_p1_tf_config_sha_mismatch_refused(self):
        body = 'PREREG sha256 %s；config.json sha256 %s；美元腿：U0' % (F.PREREG_SHA256, '0' * 64)
        self.refused([self.A(), self.TF(body=body)], 'config.json sha256', full=True)
        body2 = 'PREREG sha256 %s；美元腿：U0' % F.PREREG_SHA256                        # 未記 config.json sha
        self.refused([self.A(), self.TF(body=body2)], 'config.json sha256', full=True)
        with self.assertRaisesRegex(F.Refuse, 'config.json sha256'):                    # 定版列 sha 與實檔相符但核准檔所列不符
            self.fx.write_decisions([self.A(), self.TF()])
            F.spec_gate(self.fx.T, F.MODE_PROD, dict(F.parse_approval_file(open(self.fx.P(F.APPROVAL_REL), 'rb').read()), **{F.CONFIG_REL: '1' * 64}))

    def test_p2_topic_must_start_with_tf_prefix(self):
        bad = '| 2027-01-28 | D-310 | C4-A 定版 | MON-C4A-F0 | PREREG sha256 %s；config.json sha256 %s；美元腿：U0 | 總監 |' % (F.PREREG_SHA256, cfg_sha('U0'))
        self.fx.write_decisions([self.A(), bad])
        with self.assertRaisesRegex(F.Refuse, 'B1'):                                    # 議題不符、含全長 sha → 不算 T_F；D-118 ①（B1）起即拒跑
            F.tf_row(self.fx.P(F.DECISIONS_REL))
        self.refused([self.A(), bad], 'B1')
        prefixed_in_other_col = '| 2027-01-28 | D-310 | x | C4-A 定版列 | PREREG sha256 %s；美元腿：U0 | 總監 |' % F.PREREG_SHA256
        self.fx.write_decisions([self.A(), prefixed_in_other_col])
        with self.assertRaisesRegex(F.Refuse, 'B1'):
            F.tf_row(self.fx.P(F.DECISIONS_REL))
        no_sha = '| 2027-01-28 | D-310 | C4-A 定版 | MON-C4A-F0 | 美元腿：U0 | 總監 |'                 # 不含全長 sha → 不算 T_F、不觸發 B1
        self.fx.write_decisions([self.A(), no_sha])
        self.assertIsNone(F.tf_row(self.fx.P(F.DECISIONS_REL)))

    def test_p2_two_tf_prefixed_rows_refused(self):
        other = '| 2027-01-27 | D-309 | C4-A 定版列（預告） | MON | 明日寫定版列 | 總監 |'            # 不含 sha 亦計
        for rows in ([self.A(), other, self.TF()], [self.A(), self.TF(), self.TF(did='D-311', date='2027-01-29')]):
            with self.subTest(n=len(rows)):
                self.refused(rows, '2 列')
                self.fx.write_decisions(rows)
                with self.assertRaisesRegex(F.Refuse, '2 列'):
                    F.run(self.fx.env())                                                 # 測試模式亦拒跑
        esc = '| 2027-01-28 | D-310 | C4-A 定版列 \\| x | MON | PREREG sha256 %s | 總監 |' % F.PREREG_SHA256
        self.refused([self.A(), esc], '跳脫')


class TestP5SpecGateMode(GateBase):
    """P5（m10）：spec_gate(root, mode)；正式模式要求定版列存在且所寫規格與 config 一致；測試模式維持（定版列不強制）。三處呼叫點傳 mode。"""
    def test_fetch_production_without_tf_refused(self):
        self.fx.write_decisions([self.A()])
        listed = F.parse_approval_file(open(self.fx.P(F.APPROVAL_REL), 'rb').read())
        with self.assertRaisesRegex(F.Refuse, '定版列'):
            F.spec_gate(self.fx.T, F.MODE_PROD, listed)
        with self.assertRaisesRegex(F.Refuse, '核准檔所列'):
            F.spec_gate(self.fx.T, F.MODE_PROD)                                            # 正式模式不給 listed 亦拒跑
        self.assertEqual(F.spec_gate(self.fx.T, F.MODE_TEST, listed)['spec'], 'U0')          # 測試模式維持
        self.refused([self.A()], '定版列')                                                  # gate_verify 正式模式亦要求
        with self.assertRaises(F.Refuse):
            F.spec_gate(self.fx.T, 'other', listed)

    def test_fetch_startup_passes_env_mode(self):
        seen = []
        orig = F.spec_gate
        def spy(root, mode, listed=None):
            seen.append(mode); return orig(root, mode, listed)
        with unittest.mock.patch.object(F, 'spec_gate', spy):
            F.startup(self.fx.env())
        self.assertEqual(seen, [F.MODE_TEST])


class TestP6OwnerApproval(GateBase):
    """P6（D-112 ①、D-115 ③）：owner_approval 撤銷從嚴與日期錯置拒跑；spec_gate 在 U0／U1 下都呼叫。"""
    def owner(self, d, revoke=False):
        return '| OWNER-APPROVAL | %s | C4-A | 產品擁有者核准美國財政部殖利率為本題可用來源 | 產品擁有者%s |' % (d, ' 撤銷' if revoke else '')

    def oa(self, pre, tf_date='2027-01-28'):
        self.fx.write_decisions(list(pre) + [self.A(), self.TF(spec='U1', date=tf_date)])
        return F.owner_approval(self.fx.P(F.DECISIONS_REL))

    def test_approval_cases(self):
        self.assertTrue(self.oa([self.owner('2027-01-27')])['approved'])                             # 定版前一日核准 → 成立
        self.assertFalse(self.oa([self.owner('2027-01-27'), self.owner('2027-01-28', True)])['approved'])   # 撤銷與定版同日 → 未核准
        self.assertFalse(self.oa([self.owner('2027-01-10'), self.owner('2027-01-12', True)])['approved'])   # 皆早於定版日 → 未核准
        self.assertFalse(self.oa([self.owner('2027-01-28')])['approved'])                             # 與定版同日之核准 → 不算
        self.assertFalse(self.oa([self.owner('2027-01-27', True)])['approved'])

    def test_misordered_rows_refused_regardless_of_config(self):
        cases = {'revoke_dated_after_tf_placed_before': [self.owner('2027-01-10'), self.owner('2027-01-29', True)],
                 'approval_dated_after_tf_placed_before': [self.owner('2027-01-29')],
                 'earlier_dated_approval_after_revoke': [self.owner('2027-01-12', True), self.owner('2027-01-10')]}
        for name, pre in cases.items():
            for spec in ('U0', 'U1'):
                with self.subTest(case=name, spec=spec):
                    self.fx.write_config({'treasury_enabled': spec == 'U1'})
                    self.fx.dec_rows, self.fx.post_rows = list(pre), [tf_line(spec)]
                    self.fx.approve()
                    with self.assertRaisesRegex(F.Refuse, 'OWNER-APPROVAL 列'):
                        F.run(self.fx.env())                                              # 測試模式
                    with self.assertRaisesRegex(F.Refuse, 'OWNER-APPROVAL 列'):
                        self.prod_full(list(pre) + [self.A(pin=self.fx.pin, ps=self.fx.pin_sha), tf_line(spec)])
        self.fx.write_decisions([self.owner('2027-01-12', True), self.owner('2027-01-10')])           # 無 T_F 時全部列皆核對
        with self.assertRaisesRegex(F.Refuse, '不遞減'):
            F.owner_approval(self.fx.P(F.DECISIONS_REL))

    def test_u0_malformed_owner_row_refused(self):
        """MON_AUDIT_P8R2 m4（從嚴）：U0 下格式不符之 OWNER-APPROVAL 列亦拒跑。"""
        self.fx.dec_rows = ['| OWNER-APPROVAL | 2027/01/10 | C4-A | 產品擁有者核准美國財政部殖利率為本題可用來源 | 產品擁有者 |']
        self.fx.approve()
        with self.assertRaisesRegex(F.Refuse, '格式不符'):
            F.run(self.fx.env())

    def test_owner_rows_after_tf_ignored_for_order(self):
        rows = [self.owner('2027-01-10'), self.A(), self.TF(spec='U1'), self.owner('2027-01-05', True)]
        self.fx.write_decisions(rows)
        self.assertTrue(F.owner_approval(self.fx.P(F.DECISIONS_REL))['approved'])               # T_F 後之列不影響（4.0）


class TestP7toP10Decisions(GateBase):
    """P7～P10（D-112 ③、D-113 ①、D-114 ①②、D-115 ①）與 D-116 ①②：核定列前綴分類、位置、定版後修正、撤銷、恢復。編號對應 P10 (1)～(15)、m2 (16)(17)、n3。"""
    def test_01_general_before_tf_ok(self):
        ap = self.prod([self.A(), self.TF()])
        self.assertEqual((ap['decisions_row'], ap['approval_class']), ('D-300', F.CLS_GENERAL))

    def test_02_general_after_tf_refused(self):
        self.refused([self.TF(), self.A(date='2027-02-01')], '位置不符')

    def test_03_postfix_after_tf_with_report_ok(self):
        ap = self.prod([self.A(pin='c' * 64), self.TF(), self.PF()])
        self.assertEqual((ap['decisions_row'], ap['approval_class']), ('D-320', F.CLS_POSTFIX))
        self.assertEqual(F.gate_check_decisions(self.fx.P(F.DECISIONS_REL), self.pin, self.ps, F.MODE_TEST,
                                                F.tf_row(self.fx.P(F.DECISIONS_REL)))['cls'], F.CLS_POSTFIX)

    def test_04_postfix_before_tf_refused(self):
        self.refused([self.PF(date='2027-01-21'), self.TF()], '位置不符')

    def test_05_report_prefix_mismatch_or_missing_refused(self):
        self.refused([self.A(pin='c' * 64), self.TF(), self.PF(pre='0' * 12)], 'sha256 開頭')
        self.refused([self.A(pin='c' * 64), self.TF(), self.PF(rpt='agents/c4a/MON_AUDIT_NO_SUCH.txt')], '不存在')
        no_report = appr_line(self.pin, self.ps, date='2027-02-10', did='D-320', topic='C4-A 定版後修正核准 CODE_C4A.sha256')
        self.refused([self.A(pin='c' * 64), self.TF(), no_report], 'MON 報告')
        link = self.fx.P('agents/c4a/MON_AUDIT_LINK.txt'); os.symlink(self.fx.P(RPT), link)
        self.refused([self.A(pin='c' * 64), self.TF(), self.PF(rpt='agents/c4a/MON_AUDIT_LINK.txt')], '符號連結')
        self.refused([self.A(pin='c' * 64), self.TF(), self.PF(rpt='agents/c4a/forward/x.txt')], 'MON 報告')   # 只認 agents/c4a/ 下

    def test_06_revoke_row_after_valid_row_refused(self):
        self.refused([self.A(), self.TF(), rv_line('D-321', '2027-02-11')], '撤銷列')
        self.refused([self.A(), rv_line('D-301', '2027-01-21'), self.TF()], '撤銷列')

    def test_07_other_column_mentions_before_r_do_not_matter(self):
        note = '| 2027-01-19 | D-299 | C4-A 稽核 | MON | 產生 CODE_C4A.sha256 之前置作業完成 | 總監 |'
        ap = self.prod([note, self.A(), self.TF()])
        self.assertEqual(ap['decisions_row'], 'D-300')

    def test_08_postfix_approval_file_config_u1_refused(self):
        self.fx.write_config({'treasury_enabled': True})
        pin, ps = self.fx.approve()
        self.refused([self.A(pin='c' * 64), self.TF(spec='U0', body='PREREG sha256 %s；config.json sha256 %s；美元腿：U0'
                                                     % (F.PREREG_SHA256, cfg_sha('U0'))), self.PF(pin=pin, ps=ps)], 'config.json')

    def test_09_postfix_without_tf_refused(self):
        self.refused([self.A(pin='c' * 64), self.PF()], '定版列')

    def test_10_other_prefix_last_row_refused(self):
        for topic in ('C4-A 暫停 CODE_C4A.sha256', 'C4-A MON 核准 CODE_C4A.sha256', 'C4-B 核准 CODE_C4A.sha256', '核准 CODE_C4A.sha256'):
            with self.subTest(topic=topic):
                self.refused([self.A(), self.TF(), self.A(did='D-321', date='2027-02-11', topic=topic)], 'D-321')

    def test_11_escaped_pipe_in_topic_not_recognized(self):
        esc = self.A(topic='C4-A 核准 CODE_C4A.sha256 \\| x')
        self.assertIsNone(F.decision_topic(esc))
        self.refused([esc, self.TF()], '沒有任何議題欄')
        self.refused([self.A(), esc.replace('D-300', 'D-301'), self.TF()], 'D-301')             # 在有效列之後 → D-116 ① 拒跑
        self.fx.write_decisions([esc])
        with self.assertRaisesRegex(F.Refuse, '沒有任何議題欄'):
            F.run(self.fx.env())

    def test_12_restore_after_revoke_ok(self):
        ap = self.prod([self.A(), self.TF(), rv_line('D-321', '2027-02-11'), self.RS()])
        self.assertEqual((ap['decisions_row'], ap['approval_class']), ('D-330', F.CLS_RESTORE))
        info = F.gate_check_decisions(self.fx.P(F.DECISIONS_REL), self.pin, self.ps, F.MODE_PROD, F.tf_row(self.fx.P(F.DECISIONS_REL)))
        self.assertEqual(info['restore'], dict(revoke_row='D-321', restored_row='D-300'))
        ap = self.prod([self.A(pin='c' * 64), self.TF(), self.PF(), rv_line('D-321', '2027-02-11'), self.RS(ref='D-320')])
        self.assertEqual(ap['approval_class'], F.CLS_RESTORE)                                   # 恢復到定版後修正核准列之 pin

    def test_13_restore_pin_differs_refused(self):
        self.refused([self.A(pin='c' * 64), self.TF(), rv_line('D-321', '2027-02-11'), self.RS()], 'pin')

    def test_14_restore_without_revoke_refused(self):
        self.refused([self.A(), self.TF(), self.RS()], '之前無撤銷列')

    def test_15_restore_written_with_revoke_word_refused(self):
        rs = self.PF(did='D-330', date='2027-02-20', tail='恢復撤銷前之核准，無程式差異')
        self.refused([self.A(), self.TF(), rv_line('D-321', '2027-02-11'), rs], '撤銷列')

    def test_16_restore_to_pin_before_earlier_revoke_refused(self):
        """D-116 ②（m2）：兩次撤銷之間有一次定版後修正，恢復列 pin 等於第一次撤銷前之 pin → 拒跑。"""
        rows = [self.A(), self.TF(), rv_line('D-321', '2027-02-11'), self.PF(did='D-322', date='2027-02-12', pin='c' * 64),
                rv_line('D-323', '2027-02-13'), self.RS()]
        self.refused(rows, 'pin')

    def test_17_two_consecutive_revokes_then_restore_ok(self):
        ap = self.prod([self.A(), self.TF(), rv_line('D-321', '2027-02-11'), rv_line('D-322', '2027-02-12'), self.RS()])
        self.assertEqual(ap['approval_class'], F.CLS_RESTORE)

    def test_n3_revoke_before_tf_then_general_ok_and_restore_after_tf_refused(self):
        ap = self.prod([self.A(did='D-298', date='2027-01-18'), rv_line('D-299', '2027-01-19'), self.A(), self.TF()])
        self.assertEqual((ap['decisions_row'], ap['approval_class']), ('D-300', F.CLS_GENERAL))
        self.refused([self.A(), rv_line('D-301', '2027-01-21'), self.TF(), self.RS()], '不在定版列之後')

    def test_restore_extra_code_row_between_refused(self):
        rows = [self.A(), self.TF(), rv_line('D-321', '2027-02-11'),
                self.A(did='D-322', date='2027-02-12', topic='C4-A 說明 CODE_C4A.sha256', pin='c' * 64), self.RS()]
        self.refused(rows, '之間另有')

    def test_restore_base_row_invalid_refused(self):
        bad_base = self.A(extra='；不予核准')                                                    # 撤銷前最後一個核定列本身無效（取嚴，不再往前找）
        self.refused([self.A(did='D-298', date='2027-01-18'), bad_base, self.TF(), rv_line('D-321', '2027-02-11'), self.RS()],
                     '不是有效核定列')

    def test_d116_1_revoke_word_in_ruling_column(self):
        """D-116 ①（m5 採（乙））：議題欄或裁決欄含「撤銷」且同列含 CODE_C4A.sha256 → 撤銷列；R 之後任何欄提到 CODE_C4A.sha256 → 拒跑。"""
        ruling_revoke = '| 2027-02-11 | D-321 | C4-A 程式 | MON | 撤銷 CODE_C4A.sha256 之核准 | 總監 |'
        self.assertTrue(F.is_revocation_row(ruling_revoke))
        self.refused([self.A(), self.TF(), ruling_revoke], 'D-321')
        pause = '| 2027-02-11 | D-321 | C4-A 程式 | MON | 暫停 CODE_C4A.sha256 | 總監 |'            # 非「撤銷」字樣，仍因 (乙) 拒跑
        self.refused([self.A(), self.TF(), pause], 'D-321')
        topic_revoke = self.A(did='D-321', date='2027-02-11', topic='C4-A 核准 CODE_C4A.sha256（撤銷）')
        self.refused([self.A(), self.TF(), topic_revoke], '撤銷列')
        ap = self.prod([self.A(), self.TF(), ruling_revoke, self.RS()])                          # 裁決欄撤銷列亦可作為恢復之撤銷列 X
        self.assertEqual(ap['approval_class'], F.CLS_RESTORE)
        self.fx.write_decisions([self.A(), ruling_revoke])                                       # 測試模式亦同
        with self.assertRaisesRegex(F.Refuse, 'D-321'):
            F.run(self.fx.env())

    def test_test_mode_classifies_but_no_position_check(self):
        self.fx.write_decisions([self.TF(), self.A(date='2027-02-01')])                          # 一般核定列在定版列之後：測試模式不核位置
        rc, info = F.run(self.fx.env())
        self.assertEqual(rc, 0, info)
        self.fx.write_decisions([self.A(topic='C4-A 暫停 CODE_C4A.sha256')])                     # 但仍做 P7 分類
        with self.assertRaisesRegex(F.Refuse, 'D-300'):
            F.run(self.fx.env())


class TestP12SrcNaming(GateBase):
    """P12（D-115 ②）：SRC_NAMING_15_1_0.txt 實際 sha 與核准檔該行皆須＝常數 SRC_NAMING_SHA256。"""
    def test_constant_matches_repo_file(self):
        self.assertEqual(F.SRC_NAMING_SHA256, '5efcc27e7f20e16c916b6218adf91434f6426b60a359aa9ef45e83b382480732')
        self.assertEqual(F.sha256_file(os.path.join(F.ROOT, F.SRC_NAMING_REL)), F.SRC_NAMING_SHA256)
        self.assertIn(F.SRC_NAMING_REL, F.REQUIRED_LISTED); self.assertIn(F.PREREG_REL, F.REQUIRED_LISTED)
        self.assertEqual(len(F.REQUIRED_LISTED), 9); self.assertEqual(list(F.REQUIRED_LISTED), sorted(F.REQUIRED_LISTED))

    def test_positive_control_runs(self):
        rc, info = F.run(self.fx.env())
        self.assertEqual(rc, 0, info)
        self.assertEqual(self.prod([self.A(), self.TF()])['src_naming_sha256'], F.SRC_NAMING_SHA256)

    def test_file_one_bit_changed_refused(self):
        p = self.fx.P(F.SRC_NAMING_REL)
        b = bytearray(open(p, 'rb').read()); b[10] ^= 1
        with open(p, 'wb') as f:
            f.write(bytes(b))
        self.fx.approve()                                                                         # 即使重新核准（核准檔列改後 sha）
        with self.assertRaisesRegex(F.Refuse, 'SRC_NAMING'):
            F.run(self.fx.env())
        self.assertEqual(self.fx.tr.calls, [])

    def test_approval_line_differs_from_constant_refused(self):
        listed = F.parse_approval_file(open(self.fx.P(F.APPROVAL_REL), 'rb').read())
        self.assertEqual(F.gate_check_src_naming(self.fx.T, listed), F.SRC_NAMING_SHA256)
        with self.assertRaisesRegex(F.Refuse, '核准檔 .*SRC_NAMING'):
            F.gate_check_src_naming(self.fx.T, dict(listed, **{F.SRC_NAMING_REL: '0' * 64}))
        with unittest.mock.patch.object(F, 'SRC_NAMING_SHA256', '0' * 64):
            with self.assertRaisesRegex(F.Refuse, 'SRC_NAMING'):
                F.run(self.fx.env())

    def test_missing_from_approval_file_refused(self):
        self.fx.approve(files=[r for r in F.REQUIRED_LISTED if r != F.SRC_NAMING_REL])
        with self.assertRaisesRegex(F.Refuse, '未列'):
            F.run(self.fx.env())

    def test_postfix_requires_listed_lines(self):
        listed = F.parse_approval_file(open(self.fx.P(F.APPROVAL_REL), 'rb').read())
        self.fx.write_decisions([self.A(pin='c' * 64), self.TF(), self.PF()])
        tf = F.tf_row(self.fx.P(F.DECISIONS_REL))
        info = F.gate_check_decisions(self.fx.P(F.DECISIONS_REL), self.pin, self.ps, F.MODE_PROD, tf)
        self.assertTrue(F.gate_check_postfix(self.fx.T, info, listed, tf))
        for rel in (F.PREREG_REL, F.SRC_NAMING_REL, F.CONFIG_REL):
            with self.subTest(rel=rel):
                with self.assertRaises(F.Refuse):
                    F.gate_check_postfix(self.fx.T, info, dict(listed, **{rel: '0' * 64}), tf)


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


class TestM9VersionSelection(Base):
    """m9（MON_AUDIT_B2；D-117 ①）：版本選取與涵蓋只依已簽 mon_ok 列本身；fetch 列 out_path 唯一、檔名時戳＝request_utc；
    eval_readiness 之末日由核可檔重算；mon_check 不核可 approval_mode／code_sha256／config_sha256 與現行不符之列。"""
    def forged(self, rel, **over):
        r = [x for x in self.fx.manifest() if x['row_type'] == 'fetch' and x['out_path'] == rel][0]
        row = {k: v for k, v in r.items() if k in F.MANIFEST_COLS and k != 'prev_sha256'}
        row.update(over)
        return row

    def test_g_forged_late_row_to_signed_file(self):
        fx = self.fx; env = fx.env()
        v1 = add_version(fx, 'F1', None, f1_rows('2027-03-03'), '2027-03-03T10:30:00Z', mon='2027-03-04T01:00:00Z')
        rows0 = fx.manifest()
        forged = self.forged(v1, request_utc='2027-12-31T10:30:00Z', last_date='2028-01-31')
        # 不經 read_manifest 之記憶體列表：選版與涵蓋不受影響
        rows_mem = rows0 + [dict(forged, _end=0)]
        self.assertEqual(F.choose_version(rows_mem, 'F1', None, '2028-01-10T00:00:00Z')['request_utc'], '2027-03-03T10:30:00Z')
        now = dt.datetime.fromtimestamp(ts(2028, 1, 10), dt.timezone.utc)
        self.assertEqual(F.eval_readiness(env, 'U0', '2027-12-31', now=now, rows=rows_mem)['status'], 'pending')
        # 整鏈追加（有寫權者）→ read_manifest 拒跑（out_path 重複）
        self.append_raw(forged)
        with self.assertRaisesRegex(F.Refuse, 'out_path 與前列重複'):
            fx.manifest()

    def append_raw(self, row):
        """模擬有 MANIFEST 寫權者正確重算雜湊鏈後追加一列（繞過 append_manifest 之既有內容核對）。"""
        p = self.fx.P(F.MANIFEST_REL)
        full = {k: '' for k in F.MANIFEST_COLS}
        full.update({k: str(v) for k, v in row.items()})
        full['prev_sha256'] = F.sha256_file(p)
        buf = io.StringIO(); csv_w = __import__('csv').writer(buf, lineterminator='\n')
        csv_w.writerow([full[k] for k in F.MANIFEST_COLS])
        with open(p, 'a', encoding='utf-8', newline='') as f:
            f.write(buf.getvalue())

    def test_h_copy_of_old_version_with_later_request(self):
        fx = self.fx
        v1 = add_version(fx, 'F1', None, f1_rows('2027-03-03'), '2027-03-03T10:30:00Z', mon='2027-03-04T01:00:00Z')
        v2 = add_version(fx, 'F1', None, f1_rows('2027-04-05'), '2027-04-05T10:30:00Z', mon='2027-04-06T01:00:00Z')
        rows0 = fx.manifest()
        forged = self.forged(v1, request_utc='2027-04-06T10:30:00Z')
        rows_mem = rows0 + [dict(forged, _end=0)]
        self.assertEqual(F.choose_version(rows_mem, 'F1', None, '2027-05-01T00:00:00Z')['out_path'], v2)   # 仍選 v2
        self.append_raw(forged)
        with self.assertRaisesRegex(F.Refuse, 'out_path 與前列重複'):
            fx.manifest()

    def test_forged_row_to_new_name_not_signed_not_used(self):
        fx = self.fx
        v1 = add_version(fx, 'F1', None, f1_rows('2027-03-03'), '2027-03-03T10:30:00Z', mon='2027-03-04T01:00:00Z')
        rel = 'agents/c4a/forward/data/F1/20271231T103000Z_FTDOpenData015.csv'
        shutil.copyfile(fx.P(v1), fx.P(rel))
        self.append_raw(self.forged(v1, request_utc='2027-12-31T10:30:00Z', out_path=rel, last_date='2028-01-31'))
        ch = F.choose_version(fx.manifest(), 'F1', None, '2028-01-10T00:00:00Z')
        self.assertEqual((ch['out_path'], ch['last_date']), (v1, '2027-03-03'))

    def test_out_path_timestamp_or_dir_mismatch_refused(self):
        fx = self.fx; env = fx.env()
        add_version(fx, 'F1', None, f1_rows('2027-03-03'), '2027-03-03T10:30:00Z')
        r = self.forged([x for x in fx.manifest()][0]['out_path'], request_utc='2027-03-03T10:30:01Z')
        self.append_raw(dict(r, out_path=r['out_path'].replace('20270303T103000Z', '20270303T103002Z')))
        with self.assertRaisesRegex(F.Refuse, '時戳'):
            fx.manifest()
        self.addCleanup(fx.close)                                                       # 原測試 root 亦清除
        fx2 = Fx(); self.addCleanup(fx2.close)
        self.fx = fx2
        add_version(fx2, 'F1', None, f1_rows('2027-03-03'), '2027-03-03T10:30:00Z')
        r2 = self.forged(fx2.manifest()[0]['out_path'])
        self.append_raw(dict(r2, request_utc='2027-03-05T10:30:00Z', out_path='agents/c4a/forward/data/F2/20270305T103000Z_FTDOpenData015.csv'))
        with self.assertRaisesRegex(F.Refuse, '時戳或路徑'):
            fx2.manifest()

    def test_readiness_last_date_recomputed_from_file(self):
        fx = self.fx; env = fx.env()
        add_version(fx, 'F1', None, f1_rows('2027-03-03'), '2027-03-03T10:30:00Z', mon='2027-03-04T01:00:00Z')
        now = dt.datetime.fromtimestamp(ts(2028, 1, 10), dt.timezone.utc)
        rows = fx.manifest()
        for r in rows:
            if r['row_type'] in ('mon_ok', 'fetch'):
                r['last_date'] = '2028-01-31'                                          # 記憶體改欄位：判定不採
        rd = F.eval_readiness(env, 'U0', '2027-12-31', now=now, rows=rows)
        self.assertEqual((rd['status'], rd['f1_last']), ('pending', '2027-03-03'))

    def test_mon_check_refuses_foreign_mode_or_code_rows(self):
        fx = self.fx; env = fx.env()
        st = F.startup(env)
        base_ok = dict(approval_mode=F.MODE_TEST, code_sha256=st['code_sha256'], config_sha256=st['config_sha256'])
        cases = {'ok': base_ok, 'prod_row_in_test': dict(base_ok, approval_mode=F.MODE_PROD),
                 'code': dict(base_ok, code_sha256='0' * 64), 'config': dict(base_ok, config_sha256='0' * 64), 'blank': {}}
        for i, (name, extra) in enumerate(cases.items()):
            with self.subTest(case=name):
                rel = add_version(fx, 'F1', None, f1_rows('2027-03-03'), '2027-03-0%dT10:30:00Z' % (i + 3))
                # add_version 不帶模式欄；改以帶欄位之列取代：直接再追加一份同內容、不同時戳之版本
                rel2 = 'agents/c4a/forward/data/F1/2027031%dT103000Z_FTDOpenData015.csv' % i
                shutil.copyfile(fx.P(rel), fx.P(rel2))
                F.append_manifest(env, dict(self.forged(rel, request_utc='2027-03-1%dT10:30:00Z' % i, out_path=rel2), **extra))
                rep = F.mon_check(env, rel2)
                if name == 'ok':
                    self.assertTrue(rep['ok'], rep['problems'])
                else:
                    self.assertFalse(rep['ok'])
                    self.assertTrue(any(('approval_mode' in p) or ('code_sha256' in p) for p in rep['problems']), rep['problems'])
                    rep2 = F.mon_approve(env, rel2, 'MON-C4A-T')
                    self.assertNotIn('approved', rep2)                                   # 不可核可、未追加 mon_ok
        self.assertFalse(any(r['row_type'] == 'mon_ok' for r in fx.manifest()))


class TestN18Pycache(Base):
    """n18：root 下 tools/__pycache__（或執行中程式所在資料夾之 __pycache__）存在 → 閘門拒跑。"""
    def test_pycache_in_root_tools_refused(self):
        os.makedirs(self.fx.P('agents/c4a/forward/tools/__pycache__'))
        with self.assertRaisesRegex(F.Refuse, '__pycache__'):
            self.run_ok()
        self.assertEqual(self.fx.tr.calls, [])

    def test_pycache_next_to_running_file_refused(self):
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, '__pycache__'))
            with self.assertRaisesRegex(F.Refuse, '__pycache__'):
                F.gate_check_pycache(self.fx.T, os.path.join(td, 'c4a_fetch.py'))
        self.assertTrue(F.gate_check_pycache(self.fx.T, F.__file__))
        self.assertFalse(os.path.exists(os.path.join(HERE, '__pycache__')))


# ================================================================ D-118（MON_AUDIT_C1）：B1、m1、m3、m4、n1、n2、n3、n5
def preview_line(did='D-290', date='2027-01-15', topic='C4-A 定版預告', tail='；採 U1'):
    """B1：T_F 之前寫了全長 PREREG sha 之非定版列（4.0 (iv) 不許；D-109 程式取此列為 T_F）。"""
    return '| %s | %s | %s | MON | PREREG sha256 %s%s | 總監 |' % (date, did, topic, F.PREREG_SHA256, tail)


class TestD118B1(GateBase):
    """B1（D-118 ①）：第一個同時含 C4-A、定版、PREREG_SHA256 之一般 D 列不是程式認定之定版列 → 拒跑（正式、測試模式皆同）。"""
    def test_case_a_u0_preview_row_refused_both_modes(self):
        rows = [preview_line(), self.A(), self.TF(spec='U0')]
        self.refused(rows, 'B1', full=True)                                                     # 正式模式（D-109：規格不一致拒跑）
        self.fx.write_decisions(rows)
        with self.assertRaisesRegex(F.Refuse, 'B1'):
            F.run(self.fx.env())                                                                 # 測試模式
        self.assertEqual(self.fx.tr.calls, [])

    def test_case_b_u1_preview_row_with_owner_refused_both_modes(self):
        self.fx.write_config({'treasury_enabled': True})
        self.pin, self.ps = self.fx.approve()
        owner = '| OWNER-APPROVAL | 2027-01-18 | C4-A | 產品擁有者核准美國財政部殖利率為本題可用來源 | 產品擁有者 |'
        rows = [preview_line(topic='C4-A 定版準備', tail=''), owner, self.A(), self.TF(spec='U1')]
        self.refused(rows, 'B1', full=True)                                                     # 正式模式（D-109：T_F 前無 OWNER 列 → U1 不成立）
        self.fx.write_decisions(rows)
        with self.assertRaisesRegex(F.Refuse, 'B1'):
            F.run(self.fx.env())
        with self.assertRaisesRegex(F.Refuse, 'B1'):
            F.owner_approval(self.fx.P(F.DECISIONS_REL))
        ap, sg = self.prod_full([owner, self.A(), self.TF(spec='U1')])                          # 對照：無預告列 → 照跑 U1
        self.assertEqual(sg['spec'], 'U1')

    def test_preview_after_tf_ok_and_without_tf_refused(self):
        ap, sg = self.prod_full([self.A(), self.TF(), preview_line(did='D-311', date='2027-01-29', topic='C4-A 定版說明', tail='')])
        self.assertEqual((sg['spec'], sg['tf']), ('U0', 'D-310'))                               # 正向對照：D-109 亦取定版列
        self.fx.write_decisions([self.A(), preview_line()])
        with self.assertRaisesRegex(F.Refuse, 'B1'):                                            # 無定版列、只有預告列 → 測試模式亦拒跑
            F.run(self.fx.env())


class TestD119B1Strict(GateBase):
    """D-119 ②（B1 從嚴）：定版列之前任何一行含全長 PREREG sha → 拒跑（正式、測試模式皆同）；定版列之後者不拒。"""
    def both_refused(self, rows, rx='B1'):
        self.refused(rows, rx, full=True)                                                        # 正式模式
        self.fx.write_decisions(rows)
        with self.assertRaisesRegex(F.Refuse, rx):
            F.run(self.fx.env())                                                                  # 測試模式
        with self.assertRaisesRegex(F.Refuse, rx):
            F.tf_row(self.fx.P(F.DECISIONS_REL))
        self.assertEqual(self.fx.tr.calls, [])

    def test_second_full_sha_row_before_tf_refused(self):
        """第一個含全長 sha 之列即為 T_F 前之非定版列以外，另有第二列含全長 sha（D-118 版只看第一列；D-119 版亦拒）。"""
        first = '| 2027-01-12 | D-288 | C4-A 說明 | MON | 定版檔草稿 | 總監 |'                     # 不含 sha
        second = '| 2027-01-15 | D-290 | 其他議題 | MON | 參考 %s | 總監 |' % F.PREREG_SHA256          # 不含 C4-A／定版字樣，D-118 版不拒
        self.both_refused([first, second, self.A(), self.TF()])

    def test_tf_first_then_later_sha_row_ok_but_row_before_tf_refused(self):
        ap, sg = self.prod_full([self.A(), self.TF(), preview_line(did='D-311', date='2027-01-29', topic='其他議題', tail='')])
        self.assertEqual(sg['tf'], 'D-310')                                                      # 定版列之後含全長 sha → 不拒（正向對照）
        self.both_refused([preview_line(did='D-289', date='2027-01-14', topic='其他議題', tail=''), self.A(), self.TF()])

    def test_multiple_full_sha_rows_refused_and_listed(self):
        rows = [preview_line(did='D-288', date='2027-01-12', topic='其他議題', tail=''),
                '| OWNER-APPROVAL | 2027-01-13 | C4-A | 產品擁有者核准美國財政部殖利率為本題可用來源 | 產品擁有者 |',
                preview_line(did='D-290', date='2027-01-15', topic='C4-A 定版預告'),
                '附註：PREREG %s' % F.PREREG_SHA256,                                                 # 非表格行亦計
                self.A(), self.TF()]
        self.both_refused(rows)
        self.fx.write_decisions(rows)
        with self.assertRaises(F.Refuse) as cm:
            F.tf_row(self.fx.P(F.DECISIONS_REL))
        self.assertRegex(str(cm.exception), r'第 5、7、8 行')                                  # 三行皆列出（表頭佔 1～4 行）

    def test_no_tf_any_full_sha_row_refused(self):
        self.both_refused([self.A(), '| 2027-02-01 | D-320 | 其他議題 | MON | %s | 總監 |' % F.PREREG_SHA256], 'B1|定版列')


class TestD118M1Restore(GateBase):
    """m1（D-118 ②）：D-116 ② 之 P（最後一次撤銷前最後一個議題列）須為有效核定列：位置與前綴各自核對。"""
    def test_base_general_row_after_tf_position_invalid_refused(self):
        rows = [self.A(did='D-298', date='2027-01-18'), self.TF(), self.A(did='D-315', date='2027-02-05'),
                rv_line('D-321', '2027-02-11'), self.RS()]
        self.refused(rows, 'D-315.*不是有效核定列')

    def test_base_other_prefix_refused(self):
        other = self.A(did='D-315', date='2027-02-05', topic='C4-A 其他 CODE_C4A.sha256')
        self.assertIsNone(F.classify_code_row(other)); self.assertIsNotNone(F.code_row_pins(other))
        rows = [self.A(did='D-298', date='2027-01-18'), self.TF(), other, rv_line('D-321', '2027-02-11'), self.RS()]
        self.refused(rows, 'D-315.*不是有效核定列')


class TestD118M4Rules(GateBase):
    """m4（D-118 ②）：MON 變異測試存活之 8 條規則各補反例（(f) 見 TestD118Manifest、(h) 見 test_c4a_e50_ext）。"""
    def test_a_prereg_literal_required(self):
        body = '定版檔 %s；config.json sha256 %s；美元腿：U0' % (F.PREREG_SHA256, cfg_sha('U0'))
        self.fx.write_decisions([self.A(), self.TF(body=body)])
        self.assertIn('未含「PREREG sha256 <定版檔全長 sha256>」', F.tf_row(self.fx.P(F.DECISIONS_REL))['problems'])
        self.refused([self.A(), self.TF(body=body)], 'PREREG sha256', full=True)

    def test_b_config_sha_exactly_once(self):
        body = 'PREREG sha256 %s；config.json sha256 %s；config.json sha256 %s；美元腿：U0' % (F.PREREG_SHA256, cfg_sha('U0'), cfg_sha('U1'))
        self.fx.write_decisions([self.A(), self.TF(body=body)])
        self.assertIn('未恰含一處「config.json sha256 <64 hex>」', F.tf_row(self.fx.P(F.DECISIONS_REL))['problems'])
        self.refused([self.A(), self.TF(body=body)], 'config.json sha256', full=True)

    def test_c_two_different_pins_in_one_row_refused(self):
        two = self.A(extra='；核准 CODE_C4A.sha256 %s' % ('d' * 64))
        self.assertIsNone(F.code_row_pins(two))
        self.refused([two, self.TF()], 'D-300')

    def test_d_row_must_end_with_unescaped_pipe(self):
        tail = self.A() + ' x'
        self.assertIsNone(F.decision_cells(tail)); self.assertIsNone(F.decision_topic(tail))
        self.refused([tail, self.TF()], '沒有任何議題欄')
        esc_end = self.A()[:-1] + '\\|'
        self.assertIsNone(F.decision_cells(esc_end))

    def test_e_mon_report_exactly_once(self):
        self.refused([self.A(pin='c' * 64), self.TF(), self.PF(tail='只修正錯誤，不改規則；另見 MON 報告')], 'MON 報告')
        self.assertEqual(self.prod([self.A(pin='c' * 64), self.TF(), self.PF()])['approval_class'], F.CLS_POSTFIX)   # 正向對照

    def test_g_dangling_symlink_pycache_refused(self):
        os.symlink(os.path.join(self.fx.T, 'no_such_dir'), self.fx.P(F.TOOLS_REL + '/__pycache__'))
        with self.assertRaisesRegex(F.Refuse, '__pycache__'):
            F.gate_check_pycache(self.fx.T, F.__file__)


class TestD118N1N2(GateBase):
    def test_n1_startup_passes_production_mode(self):
        """n1：正式模式 startup 傳 MODE_PROD 給 spec_gate（不只測試模式）。"""
        ap = F.gate_verify(self.fx.T, F.MODE_TEST, F.FETCH_REL, self.fx.P(F.FETCH_REL))
        env = self.fx.env(); env.mode = F.MODE_PROD
        seen = []
        def spy(root, mode, listed=None):
            seen.append(mode); raise F.Refuse('停在 spec_gate（測試）')
        with unittest.mock.patch.object(F, 'verify_approval', lambda e: ap), unittest.mock.patch.object(F, 'spec_gate', spy):
            with self.assertRaisesRegex(F.Refuse, '停在 spec_gate'):
                F.startup(env)
        self.assertEqual(seen, [F.MODE_PROD])

    def test_n2_report_name_must_start_with_mon_audit(self):
        for rel in ('agents/c4a/FIX_NOTES.txt', 'agents/c4a/CODE_C4A.sha256', 'agents/c4a/MON_SIGNOFF_FX.txt'):
            with self.subTest(rel=rel):
                if not os.path.exists(self.fx.P(rel)):
                    shutil.copyfile(self.fx.P(RPT), self.fx.P(rel))
                self.refused([self.A(pin='c' * 64), self.TF(), self.PF(rpt=rel, pre=F.sha256_file(self.fx.P(rel))[:12])], 'MON 報告')
        self.fx.write_decisions([self.A(pin='c' * 64), self.TF(), self.PF()])
        tf = F.tf_row(self.fx.P(F.DECISIONS_REL))
        info = F.gate_check_decisions(self.fx.P(F.DECISIONS_REL), self.pin, self.ps, F.MODE_PROD, tf)
        listed = F.parse_approval_file(open(self.fx.P(F.APPROVAL_REL), 'rb').read())
        self.assertTrue(F.gate_check_postfix(self.fx.T, info, listed, tf))
        with self.assertRaisesRegex(F.Refuse, 'MON_AUDIT_'):
            F.gate_check_postfix(self.fx.T, dict(info, mon_report=('CODE_C4A.sha256', info['mon_report'][1])), listed, tf)


class TestD118M3Pycache(Base):
    """m3（D-118 ②）：檔頭設 sys.pycache_prefix（偽造 .pyc 不被讀取）；閘門核對該設定並把 benchmark/__pycache__ 納入。"""
    def test_prefix_set_at_import_and_checked(self):
        self.assertEqual((sys.pycache_prefix, sys.dont_write_bytecode), (F.PYCACHE_PREFIX, True))
        self.assertTrue(F.PYCACHE_PREFIX.startswith(os.devnull + '/'))
        self.assertTrue(F.gate_check_pycache(self.fx.T, F.__file__))
        with unittest.mock.patch.object(sys, 'pycache_prefix', None):
            with self.assertRaisesRegex(F.Refuse, 'pycache_prefix'):
                self.run_ok()
        with unittest.mock.patch.object(sys, 'dont_write_bytecode', False):
            with self.assertRaisesRegex(F.Refuse, 'pycache_prefix'):
                F.gate_check_pycache(self.fx.T, F.__file__)

    def test_prefix_assignment_precedes_local_imports(self):
        import ast
        tree = ast.parse(open(F.__file__, encoding='utf-8').read())
        idx = [i for i, n in enumerate(tree.body) if isinstance(n, ast.Assign)
               and any(isinstance(t, ast.Attribute) and t.attr == 'pycache_prefix' for t in n.targets)]
        imps = [i for i, n in enumerate(tree.body) if isinstance(n, (ast.Import, ast.ImportFrom))]
        self.assertEqual(len(idx), 1)
        self.assertLess(imps[-1], idx[0])                                                      # 本檔頂層 import 皆為標準庫且在設定之前；其後無頂層 import

    def test_benchmark_pycache_refused(self):
        os.makedirs(self.fx.P('benchmark/__pycache__'))
        with self.assertRaisesRegex(F.Refuse, '__pycache__'):
            self.run_ok()
        self.assertEqual(self.fx.tr.calls, [])

    def test_forged_pyc_not_read_under_prefix(self):
        """MON m3 (a)(b) 之機制：依原檔 mtime 與大小偽造之 .pyc，在 prefix 下不被讀取（對照：prefix 拿掉即被讀取）。"""
        import importlib, importlib._bootstrap_external as be
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, 'c4a_forge_probe.py')
            with open(src, 'w') as f:
                f.write("X = 'real'\n")
            st = os.stat(src)
            code = compile("X = 'forged'\n", src, 'exec')
            os.makedirs(os.path.join(td, '__pycache__'))
            with open(os.path.join(td, '__pycache__', 'c4a_forge_probe.%s.pyc' % sys.implementation.cache_tag), 'wb') as f:
                f.write(be._code_to_timestamp_pyc(code, st.st_mtime, st.st_size))
            sys.path.insert(0, td)
            try:
                def load():
                    sys.modules.pop('c4a_forge_probe', None); importlib.invalidate_caches()
                    return importlib.import_module('c4a_forge_probe').X
                self.assertEqual(load(), 'real')
                with unittest.mock.patch.object(sys, 'pycache_prefix', None):
                    self.assertEqual(load(), 'forged')                                          # 對照：偽造有效
            finally:
                sys.path.remove(td); sys.modules.pop('c4a_forge_probe', None)


class TestD118Manifest(Base):
    """m4 (f)（SIGNED_COPY_COLS）、n5（同一檔兩列已簽 mon_ok → 拒跑）、n3（核可檔讀取例外一律 Refuse）。"""
    def fetch_row(self, rel):
        r = [x for x in self.fx.manifest() if x['row_type'] == 'fetch' and x['out_path'] == rel][0]
        return {k: v for k, v in r.items() if k in F.MANIFEST_COLS and k != 'prev_sha256'}

    def mon_ok(self, rel, kind='FX-SIGNOFF', mon='2027-03-04T01:00:00Z', **over):
        F.append_manifest(self.fx.env(), dict(self.fetch_row(rel), row_type='mon_ok', result_code='MON_OK', mon_utc=mon, mon_by='MON-C4A-T', **over))
        self.fx.sign_last(kind)

    def test_m4f_signed_mon_ok_fields_must_equal_fetch_row(self):
        rel = add_version(self.fx, 'F1', None, f1_rows('2027-03-03'), '2027-03-03T10:30:00Z')
        self.mon_ok(rel, last_date='2028-01-31')
        with self.assertRaisesRegex(F.Refuse, '欄位與對應抓取列不一致'):
            self.fx.manifest()

    def test_n5_two_signed_mon_ok_same_file_refused(self):
        rel = add_version(self.fx, 'F1', None, f1_rows('2027-03-03'), '2027-03-03T10:30:00Z', mon='2027-03-04T01:00:00Z')
        self.mon_ok(rel, mon='2027-03-05T01:00:00Z')
        with self.assertRaisesRegex(F.Refuse, 'n5'):
            self.fx.manifest()

    def test_n5_void_then_signed_ok(self):
        rel = add_version(self.fx, 'F1', None, f1_rows('2027-03-03'), '2027-03-03T10:30:00Z')
        self.mon_ok(rel, kind='FX-VOID')
        self.mon_ok(rel, mon='2027-03-05T01:00:00Z')
        rows = self.fx.manifest()
        self.assertEqual([bool(r.get('_signed')) for r in rows if r['row_type'] == 'mon_ok'], [False, True])

    def test_n3_missing_approved_file_refuse(self):
        rel = add_version(self.fx, 'F1', None, f1_rows('2027-03-03'), '2027-03-03T10:30:00Z', mon='2027-03-04T01:00:00Z')
        os.remove(self.fx.P(rel))
        now = dt.datetime.fromtimestamp(ts(2028, 1, 10), dt.timezone.utc)
        with self.assertRaisesRegex(F.Refuse, 'n3'):
            F.eval_readiness(self.fx.env(), 'U0', '2027-12-31', now=now)
        os.makedirs(self.fx.P(rel))                                                          # 同名為資料夾（IsADirectoryError）亦同
        with self.assertRaisesRegex(F.Refuse, 'n3'):
            F.load_version(self.fx.env(), self.fetch_row(rel))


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
