#!/usr/bin/env python3
"""S132 候選訊號／候選部位清單 → candidates.json（相關數字讀 describe_2016_2021.json，只有 2016～2021）。"""
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
D = json.loads((HERE / 'describe_2016_2021.json').read_text(encoding='utf-8'))
ca, ct = D['D2a_spearman_universe']['mean'], D['D2b_spearman_surge_top50']['mean']
ov = D['D3_list_overlap_vs_surge']['by_signal']; cov = D['D1_coverage']; cc = D['D4_component_corr']['daily']
def rho(n):
    return {'與SURGE橫斷面相關_全股池': ca['SURGE'][n], '與SURGE橫斷面相關_SURGE前50': ct['SURGE'][n],
            '名單重疊_zsum': ov[n]['zsum'], '名單重疊_rerank': ov[n]['rerank'], '覆蓋率_2016_2021': cov[n]}
A = [
 dict(id='FT20', 名稱='外資＋投信 20 日買超÷成交量', 資料='raw/tsd_extra/inst_twse（2015 起；inst_twse_early 2012-05～2014）', 時點='盤後公布，訊號日當晚可用、隔日開盤成交', 過去研究='S90 當過濾／重排不通過（驗證 −5.08）；S22 早期資料不足', 狀態='已可做', **rho('FT20')),
 dict(id='TRUST20', 名稱='投信 20 日買超÷成交量', 資料='同上', 時點='同上', 過去研究='S90、S113（投信首次連買短線不可用）', 狀態='已可做', **rho('TRUST20')),
 dict(id='FOR20', 名稱='外資 20 日買超÷成交量', 資料='同上', 時點='同上', 過去研究='S90、w12 外資強度', 狀態='已可做', **rho('FOR20')),
 dict(id='MARG20', 名稱='融資餘額 20 日增減率（高＝散戶追價）', 資料='raw/tsd_extra/margin_twse（2015 起＋early）', 時點='盤後', 過去研究='S91 不通過（驗證 −10.35）；融資暴增組同時包含大輸家與一半大贏家', 狀態='已可做（方向需事前寫死，預期取負號）', **rho('MARG20')),
 dict(id='SHORTR', 名稱='券資比', 資料='margin_twse', 時點='盤後', 過去研究='S91：融券多的反而最賺（描述）', 狀態='已可做', **rho('SHORTR')),
 dict(id='EP', 名稱='盈餘殖利率（1／本益比）', 資料='raw/tsd_extra/per_twse（2012 起）', 時點='盤後', 過去研究='S96 估值過濾不通過（−5.14）', 狀態='已可做', **rho('EP')),
 dict(id='BP', 名稱='1／股價淨值比', 資料='per_twse', 時點='盤後', 過去研究='S96', 狀態='已可做', **rho('BP')),
 dict(id='YLD', 名稱='現金殖利率', 資料='per_twse', 時點='盤後', 過去研究='S96、w3 高息低波', 狀態='已可做', **rho('YLD')),
 dict(id='DIVCHG', 名稱='最近一次每股股利變動幅度', 資料='per_twse 殖利率×收盤推得', 時點='表更新當日起；約 78% 事件在 3 月，其餘月份是舊資訊', 過去研究='S122 單獨不通過；與 SURGE 名單幾乎不重疊', 狀態='已可做（但一年只更新一次）', **rho('DIVCHG')),
 dict(id='TDCC_HOLD4', 名稱='集保股東人數 4 週減少率', 資料='raw/tsd_extra/tdcc_summary（2019-06-28 起才連續）', 時點='資料日（多為週五）之後的交易日才用', 過去研究='S125 對同股池 +15.4pp（t 2.06）但輸 0050；S93 當 SURGE 過濾不通過（擋掉 3017）', 狀態='已可做，但訓練期只有 2019-07～2021-12（約 30 個月）', **rho('TDCC_HOLD4')),
 dict(id='TDCC_BIG4', 名稱='400 張大戶持股比 4 週變化', 資料='同上', 時點='同上', 過去研究='S125、S93', 狀態='同上', **rho('TDCC_BIG4')),
 dict(id='RET20', 名稱='20 日報酬', 資料='正式面板', 時點='收盤', 過去研究='正式規則已用作進門票（>10%）；S33／S20／S29：名單內動能排序都失敗', 狀態='已可做（注意：放進合成分數會改變持股檔數，2016～2021 平均 3.9→9.0 檔）', **rho('RET20')),
 dict(id='NEAR52', 名稱='接近 52 週高', 資料='正式面板', 時點='收盤', 過去研究='S33 不通過（離高點遠的反而最賺）', 狀態='已可做', **rho('NEAR52')),
 dict(id='LIQ', 名稱='20 日平均成交值（規模代理）', 資料='正式面板', 時點='收盤', 過去研究='S12 規模分層', 狀態='已可做（較適合當控制變數）', **rho('LIQ')),
 dict(id='REV_PERSIST', 名稱='營收連續成長／訊號新鮮度', 資料='正式面板（月營收）', 時點='同 SURGE', 過去研究='S20、S109（F3 首次優先≈現行）、S79（SURGE＋6/12 月報酬合成留題庫）', 狀態='已可做；預期與 SURGE 高相關，不算真正分散', 與SURGE預期相關='高'),
 dict(id='FIN_QUALITY', 名稱='財報品質（ROIC、應計、毛利率、應收存貨）', 資料='raw/tsd_extra/fs_xbrl、filing_dates', 時點='季報實際上傳時戳之後', 過去研究='S28、S70、S88、S92、S107 全部不通過（擋掉 2408 類翻身股）', 狀態='已可做，但先驗很差', 與SURGE預期相關='低～負'),
 dict(id='SBL', 名稱='借券賣出餘額變化', 資料='raw/tsd_extra/sbl_twse', 時點='盤後', 過去研究='S91：借券無差別', 狀態='已可做', 與SURGE預期相關='低'),
 dict(id='QFII_PCT', 名稱='外資持股比率變化（逐股）', 資料='待 raw/ext_ownership（S131 收集中）', 時點='盤後（證交所每日）', 過去研究='無（S90 用的是買賣超，不是持股比）', 狀態='等資料', 與SURGE預期相關='低（預期與 FOR20 高相關）'),
 dict(id='INSIDER', 名稱='董監持股／質押比變化、內部人申報轉讓', 資料='待 raw/ext_ownership；本機 agents/insider_public 有部分', 時點='每月 15 日前申報（董監持股）／轉讓事前申報', 過去研究='insider_public（需再查）', 狀態='等資料', 與SURGE預期相關='低'),
 dict(id='SSF_OI', 名稱='個股期貨未平倉／大額交易人', 資料='待 raw/ext_taifex（S130 收集中）', 時點='盤後', 過去研究='無', 狀態='等資料；只涵蓋有個股期的大型股，與 SURGE 股池重疊可能很小', 與SURGE預期相關='低'),
]
B = [
 dict(id='TXMA20_open', 名稱='S119 加權站上 20 日線才持有 TX 多單（隔日開盤成交）', 資料='/home/user/chijiun/tx-flow-trend-backtest/input（TX 2016-10 起）＋integrate_o6 加權', 與SURGE日相關_2016_2021=cc['SURGE']['TXMA20_open'], 過去研究='S119 依規則不通過（開盤版 Sharpe 1.07 < 1.11）；2022 空頭 +1.4%', 狀態='已可做'),
 dict(id='TXMA20_close', 名稱='同上，訊號日 13:45 收盤成交', 資料='同上', 與SURGE日相關_2016_2021=cc['SURGE']['TXMA20_close'], 過去研究='S119 收盤版四項全過（但 15 分鐘延遲的可執行性要確認）', 狀態='已可做'),
 dict(id='E50HEDGE_open', 名稱='0050 含息＋加權跌破 20 日線時放空等名目 TX', 資料='navs_official 0050＋TX', 與SURGE日相關_2016_2021=cc['SURGE']['E50HEDGE_open'], 過去研究='S103 F2 條件避險（衛星層）不及格；此處是獨立部位', 狀態='已可做（相關最低）'),
 dict(id='0050', 名稱='0050 含息', 資料='xq_scripts/site/navs_official.csv.gz', 與SURGE日相關_2016_2021=cc['SURGE']['0050'], 過去研究='基準', 狀態='已可做'),
 dict(id='TXBH', 名稱='TX 買進持有', 資料='同 TX', 與SURGE日相關_2016_2021=cc['SURGE']['TXBH'], 過去研究='S114、S117、S119 基準', 狀態='已可做'),
 dict(id='BOND_GOLD', 名稱='長債 00679B／黃金 00635U', 資料='s120_cross_asset_etf 用過的 ETF 價格', 與SURGE日相關_2016_2021=None, 過去研究='S120：2022 股債雙殺長債無保護', 狀態='已可做（需接進 component_returns）'),
 dict(id='DISPOSAL', 名稱='處置股策略（獨立帳戶）', 資料='agents/disposal_v2 等', 與SURGE日相關_2016_2021=None, 過去研究='S85：處置股 70/30 是近失', 狀態='已可做（需接進 component_returns）'),
 dict(id='US_OVERLAY', 名稱='美股隔夜／費半趨勢當 TX 濾網', 資料='待 raw/ext_usmkt（S129 收集中，目前資料夾是空的）', 與SURGE日相關_2016_2021=None, 過去研究='S129 已改為資料收集', 狀態='等資料'),
 dict(id='TAIFEX_FLOW', 名稱='外資期貨淨未平倉、選擇權 PCR、大額交易人', 資料='待 raw/ext_taifex（S130）', 與SURGE日相關_2016_2021=None, 過去研究='S112、S121 單獨不通過', 狀態='等資料'),
]
(HERE / 'candidates.json').write_text(json.dumps({'A_stock_signals': A, 'B_components': B,
    'note': '相關數字只用 2016-02～2021-12（部位相關 2016-10-06～2021-12-30）；不含任何報酬或績效。'}, ensure_ascii=False, indent=1), encoding='utf-8')
print('ok', len(A), len(B))
