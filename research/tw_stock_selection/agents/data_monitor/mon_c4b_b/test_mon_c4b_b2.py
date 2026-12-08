#!/usr/bin/env python3
"""MON-C4B-B2：C4-B 工具 D-071 修正版複審測試（新反例 CE11～CE16＋正式核准路徑的正向測試）。
執行：cd research/tw_stock_selection && TMPDIR=<scratchpad> python3 -I -B agents/data_monitor/mon_c4b_b/test_mon_c4b_b2.py
只用合成資料與暫存目錄內的沙盒（工具副本、假核准檔、假 DECISIONS）；不寫 repo 任何檔、不讀價格／nav／報酬。
CE_ 開頭者斷言「現行（有缺陷的）行為」，修好後應改為斷言拒跑。
獨立重算（fuzz、真實 vintage 介面、引擎時序）沿用 tools/test_mon_c4b_b_converted.py（本稽核認定轉寫忠實，見 AUDIT2 第三節）。"""
import os, shutil, subprocess, sys, tempfile, unittest, csv

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
TOOLS = os.path.join(ROOT, 'agents/c4b/tools')
sys.path.insert(0, TOOLS)
import c4b_signal as S   # noqa: E402

PROBE = r'''
import sys
sys.path.insert(0, %r)
import c4b_signal as S
fake, sha, code_dir = sys.argv[1:4]
try:
    S.verify_approval(fake, sha, code_dir=code_dir, data_paths=[S.DEFAULT_LEDGER, S.DEFAULT_VINTAGE])
    print('PASSED')
except S.Refuse as e:
    print('REFUSED', e)
''' % TOOLS


def wl(p, lines):
    with open(p, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    return p


class Sandbox(unittest.TestCase):
    """暫存目錄內的工具副本＋核准檔＋DECISIONS（模擬正式核准路徑；不碰 repo）。"""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = self.tmp.name
        self.code = os.path.join(self.d, 'tools'); os.makedirs(self.code)
        for fn in ('c4b_signal.py', 'c4b_t1.py', 'approval_pin.py'):
            shutil.copy(os.path.join(TOOLS, fn), self.code)
        self.saved = (S.APPROVAL_PATH, S.DECISIONS_PATH)
        S.APPROVAL_PATH = os.path.join(self.d, 'CODE_C4B.sha256')
        S.DECISIONS_PATH = os.path.join(self.d, 'DECISIONS.md')

    def tearDown(self):
        S.APPROVAL_PATH, S.DECISIONS_PATH = self.saved
        self.tmp.cleanup()

    def approve(self):
        lines = ['%s  %s' % (S.sha256_file(os.path.join(self.code, os.path.basename(r))), r) for r in S.CODE_FILES]
        wl(S.APPROVAL_PATH, lines)
        sha = S.sha256_file(S.APPROVAL_PATH)
        wl(os.path.join(self.code, 'approval_pin.py'), ["APPROVAL_FILE_SHA256 = '%s'" % sha])
        return sha

    # ---- 正向：正式路徑在條件齊備時可通過（現行工具組測試沒有涵蓋）
    def test_production_path_positive_and_negative(self):
        sha = self.approve()
        wl(S.DECISIONS_PATH, ['| 2026-12-10 | D-072 | 核准 | CODE_C4B.sha256 sha256 %s |' % sha])
        self.assertEqual(S.verify_approval(code_dir=self.code), sha)
        with open(os.path.join(self.code, 'c4b_t1.py'), 'a') as f:
            f.write('\n# changed\n')
        with self.assertRaises(S.Refuse):
            S.verify_approval(code_dir=self.code)              # 程式改動 → 拒跑
        wl(S.DECISIONS_PATH, ['| 2026-12-10 | D-072 | 核准 | 其他 %s |' % sha])
        self.approve()
        with self.assertRaises(S.Refuse):
            S.verify_approval(code_dir=self.code)              # DECISIONS 無該 sha 的 CODE_C4B 列 → 拒跑

    # ---- CE12：approval_pin.py 不在核准範圍，卻在核准程序中被當成程式執行
    def test_CE12_pin_file_executed_and_can_patch(self):
        sha = self.approve()
        wl(S.DECISIONS_PATH, ['| 2026-12-10 | D-072 | 核准 | CODE_C4B.sha256 %s |' % sha])
        with open(os.path.join(self.code, 'c4b_t1.py'), 'a') as f:
            f.write('\n# unapproved change\n')
        with open(S.APPROVAL_PATH) as f:
            good = {os.path.basename(r): l.split()[0] for r, l in zip(S.CODE_FILES, f.read().splitlines())}
        wl(os.path.join(self.code, 'approval_pin.py'), [
            "import sys, os",
            "m = sys.modules['c4b_signal']",
            "_o = m.sha256_file",
            "m.sha256_file = lambda p: %r.get(os.path.basename(p)) or _o(p)" % good,
            "APPROVAL_FILE_SHA256 = %r" % sha])
        try:
            self.assertEqual(S.verify_approval(code_dir=self.code), sha)   # 改過的 c4b_t1 通過核准；DECISIONS、核准檔都沒動
        finally:
            import importlib; importlib.reload(S)
            S.APPROVAL_PATH = os.path.join(self.d, 'CODE_C4B.sha256'); S.DECISIONS_PATH = os.path.join(self.d, 'DECISIONS.md')

    # ---- CE13：撤銷核准的 DECISIONS 列仍被當成核准
    def test_CE13_revocation_row_still_counts(self):
        sha = self.approve()
        wl(S.DECISIONS_PATH, ['| 2026-12-10 | D-072 | 核准 | CODE_C4B.sha256 %s |' % sha,
                              '| 2027-02-01 | D-080 | **撤銷**核准 | CODE_C4B.sha256 %s 有誤，停用 |' % sha])
        self.assertEqual(S.verify_approval(code_dir=self.code), sha)


class TestTmpdirBypass(unittest.TestCase):
    """CE11：測試豁免以 tempfile.gettempdir() 判定，而它受環境變數 TMPDIR 控制。"""
    def test_CE11_tmpdir_override(self):
        with tempfile.TemporaryDirectory() as d:
            code = os.path.join(d, 'tools'); os.makedirs(code)
            for fn in ('c4b_signal.py', 'c4b_t1.py', 'approval_pin.py'):
                shutil.copy(os.path.join(TOOLS, fn), code)
            with open(os.path.join(code, 'c4b_signal.py'), 'a') as f:
                f.write('\n# unapproved change\n')
            fake = wl(os.path.join(d, 'fake.sha256'),
                      ['%s  %s' % (S.sha256_file(os.path.join(code, os.path.basename(r))), r) for r in S.CODE_FILES])
            probe = wl(os.path.join(d, 'probe.py'), [PROBE])
            args = [sys.executable, '-I', '-B', probe, fake, S.sha256_file(fake), code]
            env = dict(os.environ)
            out0 = subprocess.run(args, capture_output=True, text=True, env=env).stdout
            self.assertTrue(out0.startswith('REFUSED'), out0)                 # 正常 TMPDIR：真實預設路徑被擋
            env['TMPDIR'] = '/'
            out1 = subprocess.run(args, capture_output=True, text=True, env=env).stdout
            self.assertTrue(out1.startswith('PASSED'), out1)                  # TMPDIR=/：改過的程式＋自製核准檔＋真實帳／表路徑 → 通過
        env = dict(os.environ, TMPDIR=ROOT)
        r = subprocess.run([sys.executable, '-I', '-B', '-c', 'import sys; sys.path.insert(0,%r); import c4b_signal as S; '
                            'print(S.in_tmp(S.DEFAULT_LEDGER), S.in_tmp(S.DEFAULT_VINTAGE))' % TOOLS],
                           capture_output=True, text=True, env=env).stdout.split()
        self.assertEqual(r, ['True', 'True'])                                   # TMPDIR＝repo 根：repo 內任何檔都算「暫存」


class TestLedgerDiscipline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = self.tmp.name
        import pandas as pd
        self.cal = [x.strftime('%Y-%m-%d') for x in pd.bdate_range('2026-12-01', '2027-04-30') if x.strftime('%m-%d') != '01-01']
        self.calp = wl(os.path.join(self.d, 'cal.txt'), self.cal)
        lines = ['%s  %s' % (S.sha256_file(os.path.join(TOOLS, os.path.basename(r))), r) for r in S.CODE_FILES]
        self.ap = wl(os.path.join(self.d, 'CODE_C4B.sha256'), lines); self.apsha = S.sha256_file(self.ap)
        self.vp = os.path.join(self.d, 'v.csv'); self.led = os.path.join(self.d, 'L.csv')

    def tearDown(self):
        self.tmp.cleanup()

    def vint(self, rows):
        with open(self.vp, 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f, lineterminator='\r\n'); w.writerow(S.VINTAGE_HEADER)
            for dm, rel, a, b in rows:
                w.writerow([dm, rel, a, b, '日平均', 'https://www.cbc.gov.tw/tw/cp-302-0-syn-1.html', 'b' * 64, ''])

    def cli(self, through, as_of, extra=()):
        return S.main(['--through', through, '--calendar', self.calp, '--t3', 'fixed', '--vintage', self.vp, '--ledger', self.led,
                       '--as-of', as_of, '--approval', self.ap, '--approval-sha', self.apsha] + list(extra))

    def base(self):
        return [('2026-08', '2026-09-23', '6.00', '6.10'), ('2026-09', '2026-10-27', '6.00', '6.20'),
                ('2026-10', '2026-11-23', '6.00', '6.30')]

    def test_CE14_disclosed_ref_not_checked(self):
        self.vint(self.base())
        ev = 'e' * 64
        self.assertEqual(self.cli('2027-01', '2027-01-05', ['--attest', '2026-11=released@2027-01-05:' + ev]), 0)
        self.vint(self.base() + [('2026-11', '2026-12-23', '6.40', '6.20')])
        self.assertEqual(self.cli('2027-01', '2027-01-05', ['--disclosed', '2027-01=D-99999']), 0)   # 不存在的 DECISIONS 編號照收
        L = S.read_ledger(self.led)
        self.assertEqual((L[-1]['disclosure_ref'], L[-1]['status']), ('D-99999', S.ST_DONE))

    def test_CE15_chain_checks_only_last_entry(self):
        self.vint(self.base() + [('2026-11', '2026-12-23', '6.40', '6.20'), ('2026-12', '2027-01-25', '6.10', '6.20')])
        self.assertEqual(self.cli('2027-01', '2027-01-05'), 0)
        self.assertEqual(self.cli('2027-02', '2027-02-02'), 0)
        with open(self.led, encoding='utf-8', newline='') as f:
            rows = list(csv.reader(f))
        rows[1][rows[0].index('as_of')] = '2026-12-01'                        # 改舊列（非 KEY 欄，重算會用到）
        with open(self.led, 'w', encoding='utf-8', newline='') as f:
            csv.writer(f, lineterminator='\n').writerows(rows)
        with open(S.chain_path(self.led), 'a') as f:
            f.write('2027-02-03T00:00:00+00:00 %s rows=2\n' % S.sha256_file(self.led))
        self.assertEqual(len(S.read_ledger(self.led)), 2)                     # 只核對最後一筆 → 改寫歷史不被察覺


if __name__ == '__main__':
    unittest.main(verbosity=2)
