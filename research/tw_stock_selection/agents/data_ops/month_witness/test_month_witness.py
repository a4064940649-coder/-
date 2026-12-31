#!/usr/bin/env python3
"""python3 -I -B test_month_witness.py　只用假資料測 has_real.py、show_status.py。"""
import json, subprocess, sys, tempfile
from pathlib import Path
H = Path(__file__).resolve().parent; bad = 0
def run(p, *f):
    r = subprocess.run([sys.executable, '-I', '-B', str(H / p), *map(str, f)], capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
def t(n, ok):
    global bad; bad += not ok; print('過　' if ok else '不過', n)
with tempfile.TemporaryDirectory() as T:
    f = Path(T) / 'x'
    g = Path(T) / 'y'; E = 'date,code,fill_px\n'
    def h(n, txt, rc, out, fills=E):
        f.write_text(txt, encoding='utf-8'); g.write_text(fills, encoding='utf-8'); w = {'有': '有', '沒': '沒有', '壞': '讀不到或格式不對'}
        t('帳本：' + n, run('has_real.py', f, g) == (rc, ''.join(f'{a}：{w[b]}\n' for a, b in zip(('實際成交類', '成交登錄檔', '其他不認得的類別'), out))))
    P = 'date,kind,code\n1,paper_whole,9999\n2,paper_odd,9999\n3,paper_disp,9999\n'; R1 = E + '1,9999,12.3\n'
    h('只有模擬', P, 0, '沒沒沒'); h('沒列過的 paper_ 類別算模擬', P + '4,paper_xyz,9999\n', 0, '沒沒沒'); h('有實際', P + '4,real,9999\n', 10, '有沒沒'); h('大小寫與空白', 'date,kind\n1, Real \n', 10, '有沒沒')
    h('只有登錄檔有', P, 10, '沒有沒', R1); h('登錄檔只有空白列', P, 0, '沒沒沒', E + ',,\n\n'); h('不認得的類別', P + '4,actual,9999\n', 10, '沒沒有'); h('類別空白算不認得', P + '4,,9999\n', 10, '沒沒有')
    h('不認得的類別不會蓋掉另外兩行', P + '4,actual,9\n5,real,9\n', 10, '有有有', R1); h('paper 沒有底線算不認得', 'date,kind\n1,paper\n', 10, '沒沒有'); h('只有表頭', 'date,kind\n', 0, '沒沒沒')
    h('帳本沒有欄位，登錄檔照印', 'date,x\n1,2\n', 10, '壞有壞', R1); h('帳本空檔', '', 1, '壞沒壞'); h('缺欄的列', 'date,kind\n1\n', 1, '壞沒壞'); h('登錄檔空檔', P, 1, '沒壞沒', ''); h('登錄檔欄位不對', P, 1, '沒壞沒', 'a,b\n')
    B = dict(label='SECRETLABEL', problems=[], flags=[], effective_first_anchor_v2a='2026-11', effective_first_anchor_v2='2026-11', state='SECRETSTATE', literal_g8='SECRET', by_mode=dict(retro=dict(rows=[dict(anchor='2026-11', state='valid', x=12.34567, j_p10=-3.21), dict(anchor='2026-12', state='open')])))
    def s(n, rc, has='', **k):
        f.write_text(json.dumps({**B, **k}), encoding='utf-8'); c, o = run('show_status.py', f); t('狀態：' + n, c == rc and has in o and not any(x in o for x in ('12.3', '3.21', 'SECRET')))
    R = lambda *a: dict(retro=dict(rows=[dict(anchor=x, state=y, x=12.34) for x, y in a]))
    s('正常', 0, '2026-11=valid 2026-12=open'); s('起算月晚了', 10, effective_first_anchor_v2a='2026-12'); s('前一版起算月晚了', 10, effective_first_anchor_v2='2026-12')
    s('錨定逾期', 10, 'ANCHOR_AFTER_DEADLINE', flags=['ANCHOR_AFTER_DEADLINE']); s('事後改變', 10, 'RETRO_CHANGE', flags=['RETRO_CHANGE']); s('GitHub 查不到，只印代碼', 10, 'REMOTE_UNVERIFIED', flags=['REMOTE_UNVERIFIED RuntimeError: SECRET'], effective_first_anchor_v2a=None, by_mode={})
    s('漏登校準，只印代碼', 10, 'CALIB_MISSING', problems=['CALIB_MISSING SECRET 12.34']); s('2026-11 還沒完成', 10, by_mode=R(('2026-11', 'open'))); s('作廢也算完成', 0, by_mode=R(('2026-11', 'void'))); s('狀態欄被塞別的字也不印', 10, '格式不對', by_mode=R(('2026-11', 'SECRET')))
    s('格式壞', 1, problems=None)
print('全部過' if not bad else f'{bad} 項不過'); sys.exit(bool(bad))
