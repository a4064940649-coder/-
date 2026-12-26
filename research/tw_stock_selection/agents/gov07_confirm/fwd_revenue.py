#!/usr/bin/env python3
"""GOV07c 確認題　月營收版本帳與逐訊號月快照（提案列第一層：取版、截止、涵蓋規則都在這裡；登記文件 13.4 (a)～(h)、D-196 ③、D-197 ③④⑤）。
不 import 引擎、不用 numpy／pandas。

一、版本帳 REV_VERSIONS.csv（只追加；同一（月份、市場、代號）每個版本一列）
    欄位 month,market,code,part,revenue_k_twd,kind,upstream_utc,received_utc,source_path,source_blob
    kind＝seen：上游 data/meta/revenue_seen/<月>/<時戳>.csv 逐批檔的一列（該批新看到的公司；欄位 stock_id,market,part,revenue）。
                upstream_utc＝檔名時戳（上游抓取時刻；檔名是台北時間，換成 UTC 後記入；D-429）。
    kind＝hist：上游 data/mops/revenue_hist/<月>_<twse|tpex>.csv（該月彙總表，上游會重抓）中，「當月營收」與版本帳內該格最新值不同的列＝更正值。
                upstream_utc＝被收件的那個上游 commit 的時間；part 沿用該格 seen 列的值（彙總表沒有 part 欄）。
                （S15：不是實際帶入更正的那個 commit 的時間——兩次收件之間隔了幾個 commit 時時戳偏晚，方向保守：更正值較晚才被採用。）
    received_utc＝本題收件時間（ingest 執行時刻）。兩個時戳都記；前推期間以本題收件紀錄為證。
    另有 REV_INGEST_LOG.csv（只追加）：每次 ingest 處理過的每個來源檔一列（含內容沒變的彙總表），用來證明「哪些月份的彙總表到哪一天還有在看」。
二、快照 rev_snap_<月>.csv（五欄，同引擎讀的營收檔）＝基準營收檔 ＋ 版本帳中月份在（基準最後月, 該月] 的格子，每格取一個版本：
    涵蓋：只收 part＝'0'（國內公司）；part 欄空白（從未在逐批檔出現過）的格子不收。不用名稱比對。
    截止：upstream_utc ≤ 截止時點且 received_utc ≤ 收件期限。兩者都由訊號日算出、不由外部給定（N2，2026-12-20）：
          截止時點＝訊號日台北 22:00＝<訊號日>T14:00:00Z；收件期限＝截止時點後 30 分鐘＝<訊號日>T14:30:00Z。
          截止後才到的批次當月不用（該公司當月無分數），不得事後補入。
    讀法甲（寫死，沒有開關）：符合上述條件的版本中取 upstream_utc 最新者（當月＝首次公布值或截止前已更正值；歷史月份＝當時已更正的值）。
          格子必須有一列 seen 版本符合條件才成立（只有 hist、沒有 seen 的格子不收，並計數）。
          （S14：以逐批檔為準——一家公司先出現在彙總表、其逐批列的時戳晚於截止時點者，當月不算；比「彙總表截止前已有」更嚴，方向保守。登記文件 13.4 照寫。）
          （前一版的 --read B 測試開關與外部給定的 --cutoff、--receipt-deadline 已移除；N2。）
    每份快照另出 rev_snap_<月>.meta.json：讀法（A）、訊號日、截止時點、收件期限、快照檔 sha256（組裝工具與進入點都核對這幾欄）、
    當月家數、截止後才到的家數、套用了更正值的格數（依月份）、用到的批次、各歷史月份彙總表最後一次被上游改動與
    最後一次被本題檢查的時間（＝「更正值可取得範圍」的證據）、缺批判定結果。快照一旦寫出不得重做（檔已存在即拒絕）。
三、缺批與延遲的判定與紀錄（MON 判定通過、附條件，D-211 ③(c)；N6 於 2026-12-20 照改）
    判準只用本月截止時點以前的資訊：到齊比＝當月截止前已到的 part＝0 家數 ÷「本月截止時，版本帳內上月已到的全部 part＝0 家數」
    （含上月截止後才到的；上月若本身缺批，分母不會因此變小）。上月在基準營收檔內時，分母＝基準檔該月家數。
    meta 另記上月在其自己截止時的家數與其後才到的家數（評估報告逐月列到齊比與截止後才到的家數，不只列 short 的月份）。
    到齊比 ≥ 0.97 記 complete；否則記 short。兩種都照樣只用截止前資料出快照（D-197 ④：不用截止後資料、照實記錄並揭露）；
    short 另寫 REV_BATCH_LOG.csv 一列並以結束碼 3 結束（快照已寫出），由排程通知 MON。第二來源時戳的認定：本草案不引入第二來源。
    當月截止前一家都沒到（A6，D-218 ②(c)）：照樣出快照（基準＋各歷史月，當月沒有任何一列），meta 記 empty_month＝true、batch_status＝short、結束碼 3；
    進入點對這個月放一列全為缺值的分數＝「股池內有分數不滿 50 家」，引擎當月不產生訊號、不換股（s10lib.make_signal_s10 L51～52）；評估報告逐月標記。
四、興櫃與未知市場（A3，D-218）：上游每月另有 <月>_esb.csv 興櫃彙總表、逐批檔也可能有興櫃列，不屬本題，略過並記數（ingest 回傳 skipped）；
    市場代碼不認得的檔或列一律拒絕（RevError 碼 4，封存工具記缺），不靜默略過。
git 子行程清掉環境中 GIT_ 開頭的設定（S7）。
用法：
  python3 -I -B fwd_revenue.py ingest   --upstream <git 倉庫> [--commit <sha>] --ledger-dir <目錄> --base-last YYYY-MM [--now <UTC ISO>]
  python3 -I -B fwd_revenue.py snapshot --ledger-dir <目錄> --base <基準營收檔> --month YYYY-MM --signal-day YYYY-MM-DD --out-dir <目錄>
  python3 -I -B fwd_revenue.py arrival  --seen-dir <.../meta/revenue_seen> --month YYYY-MM --cutoff <UTC ISO>     （歷史批次到達統計；資料統計，不是績效）
git 一律 --no-optional-locks、GIT_NO_LAZY_FETCH=1、-c gc.auto=0；本機沒有內容的檔丟錯（不把讀不到當成沒有資料）。"""
import sys, os, io, csv, gzip, json, hashlib, argparse, subprocess, datetime as dt
from pathlib import Path

LEDGER_COLS = 'month,market,code,part,revenue_k_twd,kind,upstream_utc,received_utc,source_path,source_blob'
INGEST_COLS = 'received_utc,upstream_commit,upstream_commit_utc,source_path,source_blob,rows,new_versions'
BATCH_COLS = 'month,cutoff_utc,n_current,n_prev,ratio,status,n_after_cutoff,last_batch_utc,written_utc'
SNAP_HEADER = 'month,market,code,name,revenue_k_twd'
COMPLETE_RATIO = 0.97
MK = {'twse': 'sii', 'tpex': 'otc', 'sii': 'sii', 'otc': 'otc'}
SKIP_MK = {'esb', 'rotc'}                                   # A3：興櫃彙總表與逐批列不屬本題（上市、上櫃）；略過並記數



class RevError(Exception):
    def __init__(self, msg, code=2):
        super().__init__(msg); self.code = code                 # 2＝參數或規則錯；4＝上游資料不符（封存工具記缺）


def iso(s):
    """各種寫法 → 'YYYY-MM-DDTHH:MM:SSZ'（UTC）。"""
    s = s.strip()
    if len(s) == 17 and s[10] == 'T' and ':' not in s:              # 檔名時戳 2026-10-13T040214＝台北時間（D-429）
        s = f'{s[:13]}:{s[13:15]}:{s[15:17]}+08:00'
    d = dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
    if d.tzinfo is None:
        raise RevError(f'時戳沒有時區：{s}')
    return d.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def ym_add(m, n):
    y, mm = int(m[:4]), int(m[5:7]); k = y * 12 + mm - 1 + n
    return f'{k // 12:04d}-{k % 12 + 1:02d}'


def fmt_val(s):
    v = float(s)
    if not v == v:
        raise RevError('營收不是數字')
    return f'{v:.1f}'


def _git(repo, *a, inp=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}         # S7
    env.update(GIT_NO_LAZY_FETCH='1', GIT_TERMINAL_PROMPT='0')
    r = subprocess.run(['git', '--no-optional-locks', '-c', 'gc.auto=0', '-C', str(repo), *a], input=inp, capture_output=True, env=env)
    if r.returncode != 0:
        raise RevError(f'git {a[0]} 失敗：{r.stderr.decode("utf-8", "replace")[:200]}')
    return r.stdout


def read_csv_rows(path):
    if not Path(path).is_file():
        return []
    with open(path, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def append_rows(path, header, rows):
    new = not Path(path).is_file()
    with open(path, 'a', encoding='utf-8', newline='') as fh:
        if new:
            fh.write(header + '\n')
        for r in rows:
            fh.write(','.join(str(x) for x in r) + '\n')


def ingest(upstream, commit, ledger_dir, base_last, now):
    ledger_dir = Path(ledger_dir); ledger_dir.mkdir(parents=True, exist_ok=True)
    LP, IP = ledger_dir / 'REV_VERSIONS.csv', ledger_dir / 'REV_INGEST_LOG.csv'
    led = read_csv_rows(LP); done = {(r['source_path'], r['source_blob']) for r in read_csv_rows(IP)}
    commit = _git(upstream, 'rev-parse', commit or 'HEAD').decode().strip()
    c_utc = iso(_git(upstream, 'show', '-s', '--format=%cI', commit).decode().strip())
    now = iso(now)
    latest = {}; part = {}                                   # (month, market, code) → 最新值；seen 的 part
    for r in led:
        k = (r['month'], r['market'], r['code']); latest[k] = r['revenue_k_twd']
        if r['kind'] == 'seen':
            part[k] = r['part']
    ls = _git(upstream, 'ls-tree', '-r', commit, 'data/meta/revenue_seen', 'data/mops/revenue_hist').decode().strip().split('\n')
    ent = [(l.split()[2], l.split('\t')[1]) for l in ls if l.endswith('.csv')]
    seen = sorted((p, s) for s, p in ent if '/revenue_seen/' in p and p.split('/')[-2] > base_last)
    hist = sorted((p, s) for s, p in ent if '/revenue_hist/' in p and p.rsplit('/', 1)[1][:7] > base_last)
    new_led, new_log = [], []
    skipped = dict(esb_files=0, esb_rows=0)
    hist_ok = []
    for p, s in hist:                                        # A3：彙總表檔名尾段＝市場；興櫃略過記數，未知市場明確拒絕
        mk = p.rsplit('/', 1)[1][8:-4]
        if mk in SKIP_MK:
            skipped['esb_files'] += 1
        elif mk not in MK:
            raise RevError(f'營收彙總表市場代碼不認得：{p}', 4)
        else:
            hist_ok.append((p, s))
    hist = hist_ok
    for p, s in seen + hist:                                 # 先逐批檔（依檔名時戳順序），後彙總表
        if (p, s) in done:
            continue
        body = _git(upstream, 'cat-file', 'blob', s).decode('utf-8-sig')
        rows = list(csv.DictReader(io.StringIO(body))); n_new = 0
        if '/revenue_seen/' in p:
            m = p.split('/')[-2]; ts = iso(p.rsplit('/', 1)[1].replace('_first', '')[:17])
            for r in rows:
                if r['market'].strip() in SKIP_MK:
                    skipped['esb_rows'] += 1; continue
                if r['market'].strip() not in MK:
                    raise RevError(f'逐批檔市場代碼不認得：{p} {r["market"]!r}', 4)
                k = (m, MK[r['market'].strip()], r['stock_id'].strip()); v = fmt_val(r['revenue'])
                if k in latest and latest[k] == v and k in part:
                    continue                                 # 同值重列（上游偶有整批重列）不另記版本
                new_led.append((*k, r['part'].strip(), v, 'seen', ts, now, p, s)); latest[k] = v; part.setdefault(k, r['part'].strip()); n_new += 1
        else:
            name = p.rsplit('/', 1)[1]; m = name[:7]; mk = MK[name[8:-4]]
            for r in rows:
                if not (r.get('當月營收') or '').strip():
                    continue
                k = (m, mk, r['stock_id'].strip()); v = fmt_val(r['當月營收'])
                if latest.get(k) == v:
                    continue
                new_led.append((*k, part.get(k, ''), v, 'hist', c_utc, now, p, s)); latest[k] = v; n_new += 1
        new_log.append((now, commit, c_utc, p, s, len(rows), n_new))
    for p, s in hist:                                        # 內容沒變的彙總表也記一列「這次有看」
        if (p, s) in done:
            new_log.append((now, commit, c_utc, p, s, '', 0))
    append_rows(LP, LEDGER_COLS, new_led); append_rows(IP, INGEST_COLS, new_log)
    return dict(commit=commit, commit_utc=c_utc, received_utc=now, new_versions=len(new_led), files_seen=len(new_log), skipped=skipped)


def snap_times(signal_day):
    """訊號日 → (截止時點, 收件期限)。唯一的定法（N2）：訊號日台北 22:00、其後 30 分鐘。"""
    d = dt.date.fromisoformat(signal_day)
    if d.isoformat() != signal_day:
        raise RevError(f'訊號日格式不符：{signal_day}')
    return f'{signal_day}T14:00:00Z', f'{signal_day}T14:30:00Z'


def pick_cells(led, base_last, month, cutoff, deadline):
    """回傳 ({(month, market, code): 版本列}, 統計)。"""
    by = {}
    for i, r in enumerate(led):
        if base_last < r['month'] <= month:
            by.setdefault((r['month'], r['market'], r['code']), []).append((i, r))
    cells = {}; st = dict(n_part_not0=0, n_no_part=0, n_after_cutoff=0, n_hist_without_seen=0, corrections={})
    for k, vs in by.items():
        p = next((r['part'] for _, r in vs if r['kind'] == 'seen'), '')
        if p == '':
            st['n_no_part'] += 1; st['n_hist_without_seen'] += 1; continue
        if p != '0':
            st['n_part_not0'] += 1; continue
        ok = [(r['upstream_utc'], i, r) for i, r in vs if r['upstream_utc'] <= cutoff and r['received_utc'] <= deadline]
        if not any(r['kind'] == 'seen' for _, _, r in ok):
            if k[0] == month:
                st['n_after_cutoff'] += 1
            continue
        ok.sort(key=lambda x: (x[0], x[1]))
        pick = ok[-1][2]                                     # 讀法甲：截止前最新的版本
        if pick['kind'] == 'hist':
            st['corrections'][k[0]] = st['corrections'].get(k[0], 0) + 1
        cells[k] = pick
    return cells, st


def snapshot(ledger_dir, base, month, signal_day, out_dir, now=None):
    ledger_dir, out_dir = Path(ledger_dir), Path(out_dir)
    out = out_dir / f'rev_snap_{month}.csv'
    if out.exists():
        raise RevError(f'快照已存在，不得重做：{out}')
    cutoff, deadline = snap_times(signal_day)
    if not signal_day[:7] > month:
        raise RevError('訊號日必須在營收月之後')
    base_rows = [x for x in Path(base).read_text(encoding='utf-8').split('\n') if x]
    if base_rows[0] != SNAP_HEADER:
        raise RevError('基準營收檔欄名不符')
    base_last = max(x[:7] for x in base_rows[1:])
    if not base_last < month:
        raise RevError('快照月份必須晚於基準檔最後一個月')
    led = read_csv_rows(ledger_dir / 'REV_VERSIONS.csv'); log = read_csv_rows(ledger_dir / 'REV_INGEST_LOG.csv')
    cells, st = pick_cells(led, base_last, month, cutoff, deadline)
    n_cur = sum(1 for k in cells if k[0] == month)
    empty = n_cur == 0                                       # A6（D-218 ②(c)）：一家都沒到 → 出空快照（當月沒有列），引擎當月不換股；標記、不卡死
    prev = ym_add(month, -1)
    prev_log = [r for r in read_csv_rows(ledger_dir / 'REV_BATCH_LOG.csv') if r['month'] == prev]
    n_prev_at_own_cutoff = int(prev_log[-1]['n_current']) if prev_log else None
    if prev <= base_last:                                    # 上月在基準營收檔內：用基準檔該月的家數
        n_prev = sum(1 for x in base_rows[1:] if x[:7] == prev)
    else:                                                    # N6：本月截止時版本帳內上月已到的全部 part＝0 家數（含上月截止後才到的）
        n_prev = sum(1 for k in cells if k[0] == prev)
    ratio = n_cur / n_prev if n_prev else None
    status = 'complete' if ratio is not None and ratio >= COMPLETE_RATIO else ('short' if ratio is not None or empty else 'no_reference')
    key = lambda k: (k[0], 0 if k[1] == 'sii' else 1, k[2])
    lines = base_rows + [f'{k[0]}-01,{k[1]},{k[2]},,{cells[k]["revenue_k_twd"]}' for k in sorted(cells, key=key)]
    batches = {}
    for k, r in cells.items():
        if k[0] == month:
            b = batches.setdefault(r['source_path'], dict(upstream_utc=r['upstream_utc'], received_utc=r['received_utc'], n=0)); b['n'] += 1
    hist_seen = {}
    for r in log:
        if '/revenue_hist/' in r['source_path'] and r['received_utc'] <= deadline:
            m = r['source_path'].rsplit('/', 1)[1][:7]; h = hist_seen.setdefault(m, dict(last_checked_utc='', last_changed_upstream_utc=''))
            h['last_checked_utc'] = max(h['last_checked_utc'], r['received_utc'])
            if r['rows'] != '':
                h['last_changed_upstream_utc'] = max(h['last_changed_upstream_utc'], r['upstream_commit_utc'])
    now = iso(now) if now else dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    text = '\n'.join(lines) + '\n'
    meta = dict(format='GOV07C-REVSNAP-1', month=month, read='A', signal_day=signal_day, cutoff_utc=cutoff, receipt_deadline_utc=deadline, base_last=base_last,
                snapshot_sha256=hashlib.sha256(text.encode('utf-8')).hexdigest(),
                n_current_month=n_cur, empty_month=empty, n_prev_month_reference=n_prev, arrival_ratio=ratio, batch_status=status, complete_ratio_threshold=COMPLETE_RATIO,
                n_prev_month_reference_definition=('base_file_rows' if prev <= base_last else 'ledger_prev_month_part0_at_this_cutoff'),
                n_prev_month_at_its_own_cutoff=n_prev_at_own_cutoff,
                n_prev_month_after_its_own_cutoff=(None if n_prev_at_own_cutoff is None or prev <= base_last else n_prev - n_prev_at_own_cutoff),
                n_current_after_cutoff=st['n_after_cutoff'], n_excluded_part_not0=st['n_part_not0'], n_excluded_no_seen_row=st['n_hist_without_seen'],
                corrections_applied_by_month=dict(sorted(st['corrections'].items())), batches_used=dict(sorted(batches.items())),
                hist_tables_observed=dict(sorted(hist_seen.items())), n_cells=len(cells), written_utc=now,
                note='歷史月份的更正值只能取到上游仍在重抓的彙總表（見 hist_tables_observed）；超出範圍的月份無法證明是「當時已更正的值」。')
    out_dir.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding='utf-8')
    (out_dir / f'rev_snap_{month}.meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    last_b = max((b['upstream_utc'] for b in batches.values()), default='')
    append_rows(ledger_dir / 'REV_BATCH_LOG.csv', BATCH_COLS, [(month, cutoff, n_cur, n_prev, '' if ratio is None else f'{ratio:.6f}', status, st['n_after_cutoff'], last_b, now)])
    return meta


def signal_day(cal, month, ext=None):
    """只供排程用（不是規則正本）：營收月 month 的訊號日＝次月 10 日（或例外表延後日）起第一個交易日的下一個交易日。
    進入點另以凍結的引擎函式算出訊號日並與封存核對，不符時以引擎為準並報錯。cal＝遞增的交易日字串 list。"""
    d10 = ym_add(month, 1) + '-10'
    if ext and month in ext:
        d10 = max(d10, ext[month])
    k = next((i for i, d in enumerate(cal) if d >= d10), None)
    return cal[k + 1] if k is not None and k + 1 < len(cal) else None


def arrival(seen_dir, month, cutoff):
    """已封存的逐批檔（<seen_dir>/<月>/<時戳>[_first].csv[.gz]）在截止時點前後的到達統計。"""
    cutoff = iso(cutoff); out = []; tot = {}
    for f in sorted(Path(seen_dir, month).iterdir()):
        ts = iso(f.name.replace('_first', '')[:17])
        op = gzip.open if f.name.endswith('.gz') else open
        with op(f, 'rt', encoding='utf-8-sig', newline='') as fh:
            rows = list(csv.DictReader(fh))
        new = [r for r in rows if (r['market'], r['stock_id']) not in tot]
        for r in new:
            tot[(r['market'], r['stock_id'])] = (r['part'], ts)
        out.append(dict(batch=f.name, upstream_utc=ts, rows=len(rows), new=len(new), before_cutoff=ts <= cutoff))
    p0 = [v for v in tot.values() if v[0] == '0']
    return dict(month=month, cutoff_utc=cutoff, n_part0=len(p0), n_part0_before_cutoff=sum(1 for v in p0 if v[1] <= cutoff),
                n_part0_after_cutoff=sum(1 for v in p0 if v[1] > cutoff), n_part1=len(tot) - len(p0), batches=out)


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('ingest'); p.add_argument('--upstream', required=True); p.add_argument('--commit'); p.add_argument('--ledger-dir', required=True)
    p.add_argument('--base-last', required=True); p.add_argument('--now')
    p = sub.add_parser('snapshot')
    for k in ('--ledger-dir', '--base', '--month', '--signal-day', '--out-dir'):
        p.add_argument(k, required=True)
    p.add_argument('--now')
    p = sub.add_parser('arrival'); p.add_argument('--seen-dir', required=True); p.add_argument('--month', required=True); p.add_argument('--cutoff', required=True)
    a = ap.parse_args()
    try:
        if a.cmd == 'ingest':
            now = a.now or dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
            print(json.dumps(ingest(a.upstream, a.commit, a.ledger_dir, a.base_last, now), ensure_ascii=False))
        elif a.cmd == 'snapshot':
            m = snapshot(a.ledger_dir, a.base, a.month, a.signal_day, a.out_dir, a.now)
            print('snapshot', m['month'], m['batch_status'], m['n_current_month'], m['n_current_after_cutoff'])
            sys.exit(3 if m['batch_status'] == 'short' else 0)
        else:
            print(json.dumps(arrival(a.seen_dir, a.month, a.cutoff), ensure_ascii=False, indent=1))
    except RevError as e:
        print('error revenue', e); sys.exit(2)


if __name__ == '__main__':
    main()
