#!/usr/bin/env python3
"""GOV-08 試驗帳本入帳【草稿】：D-144～D-174 待處理項目（預定序 362～382）。D-013 只增不改；MT_SPEC v1.3 2.7、6.0、6.1。
（MON-GOV08 必改 M1～M4 已套用：補 REP-S156〔D-173〕、MON-REPORT-20Y〔D-174〕兩列；附加前明寫帳本 sha256 與 N／N_upper 檢查；附加後重讀帳本核對。）

★ 本檔是草稿。預設只做 dry-run：印出將新增的列與新 N／N_upper，不寫任何檔。
★ 未經總監裁決（DECISIONS 新列）前，不得執行 append；append 另需 --execute，且帳本 sha256 須仍為 8548a338…bac18（帳尾序 361 GOV06-CLOSE、N 6,478／N_upper 12,009）。

用法（python3 -I -B，於 governance/ 內）：
  GOV08_append_DRAFT.py [plan]        dry-run（預設）：核對來源檔 sha256、讀帳尾（不查 git 歷史）、印將新增的 21 列與新 N／N_upper
  GOV08_append_DRAFT.py csv           只寫 GOV08_rows_DRAFT.csv（帳本欄位格式，序／累計N 為預估值；不碰帳本）
  GOV08_append_DRAFT.py alt           印替代算法（下限／C4-A 草稿口徑／F17 計入與否）對照
  GOV08_append_DRAFT.py append --execute   【總監裁決後才可用】經 gov03_registry.append_rows 追加；之後須另跑 gov03_freeze.py

計數規則（沿用 GOV-03～GOV-06 與 D-027、D-144）：
  N（正式）：PREREG 事前列出、報告了績效、可被挑選的格；總監取嚴改判者（D-144 ④ 5 個時點變形）。
  只入 N_upper：同一凍結格或同一規則只換資料時點／資料處理／資料期間（版本）、描述用分組價差／事件窗（每類一項）、
                帳戶狀態變形（開張日不同而淨值不同的報告序列）、引擎制度假設變形（零股現行制度回推）。
  不計：只換成本、資金級距（容量）、子期間、對照組、純統計（bootstrap、蒙地卡羅、可達性模擬）、逐位相同的重跑、獨立複製、只建名單或 0 筆資料。
  已在 N_upper 者改入正式 N：N +k、N_upper 不變、實跑格數 0（D-027 序 337 CORR-D027-BT_REVENUE_DAY15 前例）。
  有疑義一律取多（S156 取上界 44；S152 五組描述全計；S154 延伸兩版本與零股回推各計 1；REP-S154 嚴格開張版計 1）。
"""
import csv, hashlib, io, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import gov03_registry as GR  # noqa: E402

D = '2026-12-18'
N0, NU0 = 6478, 12009
TAIL = ('361', 'GOV06-CLOSE')
REG_SHA0 = '8548a3384a2a7b7c967ec55ad4826be4d3b15d2eece516898abb4faeeb7bac18'   # 帳本正本（362 行，帳尾序 361 GOV06-CLOSE）；MON-GOV08 M3
CLOSE = 'GOV08-CLOSE'
FAM = {
    'F01_SURGE_SELECT': 'SURGE 主策略選股定義', 'F09_EVENT': '個股公司事件策略', 'F13_MULTIFACTOR': '多因子選股混合',
    'F16_SWING': '中波段策略', 'F17_SURGE_DATA_ENGINE': 'SURGE 資料／引擎版本', '—': '紀錄列（跨家族）',
}
REC = '紀錄列'

# 每列：code, fam, pre, pin（定版檔）, sha, n, u, run（實跑格數；None＝n+u）, src[(path, sha256)], dec, dec_n, res, why_n, why_u, note, ser, mon, diff, kind
S = [
    dict(code='CORR-D144-TIMING-F13', fam='F13_MULTIFACTOR', pre='不適用（更正列）', pin='', sha='', n=3, u=0, run=0,
         src=[('governance/GOV06_RECON.md', None)], dec='D-144 ④', dec_n='+5（本列 3）', kind='更正列',
         res='依 D-144 ④，S143 凍結格 DL 時點版、S149 凍結格 KEEP 版、S150 凍結格 DL 時點版共 3 格，由「資料時點／處理變形、只入 N_upper」改判比照 S140（D-128 ②）取嚴計入正式 N；'
             '這 3 格已在序 350、358、359 計入 N_upper 與實跑格數，本列實跑格數 0、N_upper 不變；舊列一律不改',
         why_n='S143 DL 1、S149 KEEP 1、S150 DL 1（D-144 ④）', why_u='無（已在序 350／358／359 計入）', note='比照序 337 CORR-D027-BT_REVENUE_DAY15',
         ser=(0, '—', ''), mon='否', diff='無；C4-A 草稿 V_VALUES 第 69 行以「+5 更正後 6,487／12,018」計（N_upper 也加 5），與 D-027 前例不同，見 GOV08_RECON 疑義 Q3'),
    dict(code='CORR-D144-TIMING-F16', fam='F16_SWING', pre='不適用（更正列）', pin='', sha='', n=2, u=0, run=0,
         src=[('governance/GOV06_RECON.md', None)], dec='D-144 ④', dec_n='+5（本列 2）', kind='更正列',
         res='依 D-144 ④，S146 凍結格延遲 0 日版、S148 凍結格延遲 0 日版共 2 格改判計入正式 N（比照 S140）；'
             '這 2 格已在序 355、357 計入 N_upper 與實跑格數，本列實跑格數 0、N_upper 不變；舊列一律不改',
         why_n='S146 延遲 0 日 1、S148 延遲 0 日 1（D-144 ④）', why_u='無（已在序 355／357 計入）', note='比照序 337；兩列合計 N +5＝D-144 ④',
         ser=(0, '—', ''), mon='否', diff='無'),
    dict(code='S152', fam='F09_EVENT', pre='是（PREREG 定版先於任何報酬，PREREG.sha256；整題依事前最低樣本數判資料不足）',
         pin='agents/s152_governance_events/PREREG.txt', sha='0893425f9a5fd3b49fa59ce66c4ade881189973c6c9d0922be741860490310b5', n=0, u=5, run=None,
         src=[('agents/s152_governance_events/FINDINGS.md', '2628bff76a2221aabfee19864b9dc8ddb9c7c1c555b16bbdcf0dae4131cc789e'),
              ('agents/s152_governance_events/FROZEN.txt', 'dec7a34861035b04e1467c8f48bfc51e24b5e690816244b240dda6de65511f56'),
              ('agents/s152_governance_events/mech_train.json', '6479e6f562451d754c14c4016f25190fb0b3075a399725fafd2dcb2b19dcb183')],
         dec='D-145', dec_n='N +0；描述 5 組交治理組依 D-144 取嚴', kind='補登列',
         res='資料不足，依事前規則停，結案：登記 9 格（避開 5、買進 4）沒有一格達最低樣本數（SKIP_CHX60 訓練擋 1／279 檔次，門檻 30；解除事件正式池 5、寬鬆池 15 筆，門檻 100）；未跑訓練選格、未開驗證期',
         why_n='無（算過報酬的候選格 0；PREREG 第九節、D-145 ③）',
         why_u='訓練窗描述性事件研究 5 組（CHX、ROUTINE、解除 ALL、解除 L 池、解除 U 池；持有期與口徑為同組的窗，每組計 1；L、U 因 n<30 只報筆數，取嚴仍計）',
         note='登記未跑 9 格（SKIP_CHX60、SKIP_CHX20、SKIP_CHX120、EXIT_CHX、SKIP_CHALL60、FD_U_H20、FD_U_H60、FD_L_H20、FD_L_H60）依 MT 2.7(e) 不計、備查（比照序 359 S150 POS 6 格）；'
              'CHX 公告前 20 日描述屬 CHX 同組不另計；E0 驗收不計',
         ser=(0, '無（只有 mech_train.json 摘要）', ''), mon='否',
         diff='D-145 未定是否入 N_upper，本列取嚴 +5；家族記 F09（全額交割／變更交易方法屬交易所措施，若改歸 F10 不影響 N_B，因 N +0）'),
    dict(code='S153', fam='F17_SURGE_DATA_ENGINE', pre='是（SPEC.txt 先寫後算，SPEC.sha256；描述性，無 PREREG 判定）',
         pin='agents/s153_oddlot_cost/SPEC.txt', sha='94d2d67b6c83319bec634f1fae47ab1ca4266d022589f5163bd40aab6218941a', n=0, u=0, run=None,
         src=[('agents/s153_oddlot_cost/FINDINGS.md', '08b255b63c2f422a48e7678993c171d34792a1f646235ee53c2a253e3e9c259d')],
         dec='D-148', dec_n='+0', kind='補登列',
         res='待觀察：盤中零股成本估計；本機只有盤後零股代理（買方平均 +0.29%）；100 萬帳戶 2019 起中情境少 0.66、高情境少 2.00、壓力少 5.00 個百分點；未獨立重現',
         why_n='無', why_u='無',
         note='同一 SURGE 名單、出場與配置，只換零股額外成本情境（Z0、LOW、MID、HIGH、STRESS、SYM03、SYM06）與資金級距（30／100／300 萬），疊 cap2 HIGH 衝擊為成本相加；依「只換成本、容量不計」N、N_upper 皆 +0（同序 356 O-CAP-2）',
         ser=(0, '—（navs.csv.gz 為成本情境淨值，不計入）', 's153_oddlot_cost/navs.csv.gz'), mon='否', diff='無'),
    dict(code='S154', fam='F17_SURGE_DATA_ENGINE', pre='是（SPEC.txt 第〇～八節先寫；第九節延伸於 A～D 算完後追加，原雜湊 SPEC_v1.sha256 b0b72d81…）',
         pin='agents/s154_long_horizon/SPEC.txt', sha='99e1c84c9d759d53d8aec72a1a286e3b97b880f94a77d33cd5a30d405095d989', n=0, u=3, run=None,
         src=[('agents/s154_long_horizon/FINDINGS.md', '4315ffc34a916a589c025b5aa1bdfb6fb376f3b8613a2aa0ae5dc6e71d61af34'),
              ('agents/s154_long_horizon/nav_ext_2006_2026.csv.gz', 'c2cb86480475603165eb99d731bc5c621dec08d079eaffbb5294b99ebef7d342')],
         dec='D-150、D-151', dec_n='選股 N +0；新報告口徑交治理組登記', kind='補登列',
         res='描述性：長期口徑重算（S75 v3 三段、蒙地卡羅、容量、零股）與整體 20 年延伸（2006-10-20～2026-10-22 SURGE 24.00%／−50.47%）；SURGE 規則不動',
         why_n='無（同名單、同規則，無新選股變體；D-151）',
         why_u='同規則換資料期間（延伸至 2006-01）的重算序列 2（V_BRIDGE、V_MASK 兩版本，nav_ext_2006_2026.csv.gz 兩欄）＋零股「現行制度回推」引擎制度假設變形 1（早年也可買零股、持股檔數不同，零成本基準 25.01%）',
         note='三段拆解、2008 起重現 S75 v3 為既有序列不計；蒙地卡羅（含事後 2008～2018 樣本）、抽掉 10% 交易為純統計不計；容量 16 格與零股成本情境為只換成本／容量不計；20 條路徑、B-VOL、0050 為對照不計',
         ser=(2, '部分（延伸兩版本逐日淨值）', 's154_long_horizon/nav_ext_2006_2026.csv.gz'), mon='否（REP-S154、REP-S154B 獨立重現，見各列）',
         diff='S154 FINDINGS 與 D-151 只寫「選股 N +0、另行登記口徑」，未給 N_upper；本列取嚴 +3'),
    dict(code='REP-S154', fam='F17_SURGE_DATA_ENGINE', pre='不適用（獨立重現；自寫引擎、不讀 S154 程式）', pin='', sha='', n=0, u=1, run=None,
         src=[('agents/rep_s154/REPLICATION.txt', 'cfcc0161c625d58f0cddb423c767a35d8561adeb91aee67c106e5c8b78c225c8'),
              ('agents/rep_s154/audit_3_coverage_exdiv.log', '61d816c3edba8a31d1b6521a8b646d34cec4f29733b487ccb5fb67558b981ceb')],
         dec='D-152', dec_n='未提（REP）', kind='紀錄列',
         res='獨立重現整體 20 年：確認（2008-01-02 起與 S75 v3 逐日相同，627 筆逐筆相同；20 年各項零差距）；延伸段可信度有保留',
         why_n='無', why_u='帳戶狀態變形 1：同規則同名單、帳戶 2006-10-20 才開張的嚴格版（23.82%／−51.69%／16／21；D-152 ③ 定為對外主口徑，淨值與 S154 延伸版不同）',
         note='2006-01 開張版為 S154 延伸序列的重現（逐位相同），不計；稽核用 audit_1～4 為資料核對不計',
         ser=(1, '部分（2006-01 開張版淨值；嚴格版淨值後由 REP-S154C 存檔）', 'rep_s154/nav_rep_2006_2026.csv.gz'),
         mon='是（數據稽核部獨立重現，agents/rep_s154/REPLICATION.txt）',
         diff='DECISIONS 未提嚴格版是否入 N_upper；屬帳戶開張日變形（近似子期間，按慣例可不計），因 D-152 ③ 將其升為主口徑，取嚴 +1'),
    dict(code='RPT-20Y-REG', fam='F17_SURGE_DATA_ENGINE', pre='不適用（報告口徑登記）', pin='', sha='', n=0, u=0, run=None,
         src=[('governance/DECISIONS.md', None)], dec='D-150、D-151 ①、D-152 ③、D-155 ⑤、D-163、D-166', dec_n='登記（未記數）', kind='紀錄列',
         res='登記列：對產品擁有者的長期報告口徑。主口徑＝整體 20 年嚴格版（帳戶 2006-10-20 開張，SURGE 年化 23.82%、最大回撤 −51.69%、16／21；回測只有 REP-S154 一套程式跑過，MON 由淨值檔重算相同）；'
             '並列 S75 v3 2008-01-02～2026-10-22（23.50%／−49.91%）與三段拆解；2019 年起 48.86% 降為附註；完全照現行凍結規則（V_MASK）全期 21.53%、2013～2018 6.93%',
         why_n='無', why_u='無（序列已在序 366 S154、序 367 REP-S154 計入）',
         note='本列只登記口徑，不新增序列；延伸段可信度「有保留」（D-152 ④）；不得稱已通過多重檢定',
         ser=(0, '—', 'rep_s154c/nav_strict_2006_10_20.csv.gz'), mon='是（MON-SITE-20Y、C1）', diff='無'),
    dict(code='REP-S154B', fam='F17_SURGE_DATA_ENGINE', pre='不適用（獨立重現）', pin='', sha='', n=0, u=0, run=None,
         src=[('agents/rep_s154b/REPLICATION.txt', '936f7a5e2cf57c84e4d9b69324281c371ae106b0aa68dccf627a514283308f6b')],
         dec='D-157', dec_n='未提（REP）', kind='紀錄列',
         res='獨立重現 S154 A～D：數字確認（三段、V_MASK 21.53%／6.93%、容量 16 格、零股成本差 0.00；蒙地卡羅分位差 ≤0.5）；說法部分確認並更正',
         why_n='無', why_u='無',
         note='V_MASK 數字出自 S75 v3 既有淨值欄；容量、零股為只換成本；蒙地卡羅與抽掉 10% 交易為純統計；全部是 S154 既有項目的重算，無新選股格',
         ser=(0, '—', ''), mon='是（數據稽核部獨立重現）', diff='無'),
    dict(code='REP-S154C', fam='F17_SURGE_DATA_ENGINE', pre='不適用（補件存檔）', pin='', sha='', n=0, u=0, run=None,
         src=[('agents/rep_s154c/FINDINGS.md', '49f2a412b02751ef734de068bae9e2277ebc94bb93d911b67f9e6d7c65fb62bd'),
              ('agents/rep_s154c/nav_strict_2006_10_20.csv.gz', 'f072decfbf823e1b2ad8c679ffd2be774611dde84be07e8900938f52388829df')],
         dec='D-165、D-166', dec_n='+0', kind='紀錄列',
         res='補件：20 年嚴格版逐日淨值、逐年、交易明細存檔；四個主數字與 REP-S154 原 log 整行字串相同',
         why_n='無', why_u='無（嚴格版序列已在序 367 REP-S154 計入；本次為逐位相同的重跑存檔）',
         note='import 原 replib.py 未改；2006 年交易日數 MON 更正為 51（D-166 ②）',
         ser=(1, '完整（嚴格版逐日淨值）', 'rep_s154c/nav_strict_2006_10_20.csv.gz'), mon='是（MON-SITE-20Y C1 由淨值重算，364 格 0 不符）', diff='無'),
    dict(code='S155', fam='F17_SURGE_DATA_ENGINE', pre='是（SPEC.txt 寫於任何請求之前，SPEC.sha256）',
         pin='agents/s155_intraday_oddlot/SPEC.txt', sha='66dbe16b0af701379cd37ca6830818e09c145ce776ecf3838887dcc9615464c8', n=0, u=0, run=None,
         src=[('agents/s155_intraday_oddlot/FINDINGS.md', '9c62a57e4f1d74ef3f7872b690b2ab8a55a9302401be0cfa93b06f1a489e5af3')],
         dec='D-156', dec_n='未提（0 筆資料）', kind='補登列',
         res='資料不足：證交所資料端點第 1 次請求即回 HTTP 307，依守則停止；取得 0 天、0 筆；未產生任何報酬',
         why_n='無', why_u='無', note='events.csv 只列需要的日期，未算報酬', ser=(0, '—', ''), mon='否', diff='無'),
    dict(code='S156', fam='F01_SURGE_SELECT', pre='是（SPEC.txt 先寫死，SPEC.sha256；描述性，無 PREREG 判定）',
         pin='agents/s156_revenue_momentum_eras/SPEC.txt', sha='048aaf377dd74980e94feabcbf77e50237ac179c8426a8f583d7eff68cc8b8d1', n=0, u=44, run=None,
         src=[('agents/s156_revenue_momentum_eras/FINDINGS.md', '085ade474bd0a5b098e682ff73c00abc316515eddbef6ae7ac2a65b6a0911b31')],
         dec='D-155 ②、D-158', dec_n='選股 N +0；N_upper 22（上界 44）', kind='補登列',
         res='描述性：營收動能年代解剖；2019 年前後落差原因無法確定（選擇偏誤、因子預測力變化、資料覆蓋皆無法分辨；市場結構僅相容）；不得據此改規則；未獨立重現（REP-S156 進行中）',
         why_n='無（無新策略格、無成交引擎新變體）',
         why_u='取上界 44＝規格內 22（F1～F4×口徑 A／B 8、F5～F7 3、LQ5／L1／L2／L3／L2b／L5 6、T1～T3 3、上櫃 F1／F2 2）＋規格外口徑 B L2 1＋MASK 版重算 21（除 2013-02～2016-01 外與 B2 版逐格相同，非逐位相同，取嚴計）',
         note='S158 的 M1～M3 是 F1、F2 的函數不另計；扣最賺 5 筆、市場結構指標為描述不另計',
         ser=(0, '無（monthly_B2／MASK.csv 為月度描述序列）', 's156_revenue_momentum_eras/monthly_B2.csv'), mon='否（REP-S156 進行中，DECISIONS 未收件）',
         diff='D-158 記 22（上界 44）；任務單記 22；本列依「有疑義從多計」取 44'),
    dict(code='S158', fam='F01_SURGE_SELECT', pre='是（定義與警戒線產生規則寫死於 S156 SPEC 第六節；S158_MONITOR_SPEC.txt）',
         pin='agents/s156_revenue_momentum_eras/S158_MONITOR_SPEC.txt', sha='ef4d4b17d913c949cb345436662e3d7a94e68f976cd92c7e7b9d3ae9daf01450', n=0, u=0, run=None,
         src=[('agents/s156_revenue_momentum_eras/S158_MONITOR_SPEC.txt', 'ef4d4b17d913c949cb345436662e3d7a94e68f976cd92c7e7b9d3ae9daf01450')],
         dec='D-155 ②、D-158 ⑤', dec_n='+0', kind='紀錄列',
         res='監控登記：失效監測指標 M1（36 月五分位差 t，紅 0／黃 2.14）、M2（IC 平均，紅 0／黃 0.0366）、M3（正值月比例，紅 0.5／黃 0.75）；只記錄、不觸發、不讀 SURGE 前推淨值；登記時 M2＝0.0354 已在黃線下',
         why_n='無', why_u='無（M1～M3 為 S156 F1、F2 的函數，已在序 372 計入）',
         note='每月由稽核部更新；若日後改為會觸發減碼或改規則，須另寫登記列', ser=(0, '—', ''), mon='否', diff='無'),
    dict(code='REP-S147', fam='F01_SURGE_SELECT', pre='不適用（獨立重現；不讀 S147 程式）', pin='', sha='', n=0, u=0, run=None,
         src=[('agents/rep_s147/REPLICATION.txt', 'e7707c4c46163136b4f395989c32e21185e6f4c61b032f8d39e5d4648ec23f75')],
         dec='D-143', dec_n='未提（REPLICATION：N +0）', kind='紀錄列',
         res='獨立重現 S147：確認（WFE 與樣本外年化／回撤差 0.00、逐窗選格相同；蒙地卡羅最大差 0.9）；對外說法收緊（原始 WFE 下架、改引超額版）',
         why_n='無', why_u='無',
         note='滾動推進三種串接序列與序 354 S147 相同（已計 3）；0050 同切法 WFE 為對照；線性攤提抽交易為純統計；trades.json 只核筆數',
         ser=(0, '—', ''), mon='是（數據稽核部獨立重現）', diff='無'),
    dict(code='GOV07-SERIES', fam='F01_SURGE_SELECT', pre='不適用（確認題可達性模擬，送審文件）', pin='', sha='', n=0, u=0, run=None,
         src=[('governance/GOV07_CONFIRMATORY_PROPOSAL.md', 'dcea7f6613e679a3fcdb47ac9225badc06b0fd41681ad56d0bfbda2150503d34'),
              ('governance/GOV07a_CONFIRMATORY_PROPOSAL.md', '0c60931c66ba448ab9fe17d4abaecdd805b8ca74dfb99ef7bb4446a43b921a9b'),
              ('governance/GOV07b_CONFIRMATORY_PROPOSAL_sent_20261218.md', '89a3566eb33240fa570d8e15c2e8f90d4d96cb609513edacf12b36ca5969bad9')],
         dec='D-159、D-167、D-169', dec_n='+0', kind='紀錄列',
         res='治理組確認題可達性表（GOV07→07a→07b；07b 技術版以送產品擁有者版留底檔記雜湊，其後 F17 裁定同步改稿另存原檔名）：對既有 SURGE 淨值（V_BRIDGE、V_MASK、E0 W10_70）做循環區塊拔靴；未跑回測；待產品擁有者裁決 8 項',
         why_n='無', why_u='無', note='純統計（拔靴、PSR、DSR 門檻）不計；未新增或挑選任何規則', ser=(0, '—', ''), mon='是（MON-GOV07、MON-GOV07a）', diff='無'),
    dict(code='MON-GOV07', fam='F01_SURGE_SELECT', pre='不適用（稽核審查）', pin='', sha='', n=0, u=0, run=None,
         src=[('governance/MON_REVIEW_GOV07.txt', '5355c6c7fcdedbf14c644cdee2d3bdd9094ddfaba5ec9b74d9f530d4dfd99f5a')],
         dec='D-160', dec_n='+0', kind='紀錄列',
         res='MON 審 GOV07：附條件同意、現稿不可送（阻擋 4）；可達性表獨立重算確認；併入 S1～S5 與 S69 並行之模擬',
         why_n='無', why_u='無', note='mon_recalc（含 V_MASK 版）、mon_s69_interplay 皆為既有序列的拔靴模擬，純統計不計', ser=(0, '—', ''), mon='是（本列即稽核）', diff='無'),
    dict(code='MON-GOV07a', fam='F01_SURGE_SELECT', pre='不適用（稽核差異審查）', pin='', sha='', n=0, u=0, run=None,
         src=[('governance/MON_REVIEW_GOV07a.txt', '2a1be4d810ee9e2dac9a804db7ec95952b664b3f5f96858a8aed3510bd5a2196')],
         dec='D-168', dec_n='+0', kind='紀錄列',
         res='MON 審 GOV07a：改完白話頁 12 句即可送；正式日曆口徑 2,028 格最大差 1.71 個百分點',
         why_n='無', why_u='無', note='mon7a_sim 為拔靴模擬，純統計不計；年底／1 月底評估日為判定時點選項，非策略變體', ser=(0, '—', ''), mon='是（本列即稽核）', diff='無'),
    dict(code='REP-MON-GOV07', fam='F01_SURGE_SELECT', pre='不適用（獨立複核）', pin='', sha='', n=0, u=0, run=None,
         src=[('agents/rep_mon_gov07/FINDINGS.md', 'ad6b1741b60e9d907b98f89016aa6d823ee2d9a96b0c164287282150f6ba2119')],
         dec='D-164', dec_n='+0', kind='紀錄列',
         res='獨立複核 MON-GOV07 新算數字：部分確認（688 格差 ≤2 個百分點）；「越久越難過」措辭更正',
         why_n='無', why_u='無', note='rep_sim／rep_s69 為拔靴模擬（不同種子），純統計不計；拿掉 S2 等為判定關卡敏感度，非策略變體', ser=(0, '—', ''), mon='是（稽核部複核）',
         diff='複核員程式在台北 19:00～19:06 限制時段內執行（D-164 ⑤），不影響計數'),
    dict(code='MON-SITE-20Y', fam='—', pre='不適用（網站稽核）', pin='', sha='', n=0, u=0, run=None,
         src=[('agents/mon_site20y/MON_AUDIT_SITE20Y.txt', '64853571cb5c956a9ca6d38e1a8b8fbfcdeddb785ea5241dc5502fbdaa860195'),
              ('agents/mon_site20y/c1/MON_C1.txt', 'c7b5097ca1ed2482c07c3ea4ec1752141a0b741972fe5d100e2685431079e94e')],
         dec='D-163、D-166', dec_n='+0', kind='紀錄列',
         res='網站 20 年口徑改版稽核：附條件通過，C1 補件解除（MON 由淨值檔重算嚴格版 364 格 0 不符）',
         why_n='無', why_u='無', note='recalc_strict.py 只讀既有淨值檔、不 import 引擎、不重跑回測', ser=(0, '—', ''), mon='是（本列即稽核）', diff='無'),
    # MON-GOV08 M1：D-173 REP-S156（照 MON 審查第六節逐字）
    dict(code='REP-S156', fam='F01_SURGE_SELECT', pre='不適用（獨立複核；不讀 S156 程式）', pin='', sha='', n=0, u=8, run=None,
         src=[('agents/rep_s156/FINDINGS.md', 'dbc57ff53555480fd56549c5a0156ad0e1d757d149a7399e98d2e094fadbb658'),
              ('agents/rep_s156/rep_results.json', '319ddb02ced7a1c840548df3bde6b97b9ca10823aa31dfc67b8dd4209d312a4d'),
              ('agents/rep_s156/r7_gap_bounds.json', 'fd35c86f5bf6d5a414b4166449b0b0353f7287fa183b4a0e1a6fe9b93962263c')],
         dec='D-173', dec_n='試驗數 +0（N_upper 未提）', kind='紀錄列',
         res='獨立複核 S156：部分確認；D-158 引用數字全部重現（差異在小數第 3 位內）；市場結構假說改判無法分辨；結論方向不變，不改規則',
         why_n='無（沒有新策略格）',
         why_u='訊號日後移 +2／+5 日的 F1_A、F2_A 4（資料時點變形，rep_results.json factor.B2_shift+2／+5，FINDINGS 6.2）＋資料缺口極端界（缺分數下市公司 Z 全設最低／最高）的 IC、F1 4（資料處理變形，r7_gap_bounds.json，FINDINGS 6.1）',
         note='r1～r5 為 S156 既有項目的獨立重算（含 MASK 版）不計；r6 欄位抽查為資料核對、L2x A／B、T1～T3、F5～F7 為既有項目重算，不計；S4 全股池與門檻 +20～+40%、不含 2006～2007 為市場描述指標與子期間，比照序 372 不計；ex_top10、ex_2020_2021 為扣交易／子期間不計',
         ser=(0, '—', ''), mon='否（REP 本身為獨立複核）',
         diff='D-173 只記試驗數 +0；N_upper 依「有疑義從多計」+8（每類一項的下限為 +2）'),
    # MON-GOV08 M2：D-174 MON-REPORT-20Y 紀錄列（照 MON 審查第六節逐字）
    dict(code='MON-REPORT-20Y', fam='—', pre='不適用（文件稽核）', pin='', sha='', n=0, u=0, run=None,
         src=[('agents/mon_report20y/MON_AUDIT_REPORT20Y.txt', 'a42fe8e592181fa9830c2656d21912e299680e10818d180af12406a4726596e5')],
         dec='D-172、D-174', dec_n='+0', kind='紀錄列',
         res='完整報告與說明文件 20 年口徑改版稽核：改完 4 處即可套用，已套用（8 檔與 MON 驗證副本逐位元組相同）',
         why_n='無', why_u='無', note='tools/ 只做文字差異、數字比對 longrun.json、截圖；不算報酬、不重跑回測',
         ser=(0, '—', ''), mon='是（本列即稽核）', diff='無'),
]
ORDER = ['CORR-D144-TIMING-F13', 'CORR-D144-TIMING-F16', 'S152', 'S153', 'S154', 'REP-S154', 'RPT-20Y-REG', 'REP-S154B', 'REP-S154C', 'S155',
         'S156', 'S158', 'REP-S147', 'GOV07-SERIES', 'MON-GOV07', 'MON-GOV07a', 'REP-MON-GOV07', 'MON-SITE-20Y', 'REP-S156', 'MON-REPORT-20Y']


def sha_of(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def table():
    assert [s['code'] for s in S] == ORDER
    out, n, nu = [], N0, NU0
    for k, s in enumerate(S):
        r = dict(s)
        r['seq'] = int(TAIL[0]) + 1 + k
        r['cnt'] = s['n'] + s['u'] if s['run'] is None else s['run']
        r['n_prev'], r['nu_prev'] = n, nu
        n += s['n']
        nu += s['u'] + (0 if s['kind'] == '更正列' else s['n'])   # 更正列：已在 N_upper，只改入 N（D-027 前例）
        r['n_cum'], r['nu'] = n, nu
        out.append(r)
    return out


def check(files=True):
    t = table()
    assert len(t) == len(ORDER) and len({r['code'] for r in t}) == len(t)
    assert sum(r['n'] for r in t if r['code'].startswith('CORR-D144-TIMING')) == 5      # D-144 ④
    assert sum(r['n'] for r in t) == 5 and sum(r['u'] for r in t) == 61
    if files:
        bad = []
        for r in t:
            if r['pin'] and sha_of(r['pin']) != r['sha']:
                bad.append(r['pin'])
            for p, h in r['src']:
                if h and sha_of(p) != h:
                    bad.append(p)
        if bad:
            raise GR.RegistryError('來源檔 sha256 與草稿記錄不符：' + '、'.join(bad))
    return t


def rows():
    t = check()
    R = []
    for r in t:
        head = f'{r["kind"]}（{r["dec"]}）：'
        n_est, cover, sfile = r['ser']
        parts = ([r['pin']] if r['pin'] else []) + [f'{p}（sha256 {h}）' if h else p for p, h in r['src'] if p != r['pin']]
        src = '；'.join(parts + [f'DECISIONS {r["dec"]}', 'governance/GOV08_RECON.md'])
        R.append(dict(
            題目代號=r['code'], 日期=D, 家族=r['fam'], 家族名稱=FAM[r['fam']], 事前登記=r['pre'], PREREG_sha256=r['sha'],
            計入試驗數=r['n'], 實跑格數=r['cnt'], 來源檔=src,
            結論=f'{head}{r["res"]}。計入正式 N {r["n"]}（{r["why_n"]}），只入 N_upper {r["u"]}（{r["why_u"]}）；不計／備註：{r["note"]}',
            MON稽核=r['mon'], 保存序列數估=n_est, 序列覆蓋=cover, 序列檔=sfile,
            對帳備註=(f'N +{r["n"]}；N_upper：{r["nu_prev"]:,}→{r["nu"]:,}（增量＝'
                     + (f'0，{r["n"]} 格已在 N_upper，只改入正式 N' if r['kind'] == '更正列' else f'N {r["n"]}＋只入 N_upper {r["u"]}')
                     + f'）；DECISIONS 所記：{r["dec_n"]}；差異：{r["diff"]}')))
    dn = sum(r['n'] for r in t); nu = t[-1]['nu']; du = sum(r['u'] for r in t)
    R.append(dict(
        題目代號=CLOSE, 日期=D, 家族='—', 家族名稱='更正列（跨家族，結案）', 事前登記='不適用', PREREG_sha256='',
        計入試驗數=0, 實跑格數=0,
        來源檔='governance/GOV08_RECON.md、GOV08_rows_DRAFT.csv；DECISIONS D-144～D-174；MT_SPEC v1.3 2.7、6.1；governance/MON_REVIEW_GOV08.txt',
        結論=(f'結案列：D-144～D-174 待處理項目入帳完畢（序 {t[0]["seq"]}～{t[-1]["seq"]} 共 {len(t)} 列）：D-144 ④ 時點變形改入正式 N +5（F13 3、F16 2）；'
             f'只入 N_upper {du}（S152 5、S154 3、REP-S154 1、S156 44、REP-S156 8）；其餘 S153、S155、S158、RPT-20Y-REG、REP-S147、REP-S154B、REP-S154C、GOV07-SERIES、MON-GOV07、MON-GOV07a、REP-MON-GOV07、MON-SITE-20Y、MON-REPORT-20Y 皆 +0。'
             'D-144 ⑨ 查明：S46 帳列 44＝45 格扣現行格（現行格為驗收格，S46 FINDINGS「資料窺探 N +44」、序 231 LONG-S46 MON-18 更正同）；'
             'test_gov03 G5-06 在序 341 失敗係對帳備註「11,745。計數依據」以句號接續、測試解析器只切「（」「；」所致，tail() 的正規式不受影響，舊列不改。'
             'SURGE 家族格數：總監 2026-12-18 裁定依「有疑義一律從多計」F17 計入，SURGE 家族＝F01～F04＋F17＝1,931'
             '（F01～F04 1,719：strategy_families.csv 12-07 快照 1,684，差 35＝序 286、291、325、337 F01 +23 與序 298 F04 +12；F17 212：快照 210，差 2＝序 335）；'
             '本批 N 皆 +0，入帳後仍 1,931；此為彙總定義，F17 各列不改；已登記門檻不受影響（MON-GOV08 第五節）。'
             'C4-A、C4-D 未定版；D-173、D-174 一併入帳；D-175、D-176 為 C4-D 草稿與工具，不涉試驗；舊列一律不改'),
        MON稽核='否', 保存序列數估=0, 序列覆蓋='—', 序列檔='',
        對帳備註=f'N +0（{len(t)} 列合計 N {N0:,}→{N0 + dn:,}）；N_upper：{nu:,}→{nu:,}（{len(t)} 列合計 {NU0:,}→{nu:,}）'))
    return R, N0 + dn, nu


def _test_parser_ok(s):
    """與 test/test_gov03.py G5-06 相同的切法，確保新列不重蹈序 341 的格式問題。"""
    a_, b_ = s.split('N_upper：')[1].split('（')[0].split('；')[0].split('→')
    return int(a_.replace(',', '')), int(b_.replace(',', ''))


def plan():
    R, n_new, nu_new = rows()
    tl = GR.tail(git=False)            # 驗證 PREFIX、鏈、錨點；不查 git 歷史、不寫檔
    print(f'帳尾（實讀）：序 {tl["last_seq"]} {tl["last_code"]}；N {tl["N"]:,}；N_upper {tl["N_upper"]:,}；registry sha256 {tl["registry_sha256"]}')
    if (str(tl['last_seq']), tl['last_code']) != TAIL or tl['N'] != N0 or tl['N_upper'] != NU0 or tl['registry_sha256'] != REG_SHA0:
        print('警告：帳尾與草稿假設（sha256 8548a338…、序 361 GOV06-CLOSE、6,478／12,009）不符，草稿須重編；append 會拒絕')
    else:
        print('帳本 sha256、帳尾、N／N_upper 與草稿假設相符（append 時另以完整 verify〔含 git 歷史〕重查）')
    seq, n = int(TAIL[0]), N0
    print('【dry-run：將新增的列（未寫入）】')
    for r in R:
        seq += 1; n += r['計入試驗數']
        a, b = _test_parser_ok(r['對帳備註'])
        print(f'序 {seq} {r["題目代號"]:22s} {r["家族"]:22s} N+{r["計入試驗數"]:<2} 實跑 {r["實跑格數"]:<3} 累計N {n:,}  N_upper {a:,}→{b:,}')
    print(f'新 N：{N0:,} → {n_new:,}（+{n_new - N0}）；新 N_upper：{NU0:,} → {nu_new:,}（+{nu_new - NU0}）；新增 {len(R)} 列（帳尾將為序 {seq}）')
    print('未寫入任何檔案。')


def alt():
    R, n_new, nu_new = rows()
    print('替代算法（只供裁決參考）：')
    print(f'  本草稿（取多）：N {n_new:,}；N_upper {nu_new:,}')
    print(f'  下限（S156 取 22、S152 只計有報酬的 3、S154 只計 V_BRIDGE 延伸 1、REP-S154 嚴格版不計）：N {n_new:,}；N_upper {NU0 + 22 + 3 + 1:,}')
    print(f'  C4-A 草稿口徑（+5 更正也加 N_upper，D-027 前例不採）：N_upper {nu_new + 5:,}')
    print(f'  另若 S152 登記未跑 9 格也入 N_upper：{nu_new + 9:,}；兩者皆加：{nu_new + 14:,}')
    print('  SURGE 家族格數（總監裁定 F17 計入）：F01～F04 1,719＋F17 212＝1,931；本次 S156、S158、REP-S147、REP-S156、GOV07 系列與 F17 各列 N +0，入帳後不變')


def write_csv(path=HERE / 'GOV08_rows_DRAFT.csv'):
    R, _, _ = rows()
    buf = io.StringIO(newline='')
    w = csv.DictWriter(buf, fieldnames=GR.COLS, lineterminator='\r\n')
    w.writeheader()
    seq, cum = int(TAIL[0]), N0
    for r in R:
        seq += 1; cum += r['計入試驗數']
        row = dict(r); row['序'] = seq; row['累計N'] = cum; row['帳上累計記錄值'] = cum
        w.writerow({k: row.get(k, '') for k in GR.COLS})
    Path(path).write_bytes(buf.getvalue().encode('utf8'))
    print(f'寫入 {Path(path).name}：{len(R)} 列（預估序 {int(TAIL[0]) + 1}～{seq}；帳本未動）')


def append():
    if '--execute' not in sys.argv:
        raise GR.RegistryError('草稿：append 須總監裁決後加 --execute 才執行；本次未寫入')
    R, n_new, nu_new = rows()
    last, _ = GR.last_row()
    if (last['序'], last['題目代號']) != TAIL:
        raise GR.RegistryError(f'帳尾不是序 361 GOV06-CLOSE（現為 {last["序"]} {last["題目代號"]}），拒絕追加')
    # MON-GOV08 M3：附加前明寫檢查帳本 sha256 與 N／N_upper（tail() 另做完整 verify，含 git 歷史）
    tl = GR.tail()
    if tl['registry_sha256'] != REG_SHA0 or (tl['N'], tl['N_upper']) != (N0, NU0):
        raise GR.RegistryError(f'帳本 sha256／N／N_upper 與草稿假設不符：{tl["registry_sha256"][:8]} {tl["N"]}／{tl["N_upper"]}，拒絕追加')
    print(f'附加前檢查通過：sha256 {tl["registry_sha256"]}；序 {tl["last_seq"]} {tl["last_code"]}；N {tl["N"]:,}／N_upper {tl["N_upper"]:,}')
    (head, nlines), seq, cum = GR.append_rows(R)
    if cum != n_new:
        raise GR.RegistryError(f'累計 N {cum} 與預期 {n_new} 不符')
    # MON-GOV08 M4：附加後重讀帳本，重算並核對 N、N_upper 與帳尾
    t2 = GR.tail(allow_unfrozen_tail=True)
    if (t2['N'], t2['N_upper'], t2['last_code']) != (n_new, nu_new, CLOSE):
        raise GR.RegistryError(f'附加後帳尾 {t2["N"]}／{t2["N_upper"]}／{t2["last_code"]} 與預期不符')
    print(f'附加後重讀核對通過：序 {t2["last_seq"]} {t2["last_code"]}；N {t2["N"]:,}／N_upper {t2["N_upper"]:,}；新帳本 sha256 {t2["registry_sha256"]}')
    print(dict(appended=len(R), last_seq=seq, N=t2['N'], N_upper=t2['N_upper'], chain_head=head, lines=nlines))
    print('下一步：python3 -I -B gov03_freeze.py --label ...，再 python3 -I -B gov03_registry.py verify')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('--') else 'plan'
    try:
        {'plan': plan, 'csv': write_csv, 'alt': alt, 'append': append}[cmd]()
    except GR.RegistryError as e:
        print('拒絕：' + str(e), file=sys.stderr); sys.exit(2)
