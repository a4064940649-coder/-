# -*- coding: utf-8 -*-
"""GOV-01 任務 C：三級提案清單 → C_proposals.csv（只是提案，本題沒有執行任何一項）。
執行：cd /home/user/- && python3 -I -B research/tw_stock_selection/agents/data_monitor/gov01/gov01_proposals.py
"""
import csv

OUT = '/home/user/-/research/tw_stock_selection/agents/data_monitor/gov01/C_proposals.csv'
P = [
    # 第 1 級：零風險、可直接做
    ['1', 'L1-01', '.gitignore（根）', '補規則：*.log.tmp、*.orig、*.bak、*~、.ipynb_checkpoints/、nohup.out；另加期交所防呆：**/ext_taifex/raw/、**/ext_taifex/tables/、**/ext_taifex/github_secondary/、**/*taifex*.csv*、**/fut_daily_*',
     '目前追蹤檔沒有 .DS_Store／__pycache__／*.pyc／暫存檔（0 檔），但根 .gitignore 沒有期交所的全域規則，只靠 raw/ext_taifex/.gitignore；別處新增期交所檔不會被擋', '無（只影響未來新增檔）', 'git revert 該 commit'],
    ['1', 'L1-02', '.gitignore（根）', '整理 41 行中 20 多行「逐檔列名」的舊規則（o_exec_capacity_tiers 的 13 個 pkl 等，檔案已不存在），改成通用樣式（agents/*/replicate_*/out/*.pkl 已有）並加註解', '規則冗長、新人看不懂', '無（不影響已追蹤檔）', 'git revert'],
    ['1', 'L1-03', 'research/tw_stock_selection/data_catalog/DATA_MAP.md', '補註 8 項：G01 data_panel 缺 2024-01-02～02-05（25 天）、G02 2018-01-13 假列、G03 加權指數 2026-09-20 假列、G04 0050 停牌屬真實、G05 A13Rate 土地銀行到 2026-11、G06 重貼現率措辭、G14/G15 事件表颱風日共 247 列、G21 jb7k… 本機為空', '目前文件與實檔不符（例：寫「本機部分複製」實為空資料夾；A13Rate 寫只到 2025-11）', '無（純文件）', 'git revert'],
    ['1', 'L1-04', 'research/tw_stock_selection/agents/INDEX.txt（新檔）', '自動產生題目索引：資料夾名、題號、一句話題目、FINDINGS／PREREG 有無、狀態（入帳／進行中／封存）。來源 A1_topic_folders.csv＋BACKLOG', '462 個題目資料夾、10 種命名法，無索引難找', '無', '刪除該新檔'],
    ['1', 'L1-05', 'research/tw_stock_selection/README.txt（新檔）', '說明本層 27 個散落檔（17 個 bt_*.py、btlib.py、2 個 *_today.py、build_twse_panel.py、validate_panel.py 等）各自用途與仍在用否；不搬檔', '散落檔的用途不明，但搬移會破壞引用（見 L3-01）', '無', '刪除該新檔'],
    ['1', 'L1-06', 'research/tw_stock_selection/agents/long_s89/dry（空資料夾，未追蹤）', '刪除本機空資料夾', 'git 不追蹤空資料夾，只是本機殘留', '無', 'mkdir 回來'],
    ['1', 'L1-07', '命名規範（寫進 RESEARCH_CENTER_ORG.md 或新 NAMING.txt）', '新題一律「小寫前綴＋題號＋底線＋英文描述」，日期用 YYYYMMDD 不用連字號；FINDINGS 只寫 .txt（.md 為入帳副本）；PREREG 統一 PREREG.txt＋PREREG.sha256。舊資料夾不改名', '現有 33 個 long_s## 無描述、11 個含連字號；PREREG 有 6 種組合（prereg.py 126、PREREG.json+sha+prereg_write.py 95、PREREG.txt+sha 48…）', '無（只規範未來）', '刪文件'],
    ['1', 'L1-08', '各題缺 FINDINGS（66）／缺 PREREG（167）清單', '交給總監逐題標註「職能資料夾不適用」或「應補」；職能資料夾（data_monitor、eng_*、audit_*、original_o*、r*_replicate）本來就不需要 PREREG', '多數缺漏屬職能資料夾，非研究違規', '無', '—'],
    # 第 2 級：低風險、需逐項確認無程式引用
    ['2', 'L2-01', '10 個 0 位元組追蹤檔（A3_junk_files.csv：integrate_o16/17 smoke.err、o_0050_tilt_pit/raw/jc.log、jhc.log、o_cost_model_sensitivity_recon/logs 3 檔、o_lc_sector_rotation_pit/replicate_o12/err.txt、ext_tpex_hist/logs 2 檔）',
     'git rm', '空的錯誤／執行紀錄。但 CHECKLIST D5 規定執行紀錄要保留；空 err 本身就是「沒有錯誤」的證據', '低：失去「該次執行無錯誤輸出」的佐證', 'git revert 或從前一版 checkout'],
    ['2', 'L2-02', '已被 .gitignore 涵蓋卻仍追蹤的 8,823 檔（32.5MB；8,809 在 agents/o_cb_board_runup/raw/nccu_mops，10 在 raw/ext_usmkt/raw_dl/fred，4 在 raw/official_snapshots/derived）',
     '逐項決定：(a) 要保留就把規則加例外（!路徑）讓規則與現況一致；(b) 不要就 git rm --cached（本機保留檔）', '規則與追蹤狀態矛盾；nccu_mops 是外部 repo 原始資料（政大公開資料，需確認授權可散布）', '低：o_cb_board_runup 程式讀這些檔，rm --cached 後本機仍在，但新 clone 重現不了', 'git revert'],
    ['2', 'L2-03', 'agents/o_capmatched_pit_close/replicate_o9/panel_a2/{value,adj,high,open,close_raw,flag,src}.parquet（與 panel_a 位元組相同，約 101MB）',
     '若要省工作目錄空間：刪 panel_a2 中與 panel_a 相同的 7 檔，並在 panel_a2/README.txt 註明「與 panel_a 同 sha256，r0c_variant.py 會複製」', '自動 grep 檔名無引用；人工查證：r0c_variant.py 以資料夾 HERE/panel_a2 讀寫、先從 panel_a 複製再改部分檔，可重產', '低～中：panel_a2 不再自足，直接讀 panel_a2 的人會失敗；重跑 r0c_variant.py 可重產', 'git checkout <前版> -- 路徑'],
    ['2', 'L2-04', 'agents/o_v6_price_panel_official/replicate_o6/data/*_compat.parquet（value/ret/high/close_raw/open/low/src 共 7 檔，與非 compat 版相同，約 97MB）',
     '同 L2-03：保留一份並寫 README 註明相同', '檔名無引用；人工查證 r2_panel.py 以字尾 _compat 產生（mode=compat 時與 strict 結果恰好相同）', '低～中：同上', 'git checkout'],
    ['2', 'L2-05', 'xq_scripts/SURGE月營收驚奇_完整報告.html 與 agents/eng_full_report_2026-11-27/ 同名檔（6.2MB，相同）', '保留 xq_scripts（對外發布位置），eng_full_report 那份改成 README 指向；或反之', 'build_report.py 寫出到 eng_full_report，再人工複製到 xq_scripts', '低：重跑 build_report.py 會再產生', 'git checkout'],
    ['2', 'L2-06', 'agents/integrate_o6/data/taiex_twii.csv 2026-09-20 假列（G03）', '刪該列並重算引用此檔的題目做逐日差比對', '週日假列，TWMA 類均線多算 1 天', '低：改動已入帳研究輸入，須先列出引用題並確認結論不變', 'git checkout'],
    ['2', 'L2-07', '事件表颱風日順延（G14/G15）', '新增衍生檔 raw/derived/exright_effective_date.csv（原日期→實際生效交易日），不改原檔', '247 列事件日期落在休市日，若引擎用 date==交易日 對齊會漏掉', '低（新增檔）', '刪新檔'],
    ['2', 'L2-08', 'instamt_tpex 2017-01-03～2018-01-12 外資淨額（G08/G09）', '由 inst_tpex 逐股加總產生衍生檔（只有淨額），不改原檔', '本機第二來源可補淨額', '低（新增檔）', '刪新檔'],
    # 第 3 級：影響重現或歷史，需產品擁有者決定
    ['3', 'L3-01', 'research/tw_stock_selection/ 散落 27 檔、agents/ 根層 34 檔（WEB_REPORT_w*.md、WEB_w*_leftover/meta.json）、兩份 BACKLOG.md（research 層 116KB 與 agents 層 88KB，內容不同）',
     '搬進 tools/、ops/、reports/web/ 等子目錄，BACKLOG 合併或明訂哪份是正本', '結構雜亂；但 bt_*.py／*_today.py 可能被排程、文件、舊題以相對路徑引用', '中：搬移會讓舊題、排程、文件連結失效', 'git mv 回原位（git revert）'],
    ['3', 'L3-02', '>=1MB 位元組重複檔中「有程式以路徑引用」的約 469MB（例：o_v6_price_panel_official 的 data／replicate／replicate_o6 三份 value.parquet、integrate_o5/6/7＋o_main_spa_breaks＋o_forward_sequential_v2 五份 family_excess.parquet、plans_j7.csv 三份）',
     '建議不刪。若一定要減少工作目錄：改成共用路徑＋sha256 驗證，需改多題程式', '各題刻意複製輸入以凍結（PREREG／replicate 獨立性）；刪了原題無法照原路徑重現。且 git 物件庫本來就只存一份（同 blob），刪除不會讓 .git 變小', '高：破壞凍結與獨立複製證據', 'git revert'],
    ['3', 'L3-03', 'git 歷史中 1,318 個期交所資料檔路徑（raw/ext_taifex/raw 1,254、tables 44、github_secondary 12、data01 samples 5 等；約 336MiB）及 COMP-01 記的含期交所衍生欄舊版結果檔',
     '產品擁有者二選一：(a) 倉庫改私人；(b) git filter-repo 改寫歷史清除＋強制推送＋所有協作者重新 clone', '倉庫公開、期交所條款禁止散布；目前 HEAD 已乾淨（0 個期交所資料檔），但歷史可取回', '高：改寫歷史會改所有 commit id，破壞 PREREG 中引用的 commit、他人分支與 live_tracking 紀錄', '(a) 可隨時改回公開；(b) 需事前完整 mirror 備份，否則不可逆'],
    ['3', 'L3-04', 'data_panel/panel 重建（G01 補 25 天、G02 刪 2018-01-13）', '用本機 tsd 上市日K＋TWT49U 重建 2024-01～02 段', '舊 E3 面板有 25 天洞、ret 2024-02-15 為 25 日累積', '高：35 支程式引用 data_panel/panel，舊 w 系列結果會變；需逐題重跑比對', '保留舊面板 sha256，git revert'],
    ['3', 'L3-05', '補抓外部資料：DATA-05 2007-01～2009-12 上市日K（約 740 請求）、tpex_qfii_daily_early 4 個週六、instamt_tpex 買賣金額 2017-01～2018-01、A13Rate 4 家銀行 2025-12～2026-11、集保 2017-07～2019-06 與 3 個缺週',
     '逐項由產品擁有者同意後才連網', '零缺漏目標需要外部來源；本機無第二來源', '中：新抓資料需重新驗證（MON 稽核），長期基底可能要重產', '新資料放新資料夾，不覆蓋舊檔'],
    ['3', 'L3-06', '>20MB 追蹤檔 54 檔（1,648MB），例：exit_rules/infos.pkl 55MB、long_s133b/monitor/m1_out.pkl 37MB、o_pit_margin_qfii_inventory2/raw/yh_tej_margin_2005_2024.parquet 41MB', '評估改 Git LFS 或移出 git（只留 sha256＋重建腳本）', '倉庫肥大（工作目錄 6.5G）；pkl 有安全與版本相容問題；第三方 raw 檔需確認授權', '高：移出 git 會讓新 clone 無法直接重現', 'git revert；LFS 可 migrate 回'],
    ['3', 'L3-07', '舊研究_封存/、xq_scripts/ 等中文與英文混用的根目錄', '是否改英文名由產品擁有者決定', '命名不一致；但外部連結（網站、XQ 匯入說明）可能指向現路徑', '中', 'git mv 回'],
]
with open(OUT, 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f)
    w.writerow(['level', 'id', 'target', 'action', 'reason', 'risk', 'rollback'])
    w.writerows(P)
print(len(P), 'rows ->', OUT)
