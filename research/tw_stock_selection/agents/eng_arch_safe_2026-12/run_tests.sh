#!/bin/bash
# ENG-ARCH-SAFE 測試（全部在沙盒；正式封存只讀）
SB=/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/arch_safe
TSD=/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/tsd
R=$SB/tsd_full     # 沙盒倉庫：objects/info/alternates 指向 tsd（只讀），HEAD＝tsd HEAD，另從 GitHub 補抓 exright/2026-12-01.csv 一個 blob 到沙盒自己的 objects
P=/home/user/-/research/tw_stock_selection/agents/eng_v2_candidate_and_site/build_raw_archives.py
O=/home/user/-/research/tw_stock_selection/raw
cd $SB
fresh(){ rm -rf $SB/$1; mkdir -p $SB/$1; cp -a $O/twse_reduce $O/e50_tr_official $SB/$1/; }
snap(){ (cd $SB/$1 && find . -type f | sort | xargs sha256sum); }
run(){ echo "\$ $*"; ( ulimit -v 3000000; "$@" ) 2>&1 | cut -c1-400 | grep -v '^ *"\|^ *\]\|^ *\[\|^{\|^}' ; echo "→ 結束碼 ${PIPESTATUS[0]}"; }
echo "######## 0. 正式封存 SHA256（測試前）"; sha256sum $O/twse_reduce/* $O/e50_tr_official/* | sed "s#$O/##"
echo; echo "######## 測試 1：正常情況（事件檔齊全）"
fresh off_1; rm -rf out_1a out_1b
echo "--- 1a 嚴格模式（不加 --tail-only）輸出到暫存"; run python3 -I -B $P --official-dir $SB/off_1 --out-dir $SB/out_1a --tsd $R
echo "--- 1b --tail-only 輸出到暫存（不覆蓋）"; run python3 -I -B $P --official-dir $SB/off_1 --out-dir $SB/out_1b --tsd $R --tail-only
echo "--- 1b 和現行正式封存逐行 diff（只該有尾端新增）"
for f in twse_reduce/twse_reduce_events.csv e50_tr_official/etf_0050_tr.csv e50_tr_official/etf_0050_events.csv; do echo "== $f"; diff $O/$f out_1b/$f; done
python3 -I -c "import json;d=json.load(open('out_1b/twse_reduce/build_info.json'));print('tail_only_dropped',d['tail_only_dropped']);print('reduce unreadable',{k:v['unreadable'] for k,v in d['source'].items()})"
echo "--- 1c 舊用法（--out-dir＝正式根目錄，用沙盒副本當正式）→ 比對通過後原子覆蓋"; fresh off_1c
run python3 -I -B $P $SB/off_1c $R --official-dir $SB/off_1c --tail-only
for f in twse_reduce/twse_reduce_events.csv e50_tr_official/etf_0050_tr.csv e50_tr_official/etf_0050_events.csv; do cmp -s off_1c/$f out_1b/$f && echo "覆蓋後與 1b 相同：$f"; done
(cd off_1c/twse_reduce && sha256sum -c SHA256SUMS); (cd off_1c/e50_tr_official && sha256sum -c SHA256SUMS); ls -A off_1c/*/ | tr '\n' ' '; echo; ls -d /tmp/build_raw_stage_* 2>/dev/null || echo "系統暫存資料夾已清掉"
echo "--- 1d --install（分開的 --out-dir）"; fresh off_1d; run python3 -I -B $P --official-dir $SB/off_1d --out-dir $SB/out_1d --tsd $R --tail-only --install
diff -r off_1c off_1d && echo "1d 覆蓋結果＝1c"
echo "--- 1e 覆蓋後重跑（應尾端新增 0、通過）"; run python3 -I -B $P --official-dir $SB/off_1d --out-dir $SB/out_1e --tsd $R --tail-only
echo "--- 1f --check（正式封存只讀；結果寫 out-dir）"; rm -rf out_1f; run python3 -I -B $P --official-dir $O --out-dir $SB/out_1f --tsd $R --tail-only --check; ls out_1f
echo "--- 1g --check 不給 --out-dir（必須拒絕）"; run python3 -I -B $P --official-dir $SB/off_1d --tsd $R --check
echo; echo "######## 測試 2：模擬缺檔（必須結束碼 2、不寫任何檔）"
fresh off_2; snap off_2 > off_2.sha
echo "--- 2a 現實狀況：原封不動的 tsd（exright/2026-12-01.csv 不在本機），舊用法"; run python3 -I -B $P --official-dir $SB/off_2 --out-dir $SB/off_2 --tsd $TSD --tail-only
echo "--- 2b BUILD_RAW_SIMULATE_MISSING＝整個 reduce 目錄（重現 I01：減資檔讀不到）"; run env BUILD_RAW_SIMULATE_MISSING=data/universe/reduce/ python3 -I -B $P --official-dir $SB/off_2 --out-dir $SB/off_2 --tsd $R --tail-only
echo "--- 2c 只缺一個 ETF 分割檔，分開的 --out-dir＋--install"; rm -rf out_2c; run env BUILD_RAW_SIMULATE_MISSING=data/universe/etfsplit/2026-11-17.csv python3 -I -B $P --official-dir $SB/off_2 --out-dir $SB/out_2c --tsd $R --tail-only --install
ls -d out_2c 2>/dev/null || echo "out_2c 沒有被建立"
snap off_2 | diff - off_2.sha && echo "off_2（模擬正式封存）未改動"; ls -d /tmp/build_raw_stage_* 2>/dev/null || echo "沒有留下系統暫存資料夾"
echo; echo "######## 測試 3：模擬列數變少／歷史被改（必須結束碼 4、不覆蓋）"
fresh off_3a; printf '2026-11-18,1111,10.00,12.00,彌補虧損\n2026-11-19,2222,10.00,12.00,彌補虧損\n2026-11-19,3333,10.00,12.00,退還股款\n2026-11-20,4444,10.00,12.00,彌補虧損\n2026-11-20,5555,10.00,12.00,退還股款\n' >> off_3a/twse_reduce/twse_reduce_events.csv
printf '2026-12-01,600.0\n2026-12-02,601.0\n2026-12-03,602.0\n' >> off_3a/e50_tr_official/etf_0050_tr.csv; snap off_3a > off_3a.sha
echo "--- 3a 正式封存比新產出多 5 列減資、多 3 天 0050（舊用法，會嘗試覆蓋）"; run python3 -I -B $P --official-dir $SB/off_3a --out-dir $SB/off_3a --tsd $R --tail-only
snap off_3a | diff - off_3a.sha && echo "off_3a 未改動"; rm -rf /tmp/build_raw_stage_*
fresh off_3b; sed -i 's/^2020-06-30,.*$/2020-06-30,123.456/' off_3b/e50_tr_official/etf_0050_tr.csv; sed -i 's/^2026-10-27,1516,18.55,24.73/2026-10-27,1516,18.55,24.70/' off_3b/twse_reduce/twse_reduce_events.csv; snap off_3b > off_3b.sha
echo "--- 3b 歷史數值不同（0050 2020-06-30、減資 1516 參考價），--install"; run python3 -I -B $P --official-dir $SB/off_3b --out-dir $SB/out_3b --tsd $R --tail-only --install
snap off_3b | diff - off_3b.sha && echo "off_3b 未改動"
fresh off_3c; sed -i '/^2026-10-27,6142,/d' off_3c/twse_reduce/twse_reduce_events.csv; snap off_3c > off_3c.sha
echo "--- 3c 晚進倉庫的近期事件插在歷史中間（正式少 2026-10-27 6142），--tail-only 也不能丟，必須擋"; run python3 -I -B $P --official-dir $SB/off_3c --out-dir $SB/out_3c --tsd $R --tail-only --install
snap off_3c | diff - off_3c.sha && echo "off_3c 未改動"
echo; echo "######## 4. 正式封存 SHA256（測試後）與 git"; sha256sum $O/twse_reduce/* $O/e50_tr_official/* | sed "s#$O/##"
cd /home/user/- && git status --short && echo "git diff --stat raw: [$(git diff --stat research/tw_stock_selection/raw)]"
