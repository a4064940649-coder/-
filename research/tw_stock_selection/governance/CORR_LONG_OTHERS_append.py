#!/usr/bin/env python3
"""LONG-S38、S51、S8、S57 未計試驗數更正列（D-427 ③）。只在稽核部核過差異後入帳。
用法（在 governance 下，python3 -I -B）：CORR_LONG_OTHERS_append.py plan    只印四列全文，不寫檔
                                      CORR_LONG_OTHERS_append.py append  帳尾仍是序 455、N 6,860、N_upper 16,056 才追加；其後照 GOV03_OPS_NOTE 跑 gov03_freeze.py 與 verify"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gov03_registry as GR  # noqa: E402

TAIL, N0, NU0 = ('455', 'CORR-LONG-S20'), 6860, 16056
F2, F3, F5 = ('F02_SURGE_EXIT', 'SURGE 出場規則'), ('F03_SURGE_SIZING', 'SURGE 部位與資金配置'), ('F05_REGIME_OVERLAY', '市場環境減碼層')
COMMON = ('依 MT_SUPPLEMENT v3 戊.0、戊.1、戊.2 (b)、戊.4 (c) 與路徑組條文 (2)；20 條判定路徑已含在原登記格數內，逐位相同的序列不計；'
          '監控員為驗算而另跑、與已計序列不逐位相同者從嚴計入（D-427 ③）；現行格的執行假設變體不計。原登記格數不回減。'
          '數字為存檔與程式可核的下界，沒有留檔的執行無法計入。')
T = [  # 題號, 原序, 家族, 增量, 逐項與已扣
    ('S38', 227, F3, 33, '15 個非現行格 × 成本 ×2、v2 共 30，扣個股 50%、60%、80% 且其餘全放 0050 的三格 × 2＝6（序 452 已計），剩 24；參照混合指數 75／50／25 共 3；'
     '監控員改算這三個指數（每日拉回比例、不計拉回成本）共 6。揭露：若監控員對參照指數的改算視為驗算不計，本列為 27、四題合計為 76，不採。'),
    ('S51', 228, F3, 21, '現行格禁買重跑 1（D-417）；凍結格重新起跑 1；1,000 萬容量 3 格 × 位移 4 種 12；監控員加試 7（凍結格成本 ×1.10、×1.25、×1.50、滑價 0.5%、零股加價 5；'
     '禁買名單改用報酬率排名，凍結格 1、現行格 1）。已扣重複：三個候選的成本 ×2、v2 共 6（序 452 已計）；凍結格禁買重跑 1（序 402 已計）。'),
    ('S8', 225, F5, 7, '5 格 × 成本 ×2、v2 共 10，扣 3。已扣重複：S60 兩條（即 LONG-S38 個股 60%、其餘全放 0050，序 452 已計）；C08 成本 ×2 一條（與現行格成本 ×2 逐日相同，不是新序列）。'),
    ('S57', 224, F2, 21, '5 格 × 成本 ×2、v2、V_MASK 共 15；verify_orig.py 自 2015-07 重新起跑且結果不同 6（5 格加 D_MA）。已扣或不計：D_MA 主口徑與三種敏感度（即 LONG-S10 的 DMA60，序 454 已計）；'
     '現行格 V_MASK（序 449 已計）；現行格重新起跑屬執行假設。'),
]


def rows():
    nu, R = NU0, []
    for t, seq, (f, fn), u, txt in T:
        a, nu = nu, nu + u
        R.append(dict(題目代號=f'CORR-LONG-{t}', 日期='2026-12-26', 家族=f, 家族名稱=fn, 事前登記='不適用（更正列）', PREREG_sha256='', 計入試驗數=0, 實跑格數=0,
            來源檔=(f'agents/mon_gov07c/MON_LONG_OTHERS_TRIALS.txt（5576716a20da…，commit 8753d6c2）；governance/CORR_LONG_OTHERS_DRAFT.txt；'
                    f'agents/indep_verify/long_corr_20261225/LONG_OTHERS_SPOTCHECK.md（commit b62ce2ce，初稿，數字以稽核部核定為準）；agents/long_{t.lower()}/；DECISIONS D-403、D-417、D-427'),
            結論=f'更正列：序 {seq} LONG-{t} 補計判定路徑組以外、帳本未計的變體，正式 N ＋0、N_upper ＋{u}（稽核部核定；D-427 ③）。逐項：{txt}{COMMON}',
            MON稽核='是（MON_LONG_OTHERS_TRIALS.txt）', 保存序列數估=0, 序列覆蓋='不適用', 序列檔='',
            對帳備註=f'N +0（{N0:,}→{N0:,}）；N_upper：{a:,}→{nu:,}（CORR-LONG-{t} 補計 {u}；D-427 ③）'))
    assert nu == NU0 + 82
    return R, nu


def main(cmd):
    R, nu = rows()
    if cmd == 'plan':
        print(json.dumps(R, ensure_ascii=False, indent=1)); return
    if cmd != 'append': raise SystemExit(__doc__)
    last, _ = GR.last_row()
    if (last['序'], last['題目代號']) != TAIL or int(last['累計N']) != N0: raise SystemExit(f'拒絕：帳尾是序 {last["序"]} {last["題目代號"]}')
    if NU0 not in (GR.tail().values() if isinstance(GR.tail(), dict) else GR.tail()): raise SystemExit(f'拒絕：帳尾 N_upper 不是 {NU0}：{GR.tail()}')
    print(GR.append_rows(R), nu)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'plan')
