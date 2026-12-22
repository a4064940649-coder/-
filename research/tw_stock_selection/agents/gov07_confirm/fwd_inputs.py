#!/usr/bin/env python3
"""GOV07c 確認題　每日前推　輸入組裝工具。
把封存輸入組成回測引擎原本讀的格式，放在一個全新的工作目錄。接受兩種封存格式：
  GOV07C-ARCHIVE-1（正式；fwd_archive.py 產生）：<forward>/inputs/_init/、inputs/<D>/、inputs/_year_<YYYY>/、inputs/_closure_<D>/，
      每包一個 MANIFEST.json，以 prev_manifest_sha256 依封存先後串成單一雜湊鏈（依指標走，不依名稱；不得分岔、不得有鏈外的包）；
  GOV07C-PACK-P1（第一階段合成資料包；synth_gen.py 產生）：_init/ 與 days/<D>/，每包一個 MANIFEST.sha256，沒有鏈。
兩種格式包內的資料檔名與內容格式相同；差別只在清單與鏈。
補列包（GOV07C-AMEND-1；governance/GOV07c_AMEND_SPEC.txt 1c0fde4e9de4 第一、四、七節；D-237 ③）inputs/<D>.amend<n>/：fwd_archive.py amend 封存，與其他包同一條鏈。
  組裝時套用「鏈上、所屬日 D ≤ 止日」的全部補列包（不論封存在止日那一包之前或之後；期末整段重播套用全部已收件的補列包，6.4），依鏈的封存先後；
  同一路徑以鏈上最後一個補列包為準（沒有選擇權）。每包核對（任一不符即拒絕）：kind＝amend、amend.format＝GOV07C-AMEND-1、class 只能 C 或 E、
  pack＝包名、target_pack＝鏈上 D 那個每日包（名稱與 MANIFEST sha256）、earliest_data_date＝D、同一 D 的 n 從 1 起連號；
  replaced_files 只准 (C) twt49u_<D>.csv、reduce_<D>.csv，(E) daily_<D>.csv（別日的檔、營收快照、0050 含息序列 e50_row 路徑、其他路徑一律拒絕），
  每筆 new_sha256＝包內該檔、old_sha256＝套用前的現行內容（原包或前一個補列包；原本沒有＝null）；包內其他檔只准 evidence_*、mon_receipt_*；
  MON 收件檔恰一份、雜湊＝amend.mon_receipt、format GOV07C-RECEIPT-1、kind amend、date＝D、pack＝包名、evidence_sha256＝amend 物件（不含 mon_receipt 鍵）
  以鍵排序、緊湊分隔、UTF-8 寫出的 sha256。取代後的日 K 照每日包同樣核對（欄名、日期、0050 一列）。
  (E) 類取代後日 K 中 stock_id＝0050 的列須與該日原每日包日 K 的 0050 列相同（各欄逐字，只有 change 欄以數值比），否則拒絕（D-247 B2：0050 含息序列由首見日 K 算出並累積，補列包改不到）。
ruleupd（GOV07C-RULEUPD-1；AMEND 規格第九節；D-250、D-251 M3）inputs/_ruleupd_<A|B>_<v>/：(A) deadline_exceptions.csv、(B) ins15_list.csv 的整檔新版本。
  每日組裝取「封存在止日那個每日包之前」的各表最後一版；期末組裝（--final；止日＝評估日、判定用）取鏈上全部 ruleupd 的最後一版；沒有就用基準包登記版（第 0 版）。
  沒有選擇權（不得指定版本）。每包核對：kind＝ruleupd、format GOV07C-RULEUPD-1、pack／table／version／file 與包名相符、同表 v 自 1 連號、包內只准該表檔＋evidence_*＋mon_receipt_*、
  prev_table_sha256＝前一版、new_table_sha256＝包內檔、row_diff＝重算（只准尾端新增或原位更正、刪列拒絕、無雙引號）、更正列須對到出處 rows、
  MON 收件檔恰一份（kind ruleupd、date＝effective_signal_date、pack＝包名、evidence_sha256＝ruleupd 物件去掉 mon_receipt 的 canon sha256）。
  ASSEMBLY.json 有用到 ruleupd 時加 ruleupd 欄 [[包名, MANIFEST sha256, 表, 版]…]（沒有就不加鍵）。
組出的目錄：
  daily_repo/                         本地 git 倉庫（bare）；HEAD 樹 data/universe/daily/<D>.csv（引擎只會用 git ls-tree HEAD／cat-file 讀日 K）
  twt49u/twse-exright/<年>/<年-月>.csv.gz   除權息參考價事件（gzip mtime＝0，重產逐位元相同）
  twse_reduce_events.csv              減資／面額變更事件
  rev_deadline/deadline_exceptions.csv、ins15_list.csv
  etf_0050_tr.csv                     0050 含息序列（基準＋每日列，只在尾端加列）
  taiex_twii.csv                      加權指數（凍結檔，不延伸；D-193 ③）
  tw_revenue.csv                      月營收基準檔（或 --rev-single 指定的單一檔）
  rev_snap/rev_snap_<YYYY-MM>.csv     逐訊號月快照（每日包內有才有）＋ rev_snap_<YYYY-MM>.meta.json（N2：組裝時核對讀法甲、訊號日＝該包日期、
                                      截止＝訊號日 14:00Z、收件期限＝14:30Z、快照檔 sha256；不符即拒絕；進入點再核一次）
  calendar.csv（A1，D-218 ②(a)；登記文件 1.4 (i)）：止日 ≤ 基準包止日時＝基準包日曆原檔；否則＝基準包日曆原檔（只到基準包止日）接上
      （基準包止日, 止日] 的實際開市日＝鏈上各年度檔 scheduled_<YYYY>.csv 的排定開市日扣掉鏈上臨時休市補記的日期。不由有沒有日 K 導出。
  ASSEMBLY.json（各檔 sha256、git tree／commit sha、所用各包 MANIFEST 的 sha256）
用法：python3 -I -B fwd_inputs.py --pack <包> --end YYYY-MM-DD --work <全新目錄> [--rev-single <檔>] [--init-repo <git 倉庫>] [--final]
  只用鏈上到「日期 ≤ --end 的最後一個每日包」為止的前段；(init_end, end] 之間實際開市日的每一天都必須有包，缺一天即停（待補、待認定期間不重播）。
  每日包內的事件列：事件日須在（前一個實際開市日, 該包日期]（A5：臨時休市日的事件檔隨其後第一個交易日收件）。
  營收快照 meta 的 empty_month（A6）：當月一家都沒到的空快照照收，進入點另行處理。
  --init-repo：基準包若以 _init/daily_blobs.csv（name,blob_sha）表示日 K，從這個倉庫以 git cat-file 讀出（只讀；--no-optional-locks）。
本程式不 import 引擎、不算任何數字；只搬檔、核對 sha256、建 git 物件。git 一律 GIT_NO_LAZY_FETCH=1、GIT_NO_REPLACE_OBJECTS=1（R1）、-c gc.auto=0、作者與時間寫固定值，
所以同一包輸入組出的 tree sha 與 commit sha 相同。"""
import sys, os, io, csv, gzip, json, hashlib, argparse, subprocess, shutil, datetime as dt
from pathlib import Path

GIT_ENV = dict(GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT='0',
               GIT_AUTHOR_NAME='gov07c', GIT_AUTHOR_EMAIL='gov07c@invalid', GIT_AUTHOR_DATE='2000-01-01T00:00:00 +0000',
               GIT_COMMITTER_NAME='gov07c', GIT_COMMITTER_EMAIL='gov07c@invalid', GIT_COMMITTER_DATE='2000-01-01T00:00:00 +0000',
               PATH=os.environ.get('PATH', '/usr/bin:/bin'), LC_ALL='C')
DAILY_COLS = 'key,date,stock_id,name,market,open,high,low,close,volume,amount,change,limit,shares,transactions,price_basis,last_price'


class AssemblyError(Exception):
    pass


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(p):
    return sha256_bytes(Path(p).read_bytes())


def git(repo, *args, stdin=None, lockfree=False):
    pre = ['--no-optional-locks'] if lockfree else []
    r = subprocess.run(['git', *pre, '-c', 'gc.auto=0', '-C', str(repo), *args], input=stdin, capture_output=True, env=GIT_ENV)
    if r.returncode != 0:
        raise AssemblyError(f'git {args[0]} 失敗：{r.stderr.decode("utf-8", "replace")[:300]}')
    return r.stdout


def check_manifest(d):
    """核對 d/MANIFEST.sha256（sha256sum 格式）：列出的檔都在且 sha 相符、目錄內沒有清單以外的檔。回傳 MANIFEST 本身的 sha256。"""
    mf = d / 'MANIFEST.sha256'
    if not mf.is_file():
        raise AssemblyError(f'缺 MANIFEST：{d}')
    listed = {}
    for line in mf.read_text(encoding='utf-8').splitlines():
        h, name = line.split('  ', 1); listed[name] = h
    actual = {x.relative_to(d).as_posix() for x in d.rglob('*') if x.is_file() and x.name != 'MANIFEST.sha256'}
    if set(listed) != actual:
        raise AssemblyError(f'MANIFEST 與目錄內容不符：{d}（多 {sorted(actual - set(listed))[:3]}、少 {sorted(set(listed) - actual)[:3]}）')
    for name, h in listed.items():
        if sha256_file(d / name) != h:
            raise AssemblyError(f'sha256 不符：{d / name}')
    return sha256_file(mf)


def kind_of(name):
    """包名 → 種類（init、day、year、closure、rate、amend、ruleupd）；其他（暫存目錄等）回傳 None。"""
    ok_date = lambda x: len(x) == 10 and x[4] == '-' and x[7] == '-' and (x[:4] + x[5:7] + x[8:]).isdigit()
    if name == '_init':
        return 'init'
    if ok_date(name):
        return 'day'
    if name.startswith('_year_') and len(name) == 10 and name[6:].isdigit():
        return 'year'
    if name.startswith('_closure_') and ok_date(name[9:]):
        return 'closure'
    if name.startswith('_rate_') and len(name) == 13 and name[10] == '-' and (name[6:10] + name[11:]).isdigit():
        return 'rate'                                        # K3（D-240）：逐月利率包；組裝只核 MANIFEST 與鏈，不取用內容
    if len(name) > 16 and ok_date(name[:10]) and name[10:16] == '.amend' and name[16:].isdigit() and name[16] != '0':
        return 'amend'                                       # 補列包 <D>.amend<n>（GOV07C-AMEND-1）
    if name[:11] in ('_ruleupd_A_', '_ruleupd_B_') and name[11:].isdigit() and name[11:12] != '0':
        return 'ruleupd'                                     # (A)(B) 規則表更新 _ruleupd_<A|B>_<v>（GOV07C-RULEUPD-1；D-250、D-251）
    return None


def canon_sha(obj):
    """補列包 amend 物件的雜湊（MON 收件檔 evidence_sha256 所引）：鍵排序、緊湊分隔、UTF-8。"""
    return sha256_bytes(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8'))


def rows_0050(b):
    """日 K 中 stock_id＝0050 的列（第 3 欄）；各欄逐字，只有 change 欄（第 12 欄）以數值比（轉檔寫法為 Python float 字串；引擎不讀此欄）。"""
    try:
        rows = [x.split(',') for x in b.decode('utf-8').split('\n')[1:] if x]
    except UnicodeDecodeError:
        return None
    out = []
    for f in rows:
        if len(f) > 11 and f[2] == '0050':
            try:
                f[11] = repr(float(f[11])) if f[11] else ''
            except ValueError:
                pass
            out.append(f)
    return out


RULE_FILES = {'A': 'deadline_exceptions.csv', 'B': 'ins15_list.csv'}


def table_diff(prev_b, new_b, table):
    """規則表新舊整檔比對（與 fwd_archive.table_diff 同一寫法）：UTF-8、無 BOM、無雙引號、無 \\r、以 \\n 結尾、無空列、欄名相同；
    既有列只准原位保留或原位更正、新列只准接在尾端、刪列拒絕；A 的 rev_month、B 的 (code, start_month) 不得重複。回傳 row_diff。"""
    try:
        if new_b.startswith(b'\xef\xbb\xbf') or b'"' in new_b or b'\r' in new_b or not new_b.endswith(b'\n'):
            raise ValueError
        P, N = prev_b.decode('utf-8').rstrip('\n').split('\n'), new_b.decode('utf-8').split('\n')[:-1]
    except (UnicodeDecodeError, ValueError):
        raise AssemblyError('規則表須 UTF-8、無 BOM、無雙引號與 \\r、以換行結尾')
    if not N or N[0] != P[0] or any(not x for x in N):
        raise AssemblyError('規則表欄名與前一版不同或有空列')
    h = N[0].split(','); kc = ('rev_month',) if table == 'A' else ('code', 'start_month')
    if any(k not in h for k in kc) or any(len(x.split(',')) != len(h) for x in N[1:]):
        raise AssemblyError('規則表欄數不符或缺鍵欄')
    keys = [tuple(x.split(',')[h.index(k)] for k in kc) for x in N[1:]]
    if len(set(keys)) != len(keys) or len(N) < len(P):
        raise AssemblyError('規則表的鍵重複，或新版少了列（刪列一律拒絕）')
    out = dict(added=[dict(row=i, new=N[i]) for i in range(len(P), len(N))],
               corrected=[dict(row=i, old=P[i], new=N[i]) for i in range(1, len(P)) if N[i] != P[i]])
    if not out['added'] and not out['corrected']:
        raise AssemblyError('規則表新版與前一版相同')
    return out


def apply_ruleupd(droot, init, use, mans):
    """依鏈序核對並套用 ruleupd 包（規則見檔頭）。回傳 ({檔名: bytes}, [[包名, MANIFEST sha256, 表, 版]…])。"""
    cur = {fn: (init / fn).read_bytes() for fn in RULE_FILES.values()}; ver = {'A': 0, 'B': 0}; out = []
    for n in use:
        if kind_of(n) != 'ruleupd':
            continue
        T, v = n[9], int(n[11:]); fn = RULE_FILES[T]; man = mans[n][1]; ru = man.get('ruleupd')
        if man.get('kind') != 'ruleupd' or not isinstance(ru, dict) or ru.get('format') != 'GOV07C-RULEUPD-1' or ru.get('pack') != n \
                or ru.get('table') != T or ru.get('version') != v or ru.get('file') != fn:
            raise AssemblyError(f'ruleupd 包格式、表或版號與包名不符：{n}')
        if v != ver[T] + 1:
            raise AssemblyError(f'ruleupd 版號不連號（{T} 表上一版 {ver[T]}）：{n}')
        listed = {e['path']: e['sha256'] for e in man['files']}
        rcs = [p for p in listed if p.startswith('mon_receipt_')]
        bad = [p for p in listed if p != fn and not p.startswith('evidence_') and not p.startswith('mon_receipt_')]
        if bad or fn not in listed:
            raise AssemblyError(f'ruleupd 包只准整檔取代 {fn}（另只准 evidence_*、mon_receipt_*）：{n} {bad[:3]}')
        nb = (droot / n / fn).read_bytes()
        if ru.get('prev_table_sha256') != sha256_bytes(cur[fn]) or ru.get('new_table_sha256') != listed[fn]:
            raise AssemblyError(f'ruleupd 包 {n}：prev_table_sha256 不是前一版或 new_table_sha256 不是包內檔')
        if ru.get('row_diff') != table_diff(cur[fn], nb, T):
            raise AssemblyError(f'ruleupd 包 {n}：row_diff 與重算的新舊差異不符')
        srcs = ru.get('official_sources')
        if not isinstance(srcs, list) or not srcs or any(x['row'] not in {r for s in srcs for r in (s or {}).get('rows', [])} for x in ru['row_diff']['corrected']):
            raise AssemblyError(f'ruleupd 包 {n}：沒有官方出處，或更正列沒有對到出處')
        eff = ru.get('effective_signal_date') or ''
        if not (len(eff) == 10 and eff[4] == '-' and eff[7] == '-') or not isinstance(ru.get('sealed_before_effect'), bool):
            raise AssemblyError(f'ruleupd 包 {n}：effective_signal_date 或 sealed_before_effect 格式不符')
        mr = ru.get('mon_receipt') or {}
        if len(rcs) != 1 or mr.get('file') != rcs[0] or mr.get('sha256') != listed[rcs[0]]:
            raise AssemblyError(f'ruleupd 包的 MON 收件檔不是恰好一份或雜湊不符：{n}')
        r = json.loads((droot / n / rcs[0]).read_bytes())
        body = {k: v_ for k, v_ in ru.items() if k != 'mon_receipt'}
        if r.get('format') != 'GOV07C-RECEIPT-1' or r.get('kind') != 'ruleupd' or r.get('date') != eff or r.get('pack') != n or r.get('evidence_sha256') != canon_sha(body):
            raise AssemblyError(f'ruleupd 包的 MON 收件檔格式、種類、日期、包名或所引雜湊不符：{n}')
        cur[fn] = nb; ver[T] = v
        out.append([n, mans[n][0], T, v])
    return cur, out


def apply_amends(droot, use, mans, chain_sha):
    """依鏈序核對並套用補列包。回傳 ({(D, 檔名): bytes}, [[包名, MANIFEST sha256, class, D]…])。規則見檔頭。"""
    eff, out, seen = {}, [], {}
    for n in use:
        if kind_of(n) != 'amend':
            continue
        D = n[:10]; man = mans[n][1]; am = man.get('amend')
        if man.get('kind') != 'amend' or not isinstance(am, dict) or am.get('format') != 'GOV07C-AMEND-1' or am.get('class') not in ('C', 'E') \
                or am.get('pack') != n or am.get('earliest_data_date') != D:
            raise AssemblyError(f'補列包格式、類別或所屬日不符（只准 C、E）：{n}')
        tp = am.get('target_pack') or {}
        if tp.get('name') != D or chain_sha.get(D) is None or tp.get('manifest_sha256') != chain_sha[D]:
            raise AssemblyError(f'補列包的 target_pack 不是鏈上 {D} 那個每日包：{n}')
        seen[D] = seen.get(D, 0) + 1
        if n != f'{D}.amend{seen[D]}':
            raise AssemblyError(f'補列包編號不連號：{n}')
        allowed = {'C': {f'twt49u_{D}.csv', f'reduce_{D}.csv'}, 'E': {f'daily_{D}.csv'}}[am['class']]
        rp = am.get('replaced_files') or []
        paths = [x.get('path') for x in rp]
        if not rp or len(set(paths)) != len(paths) or not set(paths) <= allowed:
            raise AssemblyError(f'補列包取代了不准的路徑（{am["class"]} 類只准 {sorted(allowed)}）：{n} {paths}')
        listed = {e['path']: e['sha256'] for e in man['files']}
        rcs = [p for p in listed if p.startswith('mon_receipt_')]
        bad = [p for p in listed if p not in paths and not p.startswith('evidence_') and not p.startswith('mon_receipt_')]
        if bad:
            raise AssemblyError(f'補列包內有清單以外的資料檔：{n} {bad[:3]}')
        mr = am.get('mon_receipt') or {}
        if len(rcs) != 1 or mr.get('file') != rcs[0] or mr.get('sha256') != listed[rcs[0]]:
            raise AssemblyError(f'補列包的 MON 收件檔不是恰好一份或雜湊不符：{n}')
        r = json.loads((droot / n / rcs[0]).read_bytes())
        body = {k: v for k, v in am.items() if k != 'mon_receipt'}
        if r.get('format') != 'GOV07C-RECEIPT-1' or r.get('kind') != 'amend' or r.get('date') != D or r.get('pack') != n or r.get('evidence_sha256') != canon_sha(body):
            raise AssemblyError(f'補列包的 MON 收件檔格式、種類、日期、包名或所引雜湊不符：{n}')
        for x in rp:
            cur = eff.get((D, x['path']))
            if cur is None and (droot / D / x['path']).is_file():
                cur = (droot / D / x['path']).read_bytes()
            if x.get('old_sha256') != (sha256_bytes(cur) if cur is not None else None) or x.get('new_sha256') != listed.get(x['path']):
                raise AssemblyError(f'補列包 {n} 的 {x["path"]}：old_sha256 不是套用前的現行內容或 new_sha256 不是包內檔')
            nb = (droot / n / x['path']).read_bytes()
            if am['class'] == 'E' and (droot / D / x['path']).is_file() and rows_0050(nb) != rows_0050((droot / D / x['path']).read_bytes()):
                raise AssemblyError(f'補列包 {n} 的日 K 改到 0050 列（與原每日包不同）：0050 含息序列補不到，拒絕（D-247 B2）')
            eff[(D, x['path'])] = nb
        out.append([n, mans[n][0], am['class'], D])
    return eff, out


def check_manifest_json(d, name, prev):
    """核對 GOV07C-ARCHIVE-1 的 MANIFEST.json：格式、日期、鏈（prev_manifest_sha256）、列出的檔都在且 sha256 與位元組數相符、沒有清單以外的檔。
    回傳 (MANIFEST 的 sha256, MANIFEST 內容)。"""
    mf = d / 'MANIFEST.json'
    if not mf.is_file():
        raise AssemblyError(f'缺 MANIFEST：{d}')
    mb = mf.read_bytes(); man = json.loads(mb)
    if man.get('format') != 'GOV07C-ARCHIVE-1' or man.get('date') != name or man.get('prev_manifest_sha256') != prev:
        raise AssemblyError(f'雜湊鏈或格式不符：{d}')
    listed = {e['path']: e for e in man['files']}
    actual = {x.relative_to(d).as_posix() for x in d.rglob('*') if x.is_file() and x.name != 'MANIFEST.json'}
    if set(listed) != actual:
        raise AssemblyError(f'MANIFEST 與目錄內容不符：{d}（多 {sorted(actual - set(listed))[:3]}、少 {sorted(set(listed) - actual)[:3]}）')
    for rel, e in listed.items():
        b = (d / rel).read_bytes()
        if sha256_bytes(b) != e['sha256'] or len(b) != e['bytes']:
            raise AssemblyError(f'sha256 不符：{d / rel}')
    return sha256_bytes(mb), man


def check_daily(b, day, where, need_0050=False):
    """日 K 收件條件（第一階段只做格式面）：欄名相同、至少一列、每列日期都是檔名那一天（面板用檔內日期、創新板旗標用檔名，兩者必須一致）。
    含雙引號（b'"'）的檔一律拒絕（D-248 N2）。need_0050（每日包）：必須有 0050 一列；「有列但無成交」是停牌、照收，「沒有這一列」是收件不符（MON 5.8）。"""
    if b'"' in b:                                              # D-248 N2：含雙引號的日 K 一律拒收（split 與 pandas 讀法會不同）
        raise AssemblyError(f'日 K 含雙引號：{where}')
    try:
        lines = b.decode('utf-8').split('\n')
    except UnicodeDecodeError:
        raise AssemblyError(f'日 K 不是 UTF-8：{where}')
    if lines[0] != DAILY_COLS:
        raise AssemblyError(f'日 K 欄名不符：{where}')
    body = [ln for ln in lines[1:] if ln]
    if not body:
        raise AssemblyError(f'日 K 沒有資料列：{where}')
    for ln in body:
        f = ln.split(',')
        if len(f) != 17 or f[1] != day:
            raise AssemblyError(f'日 K 欄數不是 17 或檔內日期不是 {day}：{where}')
    if need_0050 and not any(ln.split(',', 3)[2] == '0050' for ln in body):
        raise AssemblyError(f'日 K 沒有 0050 一列：{where}')


def gz_bytes(b):
    buf = io.BytesIO()
    with gzip.GzipFile(filename='', mode='wb', fileobj=buf, compresslevel=9, mtime=0) as g:
        g.write(b)
    return buf.getvalue()


def concat_csv(parts, where):
    """多個同欄名 CSV（bytes）接成一個：第一個的欄名列＋各檔資料列，依給定順序（只在尾端加列）。"""
    hdr = None; out = []
    for name, b in parts:
        lines = [x for x in b.decode('utf-8').split('\n') if x]
        if hdr is None:
            hdr = lines[0]
        elif lines[0] != hdr:
            raise AssemblyError(f'{where}：欄名不一致（{name}）')
        out += lines[1:]
    return hdr, out


def assemble(pack, end, work, rev_single=None, init_repo=None, final=False):
    pack, work = Path(pack), Path(work)
    if work.exists():
        raise AssemblyError(f'工作目錄已存在：{work}')
    archive = (pack / 'inputs' / '_init' / 'MANIFEST.json').is_file()
    if archive:
        init = pack / 'inputs' / '_init'; droot = pack / 'inputs'
        names = sorted(p.name for p in droot.iterdir() if p.is_dir())
        odd = [n for n in names if kind_of(n) is None]
        if odd:
            raise AssemblyError(f'inputs/ 下有不認得的目錄（未完成的暫存目錄等）：{odd[:3]}')
        mans = {}
        for n in names:
            mb = (droot / n / 'MANIFEST.json').read_bytes() if (droot / n / 'MANIFEST.json').is_file() else None
            if mb is None:
                raise AssemblyError(f'缺 MANIFEST：{droot / n}')
            mans[n] = (sha256_bytes(mb), json.loads(mb))
        order = []; prev = None                              # 依 prev 指標排出封存先後
        while True:
            nxt = [n for n in names if mans[n][1].get('prev_manifest_sha256') == prev]
            if len(nxt) > 1:
                raise AssemblyError(f'雜湊鏈分岔：{nxt[:3]}')
            if not nxt:
                break
            order.append(nxt[0]); prev = mans[nxt[0]][0]
        if not order or order[0] != '_init' or len(order) != len(names):
            raise AssemblyError(f'雜湊鏈斷了或第一包不是基準包：鏈外 {sorted(set(names) - set(order))[:3]}')
        h0, man0 = check_manifest_json(init, '_init', None)
        meta = dict(format='GOV07C-ARCHIVE-1', init_end=man0['init_end'], synthetic=man0.get('synthetic'))
        cal_file = init / 'calendar.csv'
        days_all = [n for n in order if kind_of(n) == 'day']
        last_k = max([i for i, n in enumerate(order) if kind_of(n) == 'day' and n <= end], default=0)
        is_am = lambda i, n: kind_of(n) == 'amend' and n[:10] <= end
        is_ru = lambda i, n: kind_of(n) == 'ruleupd' and (final or i <= last_k)       # D-251 M3 (b)：每日組裝＝止日那包之前封存的；期末（--final）＝鏈上全部
        cut = max([last_k] + [i for i, n in enumerate(order) if is_am(i, n) or is_ru(i, n)])
        use = [n for i, n in enumerate(order[:cut + 1]) if is_am(i, n) or is_ru(i, n) or (kind_of(n) not in ('amend', 'ruleupd') and i <= last_k)]
        order = order[:cut + 1]                              # 鏈的前段：到日期 ≤ 止日的最後一個每日包為止，另加其後封存、所屬日 ≤ 止日的補列包（只核鏈、不用其間的包）
        if days_all != sorted(days_all):
            raise AssemblyError('每日包的封存先後不是日期順序（跳日封存）')
        have = [n for n in use if kind_of(n) == 'day']
    else:
        meta = json.loads((pack / 'PACK.json').read_text(encoding='utf-8'))
        if meta.get('format') != 'GOV07C-PACK-P1':
            raise AssemblyError('未知的包格式')
        init = pack / '_init'; droot = pack / 'days'; cal_file = pack / 'calendar.csv'
        have = sorted(p.name for p in droot.iterdir() if p.is_dir()) if droot.is_dir() else []
    cal = [x for x in cal_file.read_text(encoding='utf-8').split('\n')[1:] if x]
    init_end = meta['init_end']
    cal_bytes = cal_file.read_bytes()
    if archive:
        if cal[-1] != init_end:
            raise AssemblyError('基準包日曆的最後一日必須是基準包止日（A1）')
        years, closures = {}, set()
        for n in order:
            k = kind_of(n)
            if k == 'year':
                y = int(n[6:]); rows = [x for x in (droot / n / f'scheduled_{y}.csv').read_text(encoding='utf-8').split('\n') if x]
                if rows[0] != 'date' or rows[1:] != sorted(set(rows[1:])) or any(x[:4] != str(y) for x in rows[1:]):
                    raise AssemblyError(f'年度檔排定開市日清單格式不符：{n}')
                years[y] = rows[1:]
            elif k == 'closure':
                closures.add(n[9:])
        y = (dt.date.fromisoformat(init_end) + dt.timedelta(days=1)).year; ext = []     # 與 fwd_archive 同：自基準包止日次日那一年起逐年連續
        while y in years:
            ext += [d for d in years[y] if d > init_end and d not in closures]; y += 1
        if end > init_end:
            cal = cal + [d for d in ext if d <= end]
            cal_bytes = cal_bytes + ''.join(d + '\n' for d in ext if d <= end).encode('utf-8')
    if end not in cal:
        raise AssemblyError(f'止日 {end} 不在交易日曆內')
    need = [d for d in cal if init_end < d <= end]
    miss = [d for d in need if d not in have]
    if miss:
        raise AssemblyError(f'缺每日包：{miss[:5]}（共 {len(miss)} 日）')
    eff, amends, ruleupds = {}, [], []
    rules = {fn: (init / fn).read_bytes() for fn in RULE_FILES.values()}
    if archive:
        chain = [('_init', h0)]; prev = h0; use_set = set(use)
        for d in order[1:]:                                  # 鏈前段的每一包都核對（每日包須是實際開市日）
            hh = check_manifest_json(droot / d, d, prev)[0]; prev = hh
            if d not in use_set:
                continue
            if kind_of(d) == 'day' and d not in need:
                raise AssemblyError(f'每日包 {d} 不是基準包之後的實際開市日')
            chain.append((d, hh))
        eff, amends = apply_amends(droot, use, mans, {n: h for n, h in chain if kind_of(n) == 'day'})
        rules, ruleupds = apply_ruleupd(droot, init, use, mans)
    else:
        chain = [('_init', check_manifest(init))] + [(d, check_manifest(droot / d)) for d in need]
    work.mkdir(parents=True)

    # ---- 日 K：本地 git 倉庫
    blobs = work / '_blobs'; blobs.mkdir()
    names = []
    prev_day = {d: ([init_end] + need)[i] for i, d in enumerate(need)}
    if (init / 'daily_blobs.csv').is_file():
        if init_repo is None:
            raise AssemblyError('基準包以 blob 清單表示日 K，須給 --init-repo')
        for r in csv.DictReader(io.StringIO((init / 'daily_blobs.csv').read_text(encoding='utf-8'))):
            if r['name'][:10] > end:
                continue
            b = git(init_repo, 'cat-file', 'blob', r['blob_sha'], lockfree=True)
            if hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest() != r['blob_sha']:
                raise AssemblyError(f'blob sha 不符：{r["name"]}')
            check_daily(b, r['name'][:10], r['name'])
            (blobs / r['name']).write_bytes(b); names.append(r['name'])
    else:
        for f in sorted((init / 'daily').glob('*.csv')):
            if f.name[:10] > end:
                continue
            b = f.read_bytes(); check_daily(b, f.name[:10], f)
            (blobs / f.name).write_bytes(b); names.append(f.name)
    for d in need:
        f = droot / d / f'daily_{d}.csv'
        if not f.is_file():
            raise AssemblyError(f'每日包缺日 K：{d}')
        b = eff.get((d, f.name)) or f.read_bytes(); check_daily(b, d, f, need_0050=True)
        (blobs / f'{d}.csv').write_bytes(b); names.append(f'{d}.csv')
    names = sorted(names)
    if [n[:10] for n in names] != [d for d in cal if names and names[0][:10] <= d <= end]:
        raise AssemblyError('日 K 檔的日期與交易日曆不符（中間缺日或多出非交易日）')
    if len(set(names)) != len(names):
        raise AssemblyError('日 K 檔名重複')
    repo = work / 'daily_repo'
    subprocess.run(['git', '-c', 'gc.auto=0', 'init', '-q', '--bare', '--initial-branch=main', str(repo)], check=True, env=GIT_ENV, capture_output=True)
    shas = git(repo, 'hash-object', '-w', '--stdin-paths', stdin=''.join(f'{blobs / n}\n' for n in names).encode()).decode().split()
    if len(shas) != len(names):
        raise AssemblyError('hash-object 回傳筆數不符')
    t = git(repo, 'mktree', stdin=''.join(f'100644 blob {s}\t{n}\n' for s, n in zip(shas, names)).encode()).decode().strip()
    for sub in ('daily', 'universe', 'data'):
        t = git(repo, 'mktree', stdin=f'040000 tree {t}\t{sub}\n'.encode()).decode().strip()
    commit = git(repo, 'commit-tree', t, '-m', 'gov07c assembled daily').decode().strip()
    git(repo, 'update-ref', 'refs/heads/main', commit)
    if git(repo, 'for-each-ref', '--format=%(refname)') != b'refs/heads/main\n':        # R1（D-232）：組好的倉庫只准 refs/heads/main 一筆參照
        raise AssemblyError('日 K 倉庫的參照不是恰好 refs/heads/main 一筆')
    shutil.rmtree(blobs)
    daily_ls = sha256_bytes(git(repo, 'ls-tree', 'HEAD', 'data/universe/daily/'))   # 進入點以同一指令的輸出核對（組裝後倉庫不得被改）

    # ---- 事件、0050、加權指數、名單、營收
    out = {}

    def put(rel, b):
        p = work / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b); out[rel] = sha256_bytes(b)

    def day_parts(prefix):
        return [(f'{d}/{prefix}_{d}.csv', eff.get((d, f'{prefix}_{d}.csv')) or (droot / d / f'{prefix}_{d}.csv').read_bytes()) for d in need
                if (d, f'{prefix}_{d}.csv') in eff or (droot / d / f'{prefix}_{d}.csv').is_file()]

    def events(base_name, prefix):
        """基準包的列：事件日晚於止日者略過（止日可以早於基準包止日；引擎本來就只用面板內的日期）。
        每日包的列：事件日必須在（前一個實際開市日, 該包日期]（A5），否則報錯。回傳 (欄名, 列)。"""
        hdr, rows = concat_csv([(f'_init/{base_name}', (init / base_name).read_bytes())], prefix)
        rows = [r for r in rows if r[:10] <= end]
        for name, b in day_parts(prefix):
            h2, r2 = concat_csv([(name, b)], prefix)
            dd = name[:10]
            if h2 != hdr or any(not (prev_day[dd] < r[:10] <= dd) for r in r2) or (prefix == 'e50_row' and any(r[:10] != dd for r in r2)):
                raise AssemblyError(f'{prefix}：每日包的欄名不符或事件日不在（前一交易日, 該包日期]（{name}）')
            rows += r2
        return hdr, rows

    hdr, rows = events('twt49u.csv', 'twt49u')
    bym = {}
    for r in rows:
        bym.setdefault(r[:7], []).append(r)
    for ym in sorted(bym):
        put(f'twt49u/twse-exright/{ym[:4]}/{ym}.csv.gz', gz_bytes((hdr + '\n' + '\n'.join(bym[ym]) + '\n').encode()))
    if not bym:                                                  # 引擎對空目錄會報錯；放一個只有欄名的檔
        put(f'twt49u/twse-exright/{end[:4]}/{end[:7]}.csv.gz', gz_bytes((hdr + '\n').encode()))
    hdr, rows = events('reduce.csv', 'reduce')
    put('twse_reduce_events.csv', (hdr + '\n' + ''.join(r + '\n' for r in rows)).encode())
    hdr, rows = events('etf_0050_tr.csv', 'e50_row')
    dates = [r.split(',')[0] for r in rows]
    if dates != sorted(set(dates)):
        raise AssemblyError('0050 含息序列日期未遞增或重複')
    put('etf_0050_tr.csv', (hdr + '\n' + ''.join(r + '\n' for r in rows)).encode())
    put('taiex_twii.csv', (init / 'taiex_twii.csv').read_bytes())
    put('rev_deadline/deadline_exceptions.csv', rules['deadline_exceptions.csv'])          # 沒有 ruleupd 包時＝基準包登記版（第 0 版）
    put('rev_deadline/ins15_list.csv', rules['ins15_list.csv'])
    put('tw_revenue.csv', Path(rev_single).read_bytes() if rev_single else (init / 'REV_BASE.csv').read_bytes())
    snaps = []
    for d in need:
        for f in sorted((droot / d).glob('rev_snap_*.csv')):
            month = f.name[9:16]
            if any(x['month'] == month for x in snaps):
                raise AssemblyError(f'同一營收月的快照出現在兩個每日包：{month}')
            mf = droot / d / f'rev_snap_{month}.meta.json'
            if not mf.is_file():
                raise AssemblyError(f'營收快照缺 meta：{d}/{f.name}')
            smeta = json.loads(mf.read_text(encoding='utf-8'))        # 別名不可用 meta（那是包本身的 meta）
            want = dict(format='GOV07C-REVSNAP-1', month=month, read='A', signal_day=d, cutoff_utc=f'{d}T14:00:00Z', receipt_deadline_utc=f'{d}T14:30:00Z',
                        snapshot_sha256=sha256_file(f))
            if not isinstance(smeta.get('empty_month', False), bool) or (smeta.get('empty_month') is True) != (smeta.get('n_current_month') == 0):
                raise AssemblyError(f'營收快照 meta 的 empty_month 與當月家數不一致：{d}/{f.name}')
            bad = [k for k in sorted(want) if smeta.get(k) != want[k]]
            if bad:
                raise AssemblyError(f'營收快照 meta 不是登記的讀法、截止時點或快照雜湊（N2）：{d}/{f.name} {bad}')
            put(f'rev_snap/{f.name}', f.read_bytes()); put(f'rev_snap/{mf.name}', mf.read_bytes())
            snaps.append(dict(month=month, pack_day=d, empty_month=smeta.get('empty_month') is True))
    put('calendar.csv', cal_bytes)
    info = dict(format='GOV07C-ASSEMBLY-P1', pack_format=meta['format'], synthetic=bool(meta.get('synthetic')), end=end, init_end=init_end,
                n_daily_files=len(names), daily_first=names[0][:10], daily_last=names[-1][:10], git_tree=t, git_commit=commit, daily_ls_sha256=daily_ls,
                manifest_chain_head=chain[-1][1], manifest_chain_sha256=sha256_bytes(''.join(f'{a} {b}\n' for a, b in chain).encode()),
                n_packs=len(chain), chain=[list(x) for x in chain], amends=amends, rev_single=bool(rev_single), rev_single_source=(dict(path=str(Path(rev_single).resolve()), sha256=sha256_file(rev_single)) if rev_single else None), rev_snapshots=snaps, files=dict(sorted(out.items())),
                assembler_sha256=sha256_file(__file__))
    if ruleupds:                                             # 沒有 ruleupd 時不加鍵：組裝紀錄與前版逐位元相同（assembler_sha256 除外）
        info['ruleupd'] = ruleupds
    (work / 'ASSEMBLY.json').write_text(json.dumps(info, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pack', required=True); ap.add_argument('--end', required=True); ap.add_argument('--work', required=True)
    ap.add_argument('--rev-single'); ap.add_argument('--init-repo')
    ap.add_argument('--final', action='store_true')          # 期末組裝（止日＝評估日、判定用）：採鏈上全部 ruleupd 的最後一版（D-251 M3 (b)）
    a = ap.parse_args()
    try:
        info = assemble(a.pack, a.end, a.work, a.rev_single, a.init_repo, a.final)
    except AssemblyError as e:
        print('error assemble', e); sys.exit(2)
    print('assembled', info['end'], info['git_tree'])


if __name__ == '__main__':
    main()
