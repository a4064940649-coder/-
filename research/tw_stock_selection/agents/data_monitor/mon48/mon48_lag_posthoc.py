#!/usr/bin/env python3
"""MON-48 重算 3：多頭判定落後（判定段、zigzag 20%／10%）重算與 FINDINGS 舉例核對；L4（2015 前 0050 無開盤價）量化；
疑點 4 描述（事後、不計格、不改判定）：以本題引擎把環境判斷改成月底／季底，與 MIX-02 E3／E4 曝險的類比版本。
python3 -I -B mon48_lag_posthoc.py > lag_posthoc_stdout.txt。不 import 研究員程式。"""
import sys, json, pickle, time
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mon48_lib as M  # noqa: E402

MIX = M.AG / 'mix04'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon48')
t_ = time.time()
D = M.load(); F = M.frozen_scores(D); EO = M.e50_open(D)
IDX = D['IDX']; t0 = int(np.where(IDX == M.T0)[0][0]); E = D['E50']
reg = M.regime(E)
res = pickle.load(open(SCR / 'main.pkl', 'rb'))['res']
d_ = lambda t: str(IDX[int(t)].date()) if t is not None and np.isfinite(t) else None

# ================================================================ A 判定段
print('== A 判定段（自寫 episodes）')
ep = M.episodes(E, reg, t0)
th = pd.read_csv(MIX / 'bull_episodes.csv')
same = len(ep) == len(th) and all((ep[c].fillna(-1).to_numpy() == th[c].fillna(-1).to_numpy()).all() for c in ('b', 'x', 'trough', 'peak', 'entry_lag', 'exit_lag', 'dur'))
mdv = max(float(np.nanmax(np.abs(ep[c].astype(float).to_numpy() - th[c].astype(float).to_numpy()))) for c in ('missed', 'giveback'))
print(f'  段數 我 {len(ep)}／研究員 {len(th)}；b、x、低點、高點、落後、段長逐段相同 {same}；錯過／回吐最大差 {mdv:.1e}')
oos0 = int(np.searchsorted(IDX.values, np.datetime64('2019-04-01')))


def summ(x, tag):
    print(f"  {tag}：{len(x)} 段；段長中位 {x['dur'].median():.0f}；進場落後 平均 {x['entry_lag'].mean():.1f}／中位 {x['entry_lag'].median():.0f}；錯過 平均 {x['missed'].mean()*100:.1f}%；"
          f"出場落後 平均 {x['exit_lag'].mean():.1f}／中位 {x['exit_lag'].median():.0f}（{x['exit_lag'].notna().sum()} 段）；回吐 平均 {x['giveback'].mean()*100:.1f}%")


summ(ep, '全部'); summ(ep[ep.dur >= 20], '持續 ≥20 日'); summ(ep[(ep.b >= oos0) & (ep.dur >= 20)], '樣本外 ≥20 日'); summ(ep[ep.b >= oos0], '樣本外全部')
print(f"  ≤5 日 {int((ep.dur <= 5).sum())} 段、<20 日 {int((ep.dur < 20).sum())} 段、1 日 {int((ep.dur == 1).sum())} 段；最後一段（未結束）b {d_(ep.iloc[-1]['b'])} 段長 {int(ep.iloc[-1]['dur'])}")
ep2 = ep.copy(); ep2['b_date'] = [d_(x) for x in ep2.b]; ep2['x_date'] = [d_(x) if pd.notna(x) else None for x in ep2.x]
ep2.to_csv(HERE / 'bull_episodes_mine.csv', index=False)

# ================================================================ B zigzag 波段
print('== B 事後波段（自寫 zigzag；PREREG 第八節 (b) 定義）')
swrows = []
for thr in (0.20, 0.10):
    piv = [(i + t0, k) for i, k in M.zz(E[t0:], thr)]
    for (a, ka), (b, kb) in zip(piv[:-1], piv[1:]):
        if ka != 'T' or kb != 'P':
            continue
        det = next((t for t in range(a, b + 1) if reg[t] == 0), None)
        rise = E[b] / E[a] - 1
        row = dict(thr=thr, trough=a, peak=b, trough_date=d_(a), peak_date=d_(b), rise=rise, detect=det, detect_date=d_(det) if det is not None else None,
                   entry_lag=(det - a) if det is not None else None, missed=(E[det] / E[a] - 1) if det is not None else None,
                   missed_share=(np.log(E[det] / E[a]) / np.log(E[b] / E[a])) if det is not None else None)
        if reg[b] == 0:
            x = next((t for t in range(b, len(E)) if reg[t] != 0), None)
        else:
            lb = next((t for t in range(b, a - 1, -1) if reg[t] == 0), None); x = lb + 1 if lb is not None else None
        row.update(exit=x, exit_date=d_(x) if x is not None else None, exit_lag=(x - b) if x is not None else None, giveback=(E[x] / E[b] - 1) if x is not None else None)
        swrows.append(row)
sw = pd.DataFrame(swrows); sw.to_csv(HERE / 'bull_swings_mine.csv', index=False)
ths = pd.read_csv(MIX / 'bull_swings.csv')
for thr in (0.20, 0.10):
    a = sw[sw.thr == thr].reset_index(drop=True); b = ths[np.isclose(ths.thr, thr)].reset_index(drop=True)
    ok = len(a) == len(b) and (a.trough.to_numpy() == b.trough.to_numpy()).all() and (a.peak.to_numpy() == b.peak.to_numpy()).all() \
        and (a.entry_lag.fillna(-1).to_numpy() == b.entry_lag.fillna(-1).to_numpy()).all() and (a.exit_lag.fillna(-999).to_numpy() == b.exit_lag.fillna(-999).to_numpy()).all()
    print(f'  {int(thr*100)}%：段數 我 {len(a)}／研究員 {len(b)}；低點、高點、判定、出場逐段相同 {ok}；未判定 {int(a.detect.isna().sum())}')
    print(f"    進場落後 平均 {a.entry_lag.mean():.1f}／中位 {a.entry_lag.median():.1f}；錯過 平均 {a.missed.mean()*100:.1f}%／中位 {a.missed.median()*100:.1f}%；占比 平均 {a.missed_share.mean()*100:.0f}%／中位 {a.missed_share.median()*100:.0f}%；"
          f"出場落後 平均 {a.exit_lag.mean():.1f}／中位 {a.exit_lag.median():.1f}；回吐 平均 {a.giveback.mean()*100:.1f}%／中位 {a.giveback.median()*100:.1f}%")
    if thr == 0.20:
        for _, r in a.iterrows():
            print(f"    {r.trough_date} 低點 → 高點 {r.peak_date}（漲 {r.rise*100:.1f}%）；判定 {r.detect_date}（落後 {r.entry_lag:.0f} 日、錯過 {r.missed*100:.1f}%、占 {r.missed_share*100:.0f}%）；"
                  f"離場 {r.exit_date}（出場落後 {r.exit_lag:.0f} 日、回吐 {r.giveback*100:.1f}%）")
        a2 = a.iloc[1:]
        print(f'    去掉 2008-01 首段（期初、非底部後）：6 段 進場落後 平均 {a2.entry_lag.mean():.1f}、錯過 {a2.missed.mean()*100:.1f}%；再去掉 2024-08-05（1 日）5 段：'
              f'{a2.iloc[:-1].entry_lag.mean():.1f} 日、{a2.iloc[:-1].missed.mean()*100:.1f}%')
# 未確認的最後一段（20%）
piv = [(i + t0, k) for i, k in M.zz(E[t0:], 0.20)]
lastp = piv[-1]
tail = E[lastp[0]:]
lo = lastp[0] + int(np.argmin(tail)) if lastp[1] == 'P' else lastp[0]
det = next((t for t in range(lo, len(E)) if reg[t] == 0), None)
print(f'  最後一個確認極值 {lastp[1]} {d_(lastp[0])}；之後最低 {d_(lo)}；之後第一個判定多頭 {d_(det)}（落後 {det - lo} 日、錯過 {(E[det]/E[lo]-1)*100:.1f}%）；'
      f'到資料末 {d_(len(E)-1)} 漲 {(E[-1]/E[lo]-1)*100:.1f}%、期間最高 {(E[lo:].max()/E[lo]-1)*100:.1f}%（此段尚未被 20% 回檔確認，不在 7 段內）')
# 2024-08 前後環境
w = (IDX >= '2024-07-08') & (IDX <= '2024-08-20')
print('  2024-07-08～08-20 收盤環境：', ' '.join(f"{d.strftime('%m-%d')}:{'多盤空'[g]}" for d, g in zip(IDX[w], reg[w])))
k = np.where(IDX == pd.Timestamp('2024-08-05'))[0][0]
print(f"  2024-08-05 e/MA200−1 {E[k]/pd.Series(E).rolling(200).mean().iloc[k]-1:+.4f}、60 日報酬 {E[k]/E[k-60]-1:+.4f}；08-06 {E[k+1]/pd.Series(E).rolling(200).mean().iloc[k+1]-1:+.4f}、{E[k+1]/E[k+1-60]-1:+.4f}")
sw4 = res['B4']['sw']; sd = IDX[sw4['t'].to_numpy()]
print('  B4 2024-08 切換：', [(str(d.date()), tuple(a), tuple(b)) for d, a, b in zip(sd, sw4['from'], sw4['to']) if '2024-07-15' <= str(d.date()) <= '2024-08-31'])
for a_, b_ in (('2008-10-27', '2009-04-10'), ('2020-03-19', '2020-06-04')):
    ia, ib = np.where(IDX == pd.Timestamp(a_))[0][0], np.where(IDX == pd.Timestamp(b_))[0][0]
    nb = [str(IDX[t].date()) for t in range(ia, ib) if reg[t] == 0]
    print(f'  {a_}→{b_}：期間（判定前）曾短暫判定多頭的日子 {nb[:5]}{"…" if len(nb) > 5 else ""}（{len(nb)} 日）；e 漲 {E[ib]/E[ia]-1:.4f}；交易日數 {ib-ia}')

# ================================================================ C L4：2015 前 0050 無開盤價
print('== C L4（2015-01-05 前 0050 開盤＝前一日含息收盤）')
tx = pd.read_csv(M.RAW / 'ext_usmkt/tables/by_source/TAIEX__local.csv.gz', parse_dates=['date']).set_index('date')[['open', 'close']]
o5 = pd.read_csv(M.OHLC_FILE, parse_dates=['date']).set_index('date')
j = o5.index.intersection(tx.index)
j = j[(j >= '2015-01-05') & (j <= '2026-10-22')]
r50 = (o5.loc[j, 'open'] / o5.loc[j, 'close'] - 1); rtx = (tx.loc[j, 'open'] / tx.loc[j, 'close'] - 1)
txp = tx['close'].shift(1)
g50 = (pd.Series(E, IDX).reindex(j) * (o5.loc[j, 'open'] / o5.loc[j, 'close']) / pd.Series(E, IDX).shift(1).reindex(j) - 1)
gtx = (tx['open'] / txp - 1).reindex(j)
print(f'  驗證代理（2015-01～2026-10 共 {len(j)} 日）：開盤÷收盤 比 相關 0050 對加權 {np.corrcoef(r50, rtx)[0,1]:.3f}；隔夜跳空（開盤÷前收）相關 {np.corrcoef(g50.fillna(0), gtx.fillna(0))[0,1]:.3f}；'
      f'平均絕對跳空 0050 {g50.abs().mean()*100:.3f}% 加權 {gtx.abs().mean()*100:.3f}%')
pre = (tx.index >= '2008-01-01') & (tx.index < '2015-01-05')
gpre = (tx['open'] / txp - 1)[pre]
print(f'  2008～2014 加權指數 隔夜跳空 平均絕對 {gpre.abs().mean()*100:.3f}%（同期開盤＝前收的日數 {int((gpre.abs() < 1e-9).sum())}/{len(gpre)}）')
# 切換日 0050 交易的方向與跳空
el = res['B4']['elog']; el = el[el['t'] < np.searchsorted(IDX.values, np.datetime64('2015-01-05'))]
gt = (tx['open'] / txp - 1).reindex(IDX)
bg = gt.iloc[el[el.amt > 0]['t'].to_numpy()]; sg = gt.iloc[el[el.amt < 0]['t'].to_numpy()]
print(f'  B4 2015 前 0050 交易 {len(el)} 筆（買 {int((el.amt > 0).sum())}、賣 {int((el.amt < 0).sum())}）；買進日 加權隔夜跳空 平均 {bg.mean()*100:+.3f}%、賣出日 {sg.mean()*100:+.3f}%'
      f'（以前收成交＝買進少付「正跳空」、賣出少收「正跳空」；淨方向見下方代理模擬）')
L4rows = []
for mode in ('prevclose', 'taiex', 'close'):
    EOx = M.e50_open(D, mode, taiex=tx)
    rr = {n: M.mix04(D, F, M.CELLS[n], reg, EOx) for n in M.SELECTABLE}
    shtr = {n: M.st(rr[n]['nav'], *M.TRAIN)['sharpe'] for n in M.SELECTABLE}
    t3 = sorted(M.SELECTABLE, key=lambda n: (-shtr[n], n))[:3]
    shtu = {n: M.st(rr[n]['nav'], *M.TUNE)['sharpe'] for n in t3}
    pk = sorted(t3, key=lambda n: (-shtu[n], n))[0]
    s4 = M.st(rr['B4']['nav'], *M.TRAIN); so = M.st(rr['B4']['nav'], *M.OOS)
    print(f"  {mode}：訓練 Sharpe {{{', '.join(f'{n}: {v:.3f}' for n, v in shtr.items())}}}；前 3 {t3}；凍結 {pk}；B4 訓練 {s4['cagr']*100:.2f}%／{s4['sharpe']:.3f}；B4 樣本外 {so['cagr']*100:.2f}%／{so['sharpe']:.3f}")
    L4rows.append(dict(mode=mode, pick=pk, top3=' '.join(t3), B4_train_cagr=s4['cagr'], B4_train_sharpe=s4['sharpe'], B4_oos_cagr=so['cagr'], B4_oos_sharpe=so['sharpe'], **{f'tr_sh_{n}': v for n, v in shtr.items()}))
# 已知真實開盤期間（2015 起）：把慣例套到全部日子，看慣例本身的偏誤
EOa = M.e50_open(D, 'prevclose_all')
for n in ('B4', 'B1'):
    r_ = M.mix04(D, F, M.CELLS[n], reg, EOa); so = M.st(r_['nav'], *M.OOS); sf = M.st(res[n]['nav'], *M.OOS)
    print(f'  2015 後也用「前收成交」慣例：{n} 樣本外 {so["cagr"]*100:.2f}%／{so["sharpe"]:.3f}（正式 {sf["cagr"]*100:.2f}%／{sf["sharpe"]:.3f}；慣例高估 {(so["cagr"]-sf["cagr"])*100:+.2f} 點／年）')
    L4rows.append(dict(mode=f'prevclose_all_{n}', B4_oos_cagr=so['cagr'], B4_oos_sharpe=so['sharpe']))
pd.DataFrame(L4rows).to_csv(HERE / 'l4_mine.csv', index=False)

# ================================================================ D 疑點 4（事後描述）
print('== D 疑點 4：切換頻率（事後描述，不計格、不改判定、不得作為選格依據）')
me = pd.Series(np.arange(len(IDX)), IDX).groupby(IDX.to_period('M')).max().to_numpy()
me = set(int(x) for x in me if x >= t0)
qe = set(t for t in me if IDX[t].month in (3, 6, 9, 12))
VAR = {'B3': M.CELLS['B3'], 'B4': M.CELLS['B4'], 'E3類比': ((1, 0), (.5, 0), (0, 0)), 'E4類比': ((1, 0), (1, 0), (0, 0))}
prow = []
for nm_, cell in VAR.items():
    for fq, dec in (('日', None), ('月底', me), ('季底', qe)):
        r_ = M.mix04(D, F, cell, reg, EO, decide=dec)
        row = dict(var=nm_, freq=fq)
        for w, ab in M.WINS.items():
            s = M.st(r_['nav'], *ab); row.update({f'{w}_cagr': s['cagr'], f'{w}_mdd': s['mdd'], f'{w}_sharpe': s['sharpe']})
        for w, ab in (('train', M.TRAIN), ('oos', M.OOS)):
            nv = M.win(r_['nav'], *ab); ix = nv.index[1:]; yrs = len(ix) / M.ANN
            sd = IDX[r_['sw']['t'].to_numpy().astype(int)]; ns = int(((sd >= nv.index[1]) & (sd <= nv.index[-1])).sum())
            row[f'{w}_switch_py'] = ns / yrs; row[f'{w}_cost_pp'] = float(r_['cost'].loc[ix].sum() / nv.mean() / yrs * 100)
        prow.append(row)
        print(f"  {nm_} {fq}判：訓練 {row['train_cagr']*100:.2f}%／{row['train_mdd']*100:.1f}%／{row['train_sharpe']:.3f}；調校 {row['tune_sharpe']:.3f}；樣本外 {row['oos_cagr']*100:.2f}%／{row['oos_mdd']*100:.1f}%／{row['oos_sharpe']:.3f}；"
              f"切換/年 訓練 {row['train_switch_py']:.1f} 樣本外 {row['oos_switch_py']:.1f}；成本 pp/年 {row['train_cost_pp']:.1f}／{row['oos_cost_pp']:.1f}")
pd.DataFrame(prow).to_csv(HERE / 'posthoc_q4_frequency.csv', index=False)
m2 = json.load(open(M.AG / 'mix02/results.json'))['table']
for k in ('C_TMVG', 'X_TMVG_E3', 'X_TMVG_E4', 'P_TMVG_L200_M52_N10Q'):
    print(f"  MIX-02 {k}：訓練 {m2[k]['train']['cagr']*100:.2f}%／{m2[k]['train']['sharpe']:.3f}；樣本外 {m2[k]['oos']['cagr']*100:.2f}%／{m2[k]['oos']['mdd']*100:.1f}%／{m2[k]['oos']['sharpe']:.3f}")
print('完成', round(time.time() - t_, 1), '秒')
