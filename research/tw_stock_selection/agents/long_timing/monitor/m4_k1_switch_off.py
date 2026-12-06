# MON-24：K1 獨立核對——把研究員 overlay() 函式原始碼（ast 抽出，不執行其模組）放進沙盒，狀態恆 on 時在 75 組基底上是否＝基底逐日差 0；
# 另用 m3 的自寫 acct() 同樣核對。基底：v3 嚴／v2 嚴／v3×2（檔）、v3×1.25（引擎記憶體加鍵）、20 條路徑（引擎）；CASH／E50／SAT × close，主基底另加 open。
import ast, sys, numpy as np, pandas as pd, gc
AG = '/home/user/-/research/tw_stock_selection/agents/'
src = open(AG + 'long_timing/run_long_timing.py').read(); tree = ast.parse(src)
fn = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'overlay'][0]
ns = dict(np=np, pd=pd, E50_OPEN_FROM=pd.Timestamp('2015-01-05'), C_STK_SELL=0.007399, C_STK_BUY=0.004399, C_ETF_SELL=0.001899, C_ETF_BUY=0.000899, C_ETF_AVG=(0.001899 + 0.000899) / 2)
exec(compile(ast.Module([fn], []), 'overlay', 'exec'), ns); overlay = ns['overlay']
ld = lambda f: pd.read_csv(AG + 'long_base_v3/' + f, parse_dates=['date']).set_index('date')
B = {'v3_strict': ld('base_daily_v3.csv.gz'), 'v2_strict': ld('base_daily_v2.csv.gz'), 'v3_x2': ld('base_daily_v3_x2.csv.gz')}
sys.path.insert(0, AG + 'long_tool'); import longtool as T
T.COSTS['strict_x125'] = dict(cmult=1.25, xslip=0.003, oddx=0.0); T.COST_KEYS['x125'] = 'strict_x125'
COLS = ['navC', 'navO', 'stockfrac', 'e50C', 'e50O']
def run(**kw):
    r = T.run(**kw); d = r.daily[COLS].copy(); d.index = pd.DatetimeIndex(d.index); d = d.loc[B['v3_strict'].index[0]:]; del r; gc.collect(); return d
B['v3_x125'] = run(cost='x125')
for s in (0, 1, 2, 3):
    for cp in (6e5, 8e5, 1e6, 1.5e6, 2e6):
        B[f'path_{int(cp/1e4)}萬|+{s}'] = run(capital=cp, shift=s)
n = 0; worst = 0.0; bad = []
for k, b in B.items():
    on = np.ones(len(b), bool)
    for kind in ('CASH', 'E50', 'SAT'):
        for em in (('close', 'open') if k == 'v3_strict' else ('close',)):
            nv, ev = overlay(b, on, kind, exec_mode=em); n += 1
            exact = bool((nv.values == b.navC.values).all()); r = float(np.max(np.abs(nv.values / b.navC.values - 1)))
            worst = max(worst, r)
            if not exact or ev: bad.append((k, kind, em, r, len(ev)))
print('組數', n, '逐位相同全部成立', not bad, '最大相對差', worst, bad[:5])
print('×1.25 期末', round(B['v3_x125'].navC.iloc[-1]), '（研究員 K3 44,968,816）')
