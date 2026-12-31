#!/usr/bin/env python3
"""STRICT20-SENS 登記列（20 年主要帳戶三項敏感度；D-528 ⑤）。擬稿：稽核部核過程式、總監記准跑列之後才可入帳，入帳後才可開跑。
用法（在 governance 下，python3 -I -B）：
  STRICT20_append.py plan   <准跑決策列 D-xxx> <strict20.py 定版 sha256 全長> <稽核部核程式的 commit> <入帳日 YYYY-MM-DD>   只印全文，不寫檔
  STRICT20_append.py append （同上四項）   以下全部相符才追加：帳尾仍是序 461、N 6,892、N_upper 16,202；計畫與程式雜湊；決策列存在且提到 STRICT20-SENS；
                                          台北 2027-01-15 00:00 以前；帳上沒有同代號。其後照 GOV03_OPS_NOTE 跑 gov03_freeze.py 與 verify。"""
import datetime as dt, hashlib, json, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gov03_registry as GR  # noqa: E402

TASK, TAIL, N0, NU0, ADDU = 'STRICT20-SENS', ('461', 'S-ROUND100-CLOSE'), 6892, 16202, 30
PLAN, PLANSHA = 'agents/strict20_sens/PLAN.md', 'f5d14192ce0ada422a596ddbada6d216309ae17e1a15b1af649d15012a7c9892'
CODE = 'agents/strict20_sens/strict20.py'
FREEZE = dt.datetime(2027, 1, 14, 16, 0, tzinfo=dt.timezone.utc)      # 台北 2027-01-15 00:00（D-495 ①）


def stop(m):
    raise SystemExit('拒絕：' + m)


def row(dec, code, commit, day):
    return dict(題目代號=TASK, 日期=day, 家族='F17_SURGE_DATA_ENGINE', 家族名稱='SURGE 資料／引擎版本',
        事前登記='是（agents/strict20_sens/PLAN.md r5 定版先於執行，commit 444dc5770；只描述、無判定）', PREREG_sha256=PLANSHA, 計入試驗數=0, 實跑格數=0,
        來源檔=(f'{PLAN}（commit 444dc5770）；{CODE}（{code[:12]}…）；agents/mon_gov07c/MON_STRICT20_SENS_PLAN_CHECK.txt（commit 213ea301c；核程式 commit {commit}）；'
                f'主跑出處 REP-S154C（序 370）；DECISIONS D-528 ⑤、{dec}'),
        結論=('登記列（已登記、未執行）：20 年主要帳戶（2006-10-20～2026-10-22 嚴格版）補三項敏感度，只描述，不判定、不選規則、不換主要數字：'
              '(1) 資金 60／80／100／150／200 萬 × 出名單日晚 0～3 天共 20 條路徑；(2) 名單不變、固定晚 1、2 天下單 × 5 種資金共 10 條；(3) 不買最賺的 5 筆 1 條。'
              '(1) 只報整組的範圍、中位數與贏 0050 的條數，分開列位移或互相比較即改計正式 N（MT_SUPPLEMENT_v3_PATHSET 戊.1-單位 (f)(3)）；任何一項用於選擇，同一次比較的全部變體改計正式 N（戊.6）。'
              '不是盲測：事前已看過 2006-01 開張版與近年版的同類結果。實跑格數與獨立複核的補計，於結案列記。結論＝待'),
        MON稽核='是（計畫與試驗數：MON_STRICT20_SENS_PLAN_CHECK.txt 第五節；程式已核）；結果待核', 保存序列數估=0, 序列覆蓋='無（登記時尚未執行）', 序列檔='',
        對帳備註=(f'N +0（{N0:,} 不變）；N_upper：{NU0:,}→{NU0 + ADDU:,}（路徑 20 扣主跑 1〔序 367 已計〕＝19；固定晚下單 2 × 5＝10；不買最賺 5 筆 1；'
                  '戊.1 (a)(b)(g)、戊.1-單位 (f)(2)，D-403 ①；獨立複核若不是逐位相同另在結案列補計，最多 31，D-427 ③）'))


def main(a):
    if len(a) != 5 or a[0] not in ('plan', 'append'): raise SystemExit(__doc__)
    cmd, dec, code, commit, day = a
    if not (re.fullmatch(r'D-\d{3,4}', dec) and re.fullmatch(r'[0-9a-f]{64}', code) and re.fullmatch(r'[0-9a-f]{7,40}', commit) and re.fullmatch(r'202[67]-\d\d-\d\d', day)): stop('四項參數格式不符')
    R = row(dec, code, commit, day)
    if cmd == 'plan':
        print(json.dumps(R, ensure_ascii=False, indent=1)); return
    sha = lambda p: hashlib.sha256((HERE.parent / p).read_bytes()).hexdigest()
    if dt.datetime.now(dt.timezone.utc) >= FREEZE: stop('帳本已凍結（D-495）')
    if sha(PLAN) != PLANSHA: stop('計畫雜湊不符')
    if sha(CODE) != code: stop('程式雜湊不符')
    if not [x for x in (HERE / 'DECISIONS.md').read_text(encoding='utf-8').split('\n') if f'| {dec} |' in x and TASK in x]: stop(f'DECISIONS 沒有提到 {TASK} 的 {dec}')
    if f',{TASK},' in (HERE / 'trial_registry.csv').read_text(encoding='utf-8'): stop('帳上已有這一列')
    last, _ = GR.last_row(); T = GR.tail()
    if (last['序'], last['題目代號']) != TAIL or int(last['累計N']) != N0: stop(f'帳尾是序 {last["序"]} {last["題目代號"]}')
    if NU0 not in (T.values() if isinstance(T, dict) else T): stop(f'帳尾 N_upper 不是 {NU0}：{T}')
    print(GR.append_rows([R]))


if __name__ == '__main__':
    main(sys.argv[1:])
