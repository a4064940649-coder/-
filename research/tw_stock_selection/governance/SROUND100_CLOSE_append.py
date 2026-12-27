#!/usr/bin/env python3
"""S-ROUND100 結案列（獨立複核補計 N_upper ＋32）。待稽核部核過、總監記准許入帳的決策列後才入。
用法（在 governance 下，python3 -I -B）：SROUND100_CLOSE_append.py plan            只印全文，不寫檔
                                      SROUND100_CLOSE_append.py append D-xxx  D-xxx 為准許入帳的決策列；帳尾仍是序 460、N 6,892、N_upper 16,170，且結果檔雜湊相符才追加；
                                      其後照 GOV03_OPS_NOTE 跑 gov03_freeze.py 與 verify"""
import hashlib, json, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gov03_registry as GR  # noqa: E402

TAIL, N0, NU0, UP = ('460', 'S-ROUND100'), 6892, 16170, 32
FILES = {'agents/s_round100/PREREG.txt': '23e339f35dbbf55e4ecac4e57485f3de7ac5de34528cb4061ee7057be03018d9',
         'agents/s_round100/results.json': 'd71c76b17a1dd02d9aabe61977b7c4f5f53cf0672de4008f17e6072dc9bac282',
         'agents/indep_verify/s_round100/my_numbers.json': '5c7e57aa377c08fc1472c48723b67f275b224737c7e9da251d19586933f45234'}


def row(dec):
    return dict(題目代號='S-ROUND100-CLOSE', 日期='2026-12-27', 家族='F03_SURGE_SIZING', 家族名稱='SURGE 部位與資金配置',
        事前登記='是（同序 460）', PREREG_sha256=FILES['agents/s_round100/PREREG.txt'], 計入試驗數=0, 實跑格數=32,
        來源檔=('agents/s_round100/results.json（d71c76b17a1d…，commit 4222c6a0d）；agents/indep_verify/s_round100/my_numbers.json（5c7e57aa377c…，commit 8f039cbcd）；'
                f'agents/mon_gov07c/MON_SROUND100_CHECK.txt 第二十一～二十三節（295a26273ea3…，commit c970010f6）；DECISIONS D-470～D-475、{dec}'),
        結論=('結案列：S-ROUND100（買進股數湊成 100 股的倍數；8 種湊法 × 帳戶滾大、固定規模 × 2018-12-28、2015-07-01 起跑，對照可買零股、精確到 1 股）。'
              '在已看過的期間未被否證；差距在界線內、上限最高的一種是：四捨五入到最近的 100 股，股價上限 500 元（訊號日收盤價，等於也可；四捨五入成 0 股時照原股數）。'
              '在界線內的有 3 種：四捨五入 ≤200 元、≤500 元、進位 ≤500 元；進位 ≤500 元依登記第七節第 2 點不採用（同類較低的上限 ≤100 元先不過）。'
              '建議的一種與對照組的差，四個情形裡最差的一個（百分點）：年化中位數 −0.13、回撤中位數 −0.39、最差一條回撤 −0.23、單檔最大權重 ＋1.43；界線依序為 −1.0、−1.0、−2.0、＋3.0。'
              '不在界線內的 5 種都只差在固定規模的單檔最大權重：進位 ≤100 元 ＋3.39、≤200 元 ＋3.03、≤300 元 ＋3.05、多買不超過一成 ＋3.06（這四種只有 2015 起跑不過），進位無上限 ＋41.93（兩個起跑日都不過）。'
              '用語：進位 ≤100～300 元只能寫「沒有通過事先定的界線」，不能寫「會虧很多」；湊整的報酬稍高不能寫成優點。'
              '限制：期間全屬已看過，不得寫成「證明湊整沒有影響」；結果是起始本金 80～120 萬的情形；兩支引擎出自同一套舊程式，相符不能排除共用資料或引擎的問題。'
              '兩邊 32 格四項數字的差只有計算誤差，過不過與建議相同。獨立複核第一次執行存檔出錯、未完成，沒有留下數字，依 D-475 重跑一次；是同一批格，不另計。'
              '不改策略規則、下單表與確認題（仍照原股數）；自己下單時要不要湊，由產品擁有者決定（D-470 ⑧、D-471）。'),
        MON稽核='是（MON_SROUND100_CHECK.txt 第二十三節）', 保存序列數估=0, 序列覆蓋='無（只存各路徑的摘要數字；程式可重跑）', 序列檔='',
        對帳備註=(f'N +0（{N0:,}→{N0:,}）；N_upper：{NU0:,}→{NU0 + UP:,}（獨立複核盲算 32 格，沒有一格是 20 條路徑全部逐位相同，照 D-427 ③ 從嚴計滿；策略端 32 格已在序 460 計入）'))


def main(argv):
    cmd = argv[0] if argv else 'plan'
    if cmd == 'plan':
        print(json.dumps(row('〔准許入帳的決策列〕'), ensure_ascii=False, indent=1)); return
    if cmd != 'append' or len(argv) != 2 or not re.fullmatch(r'D-\d{3}', argv[1]): raise SystemExit(__doc__)
    dec = [s for s in (HERE / 'DECISIONS.md').read_text(encoding='utf8').splitlines() if f'| {argv[1]} |' in s]
    if len(dec) != 1 or 'S-ROUND100' not in dec[0] or '入帳' not in dec[0] or int(argv[1][2:]) <= 475: raise SystemExit(f'拒絕：{argv[1]} 不是本題准許入帳的決策列')
    for p, h in FILES.items():
        if hashlib.sha256((HERE.parent / p).read_bytes()).hexdigest() != h: raise SystemExit(f'拒絕：{p} 雜湊不符')
    last, _ = GR.last_row()
    if (last['序'], last['題目代號']) != TAIL or int(last['累計N']) != N0: raise SystemExit(f'拒絕：帳尾是序 {last["序"]} {last["題目代號"]}')
    if NU0 not in (GR.tail().values() if isinstance(GR.tail(), dict) else GR.tail()): raise SystemExit(f'拒絕：帳尾 N_upper 不是 {NU0}：{GR.tail()}')
    print(GR.append_rows([row(argv[1])]))


if __name__ == '__main__':
    main(sys.argv[1:])
