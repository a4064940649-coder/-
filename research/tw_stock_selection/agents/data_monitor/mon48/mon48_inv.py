#!/usr/bin/env python3
"""MON-48 檢查 5：單一帳戶不變式細節（賣光延後日、進場建倉比例、0050 目標達成、成本實扣對帳）。python3 -I -B mon48_inv.py > inv_stdout.txt"""
import sys, pickle
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mon48_lib as M  # noqa: E402
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon48')
D = M.load(); IDX = D['IDX']; reg = M.regime(D['E50']); t0 = int(np.where(IDX == M.T0)[0][0])
res = pickle.load(open(SCR / 'main.pkl', 'rb'))['res']
lab = pd.Series(np.r_[1, reg[:-1]], index=IDX).iloc[t0:]
for n, tg in (('B3', (1, 2)), ('B4', (2,)), ('B1', (1, 2))):
    r = res[n]; m = lab.isin(tg)
    bad = r['fs'][m & (r['fs'] > 0.005)]
    print(f'{n} 目標股票＝0 的日子收盤股票比例 >0.5%：', [(str(d.date()), round(v, 3)) for d, v in bad.items()])
for n in ('B1', 'B4', 'B6'):
    r = res[n]; c = M.CELLS[n]; we = lab.map(lambda g: c[g][1])
    sw_days = IDX[r['sw']['t'].to_numpy()]
    x = (r['fe'] - we).loc[sw_days]
    print(f'{n} 切換日收盤 0050 比例 − 目標：平均 {x.mean():+.4f}、最小 {x.min():+.4f}、最大 {x.max():+.4f}（收盤漂移與成本所致）')
for n in ('B3', 'B4'):
    r = res[n]; sw = r['sw']
    ent = [t for t, a, b in zip(sw['t'], sw['from'], sw['to']) if a[0] == 0 and b[0] > 0]
    fs = r['fs'].loc[IDX[ent]]; tgt = np.array([M.CELLS[n][int(reg[t - 1])][0] for t in ent])
    print(f'{n} 從 0 進場 {len(ent)} 次：進場日收盤股票比例 平均 {fs.mean():.3f}（目標平均 {tgt.mean():.3f}）；樣本外進場 {int((IDX[ent] >= "2019-04-01").sum())} 次 平均 {fs[IDX[ent] >= "2019-04-01"].mean():.3f}')
for n in ('B3', 'B4', 'C_SEL'):
    r = res[n]
    print(f'{n} 全期成本 {(r["scost"]+r["ecost"])/1e4:.1f} 萬元＝逐日成本加總 {r["cost"].sum()/1e4:.1f} 萬元；切換日 {r["cost"][r["kind"]==1].sum()/1e4:.1f} 萬、季換股日 {r["cost"][r["kind"]==2].sum()/1e4:.1f} 萬、其他日（延後賣、下市、季換股前一日以外）{r["cost"][r["kind"]==0].sum()/1e4:.1f} 萬')
