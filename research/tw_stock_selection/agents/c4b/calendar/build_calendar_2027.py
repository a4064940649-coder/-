#!/usr/bin/env python3
"""C4-B 訊號帳用的 2027 年市場交易日曆版本檔（資料組，2026-12-26；OQ-08 取嚴建議、D-070）。不連網，不改 trading_days.txt。
來源：raw/official/twse_holiday/20261207/twse_holidaySchedule_2027.json（證交所「116 年市場開休市日期」，sha256 5e534be70860…，已在庫）。
規則：2027 年所有週一～週五，扣掉公告表上列的休市日；公告表中名稱含「開始交易」或「最後交易」的列是交易日（例：01-04、02-01、02-11），不扣。
「市場無交易，僅辦理結算交割作業」（02-02、02-03）算休市。
用法：python3 -I -B build_calendar_2027.py <輸出檔（必須不存在）>
輸出：每行一個 YYYY-MM-DD 交易日，由小到大、不重複；開頭以 # 註明來源與 sha256（c4b_signal.load_calendar 會略過 # 之後）。"""
import datetime, hashlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
RS = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
SRC = os.path.join(RS, 'raw', 'official', 'twse_holiday', '20261207', 'twse_holidaySchedule_2027.json')
SRC_SHA = '5e534be7086049d6cfaa8ea949f32265cc8c58d4745571569d734059c7d038c8'


def trading_days(doc):
    closed = set()
    for d, name, note in doc['data']:
        if '開始交易' in name or '最後交易' in name:
            continue
        closed.add(d)
    out, day = [], datetime.date(2027, 1, 1)
    while day.year == 2027:
        s = day.isoformat()
        if day.weekday() < 5 and s not in closed:
            out.append(s)
        day += datetime.timedelta(days=1)
    return out, closed


def main(out):
    if os.path.exists(out): sys.exit('輸出檔已存在，拒跑：' + out)
    b = open(SRC, 'rb').read()
    if hashlib.sha256(b).hexdigest() != SRC_SHA: sys.exit('來源檔雜湊不符，拒跑')
    doc = json.loads(b.decode('utf-8'))
    if doc.get('stat') != 'ok' or doc.get('fields') != ['日期', '名稱', '說明']: sys.exit('來源檔格式不符，拒跑')
    days, _ = trading_days(doc)
    with open(out, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('# C4-B 訊號帳日曆 2027（市場交易日；OQ-08、D-070）\n')
        fh.write('# 來源 raw/official/twse_holiday/20261207/twse_holidaySchedule_2027.json sha256 %s\n' % SRC_SHA)
        fh.write('# 產生程式 agents/c4b/calendar/build_calendar_2027.py；共 %d 個交易日\n' % len(days))
        for d in days: fh.write(d + '\n')
    print('寫出 %s：%d 個交易日，%s～%s' % (out, len(days), days[0], days[-1]))


if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    main(sys.argv[1])
