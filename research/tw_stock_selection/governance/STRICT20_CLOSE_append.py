#!/usr/bin/env python3
"""STRICT20-SENS 結案列（獨立複核補計 N_upper ＋31）。待稽核部核過、總監記准許入帳的決策列後才入。
用法（在 governance 下，python3 -I -B）：
  STRICT20_CLOSE_append.py plan <入帳日 YYYY-MM-DD>          只印全文，不寫檔
  STRICT20_CLOSE_append.py append <D-xxx> <入帳日 YYYY-MM-DD>  以下全部相符才追加：帳尾仍是序 462、N 6,892、N_upper 16,232；計畫、程式、兩邊結果檔雜湊；
      決策列只有一列、提到 STRICT20-SENS 與入帳、編號大於 D-532；台北 2027-01-15 00:00 以前；帳上沒有同代號。其後照 GOV03_OPS_NOTE 跑 gov03_freeze.py 與 verify。"""
import datetime as dt, hashlib, json, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gov03_registry as GR  # noqa: E402

TASK, TAIL, N0, NU0, UP = 'STRICT20-SENS-CLOSE', ('462', 'STRICT20-SENS'), 6892, 16232, 31
FREEZE = dt.datetime(2027, 1, 14, 16, 0, tzinfo=dt.timezone.utc)      # 台北 2027-01-15 00:00（D-495 ①）
FILES = {'agents/strict20_sens/PLAN.md': 'f5d14192ce0a', 'agents/strict20_sens/strict20.py': 'e537253a44ba',
         'agents/strict20_sens/out/results.json': '48ab600e924a', 'agents/strict20_sens/out/navs.csv.gz': 'e0a32350cc01',
         'agents/strict20_sens/out/trades.csv.gz': '342dd1e2cd09', 'agents/indep_verify/strict20/result.json': 'ef74cec5487b'}
PLANSHA = 'f5d14192ce0ada422a596ddbada6d216309ae17e1a15b1af649d15012a7c9892'


def stop(m):
    raise SystemExit('拒絕：' + m)


def row(dec, day):
    return dict(題目代號=TASK, 日期=day, 家族='F17_SURGE_DATA_ENGINE', 家族名稱='SURGE 資料／引擎版本', 事前登記='是（同序 462）', PREREG_sha256=PLANSHA, 計入試驗數=0, 實跑格數=31,
        來源檔=('agents/strict20_sens/out/results.json（48ab600e924a…，commit a0c9b40ed）；agents/indep_verify/strict20/result.json（ef74cec5487b…）；'
                f'agents/mon_gov07c/MON_STRICT20_RESULT_CHECK.txt（75af091e77ea…，commit 66f98493a）；DECISIONS D-531、D-532、{dec}'),
        結論=('結案列：STRICT20-SENS（20 年主要帳戶三項敏感度，2006-10-20～2026-10-22）。只描述，沒有判定；不改規則，主要數字不換。'
              '主要帳戶（不變）：年化 23.82%、最大回撤 −51.69%；0050 年化 14.53%。'
              '(1) 資金 5 種 × 出名單日晚 0～3 天共 20 條：年化最低 21.32%、中位數 22.90%、最高 23.83%；最大回撤 −49.72%～−55.91%；20 條都贏 0050。**主要數字在 20 條裡排第 2 高，引用時一定要並列中位數與範圍。**'
              '(2) 名單不變、固定晚下單（5 種資金年化中位數相減）：晚 1 天每年少 1.82 個百分點（各資金少 1.22～1.93）；晚 2 天少 2.55（各少 2.06～2.86）。底倉規則和近年版的 3.7、6.3 不同，不得直接比。'
              '(3) 不買最賺的 5 筆（只算已出場的；期末還沒賣的不算）：年化 22.60%，每年少 1.22 個百分點；期末少 17.9%；最大回撤不變。5 筆都在 2025-09 以後進場，量到的是近年集中，不是 20 年平均。'
              '和事前預期不符 4 處，照實記：路徑中位數 22.90%（預期 23.0%～23.8%，較差）；路徑最低 21.32%（預期約 21.5%，較差）；最大回撤最淺 −49.72%（預期 −50%，略好）；不買最賺 5 筆的期末少 17.9%（預期少兩到四成，略好）。'
              '20 條都贏 0050 不等於通過嚴格檢定：它們幾乎是同一套名單、同一段歷史。'
              '獨立複核 31 條逐條相符，最大差約 2e-14 個百分點（標準 0.05）。偏離（D-532）：獨立複核於 2026-12-31 約 20:00 執行，早於 D-531 ② 所寫的 2027-01-01～01-03，原因在總監派工沒有寫起跑日；登記列早於他起跑，不重跑。'
              '獨立的範圍：每月名單與帳戶模擬由另一人自己寫程式重算；股價面板、漲跌停、股池與 SURGE 分數兩邊用同一支 replib.py 算；他起跑前並用真實資料把每月名單、用假資料把帳戶模擬和該引擎比對過，相同才跑。所以相符只證明程式沒有寫錯，不是對資料層或規則本身的獨立驗證。'),
        MON稽核='是（MON_STRICT20_RESULT_CHECK.txt）', 保存序列數估=31, 序列覆蓋='完整（31 條每日淨值，含主跑；另存交易明細）', 序列檔='agents/strict20_sens/out/navs.csv.gz',
        對帳備註=(f'N +0（{N0:,} 不變）；N_upper：{NU0:,}→{NU0 + UP:,}（獨立複核另跑 31 條，主跑最大相對差約 2e-16，不是逐位相同，其餘各條沒有逐位相同的證據，照 D-427 ③ 從嚴計滿 31，前例序 461；'
                  '策略端新序列 30 條已在序 462 計入，主跑與已計序列逐位相同不計；稽核部只用兩邊輸出重算，沒有另跑）'))


def main(a):
    ok = lambda d: re.fullmatch(r'202[67]-\d\d-\d\d', d)
    if len(a) == 2 and a[0] == 'plan' and ok(a[1]):
        print(json.dumps(row('〔准許入帳的決策列〕', a[1]), ensure_ascii=False, indent=1)); return
    if len(a) != 3 or a[0] != 'append' or not re.fullmatch(r'D-\d{3,4}', a[1]) or not ok(a[2]): raise SystemExit(__doc__)
    if dt.datetime.now(dt.timezone.utc) >= FREEZE: stop('帳本已凍結（D-495）')
    dec = [s for s in (HERE / 'DECISIONS.md').read_text(encoding='utf-8').split('\n') if f'| {a[1]} |' in s and 'OWNER-APPROVAL' not in s]
    if len(dec) != 1 or 'STRICT20-SENS' not in dec[0] or '入帳' not in dec[0] or int(a[1][2:]) <= 532: stop(f'{a[1]} 不是本題准許入帳的決策列')
    for p, h in FILES.items():
        f = HERE.parent / p
        if not f.is_file() or not hashlib.sha256(f.read_bytes()).hexdigest().startswith(h): stop(f'{p} 不在或雜湊不符')
    if f',{TASK},' in (HERE / 'trial_registry.csv').read_text(encoding='utf-8'): stop('帳上已有這一列')
    last, _ = GR.last_row(); T = GR.tail()
    if (last['序'], last['題目代號']) != TAIL or int(last['累計N']) != N0: stop(f'帳尾是序 {last["序"]} {last["題目代號"]}')
    if NU0 not in (T.values() if isinstance(T, dict) else T): stop(f'帳尾 N_upper 不是 {NU0}：{T}')
    print(GR.append_rows([row(a[1], a[2])]))


if __name__ == '__main__':
    main(sys.argv[1:])
