#!/usr/bin/env python3
"""S-ROUND100 登記列（D-470、D-471；准許入帳 D-472）。擬列見 SROUND100_TRIALS.txt 第六節。
用法（在 governance 下，python3 -I -B）：SROUND100_append.py plan    只印全文，不寫檔
                                      SROUND100_append.py append  帳尾仍是序 459、N 6,860、N_upper 16,138，且登記檔與意見檔雜湊相符才追加；其後照 GOV03_OPS_NOTE 跑 gov03_freeze.py 與 verify"""
import hashlib, json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gov03_registry as GR  # noqa: E402

TAIL, N0, NU0, ADD = ('459', 'CORR-LONG-S57'), 6860, 16138, 32
REGSHA = '23e339f35dbbf55e4ecac4e57485f3de7ac5de34528cb4061ee7057be03018d9'
ROW = dict(題目代號='S-ROUND100', 日期='2026-12-27', 家族='F03_SURGE_SIZING', 家族名稱='SURGE 部位與資金配置',
    事前登記='是（agents/s_round100/PREREG.txt 定版先於任何湊法的報酬，commit f1b532816）', PREREG_sha256=REGSHA, 計入試驗數=ADD, 實跑格數=0,
    來源檔=('agents/s_round100/PREREG.txt（commit f1b532816）；governance/SROUND100_TRIALS.txt（ed5b83b08786…，commit 1e359a202）；'
            'agents/mon_gov07c/MON_SROUND100_CHECK.txt 第十三、十四、十六節（602f4e0360da…，commit d7536fafc）；引擎與對照組出處 S108、R109；DECISIONS D-470、D-471、D-472'),
    結論=('登記列（已登記、未執行）：買進股數湊成 100 股倍數的 8 種湊法（進位，股價上限 100／200／300／500 元與無上限；四捨五入到最近的 100 股，上限 200／500 元；'
          '多買不超過原股數一成才進位），對照可買零股、精確到 1 股。結果用來決定要不要改下單做法，所以 8 種 × 兩種規模（帳戶滾大、固定規模）× 兩個起跑日（2018-12-28、2015-07-01）'
          '全計正式 N 32；四者都在界線內才算在界線內（D-471）。20 條判定路徑合計 1。期間全屬已用過，只當否證閘門（MT_SUPPLEMENT 甲.3 (a)），結論只能寫「在已看過的期間未被否證」。'
          '湊整屬產品擁有者的下單容許範圍，不是策略規則變更。實跑格數與獨立複核的補計，於結案列記。結論＝待'),
    MON稽核='是（計數與登記：MON_SROUND100_CHECK.txt 第十三、十四、十六節）；結果待核', 保存序列數估=0, 序列覆蓋='無（登記時尚未執行）', 序列檔='',
    對帳備註=(f'N +{ADD}（{N0:,}→{N0 + ADD:,}）；N_upper：{NU0:,}→{NU0 + ADD:,}（8 種 × 兩種規模 × 兩個起跑日＝32，皆正式；'
              '戊.1-單位 (a)(b)(d)、戊.6 (a)(b)(c)；獨立複核另在結案列補計，最多 32）'))


def main(cmd):
    if cmd == 'plan':
        print(json.dumps(ROW, ensure_ascii=False, indent=1)); return
    if cmd != 'append': raise SystemExit(__doc__)
    sha = lambda p: hashlib.sha256((HERE.parent / p).read_bytes()).hexdigest()
    if sha('agents/s_round100/PREREG.txt') != REGSHA or not sha('governance/SROUND100_TRIALS.txt').startswith('ed5b83b08786'): raise SystemExit('拒絕：登記檔或意見檔雜湊不符')
    last, _ = GR.last_row()
    if (last['序'], last['題目代號']) != TAIL or int(last['累計N']) != N0: raise SystemExit(f'拒絕：帳尾是序 {last["序"]} {last["題目代號"]}')
    if NU0 not in (GR.tail().values() if isinstance(GR.tail(), dict) else GR.tail()): raise SystemExit(f'拒絕：帳尾 N_upper 不是 {NU0}：{GR.tail()}')
    print(GR.append_rows([ROW]))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'plan')
