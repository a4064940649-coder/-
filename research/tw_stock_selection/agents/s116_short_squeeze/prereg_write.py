#!/usr/bin/env python3
"""寫 PREREG.json／PREREG.sha256（在任何報酬計算之前執行）。python3 -I -B prereg_write.py"""
import json, hashlib, sys
from pathlib import Path
H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import s116lib as L

P = dict(
    id='S116', title='融券強制回補軋空：停券前做多高券資比股（事前可得時點版）', written='2026-12-04',
    origin='idea01_candidates I01 初篩：實際 D0 前 10 日收盤進、D0 收盤出、券資比 ≥20%，2016～2021 455 筆，每筆淨 +1.03%、月叢集 t 3.12（成本 0.785%、對流動股等權）。',
    honest_note=('初篩已經看過整個訓練期 2016～2021（含 D−5／D−10／D−15 與券資比門檻的結果），所以訓練期不是乾淨的樣本內選擇，'
                 '只用來在事前定好的 6 格中按事前定好的規則凍結一格；真正的檢驗只有 2022-01～2026-10 驗證期（初篩沒有用到，'
                 '只有初篩「回補後 10 日」的少數尾端天數可能碰到 2022-01 前幾天）。格子刻意包住初篩看到的範圍（L 7～13、券資比 10%／20%），'
                 '並用「鄰格平均 t」選格，不直接挑初篩最好的 L=10／20% 當唯一候選。'),
    timing=('進場不使用實際停券日（本機無法證明停券預告在進場前已公開）。D0_hat＝去年同股 4 日 X 區段首日 +364 天（data_check 只依預測誤差選定）；'
            '進場 E＝D0_hat−L 開盤；券資比、融券餘額、20 日均成交值用 E−1 盤後資料；出場只在看到 X 註記（s* 盤後）後於 s*+1（最後回補日）收盤，'
            '或 D0_hat+10 時間停損。詳見 data_check.json。'),
    rules=L.__doc__,
    fixed=dict(proxy_days=L.PROXY_DAYS, stale_window=L.STALE, time_stop=L.TIME_STOP, min_short_balance_lots=L.MIN_SB, min_adv20=L.MIN_ADV,
               portfolio_cap=L.CAP, same_stock_no_overlap=True),
    cells={k: f"L={v['L']}（D0_hat 前 {v['L']} 個交易日開盤進）、券資比 ≥ {int(v['thr']*100)}%" for k, v in L.CELLS.items()},
    cost=dict(commission='0.1425%×0.28 買賣各一次', tax='0.3%（賣）', slippage='每邊 0.3%＋半個跳動點',
              limit='進場開盤 ≥ 漲停價＝買不到（不交易）；收盤賣出日收盤 ≤ 跌停價或無成交＝賣不掉，順延下一交易日開盤（開盤 ≤ 跌停再順延）'),
    periods=dict(train=f'進場日 {L.TRAIN[0]}～{L.TRAIN[1]}', valid=f'進場日 {L.VALID[0]}～{L.VALID[1]}（只跑一次）'),
    metric=('逐筆淨超額 exn＝扣成本報酬 −0050 含息報酬（E−1 收盤→出場日收盤）。逐筆淨報酬 net 也報。'
            't_month＝同一進場月的 exn 先平均，再對月份做 t；t_year＝按進場年平均再對年做 t。'),
    selection_rule=('訓練期：每格算 t_month；鄰格平均分數＝該格與其鄰格（同門檻相鄰 L、同 L 另一門檻）t_month 的平均；取分數最高者凍結（同分取筆數較多者）。'
                    '凍結格訓練期 mean exn ≤ 0 或 t_month < 1 → 仍凍結並跑驗證，但先記為「訓練期即不及格」。'),
    decision_rule=dict(
        all_required=['驗證期逐筆淨超額平均 > 0',
                      't_month ≥ 2 或 t_year ≥ 2',
                      '拿掉 exn 最高 5 筆後平均仍 > 0',
                      '組合（每檔 ≤20%，其餘放 0050 或現金）：放 0050 版年化 > 0050 年化，或放 0050 版／現金版 Sharpe > 0050 Sharpe（任一）'],
        verdict='四項全過＝通過（可列入候選，仍需獨立複製與前瞻追蹤）；任一不過＝不通過。'),
    extra_reports=['已知實際 D0 的參考版（D0−L 開盤進、D0+1 收盤出；不列入判定）', '其餘 5 格的驗證期數字（描述用，不改變判定）',
                   '與 SURGE（official_nav/out_v2/trades_E0.csv、navs E0|W10_70）持股日重疊比例、日報酬相關（含減 0050 後）',
                   '每年事件數、容量（進場前 20 日均成交值、進場日成交值）'],
    trials='+6 格（另 1 個參考版不列入判定）',
)
txt = json.dumps(P, ensure_ascii=False, indent=1)
(H / 'PREREG.json').write_text(txt, encoding='utf-8')
code = {f: L.sha(H / f) for f in ('s116lib.py', 'data_check.py', 'prereg_write.py')}
(H / 'PREREG.sha256').write_text(hashlib.sha256(txt.encode()).hexdigest() + '  PREREG.json\n' +
                                 ''.join(f'{v}  {k}\n' for k, v in code.items()))
print((H / 'PREREG.sha256').read_text())
