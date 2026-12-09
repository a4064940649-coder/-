#!/usr/bin/env python3
"""C4-D 處置名單核對（D-077 ④；D-079 B-3；D-081 T-2；PREREG v1.4 15.1(0)）。

兩側來源寫死（不接受任何路徑參數）：
  官方側 A＝agents/c4d/verify_official/（MODE＝prefreeze；MON 於 2027-01-01 後以 c4d_disp_fetch --start/--end 整月查詢一次）：
        每個市場取 runs.jsonl 中「取得」、指定區間（--start/--end）、請求時刻在 7.1(i) 三窗內（2027-01-01 後），
        且查詢區間涵蓋 --from～--to 的最後一份快照，保留同鍵重複列（多重集合）；不合格快照只列筆數。
  管道側 B＝agents/c4d/disp_pipeline/（MODE＝forward；每日快照）：全部「取得」快照的 first_seen 聯集——
        只計符合前推排定條件的快照（D-081 T-2：slot ∈ 18:30／23:30／08:15／retry、基準日區間、基準日＝請求當日台北日期、
        請求時刻在排定時刻後 2 小時內；與 c4d_disp_fetch.forward_schedule_check 同一函式），每鍵一次、first_seen 取該等快照中最早；
        不合格快照只列份數、不計入。首見取合格快照紀錄的收到時間（不採信快照內 first_seen 欄）。快照 sha 須與 runs.jsonl／.sha256 相符。
        D-083 G-1：快照須已 git commit，且第一次 commit 早於收到後次一交易日台北 09:00（扣休市日）；未 commit 或逾時不計入、只列份數。
        D-083 G-2：同站同時段「實際發出請求」的排定執行 >1 次或請求 >4 次 → 只作廢該時段全部快照並揭露，其他時段照常。
        另報首見早於起日台北 09:00 的比例（參考）。需在 repo 工作樹內執行（呼叫 git）；報告記 git 版本與 HEAD。
        --summary：只讀彙總每日各時段（首次結果、重試數、各結果、重複觸發被拒、retry 略過），供 MON 每月核對。
拒絕執行（結束碼 2）：兩側目錄相同或互相包含、MODE 不符、任一快照 sha 同時出現在兩側、快照 sha 不符、缺 runs.jsonl。
通過（D-077 ④）：上市、上櫃分開，筆數相同且（代號, 公告日, 起日, 迄日）逐筆一致；任一市場不符或兩邊皆 0 筆即不通過。

用法：python3 -I -B c4d_disp_verify.py --from 2026-12-01 --to 2026-12-31 [--markets twse,tpex] [--report 檔]
結束碼：0 通過；1 不通過；2 拒絕執行／輸入錯誤。
"""
from __future__ import annotations
import argparse, collections, csv, datetime as dt, hashlib, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import c4d_disp_fetch as FX  # noqa: E402
C4D = os.path.dirname(HERE)
OFFICIAL_DIR = os.path.join(C4D, 'verify_official')
PIPELINE_DIR = os.path.join(C4D, 'disp_pipeline')
KEY = ('code', 'announce_date', 'start_date', 'end_date')
TPE = dt.timezone(dt.timedelta(hours=8))


class Refuse(Exception):
    pass


def _mode(d):
    p = os.path.join(d, 'MODE')
    if not os.path.exists(p):
        raise Refuse(f'{d} 沒有 MODE 檔')
    with open(p, encoding='utf-8') as fh:
        return fh.read().strip()


def _runs(d):
    p = os.path.join(d, 'runs.jsonl')
    if not os.path.exists(p):
        raise Refuse(f'{d} 沒有 runs.jsonl')
    with open(p, encoding='utf-8') as fh:
        return [json.loads(x) for x in fh if x.strip()]


def _read_snapshot(d, rel, want_sha):
    p = os.path.join(d, rel)
    with open(p, 'rb') as fh:
        data = fh.read()
    sha = hashlib.sha256(data).hexdigest()
    with open(p + '.sha256', encoding='utf-8') as fh:
        side = fh.read().split()[0]
    if sha != want_sha or sha != side:
        raise Refuse(f'快照 sha 不符：{p}')
    rows = list(csv.DictReader(data.decode('utf-8').splitlines()))
    return sha, rows


def check_dirs(off, pipe):
    ro, rp = os.path.realpath(off), os.path.realpath(pipe)
    if ro == rp or ro.startswith(rp + os.sep) or rp.startswith(ro + os.sep):
        raise Refuse(f'官方側與管道側指到同一目錄或互相包含：{ro}｜{rp}')
    if _mode(off) != 'prefreeze':
        raise Refuse('官方側 MODE 須為 prefreeze')
    if _mode(pipe) != 'forward':
        raise Refuse('管道側 MODE 須為 forward')


def _req_time(r):
    return FX.parse_ts(r.get('start_utc') or r['received_utc'])


def load_official(off, d0, d1, markets):
    ok = [r for r in _runs(off) if r.get('status') == 'ok']
    runs = [r for r in ok if r.get('mode') == 'prefreeze' and r.get('range_kind') == 'explicit' and FX.pf_window(_req_time(r))
            and r.get('query_start', '9') <= d0 and r.get('query_end', '0') >= d1]
    A, used, shas = [], {'_excluded': len(ok) - len(runs)}, set()
    for r in ok:
        shas.add(r['snapshot_sha256'])
    for m in markets:
        rs = [r for r in runs if r['market'] == m]
        if not rs:
            continue
        r = rs[-1]
        sha, rows = _read_snapshot(off, r['snapshot'], r['snapshot_sha256'])
        shas.add(sha); used[m] = dict(snapshot=r['snapshot'], query=f'{r["query_start"]}～{r["query_end"]}', received_utc=r['received_utc'])
        A += [dict(market=m, **{k: x[k] for k in KEY}) for x in rows if x['market'] == m]
    return A, used, shas


def git_first_commit(path):
    """快照檔第一次進 git 的 commit 時間（UTC）；未追蹤或不在 git 內回 None。"""
    try:
        cp = subprocess.run(['git', '-C', os.path.dirname(path), 'log', '--diff-filter=A', '--format=%cI', '--', os.path.basename(path)],
                            capture_output=True, text=True, timeout=60)
    except Exception:
        return None
    lines = [x for x in cp.stdout.splitlines() if x.strip()] if cp.returncode == 0 else []
    return dt.datetime.fromisoformat(lines[-1]).astimezone(dt.timezone.utc) if lines else None


_HOL = {}


def commit_deadline(recv):
    """收到後次一交易日台北 09:00（扣證交所休市日；D-083 F-1／G-1，比照 7.4(a)）。"""
    d = recv.astimezone(TPE).date()
    if d.year not in _HOL:
        hol, missing = FX.load_holidays([d.year, d.year + 1])
        if d.year in missing:
            raise Refuse(f'缺 {d.year} 年證交所休市日檔，無法判定 commit 期限')
        _HOL[d.year] = hol
    return dt.datetime.combine(FX.add_bd(d, 1, _HOL[d.year]), dt.time(9, 0), TPE)


def slot_exec_anomalies(runs):
    """D-083 G-2：同站同時段「實際發出請求」的排定執行 >1 次，或該時段實際請求 >4 次 → 該時段作廢。
    被工具擋下、未發請求的紀錄（refused_duplicate、skip、gate 拒絕）不算。回 {(market, slot_key): 原因}。"""
    per = collections.defaultdict(list)
    for r in runs:
        if r.get('mode') != 'forward' or not r.get('requested'):
            continue
        key = r.get('slot_key') or FX.slot_of(r.get('slot'), _req_time(r))
        if not key:          # 非排定時段的請求不屬任何時段（其快照本就不計入）
            continue
        per[(r['market'], key)].append(r.get('slot'))
    bad = {}
    for k, sl in per.items():
        n_sched = sum(1 for x in sl if x != 'retry')
        if n_sched > 1 or len(sl) > FX.FW_SLOT_MAX_REQ:
            bad[k] = f'實際發出請求的排定執行 {n_sched} 次、該時段請求 {len(sl)} 次（D-082 ②：排定執行 1 次、請求 ≤ {FX.FW_SLOT_MAX_REQ}）'
    return bad


def load_pipeline(pipe, commit_time=git_first_commit):
    """只計合格排定快照；首見＝含該鍵的合格快照中最早的收到時間（取 runs 紀錄，不採信快照內 first_seen 欄）。
    D-083 G-1：快照須已 commit，且第一次 commit 時間早於收到後次一交易日台北 09:00；未 commit 或逾時一律不計入、只列份數。
    D-083 G-2：同一時段多次執行 → 只排除該時段全部快照並揭露，其他時段照常。"""
    runs = _runs(pipe)
    bad_slots = slot_exec_anomalies(runs)
    best, shas = {}, set()
    st = dict(excl=0, late=0, uncommitted=0, counted=0, slot_void=0, void_list=sorted(f'{k[0]} {k[1]}：{v}' for k, v in bad_slots.items()))
    for r in runs:
        if r.get('status') != 'ok':
            continue
        shas.add(r['snapshot_sha256'])
        if r.get('mode') != 'forward' or FX.forward_schedule_check(r.get('slot'), r.get('asof'), r.get('range_kind'), _req_time(r)):
            st['excl'] += 1
            continue
        key = r.get('slot_key') or FX.slot_of(r.get('slot'), _req_time(r))
        if (r['market'], key) in bad_slots:
            st['slot_void'] += 1
            continue
        recv = FX.parse_ts(r['received_utc'])
        ct = commit_time(os.path.join(pipe, r['snapshot']))
        if ct is None:
            st['uncommitted'] += 1
            continue
        if ct >= commit_deadline(recv):
            st['late'] += 1
            continue
        sha, rows = _read_snapshot(pipe, r['snapshot'], r['snapshot_sha256'])
        st['counted'] += 1
        for x in rows:
            if x.get('received_utc') != r['received_utc']:
                raise Refuse(f'快照列的 received_utc 與紀錄不符：{r["snapshot"]}')
            k = (x['market'],) + tuple(x[c] for c in KEY)
            cand = (r['received_utc'], r.get('slot', ''))
            if k not in best or cand[0] < best[k][0]:
                best[k] = cand
    B = [dict(market=k[0], **dict(zip(KEY, k[1:])), first_seen_utc=v[0], first_slot=v[1]) for k, v in best.items()]
    return B, shas, st


def git_info(path):
    """報告用：git 版本與 HEAD（MON G-S1）。"""
    out = []
    for args in (['--version'], ['-C', path, 'rev-parse', 'HEAD']):
        try:
            cp = subprocess.run(['git'] + args, capture_output=True, text=True, timeout=30)
            out.append(cp.stdout.strip() if cp.returncode == 0 else f'（失敗：{cp.stderr.strip()[:80]}）')
        except Exception as e:
            out.append(f'（失敗：{e}）')
    return out


def slot_summary(pipe, d0, d1):
    """MON G-S2：每日各時段彙總（只讀）。依 runs.jsonl：首次結果、重試次數、各結果、拒絕／略過次數。"""
    per = collections.defaultdict(lambda: dict(first='', retries=0, results=collections.Counter(), refused=0, skipped=0))
    for r in _runs(pipe):
        if r.get('mode') != 'forward':
            continue
        t = _req_time(r) if r.get('start_utc') or r.get('received_utc') else FX.parse_ts(r['ts'])
        key = r.get('slot_key') or FX.slot_of(r.get('slot'), t)
        if not key or not (d0 <= key[:10] <= d1):
            continue
        x = per[(key, r['market'])]
        if r.get('status') == 'refused_duplicate':
            x['refused'] += 1
        elif r.get('status') == 'skip':
            x['skipped'] += 1
        elif r.get('requested'):
            x['results'][r.get('http') or r.get('status')] += 1
            if r.get('slot') == 'retry':
                x['retries'] += 1
            elif not x['first']:
                x['first'] = f'{r.get("status")}（HTTP {r.get("http")}）'
        else:
            x['results']['gate:' + str(r.get('reason', ''))[:24]] += 1
    L = ['| 台北日｜時段 | 市場 | 首次 | 重試數 | 各結果 | 重複觸發被拒 | retry 略過 |']
    for (key, m), x in sorted(per.items()):
        L.append(f'| {key} | {m} | {x["first"] or "—"} | {x["retries"]} | '
                 + '、'.join(f'{k}×{v}' for k, v in sorted(x['results'].items())) + f' | {x["refused"]} | {x["skipped"]} |')
    return '\n'.join(L)


def compare(A, B, d0, d1, markets):
    res = {}
    for m in markets:
        ka = collections.Counter(tuple(r[k] for k in KEY) for r in A if r['market'] == m and d0 <= r['announce_date'] <= d1)
        kb = collections.Counter(tuple(r[k] for k in KEY) for r in B if r['market'] == m and d0 <= r['announce_date'] <= d1)
        na, nb = sum(ka.values()), sum(kb.values())
        only_a = sorted((ka - kb).elements()); only_b = sorted((kb - ka).elements())
        status = '無資料' if na == nb == 0 else ('通過' if (na == nb and not only_a and not only_b) else '不通過')
        res[m] = dict(n_a=na, n_b=nb, only_a=only_a, only_b=only_b, dup_a=sorted(k for k, v in ka.items() if v > 1), status=status)
    return res


def pit_stats(B, d0, d1, m):
    xs = [r for r in B if r['market'] == m and d0 <= r['announce_date'] <= d1]
    ontime = 0
    for r in xs:
        dl = dt.datetime.combine(dt.date.fromisoformat(r['start_date']), dt.time(9, 0), TPE)
        if dt.datetime.fromisoformat(r['first_seen_utc'].replace('Z', '+00:00')) < dl:
            ontime += 1
    return len(xs), ontime


def run(d0, d1, markets, off=OFFICIAL_DIR, pipe=PIPELINE_DIR, commit_time=git_first_commit):
    check_dirs(off, pipe)
    A, used, sa = load_official(off, d0, d1, markets)
    B, sb, st = load_pipeline(pipe, commit_time)
    if sa & sb:
        raise Refuse(f'同一快照（sha）同時出現在兩側：{sorted(sa & sb)[:3]}')
    res = compare(A, B, d0, d1, markets)
    L = [f'處置名單核對（D-077 ④、D-079 B-3）：公告日 {d0}～{d1}',
         f'官方側 A＝{off}（prefreeze，窗內指定區間查詢；不合格取得快照 {used["_excluded"]} 份未用）',
         f'管道側 B＝{pipe}（forward，合格排定快照首見聯集；計入 {st["counted"]} 份；未計入：不合排定條件 {st["excl"]}、'
         f'未 commit {st["uncommitted"]}、commit 不早於收到後次一交易日台北 09:00 {st["late"]}、所屬時段作廢 {st["slot_void"]}）',
         *([f'  作廢時段（D-083 G-2）{len(st["void_list"])}：' + '；'.join(st['void_list'])] if st['void_list'] else []),
         '  注意：commit 時間取 git committer date（%cI），可由提交者設定，屬弱證據；遠端 push 紀錄如可取得應另列佐證。',
         '  git：' + '；'.join(git_info(pipe)),
         '鍵＝(代號, 公告日, 起日, 迄日)；市場分開；通過＝筆數相同且逐筆一致']
    for m, r in res.items():
        u = used.get(m)
        L.append(f'[{m}] 官方快照：' + (f'{u["snapshot"]}（查詢 {u["query"]}，收到 {u["received_utc"]}）' if u else '無（官方側沒有涵蓋此區間的取得紀錄）'))
        n, ot = pit_stats(B, d0, d1, m)
        L.append(f'[{m}] A {r["n_a"]} 筆／B {r["n_b"]} 筆 → {r["status"]}；首見早於起日台北 09:00 {ot}／{n}（參考）')
        for lab, xs in (('只在 A', r['only_a']), ('只在 B', r['only_b']), ('A 同鍵重複', r['dup_a'])):
            if xs:
                L.append(f'  {lab} {len(xs)}：' + '；'.join(','.join(x) for x in xs[:50]) + (' …' if len(xs) > 50 else ''))
    ok = all(r['status'] == '通過' for r in res.values())
    L.append('總結：' + ('通過' if ok else '不通過'))
    return ok, '\n'.join(L)


def main(argv=None, _official=OFFICIAL_DIR, _pipeline=PIPELINE_DIR, _commit_time=git_first_commit):
    ap = argparse.ArgumentParser()
    ap.add_argument('--from', dest='d0', required=True); ap.add_argument('--to', dest='d1', required=True)
    ap.add_argument('--markets', default='twse,tpex'); ap.add_argument('--report')
    ap.add_argument('--summary', action='store_true', help='只讀：管道側每日各時段執行彙總（不做核對）')
    a = ap.parse_args(argv)
    if a.summary:
        try:
            print(slot_summary(_pipeline, a.d0, a.d1)); return 0
        except (Refuse, OSError, KeyError, ValueError) as e:
            print('拒絕執行：', e); return 2
    try:
        ok, txt = run(a.d0, a.d1, [m.strip() for m in a.markets.split(',') if m.strip()], _official, _pipeline, _commit_time)
    except (Refuse, OSError, KeyError, ValueError, UnicodeDecodeError) as e:
        print('拒絕執行：', e); return 2
    print(txt)
    if a.report:
        with open(a.report, 'w', encoding='utf-8') as fh:
            fh.write(txt + '\n')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
