#!/usr/bin/env python3
"""IDEA-02 資料盤點 → data_inventory.json。只讀本機；git 一律 GIT_NO_LAZY_FETCH=1（不觸發補抓）。python3 -I -B build_inventory.py"""
import json, os, subprocess
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent.parent; RAW = ROOT / 'raw'
m = json.load(open(RAW / 'tsd_extra' / 'manifest.json'))
tsd = {k: dict(first=v.get('first_key'), last=v.get('last_key'), rows=v.get('rows'), columns=list(v.get('columns', {}).keys()),
               note=(v.get('description') or '')[:160]) for k, v in m['datasets'].items()}
# blobless 封存：哪些路徑的內容真的在本機
repo = RAW / 'jb7k6295r7-bot_tw-stock-data'; env = dict(os.environ, GIT_NO_LAZY_FETCH='1')
loc = set(l.split()[0] for l in subprocess.run(['git', '-C', str(repo), 'cat-file', '--batch-all-objects', '--batch-check', '--unordered'],
          capture_output=True, text=True, env=env).stdout.split('\n') if ' blob ' in l)
tree = subprocess.run(['git', '-C', str(repo), 'ls-tree', '-r', 'HEAD'], capture_output=True, text=True, env=env).stdout.strip().split('\n')
cnt = {}
for l in tree:
    meta, path = l.split('\t'); sha = meta.split()[2]
    if not path.startswith('data/'): continue
    pp = path.split('/'); k = '/'.join(pp[:3]) if len(pp) > 3 else '/'.join(pp[:2])
    c = cnt.setdefault(k, [0, 0]); c[0 if sha in loc else 1] += 1
blob = dict(local_complete=sorted(k for k, v in cnt.items() if v[1] == 0),
            not_local_would_need_fetch={k: v[1] for k, v in sorted(cnt.items()) if v[0] == 0},
            partially_local={k: dict(local=v[0], missing=v[1]) for k, v in sorted(cnt.items()) if v[0] and v[1]})
inv = dict(id='IDEA-02', written_at='2026-12-04', method='tsd_extra 取自 manifest.json；其他表實際打開讀欄位與日期範圍（只讀）；blobless 倉庫用 GIT_NO_LAZY_FETCH=1 比對本機物件，沒有觸發任何補抓。',
 raw_tsd_extra=tsd,
 raw_other={
  'raw/twt49u': '上市除權息計算結果表 2014-01-16～2026-11-20；欄位 date、code、prev_close、ref_price、value、type（息／權／權息）；沒有公告日',
  'raw/twse_reduce': '上市減資／面額變更恢復買賣參考價 2015-08 起；date、code、prev_close、ref_price、reason',
  'raw/e50_tr_official': '0050 含息還原序列 2015-01-05 起（date、adj）',
  'raw/pre2015': 'asoul 上市日資料 2007～2015H1（只有上市）',
  'raw/rev_deadline_exceptions': '營收申報期限例外',
  'raw/official_snapshots': '2026-11 起的官方月營收／除權息快照（核對用）',
  'data_panel/panel': '主面板（adj、open、high、close_raw、ret、value、flag、src）',
  'data_panel/scr_extra/daytrade_5y.csv.gz': '當沖量與當沖比 2020-10-12～2026-10-08（date、code、dt_vol、dt_ratio）；2016～2019 沒有',
  'data_panel/scr_extra/etf.csv.gz': 'ETF 日 K 2025-09～2026-10（短）', 'data_panel/scr_extra/etf0050_w.csv': '0050 成分權重單一快照 2026-09-25'},
 blobless_archive_jb7k=dict(path='raw/jb7k6295r7-bot_tw-stock-data', warning='blob:none 部分複製；讀沒下載過的檔會讓 git 自動連線補抓。本次全程 GIT_NO_LAZY_FETCH=1，未補抓。', **blob,
  useful_but_not_local=['data/mops/news（重大訊息 1998 起，30 檔）', 'data/meta/insider_predeclare（內部人事前申報轉讓）', 'data/meta/insider_holding、insider_monthly', 'data/meta/foreign_holding（外資持股 2004 起）',
                        'data/meta/seo_cb_events、placement_detail、takeover_events', 'data/meta/attention.csv、disposal.csv（注意／處置）', 'data/meta/tw50、ndc_signal、market_turnover', 'data/early/*（2015 前法人、融資、本益比、日 K）— 多數已轉存 raw/tsd_extra/*_early']),
 derived_in_agents={
  'agents/o_cb_board_runup/mops_titles.parquet': '上市公司重大訊息主旨＋時分秒 2011-01-01～2020-10-17，288,310 則，約 800～930 檔／年（code、name、d、tm、title、date）；2020-10 之後與上櫃沒有',
  'agents/s118_rights_issue/mops_news_rights_bonus.csv.gz': '重大訊息中「現增／盈餘轉增資」相關主旨 2003-01～2026-12（15,791 則，含時間）；只有這一類',
  'agents/o_issuance_avoid/fsc_cases_all.csv、events.csv': '金管會募資案件（現增、CB）2003 起：受理日、生效日（5,876 筆事件）',
  'agents/o_disposal_list_pit_audit_pkl18/data/DISP_OFFICIAL_v2.csv': '處置股官方名單 2002-12～2026-10（公告日、起訖、條件、第幾次）',
  'agents/etf_rebalance/events.csv': '臺灣50／高股息 ETF 成分調整事件 2015-09 起 306 筆（公告日、生效日）',
  'agents/o_v7_listing_exec_engine/listing_master.csv': '上市掛牌日、轉上市日、下市日（1,257 檔）',
  'agents/o_pit_margin_qfii_inventory2/raw/yh_tej_margin_2005_2024.parquet': '融資融券逐股 2005-01～2024-04（第三方轉存）',
  'agents/o_pit_margin_qfii_inventory2/raw/joeyc_mi_index_4digit_2014_2026.parquet': '上市收盤與成交值 2014～2026-11',
  'agents/o_sbl_foreign_level/raw/vf_twse_foreign.parquet': '外資持股比 2025-10～2026-10（短）',
  'agents/o_concentration_regime/raw/inst_5y.csv.gz': '法人買賣超 2021-10～2026-10（已被 tsd_extra 取代）',
  'agents/o_open_impact_calib/raw/tw5m_*.parquet、o_disposal_d0_exec_close/raw/yahoo5m_daily_features.parquet': '5 分 K 衍生的每日特徵 2024-02～2026-04',
  'agents/o_rev_event_clock_ts/data/firstseen_hist.csv': '月營收逐檔首次可見時間（2019 起覆蓋不全）',
  'agents/o_forward_infra_live/raw/screener/data/extras/oddlot_hist.csv.gz': '盤中零股 2026-07～12（不可動，只列出）'},
 sibling_repos={
  '/home/user/chijiun/tx-flow-trend-backtest/input/all_contracts.csv': 'TX 各月合約日 K 2016-10-05～2026-10-05（date、contract、open、high、low、close；無成交量、無未平倉）',
  '/home/user/chijiun/tx-flow-trend-backtest/input/institutional.csv': '期交所三大法人期貨交易與未平倉 2018-06-05～2026-10',
  '/home/user/jonatw/finlab-txd/data/raw/taiex_twii.csv': '加權指數 OHLC 1999-01-05～2026-10',
  '/home/user/jonatw/finlab-txd/data/raw/taifex_pcr.csv': '台指選擇權 PCR（未平倉比）2010-01-04 起；沒有逐履約價、沒有隱含波動',
  '/home/user/jonatw/finlab-txd/data/raw/etf_0050、etf_0056、etf_00631L、move.csv': 'ETF 還原價、MOVE 指數',
  '/home/user/voidful/tw_stocker/data': '1,214 檔 5 分 K，2024-02-15～2026-04-01（Yahoo 來源；2016～2021 沒有）',
  '/home/user/a607ernie/ptt-stock-data': 'PTT 股板文章（forum_gurus 已用）',
  '/home/user/leochen0727/tdcc-weekly-report/output': '集保週報、期權指標（僅 2026 近月）'},
 answers_to_brief={
  '三大法人': '逐股 2012-05（上市）／2015-01（上櫃）～2026-12-03，含自營商自行買賣與避險拆分；全市場金額 2004-04 起',
  '融資券': '逐股上市 2015-01 起（第三方 2005 起）、上櫃 2007-07 起；全市場 2004-02 起；含停資停券註記',
  '借券': '借券賣出餘額與當日賣出／還券 逐股 2015-01～2026-12-03（上市、上櫃）',
  '集保': '股權分散週資料 2017-07-21～2026-11-27（15 級距＋彙總）',
  '當沖': '只有 2020-10-12～2026-10-08；初篩期 2016～2021 幾乎不能用',
  '處置': '官方名單 2002-12～2026-10', '注意股': '本機沒有獨立名單（只在重大訊息主旨中有「達注意交易資訊標準」1,349 則，2016～2020-10）；上游 data/meta/attention.csv 不在本機',
  '公告主旨': '上市 2011-01～2020-10（o_cb_board_runup）；之後與上櫃要從既有上游倉庫補（不在本機）',
  '財報': 'fs_xbrl 2013～2026Q3（合約負債 2018Q1 起）、bs_hist 2015Q1 起、rd_hist 2013Q1 起、財報上傳時戳 filing_dates 2013 起',
  '月營收': '原檔首見版／修訂版快照 2015-01 起（revenue_raw），2003～2014 在上游 early（不在本機 blob，已有研究轉存）',
  '5 分 K': '2024-02～2026-04，1,214 檔', '期貨選擇權': 'TX 日 K 2016-10 起、法人未平倉 2018-06 起、PCR 2010 起；無個股期、無選擇權逐筆、無權證歷史'},
 not_available_locally=['ETF 淨值／折溢價', '可轉債價格', '美股與 ADR 日資料', '股東會日、董監改選、股利董事會決議日的完整 PIT 表', '內部人申報轉讓與持股（上游有、本機無 blob）', '外資持股比長歷史（同上）',
                        '2020-10 以後與上櫃的重大訊息主旨', '2016～2019 當沖資料', '2024 以前的盤中資料', '個股期貨、權證、選擇權隱含波動'])
json.dump(inv, open(HERE / 'data_inventory.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(len(tsd), blob['local_complete'], len(blob['not_local_would_need_fetch']), blob['partially_local'])
