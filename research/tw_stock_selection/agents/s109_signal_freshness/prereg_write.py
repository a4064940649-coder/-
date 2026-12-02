#!/usr/bin/env python3
"""S109 事前登記：寫 PREREG.json、PREREG.sha256、code.sha256（看任何變體報酬之前執行；已存在就拒絕）。用法：python3 -I -B prereg_write.py"""
import json, hashlib, datetime
from pathlib import Path
HERE = Path(__file__).resolve().parent
assert not (HERE / 'PREREG.json').exists(), 'PREREG.json 已存在'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
s0 = json.loads((HERE / 'step0.json').read_text()); assert s0['acceptance']['pass']
ds = json.loads((HERE / 'describe.json').read_text())
cnt = s0['variant_counts_shift0_std（只數筆數與持股比例，未算報酬）']
r = lambda x: round(x, 4)
PR = {
 "id": "S109",
 "title": "訊號新鮮度：首次進入季線上 SURGE 前 10 名 vs 連續在榜（S101 第四節 U3 提案）",
 "written_at": datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
 "baseline": "現行正式策略 E0｜W10_70（五個開關全開）：step0.py 已重現 2019 起 48.86%、2015-07 起全期 34.46%、最大回撤 −31.61%、已出場 381 筆、20 條路徑中位數 46.42%，與 xq_scripts/site/navs_official.csv.gz 逐日差 0；"
             "複製訊號 make_signal_f(mode=None) 與 make_signal_s10 的 sig／rank／X／sigrows 相同（A2）；三格都不改 X、sigrows，F3 的 sig 與現行相同（A3）。引擎不改（原 s10lib.simulate_s10）。"
             "2008 起連續引擎（cont2008.py --dry）已重現 S75 v3：V_BRIDGE 23.50%、627 筆、V_MASK 21.53%、539 筆，逐日差 0，複製訊號在該引擎上也相同。",
 "hypothesis": "同樣入選現行名單，首次進榜（上一期不在季線上前 20 名）的後續超額比連續在榜的好；據此只買首次、或首次優先。",
 "economic_logic": "營收公告後漂移在第一次驚奇時反應不足最明顯；連續在榜的股票部分已被定價。只動進場名單／順序，不動出場（S82：大贏家是抱出來的）。",
 "definitions（寫死）": {
  "現行名單 tgt": "訊號列 k：季線上（還原收盤 > 60 日均線）、股池內、SURGE 有值，依 SURGE 前 10 名（o_ma[:10]）中近 20 日漲幅 > 10% 者（與現行完全相同）。",
  "首次": "tgt 中，不在上一個訊號列（同一位移路徑的上一個換股日）季線上 SURGE 前 20 名（prev o_ma[:20]）的股票——含上一期不在季線上、不在股池、SURGE 無值。",
  "連續": "tgt 中，上一個訊號列也在季線上 SURGE 前 20 名的股票。",
  "第一個訊號列": "沒有上一期 → 全部記為首次（只影響 2015-07／2008-01 起跑的第一個月，不在訓練／驗證窗）。驗證期重新起跑時，2021-12 期的分類用 2021-11 期的名單（當時可得）。",
  "code": "s109core.make_signal_f（make_signal_s10 的 E0 部分逐行複製＋分類）＋ 原引擎 s10lib.simulate_s10"
 },
 "cells": {
  "F1": "只買首次：連續且未持有者不列入買進名單，空位照引擎留給 0050（衛星現金掃 0050）；已持有的連續股照現行續抱（X 不變）。",
  "F2": "只買連續：首次者不列入買進名單；其餘同 F1。",
  "F3": "名單不變；買進順序首次在前（依 SURGE），連續在後（rank＝SURGE − 1e6）。只在名額或資金不足時才有差別。"
 },
 "descriptive_before_prereg（不計入試驗；describe.py，訓練窗 2016-02～2021-12，現行策略）": {
  "trade_level_std_path": {g: {k: r(v) for k, v in ds['std_path'][g].items() if isinstance(v, float)} | {'n': ds['std_path'][g]['n']} for g in ('fresh', 'cont', 'all')},
  "trade_level_20paths_median": {g: {k: r(v) for k, v in ds['paths_median'][g].items()} for g in ('fresh', 'cont')},
  "fresh_minus_cont_20paths": {k: dict(median=r(v['median']), npos=v['npos']) for k, v in ds['paths_fresh_minus_cont'].items()},
  "list_level_1m（名單內全部股票，不論是否買到；訊號次日收盤到下一期次日收盤）": {k: ({kk: r(vv) if isinstance(vv, float) else vv for kk, vv in v.items()}) for k, v in ds['list_level_1m'].items()},
  "解讀": "交易層級首次較好（平均對 0050 超額 +6.9% 對 +4.0%，20 條路徑中位數差 +2.6 個百分點、18/20），但中位數差小、大贏家比例首次反而略低；名單層級一個月報酬方向相反（首次 +3.5% 對連續 +7.5%，Welch t −1.45）。描述不一致，先驗弱。"
 },
 "most_likely_failure（事前寫下）": [
  "現行交易 84% 本來就是首次（389 筆中 326 筆）；連續且未持有而新買的只有 63 筆。F1 等於丟掉約 1/6 的交易，全期平均持股比例從 35.0% 降到 28.7%（−6.3 個百分點），年化多半直接變差；R2 會觸發，要比的是同曝險縮放現行。",
  "F2 平均持股比例只剩 11.5%，年化必然大輸，只是反向對照。",
  "F3 與現行幾乎相同（標準路徑 389 筆中只有 2 筆不同），分數近 0，T0 不可能過。",
  "名單內排序類過去全部失敗（S33／S79）；舊主策略 o_hold_buffer_fresh 的『新進優於續抱』是另一套引擎、另一個比較（續抱 vs 新進），不能直接移植。"
 ],
 "constraints": "只做現股多方；不用槓桿、放空、衍生性商品、當沖。",
 "protocol": {
  "train": "全期連續模擬（2015-07 起），取訓練窗 2016-01-30 → 2021-12-30（訊號日 2016-02～2021-12）；20 條路徑＝起始資金 60／80／100／150／200 萬 × 訊號位移 +0～+3 日；嚴成本；一次只跑一格。",
  "selection": "訓練期分數＝變體 − 現行的訓練窗年化差，20 條路徑成對差中位數（個百分點）；分數最高者凍結（同分看 ≥ +0.25 的路徑數，再依 F1、F2、F3 順序）。",
  "T0（S25 原條文）": "分數 ≥ +1 個百分點，且年化差 ≥ +0.25 個百分點的路徑 ≥ 14／20。T0 不過仍凍結分數最高者，驗證期只描述、判定必為不通過。",
  "selected_rule": "T0 通過 → selected＝該格；否則 selected＝「不改」。",
  "train_descriptive": "每格另報：持股比例差、對同曝險縮放現行（λ＝格 ÷ 現行 訓練窗平均持股比例）的成對差、訓練窗前 5% 交易占損益比例與滾動一年 SR<0 比例的成對差。不參與選格。",
  "freeze": "寫 FROZEN.json＋sha256。不換格。",
  "validation": "重新起跑（只留營收月份 ≥ 2021-12 的進場訊號；起始資金按現行 2021-12-30 淨值縮放）× 20 條路徑；驗證窗 2021-12-30 → 2026-10-22；只跑一次（results.json 已存在就拒絕）。",
  "verdict": {
   "V1（S25 原條文）": "驗證窗年化差 > 0 的路徑 ≥ 15／20",
   "V2（S25 原條文）": "配對差中位數 ≥ +2 個百分點",
   "V3（S25 原條文）": "禁買「現行與凍結格各自（重新起跑主跑）最賺 5 筆期間」的聯集後，配對差中位數 > 0",
   "V4（S25 原條文）": "兩段空頭（2022；2024-07～2025-04）段內最大回撤配對差中位數都不深於 −2 個百分點",
   "S25_pass": "selected≠不改 且 T0 且 V1～V4 全過",
   "R2（必要條件，沿用 S100／S102）現行線性縮放到同曝險": "觸發：2015-07 起全期連續標準路徑，凍結格與現行的日平均持股比例相差超過 3 個百分點。觸發時必須：驗證窗每條路徑的「凍結格 − 現行縮放版（λ＝凍結格 ÷ 現行 平均持股比例；每日 λ×現行＋(1−λ)×0050 含息，不計成本）」年化差中位數 > 0 且 ≥ 15／20 為正。未觸發視為通過但照報。",
   "overall": "S25_pass 且 R2 → 「通過（僅為候選）」；其餘一律不通過、不改正式策略。通過也只是候選：需另一位研究員獨立重算，是否採用由產品擁有者決定。"
  }
 },
 "descriptive（不參與判定）": {
  "cont2008": "凍結格放進 S75 v3 連續引擎（2008-01-02～2026-10-22，V_BRIDGE 與 V_MASK）：全期、2008～2015H1、2015H2～2018、2019 起年化與最大回撤的 20 條路徑成對差；標準路徑逐年、2011／2012／2013／2019 對 0050；現行與凍結格的首次／連續交易逐筆統計。2008～2015 未用於選格，但已被多題看過，不算乾淨。",
  "concentration": "逐筆前 5% 交易占全部交易損益（含期末未出場；S99／S101 口徑）：訓練窗 20 條路徑、2015-07 起標準路徑、驗證窗重新起跑主跑與 20 條路徑、2008 起 V_BRIDGE。",
  "rolling_sr": "滾動 252 日 SR < 0 的比例（S101 第 7 項口徑），同上口徑。",
  "others": "驗證段逐年、成本加倍、首次／連續分組交易（報酬、對 0050 超額）、全期連續 2019 起 20 條路徑。"
 },
 "seen_before_prereg": {
  "note": "登記前看過：現行基準數字；各格（標準路徑）部位數、平均持股比例、與現行不同的進場筆數（不含報酬）；train.py --dry 的筆數與持股比例；validate.py --dry0（凍結格＝現行，差全為 0）與 --dry（不印不存）；cont2008.py --dry（只驗基準）；"
          "以及 describe.py 的訓練窗描述（現行策略交易依首次／連續分組的報酬，見上）。沒有看過任何變體（F1～F3）的報酬、淨值或損益；沒有看過驗證窗任何分組數字。",
  "current": {k: s0['std'][k] for k in ('avg_stockfrac', 'avg_stockfrac_train', 'avg_stockfrac_valid', 'n_all')},
  "list_counts": s0['list_counts（名單檔數，不含報酬）'],
  "variant_counts_std_path": cnt
 },
 "predictions（事前預測）": [
  "F1：訓練期原始分數為負（約 −1～−4 個百分點，曝險少 5.5 個百分點）；對縮放現行約 −1～+1.5。T0 通過機率 < 5%。",
  "F2：分數約 −10 個百分點以下（曝險只剩約 9%）。",
  "F3：分數絕對值 < 0.2 個百分點。最可能被凍結的是 F3（因為另外兩格大概率為負），但 T0 必不過。",
  "集中度：F1 拿掉的連續交易多半小賺小賠，前 5% 占比可能小幅上升；滾動一年 SR<0 比例變動 < 2 個百分點。",
  "整體通過機率 < 3%。"
 ],
 "dedup": "S101 U3（本題來源）；S33／S79（名單內排序類，全部失敗）；舊主策略 o_hold_buffer_fresh（新進 vs 續抱，另一引擎）、o_rev_freshness_attention（關注度 × 換股時點，另一引擎）；S102 U1（上一期前 10 名遞補，與本題的「連續」定義相關但方向相反）。",
 "limitations_known_upfront": [
  "驗證期 2022-01～2026-10 已被 S20～S108 幾十題用過，不是乾淨的樣本外。",
  "20 條路徑高度相關，不是 20 個獨立樣本。",
  "連續組樣本小（訓練窗標準路徑 29 筆）。",
  "R2 的縮放對照不計額外成本、每日再平衡，偏向對照組。",
  "描述在登記前就看過訓練窗的分組報酬；選格本來就用訓練窗，但這讓訓練期結果更不具獨立性。"
 ],
 "data_snooping": {"added": 3, "cumulative_after": "約 4,052（4,049＋3；N 以研究中心彙總為準）", "note": "F1、F2、F3 全部計入；describe.py 只描述現行策略，不計；縮放對照、2008 連續引擎不選格，不另計。"},
 "resources": "單行程、峰值記憶體約 1.4～1.9GB（≤ 3GB）、python3 -I -B、不連外網；暫存 scratchpad/s109/（用完刪）。"
}
(HERE / 'PREREG.json').write_text(json.dumps(PR, ensure_ascii=False, indent=1))
h = sha(HERE / 'PREREG.json')
(HERE / 'PREREG.sha256').write_text(f"{h}  PREREG.json\n")
files = ['s109core.py', 's109lib.py', 'step0.py', 'describe.py', 'train.py', 'validate.py', 'cont2008.py', 'prereg_write.py']
(HERE / 'code.sha256').write_text(''.join(f"{sha(HERE / f)} {f}\n" for f in files))
print('PREREG', h)
print((HERE / 'code.sha256').read_text())
