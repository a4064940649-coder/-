#!/usr/bin/env python3
"""S127 步驟 2：事前登記（寫在任何策略報酬計算之前）。"""
import json, hashlib, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s127lib as L
p = dict(
    id='S127', title='庫藏股董事會決議公告後買進（個股波段，抱 20～60 個交易日）', written='2026-12-04（在任何 S127 策略報酬計算之前；此前只跑過 data_check.py，它不計算報酬）',
    hypothesis='公司董事會決議買回庫藏股後 20～60 個交易日，該股扣成本後報酬為正，且高於同一天買進同股池任一檔的平均（不是只因為大跌後小型股整體反彈）。',
    prior_look='idea02_candidates／prescreen.py 的 N03 用舊主旨規則看過上市 2016-01～2020-10（持有 10／20／40 日）：40 日每筆 +11.17%、對同池等權只有 +0.72%（t 0.48）。'
               '所以訓練期裡 2016～2019 是「已被初篩看過」；2011～2015 與 2020-11 以後沒有人看過本題報酬。2020-01～2020-10 也被初篩看過，本題當緩衝不用。',
    data=dict(events='data/meta/treasury_buyback.csv（上市）＋ data/mops/news 主旨給公告時間；規則見 data_check.json.rules', scope='只做上市（正式面板）', code_sha256={k: L.sha(L.HERE / k) for k in ('s127lib.py', 'data_check.py')},
              data_check_sha256=L.sha(L.HERE / 'data_check.json'), events_sha256=L.sha(L.HERE / 'events.csv.gz')),
    split=dict(train=L.TRAIN, valid=L.VALID, by='公告日', note='驗證期只跑一次、只跑凍結的一格；出場日超出面板尾（2026-10-22）的交易不計入逐筆統計（組合模擬仍會持有到面板尾）。'),
    execution=dict(entry='嚴格晚於公告日的第一個交易日開盤買；該日開盤 ≥ 漲停價或無成交＝買不到，放棄（不追）', exit='進場後第 H 個交易日開盤賣；該日開盤 ≤ 跌停價或無成交＝賣不掉，順延到下一個可賣的開盤；下市用最後收盤',
                   dedup=f'同公司 {L.DEDUP} 個交易日內只取第一則', pool=f'進場前一交易日收盤 20 日均成交額 ≥ {L.POOL_V20:.0f} 元',
                   cost=dict(buy=L.BUY, sell=L.SELL, slip_main_per_side=L.SLIP_MAIN, slip_alt_per_side=L.SLIP_ALT, note='主結果用滑價每邊 0.3%；0.1% 只是另報')),
    cells={k: dict(H=v['H'], filter='公告前 20 日（進場前一日還原收盤對 20 個交易日前）跌幅 > 10%' if v['drop'] else '全部事件') for k, v in L.CELLS.items()},
    n_cells=6,
    freeze_rule='訓練期 6 格中，n ≥ 60 且「對同日同股池等權超額」月叢集 t 最高的一格凍結（這是本題關鍵指標）。即使訓練期沒有一格過關也照樣凍結最高者、驗證只跑一次。',
    benchmarks=dict(e50='0050 含息，進場日開盤 → 名目出場日開盤，不扣成本（本機 0050 只有 2015 起，訓練期 2011～2014 沒有這一欄）',
                    pool_ew='同日同股池等權：成分＝進場前一交易日收盤時符合股池條件的全部上市股（不前視），進場日開盤等權買、名目出場日開盤賣（買進持有、不再平衡），不扣成本。'
                            '判定用「策略扣成本 − 基準不扣成本」（偏嚴）；另報基準也扣同樣成本的版本（只供參考、不影響判定）。'),
    verdict=dict(period='驗證期、凍結格、滑價每邊 0.3%', all_must_pass=[
        'J1 每筆淨報酬平均 > 0 且月叢集 t ≥ 2',
        'J2 對 0050 超額平均 > 0',
        'J3 對同日同股池等權超額平均 > 0 且月叢集 t ≥ 2（關鍵）',
        'J4 拿掉淨報酬最高的 5 筆後，每筆淨報酬平均仍 > 0',
        f'J5 日曆時間組合（最多 {L.NSLOT} 檔、每檔進場時佔當時淨值 1/{L.NSLOT}、閒置資金放 0050 含息、0050 進出也扣成本、名額滿了就放棄新事件）年化報酬 > 0050 且 Sharpe > 0050'],
        rule='五項全過才算通過；任何一項不過＝不通過。驗證後不得換格、不得改規則；事後分析另存 posthoc 欄並標明不改判定。'),
    must_report=['與 SURGE（navs_official_v2 的 E0|W10_70）：持股重疊、日報酬相關', 'SURGE 兩段空頭（2022 全年；2024-07-01～2025-04-30）本策略組合、0050、SURGE 的報酬與回撤', '容量（事件股 20 日均成交額分布）', '滑價 0.1% 版本', '逐年'],
    trial_count='訓練 6 格＋驗證 1 格')
s = json.dumps(p, ensure_ascii=False, indent=1)
open(L.HERE / 'PREREG.json', 'w').write(s)
h = hashlib.sha256(s.encode()).hexdigest()
open(L.HERE / 'PREREG.sha256', 'w').write(h + '  PREREG.json\n'); print(h)
