#!/usr/bin/env python3
"""S125 事前登記：寫 PREREG.json＋PREREG.sha256＋code.sha256。寫完才跑訓練。"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s125lib as L

P = {
 'id': 'S125', 'title': '集保股權分散表：股東人數減／大戶持股比增 獨立選股（週一開盤進，抱 2～8 週）', 'written': '2026-12-04',
 'written_before': '寫於任何策略報酬計算之前；之前只跑過 data_check.py（資料結構、日曆、股池檔數，沒有報酬）。',
 'starting_point': 'idea02_candidates/FINDINGS.md 第五節【N08 草案】。與草案的差異：股池改為任務指定的「上市櫃普通股、20 日均成交額 ≥ 3,000 萬」（草案是成交值前 500 大）；'
                   '格子改為 3 個合併格（抱 2／4／8 週）＋人數單獨、大戶單獨、單週變化各 1 格（草案是回看 1／4 週 × 抱 2／4／8 週，全用合併訊號）；判定改用任務指定的 5 條。',
 'hypothesis': '最近 4 週股東人數減少、且 400 張以上大戶持股比上升的股票（籌碼集中），未來 2～8 週報酬高於同股池等權，且組合贏 0050 含息。',
 'data': {'tdcc': 'raw/tsd_extra/tdcc_summary（holders、pct_ge400、shares_total）', 'prices': 'raw/tsd_extra/daily（上市＋上櫃未還原日 K）＋除權息／減資／面額變更參考價',
          'benchmark_0050': 'raw/e50_tr_official/etf_0050_tr.csv（含息，收盤對收盤）',
          'data_limit': '集保資料 2019-06-28 起才連續（data_check.json）；任務指定訓練期 2017-07～2021-12，實際可用 2019-07 起。'},
 'timing': {'rule': '集保資料日 d → 假設資料日次日（通常週六）公布 → 進場日＝d 之後第一個週一（含）起的第一個交易日開盤。',
            'signal_inputs': '只用資料日 ≤ d 的集保資料；股池／流動性只用 ≤ d 的最後一個交易日收盤前的日 K。',
            'holiday': '連假：順延到第一個交易日；兩份資料對到同一個進場日時只用較新的一份；缺週（上游沒收到）＝那週不換批、原批多抱一週。',
            'saturday_data': '資料日為週六（補班日）的週，公布可能晚於週一開盤；主結果照排，另報「全部延後一個交易日進場」的穩健性（不計入判定）。',
            'lookback': 'L 週前＝資料日 ≤ d − 7L 天的最新一筆，間隔 > 7L＋10 天視為無訊號。'},
 'universe': '上市櫃普通股（代號 4 碼、1～9 開頭、排除 91 開頭）；訊號日有成交；近 20 個交易日平均成交額 ≥ 3,000 萬（至少 15 日有成交）；本週與 L 週前都有集保資料；'
             '|集保庫存股數 L 週變化| ≤ 2%（排除股本變動造成的機械變化——S93 的教訓）。',
 'signals': {'dH': '股東人數 L 週變化率', 'dB': 'pct_ge400（400 張以上占比）L 週變化（百分點）',
             'A': 'dH < 0，dH 最小的前 20 檔', 'B': 'dB > 0，dB 最大的前 20 檔',
             'C': 'dH < 0 且 dB > 0；分數＝股池內 −dH 百分位與 dB 百分位平均；前 20 檔', 'tie': '同分以代號由小到大',
             'why_400_not_1000': '草案用 400 張；1,000 張版本不佔格子、不測。'},
 'cells': L.CELLS, 'n_cells': len(L.CELLS), 'top_n': L.TOPN,
 'portfolio': 'H 個分批，每資料週換一批；每批資金均分 20 份，買不到（開盤漲停或無開盤價）或名單不足的份額留現金；到期在進場日開盤全額賣出再買新名單（重複名單也照算成本）。'
              '賣出日開盤跌停或無成交→順延；連續 60 個交易日無成交→視為下市、以最後市值 5 折認列。現金不計息。',
 'costs': {'buy': '0.1425%', 'sell': '0.1425%＋0.3%', 'slippage_main': '每邊 0.3%', 'slippage_alt': '每邊 0.1%（另報）', 'double': '手續費、稅、滑價全部 ×2'},
 'split': {'train_eval': L.TRAIN, 'train_data_loaded_to': L.TRAIN_DATA_END, 'valid_eval': L.VALID,
           'valid_warm_start': '驗證期組合由連續模擬切出（2021 年底已持有的批次帶入 2022，訊號全在訓練期內），不是從現金重新建倉。',
           'train_note': '訓練評估窗 2019-10-01 起（8 批都建倉完成之後），只有 27 個月。'},
 'selection_rule': '訓練期對「同股池等權」的月報酬差 t 值最高的格子＝主格；同值取 G2。選定後寫 FROZEN.json＋sha256，驗證只跑一次、不換格。',
 'train_stop_rule': '若訓練期 6 格對同股池等權的月 t 全部 < 1，本題預先判定「不通過」；驗證仍照主格跑一次留紀錄，但不論結果都不改判。',
 'benchmarks': {'e50': '0050 含息，日收盤對收盤，同一評估窗，不扣成本',
                'pool_ew': '同股池等權：同一資料週的股池（同一個 L）全部成分、同樣 H 個分批、同樣開盤進出與漲跌停處理、不扣成本。成分在訊號日決定，無前視。'},
 'verdict_rules_validation': {
   'J1': '主格（滑價 0.3%）驗證期年化 ≥ 0050 含息年化，且 Sharpe（無風險利率 0）≥ 0050 的 Sharpe',
   'J2': '對同股池等權：年化差 > 0，且月報酬差的 t（每月一個觀察值）≥ 2',
   'J3': '拿掉驗證期進場的逐筆淨報酬最高 5 筆（改留現金重跑）後，年化 > 0 且仍 > 同股池等權年化',
   'J4': '成本加倍後年化仍 ≥ 0050 含息年化',
   'J0': '訓練期未觸發 train_stop_rule',
   'pass': 'J0～J4 全過＝通過；任一不過＝不通過。'},
 'must_report_not_gating': ['滑價 0.1% 版', '延後一個交易日進場版', '其餘 5 格的驗證期數字（描述，不得換格）', '分年', '買不到／賣不掉／下市筆數、週轉率',
                            '與 SURGE（xq_scripts/site/navs_official.csv.gz 的 E0|W10_70；持股用 official_nav/out_v2/trades_E0.csv）：持股重疊率、日報酬相關、'
                            'SURGE 兩段空頭（2022 全年、2024-07-01～2025-04-30）表現、SURGE 50%＋本策略 50%（每日再平衡）、容量（部位 ≤ 20 日均額 5% 的資金上限）'],
 'posthoc_policy': '驗證後任何追加分析另存 results_posthoc.json 並標明不改判定。',
 'snooping_count': '本題 6 格；訓練期看 6 格、驗證期主格 1 次（其餘 5 格描述）。',
}
p = L.HERE / 'PREREG.json'
p.write_text(json.dumps(P, ensure_ascii=False, indent=1), encoding='utf-8')
(L.HERE / 'PREREG.sha256').write_text(f'{L.sha(p)}  PREREG.json\n')
(L.HERE / 'code.sha256').write_text(''.join(f'{L.sha(L.HERE / f)}  {f}\n' for f in ('s125lib.py', 'data_check.py', 'prereg_write.py', 'train.py', 'validate.py')))
print(L.sha(p))
