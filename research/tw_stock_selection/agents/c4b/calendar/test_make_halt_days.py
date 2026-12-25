#!/usr/bin/env python3
"""make_halt_days.py 測試（只寫暫存資料夾）。用法：python3 -I -B test_make_halt_days.py"""
import os, sys, tempfile, hashlib, io, contextlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import make_halt_days as M, c4b_signal as S
R = []
def check(n, c): R.append(bool(c)); print(('通過 ' if c else '失敗 ') + n)
def run(args):
    with contextlib.redirect_stdout(io.StringIO()): return M.main(args)
d = tempfile.mkdtemp()
base = ['--source', '上游轉存的證交所日成交（倉庫 HEAD 0123456789ab）；未查暫停交易公告', '--queried', '2027-01-04 06:55',
        '--result', '截至寫帳時無停牌公告依據（未查公告），不代表確認未停牌；最近交易日 2026-12-31 0050 有成交；執行日 2027-01-05 於次一交易日以日成交補記', '--outdir', d]
check('1 沒有停牌 → 寫出只有註解的檔', run(['--date', '2027-01-04'] + base) == 0)
p = os.path.join(d, 'halt_days_0050_v20270104.txt'); t = open(p, encoding='utf-8').read()
check('2 註解含「未查暫停交易公告，不代表確認未停牌」與「若已從任何管道得知停牌，仍須列入」', '未查暫停交易公告，不代表確認未停牌' in t and '若已從任何管道得知停牌，仍須列入' in t)
check('3 訊號工具讀成空清單', S.load_calendar(p) == [])
check('4 .sha256 相符', open(p + '.sha256').read().split()[0] == hashlib.sha256(open(p, 'rb').read()).hexdigest())
check('5 同名檔已存在 → 拒跑', run(['--date', '2027-01-04'] + base) == 1)
check('6 得知停牌 01-05 → 列入；R-12 順延到 01-06', run(['--date', '2027-01-05', '--halt', '2027-01-05'] + base) == 0 and
      S.r12_exec(S.load_calendar(os.path.join(HERE, 'trading_days_2027_v20261226.txt')), '2027-01-05', set(S.load_calendar(os.path.join(d, 'halt_days_0050_v20270105.txt')))) == (True, '2027-01-06'))
check('7 休市日 12-31 → 拒', run(['--date', '2027-01-06', '--halt', '2027-12-31'] + base) == 1)
check('8 未排序或重複 → 拒', run(['--date', '2027-01-07', '--halt', '2027-01-06', '--halt', '2027-01-05'] + base) == 1)
check('9 2027-01-04 以前 → 拒', run(['--date', '2027-01-08', '--halt', '2026-12-31'] + base) == 1)
print('%d／%d 通過' % (sum(R), len(R))); sys.exit(0 if all(R) else 1)
