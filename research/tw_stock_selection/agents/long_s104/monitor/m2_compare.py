#!/usr/bin/env python3
"""MON-25：把 m1_out.json（監控員自算）與研究員 results.json 逐項比對，印最大差（百分點）。python3 -I -B m2_compare.py > m2_out.txt"""
import json
from pathlib import Path
H = Path(__file__).resolve().parent
o = json.loads((H / 'm1_out.json').read_text())
r = json.loads((H.parent / 'results.json').read_text())
K = r['K1']
WM = {'TR': 'TR', 'VA': 'VA', 'FULL': 'FULL', 'S1': 'S1_2008_2015H1', 'S2': 'S2_2015H2_2018', 'X08': 'X2008_2009_2018', 'D05': 'D05_2010M03_2018'}
BM = {'2008': '2008', '2011': '2011', '2015': '2015', '2018': '2018', '2020H1': '2020上半', '2022': '2022', '2024-25': '2024-07～2025-04'}
VM = {'main': 'main', 'borrow0': 'borrow0', 'borrow1': 'borrow1', 'borrow3': 'borrow3', 'borrow5': 'borrow5', 'cost_x2': 'cost_x2', 'gross': 'gross_zero',
      'elig': 'elig', 'uptick': 'uptick', 'elig_uptick': 'elig_uptick', 'v2': 'v2', 'mask': 'mask'}
worst = 0.0
rows = []
for mv, rv in VM.items():
    a = o[mv]; b = K[rv]
    for mk, rk in WM.items():
        pairs = [('short', b['short'][rk]['CAGR']), ('dC03', b['combo_w0.3'][rk]['d_CAGR']), ('dM03', b['combo_w0.3'][rk]['d_maxDD']),
                 ('dS03', b['combo_w0.3'][rk]['d_sharpe']), ('dC05', b['combo_w0.5'][rk]['d_CAGR']), ('dM05', b['combo_w0.5'][rk]['d_maxDD'])]
        for key, bb in pairs:
            for st in ('median', 'min', 'max', 'n_pos'):
                d = abs(a[mk][key][st] - bb[st]) * (1 if st == 'n_pos' else 100)
                worst = max(worst, d if st != 'n_pos' else d * 100)
                if d > 1e-9:
                    rows.append((mv, mk, key, st, a[mk][key][st], bb[st]))
    for bk, rbk in BM.items():
        for st in ('median', 'min', 'max', 'n_pos'):
            d1 = abs(a['bears_short'][bk][st] - b['short_bears'][rbk]['seg_ret'][st])
            d2 = abs(a['bears_dM03'][bk][st] - b['combo_w0.3']['bears_d_mdd'][rbk][st])
            worst = max(worst, d1 * 100, d2 * 100)
            if d1 > 1e-11 or d2 > 1e-11:
                rows.append((mv, bk, 'bear', st, d1, d2))
    print(f'{mv:12s} 短腿 全期中位數 自算 {a["FULL"]["short"]["median"]*100:8.3f}% 研究員 {b["short"]["FULL"]["CAGR"]["median"]*100:8.3f}%  '
          f'訓練 {a["TR"]["short"]["median"]*100:7.3f}/{b["short"]["TR"]["CAGR"]["median"]*100:7.3f}  驗證 {a["VA"]["short"]["median"]*100:7.3f}/{b["short"]["VA"]["CAGR"]["median"]*100:7.3f}  '
          f'w0.3 全期年化差 {a["FULL"]["dC03"]["median"]*100:6.3f}/{b["combo_w0.3"]["FULL"]["d_CAGR"]["median"]*100:6.3f}  MDD差 {a["FULL"]["dM03"]["median"]*100:6.3f}/{b["combo_w0.3"]["FULL"]["d_maxDD"]["median"]*100:6.3f}')
print('逐項不同（> 1e-9）列數：', len(rows))
for x in rows[:30]:
    print('  ', x)
print('全部比對最大差（百分點；條數差以 100 計）：', worst)
# 判定
print('自算判定', o['verdict'])
print('研究員判定', K['verdict']['rules'], K['verdict']['numbers'])
# 主路徑
mp = K['main_path']['main_report']
for nm, mine, theirs in (('short', o['main_path']['short'], mp['short']), ('w03', o['main_path']['w03'], mp['combo_w03']),
                         ('w05', o['main_path']['w05'], mp['combo_w05']), ('base', o['main_path']['base'], mp['base'])):
    for k, rk in (('FULL', 'FULL'), ('TR', 'TR'), ('VA', 'VA')):
        a, b = mine[k], theirs[rk]
        print(f'主路徑 {nm:5s} {k:4s} CAGR {a["CAGR"]*100:8.3f}/{b["CAGR"]*100:8.3f} 日曆 {a["CAGR_cal"]*100:8.3f}/{b["CAGR_cal"]*100:8.3f} '
              f'MDD {a["maxDD"]*100:8.3f}/{b["maxDD"]*100:8.3f} Sharpe {a["sharpe"]:.4f}/{b["sharpe"]:.4f}')
for k, v in o['main_path']['bears_short'].items():
    rb = K['main_path']['main_report']['bears']
    kk = BM[k]
    print(f'主路徑 七段 {k:8s} 短腿段內 {v["seg_ret"]*100:7.2f}/{rb["short"][kk]["seg_ret"]*100:7.2f} 短腿段內MDD {v["mdd"]*100:7.2f}/{rb["short"][kk]["mdd"]*100:7.2f} '
          f'組合MDD {o["main_path"]["bears_w03"][k]["mdd"]*100:7.2f}/{rb["combo_w03"][kk]["mdd"]*100:7.2f} 基底 {o["main_path"]["bears_base"][k]["mdd"]*100:7.2f}/{rb["base"][kk]["mdd"]*100:7.2f}')
print('逐年', {y: round(v * 100, 2) for y, v in o['main_path']['yearly_short'].items()})
print('研究員逐年', {y: round(v * 100, 2) for y, v in K['main_path']['yearly_short'].items()})
print('對數報酬 自算', {k: round(v * 100, 1) for k, v in o['main_path']['logret'].items() if k != 'by_year'}, '研究員',
      {k: round(v * 100, 1) for k, v in K['main_path']['short_log_ret'].items() if k in ('total', 'in_bears', 'outside')})
ny = o['main_path']['logret']['by_year']; print('逐年對數 >0 年數', sum(v > 0 for v in ny.values()), '/', len(ny), {y: round(v * 100, 1) for y, v in ny.items()})
yy = o['main_path']['yearly_short']; print('逐年簡單報酬 >0 年數', sum(v > 0 for v in yy.values()))
for k, v in o['underwater'].items():
    u = K['main_path']['underwater'][BM[k]]
    print(f'水下 {k:8s} {v["peak"]}→{v["trough"]}→{v["rec"]} 深 {v["depth"]*100:.2f}/{u["base_depth"]*100:.2f} 短腿中位 {v["short_ret"]["median"]*100:.2f}/{u["short_ret_20"]["median"]*100:.2f} '
          f'n+ {v["short_ret"]["n_pos"]}/{u["short_ret_20"]["n_pos"]} 組合淺 {v["combo_dd_diff"]["median"]*100:.2f}/{u["combo_w03_depth_diff_20"]["median"]*100:.2f}')
print('原切法對帳 自算', o['recon'], '研究員', K['recon_original_window'])
print('交易', o['trades']['n'], o['trades']['win'], o['trades']['top5pct'], o['trades']['n_stocks'])
print('執行', o['exec_trace']['counts'], o['exec_trace']['defer_cover'], o['exec_trace']['block_entry'])
print('E 校準', o['elig_cal'], '研究員', K['main_path']['elig_calibration'])
print('U 檢查', o['uptick_check'])
print('與研究員 nav 檔', o['vs_researcher_paths_maxabs'], o['vs_researcher_main'])
