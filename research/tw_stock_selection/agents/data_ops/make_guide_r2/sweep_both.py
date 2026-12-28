#!/usr/bin/env python3
"""兩支網站程式一起掃：網站狀態 × 今天 × 1 月紀錄 × 2 月紀錄 × 策略帳戶有沒有成交，核下面的原則。只用假帳戶與公開資料複本；不連網。
原則：(1) 不當機（結束碼 0）；(2) 指南列出某月的單，只限該月紀錄是「是」；(3) 每月換股寫「名單已出／等成交紀錄」只限紀錄「是」；
      (4) 「下一次」的下單日不早於今天；(5) 指南沒有「還有負幾天」；(6) 沒交表、沒紀錄時兩頁都不出現假名單的股票（策略帳戶已成交那一列除外）。
用法（研究中心根目錄）：python3 -I -B agents/data_ops/make_guide_r2/sweep_both.py"""
import contextlib, copy, csv, importlib.util, io, itertools, json, re, shutil, sys, tempfile
from pathlib import Path
H = Path(__file__).resolve().parent; R = H.parents[2]; X = R.parents[1] / 'xq_scripts/site/data'; CAL = str(R / 'agents/c4b/calendar/trading_days_2027_v20261226.txt')
def mod(p): s = importlib.util.spec_from_file_location(p.stem, p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
G, N = mod(H / 'make_guide.py'), mod(H.parent / 'make_monthly_r2/make_monthly.py'); base = {n: json.load(open(X / f'{n}.json', encoding='utf-8')) for n in ('status', 'preview', 'trades', 'actions', 'monthly')}
REV = next(m['value'] for m in base['preview']['meta'] if m['label'] == '營收月份'); base['trades']['rows'] = [t for t in base['trades']['rows'] if t['月份'] <= '2026-12']; stock = next(t for t in base['trades']['rows'] if t['類別'] == '個股')
D = {'12': ('2026-12-11', '2026-12-14'), '1': ('2027-01-12', '2027-01-13'), "1'": ('2027-01-18', '2027-01-19'), '2': ('2027-02-12', '2027-02-15'), '3': ('2027-03-11', '2027-03-12')}
ST = [('12', '1'), ('12', "1'"), ('12', '2'), ('1', '2'), ("1'", '2'), ('2', '3')]; DAYS = ['2027-01-11', '2027-01-12', '2027-01-13', '2027-01-14', '2027-01-18', '2027-01-19', '2027-01-20', '2027-02-11', '2027-02-12', '2027-02-13', '2027-02-15', '2027-02-16', '2027-03-01']
L1 = [None, '是', '否', '延後', '延後是', '延後否']; L2 = [None, '是', '否']; T = Path(tempfile.mkdtemp(prefix='sweep_')); (T / 'o/orders').mkdir(parents=True); n = stale = 0; bad = []
json.dump({'現金': 1}, open(T / 'o/account.json', 'w')); (T / 'o/holdings.csv').write_text('代號,股數\n9993,1000\n', encoding='utf-8')
def order(s, e, tag): return {'訊號日': s, '預計執行日': e, '營收月份': REV, '下單表': [{'動作': '買進', '代號': '9992', '名稱': tag, '股數': 1}]}
for (a, b), day, l1, l2, tr in itertools.product(ST, DAYS, L1, L2, (0, 1)):
    if day < D[a][0] or (l2 and day < D['2'][0]) or (l1 and day < D['1'][0]) or ((a == "1'" or b == "1'") and not (l1 or '').startswith('延後')) or (l1 in ('延後是', '延後否') and (day < D["1'"][0] or a in ('12', '1'))): continue
    if l1 in ('是', '否') and "1'" in (a, b): continue
    n += 1; s = dict(zip(('本月訊號日', '本月執行日', '下次訊號日', '下次執行日'), D[a] + D[b])); db = copy.deepcopy(base); db['status']['rows'][0].update(s, 今天=day); m = D[a][0][:7]; tag = f'假買{m}'
    db['actions']['rows'] = [{'動作': '買進', '代號': '9992', '名稱': tag, '原因': ''}] if m != '2026-12' else db['actions']['rows']
    traded = bool(tr) and m != '2026-12' and day >= D[a][1]
    if traded: db['trades']['rows'].append(dict(stock, 月份=m, 成交日=D[a][1], 動作='買進', 代號='9992', 名稱=tag))
    for k, v in db.items(): json.dump(v, open(T / f'{k}.json', 'w', encoding='utf-8'), ensure_ascii=False)
    for f in (T / 'o/orders').glob('*'): f.unlink()
    if m != '2026-12': json.dump(order(*D[a], tag), open(T / f'o/orders/owner_orders_{m}.json', 'w', encoding='utf-8'), ensure_ascii=False)
    rows = [('2026-12', D['12'][0], '是', '')] + ([('2027-01', D['1'][0], l1[:2] if l1.startswith('延') else l1, '其他')] if l1 else []) + ([('2027-01', D["1'"][0], l1[2:], '其他')] if l1 in ('延後是', '延後否') else []) + ([('2027-02', D['2'][0], l2, '其他')] if l2 else [])
    with open(T / 'log.csv', 'w', encoding='utf-8', newline='') as fh: w = csv.writer(fh); w.writerow(['月份', '原定出名單日', '下單表交出', '原因']); w.writerows(rows)
    last = {r[0]: r[2] for r in rows}; yes = last.get(m) == '是'; why = []
    stale += (st := any(v == '是' and k > m for k, v in last.items()))      # 後面的月份已有交表、網站卻還停在前面：依規定和舊版逐字相同，不判
    if st: continue
    try:
        with contextlib.redirect_stdout(io.StringIO()): G.main(str(T), str(T / 'o'), str(T / 'log.csv')); N.main(str(T), str(T / 'o'), str(T / 'full.json'), [CAL], str(T / 'log.csv'))
        g, o, f = (json.load(open(T / x, encoding='utf-8')) for x in ('guide.json', 'guide_orders.json', 'full.json')); gt = json.dumps(g, ensure_ascii=False); h = next(x['value'] for x in f['meta'] if x['label'] == '重點'); rm = {r['月份']: r for r in f['rows']}
        if tag in json.dumps(o, ensure_ascii=False) and not yes: why.append('指南列了沒交出的單')
        if ('照下面的下單表' in gt or '名單已出' in gt) and not yes: why.append('指南叫人照單下')
        if re.search(r'還有 -', gt): why.append('指南寫負的天數')
        if any(r['狀態'] in ('名單已出', '等成交紀錄') and last.get(r['月份']) != '是' for r in f['rows']): why.append('每月寫名單已出')
        nx = [r for r in f['rows'] if r['狀態'] == '下一次']
        if len(nx) != 1 or (nx[0]['下單日'] != '還沒確定' and nx[0]['下單日'] < day): why.append('下一次是過去日期')
        if not traded and not yes and tag in json.dumps(f, ensure_ascii=False): why.append('每月列了沒交出的買賣')
        if len(rm) != len(f['rows']): why.append('月份重複')
        if not yes and m != '2026-12' and rm[m]['你的帳戶'] not in ('沒有下單表', '還沒有紀錄', '—'): why.append('你的帳戶欄不對')
    except (Exception, SystemExit) as e: why.append(f'{type(e).__name__} {str(e)[:80]}')
    if why: bad.append((a, b, day, l1, l2, tr, why))
shutil.rmtree(T); print(n - stale, '種組合，', len(bad), '種不過；另有', stale, '種是有交表但網站沒更新，不判'); [print(x) for x in bad[:25]]; sys.exit(1 if bad else 0)
