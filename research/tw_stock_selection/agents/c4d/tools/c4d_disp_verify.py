#!/usr/bin/env python3
"""C4-D 處置名單核對（D-077 ④；D-079 B-3；D-081 T-2；PREREG v1.4 15.1(0)）。

兩側來源寫死（不接受任何路徑參數）：
  官方側 A＝agents/c4d/verify_official/（MODE＝prefreeze；MON 於 2027-01-01 後以 c4d_disp_fetch --start/--end 整月查詢一次）：
        每個市場取 runs.jsonl 中「取得」、指定區間（--start/--end）、請求時刻在 7.1(i) 三窗內（2027-01-01 後），
        且查詢區間涵蓋 --from～--to 的最後一份快照，保留同鍵重複列（多重集合）；不合格快照只列筆數。
  管道側 B＝agents/c4d/disp_pipeline/（MODE＝forward；每日快照）：全部「取得」快照的 first_seen 聯集——
        只計符合前推排定條件的快照（D-081 T-2：slot ∈ 18:30／23:30／08:15／retry、基準日區間、基準日＝請求當日台北日期、
        請求時刻在排定時刻後 2 小時內；與 c4d_disp_fetch.forward_schedule_check 同一函式），每鍵一次、first_seen 取該等快照中最早；
        不合格快照只列筆數、不計入。快照 sha 須與 runs.jsonl／.sha256 相符。另報首見早於起日台北 09:00 的比例（參考）。
拒絕執行（結束碼 2）：兩側目錄相同或互相包含、MODE 不符、任一快照 sha 同時出現在兩側、快照 sha 不符、缺 runs.jsonl。
通過（D-077 ④）：上市、上櫃分開，筆數相同且（代號, 公告日, 起日, 迄日）逐筆一致；任一市場不符或兩邊皆 0 筆即不通過。

用法：python3 -I -B c4d_disp_verify.py --from 2026-12-01 --to 2026-12-31 [--markets twse,tpex] [--report 檔]
結束碼：0 通過；1 不通過；2 拒絕執行／輸入錯誤。
"""
from __future__ import annotations
import argparse, collections, csv, datetime as dt, hashlib, json, os, sys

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


def load_pipeline(pipe):
    best, shas, excl = {}, set(), 0
    for r in _runs(pipe):
        if r.get('status') != 'ok':
            continue
        shas.add(r['snapshot_sha256'])
        if r.get('mode') != 'forward' or FX.forward_schedule_check(r.get('slot'), r.get('asof'), r.get('range_kind'), _req_time(r)):
            excl += 1
            continue
        sha, rows = _read_snapshot(pipe, r['snapshot'], r['snapshot_sha256'])
        for x in rows:
            k = (x['market'],) + tuple(x[c] for c in KEY)
            cand = (x['first_seen_utc'], r.get('slot', ''))
            if k not in best or cand[0] < best[k][0]:
                best[k] = cand
    B = [dict(market=k[0], **dict(zip(KEY, k[1:])), first_seen_utc=v[0], first_slot=v[1]) for k, v in best.items()]
    return B, shas, excl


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


def run(d0, d1, markets, off=OFFICIAL_DIR, pipe=PIPELINE_DIR):
    check_dirs(off, pipe)
    A, used, sa = load_official(off, d0, d1, markets)
    B, sb, excl = load_pipeline(pipe)
    if sa & sb:
        raise Refuse(f'同一快照（sha）同時出現在兩側：{sorted(sa & sb)[:3]}')
    res = compare(A, B, d0, d1, markets)
    L = [f'處置名單核對（D-077 ④、D-079 B-3）：公告日 {d0}～{d1}',
         f'官方側 A＝{off}（prefreeze，窗內指定區間查詢；不合格取得快照 {used["_excluded"]} 份未用）',
         f'管道側 B＝{pipe}（forward，合格排定快照 first_seen 聯集；不合格取得快照 {excl} 份未計入）',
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


def main(argv=None, _official=OFFICIAL_DIR, _pipeline=PIPELINE_DIR):
    ap = argparse.ArgumentParser()
    ap.add_argument('--from', dest='d0', required=True); ap.add_argument('--to', dest='d1', required=True)
    ap.add_argument('--markets', default='twse,tpex'); ap.add_argument('--report')
    a = ap.parse_args(argv)
    try:
        ok, txt = run(a.d0, a.d1, [m.strip() for m in a.markets.split(',') if m.strip()], _official, _pipeline)
    except (Refuse, OSError, KeyError, ValueError, UnicodeDecodeError) as e:
        print('拒絕執行：', e); return 2
    print(txt)
    if a.report:
        with open(a.report, 'w', encoding='utf-8') as fh:
            fh.write(txt + '\n')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
