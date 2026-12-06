#!/bin/sh
# chain2 跑完後接續：外資持股第二段 → 除權息計算結果 2008～2014 逐年（補 otc_exright 漏的事件用）→ 三大法人個股端點探測 1 發
cd "$(dirname "$0")"
blocked() { grep -qE "→ 停|網路錯誤兩次|HTTP 5|HTTP 4|qfii exit [34]" logs/*.log; }
stop() { echo BLOCKED_STOP >> logs/chain3.log; exit 3; }
while kill -0 10776 2>/dev/null; do sleep 10; done
blocked && stop
sleep 4
python3 -I -B ../ext_ownership/fetch_tpex_qfii.py --start 2007-05-02 --end 2017-12-25 --order desc --max-seconds 7000 >> logs/qfii_run2.log 2>&1
echo "qfii exit $?" >> logs/qfii_run2.log
blocked && stop
for y in 2008 2009 2010 2011 2012 2013 2014; do
  python3 -I -B fetch_once.py "https://www.tpex.org.tw/www/zh-tw/bulletin/exDailyQ?startDate=$y/01/01&endDate=$y/12/31&response=json" raw_dl/exright/exDailyQ_$y.json.gz >> logs/exright_probe.log 2>&1 || stop
done
python3 -I -B fetch_once.py 'https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&date=2010/01/04&response=json' raw_dl/inst_probe/20100104.json.gz >> logs/inst_probe.log 2>&1
sleep 4
python3 -I -B fetch_once.py 'https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&date=2007/07/02&response=json' raw_dl/inst_probe/20070702.json.gz >> logs/inst_probe.log 2>&1
echo CHAIN3_DONE >> logs/chain3.log
