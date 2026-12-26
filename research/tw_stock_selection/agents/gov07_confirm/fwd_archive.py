#!/usr/bin/env python3
"""GOV07c 確認題　每日封存與同步工具（第三層每日封存的實作；登記文件 1.4 (i)、3.9(a)、9.2(c)、13.5、13.6；格式 GOV07C-ARCHIVE-1）。
不 import 引擎、不用 numpy／pandas、不算任何績效數字。事件與 0050 當日列用 fwd_events.py；營收版本帳與快照用 fwd_revenue.py。
（N1～N8 與 MON 第二階段稽核 A1～A7 合併改版，2026-12-21，D-215 ⑥、D-218 ③。）

目錄（<forward>/；全部只追加——已寫入的檔與資料夾不得修改或刪除，本工具遇到已存在的目標一律拒絕）：
  inputs/_init/              基準輸入包（登記前建立一次；calendar.csv 只放 ≤ 基準包止日的實際開市日）
  inputs/_year_<YYYY>/       年度檔（A1）：證交所、櫃買兩份官方開休市公告原檔＋寫死規則導出的排定開市日清單 scheduled_<YYYY>.csv＋MON 收件檔
  inputs/_closure_<D>/       臨時休市補記（A1；GOV07c_HOLIDAY_PROCEDURE）：結構化補記檔、官方公告存檔、MON 收件檔
  inputs/<D>/                每個實際開市日 D 一包（D＝資料所屬交易日；於其後第一個日曆日台北 09:30 起建立）
  held/<D>.json              暫收紀錄（A2）：D 之前有未補齊的缺日時，D 不得跳號封存；先記下當時的上游 commit 與各檔 blob（不進鏈），
                             缺日補齊或認定為臨時休市後依日序以各自記下的 commit 封存（首見版不丟）
  revenue/                   營收版本帳 REV_VERSIONS.csv、REV_INGEST_LOG.csv、REV_BATCH_LOG.csv；pending/ 放已產生、尚未隨每日包封存的快照；
                             void/ 放訊號日事後被認定為臨時休市而作廢的快照（只搬不刪）
  evidence/、receipts/       官方出處存檔（資料組放）、MON 收件檔（MON 放；本工具只讀、核雜湊，並把用到的那一份抄進包內）
  INPUT_LOG.csv              每個封存檔一列（含 MANIFEST.json 本身）：date,path,sha256,bytes,acquired_utc,source,source_commit,manifest_sha256
  CLOSURE_LIST.csv           臨時休市補記清單（只增不改；每筆補記一列）
  inputs/_rate_<YYYY-MM>/    逐月利率包（K3，D-240）：央行公告利率檔 A13Rate.csv.gz＋MON 收件檔；對照序列與判定程式由鏈導出（首版）
  SEALED_LOG.csv、OPS_LOG.csv 進入點成功執行紀錄；本工具每次執行（含被拒絕的）一列
  補列包（GOV07C-AMEND-1；governance/GOV07c_AMEND_SPEC.txt 1c0fde4e9de4；D-237 ③）：
  inputs/<D>.amend<n>/       補列包（只補已封存每日包 D；(C) 晚到事件 twt49u_<D>.csv／reduce_<D>.csv、(E) 整個 daily_<D>.csv；同一條雜湊鏈；原包不改不刪）
  amend_pending/<D>.<C|E>.<k>.json   程式自動開的待補列紀錄（只開不改）：day／sync 偵測晚到事件（4.1：上游事件檔所屬日 ≤ 最後封存日、卻不在任何已封存包所記
                             event_files 內，含同名檔被改寫）與上游改寫（3.1 (a)：已封存日的 data/universe/daily/<D>.csv 與首見 blob 不同）；不自動改任何資料
  AMEND_PENDING_LOG.csv      待補列紀錄的開立、補列、撤回（MON 收件 kind amend_withdraw）、逾期（只增）
  AMEND_LOG.csv              一包一列（1.4 欄位；replay_* 欄在封存時留空——只增不改，新舊並列另記 AMEND_REPLAY_LOG.csv）
  COMPARE_LOG.csv            上游改寫列（status upstream_rewrite）；第二來源全檔比對（3.1 (b)）未獲核准（D-237 ③），本版不寫該類列（fwd_official.py 留介面、預設關閉）
  DEADLINE_LOG.csv           逾期（5.2）：C＝incomplete_close（照 9.2(c) 記資料中斷、本題以未完成結案；此後 day 一律停 8）；E＝window_closed（首見版照舊）
  outputs_amend/<包名>/new/  補列後整段重播的輸出；old.json＝舊輸出目錄路徑與逐檔 sha256（不複製、不改）；AMEND_REPLAY_LOG.csv（前綴檢查須 PASS_B，否則停 7）
雜湊鏈：每包 MANIFEST.json 的 prev_manifest_sha256＝前一個封存的包（依封存先後，不依名稱）；從 _init 走下去必須是單一一條、沒有分岔、沒有遺漏的包。
MANIFEST.json（UTF-8、鍵排序、indent 1、結尾換行）：{"format":"GOV07C-ARCHIVE-1","kind":"init|day|year|closure","date":<包名>,"prev_manifest_sha256",
   "files":[{"path","sha256","bytes","acquired_utc","source","source_commit"}],"upstream_commit","upstream_commit_utc","created_utc","generator_sha256",…}
   每日包另有 completeness、revenue_ledger（S3：收件後版本帳三檔的位元組數與 sha256）、notes、official_sources。
日曆（A1；登記文件 1.4 (i) 兩層定義，D-218 ②(a)）：
  ≤ 基準包止日：基準包的 calendar.csv。之後：實際開市日＝各年度檔的排定開市日扣掉臨時休市補記。不由有沒有收到日 K 決定。
  排定開市日的寫死規則：證交所公告該年各日中，名稱含「開始交易」或「最後交易」者為開市標記，其餘所列日期（含「市場無交易，僅辦理結算交割」）為休市；
  另把開市標記列說明中「M月D日…市場無交易」所列日期也算休市；排定開市日＝該年週一至週五扣掉休市日。公告列有週末交易或「補行交易」→ 停下（結束碼 7）。
  櫃買公告以同一規則（另含股票交易系統最後交易日列說明中的僅給付結算日）導出；兩份排定開市日不同 → 停下報總監（結束碼 7），不封存。
  年中新增交易日（R7，D-232；年度檔只追加、不得重做，沒有路可走）：day 發現上游在（最後封存日, D] 有日 K、而該日不在年度檔扣補記的開市日中（已有年度檔的年份）→ 停（7）報總監。
缺日與補齊（A2；9.2(c)；D-218 ②(b)）：每日包只能依實際開市日的順序封存，不得跳日。下一個應封存日 N 收件不過＝記缺（結束碼 4）；
  其後的日子 D 照常每天執行 day：記暫收（held/，結束碼 6）並做營收收件，但不封存、不重播（組裝因缺包而停＝待認定期間只封存不重播）。
  N 的補齊有三條路：(1) 上游補上，day --date N --commit <新 commit>；(2) 官方原始來源補件：day --date N --official-dailyk <出處 JSON>
  （format GOV07C-OFFICIAL-DAILYK-1：機關、公告日、文號或標題、原始回應存檔與 sha256、轉成日 K 格式的檔與 sha256、MON 收件檔，kind＝official_dailyk）；
  (3) 認定為臨時休市：closure 指令。補齊後本工具立即依日序把暫收的日子以各自記下的 commit 封存（暫收日之一收件不過即停在那一天）。
日 K 收件條件（任一不符＝當日記缺、不寫每日包、結束碼 4）：
  (1) 上游該 commit 有 data/universe/daily/<D>.csv 且內容在本機（或官方補件）；(2) UTF-8（不得有位元組順序記號）、欄名列逐字相同、每列欄數 17、日期＝D（S5：與組裝工具一樣嚴）；
  (3) 完整度：四碼普通股列數 ÷「D 之前、已封存（含事後補齊）的最近 20 個交易日」列數的中位數，上市、上櫃分計，兩邊都 ≥ 門檻 0.985
      （COMPLETENESS_MIN；登記值，D-211 ③(a)、D-218 ②(d)；登記後只能更嚴）。放行程序（N7）：--release-low-completeness 給結構化出處檔
      （GOV07C-COMPLETENESS-RELEASE-1：機關、公告日、文號或標題、交易所當日上市櫃家數、存檔與 sha256、MON 收件檔與 sha256），MON 收件檔須已存在才收。
      合成測試用的放寬參數（--test-completeness-min）只在基準包標為合成資料時才接受。
  (4) 有 0050 一列（有列無成交＝停牌，照收，不需出處）。沒有 0050 列時預設記缺；只有給了 --allow-no-0050 結構化出處檔（N8；GOV07C-SUSPENSION-0050-1）
      且 MON 收件檔（kind＝suspension_0050、引用同一存檔雜湊）已存在才收（S1；D-218 ②(e)）。
  出處的存檔檔案放 <forward>/evidence/；出處檔所列 sha256 與存檔不符、欄位缺漏、日期不是 D，一律拒絕。用到的存檔與收件檔一併抄進當日包。
事件（A5）：當日包收的事件檔＝上游事件目錄中檔名日期在（前一個已封存交易日, D] 的全部檔（含臨時休市日與週末的事件檔）。
  除權息、減資列照原樣（事件日早於 D 者引擎不套用，與歷史 TWT49U 相同）；0050 事件交 fwd_events.e50_step：非 0050 成交日的事件順延到其後第一個成交日套用並以前收核對。
  事件相關的錯誤一律記缺（結束碼 4；S10）。
首見定版：D 檔第一次被本工具封存的 blob 即為定版；上游之後改寫同一檔不採用（已封存的日子一律拒絕）。暫收日以暫收當時的 commit 為首見。
INPUT_LOG（S4）：寫包時先寫 INPUT_LOG.pending.csv，再把暫存目錄改名成正式目錄，再把暫存列併入 INPUT_LOG。中斷後下一次執行任何寫入指令時自動修復
  （包已改名且 MANIFEST 雜湊相符 → 補寫紀錄；否則丟棄暫存列與暫存目錄）。營收收件在寫包之前就追加版本帳；寫包失敗時版本帳已多了列——無害（版本帳只追加，
  下一包的 revenue_ledger 照實記），寫進 RUNBOOK。版本帳三檔在兩包之間只准在尾端加列：每次收件前核對現檔前段等於最近一包所記（不符＝結束碼 3）。
指令（一律 python3 -I -B；--now 只供測試與重建，正式排程不給）：
  sync      --upstream <專用 clone>                              git fetch（唯一會連網的指令）；印出 FETCH_HEAD，排程以它為 --commit（S2）
  init      --forward F --upstream R --commit C --init-end D --calendar … --twt49u-dir … --reduce-csv … --deadline-dir … --e50-dir … --twii … --rev-base …
  yearcal   --forward F --year Y --twse <json> --tpex <json> (--preview | --receipt <receipts/ 下檔名>)   年度檔（--preview 只印導出清單的 sha256，給 MON 寫收件檔）
  closure   --forward F --upstream R --record <補記 JSON> --receipt <receipts/ 下檔名> --commit C          臨時休市補記（GOV07C-CLOSURE-1）
            （R2，D-232：上游在 C 或任一暫收日記下的 commit 有該日日 K → 停（7）報總監，不補記；
             T1，D-233：C 的 commit 時間早於最後一個已封存包所記的上游 commit 時間 → 停（7））
  rate      --forward F --month YYYY-MM --file <A13Rate.csv.gz> --receipt <receipts/ 下檔名>   逐月利率包 _rate_<月>（K3，D-240；MON 收件 kind＝rate，
            evidence_sha256＝利率檔 sha256；每月只封一次、逐月往後加（不得跳月）；修正版不進鏈，放 rates_revised/；
            月份標籤＝於 M 月封存、內含截至 M−1 月資料（D-243 M4）：利率檔最後一個年月早於 M−1 → 拒絕；
            補封（D-245；標籤仍照逐月連續取應封的 M）：最後一個年月可晚於 M−1，此時 MON 收件須記 late_seal＝true、latest_data_month＝檔內最新月；
            不是補封時 late_seal 須缺或 false，有記 latest_data_month 者須等於檔內最新月）
            （MON 收件檔一律 UTF-8 不含 BOM；帶 BOM 即拒絕，D-243）
  day       --forward F --upstream R --date D --commit C [--allow-no-0050 …] [--release-low-completeness …] [--official-dailyk …]
            （--commit 必填（S2）；D 有暫收紀錄時可省略，取暫收時的 commit。同時做營收版本帳的每日收件）
  revsnap   --forward F --upstream R --month M --signal-day D --commit C   訊號日台北 22:10：營收收件＋出該月快照（放 revenue/pending/，隨訊號日的每日包封存）
  seal      --forward F --date D --outputs <進入點輸出目錄> --assembly <ASSEMBLY.json>
            （同一止日已有列時只准追加 status＝ok_amended：新組裝的補列包集合須嚴格包含前一列 amends 欄；D-247 B3）
  amend     --forward F --date D --class C|E --sources <官方出處 JSON list> (--preview | --receipt <receipts/ 下檔名>)
            C：--upstream R --commit C（重算 (前一實際開市日, D] 的事件檔；只准多列、不准少列或改列；0050 事件 → 7）；E：--convert-record <evidence/ 下 fwd_official.py 轉檔紀錄>
            須有未結的同類待補列紀錄、期限（D 後第 10 個實際開市日台北 24:00；D-237 ②）內、出處機關只限證交所、櫃買中心、公開資訊觀測站；
            MON 收件 kind amend、date D、pack＝包名、evidence_sha256＝amend 物件（不含 mon_receipt）以鍵排序緊湊 UTF-8 寫出的 sha256（--preview 印出）
  ruleupd   --forward F --table A|B --file <該表整檔新版本> --sources <官方出處 JSON list> (--preview | --receipt <receipts/ 下檔名>)
            (A)(B) 規則表更新 _ruleupd_<A|B>_<v>（GOV07C-RULEUPD-1；AMEND 規格第九節、D-250、D-251）：v 自 1 連號、只增；只准尾端新增列或原位更正
            （更正列須在某筆出處的 rows 列出序號）、刪列拒絕；出處機關限主管機關、證交所、櫃買中心、公開資訊觀測站；effective_signal_date 由程式導出；
            MON 收件 kind ruleupd、date＝effective_signal_date、pack＝包名、evidence_sha256＝ruleupd 物件（不含 mon_receipt）的 canon sha256；寫 RULEUPD_LOG.csv
  ruleupd-replay --forward F --pack <包名> --old <舊輸出> --new <F/outputs_ruleupd/<包名>/new> --new-assembly <json> --prefix-detail <fwd_prefix 細節 json>
            逾時 ruleupd 的新舊並列（9.4、D-253 ①）：寫 old.json 與 RULEUPD_REPLAY_LOG.csv；前綴不是含本包的 PASS_B 或第一個不同日早於生效訊號日 → 7；不得重記
  rulecheck --forward F --month YYYY-MM --slot 1|2 --scope <JSON list> --found <JSON list> --checker <查核人>
            每月兩個固定日（D-252 ①：slot 1＝當月第 1 個實際交易日、slot 2＝當月 10 日（含）以前最後一個實際交易日；依登記日曆，不讀 (A)(B) 表）
            全面查核紀錄 RULECHECK_LOG.csv（只增、依序、沒有變動也寫；規格 9.1a）
  amend-withdraw --forward F --pending <紀錄名> --receipt <檔名>    MON 收件撤回待補列紀錄（kind amend_withdraw、evidence_sha256＝紀錄檔 sha256）
  amend-replay   --forward F --pack <包名> --old <舊輸出> --new <F/outputs_amend/<包名>/new> --new-assembly <json> --prefix-detail <fwd_prefix 細節 json>
  verify    --forward F [--upto D]                                走訪雜湊鏈、核對每個檔；印出鏈頭、INPUT_LOG 前段雜湊、待補日與暫收日（供 MON 寫收件檔）
結束碼：0 成功；2 參數或規則拒絕；3 鏈、紀錄或版本帳被動過，或營收快照缺批（short）；4 記缺；5 同步失敗；6 暫收（前面有待補日）；7 兩份官方行事曆不一致或規則外的公告內容、補記日上游有日 K（R2）、補記 commit 早於最後封存包的上游 commit（T1）、上游有年度檔以外的交易日（R7）、補列遇 0050 事件或上游少列改列、
  新舊並列的前綴檢查不是 PASS_B（一律停下報總監）；8 C 類補列逾期（本題以未完成結案，此後 day 一律停）。
git：對上游 clone 只用 ls-tree／cat-file／rev-parse／show（--no-optional-locks、GIT_NO_LAZY_FETCH=1、GIT_NO_REPLACE_OBJECTS=1、-c gc.auto=0；清掉環境中 GIT_ 開頭的設定，S7）；sync 才 fetch。"""
import sys, os, io, re, csv, gzip, html, json, hashlib, argparse, subprocess, statistics, shutil, datetime as dt
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fwd_events, fwd_revenue                              # noqa: E402

FORMAT = 'GOV07C-ARCHIVE-1'
COMPLETENESS_MIN = 0.985                                    # 登記值（MON 判定 D-211 ③(a)；寫入登記文件 13.6(d)）；登記後只能調高
SOURCE_KEYS = ('agency', 'announce_date', 'doc_no_or_title', 'archive_file', 'archive_sha256')
CLOSURE_KEYS = ('agency', 'notice_date', 'notice_ref', 'archive_file', 'archive_sha256', 'retrieved_utc', 'source_location', 'prepared_by')
AGENCIES = ('臺灣證券交易所', '證券櫃檯買賣中心')
DAILY_COLS = 'key,date,stock_id,name,market,open,high,low,close,volume,amount,change,limit,shares,transactions,price_basis,last_price'
INPUT_COLS = 'date,path,sha256,bytes,acquired_utc,source,source_commit,manifest_sha256'
SEALED_COLS = 'end_date,nav_sha256,trades_sha256,signals_sha256,l1_sha256,entry_sha256,inputs_head_manifest_sha256,assembly_sha256,python,written_utc,status,amends'
CLOSURE_COLS = 'closure_date,record_sha256,receipt_file,receipt_sha256,pack_manifest_sha256,written_utc'
LEDGER_FILES = ('REV_VERSIONS.csv', 'REV_INGEST_LOG.csv', 'REV_BATCH_LOG.csv')
EVENT_DIRS = ('exright', 'etfsplit', 'reduce', 'parvalue')
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
MONTH_RE = re.compile(r'^\d{4}-(0[1-9]|1[0-2])$')
AMEND_RE = re.compile(r'^(\d{4}-\d{2}-\d{2})\.amend([1-9]\d*)$')
AMEND_COLS = ('pack,class,earliest_data_date,target_pack_manifest_sha256,amend_manifest_sha256,trigger_ref,deadline_trading_day,sealed_utc,mon_receipt_sha256,'
              'replay_old_dir,replay_new_dir,replay_old_nav_sha256,replay_new_nav_sha256,decisions_ref')
PENDING_COLS = 'utc,pending,date,class,event,ref,sha256'
DEADLINE_COLS = 'utc,pending,class,date,deadline_trading_day,pending_sha256,outcome'
COMPARE_COLS = 'date,status,symbol_count,mismatch_count,mismatches_sha256,second_source_archive_sha256,program_sha256,run_utc,upstream_commit,sealed_blob,upstream_blob'
REPLAY_COLS = 'pack,replay_old_dir,replay_new_dir,replay_old_nav_sha256,replay_new_nav_sha256,prefix_status,prefix_detail_sha256,written_utc'
OFFICIAL_AGENCIES = AGENCIES + ('公開資訊觀測站',)                # 草稿 9.2(c)：只限證交所、櫃買中心、公開資訊觀測站原始公告
AMEND_SOURCE_KEYS = SOURCE_KEYS + ('retrieved_utc', 'source_location')
RATE_BANK = '土地銀行'                                         # 無風險利率只看這家銀行的列（D-446 ①；登記起固定，不因臺灣銀行補值換回；benchlib 的預設是臺灣銀行，不改它、改傳 bank 參數）
CONVERTER = 'fwd_official.py'                               # (E) 類官方原始檔→日 K 轉檔程式（登記時鎖雜湊；3.4）


class ArchiveError(Exception):
    def __init__(self, msg, code=2):
        super().__init__(msg); self.code = code


def sha_b(b):
    return hashlib.sha256(b).hexdigest()


def sha_f(p):
    return sha_b(Path(p).read_bytes())


def utcnow(now=None):
    return fwd_revenue.iso(now) if now else dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def git(repo, *a, inp=None, check=True):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}           # S7
    env.update(GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1', GIT_TERMINAL_PROMPT='0')   # R1 同理（D-232 追加）：不套用 refs/replace
    r = subprocess.run(['git', '--no-optional-locks', '-c', 'gc.auto=0', '-C', str(repo), *a], input=inp, capture_output=True, env=env)
    if check and r.returncode != 0:
        raise ArchiveError(f'git {a[0]} 失敗：{r.stderr.decode("utf-8", "replace")[:200]}')
    return r


def blob(repo, commit, path):
    """回傳 (bytes 或 None, blob sha 或 None)；None＝上游該 commit 沒有這個檔。本機沒有內容＝丟錯（不把讀不到當成沒有）。"""
    ls = git(repo, 'ls-tree', commit, path).stdout.decode().strip()
    if not ls:
        return None, None
    s = ls.split()[2]
    r = git(repo, 'cat-file', 'blob', s, check=False)
    if r.returncode != 0:
        raise ArchiveError(f'上游有 {path} 但內容不在本機（需先 sync 抓齊）', 4)
    return r.stdout, s


def append(path, header, row):
    new = not Path(path).is_file()
    with open(path, 'a', encoding='utf-8', newline='') as fh:
        if new:
            fh.write(header + '\n')
        csv.writer(fh, lineterminator='\n').writerow(row)


def read_rows(path):
    if not Path(path).is_file():
        return []
    with open(path, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def ops(F, cmd, arg, code, note, now=None):
    Path(F).mkdir(parents=True, exist_ok=True)
    append(Path(F) / 'OPS_LOG.csv', 'utc,cmd,arg,exit_code,note', [utcnow(now), cmd, arg, code, note])


def count_rows(b, day):
    """日 K 格式檢查並回傳 (上市四碼普通股列數, 上櫃, 是否有 0050 列)。與組裝工具 check_daily 一樣嚴（S5）。"""
    if b.startswith(b'\xef\xbb\xbf'):
        raise ArchiveError('日 K 有位元組順序記號', 4)
    if b'"' in b:                                              # D-248 N2：含雙引號的檔 split 與 pandas 會讀到不同的列（例：加引號的偽 0050 列）
        raise ArchiveError('日 K 含雙引號：拒收', 4)
    try:
        lines = b.decode('utf-8').split('\n')
    except UnicodeDecodeError:
        raise ArchiveError('日 K 不是 UTF-8', 4)
    if lines[0] != DAILY_COLS:
        raise ArchiveError('日 K 欄名不符', 4)
    n = dict(twse=0, tpex=0); n50 = 0; body = 0
    for ln in lines[1:]:
        if not ln:
            continue
        f = ln.split(','); body += 1
        if len(f) != 17 or f[1] != day:
            raise ArchiveError(f'日 K 欄數不是 17 或檔內日期不是 {day}', 4)
        c = f[2]
        n50 += c == '0050'
        if len(c) == 4 and c.isdigit() and c[0] != '0' and f[4] in n:
            n[f[4]] += 1
    if not body:
        raise ArchiveError('日 K 沒有資料列', 4)
    if n50 > 1:
        raise ArchiveError('日 K 有兩列以上 0050', 4)
    return n['twse'], n['tpex'], n50 == 1


# ---------------------------------------------------------------- 包的寫入與 INPUT_LOG（S4）
def write_pack(F, name, kind, files, extra, prev, now, upstream=None, commit=None):
    """files＝[(相對路徑, bytes, source)]。寫檔＋MANIFEST.json＋INPUT_LOG，回傳 MANIFEST 的 sha256。目錄必須不存在。"""
    d = Path(F) / 'inputs' / name
    if d.exists():
        raise ArchiveError(f'已封存，不得重寫：{d}')
    tmp = d.with_name(d.name + '.tmp')
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    c_utc = fwd_revenue.iso(git(upstream, 'show', '-s', '--format=%cI', commit).stdout.decode().strip()) if upstream and commit else None
    ent = []
    for rel, b, src in sorted(files):
        (tmp / rel).write_bytes(b)
        ent.append(dict(path=rel, sha256=sha_b(b), bytes=len(b), acquired_utc=now, source=src, source_commit=commit))
    man = dict(format=FORMAT, kind=kind, date=name, prev_manifest_sha256=prev, files=ent, upstream_commit=commit, upstream_commit_utc=c_utc, created_utc=now,
               generator_sha256={f: sha_f(HERE / f) for f in ('fwd_archive.py', 'fwd_events.py', 'fwd_revenue.py')}, **extra)
    mb = (json.dumps(man, ensure_ascii=False, indent=1, sort_keys=True) + '\n').encode('utf-8')
    (tmp / 'MANIFEST.json').write_bytes(mb)
    msha = sha_b(mb)
    rows = [[name, e['path'], e['sha256'], e['bytes'], e['acquired_utc'], e['source'], e['source_commit'] or '', msha] for e in ent]
    rows.append([name, 'MANIFEST.json', msha, len(mb), now, 'fwd_archive.py', '', msha])
    pend = Path(F) / 'INPUT_LOG.pending.csv'
    with open(pend, 'w', encoding='utf-8', newline='') as fh:
        csv.writer(fh, lineterminator='\n').writerows(rows)
    tmp.rename(d)
    _flush_pending(F)
    return msha, ent


def _flush_pending(F):
    pend = Path(F) / 'INPUT_LOG.pending.csv'
    rows = list(csv.reader(io.StringIO(pend.read_text(encoding='utf-8'))))
    have = {(r['date'], r['path']) for r in read_rows(Path(F) / 'INPUT_LOG.csv')}
    for r in rows:
        if (r[0], r[1]) not in have:
            append(Path(F) / 'INPUT_LOG.csv', INPUT_COLS, r)
    pend.unlink()


def recover(F):
    """S4：上一次寫包在「改名」與「寫 INPUT_LOG」之間中斷時的修復。回傳修復說明或 None。"""
    pend = Path(F) / 'INPUT_LOG.pending.csv'
    if not pend.is_file():
        return None
    rows = list(csv.reader(io.StringIO(pend.read_text(encoding='utf-8'))))
    name, msha = (rows[-1][0], rows[-1][2]) if rows else (None, None)
    d = Path(F) / 'inputs' / name if name else None
    if d is not None and (d / 'MANIFEST.json').is_file() and sha_f(d / 'MANIFEST.json') == msha:
        _flush_pending(F)
        return f'recovered_input_log {name}'
    pend.unlink()
    if d is not None and d.with_name(d.name + '.tmp').exists():
        shutil.rmtree(d.with_name(d.name + '.tmp'))
    return f'discarded_pending {name}'


# ---------------------------------------------------------------- 雜湊鏈（依 prev 指標走，不依名稱）
def pack_kind(name):
    if name == '_init':
        return 'init'
    if DATE_RE.match(name):
        return 'day'
    if re.match(r'^_year_\d{4}$', name):
        return 'year'
    if name.startswith('_closure_') and DATE_RE.match(name[9:]):
        return 'closure'
    if name.startswith('_rate_') and MONTH_RE.match(name[6:]):
        return 'rate'
    if AMEND_RE.match(name):
        return 'amend'
    if RULEUPD_RE.match(name):
        return 'ruleupd'
    return None


def chain(F, full=False):
    """回傳 [(名稱, kind, MANIFEST dict, MANIFEST sha256)]，依封存先後。full＝True 另核對每個檔的 sha256。"""
    root = Path(F) / 'inputs'
    names = sorted(p.name for p in root.iterdir() if p.is_dir() and not p.name.endswith('.tmp')) if root.is_dir() else []
    if '_init' not in names:
        raise ArchiveError('沒有基準包')
    odd = [n for n in names if pack_kind(n) is None]
    if odd:
        raise ArchiveError(f'inputs/ 下有不認得的目錄：{odd[:3]}', 3)
    by_prev = {}; info = {}
    for n in names:
        mb = (root / n / 'MANIFEST.json').read_bytes(); man = json.loads(mb)
        if man.get('format') != FORMAT or man.get('date') != n or man.get('kind', pack_kind(n)) != pack_kind(n):
            raise ArchiveError(f'雜湊鏈斷在 {n}（格式、名稱或種類不符）', 3)
        info[n] = (man, sha_b(mb))
        by_prev.setdefault(man['prev_manifest_sha256'], []).append(n)
    out = []; prev = None
    while True:
        nxt = by_prev.get(prev, [])
        if len(nxt) > 1:
            raise ArchiveError(f'雜湊鏈分岔：{nxt}', 3)
        if not nxt:
            break
        n = nxt[0]
        if not out and n != '_init':
            raise ArchiveError('雜湊鏈的第一包不是基準包', 3)
        man, msha = info[n]
        if full:
            d = root / n; listed = {e['path']: e for e in man['files']}
            actual = {x.relative_to(d).as_posix() for x in d.rglob('*') if x.is_file()} - {'MANIFEST.json'}
            if set(listed) != actual:
                raise ArchiveError(f'{n} 目錄內容與 MANIFEST 不符', 3)
            for rel, e in listed.items():
                b = (d / rel).read_bytes()
                if sha_b(b) != e['sha256'] or len(b) != e['bytes']:
                    raise ArchiveError(f'{n}/{rel} 的 sha256 與 MANIFEST 不符', 3)
        out.append((n, pack_kind(n), man, msha)); prev = msha
    if len(out) != len(names):
        raise ArchiveError(f'雜湊鏈斷了：{sorted(set(names) - {x[0] for x in out})[:3]} 不在鏈上', 3)
    return out


# ---------------------------------------------------------------- 日曆（A1）
def expand_md(text, year):
    """'2月2日及2月3日' / '2月4、5日' → 日期 list。"""
    out = []
    for m in re.finditer(r'(\d{1,2})月(\d{1,2}日?(?:\s*[、及和]\s*\d{1,2}(?!\d|\s*月)日?)*)', text):
        for dd in re.findall(r'\d{1,2}', m.group(2)):
            try:
                out.append(dt.date(year, int(m.group(1)), int(dd)))
            except ValueError:
                pass
    return out


def _weekdays(Y, closed):
    d = dt.date(Y, 1, 1); out = []
    while d.year == Y:
        if d.weekday() < 5 and d not in closed:
            out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


def twse_scheduled(b, Y):
    """證交所 holidaySchedule JSON → 該年排定開市日（寫死規則；見檔頭）。"""
    try:
        d = json.loads(b.decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        raise ArchiveError('證交所年度檔不是 JSON', 2)
    if d.get('stat') != 'ok' or int(d.get('queryYear', 0)) != Y or not d.get('data'):
        raise ArchiveError('證交所年度檔的年份或狀態不符，或沒有資料', 2)
    closed = set()
    for row in d['data']:
        day = dt.date.fromisoformat(row[0]); name, desc = row[1], (row[2] if len(row) > 2 else '')
        if day.year != Y:
            raise ArchiveError(f'證交所年度檔內有別年的日期：{row[0]}', 7)
        if '補行' in name + desc and '交易' in name + desc and '不交易' not in name + desc:
            raise ArchiveError(f'證交所公告有補行交易（規則外）：{row[0]}', 7)
        if '開始交易' in name or '最後交易' in name:
            if day.weekday() >= 5:
                raise ArchiveError(f'證交所公告週末開市（規則外）：{row[0]}', 7)
            if '無交易' in desc:
                closed |= {x for x in expand_md(desc, Y)}
            continue
        closed.add(day)
    return _weekdays(Y, closed)


def tpex_scheduled(b, Y):
    """櫃買 bulletin/tradingDate JSON（內含 HTML 表）→ 該年排定開市日（同一規則；股票交易系統最後交易日列說明中的僅給付結算日算休市）。"""
    try:
        h = json.loads(b.decode('utf-8'))['data']['html']
    except (UnicodeDecodeError, ValueError, KeyError, TypeError):
        raise ArchiveError('櫃買年度檔不是預期的 JSON', 2)
    title = re.sub(r'<[^>]+>', '', h.split('</table>')[0])
    m = re.search(r'民國(\d+)年', title)
    if not m or int(m.group(1)) + 1911 != Y:
        raise ArchiveError('櫃買年度檔的年份不符', 2)
    cells = lambda r: [re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', c))).strip() for c in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', r, re.S)]
    closed = set(); last = None
    for r in re.findall(r'<tr[^>]*>(.*?)</tr>', h, re.S):
        c = cells(r)
        if not c or c[0] == '紀念節日名稱' or '開（休）市日期表' in c[0]:
            continue
        if re.match(r'^(\d{1,2}月\d{1,2}日\s*)+$', c[0]):
            name, rest = last, c
        else:
            name, rest = c[0], c[1:]; last = name
        if not rest:
            continue
        desc = ' '.join(rest[2:])
        if re.search(r'星期六\s*[）)]\s*補行交易', desc):
            raise ArchiveError('櫃買公告有補行交易（規則外）', 7)
        dates = []
        for mm in re.finditer(r'(?:(\d{2,3})年)?(\d{1,2})月(\d{1,2})日', rest[0]):
            dates.append(dt.date(int(mm.group(1)) + 1911 if mm.group(1) else Y, int(mm.group(2)), int(mm.group(3))))
        if '開始交易' in name or '最後交易' in name:
            if '最後交易' in name and '股票' in name and ('無交易' in desc or '給付結算' in desc):
                closed |= set(expand_md(desc, Y))
            continue
        closed |= {x for x in dates if x.year == Y}
    return _weekdays(Y, closed)


def calendar_state(ch):
    """回傳 dict(init_end, base=[基準包日曆], years={Y: [排定開市日]}, closures={日期})。"""
    root_init = ch[0][2]
    st = dict(init_end=root_init['init_end'], years={}, closures=set())
    for n, kind, man, _ in ch:
        if kind == 'year':
            st['years'][int(n[6:])] = man['scheduled']
        elif kind == 'closure':
            st['closures'].add(man['closure_date'])
    return st


def actual_days(st, F):
    """（基準包止日, …] 的實際開市日（依年度檔扣補記），以及需要年度檔的第一年。年度檔須從基準包止日次日那一年起逐年連續。"""
    y0 = (dt.date.fromisoformat(st['init_end']) + dt.timedelta(days=1)).year
    out = []; y = y0
    while y in st['years']:
        out += [d for d in st['years'][y] if d > st['init_end'] and d not in st['closures']]
        y += 1
    return out


def last_day(ch):
    days = [n for n, k, _, _ in ch if k == 'day']
    return days[-1] if days else ch[0][2]['init_end']


def next_due(ch):
    st = calendar_state(ch); act = actual_days(st, None); last = last_day(ch)
    return next((d for d in act if d > last), None), act, last


def unscheduled_upstream_days(upstream, commit, ch, lo, hi):
    """R2、R7（D-232）：上游該 commit 在 (lo, hi] 有日 K、卻不是實際開市日（年度檔扣補記）的日子；只看已有年度檔的年份。"""
    st = calendar_state(ch); act = set(actual_days(st, None))
    ls = git(upstream, 'ls-tree', commit, 'data/universe/daily/').stdout.decode().strip()
    names = [l.split('\t')[1].rsplit('/', 1)[1] for l in ls.split('\n')] if ls else []
    return sorted(n[:10] for n in names if n.endswith('.csv') and DATE_RE.match(n[:10]) and lo < n[:10] <= hi
                  and n[:10] not in act and int(n[:4]) in st['years'])


# ---------------------------------------------------------------- 出處與收件
def official_source(F, path, fmt, D, keys=SOURCE_KEYS):
    """N7、N8：結構化官方出處。回傳 (出處 dict, (封存檔名, 存檔檔案 bytes))。任何不符即拒絕（結束碼 4＝當日記缺）。"""
    try:
        src = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        raise ArchiveError(f'官方出處檔讀不到或不是 JSON：{path}', 4)
    if not isinstance(src, dict) or src.get('format') != fmt or src.get('date') != D:
        raise ArchiveError(f'官方出處檔格式不是 {fmt} 或日期不是 {D}', 4)
    miss = [k for k in keys if not str(src.get(k) or '').strip()]
    if miss:
        raise ArchiveError(f'官方出處缺欄：{miss}', 4)
    try:
        if dt.date.fromisoformat(src['announce_date']).isoformat() != src['announce_date'] or src['announce_date'] > D:
            raise ValueError
    except ValueError:
        raise ArchiveError('官方出處的公告日格式不符或晚於當日', 4)
    return src, evidence(F, src['archive_file'], src['archive_sha256'], 4)


def evidence(F, name, want_sha, code):
    root = (Path(F) / 'evidence').resolve(); ev = (root / name).resolve()
    if root not in ev.parents or not ev.is_file():
        raise ArchiveError(f'出處的存檔檔案不在 evidence/ 下：{name}', code)
    b = ev.read_bytes()
    if sha_b(b) != want_sha:
        raise ArchiveError(f'出處的存檔檔案 sha256 不符：{name}', code)
    return (f'evidence_{ev.name}', b)


def mon_receipt(F, rc, kind, D, evidence_sha, code=4):
    """MON 收件檔須已存在（receipts/ 下）、雜湊相符（rc 有給 sha256 時）、format GOV07C-RECEIPT-1、種類與日期相符、引用同一存檔雜湊。
    回傳 (收件檔 sha256, (封存檔名, bytes))。"""
    if isinstance(rc, str):
        rc = dict(file=rc)
    if not isinstance(rc, dict) or not rc.get('file'):
        raise ArchiveError('須附 MON 收件檔（mon_receipt.file、sha256）', code)
    root = (Path(F) / 'receipts').resolve(); f = (root / rc['file']).resolve()
    if root not in f.parents or not f.is_file() or ('sha256' in rc and sha_f(f) != rc['sha256']) or not rc.get('sha256', 'x'):
        raise ArchiveError('MON 收件檔不存在或 sha256 不符', code)
    if f.read_bytes().startswith(b'\xef\xbb\xbf'):
        raise ArchiveError('MON 收件檔有 BOM（須 UTF-8 不含 BOM；D-243）', code)
    try:
        r = json.loads(f.read_text(encoding='utf-8'))
    except ValueError:
        raise ArchiveError('MON 收件檔不是 JSON', code)
    if r.get('format') != 'GOV07C-RECEIPT-1' or r.get('kind') != kind or r.get('date') != D or r.get('evidence_sha256') != evidence_sha:
        raise ArchiveError('MON 收件檔的格式、種類、日期或所引雜湊不符', code)
    b = f.read_bytes()
    return sha_b(b), (f'mon_receipt_{f.name}', b)


# ---------------------------------------------------------------- 營收版本帳（S3）
def ledger_state(F):
    led = Path(F) / 'revenue'; out = {}
    for n in LEDGER_FILES:
        b = (led / n).read_bytes() if (led / n).is_file() else b''
        out[n] = dict(bytes=len(b), sha256=sha_b(b))
    return out


def check_ledger(F, ch):
    """版本帳三檔在兩包之間只准在尾端加列：現檔前段須等於最近一包所記。"""
    rec = next((man['revenue_ledger'] for _, _, man, _ in reversed(ch) if 'revenue_ledger' in man), None)
    if rec is None:
        return
    led = Path(F) / 'revenue'
    for n, e in rec.items():
        b = (led / n).read_bytes() if (led / n).is_file() else b''
        if len(b) < e['bytes'] or sha_b(b[:e['bytes']]) != e['sha256']:
            raise ArchiveError(f'營收版本帳 {n} 在上一包之後被改動（不是只在尾端加列）', 3)


def last_ingest_utc(F):
    return max((r['upstream_commit_utc'] for r in read_rows(Path(F) / 'revenue' / 'REV_INGEST_LOG.csv')), default='')


def ingest(F, upstream, commit, base_last, now, notes):
    """營收收件；commit 比已收件的還舊時不收（避免以舊版彙總表倒回更正值），記一筆註記。"""
    c_utc = fwd_revenue.iso(git(upstream, 'show', '-s', '--format=%cI', commit).stdout.decode().strip())
    if c_utc < last_ingest_utc(F):
        notes.append('revenue_ingest_skipped_older_commit'); return None
    r = fwd_revenue.ingest(upstream, commit, Path(F) / 'revenue', base_last, now)
    if r['skipped']['esb_files'] or r['skipped']['esb_rows']:
        notes.append(f'revenue_esb_skipped: files {r["skipped"]["esb_files"]}, rows {r["skipped"]["esb_rows"]}')
    return r


def base_last_month(F):
    return max(x[:7] for x in (Path(F) / 'inputs' / '_init' / 'REV_BASE.csv').read_text(encoding='utf-8').split('\n')[1:] if x)


# ---------------------------------------------------------------- 補列包（GOV07C-AMEND-1；governance/GOV07c_AMEND_SPEC.txt；D-237 ③）
def canon_sha(obj):
    """amend 物件的雜湊（MON 收件檔 evidence_sha256 所引；與 fwd_inputs.canon_sha 相同寫法）：鍵排序、緊湊分隔、UTF-8。"""
    return sha_b(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8'))


def taipei_date(now):
    return (dt.datetime.strptime(now, '%Y-%m-%dT%H:%M:%SZ') + dt.timedelta(hours=8)).date().isoformat()


def deadline_of(ch, D):
    """5.1：D 之後第 10 個實際開市日（年度檔扣補記）；其後年度檔未封存、導不出 → None。"""
    after = [d for d in actual_days(calendar_state(ch), None) if d > D]
    return after[9] if len(after) >= 10 else None


def pending_state(F):
    """amend_pending/ 各紀錄的狀態：open、amended、withdrawn、deadline（由 AMEND_PENDING_LOG.csv 只增列導出）。"""
    st = {}
    for r in read_rows(Path(F) / 'AMEND_PENDING_LOG.csv'):
        if r['event'] == 'opened':
            st[r['pending']] = dict(date=r['date'], cls=r['class'], status='open', sha256=r['sha256'], opened_utc=r['utc'])
        elif r['pending'] in st and st[r['pending']]['status'] == 'open':
            st[r['pending']]['status'] = r['event']
    return st


def open_pending(F, D, cls, source, commit, items, ch, now):
    """開一筆待補列紀錄（只開不改；不自動改任何資料）。回傳紀錄名。"""
    pd_ = Path(F) / 'amend_pending'; pd_.mkdir(parents=True, exist_ok=True)
    k = 1 + len(list(pd_.glob(f'{D}.{cls}.*.json')))
    name = f'{D}.{cls}.{k}.json'
    rec = dict(format='GOV07C-AMEND-PENDING-1', date=D, cls=cls, k=k, opened_utc=now, deadline_trading_day=deadline_of(ch, D),
               trigger=dict(program='fwd_archive.py', program_sha256=sha_f(HERE / 'fwd_archive.py'), source=source, upstream_commit=commit, items=items))
    b = (json.dumps(rec, ensure_ascii=False, indent=1, sort_keys=True) + '\n').encode('utf-8')
    with open(pd_ / name, 'xb') as fh:
        fh.write(b)
    append(Path(F) / 'AMEND_PENDING_LOG.csv', PENDING_COLS, [now, name, D, cls, 'opened', source, sha_b(b)])
    return name


def pending_items(F):
    out = set()
    for f in sorted((Path(F) / 'amend_pending').glob('*.json')) if (Path(F) / 'amend_pending').is_dir() else []:
        out |= set(json.loads(f.read_text(encoding='utf-8'))['trigger']['items'])
    return out


def sealed_daily_blob(man, D):
    e = next((x for x in man['files'] if x['path'] == f'daily_{D}.csv'), None)
    src = (e or {}).get('source') or ''
    return src.rsplit('@', 1)[1] if src.startswith('upstream ') and '@' in src else None


def scan_late_events(F, upstream, commit, ch, now):
    """4.1 (C)：上游事件目錄中所屬日 ≤ 最後已封存日、卻不在任何已封存包（每日包或補列包所記 event_files）內的事件檔（含同名檔被改寫）
    → 依所屬交易日（事件日當天或其後第一個實際開市日；A5）開待補列紀錄。沒有 event_files 紀錄的包所屬的日子不判（舊格式）。
    D-247 B1：開紀錄前以 regen_c（cmd_amend 同一算法）重算該日事件列；與現行內容相同 → COMPARE_LOG 記一列 event_rewrite_same_rows
    （upstream_blob 欄＝該日候選事件檔「路徑@blob」排序後以空白連接的 sha256；同一組只記一次），不開紀錄。"""
    init_end = ch[0][2]['init_end']; P = last_day(ch)
    if P == init_end:
        return []
    sealed, unknown, days = set(), set(), []
    for n, k, man, _ in ch:
        if k in ('day', 'amend'):
            if 'event_files' in man:
                sealed |= set(man['event_files'])
            elif k == 'day':
                unknown.add(n)
        if k == 'day':
            days.append(n)
    seen = pending_items(F); late = {}
    for sub in EVENT_DIRS:
        ls = git(upstream, 'ls-tree', commit, f'data/universe/{sub}/').stdout.decode().strip()
        for l in (ls.split('\n') if ls else []):
            nm = l.split('\t')[1].rsplit('/', 1)[1]; key = f'{sub}/{nm}@{l.split()[2]}'
            if not (nm.endswith('.csv') and DATE_RE.match(nm[:10]) and init_end < nm[:10] <= P) or key in sealed or key in seen:
                continue
            own = next((d for d in days if d >= nm[:10]), None)
            if own and own not in unknown:
                late.setdefault(own, []).append(key)
    logged = {(r['date'], r['upstream_blob']) for r in read_rows(Path(F) / 'COMPARE_LOG.csv') if r['status'] == 'event_rewrite_same_rows'}
    out = []
    for D, v in sorted(late.items()):
        ks = sha_b(' '.join(sorted(v)).encode('utf-8'))
        if (D, ks) in logged:
            continue
        try:                                                 # D-247 B1：先以 cmd_amend 同一算法重算；列與現行內容相同（只改位元組）→ 只記一列、不開紀錄
            same = not regen_c(F, ch, upstream, commit, D)[0]
        except ArchiveError:
            same = False                                     # 0050 事件、少列改列、解析失敗：照開，由 cmd_amend 停 7
        if same:
            append(Path(F) / 'COMPARE_LOG.csv', COMPARE_COLS, [D, 'event_rewrite_same_rows', '', '', '', '', sha_f(HERE / 'fwd_archive.py'), now, commit, '', ks])
        else:
            out.append(open_pending(F, D, 'C', 'late_event', commit, sorted(v), ch, now))
    return out


def scan_rewrites(F, upstream, commit, ch, now):
    """3.1 (a) (E)：上游 commit 的 data/universe/daily/<D>.csv 與已封存首見版 blob 不同（改寫或刪除）的已封存日 → COMPARE_LOG 一列（upstream_rewrite）
    並開待補列紀錄。上游新內容只是觸發，不作更正內容（D-200 ④）。同一 (D, 上游 blob) 只記一次；該日更正窗已關者只記 COMPARE_LOG。"""
    ls = git(upstream, 'ls-tree', commit, 'data/universe/daily/').stdout.decode().strip()
    up = {l.split('\t')[1].rsplit('/', 1)[1]: l.split()[2] for l in ls.split('\n')} if ls else {}
    logged = {(r['date'], r['upstream_blob']) for r in read_rows(Path(F) / 'COMPARE_LOG.csv')}
    closed = {(r['date'], r['class']) for r in read_rows(Path(F) / 'DEADLINE_LOG.csv')}
    opened = {(v['date'], v['cls']) for v in pending_state(F).values() if v['status'] == 'open'}
    out = []
    for n, k, man, _ in ch:
        sb = sealed_daily_blob(man, n) if k == 'day' else None
        if sb is None:
            continue
        ub = up.get(f'{n}.csv') or 'deleted'
        if ub == sb or (n, ub) in logged:
            continue
        st = 'upstream_rewrite' if (n, 'E') not in closed else 'upstream_rewrite_after_window'
        append(Path(F) / 'COMPARE_LOG.csv', COMPARE_COLS, [n, st, '', '', '', '', sha_f(HERE / 'fwd_archive.py'), now, commit, sb, ub])
        if st == 'upstream_rewrite' and (n, 'E') not in opened:
            out.append(open_pending(F, n, 'E', 'upstream_rewrite', commit, [f'daily/{n}.csv@{ub}'], ch, now))
    return out


def deadline_check(F, ch, now):
    """5.2、5.3：逾期的待補列紀錄寫 DEADLINE_LOG（C＝照 9.2(c) 記資料中斷、本題以未完成結案；E＝關閉該日更正窗、首見版照舊）；
    其餘印剩幾個交易日。回傳 (說明列, 是否已有 C 類逾期)。期限＝第 10 個實際開市日台北 24:00（D-237 ②）。"""
    today = taipei_date(now); act = actual_days(calendar_state(ch), None); lines = []
    for name, v in sorted(pending_state(F).items()):
        if v['status'] != 'open':
            continue
        dl = deadline_of(ch, v['date'])
        if dl is None:
            lines.append(f'amend_pending {name} 期限日導不出（其後年度檔未封存）')
        elif today > dl:
            out = 'incomplete_close' if v['cls'] == 'C' else 'window_closed'
            append(Path(F) / 'DEADLINE_LOG.csv', DEADLINE_COLS, [now, name, v['cls'], v['date'], dl, v['sha256'], out])
            append(Path(F) / 'AMEND_PENDING_LOG.csv', PENDING_COLS, [now, name, v['date'], v['cls'], 'deadline', out, v['sha256']])
            lines.append(f'deadline {name} {out}（期限 {dl}）')
        else:
            lines.append(f'amend_pending {name} 剩 {len([d for d in act if today <= d <= dl])} 個交易日（期限 {dl} 台北 24:00）')
    return lines, any(r['class'] == 'C' for r in read_rows(Path(F) / 'DEADLINE_LOG.csv'))


def effective(F, ch, D, path):
    """D 那一天某個檔的現行內容（原每日包，或鏈上最後一個取代它的補列包）。回傳 bytes 或 None。"""
    f = Path(F) / 'inputs' / D / path; b = f.read_bytes() if f.is_file() else None
    for n, k, man, _ in ch:
        if k == 'amend' and n[:10] == D and any(x['path'] == path for x in man['amend']['replaced_files']):
            b = (Path(F) / 'inputs' / n / path).read_bytes()
    return b


def amend_sources(F, path, today):
    try:
        srcs = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError, TypeError):
        raise ArchiveError('官方出處檔讀不到或不是 JSON list（--sources）')
    if not isinstance(srcs, list) or not srcs:
        raise ArchiveError('補列須附官方出處（草稿 9.2(c)、9.6）')
    ev = []
    for s in srcs:
        miss = [k for k in AMEND_SOURCE_KEYS if not str((s or {}).get(k) or '').strip()]
        if miss or s['agency'] not in OFFICIAL_AGENCIES:
            raise ArchiveError(f'補列出處缺欄或機關不是證交所、櫃買中心、公開資訊觀測站：{miss or s["agency"]}')
        if not (DATE_RE.match(s['announce_date']) and s['announce_date'] <= today):
            raise ArchiveError('補列出處的公告日格式不符或晚於今日')
        ev.append(evidence(F, s['archive_file'], s['archive_sha256'], 2))
    return srcs, ev


def rows_0050(b):
    """日 K（DAILY_COLS）中 stock_id＝0050 的列；D-247 B2 新舊比對用。各欄逐字，只有 change 欄以數值比
    （fwd_official 依規則把漲跌寫成 Python float 字串，例 -0.50 → -0.5；引擎與 0050 含息序列都不讀此欄）。"""
    lines = b.decode('utf-8').split('\n'); h = lines[0].split(',')
    i, j = (h.index('stock_id'), h.index('change')) if 'stock_id' in h and 'change' in h else (2, 11)
    out = []
    for x in lines[1:]:
        f = x.split(',')
        if len(f) > max(i, j) and f[i] == '0050':
            try:
                f[j] = repr(float(f[j])) if f[j] else ''
            except ValueError:
                pass
            out.append(f)
    return out


def regen_c(F, ch, upstream, commit, D):
    """(C) 類重算（cmd_amend 與 scan_late_events 共用同一算法；D-247 B1）：以上游 commit 中所屬日落在 (前一實際開市日, D] 的事件檔，
    經 fwd_events 重算 D 的 twt49u／reduce 列，與現行內容（effective）比。回傳 (要取代的檔 [(path, old_sha, new_bytes, source)], event_files)；
    列完全相同 → 回傳空清單。0050 事件或列改變、少列改列、事件檔解析失敗 → ArchiveError 7。"""
    F = Path(F); rep = []
    act = actual_days(calendar_state(ch), None); P = max([ch[0][2]['init_end']] + [d for d in act if d < D])
    evb, seen = {}, []
    for sub in EVENT_DIRS:
        ls = git(upstream, 'ls-tree', commit, f'data/universe/{sub}/').stdout.decode().strip()
        for l in (ls.split('\n') if ls else []):
            nm = l.split('\t')[1].rsplit('/', 1)[1]
            if nm.endswith('.csv') and DATE_RE.match(nm[:10]) and P < nm[:10] <= D:
                bb, sb = blob(upstream, commit, f'data/universe/{sub}/{nm}')
                evb.setdefault(nm[:10], {})[sub] = (bb, sb); seen.append(f'{sub}/{nm}@{sb}')
    old_ev = {}
    for it in json.loads((F / 'inputs' / D / 'MANIFEST.json').read_text(encoding='utf-8')).get('event_files', []):
        pth, bs = it.rsplit('@', 1); sub, nm = pth.split('/')
        old_ev.setdefault(nm[:10], {})[sub] = (git(upstream, 'cat-file', 'blob', bs).stdout, bs)
    try:
        e50 = lambda m: [x for e in sorted(m) for x in fwd_events.e50_events(m[e].get('exright', (None,))[0], m[e].get('etfsplit', (None,))[0], e)]
        if e50(evb) != e50(old_ev):                      # 0050 事件連動其後各日含息列與狀態，一包一日補不到（規格 2.3）
            raise ArchiveError('晚到的是 0050 除息或分割事件：補列會連動其後各日的 0050 含息列，本版不支援，停下報總監', 7)
        new = {f'twt49u_{D}.csv': [x for e in sorted(evb) for x in fwd_events.exright_rows(evb[e].get('exright', (None,))[0], e)],
               f'reduce_{D}.csv': [x for e in sorted(evb) for x in fwd_events.reduce_rows(evb[e].get('reduce', (None,))[0], evb[e].get('parvalue', (None,))[0], e)]}
    except fwd_events.EventError as e:
        raise ArchiveError(f'事件：{e}', 7)
    hdr = {f'twt49u_{D}.csv': fwd_events.TW_HEADER, f'reduce_{D}.csv': fwd_events.RD_HEADER}
    for pth, rows in sorted(new.items()):
        ob = effective(F, ch, D, pth)
        orows = [x for x in ob.decode('utf-8').split('\n')[1:] if x] if ob is not None else []
        if rows == orows:
            continue
        if not set(orows) <= set(rows):
            raise ArchiveError(f'{pth}：上游重算後少了已封存的事件列（改寫或刪除，不是晚到）：停下報 MON', 7)
        if any(x.split(',')[1] == '0050' for x in set(rows) - set(orows)):
            raise ArchiveError('晚到的事件列含 0050：本版不支援，停下報總監', 7)
        nb = (hdr[pth] + '\n' + ''.join(x + '\n' for x in rows)).encode('utf-8')
        rep.append((pth, sha_b(ob) if ob is not None else None, nb, f'upstream event files @{commit}'))
    return rep, seen


def cmd_amend(a):
    """補列包（GOV07C-AMEND-1）。只補已封存每日包 D 的 (C) 事件檔或 (E) 整個日 K；須有程式自動開的待補列紀錄、期限內、官方出處、MON 收件檔。
    --preview 只印 amend 物件雜湊（MON 收件檔的 evidence_sha256）。"""
    F = Path(a.forward); now = utcnow(a.now); recover(F); ch = chain(F); D = a.date; cls = a.cls
    if cls not in ('C', 'E'):
        raise ArchiveError('補列包只適用 (C) 晚到事件與 (E) 首見日 K 更正；(A)(B) 另立 ruleupd、(D) 照 9.6 程序 6 改程式常數、月營收不得補列（3.8(b)）、'
                           '日曆用年度檔與休市補記（規格 2.2）')
    days = {n: msha for n, k, _, msha in ch if k == 'day'}
    if D not in days:
        raise ArchiveError(f'{D} 沒有已封存的每日包：補列只補已封存的日子；缺日照 9.2(c) 三條補齊路（規格 2.2）')
    lines, _ = deadline_check(F, ch, now)
    if any(r['date'] == D and r['class'] == cls for r in read_rows(F / 'DEADLINE_LOG.csv')):
        raise ArchiveError(f'{D} 的 {cls} 類補列期限已過，不再接受（規格 5.2）')
    dl = deadline_of(ch, D); today = taipei_date(now)
    if dl is None:
        raise ArchiveError(f'{D} 的期限日導不出（其後年度檔未封存）')
    pend = sorted(n for n, v in pending_state(F).items() if v['status'] == 'open' and v['date'] == D and v['cls'] == cls)
    if not pend:
        raise ArchiveError(f'{D} 沒有程式自動開的 {cls} 類待補列紀錄（觸發只限上游改寫、晚到事件偵測；不得由人觸發，規格 3.1、4.1）')
    srcs, ev = amend_sources(F, a.sources, today)
    name = f'{D}.amend{1 + sum(1 for n, k, _, _ in ch if k == "amend" and n[:10] == D)}'
    rep, extra, conv, commit = [], {}, None, None
    if cls == 'C':
        if not a.commit:
            raise ArchiveError('C 類須給 --commit（含晚到事件檔的上游 commit）')
        commit = git(a.upstream, 'rev-parse', a.commit).stdout.decode().strip()
        items = set()
        for p in pend:
            items |= set(json.loads((F / 'amend_pending' / p).read_text(encoding='utf-8'))['trigger']['items'])
        for it in sorted(items):
            pth, bs = it.rsplit('@', 1)
            if git(a.upstream, 'ls-tree', commit, f'data/universe/{pth}').stdout.decode().split()[2:3] != [bs]:
                raise ArchiveError(f'--commit 不含待補列紀錄所列的事件檔 {it}')
        rep, seen = regen_c(F, ch, a.upstream, commit, D)
        extra['event_files'] = sorted(seen)
    else:
        if not a.convert_record:
            raise ArchiveError('E 類須給 --convert-record（evidence/ 下的轉檔紀錄；轉檔程式 fwd_official.py）')
        root = (F / 'evidence').resolve(); rp = (root / a.convert_record).resolve()
        if root not in rp.parents or not rp.is_file():
            raise ArchiveError(f'轉檔紀錄不在 evidence/ 下：{a.convert_record}')
        rb = (f'evidence_{rp.name}', rp.read_bytes()); rec = json.loads(rb[1])
        if rec.get('format') != 'GOV07C-CONVERT-1' or rec.get('date') != D or rec.get('program') != CONVERTER or rec.get('program_sha256') != sha_f(HERE / CONVERTER):
            raise ArchiveError('轉檔紀錄格式或日期不符，或轉檔程式不是登記的那一支（雜湊不符；不得人工編輯，規格 3.4）')
        out = evidence(F, rec['output_file'], rec['output_sha256'], 2)
        osha = {s['archive_file']: s['archive_sha256'] for s in srcs}
        cur = effective(F, ch, D, f'daily_{D}.csv')
        roles = {}
        for x in rec.get('inputs', []):
            ev.append(evidence(F, x['file'], x['sha256'], 2)); roles[x['role']] = x
            if x['role'] in ('twse', 'tpex') and osha.get(x['file']) != x['sha256']:
                raise ArchiveError(f'轉檔的官方原始檔 {x["file"]} 不在官方出處清單內')
            if x['role'] == 'carry' and x['sha256'] != sha_b(cur):
                raise ArchiveError('轉檔沿用欄位所據的日 K 不是現行版本')
        if not {'twse', 'tpex', 'carry'} <= set(roles):
            raise ArchiveError('轉檔紀錄須含 twse、tpex 官方原始檔與 carry（現行日 K）')
        try:
            if not count_rows(out[1], D)[2]:
                raise ArchiveError('沒有 0050 一列', 2)
        except ArchiveError as e:
            raise ArchiveError(f'更正後日 K 收件不符：{e}', 2)
        if rows_0050(out[1]) != rows_0050(cur):            # D-247 B2：0050 含息列由首見日 K 算出並累積，一包一日補不到
            raise ArchiveError('更正後日 K 的 0050 列與現行版不同：會使 0050 含息序列與日 K 不一致，本版不支援，停下報總監', 7)
        if out[1] == cur:
            raise ArchiveError('官方原始檔轉出的日 K 與現行版本相同：不寫補列包（規格 3.5；由 MON 以收件結束待補列紀錄）')
        rep.append((f'daily_{D}.csv', sha_b(cur), out[1], f'{CONVERTER} evidence/{rec["output_file"]}'))
        ev.append(rb); conv = dict(program=CONVERTER, sha256=rec['program_sha256'], record_file=a.convert_record, record_sha256=sha_b(rb[1]))
    if not rep:
        raise ArchiveError('重算後與已封存內容相同：沒有可補列的內容（由 MON 以收件結束待補列紀錄）')
    am = dict(format='GOV07C-AMEND-1', pack=name, target_pack=dict(name=D, manifest_sha256=days[D]), earliest_data_date=D,
              trigger=dict(program='fwd_archive.py', program_sha256=sha_f(HERE / 'fwd_archive.py'),
                           pending=[dict(file=p, sha256=sha_f(F / 'amend_pending' / p)) for p in pend]),
              replaced_files=[dict(path=p, old_sha256=o, new_sha256=sha_b(b)) for p, o, b, _ in rep], official_sources=srcs, converter=conv,
              deadline_trading_day=dl, **{'class': cls})
    ev_sha = canon_sha(am)
    if a.preview:
        return json.dumps(dict(pack=name, evidence_sha256=ev_sha, deadline_trading_day=dl, replaced=[p for p, _, _, _ in rep]), ensure_ascii=False, sort_keys=True)
    if not a.receipt:
        raise ArchiveError('補列包須附 MON 收件檔（--receipt；kind amend、evidence_sha256＝--preview 印出的雜湊、pack＝包名）')
    rsha, rf = mon_receipt(F, a.receipt, 'amend', D, ev_sha, code=2)
    if json.loads(rf[1]).get('pack') != name:
        raise ArchiveError(f'MON 收件檔的 pack 不是 {name}')
    am['mon_receipt'] = dict(file=rf[0], sha256=rsha)
    files = [(p, b, s) for p, _, b, s in rep] + [rf + ('receipts/',)]
    for nm_, eb in ev:
        if nm_ not in {x[0] for x in files}:
            files.append((nm_, eb, 'evidence/'))
    msha, _ = write_pack(F, name, 'amend', files, dict(extra, amend=am, notes=[]), ch[-1][3], now, a.upstream if commit else None, commit)
    for p in pend:
        append(F / 'AMEND_PENDING_LOG.csv', PENDING_COLS, [now, p, D, cls, 'amended', name, sha_f(F / 'amend_pending' / p)])
    append(F / 'AMEND_LOG.csv', AMEND_COLS, [name, cls, D, days[D], msha, ' '.join(pend), dl, now, rsha, '', '', '', '', ''])
    return '\n'.join([f'amend {name} {msha}'] + lines)


def cmd_amend_withdraw(a):
    """5.2 末段：待補列紀錄只能由 MON 收件撤回（例：官方原始檔與首見版相符，3.5）。收件 kind amend_withdraw、date＝D、evidence_sha256＝紀錄檔 sha256。"""
    F = Path(a.forward); now = utcnow(a.now); v = pending_state(F).get(a.pending)
    if not v or v['status'] != 'open':
        raise ArchiveError(f'沒有未結的待補列紀錄 {a.pending}')
    rsha, _ = mon_receipt(F, a.receipt, 'amend_withdraw', v['date'], v['sha256'], code=2)
    append(F / 'AMEND_PENDING_LOG.csv', PENDING_COLS, [now, a.pending, v['date'], v['cls'], 'withdrawn', f'receipt {Path(a.receipt).name} {rsha}', v['sha256']])
    return f'withdrawn {a.pending}'


def cmd_amend_replay(a):
    """6.2、6.3：補列包封存後的新舊並列。新重播輸出須在 <F>/outputs_amend/<包名>/new/、組裝含本包；舊輸出只記路徑與逐檔 sha256（old.json，不複製不改）；
    前綴檢查（fwd_prefix surge --forward F）須為 PASS_B，否則記一列並停（7）報 MON。紀錄寫 AMEND_REPLAY_LOG.csv（只增；AMEND_LOG 一包一列不改）。"""
    F = Path(a.forward); now = utcnow(a.now); P = a.pack
    if not any(r['pack'] == P for r in read_rows(F / 'AMEND_LOG.csv')):
        raise ArchiveError(f'AMEND_LOG 沒有 {P}')
    base = (F / 'outputs_amend' / P).resolve(); new = Path(a.new).resolve(); old = Path(a.old).resolve()
    if new != base / 'new' or not (new / 'nav.csv').is_file() or not (old / 'nav.csv').is_file():
        raise ArchiveError('新重播輸出須在 outputs_amend/<包名>/new/，新舊兩邊都須有 nav.csv')
    if (base / 'old.json').exists():
        raise ArchiveError(f'{P} 已記過新舊並列（只追加）')
    asm = json.loads(Path(a.new_assembly).read_text(encoding='utf-8')); env = json.loads((new / 'ENV.json').read_text(encoding='utf-8'))
    if env.get('assembly_sha256') != sha_f(a.new_assembly) or P not in [x[0] for x in asm.get('chain', [])]:
        raise ArchiveError('新重播的組裝不含本補列包，或 ENV.json 所記組裝雜湊不符')
    db = Path(a.prefix_detail).read_bytes(); det = json.loads(db)
    files = {x.relative_to(old).as_posix(): sha_f(x) for x in sorted(old.rglob('*')) if x.is_file()}
    ob = (json.dumps(dict(format='GOV07C-AMEND-OLD-1', pack=P, old_dir=str(old), files=files), ensure_ascii=False, indent=1, sort_keys=True) + '\n').encode('utf-8')
    with open(base / 'old.json', 'xb') as fh:
        fh.write(ob)
    st = det.get('status', '')
    append(F / 'AMEND_REPLAY_LOG.csv', REPLAY_COLS, [P, str(old), str(new), files['nav.csv'], sha_f(new / 'nav.csv'), st, sha_b(db), now])
    if st != 'PASS_B' or P not in (det.get('L0') or {}).get('amend_packs', []):
        return f'amend_replay {P} 前綴檢查 {st}（不是含本包的 PASS_B）：停下報 MON（草稿 9.1 第二層程式錯誤程序）', 7
    return f'amend_replay {P} PASS_B old_nav {files["nav.csv"][:12]} new_nav {sha_f(new / "nav.csv")[:12]}'


# ---------------------------------------------------------------- (A)(B) 規則表更新 ruleupd（GOV07C-RULEUPD-1；AMEND 規格第九節；D-250、D-251）
def table_diff(prev_b, new_b, table):
    """規則表新舊整檔比對（與 fwd_inputs.table_diff 同一寫法）：UTF-8、無 BOM、無雙引號、無 \\r、以 \\n 結尾、無空列、欄名相同；
    既有列只准原位逐字保留或原位更正，新列只准接在尾端；刪列一律拒絕（9.6 程序 3）；A 的 rev_month、B 的 (code, start_month) 不得重複。
    回傳 row_diff {added: [{row, new}], corrected: [{row, old, new}]}（row＝資料列序號，自 1 起；列內容為整列原字串）。"""
    try:
        if new_b.startswith(b'\xef\xbb\xbf') or b'"' in new_b or b'\r' in new_b or not new_b.endswith(b'\n'):
            raise ValueError
        P, N = prev_b.decode('utf-8').rstrip('\n').split('\n'), new_b.decode('utf-8').split('\n')[:-1]
    except (UnicodeDecodeError, ValueError):
        raise ValueError('規則表須 UTF-8、無 BOM、無雙引號與 \\r、以換行結尾')
    if not N or N[0] != P[0] or any(not x for x in N):
        raise ValueError('規則表欄名與前一版不同或有空列')
    h = N[0].split(','); kc = ('rev_month',) if table == 'A' else ('code', 'start_month')
    if any(k not in h for k in kc) or any(len(x.split(',')) != len(h) for x in N[1:]):
        raise ValueError(f'規則表欄數不符或缺鍵欄 {kc}')
    keys = [tuple(x.split(',')[h.index(k)] for k in kc) for x in N[1:]]
    if len(set(keys)) != len(keys):
        raise ValueError(f'規則表的鍵 {kc} 重複')
    if len(N) < len(P):
        raise ValueError('新版少了列：刪列一律拒絕（只准新增列或依官方更正公告原位更正）')
    out = dict(added=[dict(row=i, new=N[i]) for i in range(len(P), len(N))],
               corrected=[dict(row=i, old=P[i], new=N[i]) for i in range(1, len(P)) if N[i] != P[i]])
    if not out['added'] and not out['corrected']:
        raise ValueError('新版與前一版相同')
    return out


def ym_next(m, k=1):
    y, mo = int(m[:4]), int(m[5:7]) - 1 + k
    return f'{y + mo // 12:04d}-{mo % 12 + 1:02d}'


def table_calendar(F, ch):
    """基準包日曆＋（基準包止日之後）年度檔扣補記的實際開市日。"""
    base = [x for x in (Path(F) / 'inputs' / '_init' / 'calendar.csv').read_text(encoding='utf-8').split('\n')[1:] if x]
    return sorted(set(base) | set(actual_days(calendar_state(ch), None)))


def signal_day_of(cal, m):
    """營收月份 m 的訊號日（法定期限規則，與引擎 rev_avail_days 同）：次月 10 日（含）以後第一個交易日的下一個交易日；日曆導不出 → None。"""
    dl = f'{ym_next(m)}-10'
    i = next((k for k, d in enumerate(cal) if d >= dl), None)
    return cal[i + 1] if i is not None and i + 1 < len(cal) else None


def effective_signal_date(cal, table, h, rd):
    """9.2 effective_signal_date（程式導出、不由人填）：新增或更正列影響的最早營收月份 → 該月以法定期限規則導出的訊號日
    （例外表延長或 15 日期限都只會讓訊號日更晚，以法定規則取最早可能受影響的一日）。
    A：rev_month（更正取新舊較早）；B：新增列取 start_month；更正列只改 end_month 時取新舊 end_month 較早者的次月，其餘取新舊 start_month 較早者。"""
    col = lambda line, k: line.split(',')[h.index(k)]
    ms = []
    for x in rd['added']:
        ms.append(col(x['new'], 'rev_month' if table == 'A' else 'start_month'))
    for x in rd['corrected']:
        if table == 'A':
            ms += [col(x['old'], 'rev_month'), col(x['new'], 'rev_month')]
            continue
        o, n = x['old'].split(','), x['new'].split(',')
        only_end = all(a_ == b_ for i, (a_, b_) in enumerate(zip(o, n)) if h[i] not in ('end_month', 'name', 'category', 'source')) \
            and col(x['old'], 'end_month') != col(x['new'], 'end_month')
        if only_end:
            ms.append(ym_next(min(v for v in (col(x['old'], 'end_month'), col(x['new'], 'end_month')) if v)))
        else:
            ms += [col(x['old'], 'start_month'), col(x['new'], 'start_month')]
    if not ms or any(not MONTH_RE.match(m) for m in ms):
        raise ArchiveError(f'規則表新增或更正列的月份欄不是 YYYY-MM：{ms[:3]}')
    eff = signal_day_of(cal, min(ms))
    if eff is None:
        raise ArchiveError(f'{min(ms)} 的訊號日導不出（日曆不涵蓋；先封存年度檔）')
    return eff


def a_table_ext(table_b):
    """A 表 → {營收月: actual_deadline}：只取 apply＝1 的列（與引擎 cslib.deadline_exceptions 同）。"""
    rs = list(csv.DictReader(io.StringIO(table_b.decode('utf-8'))))
    return {r['rev_month'].strip(): r['actual_deadline'].strip() for r in rs if (r.get('apply') or '').strip() == '1'}


def chain_a_table(F, ch):
    """鏈上最新 A 表（最後一個 _ruleupd_A_v；沒有＝_init 登記版）的位元組。"""
    mine = [x[0] for x in ch if x[1] == 'ruleupd' and RULEUPD_RE.match(x[0]).group(1) == 'A']
    return (Path(F) / 'inputs' / (mine[-1] if mine else '_init') / RULE_FILES['A']).read_bytes()


def engine_signal_day(cal, m, ext):
    """R1（D-254）：與引擎 rev_avail_days(pit, DEADLINE_FIX) 同一規則——max(次月 10 日, 例外表 apply＝1 的 actual_deadline) 起第一個交易日的下一個交易日。"""
    return fwd_revenue.signal_day(cal, m, ext)


def snapshot_days(F, ch):
    """已封存（每日包內 rev_snap_<月>.csv，訊號日＝包日）與待封存區（revenue/pending/）的營收快照：[(月, 快照訊號日, 所在)]。"""
    out = []
    for n, k, _, _ in ch:
        if k == 'day':
            out += [(f.name[9:16], n, 'sealed') for f in sorted((Path(F) / 'inputs' / n).glob('rev_snap_*.csv'))]
    pend = Path(F) / 'revenue' / 'pending'
    for m in sorted(pend.glob('rev_snap_*.meta.json')) if pend.is_dir() else []:
        meta = json.loads(m.read_text(encoding='utf-8'))
        out.append((meta.get('month', ''), meta.get('signal_day', ''), 'pending'))
    return out


EVAL_ANCHOR = '2032-12-31'                                   # 與 fwd_judge.EVAL_ANCHOR 相同（評估日＝該年度檔排定開市日 ≤ 錨點、扣補記的最後一個實際交易日）
RULEUPD_CUTOFF_DAYS = 8                                      # D-252 ②（K2）：評估日後第 8 個實際交易日台北 24:00 之後拒收 ruleupd


def ruleupd_cutoff(ch):
    """回傳 (評估日 E, 拒收時點所屬交易日)；E 的年度檔未封存 → (None, None)；E 已導出但其後第 8 個交易日導不出 → (E, None)。"""
    st = calendar_state(ch)
    if int(EVAL_ANCHOR[:4]) not in st.get('years', {}):
        return None, None
    act = actual_days(st, None); E = max(d for d in act if d <= EVAL_ANCHOR)
    after = [d for d in act if d > E]
    return E, (after[RULEUPD_CUTOFF_DAYS - 1] if len(after) >= RULEUPD_CUTOFF_DAYS else None)


RULE_AGENCIES = OFFICIAL_AGENCIES + ('金融監督管理委員會',)       # 9.2：主管機關、證交所、櫃買中心、公開資訊觀測站
RULE_FILES = {'A': 'deadline_exceptions.csv', 'B': 'ins15_list.csv'}
RULEUPD_RE = re.compile(r'^_ruleupd_([AB])_([1-9]\d*)$')
RULEUPD_COLS = 'pack,table,version,prev_table_sha256,new_table_sha256,effective_signal_date,sealed_before_effect,ruleupd_manifest_sha256,sealed_utc,mon_receipt_sha256'
RULECHECK_COLS = 'utc,check_month,slot,fixed_day,checker,result,n_scope,scope_json,found_json,program_sha256,late'
BASE_ANCHOR = '2027-01-29'                                   # 與 fwd_judge.BASE_ANCHOR 相同（前推起點所在月）
RULECHECK_FIRST_MONTH = ym_next(BASE_ANCHOR[:7])   # W3（D-254）：RULECHECK_LOG 第一列月份＝前推起始月


def cmd_ruleupd(a):
    """(A)(B) 規則表整檔新版本 _ruleupd_<A|B>_<v>（v 自 1 連號、只增；登記版＝第 0 版在 _init）。--preview 只印 ruleupd 物件雜湊（MON 收件 evidence_sha256）。"""
    F = Path(a.forward); now = utcnow(a.now); recover(F); ch = chain(F); T = a.table
    if T not in RULE_FILES:
        raise ArchiveError('ruleupd 只適用 (A) 營收期限例外表、(B) 15 日期限公司名單（--table A|B）')
    E, cut = ruleupd_cutoff(ch)
    if E is not None and taipei_date(now) > E and (cut is None or taipei_date(now) > cut):
        raise ArchiveError(f'評估日 {E} 後第 {RULEUPD_CUTOFF_DAYS} 個交易日（{cut or "導不出"}）台北 24:00 之後一律拒收 ruleupd（D-252 ②；期末組裝不含，'
                           'MON 依 9.6 程序 8 從嚴處理並於評估報告揭露）')
    fn = RULE_FILES[T]; mine = [x for x in ch if x[1] == 'ruleupd' and RULEUPD_RE.match(x[0]).group(1) == T]
    v = len(mine) + 1; name = f'_ruleupd_{T}_{v}'
    prev_b = (F / 'inputs' / (mine[-1][0] if mine else '_init') / fn).read_bytes()
    new_b = Path(a.file).read_bytes()
    try:
        rd = table_diff(prev_b, new_b, T)
    except ValueError as e:
        raise ArchiveError(f'規則表 {T}：{e}')
    today = taipei_date(now)
    try:
        srcs = json.loads(Path(a.sources).read_text(encoding='utf-8'))
    except (OSError, ValueError, TypeError):
        raise ArchiveError('官方出處檔讀不到或不是 JSON list（--sources）')
    if not isinstance(srcs, list) or not srcs:
        raise ArchiveError('ruleupd 須附官方公告出處（9.6 程序 1）')
    ev = []
    for s in srcs:
        miss = [k for k in AMEND_SOURCE_KEYS if not str((s or {}).get(k) or '').strip()]
        if miss or s['agency'] not in RULE_AGENCIES or not (DATE_RE.match(s['announce_date']) and s['announce_date'] <= today):
            raise ArchiveError(f'出處缺欄、機關不是主管機關／證交所／櫃買中心／公開資訊觀測站，或公告日不符：{miss or s["agency"]}')
        if not isinstance(s.get('rows', []), list) or any(not isinstance(r, int) for r in s.get('rows', [])):
            raise ArchiveError('出處的 rows（所支持的更正列序號）須為整數 list')
        ev.append(evidence(F, s['archive_file'], s['archive_sha256'], 2))
    cited = {r for s in srcs for r in s.get('rows', [])}
    if any(x['row'] not in cited for x in rd['corrected']):
        raise ArchiveError('每一更正列須對到一筆官方出處（出處的 rows 列出該列序號；9.2 row_diff）')
    eff = effective_signal_date(table_calendar(F, ch), T, prev_b.decode('utf-8').split('\n')[0].split(','), rd)
    if T == 'A':                                             # R1（D-254 ①）：改到已取快照月份的訊號日 → 本版補不了，停 7、不封存
        cal = table_calendar(F, ch); ext = a_table_ext(new_b)
        snaps = snapshot_days(F, ch)
        bad = [(m, d, w, engine_signal_day(cal, m, ext)) for m, d, w in snaps if engine_signal_day(cal, m, ext) != d]
        LD = last_day(ch); have = {m for m, _, _ in snaps}; m = ym_next(base_last_month(F))     # R2（D-255）：無快照月份的新訊號日落在已封存日（含）以前
        lim = max(LD, taipei_date(now)) if DATE_RE.match(LD or '') else ''          # R3（D-256）：訊號日當晚取快照時點（台北 22:00）已過、當日包未封存的空窗
        while lim and m <= lim[:7]:
            n_ = engine_signal_day(cal, m, ext)
            if m not in have and n_ is not None and (n_ <= LD or now >= f'{n_}T14:00:00Z'):
                bad.append((m, '無', 'none', n_))
            m = ym_next(m)
        if bad:
            raise ArchiveError('A 表更新改到營收快照已' + '、'.join((f'{"封存" if w == "sealed" else "產生（待封存）"}月份 {m} 的訊號日（快照 {d} → 新表 {n or "導不出"}）' if w != 'none'
                                                           else f'過的訊號日：月份 {m} 沒有快照、新表訊號日 {n} 當晚取快照時點已過（最新已封存每日包 {LD}；R2、R3）') for m, d, w, n in bad[:3])
                               + '：快照只能在訊號日當晚取、無法回補，本版不封存此更新；停下報總監，依 9.6 程序 8 揭露（屬資料限制，不另增結案事由；D-254）', 7)
    ru = dict(format='GOV07C-RULEUPD-1', pack=name, table=T, version=v, file=fn, prev_table_sha256=sha_b(prev_b), new_table_sha256=sha_b(new_b),
              row_diff=rd, official_sources=srcs, effective_signal_date=eff, sealed_before_effect=now < f'{eff}T14:00:00Z')
    ev_sha = canon_sha(ru)
    if a.preview:
        return json.dumps(dict(pack=name, evidence_sha256=ev_sha, effective_signal_date=eff, sealed_before_effect=ru['sealed_before_effect'],
                               added=len(rd['added']), corrected=len(rd['corrected'])), ensure_ascii=False, sort_keys=True)
    if not a.receipt:
        raise ArchiveError('ruleupd 須附 MON 收件檔（--receipt；kind ruleupd、date＝effective_signal_date、pack＝包名、evidence_sha256＝--preview 印出的雜湊）')
    rsha, rf = mon_receipt(F, a.receipt, 'ruleupd', eff, ev_sha, code=2)
    if json.loads(rf[1]).get('pack') != name:
        raise ArchiveError(f'MON 收件檔的 pack 不是 {name}')
    ru['mon_receipt'] = dict(file=rf[0], sha256=rsha)
    files = [(fn, new_b, f'ruleupd --file {Path(a.file).name}'), rf + ('receipts/',)]
    for nm_, eb in ev:
        if nm_ not in {x[0] for x in files}:
            files.append((nm_, eb, 'evidence/'))
    msha, _ = write_pack(F, name, 'ruleupd', files, dict(ruleupd=ru, notes=[]), ch[-1][3], now)
    append(F / 'RULEUPD_LOG.csv', RULEUPD_COLS, [name, T, v, ru['prev_table_sha256'], ru['new_table_sha256'], eff, str(ru['sealed_before_effect']).lower(), msha, now, rsha])
    tail = '' if ru['sealed_before_effect'] else f'\n逾時（封存晚於 {eff} 訊號截止）：照 9.4 自 {eff} 起以新組裝重播、新舊並列（fwd_archive ruleupd-replay；前綴第一個不同日不得早於 {eff}）'
    return f'ruleupd {name} {msha} effective {eff}' + tail


RULEUPD_REPLAY_COLS = 'pack,effective_signal_date,replay_old_dir,replay_new_dir,replay_old_nav_sha256,replay_new_nav_sha256,prefix_status,prefix_first_diff_date,prefix_detail_sha256,written_utc'


def cmd_ruleupd_replay(a):
    """9.4（D-253 ①）：逾時（sealed_before_effect＝false）ruleupd 的新舊並列，比照 amend-replay。新重播輸出須在 <F>/outputs_ruleupd/<包名>/new/、組裝含本包；
    舊輸出只記路徑與逐檔 sha256（old.json，不複製不改）；前綴檢查（fwd_prefix surge --forward F）須為 PASS_B、本包列在 L0 ruleupd_packs，且 L1、L2 第一個不同日
    不早於 effective_signal_date，否則記一列並停（7）報 MON。紀錄寫 RULEUPD_REPLAY_LOG.csv（只增；同一包不得重記）。新結果為判定序列所用（D-196 ⑥）。"""
    F = Path(a.forward); now = utcnow(a.now); P = a.pack
    lg = [r for r in read_rows(F / 'RULEUPD_LOG.csv') if r['pack'] == P]
    if not lg:
        raise ArchiveError(f'RULEUPD_LOG 沒有 {P}')
    eff = lg[0]['effective_signal_date']
    base = (F / 'outputs_ruleupd' / P).resolve(); new = Path(a.new).resolve(); old = Path(a.old).resolve()
    if new != base / 'new' or not (new / 'nav.csv').is_file() or not (old / 'nav.csv').is_file():
        raise ArchiveError('新重播輸出須在 outputs_ruleupd/<包名>/new/，新舊兩邊都須有 nav.csv')
    if (base / 'old.json').exists() or any(r['pack'] == P for r in read_rows(F / 'RULEUPD_REPLAY_LOG.csv')):
        raise ArchiveError(f'{P} 已記過新舊並列（只追加）')
    asm = json.loads(Path(a.new_assembly).read_text(encoding='utf-8')); env = json.loads((new / 'ENV.json').read_text(encoding='utf-8'))
    if env.get('assembly_sha256') != sha_f(a.new_assembly) or P not in [x[0] for x in asm.get('chain', [])] or P not in [x[0] for x in asm.get('ruleupd') or []]:
        raise ArchiveError('新重播的組裝不含本 ruleupd，或 ENV.json 所記組裝雜湊不符')
    db = Path(a.prefix_detail).read_bytes(); det = json.loads(db)
    files = {x.relative_to(old).as_posix(): sha_f(x) for x in sorted(old.rglob('*')) if x.is_file()}
    ob = (json.dumps(dict(format='GOV07C-RULEUPD-OLD-1', pack=P, old_dir=str(old), files=files), ensure_ascii=False, indent=1, sort_keys=True) + '\n').encode('utf-8')
    with open(base / 'old.json', 'xb') as fh:
        fh.write(ob)
    st = det.get('status', '')
    fd = min([x for x in ((det.get('L1') or {}).get('first_diff_date'), (det.get('L2') or {}).get('first_diff_date')) if x], default='')
    append(F / 'RULEUPD_REPLAY_LOG.csv', RULEUPD_REPLAY_COLS, [P, eff, str(old), str(new), files['nav.csv'], sha_f(new / 'nav.csv'), st, fd, sha_b(db), now])
    if st != 'PASS_B' or P not in (det.get('L0') or {}).get('ruleupd_packs', []) or (fd and fd < eff):
        return f'ruleupd_replay {P} 前綴檢查 {st}、第一個不同日 {fd or "無"}（須為含本包的 PASS_B 且不早於 {eff}）：停下報 MON（草稿 9.1 第二層程式錯誤程序）', 7
    return f'ruleupd_replay {P} PASS_B old_nav {files["nav.csv"][:12]} new_nav {sha_f(new / "nav.csv")[:12]}'


def rulecheck_fixed_day(cal, M, slot):
    """D-252 ①（K1）：每月兩個固定查核日，依登記日曆（基準包日曆＋年度檔扣補記）與法定一般期限（每月 10 日）算，不讀 (A)(B) 表：
    slot 1＝當月第 1 個實際交易日；slot 2＝當月 10 日（含）以前最後一個實際交易日。日曆不涵蓋該月 → None。"""
    days = [d for d in cal if d[:7] == M]
    if not days or cal[-1] < f'{M}-10':
        return None
    if slot == '1':
        return days[0]
    s2 = [d for d in days if d <= f'{M}-10']
    return s2[-1] if s2 else None


def cmd_rulecheck(a):
    """M3 (a)（D-251）、D-252 ①：每月兩個固定日全面查核 (A)(B) 相關公告，每次寫 RULECHECK_LOG.csv 一列（只增；沒有變動也要寫）。
    依序 (M, slot 1) → (M, slot 2) → (M+1, slot 1)…；固定日（rulecheck_fixed_day）前不得寫。--scope：查核範圍 JSON list [{agency, location}]；--found：查到的公告 JSON list
    [{agency, announce_date, doc_no_or_title, table, archive_file, archive_sha256}]（出處存檔放 evidence/；沒有＝[]）；--checker 查核人。
    查到的一律須提 ruleupd（9.1a、9.6 程序 1、8），本指令只記錄、不判斷。"""
    F = Path(a.forward); now = utcnow(a.now); recover(F); ch = chain(F); M = a.month
    if not MONTH_RE.match(M or ''):
        raise ArchiveError(f'月份格式須為 YYYY-MM：{M}')
    if a.slot not in ('1', '2'):
        raise ArchiveError('--slot 只能是 1（當月第 1 個實際交易日）或 2（當月 10 日以前最後一個實際交易日）')
    log = read_rows(F / 'RULECHECK_LOG.csv')
    if log:
        lm, ls = log[-1]['check_month'], log[-1]['slot']
        want = (lm, '2') if ls == '1' else (ym_next(lm), '1')
        if (M, a.slot) != want:
            raise ArchiveError(f'查核須依序、每月兩次（slot 1、2）：上一列 {lm} slot {ls}，本次應為 {want[0]} slot {want[1]}')
    elif (M, a.slot) != (RULECHECK_FIRST_MONTH, '1'):
        raise ArchiveError(f'RULECHECK_LOG 第一列須為前推起始月 {RULECHECK_FIRST_MONTH} slot 1（W3，D-254）')
    if (F / 'RULECHECK_LOG.csv').is_file() and (F / 'RULECHECK_LOG.csv').read_text(encoding='utf-8').split('\n', 1)[0] != RULECHECK_COLS:
        raise ArchiveError('RULECHECK_LOG.csv 欄名不是本版（D-254 加 late 欄）：停下報總監，不得改寫既有列')
    fd = rulecheck_fixed_day(table_calendar(F, ch), M, a.slot)
    if fd is None:
        raise ArchiveError(f'{M} slot {a.slot} 的固定查核日導不出（日曆不涵蓋；先封存年度檔）')
    if taipei_date(now) < fd:
        raise ArchiveError(f'{M} 的固定查核日是 {fd}（台北），未到不得寫')
    try:
        scope = json.loads(Path(a.scope).read_text(encoding='utf-8')); found = json.loads(Path(a.found).read_text(encoding='utf-8'))
    except (OSError, ValueError, TypeError):
        raise ArchiveError('--scope、--found 須為 JSON list')
    if not isinstance(scope, list) or not scope or any(not isinstance(s, dict) or s.get('agency') not in RULE_AGENCIES or not str(s.get('location') or '').strip() for s in scope):
        raise ArchiveError('查核範圍須逐筆列機關（主管機關／證交所／櫃買中心／公開資訊觀測站）與查核位置')
    if not {'金融監督管理委員會', '臺灣證券交易所', '證券櫃檯買賣中心', '公開資訊觀測站'} <= {s['agency'] for s in scope}:
        raise ArchiveError('查核範圍須涵蓋主管機關、證交所、櫃買中心、公開資訊觀測站四處（全面查核）')
    if not isinstance(found, list) or any(not isinstance(x, dict) or x.get('table') not in RULE_FILES or not DATE_RE.match(str(x.get('announce_date') or ''))
                                          or not str(x.get('doc_no_or_title') or '').strip() or x.get('agency') not in RULE_AGENCIES for x in found):
        raise ArchiveError('查到的公告須逐筆列 agency、announce_date、doc_no_or_title、table（A|B）、archive_file、archive_sha256')
    for x in found:                                          # 9.1a：結果記出處雜湊（存檔須在 evidence/、雜湊相符）
        evidence(F, str(x.get('archive_file') or ''), x.get('archive_sha256'), 2)
    if not str(a.checker or '').strip():
        raise ArchiveError('須記查核人（--checker）')
    cj = lambda o: json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    res = 'found' if found else 'none'
    late = int(taipei_date(now) != fd)                       # W3 (甲)：台北寫入日不是固定日＝逾時（程式導出；MON 依 9.6 程序 8 處理並列入揭露）
    append(F / 'RULECHECK_LOG.csv', RULECHECK_COLS, [now, M, a.slot, fd, a.checker, res, len(scope), cj(scope), cj(found), sha_f(HERE / 'fwd_archive.py'), late])
    return f'rulecheck {M} slot {a.slot} {res}（固定日 {fd}）' + ('；逾時（late＝1）' if late else '') + ('；查到的公告一律須提 ruleupd（9.6 程序 1、8）' if found else '')


# ---------------------------------------------------------------- 指令
def cmd_init(a):
    F = Path(a.forward); now = utcnow(a.now); recover(F)
    commit = git(a.upstream, 'rev-parse', a.commit).stdout.decode().strip()
    cal = [x for x in Path(a.calendar).read_text(encoding='utf-8').split('\n')[1:] if x]
    if not cal or cal[-1] != a.init_end:
        raise ArchiveError('基準包的日曆只放 ≤ 基準包止日的實際開市日，最後一日必須等於基準包止日（A1）')
    ls = git(a.upstream, 'ls-tree', commit, 'data/universe/daily/').stdout.decode().strip().split('\n')
    ent = sorted((l.split('\t')[1].rsplit('/', 1)[1], l.split()[2]) for l in ls if l.endswith('.csv') and l.split('\t')[1].rsplit('/', 1)[1][:4].isdigit())
    ent = [(n, s) for n, s in ent if n[:10] <= a.init_end]
    days = [n[:10] for n, _ in ent]
    if not days or days != [d for d in cal if days[0] <= d <= a.init_end]:
        raise ArchiveError('基準日 K 的日期與交易日曆不逐日相符')
    counts = ['date,twse,tpex']; last_close = None; last_day_ = None
    for n, s in ent[-20:]:
        b = git(a.upstream, 'cat-file', 'blob', s).stdout
        tw, tp, _ = count_rows(b, n[:10]); counts.append(f'{n[:10]},{tw},{tp}')
    for n, s in reversed(ent):                               # 0050 最後一個成交日的收盤（狀態用）
        c = fwd_events.e50_close(git(a.upstream, 'cat-file', 'blob', s).stdout, n[:10])
        if c is not None and c == c and c > 0:
            last_close, last_day_ = c, n[:10]; break
    e50 = [x for x in (Path(a.e50_dir) / 'etf_0050_tr.csv').read_text(encoding='utf-8').split('\n') if x]
    e50 = [e50[0]] + [x for x in e50[1:] if x[:10] <= a.init_end]
    cum = 1.0
    for r in csv.DictReader(io.StringIO((Path(a.e50_dir) / 'etf_0050_events.csv').read_text(encoding='utf-8'))):
        if r['date'] <= a.init_end:
            cum *= float(r['factor'])
    if e50[-1] != f'{last_day_},{last_close * cum!r}':
        raise ArchiveError(f'0050 含息基準檔最後一列 {e50[-1]} 與「日 K 收盤 × 事件累乘倍數」{last_day_},{last_close * cum!r} 不逐位元相同；不建基準包')
    state = dict(cum=cum, prev_close=last_close, last=last_day_)
    tw = ['date,code,prev_close,ref_price,value,type']
    for f in sorted(Path(a.twt49u_dir).glob('*/*.csv.gz')):
        rows = [x for x in gzip.open(f, 'rb').read().decode('utf-8').split('\n') if x]
        if rows[0] != tw[0]:
            raise ArchiveError(f'TWT49U 月檔欄名不符：{f.name}')
        tw += [x for x in rows[1:] if x[:10] <= a.init_end]
    rd = [x for x in Path(a.reduce_csv).read_text(encoding='utf-8').split('\n') if x]
    rd = [rd[0]] + [x for x in rd[1:] if x[:10] <= a.init_end]
    txt = lambda rows: ('\n'.join(rows) + '\n').encode('utf-8')
    files = [('daily_blobs.csv', txt(['name,blob_sha'] + [f'{n},{s}' for n, s in ent]), 'upstream data/universe/daily'),
             ('daily_counts.csv', txt(counts), 'fwd_archive.py'), ('twt49u.csv', txt(tw), str(a.twt49u_dir)), ('reduce.csv', txt(rd), str(a.reduce_csv)),
             ('etf_0050_tr.csv', txt(e50), str(a.e50_dir)), ('e50_state.json', fwd_events.state_json(state).encode(), 'fwd_events.py'),
             ('deadline_exceptions.csv', (Path(a.deadline_dir) / 'deadline_exceptions.csv').read_bytes(), str(a.deadline_dir)),
             ('ins15_list.csv', (Path(a.deadline_dir) / 'ins15_list.csv').read_bytes(), str(a.deadline_dir)),
             ('taiex_twii.csv', Path(a.twii).read_bytes(), str(a.twii)), ('REV_BASE.csv', Path(a.rev_base).read_bytes(), str(a.rev_base)),
             ('calendar.csv', Path(a.calendar).read_bytes(), str(a.calendar))]
    msha, _ = write_pack(F, '_init', 'init', files, dict(init_end=a.init_end, synthetic=bool(a.synthetic), daily_days=len(ent), notes=[]),
                         None, now, a.upstream, commit)
    return f'init {a.init_end} {msha}'


def cmd_yearcal(a):
    """A1：年度檔。兩份官方公告原檔＋導出的排定開市日清單；兩份不一致即停（7）。--preview 只印雜湊。"""
    F = Path(a.forward); now = utcnow(a.now); Y = int(a.year)
    tb, pb = Path(a.twse).read_bytes(), Path(a.tpex).read_bytes()
    ts, ps = twse_scheduled(tb, Y), tpex_scheduled(pb, Y)
    if ts != ps:
        only_t = sorted(set(ts) - set(ps)); only_p = sorted(set(ps) - set(ts))
        raise ArchiveError(f'證交所與櫃買的 {Y} 年排定開市日不同（只在證交所 {only_t[:5]}、只在櫃買 {only_p[:5]}）：停下報總監', 7)
    sched = ('date\n' + ''.join(d + '\n' for d in ts)).encode('utf-8')
    info = dict(year=Y, n_scheduled=len(ts), scheduled_sha256=sha_b(sched), twse_sha256=sha_b(tb), tpex_sha256=sha_b(pb))
    if a.preview:
        return json.dumps(info, ensure_ascii=False, sort_keys=True)
    recover(F); ch = chain(F)
    if (F / 'inputs' / f'_year_{Y}').exists():
        raise ArchiveError(f'{Y} 年度檔已封存（只追加；不得重做）')
    if Y < dt.date.fromisoformat(ch[0][2]['init_end']).year:
        raise ArchiveError('年度檔不得早於基準包止日那一年')
    if not a.receipt:
        raise ArchiveError('年度檔須附 MON 收件檔（--receipt；evidence_sha256＝導出清單的 sha256，以 --preview 取得）', 2)
    rsha, rf = mon_receipt(F, a.receipt, 'year_calendar', str(Y), info['scheduled_sha256'], code=2)
    notes = [] if now[:10] < f'{Y - 1}-12-01' else ['archived_on_or_after_dec01_of_previous_year']
    files = [(f'twse_holidaySchedule_{Y}.json', tb, str(a.twse)), (f'tpex_tradingDate_{Y}.json', pb, str(a.tpex)),
             (f'scheduled_{Y}.csv', sched, 'fwd_archive.twse_scheduled＝tpex_scheduled'), rf + ('receipts/',)]
    msha, _ = write_pack(F, f'_year_{Y}', 'year', files, dict(info, scheduled=ts, mon_receipt_sha256=rsha, notes=notes), ch[-1][3], now)
    return f'yearcal {Y} {msha}'


def cmd_rate(a):
    """K3（D-240）：逐月利率包 _rate_<YYYY-MM>（央行公告利率檔 A13Rate.csv.gz＋MON 收件檔 kind＝rate），比照年度檔進雜湊鏈。
    每個月份只封存一次（首版；D-238 ②）；月份須是鏈上最後一個利率月的下一個月（逐月連續、只往後加）。修正版不進鏈，放 rates_revised/ 並列揭露。"""
    F = Path(a.forward); now = utcnow(a.now); recover(F)
    M = a.month
    if not MONTH_RE.match(M or ''):
        raise ArchiveError(f'月份格式須為 YYYY-MM：{M}')
    gb = Path(a.file).read_bytes()
    try:
        txt = gzip.decompress(gb).decode('utf-8'); head = txt.split('\n', 1)[0]
    except (OSError, UnicodeDecodeError, EOFError):
        raise ArchiveError('利率檔不是 UTF-8 gzip', 4)
    if not head.startswith('銀行,年月,'):
        raise ArchiveError('利率檔欄名不是「銀行,年月,…」', 4)
    try:                                                     # D-243 M4：月份標籤＝於 M 月封存、內含截至 M−1 月資料（民國年月）
        vi = head.strip().split(',').index('定存利率-一年期-機動')
        ym = [int(r[1]) for r in (x.split(',') for x in txt.split('\n')[1:]) if r[0] == RATE_BANK and r[vi].strip() and float(r[vi]) > 0]   # D-247 S1、D-446 ①：只看土地銀行列（13.7 (b1)；與 fwd_bench、fwd_judge 同一家）
        last = f'{max(ym) // 100 + 1911:04d}-{max(ym) % 100:02d}'
    except (ValueError, IndexError):
        raise ArchiveError('利率檔的年月或利率不是數字、缺「定存利率-一年期-機動」欄，或沒有土地銀行列', 4)
    y_, m_ = int(M[:4]), int(M[5:]); want = f'{y_ - (m_ == 1):04d}-{(m_ - 2) % 12 + 1:02d}'
    if last < want:
        raise ArchiveError(f'利率包 {M} 須含截至 M−1 月（{want}）的資料，最後一個月是 {last}（D-243 M4）')
    ch = chain(F)
    have = [m['rate_month'] for n, k, m, _ in ch if k == 'rate']
    if M in have:
        raise ArchiveError(f'{M} 已封存（首版）；修正版放 rates_revised/，不得重封（D-238 ②）')
    if have:
        y, m = int(have[-1][:4]), int(have[-1][5:])
        if M != f'{y + m // 12:04d}-{m % 12 + 1:02d}':
            raise ArchiveError(f'利率月份須逐月往後加：最後已封存 {have[-1]}，下一份應為 {y + m // 12:04d}-{m % 12 + 1:02d}')
    rsha, rf = mon_receipt(F, a.receipt, 'rate', M, sha_b(gb), code=2)
    rr = json.loads(rf[1])                                   # D-245：補封（檔內最新年月晚於 M−1）須由 MON 收件記 late_seal＝true 與 latest_data_month
    late = last > want
    if rr.get('late_seal', False) is not late or ('latest_data_month' in rr or late) and rr.get('latest_data_month') != last:
        raise ArchiveError(f'利率包 {M}：檔內最新月 {last}，MON 收件的 late_seal 須為 {str(late).lower()}、latest_data_month 須為 {last}（D-245）')
    msha, _ = write_pack(F, f'_rate_{M}', 'rate', [('A13Rate.csv.gz', gb, str(a.file)), rf + ('receipts/',)],
                         dict(rate_month=M, rate_sha256=sha_b(gb), mon_receipt_sha256=rsha, latest_data_month=last, late_seal=late, notes=[]), ch[-1][3], now)
    return f'rate {M} {msha}'


def cmd_closure(a):
    """A1：臨時休市補記（GOV07c_HOLIDAY_PROCEDURE 第四、五節）。只能補記下一個應封存日 N；收件後依日序封存暫收的日子。"""
    F = Path(a.forward); now = utcnow(a.now); recover(F)
    rb = Path(a.record).read_bytes()
    try:
        rec = json.loads(rb.decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        raise ArchiveError('補記檔不是 JSON')
    D = rec.get('closure_date') if isinstance(rec, dict) else None
    if rec.get('format') != 'GOV07C-CLOSURE-1' or not isinstance(D, str) or not DATE_RE.match(D) or rec.get('scope') != '全市場全日':
        raise ArchiveError('補記檔格式不是 GOV07C-CLOSURE-1、日期不符或範圍不是「全市場全日」（第 2.1 點）')
    srcs = rec.get('sources')
    if not isinstance(srcs, list) or not srcs:
        raise ArchiveError('補記須附官方出處（sources）')
    ev = []
    for s in srcs:
        miss = [k for k in CLOSURE_KEYS if not str(s.get(k) or '').strip()]
        if miss:
            raise ArchiveError(f'補記出處缺欄：{miss}')
        if not (DATE_RE.match(s['notice_date'][:10]) and s['notice_date'][:10] <= D):
            raise ArchiveError('補記出處的公告日格式不符或晚於休市日')
        ev.append(evidence(F, s['archive_file'], s['archive_sha256'], 2))
    ag = {s['agency'] for s in srcs}
    if not (set(AGENCIES) <= ag or (len(srcs) == 1 and srcs[0].get('covers_both_markets') is True)):
        raise ArchiveError('出處須涵蓋上市與上櫃：兩所公告各一筆，或單一機關公告標明 covers_both_markets（第 4.2 點）')
    ch = chain(F); N, act, last = next_due(ch)
    if D != N:
        raise ArchiveError(f'只能補記下一個應封存日 {N}（{D} 不是）')
    commit = git(a.upstream, 'rev-parse', a.commit).stdout.decode().strip()
    c_utc = fwd_revenue.iso(git(a.upstream, 'show', '-s', '--format=%cI', commit).stdout.decode().strip())
    last_c = next((m['upstream_commit_utc'] for _, _, m, _ in reversed(ch) if m.get('upstream_commit_utc')), None)
    if last_c and c_utc < last_c:                            # T1（D-233）：補記所給 commit 不得早於最後一個已封存包所記的上游 commit 時間
        raise ArchiveError(f'補記所給 commit 時間 {c_utc} 早於最後一個已封存包所記上游 commit 時間 {last_c}：停下報總監', 7)
    hd = sorted((F / 'held').glob('*.json')) if (F / 'held').is_dir() else []
    for c in [commit] + [json.loads(h.read_text(encoding='utf-8'))['upstream_commit'] for h in hd]:   # R2（D-232）：上游有該日日 K → 停
        if git(a.upstream, 'ls-tree', c, f'data/universe/daily/{D}.csv').stdout.strip():
            raise ArchiveError(f'補記日 {D} 上游（commit {c[:12]}）有日 K：與「臨時休市」矛盾，停下報總監', 7)
    rsha, rf = mon_receipt(F, a.receipt, 'closure', D, sha_b(rb), code=2)
    files = [(f'closure_{D}.json', rb, str(a.record)), rf + ('receipts/',)] + [x + ('evidence/',) for x in ev]
    if len({x[0] for x in files}) != len(files):
        raise ArchiveError('補記用了同名的存檔檔案')
    msha, _ = write_pack(F, f'_closure_{D}', 'closure', files, dict(closure_date=D, sources=srcs, mon_receipt_sha256=rsha, notes=[]), ch[-1][3], now,
                         a.upstream, commit)
    append(F / 'CLOSURE_LIST.csv', CLOSURE_COLS, [D, sha_b(rb), Path(a.receipt).name, rsha, msha, now])
    out = [f'closure {D} {msha}']
    pend = F / 'revenue' / 'pending'                         # 訊號日被認定為休市：該日的快照作廢（只搬不刪），由排程對新的訊號日另出
    for m in sorted(pend.glob('rev_snap_*.meta.json')) if pend.is_dir() else []:
        if json.loads(m.read_text(encoding='utf-8')).get('signal_day') == D:
            vd = F / 'revenue' / 'void'; vd.mkdir(parents=True, exist_ok=True)
            for f in (m, pend / m.name.replace('.meta.json', '.csv')):
                f.rename(vd / f'{D}_{f.name}')
            out.append(f'void_snapshot {m.name}')
    out += drain(F, a.upstream, now)
    return '\n'.join(out)


def archive_one(F, D, commit, a, now, held=None, do_ingest=True):
    """封存下一個應封存日 D。失敗丟 ArchiveError（不寫包）。"""
    ch = chain(F); init = ch[0][2]; P = last_day(ch); notes = []
    cmin = COMPLETENESS_MIN
    if a.test_completeness_min is not None:      # 只准合成資料（代號只有一百多檔，少兩檔就低於正式門檻）
        if init.get('synthetic') is not True:
            raise ArchiveError('完整度門檻只能在合成資料上改')
        cmin = float(a.test_completeness_min); notes.append(f'synthetic_completeness_min: {cmin}')
    if held:
        notes.append(f'held_since: {held["held_utc"]}')
        if commit != held['upstream_commit']:
            notes.append('held_commit_superseded')
    sources, ev_files = [], []
    if a.official_dailyk:                  # A2：官方原始來源補件（MON 收件後才收）
        src, evf = official_source(F, a.official_dailyk, 'GOV07C-OFFICIAL-DAILYK-1', D, SOURCE_KEYS + ('converted_file', 'converted_sha256'))
        conv = evidence(F, src['converted_file'], src['converted_sha256'], 4)
        rsha, rf = mon_receipt(F, src.get('mon_receipt'), 'official_dailyk', D, src['converted_sha256'])
        b, s = conv[1], 'official'
        sources.append(dict(src, kind='official_dailyk', mon_receipt_sha256=rsha)); ev_files += [evf, rf]
        notes.append('daily_from_official_source')
    else:
        b, s = blob(a.upstream, commit, f'data/universe/daily/{D}.csv')
        if b is None:
            raise ArchiveError(f'上游沒有 {D} 的日 K', 4)
    tw, tp, has50 = count_rows(b, D)
    hist = [x.split(',') for x in (F / 'inputs' / '_init' / 'daily_counts.csv').read_text().split('\n')[1:] if x]
    for n, k, man, _ in ch:
        if k == 'day':
            hist.append([n, man['completeness']['twse'], man['completeness']['tpex']])
    hist = hist[-20:]
    if len(hist) < 20:
        raise ArchiveError('前 20 個已封存交易日的列數不足，無法算完整度')
    med = (statistics.median(int(x[1]) for x in hist), statistics.median(int(x[2]) for x in hist))
    comp = dict(twse=tw, tpex=tp, median20_twse=med[0], median20_tpex=med[1], ratio_twse=tw / med[0], ratio_tpex=tp / med[1], threshold=cmin,
                window_first=hist[0][0], window_last=hist[-1][0])
    if comp['ratio_twse'] < cmin or comp['ratio_tpex'] < cmin:
        if not a.release_low_completeness:
            raise ArchiveError(f'日 K 完整度不足（上市 {comp["ratio_twse"]:.4f}、上櫃 {comp["ratio_tpex"]:.4f}，門檻 {cmin}）：記缺'
                               '（官方資料確實如此者，附官方出處與 MON 收件檔以 --release-low-completeness 放行）', 4)
        src, evf = official_source(F, a.release_low_completeness, 'GOV07C-COMPLETENESS-RELEASE-1', D)
        cnt = src.get('official_listed_count')
        if not (isinstance(cnt, dict) and all(isinstance(cnt.get(k), int) and cnt[k] > 0 for k in ('twse', 'tpex'))):
            raise ArchiveError('放行須附交易所當日上市、上櫃家數（official_listed_count.twse、tpex）', 4)
        rsha, rf = mon_receipt(F, src.get('mon_receipt'), 'completeness_release', D, src['archive_sha256'])
        sources.append(dict(src, kind='completeness_release', mon_receipt_sha256=rsha)); ev_files += [evf, rf]
        comp['released'] = True; notes.append('completeness_below_threshold_released')
    if not has50:
        if not a.allow_no_0050:
            raise ArchiveError('日 K 沒有 0050 一列：記缺（確為官方公告停牌者，附結構化出處檔與 MON 收件檔以 --allow-no-0050 收件）', 4)
        src, evf = official_source(F, a.allow_no_0050, 'GOV07C-SUSPENSION-0050-1', D)
        rsha, rf = mon_receipt(F, src.get('mon_receipt'), 'suspension_0050', D, src['archive_sha256'])   # S1、D-218 ②(e)
        sources.append(dict(src, kind='no_0050_row', mon_receipt_sha256=rsha)); ev_files += [evf, rf]
        notes.append('no_0050_row_allowed')
    files = [(f'daily_{D}.csv', b, 'official evidence/' if s == 'official' else f'upstream data/universe/daily/{D}.csv@{s}')]
    for name, eb in ev_files:
        if name in {x[0] for x in files}:
            raise ArchiveError('兩份出處或收件用了同名的檔案', 4)
        files.append((name, eb, 'evidence/ receipts/'))
    # ---- 事件：檔名日期在 (P, D] 的全部事件檔（A5）
    evb = {}; seen_ev = []
    for sub in EVENT_DIRS:
        ls = git(a.upstream, 'ls-tree', commit, f'data/universe/{sub}/').stdout.decode().strip()
        for l in (ls.split('\n') if ls else []):
            nm = l.split('\t')[1].rsplit('/', 1)[1]
            if nm.endswith('.csv') and DATE_RE.match(nm[:10]) and P < nm[:10] <= D:
                bb, sb = blob(a.upstream, commit, f'data/universe/{sub}/{nm}')
                evb.setdefault(nm[:10], {})[sub] = (bb, sb); seen_ev.append(f'{sub}/{nm}@{sb}')
    ev_days = sorted(evb)
    try:
        twr = [x for e in ev_days for x in fwd_events.exright_rows(evb[e].get('exright', (None,))[0], e)]
        rdr = [x for e in ev_days for x in fwd_events.reduce_rows(evb[e].get('reduce', (None,))[0], evb[e].get('parvalue', (None,))[0], e)]
        e50ev = [x for e in ev_days for x in fwd_events.e50_events(evb[e].get('exright', (None,))[0], evb[e].get('etfsplit', (None,))[0], e)]
        prev_dir = F / 'inputs' / (P if P != init['init_end'] else '_init')
        st = fwd_events.state_load((prev_dir / (f'e50_state_{P}.json' if P != init['init_end'] else 'e50_state.json')).read_text(encoding='utf-8'))
        row, st2, evrow = fwd_events.e50_step(st, D, fwd_events.e50_close(b, D), e50ev)
    except fwd_events.EventError as e:                       # S10：事件相關的錯誤＝當日資料有問題，記缺
        raise ArchiveError(f'事件：{e}', 4)
    srcs = lambda sub: ' '.join(f'{e}@{evb[e][sub][1]}' for e in ev_days if sub in evb[e])
    if twr:
        files.append((f'twt49u_{D}.csv', (fwd_events.TW_HEADER + '\n' + ''.join(x + '\n' for x in twr)).encode(), 'upstream exright ' + srcs('exright')))
    if rdr:
        files.append((f'reduce_{D}.csv', (fwd_events.RD_HEADER + '\n' + ''.join(x + '\n' for x in rdr)).encode(),
                      'upstream reduce ' + srcs('reduce') + ' parvalue ' + srcs('parvalue')))
    if [e for e in ev_days if e < D]:
        notes.append('event_files_from_non_trading_days: ' + ' '.join(e for e in ev_days if e < D))
    if row:
        files.append((f'e50_row_{D}.csv', f'date,adj\n{row}\n'.encode(), 'fwd_events.e50_step'))
    else:
        notes.append('e50_no_trade')
    if st2.get('pending'):
        notes.append('e50_event_deferred: ' + ' '.join(x[4] for x in st2['pending']))
    if evrow:
        files.append((f'e50_events_{D}.csv', (','.join(evrow) + '\n' + ','.join(str(v) for v in evrow.values()) + '\n').encode(),
                      'upstream exright ' + srcs('exright') + ' etfsplit ' + srcs('etfsplit')))
    files.append((f'e50_state_{D}.json', fwd_events.state_json(st2).encode(), 'fwd_events.e50_step'))
    # ---- 營收：版本帳每日收件（更正值出現的當天就記下，不等到訊號日）；暫收日已在暫收當天收過
    check_ledger(F, ch)
    if do_ingest:
        try:
            ingest(F, a.upstream, commit, base_last_month(F), now, notes)
        except fwd_revenue.RevError as e:
            raise ArchiveError(f'營收收件：{e}', e.code)
    pend = F / 'revenue' / 'pending'
    for m in sorted(pend.glob('rev_snap_*.meta.json')) if pend.is_dir() else []:
        meta = json.loads(m.read_text(encoding='utf-8'))
        if meta.get('signal_day') == D:
            snap = pend / f'rev_snap_{meta["month"]}.csv'
            files += [(snap.name, snap.read_bytes(), 'fwd_revenue.snapshot'), (m.name, m.read_bytes(), 'fwd_revenue.snapshot')]
        elif meta.get('signal_day', '') < D and not (F / 'inputs' / meta.get('signal_day', '') / f'rev_snap_{meta["month"]}.csv').is_file():
            raise ArchiveError(f'有訊號日 {meta.get("signal_day")} 的營收快照尚未隨該日封存')
    notes += list(a.pending_notes or [])     # 4.1：晚到事件、上游改寫的待補列紀錄（當日包照常封存）
    extra = dict(completeness=comp, notes=notes, revenue_ledger=ledger_state(F), event_days=ev_days, event_files=sorted(seen_ev))
    if sources:
        extra['official_sources'] = sources
    msha, _ = write_pack(F, D, 'day', files, extra, ch[-1][3], now, a.upstream, commit)
    return f'archived {D} {msha}'


def drain(F, upstream, now):
    """缺日補齊後：依日序把暫收的日子以各自記下的 commit 封存；有一天收件不過就停在那一天。"""
    out = []
    while True:
        N, _, _ = next_due(chain(F))
        hf = F / 'held' / f'{N}.json' if N else None
        if hf is None or not hf.is_file():
            return out
        h = json.loads(hf.read_text(encoding='utf-8'))
        opt = argparse.Namespace(upstream=upstream, test_completeness_min=h.get('test_completeness_min'), official_dailyk=None,
                                 release_low_completeness=None, allow_no_0050=None, pending_notes=None)
        try:
            out.append(archive_one(F, N, h['upstream_commit'], opt, now, held=h, do_ingest=False) + ' (from held)')
            ops(F, 'drain', N, 0, out[-1], now)
        except ArchiveError as e:
            out.append(f'held {N} 仍未能封存（結束碼 {e.code}）：{e}'); ops(F, 'drain', N, e.code, out[-1][:200], now)
            return out


def cmd_day(a):
    F = Path(a.forward); now = utcnow(a.now); D = a.date; recover(F)
    ch = chain(F); N, act, last = next_due(ch)
    dlines, cdead = deadline_check(F, ch, now)               # 5.2、5.3：逾期自動處理（不等人）
    if cdead:
        raise ArchiveError('有 C 類晚到事件的補列逾期（DEADLINE_LOG）：照 9.2(c) 記資料中斷，本題以「未完成」結案；停下報 MON 收件、記入 DECISIONS', 8)
    if D not in act:
        if a.commit and D > last and unscheduled_upstream_days(a.upstream, git(a.upstream, 'rev-parse', a.commit).stdout.decode().strip(), ch, last, D)[-1:] == [D]:
            raise ArchiveError(f'{D} 上游有日 K 卻不在年度檔導出的開市日（年中新增交易日或與補記矛盾）：停下報總監', 7)    # R7（D-232）
        raise ArchiveError(f'{D} 不是基準包之後的實際開市日（依年度檔扣臨時休市補記；年度檔未封存者也算不是）')
    if D <= last:
        raise ArchiveError(f'{D} 已封存（只追加；首見定版不重收）')
    hf = F / 'held' / f'{D}.json'
    held = json.loads(hf.read_text(encoding='utf-8')) if hf.is_file() else None
    commit = a.commit or (held['upstream_commit'] if held else None)
    if not commit:
        raise ArchiveError('--commit 必填（S2：排程以 sync 印出的 FETCH_HEAD 為準，不讀上游 HEAD）')
    commit = git(a.upstream, 'rev-parse', commit).stdout.decode().strip()
    extra = unscheduled_upstream_days(a.upstream, commit, ch, last, D)
    if extra:                                                # R7（D-232）：年中新增交易日（或補記日上游其實有日 K）沒有路可走 → 停
        raise ArchiveError(f'上游在 {extra[:5]} 有日 K，卻不在年度檔導出的開市日（年中新增交易日或與補記矛盾）：停下報總監', 7)
    newp = scan_late_events(F, a.upstream, commit, ch, now) + scan_rewrites(F, a.upstream, commit, ch, now)    # 4.1、3.1 (a)
    a.pending_notes = [f'pending_amend: {x}' for x in newp]
    dlines = [f'amend_pending_opened {x}' for x in newp] + dlines
    if D != N:                                               # A2：前面有待補日 → 暫收，不封存、不跳日
        if held:
            raise ArchiveError(f'{D} 已暫收（{held["held_utc"]}）；待 {N} 補齊後自動封存')
        check_ledger(F, ch); notes = []
        try:
            ingest(F, a.upstream, commit, base_last_month(F), now, notes)
        except fwd_revenue.RevError as e:
            raise ArchiveError(f'營收收件：{e}', e.code)
        b, s = blob(a.upstream, commit, f'data/universe/daily/{D}.csv')
        hf.parent.mkdir(parents=True, exist_ok=True)
        hf.write_text(json.dumps(dict(format='GOV07C-HELD-1', date=D, upstream_commit=commit, held_utc=now, pending_day=N, daily_blob=s,
                                      daily_sha256=sha_b(b) if b is not None else None, notes=notes,
                                      test_completeness_min=a.test_completeness_min), ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')
        return '\n'.join([f'held {D}：{N} 尚未封存（待補或待認定），{D} 只收件暫存、不封存、不重播'] + dlines), 6
    out = [archive_one(F, D, commit, a, now, held=held, do_ingest=not (held and commit == held['upstream_commit']))]
    out += drain(F, a.upstream, now)
    return '\n'.join(out + dlines)


def cmd_revsnap(a):
    """訊號日 22:10 的營收收件：ingest 後出快照，放 revenue/pending/，隨訊號日的每日包封存。"""
    F = Path(a.forward); now = utcnow(a.now); led = F / 'revenue'
    base = F / 'inputs' / '_init' / 'REV_BASE.csv'
    ch = chain(F); _, act, _ = next_due(ch)
    if a.signal_day not in act:
        raise ArchiveError(f'訊號日 {a.signal_day} 不是實際開市日（年度檔扣補記）')
    want = engine_signal_day(table_calendar(F, ch), a.month, a_table_ext(chain_a_table(F, ch)))     # R1（D-254 ②）
    if want != a.signal_day:
        raise ArchiveError(f'{a.month} 的訊號日依鏈上最新 A 表與引擎同一規則應為 {want or "導不出"}，不是 {a.signal_day}（排程須於 A 表更新後重產）')
    commit = git(a.upstream, 'rev-parse', a.commit).stdout.decode().strip()
    check_ledger(F, ch); notes = []
    ingest(F, a.upstream, commit, base_last_month(F), now, notes)
    meta = fwd_revenue.snapshot(led, base, a.month, a.signal_day, led / 'pending', now)     # 截止時點與收件期限由訊號日算出（N2）
    flag = ' empty_month' if meta.get('empty_month') else ''
    return f'rev_snapshot {a.month} {meta["batch_status"]}{flag}' + (f' ({"; ".join(notes)})' if notes else ''), (3 if meta['batch_status'] == 'short' else 0)


def cmd_verify(a):
    F = Path(a.forward); ch = chain(F, full=True)
    if a.upto:                                               # 鏈的前段：到止日那一包（含）為止
        k = next((i for i, x in enumerate(ch) if x[0] == a.upto), None)
        if k is None:
            raise ArchiveError(f'{a.upto} 沒有每日包')
        ch = ch[:k + 1]
    names = {x[0] for x in ch}
    log = read_rows(F / 'INPUT_LOG.csv')                     # S6：與寫入同一種 csv 讀法
    keep = [r for r in log if r['date'] in names]
    logged = {(r['date'], r['path']): r['sha256'] for r in keep}
    for n, _, _, msha in ch:
        if logged.get((n, 'MANIFEST.json')) != msha:
            raise ArchiveError(f'INPUT_LOG 與 {n} 的 MANIFEST 不符', 3)
    buf = io.StringIO(); w = csv.writer(buf, lineterminator='\n'); w.writerow(INPUT_COLS.split(','))
    for r in keep:
        w.writerow([r[k] for k in INPUT_COLS.split(',')])
    full = chain(F); N, _, _ = next_due(full)
    held = sorted(p.stem for p in (F / 'held').glob('*.json') if p.stem > last_day(full)) if (F / 'held').is_dir() else []
    out = dict(format='GOV07C-VERIFY-2', upto=[x[0] for x in ch if x[1] == 'day'][-1:] or ['_init'], n_packs=len(ch), head_manifest_sha256=ch[-1][3],
               chain_sha256=sha_b(''.join(f'{n} {s}\n' for n, _, _, s in ch).encode()), input_log_prefix_rows=len(keep),
               input_log_prefix_sha256=sha_b(buf.getvalue().encode('utf-8')), next_due_day=N, held_days=held,
               pending_day_unresolved=bool(held), closures=sorted(calendar_state(full)['closures']))
    out['upto'] = out['upto'][0]
    return json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True)


def cmd_seal(a):
    """SEALED_LOG 一列。amends 欄＝組裝紀錄 ASSEMBLY.amends 再接 ASSEMBLY.ruleupd 的「包名@MANIFEST sha256」，依鏈序以空白連接（D-250 ①）。
    同一止日已有列時（D-247 B3）：只准追加 status＝ok_amended，且新組裝的補列包集合須嚴格包含前一列的；否則拒絕（同一止日不得擇一）。"""
    F = Path(a.forward); O = Path(a.outputs); now = utcnow(a.now)
    asm = json.loads(Path(a.assembly).read_text(encoding='utf-8')); env = json.loads((O / 'ENV.json').read_text(encoding='utf-8'))
    if asm['end'] != a.date or env['panel_last'] != a.date:
        raise ArchiveError('輸出或組裝紀錄的止日與 --date 不符')
    sf = F / 'SEALED_LOG.csv'
    if sf.is_file() and sf.read_text(encoding='utf-8').split('\n', 1)[0] != SEALED_COLS:
        raise ArchiveError('SEALED_LOG.csv 欄名不是本版（D-247 加 amends 欄）：停下報總監，不得改寫既有列')
    ch = chain(F); E, _ = ruleupd_cutoff(ch)                 # W4（D-254）：止日不是評估日，組裝不得含止日那包之後封存的 ruleupd（每日執行誤加 --final）
    if a.date != E:
        k = next((i for i, x in enumerate(ch) if x[0] == a.date), None)
        ok_ru = {x[0] for x in ch[:k + 1] if x[1] == 'ruleupd'} if k is not None else set()
        extra_ru = [x[0] for x in (asm.get('ruleupd') or []) if x[0] not in ok_ru]
        if k is None or extra_ru:
            raise ArchiveError(f'{a.date} 不是評估日，組裝卻含止日那包之後（或鏈上沒有）的 ruleupd {extra_ru[:3]}：每日執行不得用 --final 組裝' if k is not None
                               else f'{a.date} 沒有每日包')
    ams = [f'{x[0]}@{x[1]}' for x in (asm.get('amends') or []) + (asm.get('ruleupd') or [])]     # D-250 ①：嚴格包含條件含 ruleupd
    prev = [r for r in read_rows(sf) if r['end_date'] == a.date and r['status'] in ('ok', 'ok_amended')]
    status = 'ok'
    if prev:
        old = set(x for x in prev[-1]['amends'].split(' ') if x)
        if not old < set(ams):
            raise ArchiveError(f'{a.date} 已有成功封存的輸出紀錄；同日追加 ok_amended 須新組裝的補列包集合嚴格包含前一列（同一止日不得擇一；D-247 B3）')
        status = 'ok_amended'
    append(sf, SEALED_COLS, [a.date, sha_f(O / 'nav.csv'), sha_f(O / 'trades.csv'), sha_f(O / 'signals.json'), sha_f(O / 'l1.csv'),
                             env['entry_sha256'], asm['manifest_chain_head'], sha_f(a.assembly), env['python'], now, status, ' '.join(ams)])
    return f'sealed {a.date} {status}'


def cmd_sync(a):
    r = git(a.upstream, 'fetch', '--no-tags', '--prune', 'origin', check=False)
    if r.returncode != 0:
        raise ArchiveError('上游同步失敗（不重試）：' + r.stderr.decode('utf-8', 'replace')[:160], 5)
    head = git(a.upstream, 'rev-parse', 'FETCH_HEAD').stdout.decode().strip(); out = ['synced ' + head]
    if a.forward and (Path(a.forward) / 'inputs' / '_init').is_dir():     # 3.1 (a)、4.1：每次 sync 之後自動列出上游改寫與晚到事件
        F = Path(a.forward); now = utcnow(a.now); recover(F); ch = chain(F)
        out += [f'amend_pending_opened {x}' for x in scan_rewrites(F, a.upstream, head, ch, now) + scan_late_events(F, a.upstream, head, ch, now)]
    return '\n'.join(out)


def now_guard(a, d):
    """W2（D-254）：--now（倒填或指定時點）只准合成資料：init 須同時給 --synthetic；其他指令的封存目錄基準包須記 synthetic＝true。正式封存目錄一律拒收（2）。"""
    if not d.get('now'):
        return
    if a.cmd == 'init':
        if not a.synthetic:
            raise ArchiveError('--now 只准合成資料（init 須同時給 --synthetic）；正式封存目錄一律以實際時間寫入（W2，D-254）')
        return
    mf = Path(d['forward']) / 'inputs' / '_init' / 'MANIFEST.json' if d.get('forward') else None
    if mf is not None and mf.is_file() and json.loads(mf.read_bytes()).get('synthetic') is not True:
        raise ArchiveError('--now 只准合成資料：本封存目錄的基準包不是合成（synthetic），正式封存一律以實際時間寫入（W2，D-254）')


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('sync'); p.add_argument('--upstream', required=True); p.add_argument('--forward'); p.add_argument('--now')
    p = sub.add_parser('init')
    for k in ('--forward', '--upstream', '--commit', '--init-end', '--calendar', '--twt49u-dir', '--reduce-csv', '--deadline-dir', '--e50-dir', '--twii', '--rev-base'):
        p.add_argument(k, required=True)
    p.add_argument('--synthetic', action='store_true'); p.add_argument('--now')
    p = sub.add_parser('yearcal')
    for k in ('--forward', '--year', '--twse', '--tpex'):
        p.add_argument(k, required=True)
    p.add_argument('--receipt'); p.add_argument('--preview', action='store_true'); p.add_argument('--now')
    p = sub.add_parser('closure')
    for k in ('--forward', '--upstream', '--record', '--receipt', '--commit'):
        p.add_argument(k, required=True)
    p.add_argument('--now')
    p = sub.add_parser('rate')
    for k in ('--forward', '--month', '--file', '--receipt'):
        p.add_argument(k, required=True)
    p.add_argument('--now')
    p = sub.add_parser('day')
    for k in ('--forward', '--upstream', '--date'):
        p.add_argument(k, required=True)
    p.add_argument('--commit'); p.add_argument('--allow-no-0050'); p.add_argument('--release-low-completeness'); p.add_argument('--official-dailyk')
    p.add_argument('--now'); p.add_argument('--test-completeness-min')
    p = sub.add_parser('revsnap')
    for k in ('--forward', '--upstream', '--month', '--signal-day', '--commit'):
        p.add_argument(k, required=True)
    p.add_argument('--now')
    p = sub.add_parser('seal')
    for k in ('--forward', '--date', '--outputs', '--assembly'):
        p.add_argument(k, required=True)
    p.add_argument('--now')
    p = sub.add_parser('verify'); p.add_argument('--forward', required=True); p.add_argument('--upto')
    p = sub.add_parser('amend')
    for k in ('--forward', '--date', '--sources'):
        p.add_argument(k, required=True)
    p.add_argument('--class', dest='cls', required=True); p.add_argument('--upstream'); p.add_argument('--commit'); p.add_argument('--convert-record')
    p.add_argument('--receipt'); p.add_argument('--preview', action='store_true'); p.add_argument('--now')
    p = sub.add_parser('ruleupd')
    for k in ('--forward', '--table', '--file', '--sources'):
        p.add_argument(k, required=True)
    p.add_argument('--receipt'); p.add_argument('--preview', action='store_true'); p.add_argument('--now')
    p = sub.add_parser('ruleupd-replay')
    for k in ('--forward', '--pack', '--old', '--new', '--new-assembly', '--prefix-detail'):
        p.add_argument(k, required=True)
    p.add_argument('--now')
    p = sub.add_parser('rulecheck')
    for k in ('--forward', '--month', '--slot', '--scope', '--found', '--checker'):
        p.add_argument(k, required=True)
    p.add_argument('--now')
    p = sub.add_parser('amend-withdraw')
    for k in ('--forward', '--pending', '--receipt'):
        p.add_argument(k, required=True)
    p.add_argument('--now')
    p = sub.add_parser('amend-replay')
    for k in ('--forward', '--pack', '--old', '--new', '--new-assembly', '--prefix-detail'):
        p.add_argument(k, required=True)
    p.add_argument('--now')
    a = ap.parse_args()
    d = dict(a._get_kwargs())
    arg = d.get('date') or d.get('month') or d.get('init_end') or d.get('year') or d.get('pack') or d.get('pending') or d.get('table') or (Path(d['record']).name if d.get('record') else '')
    code = 0
    try:
        try:
            now_guard(a, d)
        except ArchiveError:
            d['now'] = None                                  # 拒收的 --now 不寫進 OPS_LOG 的時間欄
            raise
        out = dict(sync=cmd_sync, init=cmd_init, yearcal=cmd_yearcal, closure=cmd_closure, rate=cmd_rate, day=cmd_day, revsnap=cmd_revsnap, seal=cmd_seal,
                   verify=cmd_verify, amend=cmd_amend, ruleupd=cmd_ruleupd, rulecheck=cmd_rulecheck, **{'amend-withdraw': cmd_amend_withdraw, 'amend-replay': cmd_amend_replay, 'ruleupd-replay': cmd_ruleupd_replay})[a.cmd](a)
        if isinstance(out, tuple):
            out, code = out
        print(out)
    except (ArchiveError, fwd_events.EventError, fwd_revenue.RevError) as e:
        code = e.code if isinstance(e, (ArchiveError, fwd_revenue.RevError)) else 4; out = f'error {a.cmd} {e}'
        print(out)
    if d.get('forward') and a.cmd not in ('verify',) and not (a.cmd in ('yearcal', 'amend', 'ruleupd') and a.preview):
        ops(d['forward'], a.cmd, arg, code, out.split('\n')[0][:200], d.get('now'))
    sys.exit(code)


if __name__ == '__main__':
    main()
