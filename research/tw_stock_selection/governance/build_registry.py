#!/usr/bin/env python3
"""GOV-02：重建策略試驗紀錄總表（trial_registry.csv）與策略家族表（strategy_families.csv）。

只讀既有檔；只寫本資料夾。用法（倉庫根目錄或任何位置皆可）：
    python3 -I -B research/tw_stock_selection/governance/build_registry.py [scan.json]
scan.json（選用）：序列檔盤點（由 scan_series() 產生；未給則現場掃描）。

口徑
- 「計入試驗數」＝該題依帳上規則（PREREG／FINDINGS 自述、ledger、MON 更正）應計的格數。
- 「帳上累計記錄值」＝當時帳本（BACKLOG／trial_ledger／各題自述）寫下的累計 N；空白＝當時沒寫。
- 「累計N」＝本表逐列加總。最後一列與帳上 N＝4,766 的差額，在 reconciliation.csv 逐項說明；不改帳上 N。
- 「實跑格數」＝已知實際跑過報酬的格數（含帳上規則不計的描述格、驗收格、重疊格）；空白＝不明。
"""
import csv, gzip, hashlib, json, os, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TS = HERE.parent                       # research/tw_stock_selection
AG = TS / 'agents'
EXCL_DIRS = ('live_tracking', 'o_forward_infra_live', 'o_g8p2a_protocol_addendum', 'comp01_taifex_sweep', 'data01_source_map')
EXCL_SUB = ('/dry', '/replicate', '/monitor', '/forward', '/rep_', '/v2_bug', '/archive')

# ------------------------------------------------------------------ 家族定義
FAMILIES = [
    # code, 名稱, 共同機制, 共用資料, 參數軸
    ('F01_SURGE_SELECT', 'SURGE 主策略選股定義', '月營收動能（SURGE）排名選股；改名單定義、門檻、股池、訊號時點', 'TWSE/TPEx 日K panel、月營收（MOPS）、0050 含息基準、正式回測引擎', '名次 N、SURGE 門檻、股池（成交值×股價）、動能門檻、訊號日偏移、上市／上櫃'),
    ('F02_SURGE_EXIT', 'SURGE 出場規則', '同一 SURGE 名單，改出場／持有規則', '同 F01', '均線出場、停損、持有期、讓獲利奔跑、提早出場'),
    ('F03_SURGE_SIZING', 'SURGE 部位與資金配置', '同一 SURGE 名單，改每檔權重、衛星比例、分批、核心衛星', '同 F01＋0050 底倉', '衛星比例 70～100%、每檔上限、分批、整張／零股、集中度'),
    ('F04_SURGE_FILTER', 'SURGE 名單加條件過濾／重排', '在 SURGE 名單上加基本面、籌碼、估值、產業或事件條件剔除或重排', '同 F01＋財報、法人、融資券、集保、估值、產業別', '過濾變數、門檻分位、重排權重'),
    ('F05_REGIME_OVERLAY', '市場環境減碼層', '疊在 SURGE（或 0050）上的大盤狀態減碼／抱現金', '同 F01＋加權指數、市場寬度', '寬度門檻、均線長度、減碼比例'),
    ('F06_HEDGE_OVERLAY', '衍生品／反向 ETF 避險或槓桿疊加', '以期貨、反向或槓桿 ETF 疊加在主策略或 0050 上', '同 F01＋期貨日K（各題自用）、00632R、00631L、費半', '避險比例、訊號（均線、SOX、PCR）、執行價'),
    ('F07_INDEX_TIMING', '大盤獨立擇時（TX／0050）', '只對大盤曝險做時序擇時，不選股', '加權指數、0050、期貨或選擇權日資料（各題自用）', '訊號變數、均線長度、分位門檻、持有天數'),
    ('F08_CROSS_ASSET', '跨資產配置／底倉替代', '把 0050 底倉部分換成債、金、海外 ETF 或輪動', '0050、海外／債券／黃金 ETF、美債／黃金代理序列', '資產池、回看月數、配置比例'),
    ('F09_EVENT', '個股公司事件策略', '公司事件後買進／避開（現增、股利、庫藏股、減資、收購、贈與、私募、IPO、指數成分變動）', '同 panel＋MOPS 公告、事件清單', '事件定義、持有期、進場延遲、同池對照'),
    ('F10_DISPOSAL', '處置股策略', '交易所處置／注意股事件的進出規則', '同 panel＋官方處置清單', '處置期間、進場日 d0／d1、出場、上市／上櫃'),
    ('F11_WEB_RULES', '網路／書籍規則', '外部公開規則照抄或代理實作（技術型態、經典因子、名人選股法）', '同 panel（多為 2006 起）', '各規則自身參數（均線、突破、分位、持有）'),
    ('F12_COMBO', '策略組合／窮舉組合', '把多個既有策略或格子按權重組合，或窮舉組合', '各成員淨值', '成員集合、權重法、再平衡'),
    ('F13_MULTIFACTOR', '多因子選股混合', '趨勢／動能／價值／成長／技術因子合成排名＋環境曝險', '同 panel＋財報、估值', '因子組合、均線、名次、季度／月度'),
    ('F14_MACRO_TIMING', '總經／貨幣擇時', '貨幣供給缺口、利率決定 0050 與定存切換', '央行貨幣統計（含初值版）、0050、定存利率', '指標、門檻、判斷頻率'),
    ('F15_STANDALONE_OTHER', '其他獨立策略', '可轉債近平價、美股牽動補漲、美股新制事件研究等', '各題自用（CB、美股、加權指數）', '各題自身參數'),
    ('F16_SWING', '中波段策略', '財報、投信、外資、價值訊號的中波段持有', '同 panel＋財報、法人', '訊號、持有期、閒置現金處理'),
    ('F17_SURGE_DATA_ENGINE', 'SURGE 資料／引擎版本', '同一規則在不同資料版本、引擎、成本或執行假設下重算', '同 F01（不同版本 panel、PIT 營收、執行引擎）', '資料版本、成本、執行時點、種子／換股日 j'),
]
FAM_NAME = {f[0]: f[1] for f in FAMILIES}
DEP = {
    'F01_SURGE_SELECT': '與 F02～F05、F17 共用同一 SURGE 名單、同一營收 panel、同一 0050 底倉與引擎；多數格與現行逐日高度相關（o5 主策略改版族群 410 條 Li-Ji 有效數 33）；長期重跑（LONG-*）與原題同規則不同期間，屬同一假設的重測',
    'F02_SURGE_EXIT': '進場名單與 F01 相同，只差出場；與 F01、F03 相關極高（LONG-S47／S48 有多格與 S8／S10／S38／S51 淨值逐日相同）',
    'F03_SURGE_SIZING': '名單與出場同 F01，只改權重；0050 底倉占比使各格與 0050 相關 0.8 以上',
    'F04_SURGE_FILTER': '在 F01 名單上剔除／重排；被剔除的多是同一批大贏家，故各題失敗原因相同（相依）',
    'F05_REGIME_OVERLAY': '共用加權指數與市場寬度訊號；同一空頭（2008、2022）主導全部結果；與 F06、F07、F14 的大盤曝險相依',
    'F06_HEDGE_OVERLAY': '疊在 F01（SURGE）或 0050 上；避險部位多以 TX／0050 為標的，與 F05、F07 相依',
    'F07_INDEX_TIMING': '只持 TX／0050 或空手，報酬＝大盤×曝險；與 0050 及 F05、F14 高度相依',
    'F08_CROSS_ASSET': '主體仍是 0050 底倉＋SURGE 衛星，只換底倉一部分；與 F03 相依',
    'F09_EVENT': '事件股多與 F01 股池重疊；常以同池等權或 0050 為基準；各事件樣本互相獨立程度較高',
    'F10_DISPOSAL': '處置腿多次重建（o9、o13、disposal_*），同一事件清單不同執行假設，彼此近乎重複',
    'F11_WEB_RULES': '共用同一日 K panel（2006 起），技術規則多為大盤 β＋小型股暴露，彼此相關中高',
    'F12_COMBO': '成員是其他家族的線性組合（o5 窮舉組合、combo_search、MIX-01、S85），與成員完全相依，不是新的獨立假設',
    'F13_MULTIFACTOR': '共用 panel 與財報；MIX-03～05 沿用 MIX-02 凍結選股，屬同核心延伸',
    'F14_MACRO_TIMING': 'NEW-06、NEW-06-POST、NEW-06R 同一假設三次（改讀日平均、事後敏感度）；0050／定存二選一，與 F07 相依',
    'F15_STANDALONE_OTHER': '資料來源較獨立（CB、美股），但報酬仍多以台股大盤為主要曝險',
    'F16_SWING': '共用 panel、財報與法人資料；與 F04、F09 訊號重疊',
    'F17_SURGE_DATA_ENGINE': '同一規則不同資料／引擎版本，報酬幾乎相同（相關接近 1），計次但資訊量極低',
}

FOLDER_FAM = {  # o5 族群資料夾 → 家族
    'strategy_ensemble': 'F12_COMBO', 'combo_search': 'F12_COMBO', 'o_infra_v3_rebuild': 'F17_SURGE_DATA_ENGINE',
    'exit_rules': 'F02_SURGE_EXIT', 'o_rev_survivorship': 'F17_SURGE_DATA_ENGINE', 'main_v2': 'F17_SURGE_DATA_ENGINE',
    'o_stagger_tranche': 'F03_SURGE_SIZING', 'o_disposal_rejudge': 'F10_DISPOSAL', 'integrate_o4': 'F12_COMBO',
    'concentration_equity': 'F03_SURGE_SIZING', 'momentum_family': 'F01_SURGE_SELECT', 'o_v4_revenue_patch_official': 'F17_SURGE_DATA_ENGINE',
    'main_refine': 'F01_SURGE_SELECT', 'independent_audit': 'F17_SURGE_DATA_ENGINE', 'o_msci_inclusion_avoid': 'F09_EVENT',
    'rev_announce': 'F01_SURGE_SELECT', 'manual_screen': 'F01_SURGE_SELECT', 'o_largecap_leg': 'F01_SURGE_SELECT',
    'integrate_o2': 'F12_COMBO', 'integrate_o1': 'F12_COMBO', 'o_capacity_tsmc_gap': 'F03_SURGE_SIZING', 'turnover_buffer': 'F02_SURGE_EXIT',
    'tpex_main': 'F01_SURGE_SELECT', 'o_issuance_avoid': 'F09_EVENT', 'o_cb_board_runup': 'F09_EVENT', 'revenue_longhistory': 'F01_SURGE_SELECT',
    'o_hold_buffer_fresh': 'F02_SURGE_EXIT',
}

# ------------------------------------------------------------------ 逐題資料（label, 家族, 計入, 實跑, 資料夾, 帳上累計, 備註）
S = []
def add(label, fam, n, real=None, folder=None, book=None, note='', concl=None, date=None, prereg=None):
    S.append(dict(label=label, fam=fam, n=n, real=real, folder=folder, book=book, note=note, concl=concl, date=date, prereg=prereg))

def build_rows():
    # A. o5 長歷史族群 2,319（o_main_spa_breaks/data/family_members.csv，F_long）
    fm = AG / 'o_main_spa_breaks/data/family_members.csv'
    cnt, allcnt = {}, {}
    with open(fm, encoding='utf8') as f:
        for r in csv.DictReader(f):
            allcnt[r['folder']] = allcnt.get(r['folder'], 0) + 1
            if r['F_long'] == 'True':
                cnt[r['folder']] = cnt.get(r['folder'], 0) + 1
    order = sorted(cnt, key=lambda k: (-cnt[k], k))
    for i, k in enumerate(order):
        fam = FOLDER_FAM.get(k, 'F11_WEB_RULES' if re.match(r'w(1|3|4|12)_', k) else 'F17_SURGE_DATA_ENGINE')
        note = 'o5 長歷史族群成員（F_long）；帳上 2,319 即此族群條數'
        if k == 'strategy_ensemble':
            note += '；其中 1,002 條為 o5 依 elib.simulate 重跑的窮舉組合（原題未存淨值）'
        add(f'FAM-{k}', fam, cnt[k], real=None, folder=k, book=2319 if i == len(order) - 1 else None, note=note,
            concl='族群成員；o1～o20 無任何成員通過 G1～G8', date='2026-10-28（o5 彙整）', prereg='族群')
    nshort = sum(allcnt.values()) - sum(cnt.values())
    add('FAM-SHORT', 'F12_COMBO', 0, real=nshort, folder='o_main_spa_breaks',
        note=f'o5 族群中非長歷史成員 {nshort} 條（含 strategy_ensemble 窮舉組合重跑 4,070 條、短歷史淨值 483 條）；帳上 G3 只計長歷史 2,319，這些未計入 N（潛在低估，見 FINDINGS）',
        concl='未入帳；有視窗報酬序列（family_excess.parquet）', date='2026-10-28（o5 彙整）', prereg='族群')
    add('O10-O12', 'F17_SURGE_DATA_ENGINE', 0, real=None, folder='original_o12',
        note='o10～o12 報告的族群為 2,334／2,374／2,385 條；o13 改以「2,319＋o9 46＋o13 208＝2,573」記帳，o10～o12 新增條目是否併入不明（明細不足）',
        concl='明細不足', date='2026-11-03', prereg='不明')
    add('O9', 'F10_DISPOSAL', 46, real=None, folder='original_o9', book=2365,
        note='o9 輪新增 46 條（o13 DIRECTOR_REPORT 記「o9 46 條」）；逐條明細未記錄（明細不足）',
        concl='o9 四題皆不可投資', date='2026-11-02')
    add('O13', 'F10_DISPOSAL', 208, real=None, folder='o_disposal_d0_exec_close', book=2573,
        note='o13「本題 208 條」（處置腿 d0 可執行重建的 j 格）', concl='K1 觸發，結案（不可投資）', date='2026-11-10')
    add('O-VCP', 'F11_WEB_RULES', 12, 12, 'o_ext_vcp_xs', 2585, 'N 2,573→2,585', concl='VCP 突破警示不可投資')
    add('O-CANSLIM', 'F11_WEB_RULES', 34, 34, 'o_ext_canslim_xs', 2619,
        '本題 FINDINGS 寫 2,573＋34＝2,607（未計 VCP 12）；帳上依序 2,585＋34＝2,619', concl='CAN SLIM 腳本原樣不可投資')
    add('O-CANSLIM-WIDE', 'F11_WEB_RULES', 81, None, 'o_canslim_wide_exit', 2700, 'N 2,619→2,700', concl='判不可用（+3.26pp，t 0.41）')
    for k, real, nt in [('S1', None, ''), ('S2', None, ''), ('S3', None, ''), ('S4', None, ''), ('S5', 6, 'PREREG 寫「格子就是下面 6 格」'), ('S6', 8, 'FINDINGS 寫 8 格')]:
        add(k, 'F01_SURGE_SELECT' if k in ('S1', 'S2', 'S3', 'S4') else 'F03_SURGE_SIZING', 0, real, None, None,
            ('帳上未計：S7 自 2,700 起算，未含 S1～S6 的格數；' + nt + '（潛在低估）').rstrip('；'))
    chain = [('S7', 9, 2709, 'F03_SURGE_SIZING'), ('S8', 5, 2714, 'F05_REGIME_OVERLAY'), ('S9', 34, 2748, 'F01_SURGE_SELECT'), ('S10', 20, 2768, 'F02_SURGE_EXIT'),
             ('S11', 6, 2774, 'F04_SURGE_FILTER'), ('S12', 5, 2779, 'F03_SURGE_SIZING'), ('S13', 24, 2803, 'F04_SURGE_FILTER'), ('S14', 4, 2807, 'F09_EVENT'),
             ('S15', 3, 2810, 'F01_SURGE_SELECT'), ('S16', 3, 2813, 'F01_SURGE_SELECT'), ('S17', 12, 2825, 'F01_SURGE_SELECT'), ('S18', 0, None, 'F01_SURGE_SELECT'),
             ('S19', 11, 2836, 'F01_SURGE_SELECT'), ('S20', 8, 2844, 'F01_SURGE_SELECT'), ('S21', 6, 2850, 'F04_SURGE_FILTER'), ('S22', 0, None, 'F04_SURGE_FILTER'),
             ('S23', 7, 2857, 'F05_REGIME_OVERLAY'), ('S24', 0, None, 'F01_SURGE_SELECT'), ('S25', 4, 2861, 'F04_SURGE_FILTER'), ('S26', 0, None, 'F17_SURGE_DATA_ENGINE'),
             ('S27', 0, None, 'F01_SURGE_SELECT')]
    for k, n, b, fam in chain:
        add(k, fam, n, None, None, b, '描述／總檢／資料不足，帳上不計' if n == 0 else 'PREREG N_before→N_after')
    add('S28', 'F04_SURGE_FILTER', 4, None, None, 2865, '2,861→2,865')
    add('S29', 'F04_SURGE_FILTER', 6, None, None, None, 'PREREG「N 加 6（5 候選＋1 對照）」；帳上累計鏈（S31 2,869、S32 2,874）未見加入（並行起算碰撞）')
    add('S30', 'F03_SURGE_SIZING', 4, None, None, 2865, 'PREREG 亦寫 2,861→2,865，與 S28 同起點（並行起算碰撞）')
    add('S31', 'F04_SURGE_FILTER', 4, None, None, 2869, '2,865→2,869')
    add('S32', 'F03_SURGE_SIZING', 5, None, None, 2874, '2,869＋4 候選＋1 對照＝2,874（PREREG 自註 S29／S30 平行進行）')
    add('S33', 'F04_SURGE_FILTER', 5, None, None, None, 'PREREG「N 加 5（4 候選＋1 對照）」；帳上鏈未見加入（並行起算碰撞）')
    add('S35', 'F01_SURGE_SELECT', 0, None, None, 2880, 'PREREG 未寫格數；BACKLOG 只寫「N＝2,880 左右（研究中心彙總）」（明細不足）')
    add('S34', 'F17_SURGE_DATA_ENGINE', 4, None, None, 2884, 'PREREG「N：+4」；BACKLOG「N≈2,884」（S52 錨點）')
    for k, n, fam, nt in [('S36', 9, 'F01_SURGE_SELECT', ''), ('S37', 0, 'F17_SURGE_DATA_ENGINE', '執行研究，帳上不計'),
                          ('S38', 0, 'F03_SURGE_SIZING', '風險選擇表 16 格描述，帳上不計（實跑 16）'), ('S39', 0, 'F17_SURGE_DATA_ENGINE', '資料敏感度，帳上不計'),
                          ('S40', 0, 'F17_SURGE_DATA_ENGINE', '資料敏感度，帳上不計'),
                          ('S41', 2, 'F04_SURGE_FILTER', 'PREREG「N：＋2」，但 S52 錨點加總（2,884＋122）未列 S41（帳上漏計）'),
                          ('S42', 0, 'F01_SURGE_SELECT', '描述，帳上不計'), ('S43', 6, 'F02_SURGE_EXIT', ''), ('S44', 5, 'F01_SURGE_SELECT', ''),
                          ('S45', 14, 'F01_SURGE_SELECT', ''), ('S46', 44, 'F01_SURGE_SELECT', ''), ('S49', 5, 'F05_REGIME_OVERLAY', ''),
                          ('S48', 23, 'F02_SURGE_EXIT', ''), ('S47', 13, 'F03_SURGE_SIZING', ''), ('S50', 3, 'F02_SURGE_EXIT', '')]:
        add(k, fam, n, 16 if k == 'S38' else None, None, 3006 if k == 'S50' else None,
            nt or 'S52 SPEC N.increments_after_anchor')
    add('S51', 'F03_SURGE_SIZING', 0, 3, None, None, 'S98 註記「未記數：S51（3 格，與 S47 重疊）」')
    add('S52', 'F17_SURGE_DATA_ENGINE', 0, None, None, None, '多重檢定總檢，不測新規則')
    inc = [('S53', 6, 'F03_SURGE_SIZING'), ('S54', 7, 'F05_REGIME_OVERLAY'), ('S55', 0, 'F17_SURGE_DATA_ENGINE'), ('S56', 6, 'F03_SURGE_SIZING'), ('S57', 5, 'F02_SURGE_EXIT'),
           ('S58', 3, 'F17_SURGE_DATA_ENGINE'), ('S59', 0, 'F05_REGIME_OVERLAY'), ('S60', 0, 'F04_SURGE_FILTER'), ('S61', 0, 'F05_REGIME_OVERLAY'), ('S62', 0, 'F03_SURGE_SIZING'),
           ('S63', 0, 'F03_SURGE_SIZING'), ('S64', 0, 'F03_SURGE_SIZING'), ('S65', 0, 'F03_SURGE_SIZING'), ('S66', 0, 'F08_CROSS_ASSET'), ('S67', 3, 'F03_SURGE_SIZING'),
           ('S68', 2, 'F01_SURGE_SELECT'), ('S69', 0, 'F17_SURGE_DATA_ENGINE'), ('S70', 3, 'F04_SURGE_FILTER'), ('S71', 0, 'F17_SURGE_DATA_ENGINE'), ('S72', 0, 'F01_SURGE_SELECT'),
           ('S73', 0, 'F01_SURGE_SELECT'), ('S74', 0, 'F02_SURGE_EXIT'), ('S75', 0, 'F17_SURGE_DATA_ENGINE'), ('S76', 0, 'F01_SURGE_SELECT'), ('S77', 146, 'F01_SURGE_SELECT'),
           ('S78', 288, 'F01_SURGE_SELECT'), ('S79', 109, 'F04_SURGE_FILTER'), ('S80', 66, 'F05_REGIME_OVERLAY'), ('S81', 192, 'F03_SURGE_SIZING'), ('S82', 0, 'F01_SURGE_SELECT'),
           ('S83', 0, 'F05_REGIME_OVERLAY'), ('S84', 0, 'F05_REGIME_OVERLAY'), ('S85', 28, 'F12_COMBO'), ('S86', 0, 'F03_SURGE_SIZING'), ('S87', 16, 'F04_SURGE_FILTER'),
           ('S88', 19, 'F04_SURGE_FILTER'), ('S89', 26, 'F02_SURGE_EXIT'), ('S90', 30, 'F04_SURGE_FILTER'), ('S91', 28, 'F04_SURGE_FILTER'), ('S92', 12, 'F04_SURGE_FILTER'),
           ('S93', 12, 'F04_SURGE_FILTER'), ('S94', 2, 'F01_SURGE_SELECT'), ('S95', 1, 'F04_SURGE_FILTER'), ('S96', 10, 'F04_SURGE_FILTER'), ('S97', 0, 'F17_SURGE_DATA_ENGINE')]
    unl = {'S71': 'S98 註記未記數（B1/B2 兩規則＋n 與下限兩輪）', 'S72': '安慰劑（隨機排名），原 SPEC 寫明不計', 'S76': '描述性', 'S82': 'S98 註記：有 1 個事後題庫規則未計',
           'S83': 'S98 註記：45 個領先指標檢定未計', 'S84': '描述性', 'S97': '描述性（執行）'}
    for k, n, fam in inc:
        add(k, fam, n, None, None, 4026 if k == 'S97' else None, unl.get(k, 'S98 run_a.py INC 表（BACKLOG 逐行加總）' if n else '描述／診斷，帳上不計'))
    add('S98', 'F17_SURGE_DATA_ENGINE', 0, None, None, 4026, '多重檢定更新；核定 N＝4,026（3,006＋1,020）')
    add('S99', 'F02_SURGE_EXIT', 6, None, None, 4032, '')
    add('S100', 'F03_SURGE_SIZING', 8, None, None, 4040, '')
    add('S101', 'F17_SURGE_DATA_ENGINE', 0, None, None, None, '描述性，試驗 +0')
    add('S102', 'F01_SURGE_SELECT', 5, None, None, 4045, '')
    add('S103', 'F06_HEDGE_OVERLAY', 16, 16, None, None, 'PREREG cells 16 格（F1a/F1b 等四題組）；帳上 4,045→4,049 鏈未列（併入約數 4,100）')
    add('S104', 'F06_HEDGE_OVERLAY', 20, 20, None, None, 'PREREG「K1 8、K2 8、K3 4」；ledger LONG-S104 註「原 S104 已計 20 格」，但帳上逐筆鏈未見（併入約數 4,100）')
    add('S105', 'F06_HEDGE_OVERLAY', 6, 6, None, None, 'PREREG cells 6 格；帳上鏈未列（併入約數 4,100）')
    add('S106', 'F09_EVENT', 0, None, None, None, '盤點，未新增試驗')
    add('S107', 'F04_SURGE_FILTER', 4, None, None, 4049, '')
    add('S108', 'F03_SURGE_SIZING', 0, 80, None, None, '描述性，N +0（實跑 80 格）')
    add('S109', 'F01_SURGE_SELECT', 3, None, None, 4052, '')
    add('S110', 'F02_SURGE_EXIT', 4, None, None, 4053, 'BACKLOG 寫 +4、累計約 4,053（應為 4,056：與 S109 同起點 4,049 並行起算碰撞，差 3）')
    t = [('S111', 0, 'F17_SURGE_DATA_ENGINE', '描述性'), ('S112', 8, 'F07_INDEX_TIMING', 'PREREG n_cells 8'), ('S113', 6, 'F16_SWING', 'FINDINGS「資料窺探 N +6」'),
         ('S114', 4, 'F07_INDEX_TIMING', 'PREREG grids 4'), ('S115', 6, 'F09_EVENT', 'FINDINGS「試驗數 +6」'), ('S116', 6, 'F09_EVENT', 'PREREG trials「+6 格」'),
         ('S117', 6, 'F07_INDEX_TIMING', 'PREREG grids 6'), ('S118', 8, 'F09_EVENT', 'FINDINGS「訓練 6＋驗證 1」＋第 5 節事後多看一格「試驗數 +1」'),
         ('S119', 5, 'F07_INDEX_TIMING', 'PREREG grids 5'), ('S120', 6, 'F08_CROSS_ASSET', 'PREREG grids 6'), ('S121', 6, 'F07_INDEX_TIMING', 'PREREG grids 6'),
         ('S122', 7, 'F09_EVENT', 'PREREG trials「訓練 6 格＋驗證 1 格」'), ('S123', 6, 'F07_INDEX_TIMING', 'PREREG grids 6'),
         ('S124', 7, 'F07_INDEX_TIMING', 'FINDINGS「訓練 6 格＋驗證 1 格」'), ('S125', 6, 'F04_SURGE_FILTER', 'PREREG snooping_count 6'),
         ('S126', 6, 'F07_INDEX_TIMING', 'PREREG「6 格＋初篩 9 格」（初篩 9 格未計，實跑 15）'), ('S127', 7, 'F09_EVENT', 'PREREG trial_count「訓練 6＋驗證 1」'),
         ('S128', 6, 'F07_INDEX_TIMING', 'PREREG cells 6'), ('S129', 0, 'F15_STANDALONE_OTHER', '改做資料收集，N 不增加'),
         ('S130', 0, 'F07_INDEX_TIMING', '只做資料收集'), ('S131', 0, 'F04_SURGE_FILTER', '只做資料收集'), ('S132', 0, 'F12_COMBO', '組合框架，試驗 +0；FINDINGS 引用當時 N 4,108')]
    for k, n, fam, nt in t:
        nt2 = nt + ('；帳上無逐題入帳，S133／S134 以「研究中心累計 4,100」約數起算（明細不足）' if n else '')
        add(k, fam, n, 15 if k == 'S126' else None, None, 4100 if k == 'S132' else None, nt2)
    add('S133', 'F04_SURGE_FILTER', 32, 32, None, 4132, '4 訊號×8＝32；4,100→4,132。trial_ledger 未列本題（帳上漏計 32）')
    add('S134', 'F05_REGIME_OVERLAY', 33, 33, None, 4133, '4,100＋33＝4,133（與 S133 同起點，未含 S133 的 32）；ledger 以 4,133 為起點')
    add('S135', 'F06_HEDGE_OVERLAY', 41, 41, None, 4174, 'ledger 首列：4,133＋41')
    add('S136', 'F09_EVENT', 14, 14, None, 4179, '本題自寫 4,165＋14＝4,179（4,165＝4,100＋32＋33，未含 S135）；trial_ledger 未列本題（帳上漏計 14）')
    add('S137', 'F08_CROSS_ASSET', 6, 6, None, 4180, 'ledger 4,174＋6＝4,180（本題 FINDINGS 寫 4,179＋6＝4,185）')
    add('S138', 'F06_HEDGE_OVERLAY', 4, 4, None, 4189, 'ledger 記 4 格但累計由 4,180 跳到 4,189（＋9）：研究員以 4,179＋S137 預留 6＋4 起算；多出的 5 不對應任何格（帳上多計 5）')
    add('S139', 'F06_HEDGE_OVERLAY', 2, 2, None, 4191, '')
    return S

LEDGER_FAM = {
    'LONG-S134': 'F05_REGIME_OVERLAY', 'LONG-S119': 'F06_HEDGE_OVERLAY', 'LONG-S53': 'F03_SURGE_SIZING', 'LONG-S137': 'F08_CROSS_ASSET', 'LONG-S138': 'F06_HEDGE_OVERLAY',
    'LONG-S54': 'F05_REGIME_OVERLAY', 'LONG-S23': 'F05_REGIME_OVERLAY', 'LONG-S57': 'F02_SURGE_EXIT', 'LONG-S8': 'F05_REGIME_OVERLAY', 'LONG-S30': 'F03_SURGE_SIZING',
    'LONG-S38': 'F03_SURGE_SIZING', 'LONG-S51': 'F03_SURGE_SIZING', 'LONG-S27': 'F01_SURGE_SELECT', 'LONG-S67': 'F03_SURGE_SIZING', 'LONG-S46': 'F01_SURGE_SELECT',
    'LONG-S17': 'F01_SURGE_SELECT', 'LONG-S42': 'F01_SURGE_SELECT', 'LONG-S72': 'F01_SURGE_SELECT', 'LONG-S10': 'F02_SURGE_EXIT', 'LONG-S80': 'F05_REGIME_OVERLAY',
    'LONG-TIMING': 'F05_REGIME_OVERLAY', 'LONG-S104': 'F06_HEDGE_OVERLAY', 'LONG-S20': 'F01_SURGE_SELECT', 'LONG-S14': 'F09_EVENT', 'LONG-S11': 'F04_SURGE_FILTER',
    'LONG-S133': 'F04_SURGE_FILTER', 'LONG-S133B': 'F04_SURGE_FILTER', 'LONG-S45': 'F01_SURGE_SELECT', 'LONG-S47': 'F03_SURGE_SIZING', 'LONG-S48': 'F02_SURGE_EXIT',
    'SWING-01': 'F16_SWING', 'SURGE-DIAG': 'F01_SURGE_SELECT', 'LONG-S49': 'F05_REGIME_OVERLAY', 'LONG-S50': 'F02_SURGE_EXIT', 'SWING-02': 'F16_SWING',
    'NEW-01': 'F15_STANDALONE_OTHER', 'NEW-03': 'F15_STANDALONE_OTHER', 'NEW-04': 'F09_EVENT', 'NEW-05': 'F09_EVENT', 'NEW-06': 'F14_MACRO_TIMING',
    'NEW-06-POST': 'F14_MACRO_TIMING', 'NEW-07': 'F09_EVENT', 'NEW-09': 'F09_EVENT', 'NEW-10': 'F15_STANDALONE_OTHER', 'MIX-01': 'F12_COMBO',
    'MIX-02': 'F13_MULTIFACTOR', 'MIX-03': 'F13_MULTIFACTOR', 'MIX-04': 'F13_MULTIFACTOR', 'MON-48事後': 'F13_MULTIFACTOR', 'MIX-05': 'F13_MULTIFACTOR',
    'NEW-06R': 'F14_MACRO_TIMING',
}

def ledger_folder(lbl):
    m = {'SWING-01': 'swing01', 'SWING-02': 'swing02', 'SURGE-DIAG': 'surge_diag', 'NEW-06-POST': 'new06', 'MON-48事後': 'data_monitor/mon48',
         'LONG-TIMING': 'long_timing', 'NEW-06R': 'new06r'}
    if lbl in m: return m[lbl]
    return lbl.lower().replace('-', '').replace('long', 'long_') if lbl.startswith('LONG') else lbl.lower().replace('-', '')

# ------------------------------------------------------------------ 輔助
def s_folder(label):
    m = re.fullmatch(r'S(\d+)', label)
    if not m: return None
    c = sorted(p.name for p in AG.glob(f's{m.group(1)}_*') if p.is_dir())
    return c[0] if c else None

def read_text(p):
    try: return Path(p).read_text(encoding='utf8', errors='replace')
    except Exception: return ''

BL = [l for l in read_text(TS / 'BACKLOG.md').split('\n')] + [l for l in read_text(AG / 'BACKLOG.md').split('\n')]

def find_line(label):
    """先找「日期後 30 字內出現代號」的行（該題本身的紀錄），偏好含結論字樣者；找不到才退而求其次。"""
    pat = re.compile(r'(?<![A-Za-z0-9_-])' + re.escape(label) + r'(?![0-9A-Za-z～、／])')
    near, far = [], []
    for l in BL:
        md = re.match(r'^\s*-\s*\**\s*(2026-\d\d-\d\d)[^\n]{0,8}?', l)
        if not md: continue
        m = pat.search(l)
        if not m: continue
        (near if m.start() - md.end() <= 30 else far).append((md.group(1), l))
    for group in (near, far if not near else []):
        good = [x for x in group if re.search(r'完成|不通過|通過|不可用|結案|不成立|維持', x[1])]
        if good: return min(good)
        if group: return min(group)
    return None

def first_date(folder):
    if not folder: return ''
    for nm in ('FINDINGS.txt', 'FINDINGS.md', 'PREREG.txt', 'PREREG.json'):
        m = re.search(r'2026-\d\d-\d\d', read_text(AG / folder / nm)[:3000])
        if m: return m.group(0) + '（檔內）'
    return ''

def concl_from(line, label):
    if not line: return ''
    t = re.sub(r'\*\*', '', line)
    i = t.find(label)
    t = t[i + len(label):] if i >= 0 else t
    t = re.sub(r'^[^：:]{0,60}[：:]', '', t, count=1).strip()
    t = t.split('。')[0]
    t = re.sub(r'\s+', ' ', t)
    return t[:90]

def prereg_info(folder):
    if not folder: return ('不明', '')
    p = AG / folder
    if not p.exists(): return ('不明（資料夾不存在）', '')
    for nm in ('PREREG.sha256', 'SPEC.sha256', 'FROZEN.sha256'):
        f = p / nm
        if f.exists():
            tok = read_text(f).split()
            return ('是' if nm != 'FROZEN.sha256' else '是（只見 FROZEN）', tok[0] if tok else '')
    for nm in ('PREREG.json', 'PREREG.txt', 'prereg.py', 'SPEC.json'):
        if (p / nm).exists():
            return ('是（無 sha 檔）', hashlib.sha256((p / nm).read_bytes()).hexdigest() + '（GOV-02 現算）')
    return ('否／不明', '')

def mon_info():
    d = {}
    with open(AG / 'data_monitor/monitor_log.csv', encoding='utf8') as f:
        for r in csv.DictReader(f):
            m = re.match(r'(MON-[0-9A-Za-z]+)', r['備註'])
            d.setdefault(r['題目'], []).append((m.group(1) if m else 'MON') + '：' + r['判定'])
    return d

def scan_series():
    out = {}
    import pyarrow.parquet as pq
    import numpy as np
    pat = re.compile(r'(nav|ret|excess|daily|series|family|equity|sleeve)', re.I)
    skip = re.compile(r'(taifex|txo|trade|ledger|pick|lots|event|holding|position|signal|panel|cache|price|ohlc|count|base_daily|compare|recompute|yahoo|tw5m|official_daily|stocker)', re.I)
    for d in sorted(os.listdir(AG)):
        p = AG / d
        if not p.is_dir() or d in EXCL_DIRS: continue
        files = []
        for dp, dn, fn in os.walk(p):
            rel = '/' + os.path.relpath(dp, p)
            if any(x in rel for x in EXCL_SUB) or (d == 'mix05' and 'forward' in rel): continue
            for f in fn:
                if not re.search(r'\.(csv|csv\.gz|parquet|npz)$', f) or not pat.search(f) or skip.search(f): continue
                fp = os.path.join(dp, f)
                try:
                    if f.endswith('.parquet'):
                        md = pq.ParquetFile(fp).metadata; ncol, nrow = md.num_columns, md.num_rows
                    elif f.endswith('.npz'):
                        z = np.load(fp, allow_pickle=False)
                        ncol = sum(int(np.prod(z[k].shape[1:])) if z[k].ndim > 1 else 1 for k in z.files); nrow = max(z[k].shape[0] for k in z.files)
                    else:
                        op = gzip.open if f.endswith('.gz') else open
                        with op(fp, 'rt', encoding='utf8', errors='replace') as fh:
                            ncol = fh.readline().count(',') + 1; nrow = sum(1 for _ in fh)
                except Exception:
                    ncol, nrow = -1, -1
                files.append(dict(f=os.path.relpath(fp, AG), ncol=ncol, nrow=nrow))
        if files: out[d] = files
    return out

def coverage(folder, n, scan, label):
    """回傳（保存序列數估計, 覆蓋等級, 序列檔）。保守：取單一檔欄數−1（日期欄），且上限為計入數。"""
    if label.startswith('FAM-'):
        return (n, '完整（o5 族群視窗報酬）', 'o_main_spa_breaks/data/family_excess.parquet')
    if not folder: return (0, '無', '')
    top = folder.split('/')[0]
    fl = [x for x in scan.get(top, []) if x['ncol'] > 1]
    if folder.startswith('data_monitor/'):
        fl = [x for x in fl if x['f'].startswith(folder)]
    if not fl: return (0, '無' if n else '—', '')
    best = max(fl, key=lambda x: x['ncol'])
    k = best['ncol'] - 1
    if n == 0: return (0, '—（不計入）', best['f'])
    s = min(k, n)
    lvl = '完整（估）' if s >= n else ('部分' if s > 0 else '無')
    if label == 'S81': lvl, s = '部分（只訓練段月超額）', min(s, n)
    if label in ('S77',): lvl = '部分（訓練／驗證摘要）'
    return (s, lvl, best['f'])

CONCL_FIX = {
    'S42': '實盤可預期報酬描述（中性約 42%），不測新規則', 'S70': '不通過（獲利能力確認未改善）', 'S81': '不通過（192 格 0 格全過）',
    'S129': '未跑策略（改做美股資料收集）', 'S130': '未跑策略（只做期交所資料收集）', 'S133': '未通過（兩凍結候選驗證期輸原版 SURGE，DSR 0.22～0.23）',
    'S136': '未通過（不建議把事件部位放進 SURGE 組合）', 'MON-48事後': 'MON-48 事後描述 12 變體，非研究格、保守計入',
    'LONG-S32': '中止，無結果', 'LONG-S56': '中止，只有 PREREG', 'LONG-S50': '判定維持 E0（+0 格）',
}

# ------------------------------------------------------------------ 主程式
class FrozenRegistryError(RuntimeError):
    pass


def refuse_if_frozen(here=HERE):
    """GOV-03（MON-58 G9、D-013、D-019）：只增不改改為事前防止。下列任一成立即拒絕執行（不寫任何檔）：
    (1) FREEZE.sha256 存在（D-013 凍結後不得重建）；(2) trial_registry.csv 已有任何 CORR- 更正列；
    (3) trial_registry.csv 前 275 行雜湊不等於凍結 PREFIX；(4) registry_chain.txt 存在（已啟用逐列鏈）。
    沒有覆寫旗標：要重建只能由總監另開裁決、改本函式並重新凍結。"""
    reasons = []
    if (here / 'FREEZE.sha256').exists():
        reasons.append('FREEZE.sha256 存在（D-013 凍結）')
    reg = here / 'trial_registry.csv'
    if reg.exists():
        b = reg.read_bytes()
        if b'\r\nCORR-' in b or b',CORR-' in b:
            reasons.append('trial_registry.csv 已含更正列')
        pre = hashlib.sha256(b''.join(x + b'\r\n' for x in b.split(b'\r\n')[:275])).hexdigest()
        if pre != 'c4a175121ff8f5719da93afcb80d8e944707a8a3c7821aff600f2ba9c6ea271e':
            reasons.append('前 275 行雜湊不等於凍結 PREFIX')
    if (here / 'registry_chain.txt').exists():
        reasons.append('registry_chain.txt 存在（逐列鏈已啟用）')
    if reasons:
        raise FrozenRegistryError('build_registry.py 已凍結，拒絕執行：' + '；'.join(reasons))


def main():
    refuse_if_frozen()
    scan = json.load(open(sys.argv[1])) if len(sys.argv) > 1 else scan_series()
    for k in list(scan):
        if k in EXCL_DIRS: scan.pop(k)
    rows = build_rows()
    led = list(csv.DictReader(open(AG / 'data_monitor/trial_ledger.csv', encoding='utf8')))
    seen = {r['label'] for r in rows}
    for r in led:
        if r['題目'] in seen: continue
        lbl = r['題目']
        add(lbl, LEDGER_FAM[lbl], int(r['本題格數']), None, ledger_folder(lbl), int(r['累計試驗數']), 'trial_ledger：' + r['備註'])
    for lbl, fam, nt, fd in [('LONG-S32', 'F01_SURGE_SELECT', '驗收 A2 失敗中止、無結果（HALTED）；乾跑有 200 條家族淨值但未入帳', 'long_s32'),
                             ('LONG-S56', 'F03_SURGE_SIZING', '只有 PREREG（HALTED）', 'long_s56'),
                             ('NEW-02', 'F15_STANDALONE_OTHER', '可行性檢查，未跑報酬', 'new02'), ('NEW-08', 'F09_EVENT', 'HALTED', 'new08'),
                             ('MIX-06', 'F15_STANDALONE_OTHER', 'C2 CB-MOM 可行性關卡 FAIL，不算報酬、不計試驗（N 維持 4,766）', 'mix06'),
                             ('MIX-06-SEL', 'F12_COMBO', '盤點選題，試驗 +0', 'mix06_sel'), ('MIX-07-SEL', 'F12_COMBO', '以新標準盤點既有結果，不計試驗', 'mix07')]:
        add(lbl, fam, 0, None, fd, None, nt)
    mon = mon_info()
    out, cum = [], 0
    for r in rows:
        lbl = r['label']
        folder = r['folder'] if r['folder'] is not None else s_folder(lbl)
        fl = find_line(lbl if not lbl.startswith('FAM-') else '@@none')
        date = r['date'] or (fl[0] if fl else '')
        if not date:
            date = first_date(folder) or '不明'
        pre, sha = (r['prereg'], '') if r['prereg'] else prereg_info(folder)
        if lbl in ('NEW-06-POST', 'MON-48事後'): pre, sha = '否（事後）', ''
        cum += r['n']
        s, lvl, sf = coverage(folder, r['n'], scan, lbl)
        concl = r['concl'] if r['concl'] is not None else concl_from(fl[1] if fl else '', lbl)
        if lbl in [x['題目'] for x in led]:
            lst = re.findall(r'(不通過[^；]*|結論待[^；]*|判定待[^；]*|非研究格[^；]*|描述[^；]*)', [x for x in led if x['題目'] == lbl][0]['備註'])
            if lst: concl = lst[-1]
        concl = CONCL_FIX.get(lbl, concl)
        mons = mon.get(lbl, [])
        out.append({
            '序': len(out) + 1, '題目代號': lbl, '日期': date, '家族': r['fam'], '家族名稱': FAM_NAME[r['fam']],
            '事前登記': pre, 'PREREG_sha256': sha, '計入試驗數': r['n'], '實跑格數': '' if r['real'] is None else r['real'],
            '累計N': cum, '帳上累計記錄值': '' if r['book'] is None else r['book'],
            '來源檔': (f'agents/{folder}/' if folder else '') + ('；BACKLOG.md' if fl else ''),
            '結論': concl, 'MON稽核': '；'.join(mons) if mons else '否',
            '保存序列數估': s, '序列覆蓋': lvl, '序列檔': sf, '對帳備註': r['note'],
        })
    with open(HERE / 'trial_registry.csv', 'w', encoding='utf8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
    # ---------------- 對帳
    BOOK = 4766
    recon = [
        ('A', 'S28～S35 並行起算碰撞與約數', 'S29（+6）、S30（+4，與 S28 同起點）、S33（+5）未進帳上鏈；S35 只有「約 2,880」無格數；帳上 2,861→2,884（+23）對逐題 32', 9),
        ('B', 'S41 帳上漏計', 'S41 PREREG 自述 +2，S52 錨點加總未列', 2),
        ('C', 'S109／S110 並行起算碰撞', '兩題都由 4,049 起算；帳上 4,053 應為 4,056', 3),
        ('D', 'S103～S128 以約數 4,100 代替逐題加總', '帳上 4,053→4,100（+47，無明細）；逐題自述／PREREG 格數合計 148', 101),
        ('E', 'S133、S136 未入 trial_ledger', 'ledger 以 4,133（＝4,100＋S134）起算，未含 S133 的 32 與 S136 的 14', 46),
        ('F', 'S138 列多計 5', 'ledger S138 由 4,180 跳到 4,189（記 4 格卻加 9），多出 5 不對應任何格', -5),
    ]
    tot = sum(x[3] for x in recon)
    with open(HERE / 'reconciliation.csv', 'w', encoding='utf8', newline='') as f:
        w = csv.writer(f); w.writerow(['項', '原因', '說明', '逐列加總減帳上（格）'])
        for x in recon: w.writerow(x)
        w.writerow(['合計', '', f'逐列加總 {cum}－帳上 {BOOK}', cum - BOOK])
        w.writerow(['檢查', '', '各項合計是否等於差額', 'OK' if tot == cum - BOOK else f'不等（各項 {tot}）'])
    # ---------------- 家族表
    fam = {}
    for r in out:
        d = fam.setdefault(r['家族'], dict(topics=0, n=0, real=0, real_unknown=0, saved=0, zero_topics=0))
        d['topics'] += 1; d['n'] += r['計入試驗數']
        if r['計入試驗數'] == 0: d['zero_topics'] += 1
        rv = r['實跑格數']
        if rv == '':
            if r['計入試驗數'] > 0: d['real'] += r['計入試驗數']
            else: d['real_unknown'] += 1
        else:
            d['real'] += max(int(rv), r['計入試驗數'])
        d['saved'] += r['保存序列數估']
    with open(HERE / 'strategy_families.csv', 'w', encoding='utf8', newline='') as f:
        w = csv.writer(f)
        w.writerow(['家族', '名稱', '共同機制', '共用資料', '參數軸', '題目數', '版本數（計入試驗數）', '實際測試版本數（含未計格，下界）',
                    '實跑格數不明題數', '保存序列數估', '序列覆蓋率估', '占逐列加總比例', '相依性（資料重疊）'])
        for code, nm, mech, data, axes in FAMILIES:
            d = fam.get(code, dict(topics=0, n=0, real=0, real_unknown=0, saved=0))
            w.writerow([code, nm, mech, data, axes, d['topics'], d['n'], d['real'], d['real_unknown'], d['saved'],
                        f"{d['saved'] / d['n']:.3f}" if d['n'] else '', f"{d['n'] / cum:.4f}", DEP[code]])
    print(json.dumps(dict(rows=len(out), cum=cum, book=BOOK, diff=cum - BOOK, recon_sum=tot,
                          saved=sum(r['保存序列數估'] for r in out),
                          fam={k: v['n'] for k, v in sorted(fam.items(), key=lambda x: -x[1]['n'])}), ensure_ascii=False))

if __name__ == '__main__':
    try:
        main()
    except FrozenRegistryError as e:
        print(str(e), file=sys.stderr)
        sys.exit(2)
