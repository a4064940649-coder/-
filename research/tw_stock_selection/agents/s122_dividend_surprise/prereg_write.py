#!/usr/bin/env python3
"""S122 事前登記（寫在任何策略報酬計算之前）。python3 -I -B prereg_write.py"""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s122lib as L

P = {
 'id': 'S122', 'title': '股利公告驚奇後的波段漂移（個股，持有 20～60 個交易日）', 'written': '2026-12-04',
 'written_before_any_return': True,
 'hypothesis': '官方殖利率表上每股股利大幅調高（相對去年股利）的公司，表更新後 20～60 個交易日扣成本仍有正報酬且贏 0050（Michaely–Thaler–Womack 1995 的股利漂移）。',
 'event': {
  'source': 'raw/tsd_extra 的 per_twse_early、per_twse、per_tpex（官方每日本益比／殖利率表，盤後公布）',
  'implied_dps': '表上每股股利＝殖利率(%，四捨五入到 2 位)×當日收盤÷100',
  'T': '表上每股股利第一天換新的交易日：|今日÷前一日−1| > 容許誤差，且前一日與前 5 日中位數（至少 3 日有值）相差在容許誤差內；'
       '容許誤差＝max(3%, 3×(0.005÷今日殖利率＋0.005÷前一日殖利率))；舊股利 > 0；T 當天是除權息／減資日的不算。',
  'surprise': 'S＝T 日表上每股股利 ÷ 前 5 日中位數 − 1',
  'why_not_dividend_year_column': '上市「股利年度」欄 2017 年中以前是空的；上櫃該欄每年第一個交易日全體翻年。所以用題目允許的第二種定義（殖利率隱含股利的跳升）。見 data_check.json。',
  'excluded': '從沒配息變成有配息（舊股利＝0）不列入。'},
 'universe': '上市櫃普通股（4 碼數字代號、排除 91 開頭）；T 日有成交；T 日（含）往前 20 日平均成交額 ≥ 3,000 萬（至少 15 日有值）。上櫃只從 2015 年起（本機沒有更早的上櫃日 K）。',
 'execution': {
  'entry': 'T+1 開盤買；開盤價 ≥ 漲停價＝買不到，該筆放棄（不追）；T+1 無成交也放棄。',
  'exit': '持有 H 個交易日，第 T+1+H 個交易日開盤賣；開盤價 ≤ 跌停價或無成交＝賣不掉，順延到下一個交易日開盤；之後再無成交（下市）用最後收盤。',
  'limit': '2015-06-01 前 7%，之後 10%；參考價＝前一成交日收盤×除權息因子。',
  'cost': '買：手續費 0.1425%＋滑價 0.1%；賣：手續費 0.1425%＋證交稅 0.3%＋滑價 0.1%。另報滑價每邊 0.2%。',
  'incomplete': '出場日超出資料終點（2026-12-03）的事件不計。'},
 'benchmark': '0050 含息，T 收盤 → 出場日前一日收盤。2015 起官方自建檔；2013～2014 用舊來源接上。',
 'periods': {'train': L.TRAIN, 'valid': L.VALID, 'assign_by': 'T 日'},
 'cells': {k: f"S ≥ +{int(v['S'] * 100)}%、持有 {v['H']} 日" for k, v in L.CELLS.items()},
 'n_cells': 6,
 'selection_rule': '訓練期逐筆「淨報酬 − 同期 0050」的按月（進場年月）叢集 t 最高的一格；同分取持有期短的。不論訓練期好壞都凍結該格並跑一次驗證。',
 'verdict_valid_only': {
  'V1': '逐筆淨報酬平均 > 0 且按月叢集 t ≥ 2',
  'V2': '逐筆淨報酬 − 同期 0050 的平均 > 0',
  'V3': '拿掉淨報酬最高的 5 筆後，逐筆淨報酬平均仍 > 0',
  'V4': '日曆時間組合（等權、最多 20 檔、閒置資金放 0050 並計換手成本）年化與 Sharpe 都高於同期 0050；現金版（閒置報酬 0）同時列出，不入判定',
  'pass': 'V1～V4 全過才算通過'},
 'portfolio': f'最多 {L.MAXPOS} 檔，每筆投入當時淨值的 1/{L.MAXPOS}；同一天訊號多於空位時取 S 最大的（同分取代號小的）；已持有不重複買；滿倉時新訊號放棄。',
 'must_report': ['逐年、逐進場月份', '滑價 0.2% 版', '與 SURGE（E0|W10_70）持股重疊率、日報酬相關', '容量：20 日均成交額的 1%／5%',
                 '描述用（不可選、不入判定）：訓練期 S ≤ −20% 與 |S| < 20% 兩組同樣持有期的結果'],
 'rules': ['驗證期只跑一次', '驗證後不得換格；事後分析另存 results_posthoc.json 並標明不改判定', '不改 SURGE 任何規則', '只用本機資料'],
 'trials': '訓練 6 格＋驗證 1 格',
 'code_sha256': {f: L.sha(HERE / f) for f in ('s122lib.py', 'data_check.py')},
 'data_check_sha256': L.sha(HERE / 'data_check.json'),
}
p = HERE / 'PREREG.json'
p.write_text(json.dumps(P, ensure_ascii=False, indent=1), encoding='utf-8')
(HERE / 'PREREG.sha256').write_text(L.sha(p) + '  PREREG.json\n')
print(L.sha(p))
