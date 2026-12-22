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
            evidence_sha256＝利率檔 sha256；每月只封一次、逐月往後加（不得跳月）；修正版不進鏈，放 rates_revised/）
  day       --forward F --upstream R --date D --commit C [--allow-no-0050 …] [--release-low-completeness …] [--official-dailyk …]
            （--commit 必填（S2）；D 有暫收紀錄時可省略，取暫收時的 commit。同時做營收版本帳的每日收件）
  revsnap   --forward F --upstream R --month M --signal-day D --commit C   訊號日台北 22:10：營收收件＋出該月快照（放 revenue/pending/，隨訊號日的每日包封存）
  seal      --forward F --date D --outputs <進入點輸出目錄> --assembly <ASSEMBLY.json>
  verify    --forward F [--upto D]                                走訪雜湊鏈、核對每個檔；印出鏈頭、INPUT_LOG 前段雜湊、待補日與暫收日（供 MON 寫收件檔）
結束碼：0 成功；2 參數或規則拒絕；3 鏈、紀錄或版本帳被動過，或營收快照缺批（short）；4 記缺；5 同步失敗；6 暫收（前面有待補日）；7 兩份官方行事曆不一致或規則外的公告內容、補記日上游有日 K（R2）、補記 commit 早於最後封存包的上游 commit（T1）、上游有年度檔以外的交易日（R7）（一律停下報總監）。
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
SEALED_COLS = 'end_date,nav_sha256,trades_sha256,signals_sha256,l1_sha256,entry_sha256,inputs_head_manifest_sha256,assembly_sha256,python,written_utc,status'
CLOSURE_COLS = 'closure_date,record_sha256,receipt_file,receipt_sha256,pack_manifest_sha256,written_utc'
LEDGER_FILES = ('REV_VERSIONS.csv', 'REV_INGEST_LOG.csv', 'REV_BATCH_LOG.csv')
EVENT_DIRS = ('exright', 'etfsplit', 'reduce', 'parvalue')
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
MONTH_RE = re.compile(r'^\d{4}-(0[1-9]|1[0-2])$')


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
        head = gzip.decompress(gb).decode('utf-8').split('\n', 1)[0]
    except (OSError, UnicodeDecodeError, EOFError):
        raise ArchiveError('利率檔不是 UTF-8 gzip', 4)
    if not head.startswith('銀行,年月,'):
        raise ArchiveError('利率檔欄名不是「銀行,年月,…」', 4)
    ch = chain(F)
    have = [m['rate_month'] for n, k, m, _ in ch if k == 'rate']
    if M in have:
        raise ArchiveError(f'{M} 已封存（首版）；修正版放 rates_revised/，不得重封（D-238 ②）')
    if have:
        y, m = int(have[-1][:4]), int(have[-1][5:])
        if M != f'{y + m // 12:04d}-{m % 12 + 1:02d}':
            raise ArchiveError(f'利率月份須逐月往後加：最後已封存 {have[-1]}，下一份應為 {y + m // 12:04d}-{m % 12 + 1:02d}')
    rsha, rf = mon_receipt(F, a.receipt, 'rate', M, sha_b(gb), code=2)
    msha, _ = write_pack(F, f'_rate_{M}', 'rate', [('A13Rate.csv.gz', gb, str(a.file)), rf + ('receipts/',)],
                         dict(rate_month=M, rate_sha256=sha_b(gb), mon_receipt_sha256=rsha, notes=[]), ch[-1][3], now)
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
    evb = {}
    for sub in EVENT_DIRS:
        ls = git(a.upstream, 'ls-tree', commit, f'data/universe/{sub}/').stdout.decode().strip()
        for l in (ls.split('\n') if ls else []):
            nm = l.split('\t')[1].rsplit('/', 1)[1]
            if nm.endswith('.csv') and DATE_RE.match(nm[:10]) and P < nm[:10] <= D:
                bb, sb = blob(a.upstream, commit, f'data/universe/{sub}/{nm}')
                evb.setdefault(nm[:10], {})[sub] = (bb, sb)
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
    extra = dict(completeness=comp, notes=notes, revenue_ledger=ledger_state(F), event_days=ev_days)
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
                                 release_low_completeness=None, allow_no_0050=None)
        try:
            out.append(archive_one(F, N, h['upstream_commit'], opt, now, held=h, do_ingest=False) + ' (from held)')
            ops(F, 'drain', N, 0, out[-1], now)
        except ArchiveError as e:
            out.append(f'held {N} 仍未能封存（結束碼 {e.code}）：{e}'); ops(F, 'drain', N, e.code, out[-1][:200], now)
            return out


def cmd_day(a):
    F = Path(a.forward); now = utcnow(a.now); D = a.date; recover(F)
    ch = chain(F); N, act, last = next_due(ch)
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
        return f'held {D}：{N} 尚未封存（待補或待認定），{D} 只收件暫存、不封存、不重播', 6
    out = [archive_one(F, D, commit, a, now, held=held, do_ingest=not (held and commit == held['upstream_commit']))]
    out += drain(F, a.upstream, now)
    return '\n'.join(out)


def cmd_revsnap(a):
    """訊號日 22:10 的營收收件：ingest 後出快照，放 revenue/pending/，隨訊號日的每日包封存。"""
    F = Path(a.forward); now = utcnow(a.now); led = F / 'revenue'
    base = F / 'inputs' / '_init' / 'REV_BASE.csv'
    ch = chain(F); _, act, _ = next_due(ch)
    if a.signal_day not in act:
        raise ArchiveError(f'訊號日 {a.signal_day} 不是實際開市日（年度檔扣補記）')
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
    F = Path(a.forward); O = Path(a.outputs); now = utcnow(a.now)
    asm = json.loads(Path(a.assembly).read_text(encoding='utf-8')); env = json.loads((O / 'ENV.json').read_text(encoding='utf-8'))
    if asm['end'] != a.date or env['panel_last'] != a.date:
        raise ArchiveError('輸出或組裝紀錄的止日與 --date 不符')
    if any(r['end_date'] == a.date and r['status'] == 'ok' for r in read_rows(F / 'SEALED_LOG.csv')):
        raise ArchiveError(f'{a.date} 已有成功封存的輸出紀錄（同一止日不得擇一；重跑結果不同屬故障，另依程序處理）')
    append(F / 'SEALED_LOG.csv', SEALED_COLS, [a.date, sha_f(O / 'nav.csv'), sha_f(O / 'trades.csv'), sha_f(O / 'signals.json'), sha_f(O / 'l1.csv'),
                                               env['entry_sha256'], asm['manifest_chain_head'], sha_f(a.assembly), env['python'], now, 'ok'])
    return f'sealed {a.date}'


def cmd_sync(a):
    r = git(a.upstream, 'fetch', '--no-tags', '--prune', 'origin', check=False)
    if r.returncode != 0:
        raise ArchiveError('上游同步失敗（不重試）：' + r.stderr.decode('utf-8', 'replace')[:160], 5)
    return 'synced ' + git(a.upstream, 'rev-parse', 'FETCH_HEAD').stdout.decode().strip()


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('sync'); p.add_argument('--upstream', required=True); p.add_argument('--forward')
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
    a = ap.parse_args()
    d = dict(a._get_kwargs())
    arg = d.get('date') or d.get('month') or d.get('init_end') or d.get('year') or (Path(d['record']).name if d.get('record') else '')
    code = 0
    try:
        out = dict(sync=cmd_sync, init=cmd_init, yearcal=cmd_yearcal, closure=cmd_closure, rate=cmd_rate, day=cmd_day, revsnap=cmd_revsnap, seal=cmd_seal,
                   verify=cmd_verify)[a.cmd](a)
        if isinstance(out, tuple):
            out, code = out
        print(out)
    except (ArchiveError, fwd_events.EventError, fwd_revenue.RevError) as e:
        code = e.code if isinstance(e, (ArchiveError, fwd_revenue.RevError)) else 4; out = f'error {a.cmd} {e}'
        print(out)
    if d.get('forward') and a.cmd not in ('verify',) and not (a.cmd == 'yearcal' and a.preview):
        ops(d['forward'], a.cmd, arg, code, out.split('\n')[0][:200], d.get('now'))
    sys.exit(code)


if __name__ == '__main__':
    main()
