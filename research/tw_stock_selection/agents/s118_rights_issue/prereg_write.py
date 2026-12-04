#!/usr/bin/env python3
"""S118 事前登記：寫 PREREG.json（任何策略報酬計算之前）＋ sha256。"""
import json, hashlib, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s118lib as L

H = L.HERE
code_sha = {f: hashlib.sha256((H / f).read_bytes()).hexdigest() for f in ('s118lib.py', 'build_events.py', 'prereg_write.py')}
data_sha = {'events_classified.csv.gz': hashlib.sha256((H / 'events_classified.csv.gz').read_bytes()).hexdigest(),
            'data_check.json': hashlib.sha256((H / 'data_check.json').read_bytes()).hexdigest()}
P = dict(
    id='S118', title='現金增資（原股東認購）除權前買、除權前一日收盤賣', written='2026-12-04',
    origin='idea01_candidates/REPORT.txt 第 5 名（I11）；依據 o_issuance_avoid 事後描述「現增除權前 [−10,−1] +1.14%（月叢集 t 3.40，n 284）」。',
    seen_period=dict(
        what_was_seen='o_issuance_avoid 只在挑選期看過現增除權窗：上市公司、金管會現增生效後第一個 flag 1/2 日當除權日、CAR 窗結束在 2019-04-30 以前（約 2006-04～2019-03）。'
                      '驗證期（2019-05～2026-10）只算了收文日與 CB 窗，沒有算除權窗（oos.py 無 exr）；上櫃從未研究。idea01 未初篩 I11。',
        treated_as_seen='2019-04-30（含）以前的所有除權事件 → 本研究的訓練期（上市 2015-04～2019-04 已看過；上櫃同期間沒看過，但一律放訓練）。',
        unseen='2019-05-01 以後的上市與上櫃除權事件 → 驗證期，只跑一次。這是乾淨的樣本外（對除權窗而言）。'),
    data=dict(events='data_check.json 與 events_classified.csv.gz（分類規則見 data_check.rules；只用 cls＝RIGHTS）',
              prices='raw/tsd_extra/daily（上市＋上櫃未還原 OHLC；還原因子＝TWT49U／上櫃除權息參考價＋減資／面額變更）',
              note_history='日 K 從 2015-01-05 起，所以訓練期從除權日 2015-04-01 起（要 60 日均量與季線）；2014 年事件不用。'),
    timing='進場日 e＝除權日前第 k 個交易日（市場行事曆）。MOPS 第一則「現金增資認股基準日」公告日必須早於 e 的日曆日（不論時間），否則該事件不交易（不延後）。'
           '認購價用金管會申報暫定價（生效日早於除權日；G4/G6 另要求有此價格）。data_check.timing：公告到除權日中位數 12 個交易日、10 分位 11 日。',
    universe='cls＝RIGHTS（含「權息」）；四碼普通股、排除 91 開頭；進場前一日原始收盤 ≥ 10、前 60 日平均成交金額 ≥ 1,000 萬；e 前至少 61 個交易日的資料；除權日當天有交易；e 與除權日之間無停牌缺日。',
    execution=dict(entry='e 開盤買；開盤 ≥ 漲停價（參考價＝前一日收盤×當日除權息因子）＝買不到，不交易。',
                   exit='除權前一日（x−1）收盤賣（不參與認購，持有到除權前一日收盤）。x−1 收盤 ≤ 跌停價或註記跌停＝賣不掉 → 除權日起逐日開盤賣（跌停開盤再順延），此時拿不到認股權價值（以除權前因子換算）、權息事件的息值也不計（保守）。',
                   diagnostic_exit='另報（不參與判定）：除權日開盤賣（拿不到認股權價值）。',
                   returns='持有期間其他除權息、減資用還原因子（含息）；出場日為除權前一日，所以本事件的認股權價值本來就不在報酬內。'),
    costs=dict(commission='0.1425%×0.28（買賣各）', tax='0.3%（賣）', slippage='每邊 0.3%＋半個跳動點', e50_switch='組合中 0050 換出換回一次扣 %.4f%%（手續費兩邊＋ETF 稅 0.1%%＋滑價每邊 0.1%%）' % (L.E50_SWITCH * 100)),
    cells={k: v['text'] for k, v in L.CELLS.items()},
    n_cells=6,
    train=dict(period=list(L.TRAIN), select_rule='訓練期每格逐筆淨報酬；在 n ≥ 40 的格中取「月叢集 t」最大者（同分取 k 小者）。不論訓練期結果好壞都凍結一格跑驗證。'),
    valid=dict(period=list(L.VALID), run_once=True),
    t_definition='逐筆淨報酬平均的 t，標準誤用進場月份叢集（CR，G/(G−1) 修正）。',
    judgment=dict(all_must_pass=True, rules=[
        'J1 驗證期每筆扣成本後平均淨報酬 > 0',
        'J2 驗證期月叢集 t ≥ 2',
        'J3 拿掉逐筆淨報酬最高 5 筆後平均 > 0',
        'J4 組合（資金 5 份，平時持 0050 含息，事件佔 1 份；同時 > 5 筆時先到先得）2019-05-01～2026-11-20 年化報酬 > 0050，或 Sharpe > 0050']),
    must_report=['每年事件數（全部 RIGHTS、合格、成交）', '容量（進場前 60 日均成交金額；以 5% 均量估單筆與每年可投入金額）', '與 SURGE 名單重疊（事件持有期間 SURGE 是否持有同一檔）與日報酬相關（組合超額 vs SURGE 日報酬）',
                 '分市場、除權日開盤賣的診斷版、相對 0050 同期超額'],
    code_sha256=code_sha, data_sha256=data_sha)
txt = json.dumps(P, ensure_ascii=False, indent=1)
(H / 'PREREG.json').write_text(txt, encoding='utf-8')
sha = hashlib.sha256(txt.encode('utf-8')).hexdigest()
(H / 'PREREG.sha256').write_text(sha + '  PREREG.json\n')
print(sha)
