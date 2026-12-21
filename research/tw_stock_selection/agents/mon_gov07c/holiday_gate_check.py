#!/usr/bin/env python3
"""MON（D-225 補充）：2314、3055、2722 三檔在事件後各訊號日的兩個進場門檻（還原收盤 > 60 日均線；20 日漲幅 > 10%），
以「引擎現行記法」與「更正後」各算一次，看門檻判定有沒有翻面。只讀既有檔：歷史重播驗收的日 K 倉庫（與正式輸入逐檔相同）、
除權息與減資事件封存檔。不 import 引擎、不產生名單、不算任何策略績效。算式照 cslib.Panel（L194～210）、s2lib L33～35、s3lib L21 手寫：
  參考價＝收盤 − 漲跌價差（除權息日且漲跌價差為 0 → 收盤 − 事件參考價；減資恢復買賣日 → 收盤 − 事件參考價）；日報酬＝收盤 ÷ 參考價 − 1；
  還原指數 G＝日報酬累乘；門檻一＝G > 最近 60 個交易日 G 的平均；門檻二＝G ÷ 20 個交易日前的 G − 1 > 0.10。
用法：python3 -I -B holiday_gate_check.py <組好的日 K 倉庫> <輸出 json>"""
import sys, os, csv, gzip, io, json, subprocess
from pathlib import Path
R = Path(__file__).resolve().parents[2]
REPO, OUT = sys.argv[1], sys.argv[2]
env = dict(PATH=os.environ.get('PATH', '/usr/bin:/bin'), GIT_NO_LAZY_FETCH='1')
g = lambda *a, inp=None: subprocess.run(['git', '--no-optional-locks', '-c', 'gc.auto=0', '-C', REPO, *a], capture_output=True, input=inp, env=env, check=True).stdout
ls = {l.split('\t')[1].rsplit('/', 1)[1][:10]: l.split()[2] for l in g('ls-tree', 'HEAD', 'data/universe/daily/').decode().strip().split('\n')}
days = sorted(ls)
CASES = [dict(code='2314', event_resume='2016-09-29', correct=0.100, sig=['2016-10-12', '2016-11-11', '2016-12-13', '2017-01-11']),
         dict(code='3055', event_resume='2016-09-29', correct=0.0066, sig=['2016-10-12', '2016-11-11', '2016-12-13', '2017-01-11']),
         dict(code='2722', event_resume='2024-10-04', correct=-0.0205, sig=['2024-10-14', '2024-11-12', '2024-12-11', '2025-01-10', '2025-02-11'])]
tw = {}
for f in sorted((R / 'raw/twt49u/twse-exright').glob('*/*.csv.gz')):
    for r in csv.DictReader(io.StringIO(gzip.open(f, 'rb').read().decode('utf-8'))):
        tw[(r['date'], r['code'])] = float(r['ref_price'])
rd = {(r['date'], r['code']): float(r['ref_price']) for r in csv.DictReader(open(R / 'raw/twse_reduce/twse_reduce_events.csv', encoding='utf-8'))}
res = []
for c in CASES:
    i1 = max(i for i, d in enumerate(days) if d <= c['sig'][-1]); i0 = days.index(c['event_resume']) - 150
    win = days[i0:i1 + 1]
    buf = g('cat-file', '--batch', inp=''.join(ls[d] + '\n' for d in win).encode()); pos = 0; rows = {}
    for d in win:
        nl = buf.index(b'\n', pos); n = int(buf[pos:nl].split()[2]); body = buf[nl + 1:nl + 1 + n].decode('utf-8'); pos = nl + 1 + n + 1
        hit = [x.split(',') for x in body.split('\n')[1:] if x.split(',')[2:3] == [c['code']]]
        rows[d] = hit[0] if hit else None
    def series(fix):
        G = []; cur = 1.0; prev = None; evr = None; note = []
        for d in win:
            x = rows[d]; r = 0.0
            try:
                C = float(x[8]) if x else float('nan')
            except ValueError:
                C = float('nan')
            if C == C and C > 0:
                try:
                    chg = float(x[11])
                except ValueError:
                    chg = float('nan')
                if (d, c['code']) in tw and (chg != chg or chg == 0):
                    chg = C - tw[(d, c['code'])]; note.append((d, 'exright'))
                if (d, c['code']) in rd:
                    chg = C - rd[(d, c['code'])]; note.append((d, 'reduce'))
                ref = C - chg if chg == chg else float('nan')
                r = C / ref - 1 if ref == ref and ref > 0 else float('nan')
                if r != r or abs(r) > 0.5:
                    r = C / prev - 1 if prev else 0.0
                if d == c['event_resume']:
                    evr = r
                    if fix:
                        r = c['correct']
                prev = C
            cur *= 1 + r; G.append(cur)
        return G, evr, note
    Gw, evr, note = series(False); Gc, _, _ = series(True)
    out = dict(code=c['code'], event_resume_day=c['event_resume'], engine_style_return_on_that_day=round(evr, 4) if evr is not None else None, corrected_return=c['correct'],
               n_days_without_row=sum(1 for d in win if rows[d] is None), fixes_applied=[n for n in note if n[0] >= win[60]], signal_days=[])
    for s in c['sig']:
        k = win.index(s); gap = k - win.index(c['event_resume'])
        row = dict(signal_day=s, trading_days_after_event=gap)
        for nm, G in (('engine', Gw), ('corrected', Gc)):
            ma = sum(G[k - 59:k + 1]) / 60; row[nm] = dict(G_over_MA60=round(G[k] / ma, 4), pass_MA60=G[k] > ma, RET20=round(G[k] / G[k - 20] - 1, 4), pass_RET20=G[k] / G[k - 20] - 1 > 0.10)
        row['MA60_flips'] = row['engine']['pass_MA60'] != row['corrected']['pass_MA60']; row['RET20_flips'] = row['engine']['pass_RET20'] != row['corrected']['pass_RET20']
        out['signal_days'].append(row)
    res.append(out)
Path(OUT).write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
for o in res:
    print(o['code'], 'engine-style event-day return', o['engine_style_return_on_that_day'], 'corrected', o['corrected_return'], 'missing rows', o['n_days_without_row'], o['fixes_applied'])
    for r in o['signal_days']:
        print('  ', r['signal_day'], r['trading_days_after_event'], 'engine', r['engine'], '| corrected', r['corrected'], '| flips', r['MA60_flips'], r['RET20_flips'])
