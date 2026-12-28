#!/usr/bin/env python3
"""settle_gate.py 的測試（全用暫存假資料）。python3 -I -B test_settle_gate.py"""
import csv, hashlib, json, os, shutil, subprocess, sys, tempfile
G = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'settle_gate.py'); n = [0, 0]
C = ['月份', '原定出名單日', '記錄時間', '名單狀態', '有分數公司數', '下單表交出', '原因', '名單檔雜湊', '記錄人']
T = tempfile.mkdtemp(prefix='settle_gate_')


def run(name, want, rows, word='', lists=True, sig='2027-01-12', ssig=None, cols=C, more=(), tamper=False, ex='2027-01-13', month='2027-01'):
    d = tempfile.mkdtemp(dir=T); body = json.dumps(dict(sig_date=sig, status='有訊號'), ensure_ascii=False); h = hashlib.sha256(body.encode()).hexdigest()[:12]
    if lists:
        open(f'{d}/{month}.json', 'w', encoding='utf-8').write(body + (' ' if tamper else '')); json.dump(dict(sig_date=ssig or sig, status='有訊號'), open(f'{d}/{month}_strategy.json', 'w', encoding='utf-8'))
    if rows is not None:
        with open(f'{d}/l.csv', 'w', encoding='utf-8', newline='') as f:
            w = csv.writer(f); w.writerow(cols)
            for m, s, t, y in rows: w.writerow([m, s, t, '有訊號', 600, y, '' if y != '否' else '獨立重算不符', h, '測試'])
    snap = lambda: sorted((p, open(f'{d}/{p}', 'rb').read()) for p in os.listdir(d)); before = snap()
    r = subprocess.run([sys.executable, '-I', '-B', G, '--month', month, '--exec-date', ex, '--log', d + '/l.csv', '--lists', d, *more], capture_output=True, text=True)
    ok = r.returncode == want and word in r.stdout and before == snap()
    n[not ok] += 1; print('通過' if ok else '失敗', name, r.returncode, '' if ok else r.stdout + r.stderr[-300:])


J, N = ('2027-01', '2027-01-12', '2027-01-12 22:50'), ('2026-12', '2026-12-11', '2026-12-28 12:58', '是')
run('有交', 0, [N, (*J, '是')], '可以結算')
run('沒交', 10, [N, (*J, '否')], '永遠不補')
run('延後', 10, [N, (*J, '延後')], '照新日期結算')
run('沒有這個月的紀錄（上個月是「是」也不行）', 11, [N], '查前一晚的交表訊息')
run('同月先「是」後「否」：看最後一列', 10, [(*J, '是'), (*J, '否')])
run('同晚先「否」後「是」', 0, [(*J, '否'), ('2027-01', '2027-01-12', '2027-01-12 23:20', '是')])
run('隔天看過股價才改成「是」', 11, [(*J, '否'), ('2027-01', '2027-01-12', '2027-01-13 15:00', '是')], '稽核部')
run('下單日 09:00 整才記', 11, [('2027-01', '2027-01-12', '2027-01-13 09:00', '是')], '稽核部')
run('沒寫記錄時間', 11, [('2027-01', '2027-01-12', '', '是')], '稽核部')
run('補記但稽核部核過', 0, [('2027-01', '2027-01-12', '2027-01-13 15:00', '是')], more=['--audited-late'])
run('「否」不能用 --audited-late 放行', 10, [(*J, '否')], more=['--audited-late'])
run('名單檔不在', 11, [(*J, '是')], '自己重算', lists=False)
run('名單檔被換過', 11, [(*J, '是')], '雜湊不同', tamper=True)
run('策略版名單日期不同', 11, [(*J, '是')], '策略版', ssig='2027-01-11')
run('延後以後，新日期有交表：照新下單日', 0, [(*J, '延後'), ('2027-01', '2027-01-18', '2027-01-18 22:40', '是')], sig='2027-01-18', ex='2027-01-19')
run('延後以後，誤用原下單日', 11, [(*J, '延後'), ('2027-01', '2027-01-18', '2027-01-18 22:40', '是')], sig='2027-01-18', ex='2027-01-13')
run('紀錄檔不在', 1, None)
run('欄位不對', 1, [(*J, '是')], cols=['x'] + C[1:])
run('看不懂的值', 1, [(*J, '有')])
shutil.rmtree(T); print(f'{n[0]} 過、{n[1]} 不過'); sys.exit(bool(n[1]))
