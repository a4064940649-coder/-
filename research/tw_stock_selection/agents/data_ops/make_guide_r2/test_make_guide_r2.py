#!/usr/bin/env python3
"""make_guide.py 候選版（D-501）測試。只用公開的 status、preview、trades 複本加假帳戶；不讀 state/owner，不讀正式的 guide.json、guide_orders.json；輸出只在暫存、測完刪除；不連網。
用法（研究中心根目錄）：python3 -I -B agents/data_ops/make_guide_r2/test_make_guide_r2.py [新版程式路徑]"""
import copy, csv, json, shutil, subprocess, sys, tempfile
from pathlib import Path
H = Path(__file__).resolve().parent; R = H.parents[2]; X = R.parents[1] / 'xq_scripts/site/data'; OLD = H / 'make_guide_before.py'; NEW = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else H / 'make_guide.py'
COLS = ["月份", "原定出名單日", "記錄時間", "名單狀態", "有分數公司數", "下單表交出", "原因", "名單檔雜湊", "記錄人"]
T = Path(tempfile.mkdtemp(prefix='mg_r2_')); base = {n: json.load(open(X / f'{n}.json', encoding='utf-8')) for n in ('status', 'preview', 'trades')}; k = bad = 0
base['trades']['rows'] = [t for t in base['trades']['rows'] if t['月份'] <= '2026-12']; REV = next((m['value'] for m in base['preview']['meta'] if m['label'] == '營收月份'), None)
DEC = dict(本月訊號日='2026-12-11', 本月執行日='2026-12-14', 下次訊號日='2027-01-12', 下次執行日='2027-01-13'); JAN = dict(本月訊號日='2027-01-12', 本月執行日='2027-01-13', 下次訊號日='2027-02-12', 下次執行日='2027-02-15')
FEB = dict(本月訊號日='2027-02-12', 本月執行日='2027-02-15', 下次訊號日='2027-03-11', 下次執行日='2027-03-12'); DEC2 = dict(DEC, 下次訊號日='2027-02-12', 下次執行日='2027-02-15')
D12, J1, F1 = ('2026-12', '2026-12-11', '是', ''), ('2027-01', '2027-01-12', '是', ''), ('2027-02', '2027-02-12', '是', ''); N1, NX = ('2027-01', '2027-01-12', '否', '資料不足'), ('2027-01', '2027-01-12', '否', '獨立重算不符'); L1 = ('2027-01', '2027-01-12', '延後', '')
def order(sig, exe, drill=False): return {'訊號日': sig, '預計執行日': exe, '營收月份': REV, '演練': drill, '下單表': [{'動作': a, '代號': c, '名稱': n, '股數': 1234, '整張數': 1, '零股數': 234, '掛單價': 77.7, '約金額': 95872, '備註': '假'} for a, c, n in (('賣出', '9991', '假賣'), ('買進', '9992', '假買'))]}
def run(prog, st, today, log, orders=None, hold='代號,股數\n', rawlog=None, traded=()):
    global k
    k += 1; d = T / str(k); (d / 'o/orders').mkdir(parents=True); b = copy.deepcopy(base); b['status']['rows'][0].update(st, 今天=today); b['trades']['rows'] += [dict(b['trades']['rows'][0], 月份=m) for m in traded]
    for n, v in b.items(): json.dump(v, open(d / f'{n}.json', 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump({'現金': 654321, '截至': '2026-12-14'}, open(d / 'o/account.json', 'w', encoding='utf-8')); (d / 'o/holdings.csv').write_text(hold, encoding='utf-8')
    for m, o in (orders or {}).items(): json.dump(o, open(d / f'o/orders/owner_orders_{m}.json', 'w', encoding='utf-8'), ensure_ascii=False)
    if rawlog is not False:
        with open(d / 'log.csv', 'w', encoding='utf-8', newline='') as fh:
            if rawlog: fh.write(rawlog)
            else: w = csv.writer(fh); w.writerow(COLS); [w.writerow([m, s, 't', '有訊號', '566', y, why, '', '測']) for m, s, y, why in log]
    r = subprocess.run([sys.executable, '-I', '-B', str(prog), str(d), str(d / 'o')] + ([] if prog == OLD else [f'--nolist={d}/log.csv']), capture_output=True, text=True)
    f = [(d / n).read_bytes() if (d / n).exists() else None for n in ('guide.json', 'guide_orders.json')]
    return dict(rc=r.returncode, err=r.stderr, out=r.stdout, f=f, g=json.loads(f[0]) if f[0] else None, o=json.loads(f[1]) if f[1] else None)
def ck(name, ok, extra=''):
    global bad
    bad += not ok; print(('過' if ok else '不過'), name, extra if not ok else '')
M = lambda r, l: next(m['value'] for m in r['g']['meta'] if m['label'] == l); NOWORDS = ('假賣', '假買', '77.7', '照下面的下單表', '名單已出', '今天開盤換股', '已執行', '試算買進', '試算賣出', '送整張的單')
def same(name, *a, **kw):
    o, n = run(OLD, *a, **kw), run(NEW, *a, **kw); ck('相同 ' + name, o['rc'] == n['rc'] == 0 and o['f'] == n['f'] and o['out'] == n['out'], f"{o['rc']} {n['rc']} {n['err'][-200:]}")
def off(name, r, stage, start, has=''):      # 不列任何單的共同條件
    ck(name, r['rc'] == 0 and r['o']['rows'] == [] and M(r, '階段') == stage and M(r, '重點').startswith(start) and has in M(r, '重點') and M(r, '下單表來源').startswith('沒有下單表') and not any(w in b''.join(r['f']).decode() for w in NOWORDS), f"rc={r['rc']} {r['err'][-150:]} {M(r, '階段') + M(r, '重點') if r['g'] else ''}")
clean = lambda name, r, has='2/12': off('沒交表 ' + name, r, '本月沒有交出下單表', '1 月沒有交出下單表，原因：', has); nolog = lambda name, r, m='1': off('忘了記 ' + name, r, '還沒有紀錄', f'{m} 月有沒有交出下單表，還沒有紀錄。沒有收到下單表，就不要照網頁下單。')
OJ = {'2027-01': order('2027-01-12', '2027-01-13')}; OD = {'2026-12': order('2026-12-11', '2026-12-14')}; OF = {'2027-02': order('2027-02-12', '2027-02-15')}; HH = '代號,股數\n9993,1000\n'
for nm, h in (('空手', '代號,股數\n'), ('有持股', HH)):
    for t, a in (('今天的狀態（平常日）', ({}, base['status']['rows'][0]['今天'], [D12])), ('12 月剛換完、列已執行的表', (DEC, '2026-12-28', [D12], OD)), ('1/12 白天、今天是出名單日', (DEC, '2027-01-12', [D12])), ('1/12 出名單當晚', (JAN, '2027-01-12', [D12, J1], OJ)),
                 ('1/13 下單日早上與盤中', (JAN, '2027-01-13', [D12, J1], OJ)), ('1/14 下單日之後', (JAN, '2027-01-14', [D12, J1], OJ)), ('1/25 平常日', (JAN, '2027-01-25', [D12, J1], OJ)), ('1/13 有交表、網站還停在 12 月', (DEC, '2027-01-13', [D12, J1], OJ))): same(f'{nm}：{t}', *a, hold=h)
same('下單表是演練用的', JAN, '2027-01-13', [D12, J1], {'2027-01': order('2027-01-12', '2027-01-13', True)}); same('1 月沒交、2 月有交，2/15 照正式表', FEB, '2027-02-15', [D12, NX, F1], OF)
for t, a in (('1：表檔還在，當晚', (JAN, '2027-01-12', [D12, NX], OJ)), ('2：表檔還在，下單日早上', (JAN, '2027-01-13', [D12, NX], OJ)), ('3：表檔還在，過了下單日', (JAN, '2027-01-20', [D12, NX], OJ)), ('4：沒有表檔，下單日早上', (JAN, '2027-01-13', [D12, N1])), ('5：沒有名單檔，下次已改 2 月', (DEC2, '2027-01-14', [D12, N1], OD))): clean(t, run(NEW, *a)); clean(t + '（有持股）', run(NEW, *a, hold=HH))
clean('6：沒有名單檔，網站停在 12 月', run(NEW, DEC, '2027-01-14', [D12, N1], OD), '每個月換什麼股票'); clean('7：同上、當晚', run(NEW, DEC, '2027-01-12', [D12, N1], OD), '每個月換什麼股票')
ck('原因用白話', '兩邊算出來的名單不一樣' in M(run(NEW, JAN, '2027-01-13', [D12, NX], OJ), '重點')); clean('8：策略帳戶自己有成交', run(NEW, JAN, '2027-01-20', [D12, NX], OJ, traded=['2027-01']))
for day in ('2027-01-12', '2027-01-13', '2027-01-14'): nolog(f'表檔還在，{day}', run(NEW, JAN, day, [D12], OJ)); nolog(f'沒有表檔，{day}', run(NEW, JAN, day, [D12], hold=HH))
for day in ('2027-01-13', '2027-01-25'): nolog(f'策略帳戶已有成交，{day}', run(NEW, JAN, day, [D12], OJ, traded=['2027-01']))
nolog('沒有名單檔，下單日早上', run(NEW, DEC, '2027-01-13', [D12], OD)); nolog('1 月沒交、2 月忘了記', run(NEW, FEB, '2027-02-12', [D12, NX], OF), '2')
r = run(NEW, dict(JAN), '2027-02-12', [D12, NX], OJ); ck('到了 2 月出名單日白天：回到平常流程，不把沒交出的表當已執行', r['rc'] == 0 and M(r, '階段') == '今天是訊號日' and '假買' not in r['f'][1].decode(), r['err'][-200:])
off('延後：新日期還沒定', run(NEW, DEC, '2027-01-14', [D12, L1], OD), '延後', '原定 1/12 出名單', '還沒確定'); off('延後：表檔還在也不列', run(NEW, JAN, '2027-01-13', [D12, L1], OJ), '延後', '原定 1/12 出名單', '還沒確定'); off('延後：已有新日期', run(NEW, dict(DEC, 下次訊號日='2027-01-18', 下次執行日='2027-01-19'), '2027-01-14', [D12, L1], OD), '延後', '原定 1/12 出名單', '改成 1/18')
LATE2 = dict(DEC, 下次訊號日='2027-01-18', 下次執行日='2027-01-19'); JAN2 = dict(JAN, 本月訊號日='2027-01-18', 本月執行日='2027-01-19'); O2 = {'2027-01': order('2027-01-18', '2027-01-19')}
nolog('延後的新日期過了沒補記，網站停在 1/18', run(NEW, LATE2, '2027-01-20', [D12, L1], OD)); nolog('延後的新日期過了沒補記，網站已走到 2 月', run(NEW, DEC2, '2027-01-20', [D12, L1], OD))
for day in ('2027-01-18', '2027-01-19', '2027-01-25'): nolog(f'延後後名單檔已產生、沒補記，{day}', run(NEW, JAN2, day, [D12, L1], O2))
r = run(NEW, LATE2, '2027-01-18', [D12, L1], OD); ck('延後：新的出名單日白天回到平常流程', r['rc'] == 0 and M(r, '階段') == '今天是訊號日', r['err'][-200:])
same('延後後補交：1/19 照正式表', dict(JAN, 本月訊號日='2027-01-18', 本月執行日='2027-01-19'), '2027-01-19', [D12, L1, ('2027-01', '2027-01-18', '是', '')], {'2027-01': order('2027-01-18', '2027-01-19')})
for name, raw in (('紀錄檔不在', False), ('欄位不對', '月份,別的\n2026-12,x\n'), ('有看不懂的列', ','.join(COLS) + '\n2026-12,2026-12-11,t,x,1,大概,,,測\n'), ('空檔', ' ')): r = run(NEW, DEC, '2027-01-11', [], rawlog=raw); ck(f'{name}：停下、不寫檔', r['rc'] == 1 and r['f'] == [None, None], str(r['rc']))
a, b = ((H / 'make_guide.py').read_text(encoding='utf-8'), (H.parent / 'make_monthly_r2/make_monthly.py').read_text(encoding='utf-8')); cut = lambda s: s[s.index('def read_log'):s.index('\n\n\n', s.index('def read_log'))]; lt = lambda s: s[s.index('def late_of'):s.index('\n\n\n', s.index('def late_of'))]; w = lambda s: s[s.index('WHY = {'):s.index('}', s.index('WHY = {'))]
ck('讀紀錄與原因對照，兩支程式逐字相同', cut(a) == cut(b) and w(a) == w(b) and lt(a) == lt(b)); shutil.rmtree(T); print('全部通過' if not bad else f'{bad} 項不過'); sys.exit(1 if bad else 0)
