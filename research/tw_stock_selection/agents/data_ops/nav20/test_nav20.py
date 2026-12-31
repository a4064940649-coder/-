#!/usr/bin/env python3
"""python3 -I -B test_nav20.py　用假資料與改壞的 longrun 測 make_nav20.py、patch_page.py；不寫倉庫。"""
import copy, importlib.util, json, sys, tempfile
from pathlib import Path
H = Path(__file__).resolve().parent; bad = 0
def load(n):
    s = importlib.util.spec_from_file_location(n, H / (n + '.py')); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
def t(n, ok):
    global bad; bad += not ok; print('過　' if ok else '不過', n)
M, P = load('make_nav20'), load('patch_page')
d = ['2020-01-01', '2020-01-02', '2020-01-03', '2020-01-06', '2020-12-31', '2021-12-31']; s = M.stats(d, [100, 120, 60, 130, 110, 220])
t('最大回撤與高低點、收復日', abs(s['回撤'] + 50) < 1e-9 and s['高低收復'] == ('2020-01-02', '2020-01-03', '2020-01-06'))
t('逐年以前一年底為基準', abs(s['逐年']['2020'] - 10) < 1e-9 and abs(s['逐年']['2021'] - 100) < 1e-9)
t('週資料取每週最後一天並保留低點', M.pick(d, {k: s for k in M.K}) == ['2020-01-01', '2020-01-02', '2020-01-03', '2020-01-06', '2020-12-31', '2021-12-31'])
with tempfile.TemporaryDirectory() as T:
    T = Path(T); M.main(str(T / 'a.json')); t('重產和存檔逐位元組相同', (T / 'a.json').read_bytes() == (H / 'nav20.json').read_bytes())
    src = json.load(open(M.SITE / 'longrun.json', encoding='utf-8')); (T / 's').mkdir()
    def run(f):
        x = copy.deepcopy(src); f({r['項目']: r for r in x['rows']}); json.dump(x, open(T / 's/longrun.json', 'w', encoding='utf-8')); old, M.SITE = M.SITE, T / 's'
        try: M.main(str(T / 'b.json')); return False
        except SystemExit as e: return str(e).startswith('停')
        finally: M.SITE = old
    t('longrun 年化不同會停', run(lambda L: L['整體20年_嚴格版'].update({'現行策略': 24.0})))
    t('longrun 0050 最大回撤不同會停', run(lambda L: L['整體20年_嚴格版'].update({'0050最大回撤': -52.38})))
    t('longrun 某一年不同會停', run(lambda L: L['2012'].update({'0050': 11.0})))
    t('longrun 期末金額不同會停', run(lambda L: L['整體20年_嚴格版'].update({'說明': '100 萬期末 7,395 萬'})))
    t('停的時候不寫檔', not (T / 'b.json').exists())
pg = (M.SITE.parent / 'index.html').read_text(encoding='utf-8')
if '近年回測圖（2015-07 起）' in pg:
    a = P.patch(pg, P.B1); b = P.patch(a, P.B2)
    t('第一批後主圖不再用 nav、表讀 longrun', 'data-draw="nav20"' in a and a.count('data-draw="lr-yr"') == 1 and a.count('data-draw="nav"') == 2)
    main = b[:b.index('<script>')]; import re; main = re.sub(r'<details( id="xq-box")?>.*?</details>', '', main, flags=re.S)
    t('兩批後，折疊區以外沒有讀 risk、nav、yearly 的數字', not re.search(r'data-draw="(rk|nav|yearly|worst-[a-z]+)"', main))
    try: P.patch(b, P.B1); t('重複套用會停', False)
    except SystemExit: t('重複套用會停', True)
else: print('略過　頁面已改過，補丁測試不跑')
print('全部過' if not bad else f'{bad} 項不過'); sys.exit(1 if bad else 0)
