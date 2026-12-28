#!/usr/bin/env python3
"""make_monthly.py 候選版（D-500 ③）測試。只用公開的網站資料複本加假資料；帳戶資料夾是空的或假的，不讀 state/owner；不連網、不改任何正式檔。
用法（研究中心根目錄）：python3 -I -B agents/data_ops/make_monthly_r2/test_make_monthly_r2.py [新版程式路徑]"""
import copy, csv, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
R = Path(__file__).resolve().parents[3]; X = R.parents[1] / 'xq_scripts/site'; NEW = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent / 'make_monthly.py'
OLD = Path(__file__).resolve().parent / 'make_monthly_before.py'; CAL = R / 'agents/c4b/calendar/trading_days_2027_v20261226.txt'
COLS = ["月份", "原定出名單日", "記錄時間", "名單狀態", "有分數公司數", "下單表交出", "原因", "名單檔雜湊", "記錄人"]
T = Path(tempfile.mkdtemp(prefix='mm_r2_')); base = {n: json.load(open(X / f'data/{n}.json', encoding='utf-8')) for n in ('status', 'trades', 'actions', 'monthly')}; k = 0; bad = 0
DEC = dict(本月訊號日='2026-12-11', 本月執行日='2026-12-14', 下次訊號日='2027-01-12', 下次執行日='2027-01-13'); JAN = dict(本月訊號日='2027-01-12', 本月執行日='2027-01-13', 下次訊號日='2027-02-12', 下次執行日='2027-02-15')
FEB = dict(本月訊號日='2027-02-12', 本月執行日='2027-02-15', 下次訊號日='2027-03-11', 下次執行日='2027-03-12'); D12 = ('2026-12', '2026-12-11', '是', '')
A = lambda act, c, n: {'動作': act, '代號': c, '名稱': n, '原因': '跌破季線' if act == '賣出' else ''}
TR = [A('賣出', '9991', '假賣'), A('買進', '9992', '假買'), A('續抱', '9993', '假抱')]; KEEP = [A('續抱', '9993', '假抱')]
stock = copy.deepcopy(next(t for t in base['trades']['rows'] if t['類別'] == '個股')); FT = lambda m, d, act, c, n: dict(stock, 月份=m, 成交日=d, 動作=act, 代號=c, 名稱=n)
def run(prog, st, today, log, acts=None, trades=(), old=None, order=None, rawlog=None):
    global k
    k += 1; d = T / str(k); (d / 'o/orders').mkdir(parents=True); b = copy.deepcopy(base); b['status']['rows'][0].update(st, 今天=today)
    b['trades']['rows'] = [t for t in b['trades']['rows'] if t['月份'] <= '2026-12'] + list(trades); b['actions']['rows'] = acts if acts is not None else b['actions']['rows']
    if old: b['monthly'] = old
    for n, v in b.items(): json.dump(v, open(d / f'{n}.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if order: json.dump({'下單表': [{'動作': '買進', '名稱': '假單'}]}, open(d / f'o/orders/owner_orders_{order}.json', 'w', encoding='utf-8'), ensure_ascii=False)
    if rawlog is not False:
        with open(d / 'log.csv', 'w', encoding='utf-8', newline='') as fh:
            if rawlog: fh.write(rawlog)
            else:
                w = csv.writer(fh); w.writerow(COLS); [w.writerow([m, s, 't', '有訊號', '566', y, why, '', '測']) for m, s, y, why in log]
    before = (d / 'monthly.json').read_bytes(); cmd = [sys.executable, '-I', '-B', str(prog), str(d), str(d / 'o'), str(d / 'full.json'), str(CAL)] + ([] if prog == OLD else [f'--nolist={d}/log.csv'])
    r = subprocess.run(cmd, capture_output=True, text=True); pub = (d / 'monthly.json').read_bytes(); full = (d / 'full.json').read_bytes() if (d / 'full.json').exists() else None
    return dict(rc=r.returncode, err=r.stderr, pub=pub, full=full, untouched=pub == before, j=json.loads(pub), out=r.stdout)
def ck(name, ok, extra=''):
    global bad
    bad += not ok; print(('過' if ok else '不過'), name, extra if not ok else '')
def row(r, m): return next((x for x in r['j']['rows'] if x['月份'] == m), None)
def head(r): return next(m['value'] for m in r['j']['meta'] if m['label'] == '重點')
def clean(r, m, today, name):          # 共同條件
    x = row(r, m); txt = r['pub'].decode() + (r['full'] or b'').decode(); n = next((y for y in r['j']['rows'] if y['狀態'] == '下一次'), {'下單日': ''}); f = next(y for y in json.loads(r['full'])['rows'] if y['月份'] == m) if r['full'] else {}
    ck(name, r['rc'] == 0 and x and x['狀態'] == '本月沒有交出下單表' and '原因：' in x['說明'] and '名單已出' not in txt and '等成交紀錄' not in txt and '不用買賣' not in txt and (n['下單日'] >= today or n['下單日'] == '還沒確定')
       and f.get('你的帳戶') == '沒有下單表' and '你的帳戶' not in x and head(r).startswith(f'{int(m[5:])} 月沒有交出下單表') and '沒換股' not in txt, f"rc={r['rc']} {r['err'][-150:]} {x} {head(r) if r['rc'] == 0 else ''}")
same = lambda name, *a, **kw: (lambda o, n: ck(name, o['rc'] == n['rc'] == 0 and o['pub'] == n['pub'] and o['full'] == n['full'] and o['out'] == n['out'], f"{o['rc']} {n['rc']} {n['err'][-200:]}"))(run(OLD, *a, **kw), run(NEW, *a, **kw))
# 一、有交表：新舊逐位元相同
J1 = ('2027-01', '2027-01-12', '是', '')
same('相同：現在的網站資料（2026-11、2026-12 與之後各月）', {}, base['status']['rows'][0]['今天'], [D12]); same('相同：1/11，還沒出名單', DEC, '2027-01-11', [D12]); same('相同：1/13 當天早上、有交表、網站還沒更新', DEC, '2027-01-13', [D12, J1])
same('相同：1/12 晚上名單已出、有買賣', JAN, '2027-01-12', [D12, J1], TR, order='2027-01'); same('相同：1/12 晚上名單已出、真的不用買賣', JAN, '2027-01-12', [D12, J1], KEEP, order='2027-01')
same('相同：1/14 等成交紀錄', JAN, '2027-01-14', [D12, J1], TR, order='2027-01'); same('相同：1/14 真的不用買賣，仍寫已換', JAN, '2027-01-14', [D12, J1], KEEP, order='2027-01')
B = [FT('2027-01', '2027-01-13', '買進', '9992', '假買')]; same('相同：1/20 成交後已換', JAN, '2027-01-20', [D12, J1], TR, trades=B, order='2027-01')
o1 = run(OLD, JAN, '2027-01-14', [], KEEP); same('相同：2 月，1 月真的不用買賣那一列要留著', FEB, '2027-02-16', [D12, J1, ('2027-02', '2027-02-12', '是', '')], TR, trades=[FT('2027-02', '2027-02-15', '買進', '9994', '假二')], old=o1['j'])
# 二、沒交表
N1 = ('2027-01', '2027-01-12', '否', '資料不足'); NX = ('2027-01', '2027-01-12', '否', '獨立重算不符')
clean(run(NEW, JAN, '2027-01-12', [D12, N1], KEEP, order='2027-01'), '2027-01', '2027-01-12', '沒交表 1：名單檔有、沒有買賣，當晚'); clean(run(NEW, JAN, '2027-01-14', [D12, N1], KEEP), '2027-01', '2027-01-14', '沒交表 2：同上，過了下單日')
clean(run(NEW, DEC, '2027-01-14', [D12, N1]), '2027-01', '2027-01-14', '沒交表 3：沒有名單檔，網站停在 12 月'); clean(run(NEW, dict(DEC, 下次訊號日='2027-02-12', 下次執行日='2027-02-15'), '2027-01-14', [D12, N1]), '2027-01', '2027-01-14', '沒交表 4：沒有名單檔，下一次已改 2 月')
clean(run(NEW, JAN, '2027-01-12', [D12, NX], TR, order='2027-01'), '2027-01', '2027-01-12', '沒交表 5a：名單有買賣、核對不符，當晚'); r5 = run(NEW, JAN, '2027-01-14', [D12, NX], TR, order='2027-01'); clean(r5, '2027-01', '2027-01-14', '沒交表 5b：同上，過了下單日')
ck('沒交表 5c：不列名單上的買賣', '假買' not in r5['full'].decode() and '假賣' not in r5['full'].decode() and '假單' not in r5['full'].decode())
r = run(NEW, FEB, '2027-02-16', [D12, NX, ('2027-02', '2027-02-12', '是', '')], TR, trades=[FT('2027-02', '2027-02-15', '買進', '9994', '假二')], old=r5['j']); ck('之後換了 2 月，1 月那一列還在', r['rc'] == 0 and row(r, '2027-01')['狀態'] == '本月沒有交出下單表' and row(r, '2027-02')['狀態'] == '已換' and head(r).startswith('下一次換股：3/11'), str(r['err'][-200:]))
clean(run(NEW, DEC, '2027-01-13', [D12, N1]), '2027-01', '2027-01-13', '沒交表 3b：沒有名單檔、網站停在 12 月，下單日當天')
w = run(OLD, JAN, '2027-01-14', [], KEEP); r = run(NEW, FEB, '2027-02-16', [D12, N1, ('2027-02', '2027-02-12', '是', '')], TR, trades=[FT('2027-02', '2027-02-15', '買進', '9994', '假二')], old=w['j']); ck('舊版曾把 1 月寫成已換：新版改掉、不重複', r['rc'] == 0 and [x['狀態'] for x in r['j']['rows'] if x['月份'] == '2027-01'] == ['本月沒有交出下單表'])
r = run(NEW, FEB, '2027-02-13', [D12, N1, ('2027-02', '2027-02-12', '否', 'KY示警')], KEEP); clean(r, '2027-02', '2027-02-13', '連續兩個月沒交表'); ck('連續兩個月：說明寫已連續 2 個月；1 月不留過時的下次日期', r['rc'] == 0 and row(r, '2027-02')['說明'].startswith('已連續 2 個月') and '3/11' in row(r, '2027-02')['說明'] and '下次' not in row(r, '2027-01')['說明']); ck('連續兩個月：1 月也留著', r['rc'] == 0 and row(r, '2027-01')['狀態'] == '本月沒有交出下單表' and row(r, '2027-01')['換完的持股'] == row(r, '2026-12')['換完的持股'])
r = run(NEW, JAN, '2027-01-20', [D12, NX], TR, trades=B); ck('沒交表、但策略帳戶有成交：寫明是策略帳戶自己的買賣', r['rc'] == 0 and row(r, '2027-01')['狀態'] == '本月沒有交出下單表' and '策略帳戶自己的買賣' in row(r, '2027-01')['說明'], r['err'][-200:])
o = run(OLD, DEC, '2026-12-28', []); r = run(NEW, DEC, '2027-01-14', [D12, N1]); ck('沒交表時，2026-11、2026-12 兩列仍逐字相同', all(row(o, m) == row(r, m) for m in ('2026-11', '2026-12')))
# 三、延後、沒有紀錄、壞檔
r = run(NEW, DEC, '2027-01-14', [D12, N1]); ck('說明文字照 no_list/README 第五節', row(r, '2027-01')['說明'] == '這個月沒有交出下單表。照流程，舊股票照抱、0050 不動。原因：營收資料沒到齊。下次出名單日：2/12。', str(row(r, '2027-01')))
L1 = ('2027-01', '2027-01-12', '延後', '')
r = run(NEW, DEC, '2027-01-14', [D12, L1]); ck('延後：新日期還沒定', r['rc'] == 0 and row(r, '2027-01')['出名單日'] == '還沒確定' and '還沒確定' in head(r) and '1/12 晚上 10 點' not in head(r), r['err'][-200:] + str(row(r, '2027-01')))
r = run(NEW, dict(DEC, 下次訊號日='2027-01-18', 下次執行日='2027-01-19'), '2027-01-14', [D12, L1]); ck('延後：status 已有新日期', r['rc'] == 0 and row(r, '2027-01')['出名單日'] == '2027-01-18' and '1/18' in head(r), r['err'][-200:])
def nolog(name, r, m, bad_words=('假買', '假賣', '假單', '假抱')):
    x = row(r, m); txt = (r['pub'] + (r['full'] or b'')).decode(); ck(name, r['rc'] == 0 and x['狀態'] == '還沒有紀錄' and x['買進'] == x['賣出'] == '等更新' and head(r).startswith(f'{int(m[5:])} 月有沒有交出下單表，還沒有紀錄。沒有收到下單表，就不要照網頁下單。') and not any(w in txt for w in bad_words + ('名單已出', '等成交紀錄', '不用買賣')), f"rc={r['rc']} {r['err'][-200:]} {x} {head(r) if r['full'] else ''}")
for day in ('2027-01-12', '2027-01-13', '2027-01-14'): nolog(f'忘了記：1 月名單檔有買賣，{day}', run(NEW, JAN, day, [D12], TR, order='2027-01'), '2027-01'); nolog(f'忘了記：1 月名單檔沒有買賣，{day}', run(NEW, JAN, day, [D12], KEEP, order='2027-01'), '2027-01')
nolog('忘了記：沒有名單檔，下單日早上', run(NEW, DEC, '2027-01-13', [D12]), '2027-01'); r = run(NEW, DEC, '2027-01-14', [D12]); nolog('忘了記：沒有名單檔，過了下單日', r, '2027-01'); ck('忘了記：下一次寫 2 月，不寫過去的日期', row(r, '2027-02')['狀態'] == '下一次' and '1/12 晚上 10 點' not in head(r))
r = run(NEW, FEB, '2027-02-12', [D12, N1], TR, order='2027-02'); nolog('1 月沒交、2 月忘了記', r, '2027-02'); ck('同上：1 月那一列不寫下次日期', '下次出名單日' not in row(r, '2027-01')['說明'])
r = run(NEW, FEB, '2027-02-12', [D12, N1, ('2027-02', '2027-02-12', '是', '')], TR, order='2027-02'); ck('1 月沒交、2 月名單已出當晚：1 月不寫下次日期，頁首照名單已出', r['rc'] == 0 and '下次出名單日' not in row(r, '2027-01')['說明'] and row(r, '2027-02')['狀態'] == '名單已出' and head(r).startswith('名單已出'), r['err'][-200:])
r = run(NEW, FEB, '2027-02-16', [D12, N1, ('2027-02', '2027-02-12', '是', '')], TR, order='2027-02'); ck('同上、等成交紀錄：1 月也不寫下次日期', r['rc'] == 0 and '下次出名單日' not in row(r, '2027-01')['說明'] and row(r, '2027-02')['狀態'] == '等成交紀錄')
mine = lambda r, m: next(x for x in json.loads(r['full'])['rows'] if x['月份'] == m)['你的帳戶']
r = run(NEW, JAN, '2027-01-20', [D12], TR, trades=B, order='2027-01'); o = run(OLD, JAN, '2027-01-20', [], TR, trades=B); ck('忘了記、但策略帳戶已有成交：你的帳戶寫還沒有紀錄，策略帳戶那幾欄照舊', r['rc'] == 0 and mine(r, '2027-01') == '還沒有紀錄' and row(r, '2027-01') == row(o, '2027-01') and '假單' not in r['full'].decode(), r['err'][-200:]); ck('同上：開始記錄以前的 2026-11 不受影響', r['rc'] == 0 and mine(r, '2026-11') == '還沒開始' and mine(r, '2026-12') != '還沒有紀錄')
LATE2 = dict(DEC, 下次訊號日='2027-01-18', 下次執行日='2027-01-19'); JAN2 = dict(JAN, 本月訊號日='2027-01-18', 本月執行日='2027-01-19')
for t, a in (('網站停在 1/18', (LATE2, '2027-01-20', [D12, L1])), ('網站已走到 2 月', (dict(DEC, 下次訊號日='2027-02-12', 下次執行日='2027-02-15'), '2027-01-20', [D12, L1])), ('名單檔已產生、當晚', (JAN2, '2027-01-18', [D12, L1], TR)), ('名單檔已產生、1/25', (JAN2, '2027-01-25', [D12, L1], TR))):
    r = run(NEW, *a); nolog(f'延後的新日期過了沒補記：{t}', r, '2027-01'); ck(f'同上：{t}，下一次是 2 月', r['rc'] == 0 and row(r, '2027-02')['狀態'] == '下一次' and [x['月份'] for x in r['j']['rows']].count('2027-01') == 1)
r = run(NEW, JAN, '2027-01-13', [D12, L1], TR, order='2027-01'); ck('延後、舊名單檔還在：寫還沒確定、不列買賣', r['rc'] == 0 and row(r, '2027-01')['出名單日'] == '還沒確定' and '假買' not in r['full'].decode(), r['err'][-200:])
r = run(NEW, LATE2, '2027-01-18', [D12, L1]); ck('延後：新的出名單日當天仍寫下一次 1/18', r['rc'] == 0 and '1/18' in head(r) and row(r, '2027-01')['狀態'] == '下一次')
r = run(NEW, FEB, '2027-02-12', [D12, L1, ('2027-02', '2027-02-12', '是', '')], TR, order='2027-02'); ck('1 月延後一直沒補記、2 月有交表：頁首照 2 月名單已出，1 月寫還沒有紀錄', r['rc'] == 0 and head(r).startswith('名單已出') and row(r, '2027-01')['狀態'] == '還沒有紀錄', r['err'][-200:] + (head(r) if r['full'] else ''))
same('相同：延後後補交，1/19 名單已出', JAN2, '2027-01-19', [D12, L1, ('2027-01', '2027-01-18', '是', '')], TR, order='2027-01')
for name, raw in (('紀錄檔不在', False), ('欄位不對', '月份,別的\n2026-12,x\n'), ('有看不懂的列', ','.join(COLS) + '\n2026-12,2026-12-11,t,x,1,大概,,,測\n'), ('空檔', ' ')):
    r = run(NEW, DEC, '2027-01-11', [], rawlog=raw); ck(f'{name}：停下、不寫檔', r['rc'] == 1 and r['untouched'] and r['full'] is None, str(r['rc']))
shutil.rmtree(T); print('全部通過' if not bad else f'{bad} 項不過'); sys.exit(1 if bad else 0)
