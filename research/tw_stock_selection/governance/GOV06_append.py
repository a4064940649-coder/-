#!/usr/bin/env python3
"""GOV-06：D-122～D-142 已完成題目補登入帳（序 344～361；D-013 只增不改；MT_SPEC v1.3 2.7、6.0、6.1）。

用法（python3 -I -B，於 governance/ 內）：
  GOV06_append.py plan     只印合計，不寫檔（先核對各來源檔 sha256）
  GOV06_append.py csv      寫 GOV06_RECON.csv（每題一列）
  GOV06_append.py append   經 gov03_registry.append_rows 追加 18 列；帳尾須為序 343 C4-B-F。
                           冪等：帳尾已是序 361 且 18 列代號、計入試驗數逐列相符 → 印「已入帳」結束碼 0，不再寫；其他情形拒絕。
凍結：追加後以 gov03_freeze.py 更新 FREEZE.sha256（逐次累加錨點，不另寫凍結程式）。

計數規則（與 GOV-03 第三節、GOV-04 第三節、GOV-05 一致）：
  N（正式）：PREREG 事前列出、報告了績效、可被挑選的格；總監裁決取嚴另計者（S140 延遲 0 日版，D-128 ②）。
  只入 N_upper：同一凍結格只換資料時點或資料處理（延遲 0 日、法定期限 DL、鎖死日 KEEP）、
                描述用分組價差／事件窗超額（每個訊號×股池一項；不扣成本，非候選）、
                同一規則換資料版本的重算（C4-E 股池成分修正後結果有變的規則）、
                既有格的事後挑選串接（S147 滾動推進三種窗）。
  不計：只換成本（成本加倍、零成本、衝擊係數）、資金規模（容量）級距、子期間（訓練／驗證／逐年、其餘格驗證窗）、
        對照組（0050、CUR、REP 複製骨架、隨機名次／隨機剔除）、判定子檢定（禁買、禁剔）、純統計（bootstrap、蒙地卡羅打亂、t 值）、
        只建名單未算報酬（S150 POS 6 格）、與既有格逐位相同的重跑（S147 重跑 S46 45 格、S144 延遲 0 日版、C4-E 結果未變的規則）、
        獨立複製（REP-S142；比照 REP-138 與 MON 重算不入帳）。
只讀 governance/ 與各題 PREREG／FROZEN／FINDINGS／results 的鍵名與格名；未重跑任何回測；不寫 DECISIONS.md。
"""
import csv, hashlib, io, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import gov03_registry as GR  # noqa: E402

D = '2026-12-17'
N0, NU0 = 6353, 11748
TAIL = ('343', 'C4-B-F')
FAM = {
    'F01_SURGE_SELECT': 'SURGE 主策略選股定義', 'F09_EVENT': '個股公司事件策略', 'F12_COMBO': '策略組合／窮舉組合',
    'F13_MULTIFACTOR': '多因子選股混合', 'F15_STANDALONE_OTHER': '其他獨立策略', 'F16_SWING': '中波段策略',
    'F17_SURGE_DATA_ENGINE': 'SURGE 資料／引擎版本',
}
PRE_OK = '是（PREREG 定版先於結果，PREREG.sha256；驗證期只跑一次）'
NAV = lambda d, n, what: (n, f'部分（{what}；其餘只有 results*.json 摘要）', f'{d}/main_navs.csv.gz')

# 每題：code, 家族, 事前登記, 釘選檔（PREREG 或 SPEC；空＝無定版檔）, 其 sha256, N, 只入N_upper, FINDINGS 檔, FINDINGS sha256,
#       DECISIONS 編號, DECISIONS 所記格數, 結論, 計 N 的格, 只入 N_upper 的格, 不計／備註, (保存序列數估, 序列覆蓋, 序列檔), MON稽核, 差異
S = [
    dict(code='FWD-SEL-01', fam='F12_COMBO', pre='否（盤點選題，無 PREREG）', pin='', sha='', n=0, u=0,
         fnd='agents/fwd_sel_01/CANDIDATES.txt', fsha='f906a78a579a0427a6166d30537959f6b701d7a5399fea096e2b576895ba1cb8', dec='D-122', dec_n='+0',
         res='前推候選盤點（P1 PEAD-M、P2 臺灣50 刪除股、P3 大型低β）；不跑回測、未算任何新報酬',
         why_n='無', why_u='無', note='盤點選題，比照序 273 MIX-06-SEL、序 274 MIX-07-SEL 記 N +0；另有 agents/fwd_sel_01/RANKING.txt',
         ser=(0, '—', ''), mon='否', diff='無'),
    dict(code='C4-E', fam='F09_EVENT', pre='否（PREREG 只到草稿 v1.0、未定版；D-126 結案不開前推）', pin='', sha='', n=0, u=5,
         fnd='agents/c4e/fix_pool/FIX_FINDINGS.txt', fsha='41b0d0c93e9663c4cc2d20aeaea1a119ef89cb34cef5d80baea4f4a54fe9498c', dec='D-122～D-126', dec_n='不計試驗',
         res='C4-E（PEAD-M 前推）結案、不開前推：MON-C4E-P1 不可核准（B8、m11、n8；上櫃事件可得日與基準分布有前視疑慮），未產生任何前推資料',
         why_n='無（D-123 ①「既有凍結規格的錯誤更正，不計新試驗」、D-126「不計試驗」；PREREG 未定版，無登記列）',
         why_u='o10 股池成分修正後重算、結果有變的規則 5（MAIN、MAIN_S10、MAIN_S30、MAIN_H40、R2；同一規則換資料版本，'
               'fix_pool/results.json OOS.runs 與 o10 原檔逐鍵比對：這 5 個規則名 34 鍵全部不同）',
         note='結果逐鍵相同的 6 個規則名（R1、ITER_v2、v4～v7，24 鍵）不計；資金級距、壓力成本、OOS／FULL 為成本／容量／子期間不計；'
              'B_VOL_DESC 只讀既有淨值算對照，不計；草稿 agents/c4e/PREREG_C4E_v1.0_DRAFT.txt sha256 8ac122d6a8e8c8c579b6d0e5c899cece25b1af81417fe4df3a3ddf79ee5486a5 未定版，PREREG_sha256 欄留空',
         ser=(0, '無（大於 5MB 檔不入 git，見 agents/c4e/LARGE_FILES.sha256）', ''),
         mon='是（MON-C4E-P1，agents/c4e/MON_AUDIT_C4E_P1.txt：不可核准）', diff='DECISIONS 未提 N_upper；本列依 GOV-05 慣例把資料版本重算 5 格只入 N_upper'),
    dict(code='FWD-SEL-02', fam='F12_COMBO', pre='否（資料缺口盤點，無 PREREG）', pin='', sha='', n=0, u=0,
         fnd='agents/fwd_sel_02/DATA_GAPS.txt', fsha='f568d905a26f990a0ff9acfcd34752347047d1bbc63bccd4397f757620a4b7ad', dec='D-127', dec_n='+0',
         res='資料缺口盤點：現有資料仍有 5 個未測方向（後開 S140～S144）；不跑回測', why_n='無', why_u='無',
         note='盤點選題，比照序 273、274 記 N +0', ser=(0, '—', ''), mon='否', diff='無'),
    dict(code='S140', fam='F16_SWING', pre=PRE_OK, pin='agents/s140_sbl_signal/PREREG.txt', sha='2d72b0eb6bca4367fa8578c06ee8e2df1de03515f38543713d77504e117db54d', n=13, u=8,
         fnd='agents/s140_sbl_signal/FINDINGS.txt', fsha='75905b77c41a2214cc8977bdece02afafd0d60ac722f6deb1e2620a6672be3fb', dec='D-128', dec_n='+13',
         res='不通過，結案：訓練 12 格無一過 T0；凍結格 LVL|B|X50 驗證段對 0050 −6.42 個百分點（0/20）；B-VOL 暫定未打贏',
         why_n='PREREG 第七節 12 格（訊號 LVL／D20／D60 × 池 A／B × 出場 X20／X50）＋凍結格延遲 0 日版 1（D-128 ② 取嚴）',
         why_u='池內五分位價差 8（LVL、D20、D60、DTC × 池 A、B；不扣成本，描述）',
         note='成本加倍、禁買 5 筆、名次隨機對照 20 次不計；PREREG 第〇節第 2 點揭露登記前乾跑誤以真實名單跑 LVL|A|X20 一條訓練路徑，該格已在 12 格內、不另計',
         ser=NAV('s140_sbl_signal', 2, '凍結格與其延遲 0 日版的 fresh／cont 淨值'), mon='否',
         diff='D-128 ② 寫「12 格＋延遲 0 日乾跑一條」；原始檔（PREREG 第十節、FINDINGS 第十節）為「12 格；若取嚴把凍結格延遲 0 日版也算則 13」，乾跑誤跑的是 12 格內的 LVL|A|X20；格數 13 相同，以原始檔寫法入帳'),
    dict(code='S141', fam='F09_EVENT', pre=PRE_OK, pin='agents/s141_mops_events/PREREG.txt', sha='6c7cf79c98f0c1678a96820d4a3125fabc683661164983363e0cfd11d42e15a7', n=11, u=5,
         fnd='agents/s141_mops_events/FINDINGS.txt', fsha='20ca72ebe236e2b08b0a38a3f64e03902c3fcbf9d152c8a3e1e7ff51844e36bd', dec='D-129', dec_n='+11',
         res='不通過，結案：買進凍結格 CLRDN_H10 驗證段對 0050 −11.95 個百分點（0/20）；避開凍結格 SKIP_CLR20 對 SURGE −1.93（0/20）；B-VOL 皆暫定未打贏',
         why_n='PREREG 第四節 11 格（買進 7：IR_H5／H10／H20、IRSELF_H10、CLRDN_H5／H10、CLR_H10；避開 4：SKIP_CLR20、SKIP_CLR5、EXIT_CLR、SKIP_IR20）',
         why_u='事件研究超額 5 類（IR、IRSELF、CLR、CLRDN、CLRUP；各 H1／H5／H10／H20 為同類事件的持有窗，每類計 1；不扣成本，描述）',
         note='成本加倍 2、禁買 2、隨機對照不計', ser=NAV('s141_mops_events', 2, '兩家族凍結格 fresh／cont 淨值'), mon='否', diff='無'),
    dict(code='S142', fam='F09_EVENT', pre=PRE_OK, pin='agents/s142_margin_notices/PREREG.txt', sha='30080fe4fcd5f04a09f60eb0e979c80774dd29ae27541fc2a607697090a0772e', n=11, u=5,
         fnd='agents/s142_margin_notices/FINDINGS.txt', fsha='9176bb73d62db48a768882c2fb44e8b0f8d21384d29e9ac2d1c0ac5b39cbf6c8', dec='D-130', dec_n='+11',
         res='不通過，結案：避開凍結格 EXIT_ENT 驗證段對 SURGE −5.25 個百分點（1/20）；買進凍結格 DN_H10 訓練 T0 未過、驗證對 0050 +2.28（15/20）、V4 不過；DN_H10 列前推觀察（紙上紀錄，不入規則）',
         why_n='PREREG 第四節 11 格（買進 7：ENT_H5／H20、D5_H10／H20、DN_H10、RST_H10／H20；避開 4：SKIP_ON、SKIP_NEW20、SKIP_NEW5、EXIT_ENT）',
         why_u='事件研究超額 5 類（ENT、ENT_D5、DN_D5、ENTSEC、RST；每類計 1；不扣成本，描述）',
         note='成本加倍 2、禁買 2、隨機對照不計；DN_H10 前推觀察不換規格、不加格（D-130 ②），日後若產生前推序列另依 D-018 Q5／D-044 Q6 由總監裁定是否另計',
         ser=NAV('s142_margin_notices', 2, '兩家族凍結格 fresh／cont 淨值'),
         mon='否（REP-S142 獨立複製確認，見該列）', diff='無'),
    dict(code='S143', fam='F13_MULTIFACTOR', pre=PRE_OK, pin='agents/s143_quality_invest/PREREG.txt', sha='a4eb799186819684b77243fb34323b8513a24fc88e2d077dcd7f4ffffa7a6873', n=12, u=13,
         fnd='agents/s143_quality_invest/FINDINGS.txt', fsha='8ff5506c3546dddaadc20ca5995592e2636fb6086e0673372711fcd90733a8cc', dec='D-131', dec_n='+12',
         res='不通過，結案：凍結格 ACC|B 訓練 T0 過（+4.23，17/20），驗證段對 0050 −9.08 個百分點（0/20），V1～V4 全不過；B-VOL 暫定未打贏',
         why_n='PREREG 第四節 12 格（訊號 AG、GPA、ACC、CFOA、RDI、COMP × 股池 A、B）',
         why_u='凍結格 DL 時點版 1（只用法定期限＋1 交易日，資料時點變形）＋池內五分位價差 12（6 訊號 × 2 池；不扣成本，描述）',
         note='成本加倍、禁買、隨機名次對照不計', ser=NAV('s143_quality_invest', 2, '凍結格與 DL 版的 fresh／cont 淨值'), mon='否', diff='無'),
    dict(code='S144', fam='F16_SWING', pre=PRE_OK, pin='agents/s144_otc_flows/PREREG.txt', sha='070e21acd4a24784d71651463f9a2f238d9da0db09342c9c9db4514f3ea443a6', n=11, u=11,
         fnd='agents/s144_otc_flows/FINDINGS.txt', fsha='2b7a9392533e8d1ce56f73315aa2bc669daf06ea5675340154168aaa1c10f192', dec='D-132', dec_n='+11',
         res='不通過，結案：訓練 11 格無一贏 0050；凍結格 FL|M300 驗證段對 0050 −4.11 個百分點（0/20）；B-VOL 暫定未打贏',
         why_n='PREREG 第四節 11 格（上櫃池 O 5：FL、FD20、FD60、INST20、TRUST20；M 池 4：FL、FM1、INST20、TRUST20；M300 池 2：FL、INST20）',
         why_u='總監指定對照：池內多空五分位價差 11（11 格各自的訊號×股池；不扣成本，描述；PREREG 第九節 d「不列入格子、不計試驗」）',
         note='凍結格延遲 0 日版與主版相同（月底資料，FINDINGS 第 54 行），不計；成本加倍、禁買、隨機名次對照不計',
         ser=NAV('s144_otc_flows', 1, '凍結格 fresh／cont 淨值（延遲 0 日版相同）'), mon='否', diff='無'),
    dict(code='S145', fam='F15_STANDALONE_OTHER', pre=PRE_OK, pin='agents/s145_0050_exclude/PREREG.txt', sha='7bc05b086e48a48b8398b6e6b5b45f7e33368a33540a6e2bf2866ec15c427278', n=7, u=0,
         fnd='agents/s145_0050_exclude/FINDINGS.txt', fsha='5c54bb753cb97cdb1107301e11c41923fcc33f2d3a229c06dcc85aa827cd543b', dec='D-133', dec_n='+7',
         res='不通過，結案：凍結格 ACC_A 訓練對複製基準 REP +0.83（未達 T0 +1），驗證段對 REP −0.14（0/20）、對 0050 含息 −1.30（0/20）；與隨機剔除無差別',
         why_n='PREREG 第五節 7 格（ACC_A、ACC_M、CLR5、CLR10、CLR20、ACC_A+CLR10、ACC_M+CLR10）', why_u='無',
         note='REP（PIT 全市值加權複製骨架）為對照不計；隨機剔除對照 50 次、成本加倍、其餘格驗證窗不計',
         ser=NAV('s145_0050_exclude', 7, '7 格位移 0 一條路徑與凍結格 cont'), mon='否', diff='無'),
    dict(code='REP-S142', fam='F09_EVENT', pre='不適用（獨立複製；先寫 SPEC_READ.txt 再自算，算完才讀原 FINDINGS）', pin='', sha='', n=0, u=0,
         fnd='agents/rep_s142/REPLICATION.txt', fsha='a852bbce3b2641c0f8e47572b1e027a0f92632722d6de35e35d5dfcc3c325f10', dec='D-134', dec_n='未提',
         res='紀錄列：獨立複製 S142 凍結買進格 DN_H10：確認（v2 關鍵數字差 ≤0.01 個百分點、S25 判定相同；v1 因 −10.000% 浮點邊界漏 1 事件，差最多 0.13，判定亦同）',
         why_n='無', why_u='無',
         note='獨立複製與序 349 S142 同一格同一規格，不是新變體；比照 REP-138（2026-12-06，帳上無列、未計）與 MON 獨立重算不入帳，N、N_upper 皆 +0；本列只供題名檢索；'
              'agents/rep_s142/SPEC_READ.txt sha256 e91ed5299de36334875271b2f7c04e6fcc8f310ae25f97dddfbdd9d8280642d7',
         ser=(0, '無（只存事件表與交易明細 out/*.csv、摘要 out/rep_results_v1／v2.json）', ''),
         mon='是（數據稽核部獨立複製，agents/rep_s142/REPLICATION.txt）', diff='DECISIONS 未提是否入帳；依慣例 +0'),
    dict(code='S147', fam='F01_SURGE_SELECT', pre='是（SPEC.txt 先寫後算，SPEC.sha256；描述性研究，無 PREREG 判定）', pin='agents/s147_wfa_mc/SPEC.txt', sha='467b4773e9d3ac196450b4d240685f8887db90068f2aa760a17a007e6b8e6d18', n=0, u=3,
         fnd='agents/s147_wfa_mc/FINDINGS.md', fsha='bd9c013761ba5f8f3495efc28fb21d5bf30fa54e79bb554ed9558cf343c33dad', dec='D-136', dec_n='+0',
         res='描述性：現行 SURGE 補做滾動推進（WFE 3 年窗 129%、5 年窗 97%、擴張窗 132%；選格不穩定）與蒙地卡羅（最大回撤 95% 分位 −40.7%～−45.5%）；SURGE 規則不動；未經獨立重現',
         why_n='無（D-136：用 S46 既有格，N +0；沒有新增策略變體）',
         why_u='滾動推進「每年選訓練窗最佳格」串接序列 3（訓練 3 年、5 年、擴張窗；既有格的事後挑選串接，描述）',
         note='重跑 S46 45 格標準路徑與 S46 逐位相同，不計；固定現行格、45 格中位數串接、0050、B-VOL 為對照不計；蒙地卡羅打亂／抽交易／加滑價為純統計與只換成本，不計；超額版 WFE（posthoc.py）為同序列的事後統計不計',
         ser=(45, '部分（S46 45 格重跑的逐日淨值；滾動推進串接序列未另存）', 's147_wfa_mc/out/cell_navs.csv.gz'), mon='否',
         diff='D-136 與 FINDINGS 稱「S46 既有 45 格」；帳上序 123 S46 計入試驗數為 44（序 230 備註另記「S46 預留 45」）。本列不更動序 123；44 與 45 之差是否為現行格另計，資料不足，列疑義'),
    dict(code='S146', fam='F16_SWING', pre=PRE_OK, pin='agents/s146_filing_timing/PREREG.txt', sha='f5fea8398532385410f218ed61bfc6ad0677cc907dccaae789d9f3074c66cad2', n=12, u=11,
         fnd='agents/s146_filing_timing/FINDINGS.md', fsha='eeaf832baf4fa16742070f78aaaa22e98214e854140190f87002774ebdb44fbf', dec='D-137', dec_n='+12',
         res='不通過，結案：凍結格 EARLY|M300|C 驗證期對 0050 −3.56 個百分點（0/20），T0 過、V1～V4 皆不過；B-VOL 未打贏；事前主候選 ADV2|M|N 訓練 −3.46、驗證 −8.19',
         why_n='PREREG 第五節 12 格（訊號 ADV1、ADV2、EARLY × 股池 M、M300 × 模式 C、N）',
         why_u='凍結格延遲 0 日版 1（資料時點變形）＋機制分組價差 10（results.json quintiles.table 10 鍵；不扣成本，描述）',
         note='成本加倍、禁買、隨機名次、其餘格驗證窗、主候選描述不計；探勘清單 agents/s146_scout/CANDIDATES.md（sha256 9896fb7559c4ce29cb5d03640e7630cafb1dc4aaeeb0144ab6e42bce64d47439，10 項，不算報酬，+0）併記於本列',
         ser=NAV('s146_filing_timing', 2, '凍結格與延遲 0 日版的 fresh／cont 淨值'), mon='否',
         diff='FINDINGS 第七節自估「約 6,415 → 6,427」為約數（未讀帳尾）；實際依帳本逐列累計，不採該約數（MT 6.3 不得用約數起算）'),
    dict(code='O-CAP-2', fam='F17_SURGE_DATA_ENGINE', pre='是（SPEC.txt 早於含衝擊的計算，SPEC.sha256 2026-12-17T14:16:50Z；描述性，無 PREREG 判定）', pin='agents/o_cap2_impact_calib/SPEC.txt', sha='6baa1a73f774d20313cec9fd908d6f27df52b7cf97615e210e41cefc2ef3a104', n=0, u=0,
         fnd='agents/o_cap2_impact_calib/FINDINGS.md', fsha='a74d7de5f2777f10b66b9a70d7a02e926370d598b240acbeb3b55f49ae4da976', dec='D-138', dec_n='未定（交治理組裁定）',
         res='待觀察：SURGE 資金容量再校準；依事前規則的資金上限保守 300 萬、中性與樂觀 ≥1,000 萬；舊級距表（AB_V4）不得再用於 SURGE；未經獨立重現',
         why_n='無', why_u='無',
         note='主程式 204 次模擬＋事後補充 48 次（HIGH 係數乘 m<1），全部是同一份 SURGE 名單、同一出場與配置，只換衝擊成本係數與資金級距，沒有新的選股或出場變體（FINDINGS 第 10 點）；'
              '依帳上既有規則「只換成本不計、資金規模（容量）掃描不計」（GOV-04 第三節、GOV-05；序 286「容量不計」），N、N_upper 皆 +0；252 次只記於本備註、不入實跑格數',
         ser=(0, '—（不計入；navs.csv.gz 為成本／級距版本的淨值）', 'o_cap2_impact_calib/navs.csv.gz'), mon='否',
         diff='DECISIONS D-138 未裁定是否入帳；本列依既有規則裁定 +0，列疑義交總監（若比照 D-051「含事後變體」或序 185 S108 描述格入 N_upper，則 N_upper 另 +252）'),
    dict(code='S148', fam='F16_SWING', pre=PRE_OK, pin='agents/s148_dealer_hedge/PREREG.txt', sha='834db01486765e9310f88d669b74febaf09f26468fcea06de7001b2a40309b6a', n=12, u=33,
         fnd='agents/s148_dealer_hedge/FINDINGS.md', fsha='d665dbd0809ab0aceb25da40f6cb023030242735e9ccabb0b008544e5cdf62ca', dec='D-139', dec_n='+12',
         res='不通過，結案：訓練 12 格全輸 0050，T0 不過；凍結格 H5|W300 驗證期對 0050 −15.03 個百分點（0/20），V1～V4 皆不過；B-VOL 未打贏',
         why_n='PREREG 第五節 12 格（分母 H、HV × 窗 5、20、60 × 股池 W、W300）',
         why_u='凍結格延遲 0 日版 1（資料時點變形）＋機制分組價差 12（quintiles.table）＋控制過去 20 日報酬的雙重分組價差 12（past20_controlled）＋日頻事件窗 8（daily_event；延遲 0，描述）',
         note='成本加倍、禁買、隨機名次、其餘格驗證窗、主候選描述不計', ser=NAV('s148_dealer_hedge', 2, '凍結格與延遲 0 日版的 fresh／cont 淨值'), mon='否', diff='無'),
    dict(code='S149', fam='F13_MULTIFACTOR', pre=PRE_OK, pin='agents/s149_overnight_intraday/PREREG.txt', sha='291dfe2e131e0a0c3b4b787ae0b7bef2ebc194c9c2b4bd0e398e85b3ebf409d8', n=12, u=13,
         fnd='agents/s149_overnight_intraday/FINDINGS.md', fsha='a60f3302f54be8871d5d19f27be9d3afa4c04d434743db480b1e4de63caf4f2a', dec='D-140', dec_n='+12',
         res='不通過，結案：凍結格 HIID|W20|M300 訓練 +8.22（20/20），驗證期對 0050 −2.18 個百分點（10/20），V1～V4 皆不過；B-VOL 未打贏；事前主候選 TUG|W20|M 訓練 −12.73、驗證 −14.87',
         why_n='PREREG 第五節 12 格（訊號 TUG、LOWON、HIID × 窗 W20、W60 × 股池 M、M300）',
         why_u='凍結格 KEEP 版 1（漲跌停鎖死日不剔除，資料處理變形）＋池內五分位價差 12（不扣成本，描述）',
         note='成本加倍、禁買、隨機名次、其餘格驗證窗、主候選描述不計；研究員登記前讀過 o_intraday_momentum，全帳 N 並列（D-140 ④）',
         ser=NAV('s149_overnight_intraday', 2, '凍結格與 KEEP 版的 fresh／cont 淨值'), mon='否', diff='無'),
    dict(code='S150', fam='F13_MULTIFACTOR', pre=PRE_OK, pin='agents/s150_fcf_yield/PREREG.txt', sha='1e8de135462ef1626b3dc619e25760334ff284186c9d4f268c915f9ed22c441b', n=12, u=19,
         fnd='agents/s150_fcf_yield/FINDINGS.md', fsha='4a9be3dd0ae52f876061029d9c9f173f26bee43936d272fafda4eae0b99a6268', dec='D-141', dec_n='+12',
         res='不通過，結案：凍結格 CFOY|M300|RAW 訓練 +6.73（20/20），驗證期對 0050 −2.95 個百分點（5/20），T0、V4 過，V1～V3 不過；B-VOL 未打贏；12 格驗證期全輸 0050',
         why_n='PREREG 第五節 12 格（訊號 FCFY、FCFY2、CFOY × 股池 M、M300 × 門檻 RAW、SUS）',
         why_u='凍結格 DL 時點版 1（資料時點變形）＋機制分組價差 16（12 格＋描述用 CAPXY、EY 各 2 池）＋現金流正負分組差 2（fcf_sign：M、M300）',
         note='成本加倍、禁買、隨機名次、其餘格驗證窗、主候選描述不計；登記前棄用的 POS 門檻 6 格只建過名單、沒算過任何報酬（PREREG 第九節、FINDINGS 第七節），依 MT 2.7(e)「只計產生策略報酬的試驗」不計',
         ser=NAV('s150_fcf_yield', 2, '凍結格與 DL 版的 fresh／cont 淨值'), mon='否',
         diff='研究員揭露 POS 6 格「若計入則 N＋18」；D-141 採 +12；本列依 MT 2.7(e) 不計 POS 6 格，與 D-141 相同'),
    dict(code='S151', fam='F09_EVENT', pre=PRE_OK, pin='agents/s151_trust_quarter_end/PREREG.txt', sha='a8abc276886b93ecaa78a562b00afb8afb93d52dd30bc569c7e37e959eb1d9b4', n=12, u=10,
         fnd='agents/s151_trust_quarter_end/FINDINGS.md', fsha='828d390ea97824d3fa53a89f84c7495458543d4b9f15e86428a4a1e8c6b70b0e', dec='D-142', dec_n='+12',
         res='不通過，結案：訓練 12 格對不剔除骨架全為負（0/20），T0 無一通過；凍結格 T50|W10|H20 驗證期對骨架 +0.10、對 0050 −1.27（0/20）；B-VOL 未打贏',
         why_n='PREREG 第五節 12 格（骨架 M300、T50 × 回看窗 W10、W20、W60 × 剔除天數 H10、H20）',
         why_u='機制分組（季底投信買超股 vs 其餘）9（M300、T50、M × W10、W20、W60；不扣成本，描述）＋SURGE 季底持股分組 1（描述）',
         note='REP 複製骨架為對照不計；隨機剔除 50 次、零成本、成本加倍、禁剔、主候選描述、其餘格驗證窗不計；同現象已被 I08、bt_rule_events E4（序 329）看過，全帳 N（D-142 ③）',
         ser=NAV('s151_trust_quarter_end', 12, '12 格主版一條路徑與凍結格 cont'), mon='否', diff='無'),
]
ORDER = ['FWD-SEL-01', 'C4-E', 'FWD-SEL-02', 'S140', 'S141', 'S142', 'S143', 'S144', 'S145', 'REP-S142', 'S147', 'S146', 'O-CAP-2', 'S148', 'S149', 'S150', 'S151']
CLOSE = 'GOV06-CLOSE'


def sha_of(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def table():
    assert [s['code'] for s in S] == ORDER
    out, n, nu = [], N0, NU0
    for k, s in enumerate(S):
        r = dict(s)
        r['seq'] = int(TAIL[0]) + 1 + k
        r['cnt'] = s['n'] + s['u']
        r['n_prev'], r['nu_prev'] = n, nu
        n += s['n']; nu += s['n'] + s['u']
        r['n_cum'], r['nu'] = n, nu
        out.append(r)
    return out


def check(files=True):
    t = table()
    assert len(t) == 17 and len({r['code'] for r in t}) == 17
    assert sum(r['n'] for r in t) == 125 and sum(r['u'] for r in t) == 136
    assert sum(r['n'] for r in t if r['code'] in ('S140', 'S141', 'S142', 'S143', 'S144', 'S145')) == 65      # D-142 ④
    assert sum(r['n'] for r in t if r['code'] in ('S146', 'S148', 'S149', 'S150', 'S151')) == 60             # D-142 ④
    if files:
        bad = []
        for r in t:
            if r['pin'] and sha_of(r['pin']) != r['sha']:
                bad.append(r['pin'])
            if r['pin'].endswith('PREREG.txt'):
                rec = (ROOT / r['pin']).with_name('PREREG.sha256').read_text(encoding='utf8').split()[0]
                if rec != r['sha']:
                    bad.append(r['pin'] + '（PREREG.sha256 記錄值不符）')
            if sha_of(r['fnd']) != r['fsha']:
                bad.append(r['fnd'])
        if bad:
            raise GR.RegistryError(f'來源檔 sha256 與入帳時不符：{bad}')
    return t


def plan():
    t = check()
    dn = sum(r['n'] for r in t); du = sum(r['cnt'] for r in t)
    print(f'題目 {len(t)}（另加結案列 1）；計入 N {dn}；只入 N_upper {sum(r["u"] for r in t)}；實跑計入合計 {du}')
    print(f'N {N0:,}→{N0 + dn:,}；N_upper {NU0:,}→{NU0 + du:,}')
    for r in t:
        print(f'序 {r["seq"]} {r["code"]:11s} N={r["n"]:>3} U={r["u"]:>3} 累計N={r["n_cum"]:,} N_upper={r["nu"]:,} {r["fam"]}')


def write_csv(path=HERE / 'GOV06_RECON.csv'):
    t = check()
    cols = ['序', '題目', '家族', '計入N', '只入N_upper', '實跑格數', '累計N', 'N_upper', '事前登記', '定版檔', '定版檔sha256', '來源檔', '來源檔sha256',
            'DECISIONS', 'DECISIONS所記格數', '與DECISIONS差異', '理由']
    buf = io.StringIO(newline='')
    w = csv.writer(buf, lineterminator='\r\n')
    w.writerow(cols)
    for r in t:
        why = f'計 N：{r["why_n"]}。只入 N_upper：{r["why_u"]}。不計／備註：{r["note"]}'
        w.writerow([r['seq'], r['code'], r['fam'], r['n'], r['u'], r['cnt'], r['n_cum'], r['nu'], r['pre'], r['pin'], r['sha'], r['fnd'], r['fsha'],
                    r['dec'], r['dec_n'], r['diff'], why])
    n, nu = t[-1]['n_cum'], t[-1]['nu']
    w.writerow([t[-1]['seq'] + 1, CLOSE, '—', 0, 0, 0, n, nu, '不適用', '', '', 'governance/GOV06_RECON.csv、GOV06_RECON.md', '', 'D-142 ④', '+125（65＋60）', '無',
                '結案列：17 題合計 N +125、只入 N_upper +136；C4-A、C4-D 尚未定版，登記列待定版時追加'])
    Path(path).write_bytes(buf.getvalue().encode('utf8'))
    print(f'寫入 {Path(path).name}：{len(t) + 1} 列')


def rows():
    t = check()
    R = []
    for r in t:
        kind = '紀錄列' if r['code'] in ('REP-S142',) else '補登列'
        head = '' if r['res'].startswith('紀錄列') else f'{kind}（結果已出後一次入帳，{r["dec"]}）：'
        n_est, cover, sfile = r['ser']
        R.append(dict(
            題目代號=r['code'], 日期=D, 家族=r['fam'], 家族名稱=FAM[r['fam']], 事前登記=r['pre'], PREREG_sha256=r['sha'],
            計入試驗數=r['n'], 實跑格數=r['cnt'],
            來源檔=(f'{r["pin"]}；' if r['pin'] else '') + f'{r["fnd"]}（sha256 {r["fsha"]}）；DECISIONS {r["dec"]}；governance/GOV06_RECON.csv、GOV06_RECON.md',
            結論=(f'{head}{r["res"]}。計入正式 N {r["n"]}（{r["why_n"]}），只入 N_upper {r["u"]}（{r["why_u"]}）；不計／備註：{r["note"]}'),
            MON稽核=r['mon'], 保存序列數估=n_est, 序列覆蓋=cover, 序列檔=sfile,
            對帳備註=(f'N +{r["n"]}；N_upper：{r["nu_prev"]:,}→{r["nu"]:,}（增量＝N {r["n"]}＋只入 N_upper {r["u"]}）；DECISIONS 所記：{r["dec_n"]}；差異：{r["diff"]}'
                     + ('' if not r['pin'].endswith('PREREG.txt') else '；程序：本題未依 MT 6.1 於 PREREG 定版時先寫登記列，登記與結案合併為本列（D-142 ④ 一次入帳）'))))
    dn = sum(r['n'] for r in t); nu = t[-1]['nu']
    R.append(dict(
        題目代號=CLOSE, 日期=D, 家族='—', 家族名稱='更正列（跨家族，結案）', 事前登記='不適用', PREREG_sha256='',
        計入試驗數=0, 實跑格數=0,
        來源檔='governance/GOV06_RECON.csv、GOV06_RECON.md；DECISIONS D-122～D-142（D-142 ④）；MT_SPEC v1.3 2.7、6.1',
        結論=(f'結案列：D-122～D-142 已完成題目補登完畢（序 344～360 共 17 題）：S140～S145 合計 N +65、S146、S148～S151 合計 N +60（與 D-142 ④ 相符），'
             f'正式 N +{dn}；只入 N_upper {sum(r["u"] for r in t)}；FWD-SEL-01、FWD-SEL-02、C4-E、REP-S142、S147、O-CAP-2 皆 N +0。'
             'C4-A（PREREG 草稿至 v1.12，未定版）與 C4-D（草稿至 v2.1，未定版）依 MT 6.1 與各自 PREREG（C4-A 第 333 行：C4-A-D ＋1 於閘門執行前、C4-A-F ＋3 於定版時追加）'
             '於定版時才寫登記列，本次不入帳；舊列一律不改'),
        MON稽核='否', 保存序列數估=0, 序列覆蓋='—', 序列檔='',
        對帳備註=f'N +0（17 列合計 N {N0:,}→{N0 + dn:,}）；N_upper：{nu:,}→{nu:,}（17 列合計 {NU0:,}→{nu:,}）'))
    return R, N0 + dn, nu


def append():
    R, n_new, nu_new = rows()
    last, allrows = GR.last_row()
    if (last['序'], last['題目代號']) == (str(int(TAIL[0]) + len(R)), CLOSE):
        got = [(r['題目代號'], int(r['計入試驗數'])) for r in allrows[-len(R):]]
        if got == [(r['題目代號'], r['計入試驗數']) for r in R] and int(last['累計N']) == n_new:
            print(dict(status='已入帳（未再寫入）', last_seq=int(last['序']), N=int(last['累計N']), N_upper=nu_new))
            return
        raise GR.RegistryError('帳尾為 GOV06-CLOSE 但 18 列內容與本程式不符，拒絕')
    if (last['序'], last['題目代號']) != TAIL:
        raise GR.RegistryError(f'帳尾不是序 343 {TAIL[1]}（現為 {last["序"]} {last["題目代號"]}），拒絕追加')
    (head, nlines), seq, cum = GR.append_rows(R)
    if cum != n_new:
        raise GR.RegistryError(f'累計 N {cum} 與預期 {n_new} 不符')
    print(dict(appended=len(R), last_seq=seq, N=cum, N_upper=nu_new, chain_head=head, lines=nlines))


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'plan'
    try:
        {'plan': plan, 'csv': write_csv, 'append': append}[cmd]()
    except GR.RegistryError as e:
        print('拒絕：' + str(e), file=sys.stderr); sys.exit(2)
