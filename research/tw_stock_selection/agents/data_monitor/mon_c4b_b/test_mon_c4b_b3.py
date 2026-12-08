#!/usr/bin/env python3
"""MON-C4B-B3：C4-B 工具 D-072 修正版複審測試。
執行：cd research/tw_stock_selection && TMPDIR=<scratchpad> python3 -I -B agents/data_monitor/mon_c4b_b/test_mon_c4b_b3.py
* 正式核准路徑的端到端沙盒：用 AUDIT3 擬議的 CODE_C4B.sha256、approval_pin.txt，以及「真實 DECISIONS.md 副本＋擬議核定列」，
  驗證現行程式（逐位元組複製到暫存沙盒）在正式分支通過；並驗證核定列的格式陷阱與「後列撤銷」。
* 正式分支 --dry 冒煙：讀真實 vintage 表（只有總經數字），只算訊號、不寫任何帳。
* 重跑 AUDIT2 反例（CE11～CE15）的新版本：現行程式應全部擋下。
只寫暫存目錄；不寫 repo、不讀價格／nav／報酬。"""
import csv, hashlib, importlib, os, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
TOOLS = os.path.join(ROOT, 'agents/c4b/tools')
sys.path.insert(0, TOOLS)
import c4b_signal as S   # noqa: E402

EXPECT = {'c4b_signal.py': 'a007b0ebd3008c73714114115d36d1c76f912214abdbb40f290130426f1854d7',
          'c4b_t1.py': 'c55af2689dd9ec46e5e7ebd5230ddd3c2a3d221cfb5d7c0510396fe952ad4a34'}


def proposed():
    """AUDIT3 第六節擬議值：回 (CODE_C4B 位元組, pin, pin 檔位元組, pin 檔 sha)。"""
    code = ''.join('%s  %s\n' % (EXPECT[os.path.basename(r)], r) for r in S.CODE_FILES).encode('ascii')
    pin = hashlib.sha256(code).hexdigest()
    pinb = ("APPROVAL_FILE_SHA256 = '%s'\n" % pin).encode('ascii')
    return code, pin, pinb, hashlib.sha256(pinb).hexdigest()


def row(pin, pinsha, did='D-073', extra=''):
    return ('| 2026-12-09 | %s | MON-C4B-B3：C4-B 訊號工具與 T1 引擎核准 | MON：可用，0 個阻擋項 | 核准 CODE_C4B.sha256 %s；approval_pin %s；'
            'c4b_signal.py %s、c4b_t1.py %s%s | 三輪稽核通過 | 總監寫入核准檔與 pin |'
            % (did, pin, pinsha, EXPECT['c4b_signal.py'], EXPECT['c4b_t1.py'], extra))


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = self.tmp.name
        self.code = os.path.join(self.d, 'tools'); os.makedirs(self.code)
        for fn in ('c4b_signal.py', 'c4b_t1.py'):
            shutil.copy(os.path.join(TOOLS, fn), self.code)
            self.assertEqual(S.sha256_file(os.path.join(self.code, fn)), EXPECT[fn], fn)   # 稽核對象＝TEST_LOG 所列 sha
        self.saved = (S.APPROVAL_PATH, S.DECISIONS_PATH, S.HERE)
        S.APPROVAL_PATH = os.path.join(self.d, 'CODE_C4B.sha256')
        S.DECISIONS_PATH = os.path.join(self.d, 'DECISIONS.md')
        self.cb, self.pin, self.pinb, self.pinsha = proposed()
        with open(S.APPROVAL_PATH, 'wb') as f:
            f.write(self.cb)
        with open(os.path.join(self.code, 'approval_pin.txt'), 'wb') as f:
            f.write(self.pinb)
        with open(os.path.join(ROOT, 'governance/DECISIONS.md'), 'rb') as f:
            self.real_dec = f.read()

    def tearDown(self):
        S.APPROVAL_PATH, S.DECISIONS_PATH, S.HERE = self.saved
        self.tmp.cleanup()

    def dec(self, *rows):
        with open(S.DECISIONS_PATH, 'wb') as f:
            f.write(self.real_dec + ''.join(r + '\n' for r in rows).encode('utf-8'))

    def test_current_real_decisions_refuses(self):
        self.dec()                                                     # 尚未追加核定列 → 最後一個 CODE_C4B 列是 D-071 → 拒跑
        with self.assertRaises(S.Refuse):
            S.verify_approval(code_dir=self.code)

    def test_proposed_row_passes(self):
        self.dec(row(self.pin, self.pinsha))
        self.assertEqual(S.verify_approval(code_dir=self.code), self.pin)

    def test_format_traps(self):
        for bad in (row(self.pin, self.pinsha).replace('approval_pin ', 'approval_pin.txt '),     # 寫成檔名 → 拒跑
                    row(self.pin, self.pinsha).replace('CODE_C4B.sha256 ', 'CODE_C4B.sha256：'),   # 全形冒號 → 拒跑
                    row(self.pin, self.pinsha, extra='；前版停用'),                                 # 同列含「停用」→ 拒跑
                    row(self.pin, self.pinsha).replace('| 2026-12-09 |', '| 2026/12/09 |')):        # 非表格列格式 → 拒跑
            self.dec(bad)
            with self.assertRaises(S.Refuse, msg=bad[:60]):
                S.verify_approval(code_dir=self.code)

    def test_later_incidental_mention_revokes(self):
        self.dec(row(self.pin, self.pinsha),
                 '| 2027-01-31 | D-080 | MON-C4B-C 一月抽核 | 已核對 CODE_C4B.sha256 | 收件 | — | — |')
        with self.assertRaises(S.Refuse):                              # 後列順帶提到 → 等同撤銷（營運規則見 AUDIT3 J1）
            S.verify_approval(code_dir=self.code)
        self.dec(row(self.pin, self.pinsha),
                 '| 2027-01-31 | D-080 | MON-C4B-C 一月抽核 | 已核對 C4-B 核准檔 | 收件 | — | — |')
        self.assertEqual(S.verify_approval(code_dir=self.code), self.pin)

    def test_production_dry_smoke_real_vintage(self):
        self.dec(row(self.pin, self.pinsha))
        S.HERE = self.code
        import pandas as pd
        cal = os.path.join(self.d, 'cal.txt')
        with open(cal, 'w') as f:
            f.write('\n'.join(x.strftime('%Y-%m-%d') for x in pd.bdate_range('2026-12-01', '2027-02-28')
                              if x.strftime('%m-%d') != '01-01') + '\n')
        led_exists = os.path.exists(S.DEFAULT_LEDGER)
        rc = S.main(['--through', '2027-01', '--calendar', cal, '--t3', 'fixed', '--as-of', '2026-12-09', '--dry'])
        self.assertEqual(rc, 2)                                        # 2026-11 尚未公布、表上沒有 → 未完成（不推定 R-06）
        self.assertEqual(os.path.exists(S.DEFAULT_LEDGER), led_exists)  # --dry 不建立正式帳


class TestPriorCEsBlocked(unittest.TestCase):
    def test_CE11_tmpdir_variants(self):
        probe = ('import sys; sys.path.insert(0,%r); import c4b_signal as S\n'
                 'print(S.tmp_root_ok(), S.in_tmp(S.DEFAULT_LEDGER), S.in_tmp(S.DEFAULT_VINTAGE))' % TOOLS)
        for t in ('/', ROOT, os.path.dirname(ROOT), os.path.join(ROOT, 'agents')):
            out = subprocess.run([sys.executable, '-I', '-B', '-c', probe], capture_output=True, text=True,
                                 env=dict(os.environ, TMPDIR=t)).stdout.split()
            self.assertEqual(out, ['False', 'False', 'False'], t)

    def test_CE12_pin_not_executed(self):
        with tempfile.TemporaryDirectory() as d:
            code = os.path.join(d, 'tools'); os.makedirs(code)
            for fn in ('c4b_signal.py', 'c4b_t1.py'):
                shutil.copy(os.path.join(TOOLS, fn), code)
            mark = os.path.join(d, 'executed')
            with open(os.path.join(code, 'approval_pin.py'), 'w') as f:
                f.write('open(%r, "w").close()\nAPPROVAL_FILE_SHA256 = "%s"\n' % (mark, 'a' * 64))
            with open(os.path.join(code, 'approval_pin.txt'), 'w') as f:
                f.write("APPROVAL_FILE_SHA256 = '%s'\nimport os\n" % ('a' * 64))
            with self.assertRaises(S.Refuse):
                S.verify_approval(code_dir=code)
            self.assertFalse(os.path.exists(mark))

    def test_CE15_chain_prefix(self):
        with tempfile.TemporaryDirectory() as d:
            led = os.path.join(d, 'L.csv')
            with open(led, 'wb') as f:
                f.write(b'h\nr1\n')
            raw1 = b'h\nr1\n'
            with open(S.chain_path(led), 'w') as f:
                f.write('ok t %s %d 1\n' % (hashlib.sha256(raw1).hexdigest(), len(raw1)))
            raw2 = b'h\nrX\nr2\n'                                       # 改舊列再追加、補鏈尾
            with open(led, 'wb') as f:
                f.write(raw2)
            with open(S.chain_path(led), 'a') as f:
                f.write('ok t %s %d 2\n' % (hashlib.sha256(raw2).hexdigest(), len(raw2)))
            with self.assertRaises(S.Refuse):
                S.read_ledger(led)


if __name__ == '__main__':
    unittest.main(verbosity=2)
