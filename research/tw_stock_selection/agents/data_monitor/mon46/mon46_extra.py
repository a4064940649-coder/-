#!/usr/bin/env python3
"""MON-46 補充檢查（只用 mon46_lib，不 import 研究員程式）：
(1) 容量（疑點 1）：凍結格 無成交值上限／100 萬／300 萬／3,000 萬帳戶、樣本外重設 1,000 萬起跑；逐年股票比例。
(2) G01 反事實：若價格面板像 data_panel 缺 2024-01-02～02-05（02-15 為 25 日累積），凍結格與 0050 的變化；以及實際面板該段凍結格 vs 0050。
(3) RS_E4 與 X_TMVG_E4 是否逐日相同；樣本外「盤整」日是否多為空頭後反彈；2014 前凍結格持有中的除權息疑似日（漲跌價差 0 但收盤≠前收）。
(4) 乾跑 PBO 檢查重現（自寫 CSCV，種子 0～19 與種子 1）。
(5) FINDINGS 文字數字：四因子合成全期年化範圍、訓練前 20 含 TMVG／10 檔個數、平均股票比例精度。
python3 -I -B mon46_extra.py > extra_stdout.txt"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mon46_lib as L  # noqa: E402

OOS = ('2019-04', '2026-10'); TR = ('2008-01', '2016-12'); FULL = ('2008-01', '2026-10')
RJ = json.load(open(L.AG / 'mix02/results.json'))


def P(*a):
    print(*a, flush=True)


def fmt(s):
    return f"年化 {s['cagr']*100:.2f}% MDD {s['mdd']*100:.1f}% Sharpe {s['sharpe']:.3f}"


D = L.load_all(); F = L.factors(D); IDX = D['IDX']; SP = L.cells()
sp = SP['P_TMVG_L200_M52_N10Q']; sc = L.score_of(F, sp)
t0 = int(np.where(IDX == L.T0)[0][0])
E50 = pd.Series(D['E50'][t0:] / D['E50'][t0] * 1e7, IDX[t0:])
base = L.run(D, F, sc, 10, 'Q')
sb = L.st(E50, *OOS)
P('==== (1) 容量')
P(f'基準（1,000 萬、單筆 ≤20 日均成交值 5%）樣本外 {fmt(L.st(base["nav"], *OOS))}；0050 {fmt(sb)}')
fr = base['frac']
P(f'平均股票比例 訓練 {fr.loc["2008-01-02":"2016-12-31"].mean():.5f} 樣本外 {fr.loc["2019-04-01":"2026-10-31"].mean():.5f}；樣本外起點淨值 {base["nav"].loc[:"2019-03-29"].iloc[-1]/1e6:.1f} 百萬、期末 {base["nav"].iloc[-1]/1e6:.1f} 百萬')
rows = []
def cap_run(tag, **kw):
    r = L.run(D, F, sc, 10, 'Q', **kw); s = L.st(r['nav'], *OOS); f = r['frac'].loc['2019-04-01':].mean()
    k1 = s['sharpe'] > sb['sharpe']; k2 = s['mdd'] >= sb['mdd'] + .1; k3 = s['cagr'] >= sb['cagr'] - .05
    pre = 'start' not in kw
    rows.append(dict(case=tag, oos_cagr=s['cagr'], oos_mdd=s['mdd'], oos_sharpe=s['sharpe'], oos_stock_frac=f, full_cagr=L.st(r['nav'], *FULL)['cagr'] if pre else np.nan,
                     train_cagr=L.st(r['nav'], *TR)['cagr'] if pre else np.nan, K1=k1, K2=k2, K3=k3))
    P(f'  {tag}：樣本外 {fmt(s)}，平均股票比例 {f*100:.1f}%；K1 {k1} K2 {k2} K3 {k3}')
    return r
cap_run('1,000萬 基準', capital=1e7)
r_inf = cap_run('1,000萬 無成交值上限', capital=1e7, cap_pct=np.inf)
cap_run('100萬', capital=1e6)
cap_run('300萬', capital=3e6)
cap_run('3,000萬', capital=3e7)
r_reset = cap_run('樣本外重設：2019-03-29 收盤 1,000 萬全現金起跑', capital=1e7, start='2019-03-29')
cap_run('樣本外重設 300 萬起跑', capital=3e6, start='2019-03-29')
cap_run('樣本外重設 1,000 萬、無上限', capital=1e7, start='2019-03-29', cap_pct=np.inf)
pd.DataFrame(rows).to_csv(HERE / 'capacity_cases.csv', index=False)
yy = pd.DataFrame({'base': base['frac'], 'no_cap': r_inf['frac'], 'reset10m': r_reset['frac']}).loc['2008-01-02':]
P('逐年平均股票比例（%）：'); P((yy.groupby(yy.index.year).mean() * 100).round(1).to_string())
nv = base['nav']; P('逐年年底淨值（百萬）：', {d.year: round(v / 1e6, 1) for d, v in nv.resample('YE').last().items()})
# 2021 大贏家買不足：樣本外交易 實買金額 / 目標金額
P('==== (2) G01')
seg = (IDX >= '2024-01-02') & (IDX <= '2024-02-15')
x = base['nav'].loc['2023-12-29':'2024-02-15']; e = E50.loc['2023-12-29':'2024-02-15']
P(f'實際面板 2023-12-29→2024-02-15：凍結格 {x.iloc[-1]/x.iloc[0]-1:+.4%}，0050 {e.iloc[-1]/e.iloc[0]-1:+.4%}；2024-02-15 凍結格單日 {x.iloc[-1]/x.iloc[-2]-1:+.4%}')
Dg = L.load_all(drop_g01=True); Fg = L.factors(Dg)
P(f'反事實面板日數 {len(Dg["IDX"])}（原 {len(IDX)}）；訊號日 {len(Fg["S"])}（原 {len(F["S"])}，少 2024-01）')
rg = L.run(Dg, Fg, L.score_of(Fg, sp), 10, 'Q')
tg = int(np.where(Dg['IDX'] == L.T0)[0][0]); Eg = pd.Series(Dg['E50'][tg:] / Dg['E50'][tg] * 1e7, Dg['IDX'][tg:])
sg, sbg = L.st(rg['nav'], *OOS), L.st(Eg, *OOS)
P(f'反事實 凍結格 樣本外 {fmt(sg)}（實際 {fmt(L.st(base["nav"], *OOS))}）；0050 {fmt(sbg)}（實際 {fmt(sb)}）')
P(f'  K1 {sg["sharpe"] > sbg["sharpe"]} K2 {sg["mdd"] >= sbg["mdd"] + .1} K3 {sg["cagr"] >= sbg["cagr"] - .05}')
y1 = lambda n, y: n.loc[str(y)].iloc[-1] / n.loc[:f'{y-1}-12-31'].iloc[-1] - 1
P(f'  2024 年報酬：反事實凍結格 {y1(rg["nav"], 2024):+.4%}（實際 {y1(base["nav"], 2024):+.4%}）；0050 {y1(Eg, 2024):+.4%}（實際 {y1(E50, 2024):+.4%}）')
tri = rg['trades']; ent = Dg['IDX'][tri.t_in.to_numpy()]
P('  反事實 2024 Q1 換股執行日：', sorted(set(str(d.date()) for d in ent if pd.Timestamp('2024-01-01') <= d <= pd.Timestamp('2024-03-31'))))
P('==== (3) 其他')
rs = L.run(D, F, L.score_of(F, SP['RS_E4'], {0: 'TMVG', 1: 'TMVG', 2: 'VG'}), 20, 'M', L.EXPO['E4'])
xt = L.run(D, F, L.score_of(F, SP['X_TMVG_E4']), 20, 'M', L.EXPO['E4'])
P(f'RS_E4 vs X_TMVG_E4 逐日最大絕對差 {float((rs["nav"] - xt["nav"]).abs().max()):.3e}')
lab = pd.Series(np.r_[1, F['reg_daily'][:-1]], IDX)
ow = lab.loc['2019-04-01':'2026-10-31']
prev_non_range = ow.where(ow != 1).ffill()
# 前一個非盤整環境（含樣本外以前）
full_prev = lab.where(lab != 1).ffill().reindex(ow.index)
rd = ow == 1
P(f'樣本外盤整日 {int(rd.sum())}：前一個非盤整環境為空頭 {int((full_prev[rd] == 2).sum())}、多頭 {int((full_prev[rd] == 0).sum())}')
r_s = base['nav'].pct_change().reindex(ow.index); r_e = E50.pct_change().reindex(ow.index)
for c, nm in ((2, '空頭後'), (0, '多頭後')):
    m = rd & (full_prev == c)
    P(f'  {nm}盤整 {int(m.sum())} 日：凍結格累積 {np.prod(1 + r_s[m]) - 1:+.3f}，0050 {np.prod(1 + r_e[m]) - 1:+.3f}')
# 2014 前除權息疑似日
z = np.load(L.CACHE / 'panel_cs.npz', allow_pickle=False); CHG0 = z['CHG'][:len(IDX)]
C = D['C']; has = D['has']
CF = pd.DataFrame(np.where(has, C, np.nan)).ffill().to_numpy(); prevC = np.vstack([np.full((1, C.shape[1]), np.nan), CF[:-1]])
prevtr = np.vstack([np.zeros((1, C.shape[1]), bool), has[:-1]])
with np.errstate(invalid='ignore'):
    sus = has & prevtr & (np.nan_to_num(CHG0) == 0) & (np.abs(C - prevC) > 1e-9) & (D['MK'] == 1)
tr = base['trades']; cnt = 0; moves = []
for _, x_ in tr.iterrows():
    for t in range(int(x_.t_in) + 1, int(x_.t_out) + 1):
        if IDX[t] < pd.Timestamp('2014-01-01') and sus[t, int(x_.j)]:
            cnt += 1; moves.append(C[t, int(x_.j)] / prevC[t, int(x_.j)] - 1)
mv = np.array(moves)
P(f'凍結格 2008～2013 持有中「漲跌價差 0、收盤≠前收、前日有成交」（除權息日當日行情被抹）{cnt} 次；收盤÷前收−1 中位數 {np.median(mv) if cnt else np.nan:.4f}、'
  f'平均 {mv.mean() if cnt else np.nan:.4f}（含股利跌價，被記成 0 報酬）')
# 全市場：2014 前被抹日數與 2014 後 TWT49U 修正日數
P(f'全面板 2008～2013 疑似除權息被抹格數 {int(sus[(IDX >= "2008-01-01") & (IDX < "2014-01-01")].sum())}')
P('==== (4) 乾跑 PBO 檢查重現（自寫 CSCV，S＝8，120×30 常態）')
arr = [L.pbo(np.random.default_rng(sd).normal(0, 1, (120, 30)), S=8)['pbo'] for sd in range(20)]
P('  種子 0～19：', np.round(arr, 2).tolist(), '平均', round(float(np.mean(arr)), 5))
rng = np.random.default_rng(1)
P('  default_rng(1) 單一實現：', round(L.pbo(rng.normal(0, 1, (120, 30)), S=8)['pbo'], 3))
rng = np.random.default_rng(1); _ = rng.normal(0, 1, (120, 30)); Mx = rng.normal(0, 1, (120, 30)); Mx[:, 0] += 1
P('  有真訊號：', L.pbo(Mx, S=8)['pbo'])
P('==== (5) 文字數字')
tab = pd.read_csv(HERE / 'recompute_table.csv')
f4 = tab[(tab.win == 'full') & tab.cell.str.contains('TMVG') & ~tab.cell.str.startswith('C_TMVGX')]
P(f'含 TMVG 四因子（不含 5 因子）格 {len(f4)} 個 全期年化 {f4.cagr.min()*100:.2f}%～{f4.cagr.max()*100:.2f}%；只看 C_TMVG 與凍結格：14.78／18.74')
rk = RJ['selection']['train_sharpe_rank']
P('results 訓練前 20：', rk); P('含 TMVG 或 N10：', sum(('TMVG' in n) or ('N10' in n) for n in rk), '；連 RS（多頭／盤整用 TMVG）：', sum(('TMVG' in n) or ('N10' in n) or n.startswith('RS_') for n in rk))
P('WF 不同格名數', len(set(y['pick'] for y in RJ['verdict']['wf']['years'])), '；格名＋RS 子集', len(set((y['pick'], tuple(y['rs_map']) if y['pick'].startswith('RS') else None) for y in RJ['verdict']['wf']['years'])))
P('樣本外平均股票比例 results', RJ['trade_stats']['P_TMVG_L200_M52_N10Q']['oos']['avg_stock_frac'], '訓練', RJ['trade_stats']['P_TMVG_L200_M52_N10Q']['train']['avg_stock_frac'])
