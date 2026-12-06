#!/bin/sh
# 依序跑（同一時間只有一支程式對櫃買發請求）：日 K 續抓＋週六補班日 → 除權息 2007 探測 → 外資持股續補（含週六補班日）
# 任一步遇擋（log 出現「→ 停」或網路錯誤兩次）就整條停，不再對櫃買發請求。
cd "$(dirname "$0")"
blocked() { grep -qE "→ 停|網路錯誤兩次" logs/*.log; }
stop() { echo BLOCKED_STOP >> logs/chain2.log; exit 3; }
while kill -0 9102 2>/dev/null; do sleep 10; done
blocked && stop
python3 -I -B fetch_tpex_hist.py --kind daily --start 2007-07-02 --end 2014-12-31 --max-seconds 3000 >> logs/daily_run2.log 2>&1
blocked && stop
python3 -I -B fetch_tpex_hist.py --kind daily --dates-file weekend_makeup_days.txt --max-seconds 600 >> logs/daily_run2.log 2>&1
blocked && stop
sleep 4
python3 -I -B fetch_once.py 'https://www.tpex.org.tw/www/zh-tw/bulletin/exDailyQ?startDate=2007/01/01&endDate=2007/12/31&response=json' raw_dl/exright/exDailyQ_2007.json.gz >> logs/exright_probe.log 2>&1
sleep 4
python3 -I -B ../ext_ownership/fetch_tpex_qfii.py --start 2007-05-02 --end 2017-12-25 --order desc --max-seconds 7000 >> logs/qfii_run1.log 2>&1
echo "qfii exit $?" >> logs/qfii_run1.log
blocked && stop
python3 -I -B fetch_qfii_dates.py weekend_makeup_days.txt >> logs/qfii_run1.log 2>&1
echo CHAIN2_DONE >> logs/chain2.log
