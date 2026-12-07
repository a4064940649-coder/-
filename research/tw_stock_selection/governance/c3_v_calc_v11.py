#!/usr/bin/env python3
"""C3 PREREG 第九節 V_F、V_H 計算 v1.1（GOV；D-032 (4)；MON-60R 稽核 2.2；口徑同 D-029 (g)、D-030；C3_PREREG_PARAMS 第二節；MT_SPEC v1.3 2.3）。

用法：cd governance && python3 -I -B c3_v_calc_v11.py   → 輸出 governance/C3_V_VALUES_v11.txt（決定性；不含時間戳）
v1.0（c3_v_calc.py／C3_V_VALUES.txt）保留不動、並列凍結；本程式不讀 v1.0 程式，只讀 v1.0 輸出檔做對照（sha 須等於凍結值）。

v1.1 與 v1.0 唯一的差別：判欄（哪些欄是報酬序列、哪些進成員 (i)）
- v1.0 以「名稱含部位記號＋數值型態（全正且首值 >0.5 即當淨值）」推斷，MON-60R 2.2 指出漏判 25 欄、成員 (i) 漏去基準類欄。
- v1.1 改為逐檔白名單 WL：每個序列檔的每一欄都必須恰好命中一條規則（白名單「策略 S／基準 B／衍生參考 D」，或明列排除），
  否則拒絕執行；白名單另宣告欄的型態（淨值 nav／日報酬 ret／月超額 mexc），程式只核對數值與宣告相符（不符即拒絕），不再以數值推斷。
  - 成員 (ii) 全部報酬類欄＝白名單 S＋B＋D；成員 (i) 策略報酬欄＝白名單 S，再套 v1.0 相同的成本壓力版、資金規模路徑重複、窗內逐位元去重規則。
  - 明列排除 MON-60R 2.2(a) 的 25 欄：s7_locked_base／s8_drawdown_cap「…|strict|B」16 欄（底倉帳簿金額）、long_s53「_w／_sat_w」8 欄（權重）、
    new04 FIRST_H20_cash 1 欄（D-032(4) 指定排除）。
  - 成員 (i) 另去基準類欄（MON-60R 2.2(b)）：bench_30_70、cash、cb_ew_index、dep、e50／E50（0050 淨值者）、e0050、0050、r_0050、pool_ew、poolEW、
    TXBH（TX 期貨買進持有）、POOL_RS（歸因基準）；FOCUS_median_daily（各變體日報酬中位數合成，非試驗）列 D，只進 (ii)。
  白名單全表寫在輸出檔第七節。
- 其餘口徑全照 v1.0／D-030：144 讀法（窗 2×覆蓋 3×成員 2×頻率組 3×口徑 4）取最大、V_F＝max(年化 0.25, 全部估值)；日 ×252、月 ×12；
  V_H＝0.25；種子 20261207（無隨機步驟）；不讀 NEW-06／NEW-06-POST／NEW-06R、MIX-07、C3、live_tracking 等禁區；帳本只讀前 338 行。
- 對照：本程式在同一次執行內以 v1.0 判欄規則（逐字移植）重算 144 讀法，先核對與 v1.0 輸出檔第三節逐行相同、V_F repr 相同（不同即拒絕），
  再列 v1.0／v1.1 逐讀法差異（第四節），並判定 V_F 是否逐位元不變。
"""
from __future__ import annotations
import csv, hashlib, io, math, re, sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import optimize

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
AG = ROOT / 'agents'
sys.path.insert(0, str(HERE))
import mtlib as M  # noqa: E402

SEED = 20261207
np.random.seed(SEED)
OUT = HERE / 'C3_V_VALUES_v11.txt'
V10_OUT = HERE / 'C3_V_VALUES.txt'
V10_OUT_SHA = '0b8eb2eea8eac1703a54b2caeb68be84148b6e0431d4bf879ad200c34d97f00a'
V10_PROG_SHA = '5449dc028c6ea846f5f691dfe43d995fe008d782688809b762075a1229a2f354'
REG = HERE / 'trial_registry.csv'
REG_LINES = 338
REG_PREFIX_SHA = '3c965c5b8a03f0aace42b5360b878321c330ff776bb72d6c470be083d8ea7131'
O5_MEMBERS_SHA = 'abe0d2b671f5fabb1d830914c2ebf4291ce1efcb327f17fb62f581ad26e77435'
GRID = ROOT / 'benchmark/out/review/bvol_grid_daily.csv.gz'
O5 = AG / 'o_main_spa_breaks/data'
V_FLOOR_A = 0.25
WIN_H = ('2004-08-02', '2007-12-31')
WINS = {'W1': ('2008-01-02', '2026-11-20'), 'W2': ('2022-11-21', '2026-11-20')}
COVS = ['完整', '≥98%', 'min_obs24']
MEMS = ['(i)策略報酬欄', '(ii)全部報酬類欄']
MEAS = ['V_abs', 'V_IR0050', 'V_IRBVOL_d', 'V_IRBVOL_dt']
EXCL_IDS = {'S77': '非序列（訓練／驗證摘要）', 'CORR-D018-W12_PRE_HOLIDAY_0050': '非序列（results.json）', 'NEW-10': '基準（D-030）',
            'NEW-06': 'MIX-07 隔離（D-030）', 'NEW-06-POST': 'MIX-07 隔離（D-030）', 'NEW-06R': 'MIX-07 隔離（D-030）'}
FORBID = ['live_tracking', 'o_forward_infra_live', 'mix05/forward', '/c3/', 'mix07', 'mix_07', 'MIX-07', 'new06']
MONTHLY_EXCESS = {'s78_full_period_consistent_rule/grid_monthly_excess.csv.gz', 's81_breadth_fill_hold/train_monthly_excess.csv.gz',
                  's85_two_strategy_blend/monthly_excess.csv'}
COST_TOK = re.compile(r'^(x\d+(\.\d+)?|zero|ZERO|STRESS|stress|gross|GROSS)$')
CAP_PATH = re.compile(r'^(.*)\|\d+萬\|[+\-]?\d+$')
REQ_T = {'H': 848, 'F': 980}
N_POINTS = [('現行帳尾（第 338 行，D-028）', 6341, 11734), ('D 段登記後（示意）', 6348, 11743),
            ('H 段登記後（示意）', 6357, 11754), ('F 段登記後（示意）', 6366, 11765)]

# ------------------------------------------------------------ v1.0 判欄規則（逐字移植，只供對照重算；c3_v_calc.py sha 5449dc02…）
V10_BENCH_COLS = {'0050', 'E50', 'e50', 'e0050', 'r_0050', 'CASH', 'pool_ew', 'poolEW'}
V10_POS_COLS = {'w', 'hedge', 'pos_open', 'target', 'F_NTbn', 'state'}
V10_POS_PAT = re.compile(r'(frac|pos_|hedge|eff_stock|sigma_hat|invested|state|regime|F_NTbn|target)')


def v10_is_pos_col(c):
    return c in V10_POS_COLS or bool(V10_POS_PAT.search(c))


# ------------------------------------------------------------ v1.1 白名單（D-032(4)）
# 規則：(regex 全字匹配, 類別, 型態, 說明)。類別 S＝策略報酬／淨值（成員 (i)(ii)）；B＝基準類（只 (ii)）；D＝衍生參考（只 (ii)）；
#       X＝排除（兩版都不用；型態欄填 None）。每欄須恰好命中一條，否則拒絕。
CAPP = r'.+\|\d+萬\|\+\d'
S_CAP = (CAPP, 'S', 'nav', 'v3 引擎「<規則>|<金額>萬|<位移>」淨值路徑')
B0050 = ('0050', 'B', 'nav', '0050 淨值（基準）')
MON_B = 'MON-60R 2.2(a)：底倉帳簿金額（run.py navs[f"{cid}|strict|B"]＝st["B"]），非淨值'
MON_W = 'MON-60R 2.2(a)：權重欄（數值約 0.5～1.31），非報酬'
MON_C = 'MON-60R 2.2(a)＋D-032(4) 指定排除（MON 判為現金餘額；6.4～10.2 百萬元、76% 日變動為 0）'
POSX = '部位／訊號欄（名稱）'
S7_VAR = r'\|(strict|light|strict_x2|strict\|block5|strict\|delay[12]|strict\|shift[135])'
NAV_PATH_FILES = ['long_s10/nav_paths_v3.csv.gz', 'long_s11/nav_paths_v3.csv.gz', 'long_s133/nav_paths_v3.csv.gz',
                  'long_s133b/nav_paths_v3.csv.gz', 'long_s14/nav_paths_v3.csv.gz', 'long_s17/nav_paths_v3.csv.gz',
                  'long_s20/nav_paths_v3.csv.gz', 'long_s23/nav_paths_v3.csv.gz', 'long_s30/nav_paths_v3.csv.gz',
                  'long_s38/nav_paths_v3.csv.gz', 'long_s45/navs_family.csv.gz', 'long_s46/nav_paths_v3.csv.gz',
                  'long_s47/navs_family.csv.gz', 'long_s48/navs_family.csv.gz', 'long_s49/navs_family.csv.gz',
                  'long_s51/nav_paths_v3.csv.gz', 'long_s54/nav_paths_v3.csv.gz', 'long_s57/nav_paths_v3.csv.gz',
                  'long_s67/nav_paths_v3.csv.gz', 'long_s8/nav_paths_v3.csv.gz', 'long_timing/nav_paths_v3.csv.gz']


def _names(names, cls='S', form='nav', why='策略淨值'):
    return [(re.escape(n), cls, form, why) for n in names]


WL: dict[str, list] = {f: [S_CAP] for f in NAV_PATH_FILES}
WL.update({
    's94_revenue_coverage_ky/out/B_blk/navs20.csv.gz': [(r'\d+萬\|\+\d', 'S', 'nav', '「<金額>萬|<位移>」淨值路徑')],
    'long_s119/nav_long_s119.csv.gz': [
        (r'(S119|SURGE|combo50)_.+', 'S', 'nav', '策略淨值'),
        (r'TXBH_(strict|x2)', 'B', 'nav', 'TX 期貨買進持有（被動基準；run_long_s119.py navs[("BH",…)]）'),
        (r'pos_\w+', 'X', None, POSX)],
    'long_s134/nav_cells_v3.csv.gz': [(r'[MD]\|[A-Z]+_\w+\|0\.[05]', 'S', 'nav', '切換格淨值'),
                                      ('base_v3_strict', 'S', 'nav', '原策略淨值（參照）')],
    'long_s137/nav_sens.csv.gz': [(r'E\d[^|]*\|(G3_BG30|C30_cash|base)', 'S', 'nav', '敏感度格淨值（C30_cash 為 30% 現金控制組策略）')],
    'long_s138/nav_long_s138.csv.gz': [(r'v[23]_(strict|x2)_(orig_full|orig|G2|G1)', 'S', 'nav', '避險格淨值'),
                                       (r'v[23]_(strict|x2)_G[12]_hedge', 'X', None, POSX)],
    'long_s53/nav_long_s53.csv.gz': [
        (r'base_v[23]_(strict|x2)', 'S', 'nav', '原策略淨值（參照）'),
        (r'B(60|120)(_R)?\|(main_v3_strict|v3_x2|v3_cost0|v2_strict|v2_x2|E1_tx_open_v3|E2_open_fallback_v3|cash_v3|T_long_v3)', 'S', 'nav', '格淨值'),
        ('e0050', 'B', 'nav', '0050 淨值（基準）'),
        (r'B(60|120)(_R)?_(eff_stock|sigma_hat)', 'X', None, POSX),
        (r'B(60|120)(_R)?_(sat_)?w', 'X', None, MON_W)],
    'mix01/nav_mix.csv.gz': [(r'[WD]\d_\w+', 'S', 'nav', '組合淨值'), ('e50', 'B', 'nav', '0050 淨值（基準）'),
                             ('dep', 'B', 'nav', '存款／現金淨值（基準）')],
    'mix02/nav_main.csv.gz': [(r'(REF|C|P|K|X|RS)_\w+', 'S', 'nav', '組合淨值'), ('WF_stitched', 'S', 'nav', '前推拼接淨值'),
                              ('E50', 'B', 'nav', '0050 淨值（基準）')],
    'mix03/nav_main.csv.gz': [(r'[HCD]_[A-Z0-9_]+?(__x2)?', 'S', 'nav', '組合淨值'), ('WF_stitched', 'S', 'nav', '前推拼接淨值'),
                              ('E50', 'B', 'nav', '0050 淨值（基準）'), (r'\w+__(stockfrac|e50frac)', 'X', None, POSX),
                              ('GAP_state', 'X', None, POSX)],
    'mix04/nav_main.csv.gz': [(r'B\d(__x2)?', 'S', 'nav', '組合淨值'), ('C_SEL', 'S', 'nav', '組合淨值'),
                              ('WF_stitched', 'S', 'nav', '前推拼接淨值'), ('E50', 'B', 'nav', '0050 淨值（基準）'),
                              (r'\w+__(stockfrac|e50frac)', 'X', None, POSX), ('regime_prevclose', 'X', None, POSX)],
    'mix05/nav_hist.csv.gz': [(r'M[34](__x2)?', 'S', 'nav', '組合淨值'), (r'C_SEL(__x2)?', 'S', 'nav', '組合淨值'),
                              (r'B[34]_daily', 'S', 'nav', '組合淨值'), ('E50', 'B', 'nav', '0050 淨值（基準）'),
                              (r'\w+__(stockfrac|e50frac)', 'X', None, POSX), (r'regime_\w+', 'X', None, POSX)],
    'new01/nav_main.csv.gz': [(r'nav_(strict|x2|zero)', 'S', 'nav', '策略淨值'),
                              ('bench_30_70', 'B', 'nav', '30／70 基準淨值（MON-60R 2.2(b)）'),
                              ('cash', 'B', 'nav', '現金淨值（MON-60R 2.2(b)）'),
                              ('cb_ew_index', 'B', 'nav', '可轉債等權指數（MON-60R 2.2(b)）'),
                              ('e50', 'B', 'nav', '0050 淨值（基準）'), ('invested', 'X', None, POSX)],
    'new03/nav_main.csv.gz': [B0050, (r'(SOX|NDX)_K\d+(_x2|_zero)?', 'S', 'nav', '策略淨值'), (r'D1_all(_x2)?', 'S', 'nav', '策略淨值'),
                              (r'D2_beta0(_x2)?', 'S', 'nav', '策略淨值'), ('SURGE_v3', 'S', 'nav', '原策略淨值（參照）'),
                              ('COMBO_50_50_NDX_K5', 'S', 'nav', '組合淨值')],
    'new04/nav_main.csv.gz': [(r'(ALL|FIRST)_H\d+(_x2)?', 'S', 'nav', '策略淨值'), ('surge', 'S', 'nav', '原策略淨值（參照）'),
                              ('e50', 'B', 'nav', '0050 淨值（基準）'), ('FIRST_H20_cash', 'X', None, MON_C)],
    'new05/nav_main.csv.gz': [(r'sel_(strict|x2|zero|idle_e50)', 'S', 'nav', '策略淨值'), (r'[ACL]_(XC|XE|T20|T40)_strict', 'S', 'nav', '策略淨值'),
                              ('bench_30_70', 'B', 'nav', '30／70 基準淨值（MON-60R 2.2(b)）'),
                              ('cash', 'B', 'nav', '現金淨值（MON-60R 2.2(b)）'), ('e50', 'B', 'nav', '0050 淨值（基準）')],
    'new07/nav_main.csv.gz': [(r'(ALL|BIG|MULTI)_H\d+(_x2)?', 'S', 'nav', '策略淨值'),
                              ('MULTI_H120_cash', 'S', 'nav', '閒置現金描述格策略淨值（new07/run.py：idle="cash" 模擬的 nv；GOV 逐欄確認，MON-60R 2.2(b) 待確認項）'),
                              ('surge', 'S', 'nav', '原策略淨值（參照）'), ('e50', 'B', 'nav', '0050 淨值（基準）')],
    'new09/nav_main.csv.gz': [(r'sel_(strict|x2|zero|idle_dep)', 'S', 'nav', '策略淨值'), (r'(ALL|FIRST)_H\d+_strict', 'S', 'nav', '策略淨值'),
                              ('e50', 'B', 'nav', '0050 淨值（基準）'), ('cash', 'B', 'nav', '現金淨值（基準）')],
    'o_canslim_wide_exit/navs.csv.gz': [(r'[A-Z0-9_]+\|[A-Z0-9_]+', 'S', 'nav', '出場變體淨值'),
                                        ('V7X_jmean_norm', 'S', 'nav', '主策略淨值（參照，run.py cw.main_strategy_nav）'),
                                        (r'POOL_RS(_ZERO)?', 'B', 'nav', '歸因基準（run.py COLS_BASE：池子全部當訊號）'), B0050],
    'o_disposal_d0_exec_close/navs.parquet': [(r'(MAIN|STRESS|GROW\d+)\|[OC]\dx(CL1|CL|OA)', 'S', 'nav', '執行變體淨值'),
                                              ('FOCUS_median_daily', 'D', 'nav', '各 MAIN 變體日報酬中位數合成（s4_oos.py；不計入變體數，非試驗）')],
    'o_ext_canslim_xs/navs.csv.gz': _names(['MAIN', 'ZERO', 'STRESS', 'S20', 'S20_ZERO', 'S20_STRESS', 'C30', 'C30_STRESS', 'C300', 'C300_STRESS',
                                            'C1000', 'C1000_STRESS', 'RK_EPS', 'RK_LIQ', 'ALL', 'ALL_ZERO', 'abl_C', 'abl_A_cagr', 'abl_A_rev',
                                            'abl_N', 'abl_S', 'abl_L', 'abl_M', 'NONPIT', 'NONPIT_ZERO', 'ALL_NONPIT', 'NONPIT_S20', 'ADJ',
                                            'nb_eps15', 'nb_eps25', 'nb_rev15', 'nb_rev25', 'nb_high5', 'nb_high15', 'nb_trail8', 'nb_trail10',
                                            'nb_mkt120'], why='策略變體淨值')
                                    + [('E50', 'S', 'nav', '閒置資金放 0050 的策略變體淨值（run.py run("E50",…,idle="e50")；非 0050 基準）')],
    'o_ext_vcp_xs/navs.csv.gz': [(r'E\d_\w+\|(CASH|P50)', 'S', 'nav', '出場變體淨值')],
    's103_futures_overlay/sleeves.npz': [(r'nav\|s\d+\|\d+\|\d', 'S', 'nav', '套疊淨值'),
                                         (r'(sf|n)\|s\d+\|\d+\|\d', 'X', None, 'S103 非 nav 鍵（D-030：只用 nav|）'),
                                         ('e50', 'X', None, 'S103 非 nav 鍵（D-030：只用 nav|）')],
    's104_short_and_warrant/navs_shift0.csv.gz': _names(['K1_short', 'K1_combo_w0.3', 'K1_combo_w0.5', 'K2_long', 'K2_short', 'K2_dual', 'K2_combo',
                                                         'K3_warrant_sleeve', 'K3_combo', 'official_E0']) + [B0050],
    's107_roic_quality/nav_valid_frozen_vs_current.csv.gz': _names(['CUR', 'FZ']) + [B0050],
    's79_revenue_plus_other_signals/nav_frozen_vs_current.csv.gz': _names(['current', 'frozen']) + [B0050],
    's80_market_regime_layer/nav_std.csv.gz': _names(['CURRENT', 'EXIT_ALLCASH_M_BR40']) + [B0050],
    's90_institutional_flow/nav_valid_frozen_vs_current.csv.gz': _names(['CUR', 'FZ']),
    's96_valuation/nav_valid_frozen_vs_current.csv.gz': _names(['CUR', 'FZ']),
    's10_exit_details/navs.csv.gz': [(r'[A-Z0-9]+\|W(10|N)_70', 'S', 'nav', '出場變體淨值'), B0050],
    's113_short_term_new/nav_valid.csv.gz': _names(['nav']) + [('e50', 'B', 'nav', '0050 淨值（基準）')],
    's11_pead_second_signal/navs.csv.gz': _names(['E0', 'Q', 'QF', 'QR', 'C', 'CF', 'C0']) + [B0050],
    's120_cross_asset_etf/frozen_daily_returns_valid.csv': _names(['ret'], form='ret', why='策略日報酬'),
    's125_tdcc_holders/valid_nav.csv.gz': _names(['S125_net', 'S125_gross'], form='ret', why='策略日報酬')
                                          + [('pool_ew', 'B', 'ret', '池子等權日報酬（基準）'), ('e50', 'B', 'ret', '0050 日報酬（基準）')],
    's12_surge_size_tiers/navs.csv.gz': _names(['CUR', 'TL', 'TM', 'TS', 'Q55', 'Q55_L', 'Q55_MS', 'TL_ADV']) + [B0050],
    's134_market_switch/valid_nav_M_PCR_q20_0.0.csv.gz': _names(['ret'], form='ret', why='策略日報酬') + [('w', 'X', None, POSX)],
    's135_hedge_switch/valid_nav_M_SOXMA_200_fut_1.0.csv.gz': _names(['ret'], form='ret', why='策略日報酬') + [('hedge', 'X', None, POSX)],
    's137_cross_asset_sleeve/valid_daily_G3_BG30.csv.gz': _names(['ret'], form='ret', why='策略日報酬'),
    's138_inverse_etf_hedge/valid_nav_INV_e50_k1.0.csv.gz': _names(['ret'], form='ret', why='策略日報酬') + [('hedge', 'X', None, POSX)],
    's139_hedge_2008_2026/nav_s139.csv.gz': _names(['orig', 'C_cash']) + [('e0050', 'B', 'nav', '0050 淨值（基準）')],
    's14_corporate_events/navs.csv.gz': _names(['E0', 'D', 'DA', 'C', 'CA', 'C0']) + [B0050],
    's15_strong_pullback/navs.csv.gz': _names(['E0', 'P', 'C', 'C0', 'P40']) + [B0050],
    's16_surge_otc/navs.csv.gz': _names(['CUR', 'ALL', 'OTC', 'ALL_O20', 'ALL_RAW']) + [B0050],
    's17_surge_definition_family/navs.csv.gz': [(r'[A-Z0-9]+\|W(10|N)_70', 'S', 'nav', '定義變體淨值'), B0050],
    's19_xq_threshold/navs.csv.gz': [(r'[A-Z0-9]+\|(W10_70|SAT)', 'S', 'nav', '門檻變體淨值'), B0050],
    's30_defensive_base/basket_navs.csv.gz': _names(['LOWB', 'LBQ', 'HDLV', 'MIX']) + [('E50', 'B', 'nav', '0050 淨值（基準）')],
    's45_universe_threshold_family/navs.csv.gz': [(r'A\d+_P\d+', 'S', 'nav', '族群淨值'), B0050],
    's47_allocation_family/navs.csv.gz': [(r'S\d+_D\d+(_CASH)?', 'S', 'nav', '配置族群淨值'), B0050],
    's68_otc_universe_oos/navs.csv.gz': _names(['OTC', 'ALL', 'CUR', 'OTC_none', 'OTC_zero']) + [B0050],
    's7_locked_base/navs.csv.gz': [(r'W[0-9N]+_\d+L?' + S7_VAR, 'S', 'nav', '底倉策略淨值'), B0050,
                                   (r'W[0-9N]+_\d+L?\|strict\|B', 'X', None, MON_B),
                                   (r'W[0-9N]+_\d+L?\|strict\|stockfrac', 'X', None, POSX)],
    's8_drawdown_cap/navs.csv.gz': [(r'W[0-9N]+_\d+L(_C\d+)?' + S7_VAR, 'S', 'nav', '回撤上限策略淨值'), B0050,
                                    (r'W[0-9N]+_\d+L(_C\d+)?\|strict\|B', 'X', None, MON_B),
                                    (r'W[0-9N]+_\d+L(_C\d+)?\|strict\|stockfrac', 'X', None, POSX)],
    's9_signal_timing/navs.csv.gz': [(r'(A\d+|B11opt|B11pes)\|(open|close)\|W(10|N)_70', 'S', 'nav', '時點變體淨值'), B0050],
    's100_staged_entry/nav_2008_frozen_vs_current.csv.gz': [(r'V_(MASK|BRIDGE)\|.+', 'S', 'nav', '凍結／現行淨值'), B0050],
    's102_u1_u2/nav_2008_frozen_vs_current.csv.gz': [(r'V_(MASK|BRIDGE)\|.+', 'S', 'nav', '凍結／現行淨值'), B0050],
    's109_signal_freshness/nav_2008_frozen_vs_current.csv.gz': [(r'V_(MASK|BRIDGE)\|.+', 'S', 'nav', '凍結／現行淨值'), B0050],
    's110_let_winners_run/nav_2008_frozen_vs_current.csv.gz': [(r'V_(MASK|BRIDGE)\|.+', 'S', 'nav', '凍結／現行淨值'), B0050],
    's99_weakness_targeted_optimization/nav_2008_frozen_vs_current.csv.gz': [(r'V_(MASK|BRIDGE)\|.+', 'S', 'nav', '凍結／現行淨值'), B0050],
    'swing01/nav_main.csv.gz': [(r'[ETFV]_[SM]\d+(_x2|_1000wan)?', 'S', 'nav', '波段策略淨值'), ('SURGE_v3', 'S', 'nav', '原策略淨值（參照）'),
                                ('COMBO_50_50', 'S', 'nav', '組合淨值'), B0050],
    'swing02/nav_main.csv.gz': [(r'E[OI]*\d+X(_x2|_1000wan|_cash)?', 'S', 'nav', '波段策略淨值（_cash 為閒置現金格）'),
                                ('BASE_E_M40', 'S', 'nav', '波段策略淨值'),
                                (r'D4_(chosen|base)_top(5|10)_(pnl|ret)', 'S', 'nav', '禁買前 N 大贏家的策略淨值（穩健性格）'),
                                ('SURGE_v3', 'S', 'nav', '原策略淨值（參照）'), (r'COMBO_50_50_EI40X(_cash)?', 'S', 'nav', '組合淨值'), B0050],
    'w12_foreign_flow_bollinger_timing/main_daily.csv.gz': [('r_net', 'S', 'ret', '策略淨日報酬'), ('r_0050', 'B', 'ret', '0050 日報酬（基準）'),
                                                            ('poolEW', 'B', 'ret', '池子等權日報酬（基準）'),
                                                            (r'F_NTbn|target|pos_open', 'X', None, POSX)],
    # 月頻超額（對 0050）
    's78_full_period_consistent_rule/grid_monthly_excess.csv.gz': [(r'(STD\d+|W\d+|ACC|COMBO|YOY)\|MA\d+\|T\d+M\d+\|X\d+D?\|(NONE|NOENTRY)\|W(70|100)', 'S', 'mexc', '網格月超額')],
    's81_breadth_fill_hold/train_monthly_excess.csv.gz': [(r'C\d+\|D\d+\|(M\d+|NOMOM)\|(H\d|K\d+)#(LOT|ODD)', 'S', 'mexc', '網格月超額')],
    's85_two_strategy_blend/monthly_excess.csv': _names(['SURGE', 'PEAD_Q', 'DISP_D', 'PULLBACK_P', 'OTC_SURGE', 'MAIN_N10', 'CANSLIM_W', 'MA200_0050',
                                                         'MAIN_N10_stress', 'LOWB', 'LBQ', 'HDLV', 'MIX', 'H52_N10', 'N30', 'TURN_C', 'MINV'],
                                                        form='mexc', why='策略月超額') + [('state', 'X', None, POSX)],
})
_WLC = {f: [(re.compile(p), cls, form, why) for p, cls, form, why in rules] for f, rules in WL.items()}

INPUTS: dict[str, str] = {}


def sha_file(p: Path) -> str:
    h = hashlib.sha256(p.read_bytes()).hexdigest()
    INPUTS[str(p.relative_to(ROOT))] = h
    return h


def guard(p: Path):
    s = str(p)
    if any(k in s for k in FORBID):
        raise SystemExit(f'拒絕：禁區或隔離路徑 {s}')


def registry_rows():
    raw = REG.read_bytes().splitlines(keepends=True)[:REG_LINES]
    h = hashlib.sha256(b''.join(raw)).hexdigest()
    if len(raw) != REG_LINES or h != REG_PREFIX_SHA:
        raise SystemExit('拒絕：trial_registry 前 338 行與 FREEZE 錨點不符')
    INPUTS[f'governance/trial_registry.csv[行1-{REG_LINES}]'] = h
    return list(csv.DictReader(io.StringIO(b''.join(raw).decode('utf8'))))


def is_cost_variant(name):
    return any(COST_TOK.match(t) for t in re.split(r'[|_#\s]', name) if t)


# ------------------------------------------------------------ 讀檔（原始表一次讀入；兩套判欄共用）
def read_raw(rel):
    p = AG / rel; guard(p); sha_file(p)
    if rel in MONTHLY_EXCESS:
        d = pd.read_csv(p); d = d.set_index(d.columns[0])
        d.index = pd.PeriodIndex(d.index.astype(str), freq='M')
        return d
    if p.suffix == '.npz':
        z = np.load(p, allow_pickle=False)
        idx = pd.to_datetime(z['dates'])
        d = pd.DataFrame({k: z[k] for k in z.files if k != 'dates'}, index=idx)
    elif p.suffix == '.parquet':
        d = pd.read_parquet(p)
    else:
        d = pd.read_csv(p); d = d.set_index(d.columns[0])
    d.index = pd.to_datetime(d.index)
    return d[~d.index.duplicated()].sort_index()


def classify_v10(rel, d, nonret):
    """v1.0 判欄（c3_v_calc.py load_daily／load_monthly_excess 逐字移植）。"""
    out = {}
    if rel in MONTHLY_EXCESS:
        for c in d.columns:
            c = str(c)
            if v10_is_pos_col(c):
                nonret.append((rel, c, '部位／訊號欄（名稱）')); continue
            out[c] = pd.to_numeric(d[c], errors='coerce')
        return out
    cols = [c for c in d.columns if str(c).startswith('nav|')] if rel.endswith('.npz') else list(d.columns)
    for c in cols:
        c = str(c)
        if v10_is_pos_col(c):
            nonret.append((rel, c, '部位／訊號欄（名稱）')); continue
        s = pd.to_numeric(d[c], errors='coerce')
        v = s.dropna()
        if len(v) == 0:
            nonret.append((rel, c, '無數值')); continue
        if (v > 0).all() and v.iloc[0] > 0.5:
            r = v.pct_change(fill_method=None).iloc[1:]
        elif (v < 0).any() and abs(v.median()) < 0.05 and v.abs().max() < 1:
            r = v
        else:
            nonret.append((rel, c, '非報酬（數值型態）')); continue
        out[c] = r
    return out


def wl_match(rel, c):
    if rel not in _WLC:
        raise SystemExit(f'拒絕：序列檔不在白名單 {rel}')
    hits = [(cls, form, why) for rx, cls, form, why in _WLC[rel] if rx.fullmatch(c)]
    if len(hits) != 1:
        raise SystemExit(f'拒絕：{rel}｜{c} 命中白名單規則 {len(hits)} 條（須恰好 1 條）')
    return hits[0]


def classify_v11(rel, d, nonret, wl_rows):
    """v1.1 白名單判欄。回傳 {欄: 報酬序列}、{欄: 類別}。"""
    out, cls_of = {}, {}
    for c in d.columns:
        c = str(c)
        cls, form, why = wl_match(rel, c)
        if cls == 'X':
            nonret.append((rel, c, why)); wl_rows.append((rel, c, 'X', '-', why)); continue
        s = pd.to_numeric(d[c], errors='coerce')
        v = s.dropna()
        if len(v) == 0:
            raise SystemExit(f'拒絕：白名單欄無數值 {rel}｜{c}')
        if form == 'mexc':
            r = s
        elif form == 'nav':
            if not (v > 0).all():
                raise SystemExit(f'拒絕：宣告為淨值但有非正值 {rel}｜{c}')
            r = v.pct_change(fill_method=None).iloc[1:]
        elif form == 'ret':
            if not ((v < 0).any() and abs(v.median()) < 0.05 and v.abs().max() < 1):
                raise SystemExit(f'拒絕：宣告為日報酬但數值型態不符 {rel}｜{c}')
            r = v
        else:
            raise SystemExit(f'拒絕：未知型態 {form}')
        out[c] = r; cls_of[c] = cls
        wl_rows.append((rel, c, cls, form, why))
    return out, cls_of


# ------------------------------------------------------------ 計算工具（與 v1.0 相同）
def sr_vec(X):
    m = np.nanmean(X, axis=0); s = np.nanstd(X, axis=0, ddof=1)
    with np.errstate(invalid='ignore', divide='ignore'):
        return m / s


def var_ann(srs, ppy):
    srs = np.asarray(srs, float); srs = srs[np.isfinite(srs)]
    return (float(np.var(srs, ddof=1) * ppy) if len(srs) >= 2 else float('nan')), int(len(srs))


def nearest_grid(sig, levels):
    return np.argmin(np.abs(levels[None, :] - np.asarray(sig)[:, None]), axis=1)


def irbvol(R, rfv, G, levels, ppy):
    T, K = R.shape
    lr = np.log1p(R)
    sig = np.nanstd(lr, axis=0, ddof=1) * math.sqrt(ppy)
    gi = nearest_grid(sig, levels)
    srd = np.full(K, np.nan); srt = np.full(K, np.nan)
    lG = np.log1p(G)
    for j in np.unique(gi):
        cols = np.where(gi == j)[0]
        b = G[:, j][:, None]; mask = np.isfinite(R[:, cols])
        Rb = np.where(mask, b, np.nan)
        D = R[:, cols] - Rb
        srd[cols] = sr_vec(D)
        sb = np.nanstd(np.where(mask, lG[:, j][:, None], np.nan), axis=0, ddof=1) * math.sqrt(ppy)
        h = sig[cols] / sb
        Dt = (R[:, cols] - rfv[:, None]) - h[None, :] * (Rb - rfv[:, None])
        srt[cols] = sr_vec(Dt)
    return srd, srt


def dedupe(df):
    seen, keep = set(), []
    for c in df.columns:
        a = df[c].to_numpy(dtype=float)
        h = hashlib.sha256(np.where(np.isnan(a), np.inf, a).tobytes()).hexdigest()
        if h not in seen:
            seen.add(h); keep.append(c)
    return df[keep]


def strategy_filter(names_by_file, is_bench):
    """成員 (i) 名稱規則：去基準（is_bench）、成本壓力版、資金規模路徑重複（逐位元去重在窗內另做）。"""
    keep = set()
    for f, cols in names_by_file.items():
        seen_base = set()
        for c in cols:
            if is_bench(f, c) or is_cost_variant(c):
                continue
            m = CAP_PATH.match(c)
            if m:
                if m.group(1) in seen_base:
                    continue
                seen_base.add(m.group(1))
            keep.add(f'{f}::{c}')
    return keep


# ------------------------------------------------------------ 144 讀法（與 v1.0 主迴圈相同）
def run_readings(daily, mexcess, strat_keep, X):
    cal, grid, gcols, levels = X['cal'], X['grid'], X['gcols'], X['levels']
    o5_start, o5_end, fe, fr = X['o5_start'], X['o5_end'], X['fe'], X['fr']
    lines, results, zero_var = [], [], []
    P = lines.append
    o5_keep_i = set(fe.columns)
    for wn, (a, b) in WINS.items():
        a_, b_ = pd.Timestamp(a), pd.Timestamp(b)
        wcal = cal[(cal >= a_) & (cal <= b_)]; T = len(wcal)
        Dm = pd.DataFrame({k: s.reindex(wcal) for k, s in daily.items()})
        dropped = sum(int(((s.index >= a_) & (s.index <= b_)).sum()) - int(s.reindex(wcal).notna().sum()) for s in daily.values())
        rfw = grid['rf'].reindex(wcal).to_numpy(); b50 = grid['B0050'].reindex(wcal).to_numpy()
        Gw = grid[gcols].reindex(wcal).to_numpy()
        sel = [i for i, (s, e) in enumerate(zip(o5_start, o5_end))
               if not pd.isna(e) and s >= a_ - pd.Timedelta(days=0) and cal[cal > s][0] >= a_ and e <= b_]
        o5_days = sum(int(((cal > o5_start[i]) & (cal <= o5_end[i])).sum()) for i in sel)
        FE = fe.iloc[sel]; FR = fr.iloc[sel]
        rf_m = np.array([(1 + grid['rf'][(cal > o5_start[i]) & (cal <= o5_end[i])]).prod() - 1 for i in sel])
        Gm = np.array([(1 + grid[gcols][(cal > o5_start[i]) & (cal <= o5_end[i])]).prod().to_numpy() - 1 for i in sel])
        per = wcal.to_period('M')
        months = [m for m in pd.PeriodIndex(sorted(set(per)), freq='M')
                  if (cal[cal.to_period('M') == m] >= a_).all() and (cal[cal.to_period('M') == m] <= b_).all()]
        mdays = {m: int((cal.to_period('M') == m).sum()) for m in months}
        ME = pd.DataFrame({k: s.reindex(pd.PeriodIndex(months, freq='M')) for k, s in mexcess.items()})
        P(f'[{wn}] {a}～{b}：網格交易日 T＝{T}；o5 完整落窗訊號窗 {len(sel)} 個（{o5_days} 交易日）；曆月 {len(months)} 個；'
          f'日頻序列在窗內但不在網格日曆的觀測 {dropped} 筆（不用）')
        for cov in COVS:
            nd = Dm.notna().sum()
            if cov == '完整':
                kd = nd == T
            elif cov == '≥98%':
                kd = nd >= 0.98 * T
            else:
                kd = nd >= 24
            fe_days = FE.notna().mul(pd.Series([int(((cal > o5_start[i]) & (cal <= o5_end[i])).sum()) for i in sel], index=FE.index), axis=0).sum()
            fr_days = FR.notna().mul(pd.Series([int(((cal > o5_start[i]) & (cal <= o5_end[i])).sum()) for i in sel], index=FR.index), axis=0).sum()
            me_days = ME.notna().mul(pd.Series([mdays[m] for m in months], index=ME.index), axis=0).sum()

            def cov_ok(days, nobs):
                if cov == '完整':
                    return days == T
                if cov == '≥98%':
                    return days >= 0.98 * T
                return nobs >= 24
            kfe = cov_ok(fe_days, FE.notna().sum()); kfr = cov_ok(fr_days, FR.notna().sum()); kme = cov_ok(me_days, ME.notna().sum())
            for mem in MEMS:
                si = mem.startswith('(i)')
                D = Dm.loc[:, kd[kd].index]
                E = FE.loc[:, kfe[kfe].index]; Rr = FR.loc[:, kfr[kfr].index]; Xm = ME.loc[:, kme[kme].index]
                D = D.loc[:, D.std(ddof=1) > 0]
                zr = set(Rr.columns[~(Rr.std(ddof=1) > 0)]); Rr = Rr.loc[:, Rr.std(ddof=1) > 0]
                E = E[[c for c in E.columns if c not in zr]]; Xm = Xm.loc[:, Xm.std(ddof=1) > 0]
                if cov == COVS[0] and mem == MEMS[0]:
                    zero_var.append((wn, int((~(Dm.std(ddof=1) > 0)).sum()), int((~(FR.std(ddof=1) > 0)).sum())))
                if si:
                    D = dedupe(D[[c for c in D.columns if c in strat_keep]])
                    E = dedupe(E[[c for c in E.columns if c in o5_keep_i]]); Rr = dedupe(Rr)
                    Xm = dedupe(Xm[[c for c in Xm.columns if c in strat_keep]])
                Rd = D.to_numpy(float)
                sr = {}
                sr[('日', 'V_abs')] = (sr_vec(Rd - rfw[:, None]), 252)
                sr[('日', 'V_IR0050')] = (sr_vec(Rd - b50[:, None]), 252)
                if Rd.shape[1]:
                    d1, d2 = irbvol(Rd, rfw, Gw, levels, 252)
                else:
                    d1 = d2 = np.array([])
                sr[('日', 'V_IRBVOL_d')] = (d1, 252); sr[('日', 'V_IRBVOL_dt')] = (d2, 252)
                Rm = Rr.to_numpy(float)
                ir_m = np.concatenate([sr_vec(E.to_numpy(float)), sr_vec(Xm.to_numpy(float))]) if (E.shape[1] + Xm.shape[1]) else np.array([])
                sr[('月', 'V_IR0050')] = (ir_m, 12)
                sr[('月', 'V_abs')] = (sr_vec(Rm - rf_m[:, None]) if Rm.shape[1] else np.array([]), 12)
                if Rm.shape[1]:
                    m1, m2 = irbvol(Rm, rf_m, Gm, levels, 12)
                else:
                    m1 = m2 = np.array([])
                sr[('月', 'V_IRBVOL_d')] = (m1, 12); sr[('月', 'V_IRBVOL_dt')] = (m2, 12)
                for ms in MEAS:
                    vd, nd_ = var_ann(*sr[('日', ms)]); vm, nm_ = var_ann(*sr[('月', ms)])
                    pooled = np.concatenate([np.asarray(sr[('日', ms)][0]) * math.sqrt(252), np.asarray(sr[('月', ms)][0]) * math.sqrt(12)])
                    vp, np_ = var_ann(pooled, 1)
                    results += [(wn, cov, mem, '日', ms, vd, nd_), (wn, cov, mem, '月', ms, vm, nm_), (wn, cov, mem, '日＋月', ms, vp, np_)]
    return results, lines, zero_var


def top_of(results):
    df = pd.DataFrame(results, columns=['窗', '覆蓋', '成員', '頻率組', '口徑', 'V年化', '條數'])
    fin = df[np.isfinite(df['V年化'])]
    return fin.sort_values(['V年化', '窗', '覆蓋', '成員', '頻率組', '口徑'], ascending=[False, True, True, True, True, True]).iloc[0]


def fmt_row(r):
    return f'  | {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5]:.6f} | {r[6]} |'


# ------------------------------------------------------------ 主程式
def main():
    prog_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    rows = registry_rows()
    mt_sha = sha_file(HERE / 'mtlib.py'); sha_file(HERE / 'C3_PREREG_PARAMS.txt'); sha_file(HERE / 'MULTIPLE_TESTING_SPEC.txt')
    if sha_file(V10_OUT) != V10_OUT_SHA:
        raise SystemExit('拒絕：v1.0 輸出檔 C3_V_VALUES.txt sha 與凍結值不符')
    v10_text = V10_OUT.read_text(encoding='utf8')
    grid = pd.read_csv(GRID, parse_dates=['date']).set_index('date'); sha_file(GRID)
    gcols = [c for c in grid.columns if re.fullmatch(r'BVOL\d\d', c)]
    levels = np.array([int(c[4:]) / 100 for c in gcols])
    cal = grid.index

    used_ids, excluded, files = {}, [], {}
    for x in rows:
        cov = x['序列覆蓋']
        if not (cov.startswith('完整') or cov.startswith('部分')):
            continue
        rid, f = x['題目代號'], x['序列檔'].strip()
        if rid in EXCL_IDS:
            excluded.append((x['序'], rid, f, EXCL_IDS[rid])); continue
        guard(AG / f)
        if 'family_excess' in f:
            files.setdefault('o5', []).append(rid); continue
        files.setdefault(f, []).append(rid)
    o5_ids = files.pop('o5')
    if set(files) != set(WL):
        raise SystemExit(f'拒絕：序列檔清單與白名單不一致：缺白名單 {sorted(set(files) - set(WL))}；多餘 {sorted(set(WL) - set(files))}')

    S10 = dict(daily={}, mexcess={}, names={}, starts={}, used=[], nonret=[])
    S11 = dict(daily={}, mexcess={}, names={}, starts={}, used=[], nonret=[])
    cls11: dict[tuple, str] = {}
    wl_rows: list = []
    for f in sorted(files):
        raw = read_raw(f)
        c10 = classify_v10(f, raw, S10['nonret'])
        c11, k11 = classify_v11(f, raw, S11['nonret'], wl_rows)
        for c, k in k11.items():
            cls11[(f, c)] = k
        for S, cols in ((S10, c10), (S11, c11)):
            S['names'][f] = list(cols)
            tgt = S['mexcess'] if f in MONTHLY_EXCESS else S['daily']
            for c, s in cols.items():
                tgt[f'{f}::{c}'] = s
            if f in MONTHLY_EXCESS:
                S['starts'][f] = str(min(s.dropna().index.min() for s in cols.values()))
            else:
                S['starts'][f] = str(min(s.index.min() for s in cols.values()).date())
            S['used'].append((','.join(files[f]), f, len(cols)))

    # o5（與 v1.0 相同）
    if hashlib.sha256((O5 / 'family_members.csv').read_bytes()).hexdigest() != O5_MEMBERS_SHA:
        raise SystemExit('拒絕：o5 族群檔 sha 不符凍結值')
    sha_file(O5 / 'family_members.csv')
    fe = pd.read_parquet(O5 / 'family_excess.parquet'); sha_file(O5 / 'family_excess.parquet')
    fr = pd.read_parquet(O5 / 'family_ret.parquet'); sha_file(O5 / 'family_ret.parquet')
    bench = pd.read_parquet(O5 / 'bench.parquet'); sha_file(O5 / 'bench.parquet')
    for S in (S10, S11):
        S['starts']['o5 family_excess'] = str(fe.index.min().date())
    o5_start = list(fe.index)
    o5_end = []
    gb = grid['B0050']
    for i, t in enumerate(o5_start):
        if i + 1 < len(o5_start):
            o5_end.append(o5_start[i + 1]); continue
        errs = [(abs((1 + gb[(cal > t) & (cal <= d)]).prod() - 1 - bench['r0050'].iloc[i]), d) for d in cal[cal > t][:40]]
        e_best, d_best = min(errs) if errs else (1.0, pd.NaT)
        o5_end.append(d_best if e_best < 1e-3 else pd.NaT)
    o5_end = pd.DatetimeIndex(o5_end)
    chk = []
    for i, (a, b) in enumerate(zip(o5_start, o5_end)):
        if a >= cal[0] and not pd.isna(b):
            chk.append(abs((1 + gb[(cal > a) & (cal <= b)]).prod() - 1 - bench['r0050'].iloc[i]))
    chk = np.array(chk); o5_align_err = float(chk.max()); o5_align_med = float(np.median(chk)); o5_align_n = int((chk > 1e-5).sum())
    if o5_align_med > 1e-6 or o5_align_err > 0.01 or o5_align_n > 0.02 * len(chk):
        raise SystemExit(f'拒絕：o5 窗對齊核對失敗（中位 {o5_align_med}、最大 {o5_align_err}、>1e-5 窗數 {o5_align_n}）')
    X = dict(cal=cal, grid=grid, gcols=gcols, levels=levels, o5_start=o5_start, o5_end=o5_end, fe=fe, fr=fr)

    keep10 = strategy_filter(S10['names'], lambda f, c: c in V10_BENCH_COLS)
    keep11 = strategy_filter(S11['names'], lambda f, c: cls11[(f, c)] != 'S')
    res10, _, _ = run_readings(S10['daily'], S10['mexcess'], keep10, X)
    res11, lines, zero_var = run_readings(S11['daily'], S11['mexcess'], keep11, X)

    # ---- v1.0 重現核對（第三節逐行、V_F repr）
    top10 = top_of(res10)
    V10_F_a = max(V_FLOOR_A, float(top10['V年化']))
    v10_sec3 = [s for s in v10_text.split('三、V_F 全部讀法')[1].split('\n四、')[0].splitlines() if s.startswith('  | W')]
    if v10_sec3 != [fmt_row(r) for r in res10]:
        raise SystemExit('拒絕：以 v1.0 判欄重算的 144 讀法與 C3_V_VALUES.txt 第三節不一致（移植有誤）')
    m = re.search(r'V_F 年化＝(\S+)　→ 管線每期（日）V＝(\S+)', v10_text)
    if m.group(1) != repr(V10_F_a) or m.group(2) != repr(V10_F_a / 252):
        raise SystemExit('拒絕：以 v1.0 判欄重算的 V_F 與 C3_V_VALUES.txt 不一致')

    top = top_of(res11)
    V_F_a = max(V_FLOOR_A, float(top['V年化']))
    V_H_a = V_FLOOR_A
    V_F_d, V_H_d = V_F_a / 252, V_H_a / 252
    vf_same = repr(V_F_a) == m.group(1) and repr(V_F_d) == m.group(2)

    h0 = pd.Timestamp(WIN_H[0])
    h_cover = [(f, S11['starts'][f], '是' if pd.Timestamp(S11['starts'][f]) <= h0 else '否') for f in sorted(S11['starts'])]
    nH = sum(1 for _, _, ok in h_cover if ok == '是')

    inputs_list = '\n'.join(f'{h}  {k}' for k, h in sorted(INPUTS.items()))
    inputs_sha = hashlib.sha256(inputs_list.encode()).hexdigest()

    # ---- 成員差異（名稱層級；窗內逐位元去重前）
    all10 = set(S10['daily']) | set(S10['mexcess']); all11 = set(S11['daily']) | set(S11['mexcess'])

    o = []
    O = o.append
    O('C3 PREREG 第九節 V 值 v1.1（GOV；D-032 (4)；判欄改白名單；口徑同 D-029 (g)、D-030）')
    O('=' * 100)
    O('依據：governance/C3_PREREG_PARAMS.txt 第二節；MULTIPLE_TESTING_SPEC.txt v1.3 2.1、2.3、4.4b；DECISIONS D-029 (d)(g)、D-030、D-032 (4)；'
      'agents/data_monitor/mon60r/AUDIT_MON60R.txt 第 2 節。')
    O('本檔由 governance/c3_v_calc_v11.py 決定性產生（種子 20261207；無隨機步驟）；未讀任何 C3、MIX-07（含 NEW-06／NEW-06R 整檔）、live_tracking 或禁區序列；不產生 p 值。')
    O(f'與 v1.0 並列：v1.0 程式 governance/c3_v_calc.py（sha {V10_PROG_SHA}）、輸出 governance/C3_V_VALUES.txt（sha {V10_OUT_SHA}）不動。')
    O('')
    O('一、結果')
    O(f'  V_F 年化＝{V_F_a!r}　→ 管線每期（日）V＝{V_F_d!r}')
    O(f'      取 max 的來源：{"讀法估值 " + str(top["窗"]) + "／" + str(top["覆蓋"]) + "／" + str(top["成員"]) + "／" + str(top["頻率組"]) + "／" + str(top["口徑"]) + f"＝{float(top['V年化']):.6f}（{int(top['條數'])} 條）" if float(top["V年化"]) > V_FLOOR_A else "下限年化 0.25（全部估值皆較小）"}')
    O(f'      全部讀法最大估值＝{float(top["V年化"]):.6f}（{top["窗"]}／{top["覆蓋"]}／{top["成員"]}／{top["頻率組"]}／{top["口徑"]}，{int(top["條數"])} 條）；下限 0.25')
    O(f'  V_H 年化＝{V_H_a!r}　→ 管線每期（日）V＝{V_H_d!r}')
    O(f'      H 窗 {WIN_H[0]}～{WIN_H[1]} 完整覆蓋的已保存序列＝{nH} 條（<30；三口徑皆不可估）；B-VOL 網格起於 {cal[0].date()}，H 窗 V_IRBVOL 亦不可估。')
    O('  V_fam（F07）＝年化 0.25（F07 已保存序列 1 條部分序列，<2 條不可估；PARAMS 2.2(c)、D-029 (d)）。')
    O(f'  V_F 與 v1.0 逐位元比較（repr 字串）：v1.0 年化 {m.group(1)}／日 {m.group(2)}；v1.1 年化 {V_F_a!r}／日 {V_F_d!r} → '
      + ('逐位元相同' if vf_same else '不同（停下，不得凍結；回報總監）'))
    O(f'  v1.0 重現核對：以 v1.0 判欄規則在本次執行內重算 144 讀法，與 C3_V_VALUES.txt 第三節逐行相同、V_F repr 相同（不符即拒絕執行）。')
    O(f'  程式 sha256（governance/c3_v_calc_v11.py）＝{prog_sha}')
    O(f'  輸入清單 sha256（下列「sha256  路徑」各行以 \\n 連接後的 sha256）＝{inputs_sha}')
    O(f'  mtlib.py sha256＝{mt_sha}')
    O('')
    O('二、DSR 門檻（mtlib.expected_max_sr、mtlib.dsr；SR0＝√V×[(1−γ)Φ⁻¹(1−1/N)＋γΦ⁻¹(1−1/(Ne))]；所需 Sharpe＝DSR 恰為 0.95 的年化 SR̂，常態 γ3＝0、γ4＝3）')
    O('  判定以執行時帳尾 N、N_upper 為準；下列 N 只是現值與示意（PREREG 3.4）。H 用 V_H、T＝848；F 用 V_F、T＝980。')
    O('  | 時點 | 段 | 年化 V | N | SR0 日 | SR0 年化 | 所需年化 SR̂ | N_upper | SR0 日 | SR0 年化 | 所需年化 SR̂ |')
    for seg, Vd, Va in [('H', V_H_d, V_H_a), ('F', V_F_d, V_F_a)]:
        T = REQ_T[seg]
        for lab, n, nu in N_POINTS:
            cells = []
            for N in (n, nu):
                s0 = M.expected_max_sr(N, Vd)
                req = optimize.brentq(lambda s: M.dsr(s, T, N, Vd)['dsr'] - 0.95, 0.0, 2.0, xtol=1e-14)
                cells.append(f'{N:,} | {s0:.10f} | {s0 * math.sqrt(252):.4f} | {req * math.sqrt(252):.4f}')
            O(f'  | {lab} | {seg} | {Va:.6f} | ' + ' | '.join(cells) + ' |')
    O('  敏感度（只報告，不判定；MT 2.3(c)）：SR0 年化（N＝6,341／11,734）')
    for seg, Va in [('H', V_H_a), ('F', V_F_a)]:
        for k, vv in [('0.5×', 0.5 * Va), ('2×', 2 * Va), ('年化 0.04', 0.04)]:
            O(f'    {seg} {k}（年化 V {vv:.6f}）：' + '／'.join(f'{M.expected_max_sr(N, vv / 252) * math.sqrt(252):.4f}' for N in (6341, 11734)))
    O('')
    O('三、V_F 全部讀法 v1.1（年化；條數＝可估 SR 的試驗數；nan＝不可估或 <2 條；V_IRBVOL＝max(d, d̃)，兩版分列）')
    O('  | 窗 | 覆蓋 | 成員 | 頻率組 | 口徑 | V 年化 | 條數 |')
    for r in res11:
        O(fmt_row(r))
    O('')
    O('四、與 v1.0 逐讀法差異（v1.0 值為本次以 v1.0 判欄重算的全精度值；已核與 C3_V_VALUES.txt 第三節六位小數逐行相同）')
    n_same = sum(1 for a, b in zip(res10, res11) if repr(a[5]) == repr(b[5]) and a[6] == b[6])
    n_nan = sum(1 for a, b in zip(res10, res11) if not np.isfinite(a[5]) and not np.isfinite(b[5]))
    diffs = [(a, b) for a, b in zip(res10, res11) if not (repr(a[5]) == repr(b[5]) and a[6] == b[6])]
    dmax = max((abs(b[5] - a[5]) for a, b in diffs if np.isfinite(a[5]) and np.isfinite(b[5])), default=0.0)
    O(f'  讀法 {len(res11)}：值與條數逐位元相同 {n_same}（其中兩版皆 nan {n_nan}）；不同 {len(diffs)}；不同者 |Δ| 最大 {dmax:.6f}。')
    by_f = {}
    for a, b in diffs:
        by_f.setdefault(a[3], 0); by_f[a[3]] += 1
    O('  不同者按頻率組：' + '、'.join(f'{k} {v}' for k, v in sorted(by_f.items())) + ('（月頻全部逐位元相同）' if '月' not in by_f else ''))
    O(f'  最大讀法：v1.0 {top10["窗"]}／{top10["覆蓋"]}／{top10["成員"]}／{top10["頻率組"]}／{top10["口徑"]}＝{float(top10["V年化"])!r}；'
      f'v1.1 {top["窗"]}／{top["覆蓋"]}／{top["成員"]}／{top["頻率組"]}／{top["口徑"]}＝{float(top["V年化"])!r}')
    O('  | 窗 | 覆蓋 | 成員 | 頻率組 | 口徑 | v1.0 V 年化 | v1.1 V 年化 | Δ（v1.1−v1.0） | v1.0 條數 | v1.1 條數 | 逐位元 |')
    for a, b in zip(res10, res11):
        same = repr(a[5]) == repr(b[5]) and a[6] == b[6]
        dd = (b[5] - a[5]) if (np.isfinite(a[5]) and np.isfinite(b[5])) else float('nan')
        O(f'  | {a[0]} | {a[1]} | {a[2]} | {a[3]} | {a[4]} | {a[5]!r} | {b[5]!r} | {dd:+.6f} | {a[6]} | {b[6]} | {"同" if same else "異"} |')
    O('')
    O('五、窗與資料說明（v1.1）')
    for s in lines:
        O('  ' + s)
    O(f'  o5 訊號窗對齊：以 bench.r0050 與日網格 B0050 窗內複利逐窗核對，{len(chk)} 窗，誤差中位 {o5_align_med:.1e}、最大 {o5_align_err:.2e}、>1e-5 者 {o5_align_n} 窗（0050 資料版本差；判準：中位 ≤1e-6、最大 ≤0.01、>1e-5 者 ≤2%）；末窗終點 {o5_end[-1].date() if not pd.isna(o5_end[-1]) else "不可定（不用）"}。')
    O('  月頻 V_abs、V_IRBVOL 只有 o5 family_ret（原始報酬 1,800 條）可估；o5 其餘 5,072 條與 S78、S81、S85 只有對 0050 超額，該二口徑不可估。')
    for wn_, nd0, nr0 in zero_var:
        O(f'  {wn_}：窗內原始報酬標準差為 0 或窗內無觀測而不估者——日頻 {nd0} 欄、o5 family_ret {nr0} 條（其 family_excess 同步不用）；同 mtlib.var_sr_from_trials 的 std>0 條件。')
    O('  成員 (i)＝白名單 S 類，再去成本壓力版（名稱記號 x<數字>、zero、ZERO、STRESS、stress、gross、GROSS）、資金規模路徑重複（「<規則>|<金額>萬|<位移>」只留檔內第一條）、'
      '窗內逐位元相同序列只留第一條；(ii)＝白名單 S＋B＋D。覆蓋：完整＝窗內每個網格交易日都有觀測；≥98%＝有觀測交易日 ≥0.98·T；min_obs24＝≥24 期。')
    O('')
    O('六、使用與排除的序列檔、成員差異')
    O('  使用（題目代號｜檔案｜v1.1 白名單報酬類欄數｜v1.0 報酬類欄數）：')
    n10 = {f: n for _, f, n in S10['used']}
    for ids, f, n in S11['used']:
        O(f'    {ids}｜{f}｜{n}｜{n10[f]}')
    O(f'    {",".join(o5_ids[:3])} 等 {len(o5_ids)} 列｜o_main_spa_breaks/data/family_excess.parquet（{fe.shape[1]} 條）＋family_ret.parquet（{fr.shape[1]} 條）（兩版相同，不經判欄）')
    O(f'  報酬類欄總數（不含 o5）：v1.1 {len(all11)}（S {sum(1 for v in cls11.values() if v == "S")}、B {sum(1 for v in cls11.values() if v == "B")}、'
      f'D {sum(1 for v in cls11.values() if v == "D")}）；v1.0 {len(all10)}。成員 (i) 名稱層級（逐位元去重前）：v1.1 {len(keep11)}；v1.0 {len(keep10)}。')
    O('  成員 (ii) 移出（v1.0 當報酬欄、v1.1 白名單排除）：')
    for k in sorted(all10 - all11):
        f, c = k.split('::', 1)
        why = next((w for (ff, cc, w) in S11['nonret'] if ff == f and cc == c), '?')
        O(f'    {f}｜{c}｜{why}')
    O('  成員 (ii) 移入（v1.0 判為非報酬、v1.1 白名單收）：' + ('無' if not (all11 - all10) else ''))
    for k in sorted(all11 - all10):
        O(f'    {k.replace("::", "｜")}')
    O('  成員 (i) 移出（名稱層級；不含已自 (ii) 移出者）：')
    for k in sorted((keep10 - keep11) & all11):
        f, c = k.split('::', 1)
        O(f'    {f}｜{c}｜白名單類別 {cls11[(f, c)]}')
    O('  成員 (i) 移入（名稱層級）：' + ('無' if not (keep11 - keep10) else ''))
    for k in sorted(keep11 - keep10):
        f, c = k.split('::', 1)
        O(f'    {f}｜{c}｜白名單類別 {cls11[(f, c)]}（v1.0 因名稱等於基準欄名 {c} 而去除）')
    O('  MON-60R 2.2(a) 的 25 欄：本版全部由白名單明列排除；其中 s7_locked_base WN_100|strict|B 在 v1.0 已因數值型態判為非報酬，實際自 v1.0 移出者 24 欄。')
    O('  排除的題目：')
    for sq, rid, f, why in excluded:
        O(f'    序 {sq} {rid}｜{f}｜{why}')
    O('  H 窗覆蓋核對（檔案｜最早觀測｜覆蓋 2004-08-02 起？）：')
    for f, st, ok in h_cover:
        O(f'    {f}｜{st}｜{ok}')
    O('')
    O('七、白名單全表（檔案｜欄｜類別｜型態｜說明）；類別 S＝策略（成員 (i)(ii)）、B＝基準類（只 (ii)）、D＝衍生參考（只 (ii)）、X＝排除（兩版都不用）')
    O('  規則（檔案｜regex 全字匹配｜類別｜型態｜說明）：')
    for f in sorted(WL):
        for p, cls, form, why in WL[f]:
            O(f'    {f}｜{p}｜{cls}｜{form or "-"}｜{why}')
    O('  逐欄（每欄恰好命中一條規則）：')
    cnt = {}
    for f, c, cls, form, why in wl_rows:
        cnt[cls] = cnt.get(cls, 0) + 1
        O(f'    {f}｜{c}｜{cls}｜{form}｜{why}')
    O('  合計：' + '、'.join(f'{k} {cnt[k]}' for k in sorted(cnt)) + f'；共 {len(wl_rows)} 欄。')
    O('')
    O('八、輸入檔 sha256')
    for line in inputs_list.splitlines():
        O('  ' + line)
    OUT.write_text('\n'.join(o) + '\n', encoding='utf8')
    print(f'V_F 年化 {V_F_a!r}（日 {V_F_d!r}）；V_F 與 v1.0 逐位元{"相同" if vf_same else "不同"}；V_H 年化 {V_H_a!r}（日 {V_H_d!r}）；'
          f'讀法 {len(res11)}（與 v1.0 不同 {len(diffs)}）；程式 {prog_sha}；輸入清單 {inputs_sha}')


if __name__ == '__main__':
    main()
