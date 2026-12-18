#!/usr/bin/env python3
"""C4-D 處置名單核對：開放資料 API 管道版（c4d_disp_verify.py 的配套；OPENAPI_TOOL_SPEC 第六節；PREREG v2.2 草稿 15.1(0)、7.1(i)；D-175 ③、D-176 ④）。

**草稿：MON-C4D-B4 稽核通過前不作為正式程序。** 既有 c4d_disp_verify.py 不改（它仍讀舊管道 disp_pipeline/、MODE forward）；本檔另寫，介面相同，另加 --coverage。

兩側來源寫死（不接受任何路徑參數）：
  官方側 A＝agents/c4d/verify_official/（MODE＝prefreeze；c4d_disp_fetch.py prefreeze 網頁端區間查詢）：
        每市場取 runs.jsonl 中「取得」、指定區間（range_kind＝explicit）、查詢區間涵蓋 --from～--to、且**請求時刻在 v2.2 的三窗內**的最後一份快照。
        v2.2 三窗（PREREG v2.2 7.1(i)；本檔 V22_WINDOWS）：W1 2027-01-25T02:00Z～01-29T16:00Z、W2 02-01T02:00Z～02-28T16:00Z、W3 03-01T02:00Z～03-31T16:00Z。
        **窗 1 起始為 01-25（不是 c4d_disp_fetch.PF_WINDOWS 的 01-04）**：核對期間為公告日 2027-01-04～01-22（D-175 ③），01-25 前的官方側查詢
        取不到期間後段的公告與最晚起日（01-22 公告→01-25 起），01-04～01-25 之間的官方側快照一律不計入、只列份數（c4d_disp_fetch.py 未改，見 OPENAPI_CHANGES_v1_to_v2.txt）。
        另：查詢迄日早於「--to 的次一交易日」時印警示（網頁端依處置期間篩選，週五公告、週一起日的事件可能不在結果中；只警示、不改判定）。
  管道側 B＝agents/c4d/disp_openapi_pipeline/（MODE＝forward_openapi）：合格快照的 first_seen 聯集——
        合格＝mode forward_openapi、status ok、c4d_disp_openapi.forward_schedule_check(slot, asof, 請求時刻) 通過（18:30／21:30／08:15、基準日＝執行當日、
        排定後 2 小時內同一台北日）、slot_key＝"<asof>|<slot>"；快照 sha 與 runs.jsonl、.sha256 相符；
        D-083 G-1：已 git commit 且首次 commit 早於收到後次一交易日台北 09:00；
        D-083 G-2（v2.2 口徑）：同站同時段實際發出請求 > 1 次 → 只作廢該時段全部快照並揭露。首見取 runs 紀錄的收到時間。
拒絕執行（結束碼 2）：兩側目錄相同或互相包含、MODE 不符、任一快照 sha 同時出現在兩側、快照 sha 不符、缺 runs.jsonl。
通過：上市、上櫃分開，筆數相同且（代號, 公告日, 起日, 迄日）逐筆一致；任一市場不符或兩邊皆 0 筆即不通過（同 c4d_disp_verify）。

只讀摘要（不做核對；可併用）：
  --summary   管道側每日各時段：首次請求結果、重複觸發被拒、當日硬擋／上限未請求（v2.2 無 retry）。
  --coverage  管道側 coverage.csv（每 (market, tpe_date) 取最後一列）於 --from～--to：gap_type 分布、pit_gap 日、最長 obs_gap_run、api_lag 合計、
              內容與前一交易日窗相同的日數（same_as_prev_window＝1；只揭露，不算缺口；上市 API 晚間更新時點資料不足）、
              vanished、unfetched 分類；並以 c4d_disp_openapi.compute_coverage 由 runs.jsonl 重算，列出與紀錄不一致的日子（停在 pending 的列另計）。
              obs_gap_run ≥ 3 → 印「通知資料組與 MON」；≥ 5 → 印「8.6(d) 候選缺口」（RUNBOOK v2 第五節 3）。

用法：python3 -I -B agents/c4d/tools/c4d_disp_verify_openapi.py --from 2027-01-04 --to 2027-01-22 [--markets twse,tpex] [--report 檔]
      python3 -I -B agents/c4d/tools/c4d_disp_verify_openapi.py --from <月初> --to <月底> --summary --coverage
結束碼：0 通過（或只讀摘要完成）；1 不通過；2 拒絕執行／輸入錯誤。
"""
from __future__ import annotations
import argparse, collections, csv, datetime as dt, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import c4d_disp_fetch as FX  # noqa: E402
import c4d_disp_openapi as OA  # noqa: E402
import c4d_disp_verify as V  # noqa: E402  （沿用：快照讀取與 sha 核對、git 首次 commit、commit 期限、比對、PIT 參考統計、git 資訊）

C4D = os.path.dirname(HERE)
OFFICIAL_DIR = os.path.join(C4D, 'verify_official')
PIPELINE_DIR = OA.PIPELINE_DIR
OFFICIAL_MODE, PIPE_MODE = 'prefreeze', OA.MODE
KEY = V.KEY
TPE = OA.TPE
Refuse = V.Refuse
_U = lambda *a: dt.datetime(*a, tzinfo=dt.timezone.utc)
V22_WINDOWS = [('W1', _U(2027, 1, 25, 2), _U(2027, 1, 29, 16)), ('W2', _U(2027, 2, 1, 2), _U(2027, 2, 28, 16)),
               ('W3', _U(2027, 3, 1, 2), _U(2027, 3, 31, 16))]
SLOT_MAX_REQ = 1                     # v2.2：每時段每站 1 次請求、不重試
GAP_NOTIFY, GAP_86D = 3, 5


def v22_window(t):
    for name, a, b in V22_WINDOWS:
        if a <= t < b:
            return name
    return None


def check_dirs(off, pipe):
    ro, rp = os.path.realpath(off), os.path.realpath(pipe)
    if ro == rp or ro.startswith(rp + os.sep) or rp.startswith(ro + os.sep):
        raise Refuse(f'官方側與管道側指到同一目錄或互相包含：{ro}｜{rp}')
    if V._mode(off) != OFFICIAL_MODE:
        raise Refuse(f'官方側 MODE 須為 {OFFICIAL_MODE}')
    check_pipe_mode(pipe)


def check_pipe_mode(pipe):
    if V._mode(pipe) != PIPE_MODE:
        raise Refuse(f'管道側 MODE 須為 {PIPE_MODE}')


def _req_time(r):
    return FX.parse_ts(r.get('start_utc') or r['received_utc'])


# ------------------------------------------------------------------ 官方側
def load_official(off, d0, d1, markets, hol=None):
    ok = [r for r in V._runs(off) if r.get('status') == 'ok']
    base = [r for r in ok if r.get('mode') == OFFICIAL_MODE and r.get('range_kind') == 'explicit'
            and r.get('query_start', '9') <= d0 and r.get('query_end', '0') >= d1]
    runs = [r for r in base if v22_window(_req_time(r))]
    early = [r for r in base if not v22_window(_req_time(r)) and FX.pf_window(_req_time(r)) == 'W1']
    A, shas = [], {r['snapshot_sha256'] for r in ok}
    used = {'_excluded': len(ok) - len(runs), '_early_w1': len(early), '_warn': []}
    nxt = None
    if hol is not None:
        nxt = FX.add_bd(dt.date.fromisoformat(d1), 1, hol).isoformat()
    for m in markets:
        rs = [r for r in runs if r['market'] == m]
        if not rs:
            continue
        r = rs[-1]
        sha, rows = V._read_snapshot(off, r['snapshot'], r['snapshot_sha256'])
        shas.add(sha)
        used[m] = dict(snapshot=r['snapshot'], query=f'{r["query_start"]}～{r["query_end"]}', received_utc=r['received_utc'],
                       window=v22_window(_req_time(r)))
        if nxt and r['query_end'] < nxt:
            used['_warn'].append(f'[{m}] 官方側查詢迄日 {r["query_end"]} 早於 --to 的次一交易日 {nxt}：網頁端依處置期間篩選，'
                                 f'{d1} 公告、{nxt} 起的事件可能不在結果中（只警示）')
        A += [dict(market=m, **{k: x[k] for k in KEY}) for x in rows if x['market'] == m]
    return A, used, shas


# ------------------------------------------------------------------ 管道側
def slot_exec_anomalies(runs):
    """G-2（v2.2）：同站同時段實際發出請求 > SLOT_MAX_REQ 次 → 該時段作廢。refused_duplicate、blocked（未發請求）不算。"""
    per = collections.Counter()
    for r in runs:
        if r.get('mode') == PIPE_MODE and r.get('requested') and r.get('slot_key'):
            per[(r['market'], r['slot_key'])] += 1
    return {k: f'實際發出請求 {n} 次（v2.2：每時段每站 1 次、不重試）' for k, n in per.items() if n > SLOT_MAX_REQ}


def schedule_ok(r):
    """回 None（合格）或原因。"""
    if r.get('mode') != PIPE_MODE:
        return f'mode {r.get("mode")!r} 不是 {PIPE_MODE}'
    bad = OA.forward_schedule_check(r.get('slot'), r.get('asof'), _req_time(r))
    if bad:
        return bad
    if r.get('slot_key') != f'{r.get("asof")}|{r.get("slot")}':
        return f'slot_key {r.get("slot_key")!r} 與基準日／時段不符'
    return None


def load_pipeline(pipe, commit_time=V.git_first_commit):
    runs = V._runs(pipe)
    bad_slots = slot_exec_anomalies(runs)
    best, shas = {}, set()
    st = dict(excl=0, late=0, uncommitted=0, counted=0, slot_void=0,
              void_list=sorted(f'{k[0]} {k[1]}：{v}' for k, v in bad_slots.items()))
    for r in runs:
        if r.get('status') != 'ok':
            continue
        shas.add(r['snapshot_sha256'])
        if schedule_ok(r):
            st['excl'] += 1
            continue
        if (r['market'], r['slot_key']) in bad_slots:
            st['slot_void'] += 1
            continue
        recv = FX.parse_ts(r['received_utc'])
        ct = commit_time(os.path.join(pipe, r['snapshot']))
        if ct is None:
            st['uncommitted'] += 1
            continue
        if ct >= V.commit_deadline(recv):
            st['late'] += 1
            continue
        sha, rows = V._read_snapshot(pipe, r['snapshot'], r['snapshot_sha256'])
        st['counted'] += 1
        for x in rows:
            if x.get('received_utc') != r['received_utc']:
                raise Refuse(f'快照列的 received_utc 與紀錄不符：{r["snapshot"]}')
            k = (x['market'],) + tuple(x[c] for c in KEY)
            if k not in best or r['received_utc'] < best[k][0]:
                best[k] = (r['received_utc'], r.get('slot', ''))
    B = [dict(market=k[0], **dict(zip(KEY, k[1:])), first_seen_utc=v[0], first_slot=v[1]) for k, v in best.items()]
    return B, shas, st


def run(d0, d1, markets, off=OFFICIAL_DIR, pipe=PIPELINE_DIR, commit_time=V.git_first_commit, holiday_dir=FX.HOLIDAY_DIR):
    check_dirs(off, pipe)
    y = int(d1[:4])
    hol, miss = FX.load_holidays([y, y + 1], holiday_dir)
    A, used, sa = load_official(off, d0, d1, markets, None if y in miss else hol)
    B, sb, st = load_pipeline(pipe, commit_time)
    if sa & sb:
        raise Refuse(f'同一快照（sha）同時出現在兩側：{sorted(sa & sb)[:3]}')
    res = V.compare(A, B, d0, d1, markets)
    L = [f'處置名單核對（開放資料 API 管道；PREREG v2.2 15.1(0)）：公告日 {d0}～{d1}',
         f'官方側 A＝{off}（prefreeze，v2.2 窗內指定區間查詢；不合格取得快照 {used["_excluded"]} 份未用，'
         f'其中落在舊窗 1〔01-04〕但早於 v2.2 窗 1 起始〔2027-01-25T02:00Z〕者 {used["_early_w1"]} 份）',
         *(['  ' + w for w in used['_warn']]),
         *([f'  （缺 {y} 年休市表：查詢迄日警示未檢查，資料不足）'] if y in miss else []),
         f'管道側 B＝{pipe}（{PIPE_MODE}，合格排定快照首見聯集；計入 {st["counted"]} 份；未計入：不合排定條件 {st["excl"]}、'
         f'未 commit {st["uncommitted"]}、commit 不早於收到後次一交易日台北 09:00 {st["late"]}、所屬時段作廢 {st["slot_void"]}）',
         *([f'  作廢時段（D-083 G-2）{len(st["void_list"])}：' + '；'.join(st['void_list'])] if st['void_list'] else []),
         '  注意：commit 時間取 git committer date（%cI），可由提交者設定，屬弱證據；遠端 push 紀錄如可取得應另列佐證。',
         '  git：' + '；'.join(V.git_info(pipe)),
         '鍵＝(代號, 公告日, 起日, 迄日)；市場分開；通過＝筆數相同且逐筆一致']
    for m, r in res.items():
        u = used.get(m)
        L.append(f'[{m}] 官方快照：' + (f'{u["snapshot"]}（{u["window"]}；查詢 {u["query"]}，收到 {u["received_utc"]}）' if u
                                    else '無（官方側沒有 v2.2 窗內涵蓋此區間的取得紀錄）'))
        n, ot = V.pit_stats(B, d0, d1, m)
        L.append(f'[{m}] A {r["n_a"]} 筆／B {r["n_b"]} 筆 → {r["status"]}；首見早於起日台北 09:00 {ot}／{n}（參考）')
        for lab, xs in (('只在 A', r['only_a']), ('只在 B', r['only_b']), ('A 同鍵重複', r['dup_a'])):
            if xs:
                L.append(f'  {lab} {len(xs)}：' + '；'.join(','.join(x) for x in xs[:50]) + (' …' if len(xs) > 50 else ''))
    ok = all(r['status'] == '通過' for r in res.values())
    L.append('總結：' + ('通過' if ok else '不通過'))
    return ok, '\n'.join(L)


# ------------------------------------------------------------------ 只讀摘要
def slot_summary(pipe, d0, d1):
    check_pipe_mode(pipe)
    per = collections.defaultdict(lambda: dict(first='', n_req=0, results=collections.Counter(), refused=0, gated=0))
    for r in V._runs(pipe):
        if r.get('mode') != PIPE_MODE:
            continue
        key = r.get('slot_key')
        if not key or not (d0 <= key[:10] <= d1):
            continue
        x = per[(key, r['market'])]
        if r.get('status') == 'refused_duplicate':
            x['refused'] += 1
        elif r.get('requested'):
            x['n_req'] += 1
            x['results'][f'{r.get("status")}（HTTP {r.get("http") or "-"}）'] += 1
            if not x['first']:
                x['first'] = f'{r.get("status")}（HTTP {r.get("http") or "-"}）'
        else:
            x['gated'] += 1
            x['results']['未請求:' + str(r.get('reason', ''))[:16]] += 1
    L = ['| 台北日｜時段 | 市場 | 首次 | 請求數 | 各結果 | 重複觸發被拒 | 當日硬擋／上限未請求 |']
    for (key, m), x in sorted(per.items()):
        L.append(f'| {key} | {m} | {x["first"] or "—"} | {x["n_req"]} | '
                 + '、'.join(f'{k}×{v}' for k, v in sorted(x['results'].items())) + f' | {x["refused"]} | {x["gated"]} |')
    return '\n'.join(L)


def _jsonl(p):
    if not os.path.exists(p):
        return []
    with open(p, encoding='utf-8') as fh:
        return [json.loads(x) for x in fh if x.strip()]


def coverage_summary(pipe, d0, d1, markets=OA.MARKET_ORDER, holiday_dir=FX.HOLIDAY_DIR, now=None):
    """只讀：coverage.csv 最後列彙總＋由 runs.jsonl 重算比對。回 (文字, 通知旗標)。"""
    check_pipe_mode(pipe)
    now = now or dt.datetime.now(dt.timezone.utc)
    p = os.path.join(pipe, 'coverage.csv')
    last = {}
    if os.path.exists(p):
        with open(p, encoding='utf-8') as fh:
            for r in csv.DictReader(fh):
                last[(r['market'], r['tpe_date'])] = r
    runs, lags = _jsonl(os.path.join(pipe, 'runs.jsonl')), _jsonl(os.path.join(pipe, 'api_lag.jsonl'))
    van, unf = _jsonl(os.path.join(pipe, 'vanished.jsonl')), _jsonl(os.path.join(pipe, 'unfetched.jsonl'))
    y0, y1 = int(d0[:4]), int(d1[:4])
    hol, miss = FX.load_holidays(range(y0 - 1, y1 + 2), holiday_dir)
    L = [f'coverage 摘要（{PIPE_MODE}；台北日 {d0}～{d1}；來源 {p}' + ('' if last else '：檔案不存在或無資料列') + '）']
    notify = False
    for m in markets:
        rows = sorted((r for (mm, d), r in last.items() if mm == m and d0 <= d <= d1), key=lambda r: r['tpe_date'])
        gt = collections.Counter(r['gap_type'] for r in rows)
        gaps = [r['tpe_date'] for r in rows if r['gap_type'] == 'pit_gap']
        runs_ = [int(r['obs_gap_run']) for r in rows if str(r.get('obs_gap_run', '')).strip().isdigit()]
        mx = max(runs_, default=0)
        lag = sum(int(r['api_lag'] or 0) for r in rows)
        same = [r['tpe_date'] for r in rows if str(r.get('same_as_prev_window', '')) == '1']
        nv = sum(1 for x in van if x.get('market') == m and d0 <= str(x.get('snapshot_tpe_date', '')) <= d1)
        uf = collections.Counter(x.get('status') for x in unf if x.get('market') == m and d0 <= str(x.get('slot_key', ''))[:10] <= d1)
        L.append(f'[{m}] 交易日列 {len(rows)}；gap_type ' + ('、'.join(f'{k}×{v}' for k, v in sorted(gt.items())) or '—')
                 + f'；pit_gap {len(gaps)} 日' + (f'（{"、".join(gaps[:20])}{" …" if len(gaps) > 20 else ""}）' if gaps else '')
                 + f'；最長 obs_gap_run {mx}；api_lag {lag}；內容同前一窗 {len(same)} 日（不是缺口）；vanished {nv}；unfetched '
                 + ('、'.join(f'{k}×{v}' for k, v in sorted(uf.items())) or '0'))
        if mx >= GAP_NOTIFY:
            notify = True
            L.append(f'  obs_gap_run ≥ {GAP_NOTIFY} → 通知資料組與 MON' + (f'；≥ {GAP_86D} → 8.6(d) 候選缺口' if mx >= GAP_86D else ''))
        rec = {r['tpe_date']: r for r in OA.compute_coverage(runs, lags, m, hol, miss, now) if d0 <= r['tpe_date'] <= d1}
        diff, stuck = [], []
        for r in rows:
            c = rec.get(r['tpe_date'])
            if c is None:
                diff.append(f'{r["tpe_date"]}（重算無此列）'); continue
            got = {k: str(v) for k, v in c.items()}
            want = {k: r[k] for k in got}
            if got != want:
                if r['gap_type'] == 'pending' and got['gap_type'] != 'pending':
                    stuck.append(f'{r["tpe_date"]}→{got["gap_type"]}')
                else:
                    diff.append(r['tpe_date'] + '：' + ','.join(k for k in got if got[k] != want[k]))
        missing = sorted(d for d in rec if (m, d) not in last)
        L.append(f'  重算比對：不一致 {len(diff)}' + (f'（{"；".join(diff[:10])}）' if diff else '')
                 + f'；紀錄停在 pending、重算已結束 {len(stuck)}' + (f'（{"；".join(stuck[:10])}）' if stuck else '')
                 + f'；重算有、紀錄無 {len(missing)}' + (f'（{"、".join(missing[:10])}）' if missing else ''))
    miss = [y for y in miss if y0 <= y <= y1 or (y == y1 + 1 and d1[5:] >= '12-20')]
    if miss:
        L.append(f'  缺休市表年份 {miss}：相關日子 gap_type＝calendar_missing，重算亦同（資料不足，不推定）')
    return '\n'.join(L), notify


def main(argv=None, _official=OFFICIAL_DIR, _pipeline=PIPELINE_DIR, _commit_time=V.git_first_commit, _holiday_dir=FX.HOLIDAY_DIR, _now=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--from', dest='d0', required=True); ap.add_argument('--to', dest='d1', required=True)
    ap.add_argument('--markets', default='twse,tpex'); ap.add_argument('--report')
    ap.add_argument('--summary', action='store_true', help='只讀：管道側每日各時段執行彙總（不做核對）')
    ap.add_argument('--coverage', action='store_true', help='只讀：coverage.csv 缺口摘要與重算比對（不做核對）')
    a = ap.parse_args(argv)
    try:
        for d in (a.d0, a.d1):
            dt.date.fromisoformat(d)
    except ValueError as e:
        print('拒絕執行：日期格式', e); return 2
    if a.d0 > a.d1:
        print('拒絕執行：--from 晚於 --to'); return 2
    markets = [m.strip() for m in a.markets.split(',') if m.strip()]
    if any(m not in OA.ENDPOINTS for m in markets):
        print('拒絕執行：未知市場', markets); return 2
    if a.summary or a.coverage:
        if a.report:
            print('拒絕執行：--report 只用於核對'); return 2
        try:
            if a.summary:
                print(slot_summary(_pipeline, a.d0, a.d1))
            if a.coverage:
                print(coverage_summary(_pipeline, a.d0, a.d1, markets, _holiday_dir, _now)[0])
            return 0
        except (Refuse, OSError, KeyError, ValueError) as e:
            print('拒絕執行：', e); return 2
    if a.report and os.path.exists(a.report):
        print('拒絕執行：--report 檔已存在（不覆寫）'); return 2
    try:
        ok, txt = run(a.d0, a.d1, markets, _official, _pipeline, _commit_time, _holiday_dir)
    except (Refuse, OSError, KeyError, ValueError, UnicodeDecodeError) as e:
        print('拒絕執行：', e); return 2
    print(txt)
    if a.report:
        with open(a.report, 'x', encoding='utf-8') as fh:
            fh.write(txt + '\n')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
