#!/usr/bin/env python3
"""1/13 處置提示演練用的假資料產生器（資料組，2026-12-25；演練計畫見 ../DRILL_PLAN_GUIDE_DISP_20261225.md）。
只寫到命令列給的暫存資料夾（必須不存在）；不讀、不拷貝任何正式帳戶資料夾（state/owner）或網站資料夾（site/data）。
所有代號用 X 開頭的假代號（X9901～X9904，不會和真的股票代號撞到；2026-12-25 稽核部指出 9902、9904、9905 是真的上市股票，已換掉；只有 0050 用真代號，因為 make_guide 以它判斷底倉），金額、股數都是自編的整數。
用法：python3 -I -B make_fake_owner.py <暫存資料夾>
產生：<暫存>/case1～case5/{data/status.json, data/preview.json, owner/account.json, owner/holdings.csv, owner/orders/owner_orders_2027-01.json}
  case1 名單已出、還沒到下單日（今天 2027-01-12 晚上；有正式下單表）
  case2 下單日當天（今天 2027-01-13；有正式下單表）
  case3 訊號日白天（今天 2027-01-12；還沒有正式下單表）
  case4 平常等待日（今天 2026-12-28；沒有下單表）
  case5 下單日但沒有下單表（今天 2027-01-13；orders 資料夾是空的）
  case6（owner_orders.py 演練模式）：只產生假帳戶檔，空手（holdings.csv 只有表頭）、現金自編，因為它要用真日 K 算價，假代號會查不到價；見演練計畫。"""
import json, os, sys

SIG, EXE = '2027-01-12', '2027-01-13'
NEXT_SIG, NEXT_EXE = '2027-02-11', '2027-02-12'   # 只供顯示；假日期不影響判斷


def status(today, this_sig, this_exe):
    return {'rows': [{'今天': today, '本月訊號日': this_sig, '本月執行日': this_exe,
                      '下次訊號日': this_sig if today <= this_exe else (SIG if today < SIG else NEXT_SIG),
                      '下次執行日': this_exe if today <= this_exe else (EXE if today < SIG else NEXT_EXE),
                      '營收月份': '2026-11', '資料最後一天': today}]}


PREVIEW = {'rows': [
    {'基準日': '2027-01-11', '動作': '試算買進', '代號': 'X9901', '名稱': '假甲', '名次': 1, '收盤': 51.0, '原因': '演練假資料'},
    {'基準日': '2027-01-11', '動作': '試算賣出', '代號': 'X9903', '名稱': '假丙', '名次': None, '收盤': 100.0, '原因': '演練假資料'},
    {'基準日': '2027-01-11', '動作': '試算買進', '代號': '0050', '名稱': '元大台灣50', '名次': None, '收盤': 60.0, '原因': '演練假資料'}],
    'meta': [{'label': '試算基準日', 'value': '2027-01-11'}, {'label': '營收月份', 'value': '2026-11'}]}

ORDERS = {'演練': False, '訊號日': SIG, '預計執行日': EXE, '營收月份': '2026-11',
          '下單表': [
              {'動作': '賣出', '代號': 'X9903', '名稱': '假丙', '股數': 2000, '整張數': 2, '零股數': 0, '參考價': 100.0, '漲停價': 110.0, '跌停價': 90.0, '掛單價': 90.1, '約金額': 200000, '備註': '演練假資料'},
              {'動作': '買進', '代號': 'X9901', '名稱': '假甲', '股數': 1000, '整張數': 1, '零股數': 0, '參考價': 51.0, '漲停價': 56.1, '跌停價': 45.9, '掛單價': 56.0, '約金額': 51000, '備註': '演練假資料'},
              {'動作': '買進', '代號': 'X9902', '名稱': '假乙', '股數': 1250, '整張數': 1, '零股數': 250, '參考價': 30.8, '漲停價': 33.85, '跌停價': 27.75, '掛單價': 33.8, '約金額': 38500, '備註': '演練假資料'}]}

ACCOUNT = {'現金': 120000, '底倉股數': 3000, '截至': '2027-01-12', '說明': '演練假帳戶，數字自編'}
HOLD = '代號,股數,總成本\nX9903,2000,190000\nX9904,1000,45000\n0050,3000,170000\n'

CASES = {'case1': (SIG, True), 'case2': (EXE, True), 'case3': (SIG, False), 'case4': ('2026-12-28', False), 'case5': (EXE, False)}


def w(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, indent=1))


def main(out):
    if os.path.exists(out): sys.exit('輸出資料夾已存在，拒跑：' + out)
    real = os.path.realpath(out)
    if '/site/state' in real or '/site/data' in real: sys.exit('不可寫進 site/state 或 site/data：' + real)
    for name, (today, has_orders) in CASES.items():
        d = os.path.join(out, name)
        this_sig, this_exe = (SIG, EXE) if today >= '2027-01-01' else ('2026-12-11', '2026-12-14')
        w(os.path.join(d, 'data', 'status.json'), status(today, this_sig, this_exe))
        w(os.path.join(d, 'data', 'preview.json'), PREVIEW)
        w(os.path.join(d, 'owner', 'account.json'), ACCOUNT)
        w(os.path.join(d, 'owner', 'holdings.csv'), HOLD)
        os.makedirs(os.path.join(d, 'owner', 'orders'), exist_ok=True)
        if has_orders: w(os.path.join(d, 'owner', 'orders', 'owner_orders_2027-01.json'), ORDERS)
    w(os.path.join(out, 'case6', 'owner', 'account.json'), ACCOUNT)
    w(os.path.join(out, 'case6', 'owner', 'holdings.csv'), '代號,股數,總成本\n')
    print('已寫 case1～case6 到', out)


if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    main(sys.argv[1])
