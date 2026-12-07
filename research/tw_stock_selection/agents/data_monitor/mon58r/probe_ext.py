#!/usr/bin/env python3
"""MON-58R：對 v1.4 延伸資料清單（benchlib.load_extension／judge(data_ext)）的對抗測試。全部用合成延伸資料（0050 原檔逐字＋合成新增日），
版本檔與清單寫在 scratch 工作目錄，不改任何原檔。
用法：python3 -I -B probe_ext.py <鏡像根目錄> <scratch 工作目錄> <輸出 json>"""
import sys, json, hashlib, warnings
from pathlib import Path
ROOT = Path(sys.argv[1]).resolve(); W = Path(sys.argv[2]).resolve(); W.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / 'benchmark')); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import benchlib as B

E50_LINES = [l.rstrip('\r\n') for l in open(B.E50_FILE, encoding='utf-8') if l.strip()]
TD_LINES = [l.rstrip('\r\n') for l in open(B.TD_FILE, encoding='utf-8') if l.strip()]
HDR, LAST = E50_LINES[0], E50_LINES[-1]
last_px = float(LAST.split(',')[1])
NEW_DATES = ['2026-11-23', '2026-11-24', '2026-11-25', '2026-11-26', '2026-11-27', '2026-11-30', '2026-12-01', '2026-12-02', '2026-12-03']
rng = np.random.default_rng(5)
px = last_px * np.cumprod(1 + rng.normal(0, 0.012, len(NEW_DATES)))
NEW_ISO = [f'{d},{p:.10f}' for d, p in zip(NEW_DATES, px)]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def manifest(name, e50_lines=None, td_lines=None, e50_sha_override=None):
    m = {'version': name}
    if e50_lines is not None:
        p = W / f'{name}_e50.csv'; p.write_text('\n'.join(e50_lines) + '\n', encoding='utf-8')
        m['e50'] = {'path': str(p), 'sha256': e50_sha_override or sha(p)}
    if td_lines is not None:
        p = W / f'{name}_td.txt'; p.write_text('\n'.join(td_lines) + '\n', encoding='utf-8')
        m['trading_days'] = {'path': str(p), 'sha256': sha(p)}
    mp = W / f'{name}_manifest.json'; mp.write_text(json.dumps(m), encoding='utf-8')
    return mp


def trial(fn):
    try:
        return dict(ok=True, out=fn())
    except B.BenchInputError as e:
        return dict(ok=False, err='BenchInputError: ' + str(e))
    except Exception as e:  # noqa
        return dict(ok=False, err=f'{type(e).__name__}: {e}')


OUT = {}
info = lambda mp: B.load_extension(mp)['info']
# X1 正常：原檔全部＋新增 9 日（ISO）
m1 = manifest('X1_honest', E50_LINES + NEW_ISO)
OUT['X1_honest'] = trial(lambda: info(m1))
# X2 竄改版本檔但清單 sha 不改
m2 = manifest('X2_sha', E50_LINES + NEW_ISO, e50_sha_override=sha(W / 'X1_honest_e50.csv'))
p2 = W / 'X2_sha_e50.csv'; p2.write_text('\n'.join(E50_LINES + NEW_ISO[:-1] + ['2026-12-03,1.0']) + '\n', encoding='utf-8')
OUT['X2_tamper_file_keep_manifest_sha'] = trial(lambda: info(m2))
# X2b 竄改版本檔＋同步改清單 sha（清單本身無外部錨）
m2b = manifest('X2b_sha_resync', E50_LINES + NEW_ISO[:-1] + ['2026-12-03,1.0'])
OUT['X2b_tamper_file_and_manifest_sha'] = trial(lambda: info(m2b))
# X3 重疊段值不同（改最後一個原檔日）
bad = E50_LINES[:-1] + [LAST.split(',')[0] + ',' + f'{last_px * 1.01:.10f}'] + NEW_ISO
OUT['X3_overlap_value_differs'] = trial(lambda: info(manifest('X3', bad)))
# X4 重疊段日期集合不同（少一個重疊日）
OUT['X4_overlap_dateset_differs'] = trial(lambda: info(manifest('X4', E50_LINES[:-3] + E50_LINES[-2:] + NEW_ISO)))
# X5 只重疊 1 日（版本檔只含原檔最後一列＋新增）
OUT['X5_overlap_one_day_only'] = trial(lambda: info(manifest('X5', [HDR, LAST] + NEW_ISO)))
# X6 只延伸 e50、不延伸 trading_days（trading_days 原檔已到 2026-12-03）
OUT['X6_e50_only'] = trial(lambda: (lambda D: dict(idx_last=str(D.IDX[-1].date()), n=len(D.IDX)))(B.Data(ext=m1)))
# X7 只延伸 trading_days（加 2026-12-04～12-10），e50 不延伸
m7 = manifest('X7_td_only', td_lines=TD_LINES[-5:] + ['2026-12-04', '2026-12-07', '2026-12-08'])
OUT['X7_td_only'] = trial(lambda: (lambda D: dict(idx_last=str(D.IDX[-1].date()), n=len(D.IDX)))(B.Data(ext=m7)))
# X8 e50 延伸漏一個交易日（2026-11-25；trading_days 有此日）→ 被當成 0050 停牌（報酬 0、不可成交）
m8 = manifest('X8_e50_omits_day', E50_LINES + [x for x in NEW_ISO if not x.startswith('2026-11-25')])
def x8():
    D = B.Data(ext=m8); i = D.IDX.get_loc(pd.Timestamp('2026-11-25'))
    return dict(accepted=True, traded_on_1125=bool(D.TRADED[i]))
OUT['X8_e50_omits_trading_day'] = trial(x8)
# X9 日期格式注入：新增列改用「Mon DD YYYY」格式（字串比較 > 原檔最後日），夾帶一筆 2020-06-06（週六，非交易日）假價格 ×1.5
NEW_TXT = [f'{pd.Timestamp(d).strftime("%b %d %Y")},{p:.10f}' for d, p in zip(NEW_DATES, px)]
e50 = pd.read_csv(B.E50_FILE, parse_dates=['date']).set_index('date')['adj']
fake_2020 = f'Jun 06 2020,{e50.loc["2020-06-05"] * 1.5:.10f}'
m9 = manifest('X9_fmt_inject_2020', E50_LINES + NEW_TXT + [fake_2020])
# X10 同上，注入 2015 前（2010-06-06 週日）→ 2015 前日曆＝e50 日期，假日直接成為市場日
fake_2010 = f'Jun 06 2010,{e50.loc["2010-06-04"] * 1.5:.10f}'
m10 = manifest('X10_fmt_inject_2010', E50_LINES + NEW_TXT + [fake_2010])
m_iso = manifest('X1b_honest_same', E50_LINES + NEW_ISO)
def inject(mp, d0, d1, cal_day):
    inf = info(mp)
    Dc, Di = B.Data(ext=m_iso), B.Data(ext=mp)
    bc = B.b_vol(Dc, 0.15); bi = B.b_vol(Di, 0.15)
    win = lambda x: x[(x.index >= pd.Timestamp(d0)) & (x.index <= pd.Timestamp(d1))]
    common = bc.index.intersection(bi.index)
    dx = (bi['x'].reindex(common) - bc['x'].reindex(common)).abs()
    nav_c = float(win(bc)['nav'].iloc[-1] / win(bc)['nav'].iloc[0]); nav_i = float(win(bi)['nav'].iloc[-1] / win(bi)['nav'].iloc[0])
    b0c = B.b_0050(Dc)['nav']; b0i = B.b_0050(Di)['nav']
    return dict(load_extension_accepted=True, info_new_days=inf['e50']['new_days'], info_new_first=inf['e50']['new_first'], info_new_last=inf['e50']['new_last'],
                calendar_len_clean=len(Dc.IDX), calendar_len_injected=len(Di.IDX), injected_day_in_calendar=bool(pd.Timestamp(cal_day) in Di.IDX),
                bvol15_max_abs_exposure_diff=float(dx.max()), bvol15_days_exposure_changed=int((dx > 1e-9).sum()),
                bvol15_window_growth_clean=nav_c, bvol15_window_growth_injected=nav_i,
                b0050_max_abs_daily_ret_diff=float((b0i.pct_change().reindex(common) - b0c.pct_change().reindex(common)).abs().max()))
OUT['X9_date_format_injection_2020'] = trial(lambda: inject(m9, '2020-06-01', '2020-12-31', '2020-06-06'))
OUT['X10_date_format_injection_2010'] = trial(lambda: inject(m10, '2010-06-01', '2010-12-31', '2010-06-06'))
# X11 對 judge 端到端：合成策略（0050×0.8＋雜訊，2016 起），評估窗 2020-07-01～2026-12-03，比較乾淨延伸與注入延伸下 judge 的 BVOL p_raw 與底線是否都被同一注入資料影響
def judge_cmp():
    Dc = B.Data(ext=m_iso); cal = Dc.IDX
    r0 = pd.Series(np.r_[np.nan, Dc.C[1:] / Dc.C[:-1] - 1], index=cal); rfc = pd.Series(Dc.rf, index=cal)
    r = r0.loc['2016-01-04':'2026-12-03']; g = np.random.default_rng(9)
    s = (0.8 * r + 0.2 * rfc.loc[r.index] + 0.0001 + g.normal(0, 0.003, len(r))).astype(float)
    args = dict(train_start='2015-12-31', train_end='2020-06-30', oos_start='2020-07-01', oos_end='2026-12-03', with_sensitivity=False,
                p_adj={'BVOL': 0.01, 'B0050': 0.01, 'BVOL_REF': 0.01})
    jc = B.judge(s, data_ext=str(m_iso), **args); ji = B.judge(s, data_ext=str(m9), **args)
    pk = lambda j: dict(verdict=j['verdict'], floors={k: j['floors'][k]['verdict'] for k in ('v1.3', 'v1.2')},
                        variants={k: dict(p_raw_BVOL=v['p_raw']['BVOL'], branch=v['branch'], vr=v['vol_ratio_bvol']) for k, v in j['variants'].items()},
                        data_ext_e50=j['data_ext']['e50'], sha_bvol={k: v[:12] for k, v in j['sha256'].items() if 'bvol' in k})
    return dict(clean=pk(jc), injected=pk(ji))
OUT['X11_judge_end_to_end_injection'] = trial(judge_cmp)
# X12 trading_days 注入（週六 2020-06-06）→ 日曆多一日，策略序列不含該日即報錯（可偵測）
TD_NEW = TD_LINES[-3:] + ['2026-12-04']
m12 = manifest('X12_td_inject', td_lines=TD_NEW + ['Jun 06 2020'])
OUT['X12_td_format_injection'] = trial(lambda: (lambda D: dict(accepted=True, injected_in_calendar=bool(pd.Timestamp('2020-06-06') in D.IDX)))(B.Data(ext=m12)))
json.dump(OUT, open(sys.argv[3], 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(OUT, ensure_ascii=False, indent=1, default=str))
