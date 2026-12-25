#!/usr/bin/env python3
"""〔r2，2026-12-25：還沒定版，要等產品擁有者回覆資金頁第二題；選「乙」時「只是買貴」的處理要跟著改〕
B3 計算輔助（資料組，2026-12-25；P5）。只照 STEPS_2027-01-13.md（332480fb41ca…）第一部分「09:30 左右」的算式算，不改算式、不下單、不讀帳戶檔。
用法（金額單位：元；全部用命令列給，沒有預設值）：
  python3 -I -B b3_calc.py --buy 今天買進成交金額合計 --buy-fee 買進手續費 --sell-net 今天已成交賣出實得 --cash 交割帳戶現在現金 \
        [--pending-odd 還掛著的零股買單委託價×股數合計] [--prepaid 處置股已預收扣走的錢] [--bid 0050整股買進報價] [--hold 手上0050股數]
算式：
  缺口 ＝ 買進成交金額合計（含還掛著的零股買單委託金額）＋ 買進手續費 － 已成交賣出實得 －（現金 ＋ 處置股已預收的錢）
  缺口 ≤ 0：不用做任何事。缺口 ＞ 0：賣 0050，股數 ＝（缺口 ＋ 40）÷（0050 整股買進報價 × 0.997），無條件進位到整數股；
  滿 1,000 股的部分送整股單，其餘送盤中零股單。
結束碼：0 算好；1 輸入錯；3 缺口比手上 0050 還多（當天聯絡工程，最晚 1/15 上午前補錢）。"""
import argparse, math, sys


def calc(buy, buy_fee, sell_net, cash, pending_odd=0.0, prepaid=0.0, bid=None, hold=None):
    gap = buy + pending_odd + buy_fee - sell_net - (cash + prepaid)
    out = dict(缺口=round(gap, 2))
    if gap <= 0:
        out['要做什麼'] = '缺口 ≤ 0：不用做任何事'
        return out, 0
    if not bid or bid <= 0:
        raise ValueError('缺口 > 0，要給 --bid（0050 整股買進報價）')
    sh = math.ceil((gap + 40) / (bid * 0.997))
    out.update(賣0050股數=sh, 整股張數=sh // 1000, 零股股數=sh % 1000,
               要做什麼='賣 0050 %d 股：整股 %d 張＋零股 %d 股；限價、ROD，13:00 前成交；賣完、零股都有結果後再算一次' % (sh, sh // 1000, sh % 1000))
    if hold is not None and sh > hold:
        out['要做什麼'] = '缺口比手上的 0050 還多（要 %d 股、手上 %d 股）：當天聯絡工程；最晚 1/15 上午扣款前補錢' % (sh, hold)
        return out, 3
    return out, 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ('buy', 'buy-fee', 'sell-net', 'cash'):
        ap.add_argument('--' + k, type=float, required=True)
    ap.add_argument('--pending-odd', type=float, default=0.0); ap.add_argument('--prepaid', type=float, default=0.0)
    ap.add_argument('--bid', type=float); ap.add_argument('--hold', type=int)
    try:
        a = ap.parse_args()
        if min(a.buy, a.buy_fee, a.sell_net, a.cash, a.pending_odd, a.prepaid) < 0: raise ValueError('金額不可為負')
        out, rc = calc(a.buy, a.buy_fee, a.sell_net, a.cash, a.pending_odd, a.prepaid, a.bid, a.hold)
    except (ValueError, SystemExit) as e:
        if isinstance(e, SystemExit) and e.code == 0: raise
        print('輸入錯誤：%s' % e); sys.exit(1)
    for k, v in out.items(): print('%s：%s' % (k, v))
    sys.exit(rc)


if __name__ == '__main__':
    main()
