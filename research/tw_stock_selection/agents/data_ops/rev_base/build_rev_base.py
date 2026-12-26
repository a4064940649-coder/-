#!/usr/bin/env python3
"""確認題「營收基準檔」REV_BASE.csv（規格 SPEC.md；D-434 ①②③、D-437 ②、D-438 ②）。不連網、不讀 forward、不算分數或報酬；原檔不改。
  前段＝現用營收檔原位元組（到 2026-09；雜湊寫死）；後面接 2026-10～12，每格取首見值，只收 part＝0。
  上游版本＝提交時間不晚於 2027-01-19 台北 22:00 的最後一個提交。版本帳放在 <輸出>/ledger_build/，只供建檔，不得給正式前推用。
用法：正式　python3 -I -B build_rev_base.py --upstream <上游倉庫> --out <新資料夾>
      試建　加 --trial --last 2026-11 --cutoff 2026-12-26T22:00+08:00（輸出標明 trial＝true，不得當正式檔）
結束碼 0＝完成；1＝未預期的錯誤（一樣算停）；2＝參數、時點或規則不符；3＝家數不到前一月的 0.97；4＝上游資料不符。非 0 時不留下輸出資料夾。"""
import argparse, collections, datetime as dt, hashlib, importlib.util, json, math, os, shutil, sys
from pathlib import Path
RS = Path(__file__).resolve().parents[3]
FR = RS / 'agents/gov07_confirm/fwd_revenue.py'; FR_SHA = 'dca01ea649fd63596396206453361dc5ac16044ef7bc34bc69f35fd238ea1f0b'          # D-438 ①
BASE = Path('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv'); BASE_SHA = '02657e7c415783020f16255d42f66b0d40d69823fa294113557be6f4584a3898'
BASE_LAST, LAST, CUTOFF, RATIO = '2026-09', '2026-12', '2027-01-19T22:00:00+08:00', 0.97
SIGNAL = {'2026-10': '2026-11-11', '2026-11': '2026-12-11', '2026-12': '2027-01-12'}                                                  # 只用來列「訊號日 22:00 後才首見」的名單
sha = lambda b: hashlib.sha256(b).hexdigest()


class Stop(Exception):
    def __init__(self, msg, code=2): super().__init__(msg); self.code = code


def load_fr():
    b = FR.read_bytes()
    if sha(b) != FR_SHA: raise Stop('fwd_revenue.py 雜湊不是鎖定值')
    s = importlib.util.spec_from_file_location('fwd_revenue_locked', FR); m = importlib.util.module_from_spec(s); exec(compile(b, str(FR), 'exec'), vars(m)); return m


def pick_commit(fr, up, cutoff):
    """提交時間不晚於 cutoff 的最後一個提交；回傳 (提交, 時間, 其後的下一個提交時間或空字串)。"""
    L = [l.split() for l in fr._git(up, 'log', '--format=%H %cI', 'HEAD').decode().split('\n') if l]
    T = [(fr.iso(t), -i, h) for i, (h, t) in enumerate(L)]; ok = [x for x in T if x[0] <= cutoff]                                     # 同一秒取較新的那個
    if not ok: raise Stop(f'本機上游沒有 {cutoff} 以前的提交（歷史太短，先補抓）')
    t, _, h = max(ok); return h, t, min((x[0] for x in T if x[0] > cutoff), default='')


def build(upstream, out, last=LAST, cutoff=CUTOFF, trial=False, now=None):
    out = Path(out); fr = load_fr(); cut = fr.iso(cutoff)
    if out.exists(): raise Stop(f'輸出已存在，不重做：{out}')
    if not trial and (last != LAST or cut != fr.iso(CUTOFF) or now): raise Stop('正式建檔不得另給止月、時點或現在時間')
    now = fr.iso(now) if now else dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    if now < cut: raise Stop(f'還沒到收件時點 {cut}')
    if not trial:
        fh = Path(fr._git(upstream, 'rev-parse', '--absolute-git-dir').decode().strip()) / 'FETCH_HEAD'
        head = fr._git(upstream, 'rev-parse', 'HEAD').decode().strip()
        got = [l.split('\t')[0] for l in fh.read_text(encoding='utf-8').split('\n') if l] if fh.exists() else []
        if not got or fh.stat().st_mtime < dt.datetime.fromisoformat(CUTOFF).timestamp() or head not in got: raise Stop('上游倉庫在收件時點以後沒有成功更新並併入，不能確定是最後一個提交')
    raw = BASE.read_bytes()
    if sha(raw) != BASE_SHA: raise Stop('現用營收檔雜湊不是登記值')
    rows0 = raw.decode('utf-8').split('\n')
    if not raw.endswith(b'\n') or b'\r' in raw or rows0[0] != fr.SNAP_HEADER: raise Stop('現用營收檔格式不符')
    n_prev = collections.Counter(x[:7] for x in rows0[1:] if x)
    if max(n_prev) != BASE_LAST: raise Stop(f'現用營收檔最後一月是 {max(n_prev)}，不是 {BASE_LAST}')
    commit, c_utc, nxt = pick_commit(fr, upstream, cut); tmp = out.with_name(out.name + '.building')
    if tmp.exists(): raise Stop(f'有沒做完的資料夾，先看原因：{tmp}')
    tmp.mkdir(parents=True)
    try:
        info = fr.ingest(upstream, commit, tmp / 'ledger_build', BASE_LAST, now); led = fr.read_csv_rows(tmp / 'ledger_build/REV_VERSIONS.csv')
        months = []; m = fr.ym_add(BASE_LAST, 1)
        while m <= last: months.append(m); m = fr.ym_add(m, 1)
        by = {}
        for i, r in enumerate(led):
            if r['month'] in months: by.setdefault((r['month'], r['market'], r['code']), []).append((i, r))
        cells, not0, only_hist, corr, late = {}, collections.Counter(), collections.defaultdict(list), [], collections.defaultdict(list)
        for k, vs in by.items():
            seen = sorted((r['upstream_utc'], i, r) for i, r in vs if r['kind'] == 'seen')
            if not seen: only_hist[k[0]].append(f'{k[1]}:{k[2]}'); continue
            r = seen[0][2]
            if r['part'] != '0': not0[k[0]] += 1; continue
            if not math.isfinite(float(r['revenue_k_twd'])): raise Stop(f'營收不是數字：{k}', 4)
            cells[k] = r['revenue_k_twd']; last_v = vs[-1][1]
            if last_v['revenue_k_twd'] != r['revenue_k_twd']: corr.append(dict(month=k[0], market=k[1], code=k[2], first_seen=r['revenue_k_twd'], latest=last_v['revenue_k_twd']))
            if r['upstream_utc'] > f"{SIGNAL.get(k[0], '9999')}T14:00:00Z": late[k[0]].append(k[2])
        cnt = collections.Counter(k[0] for k in cells); dup = [k for k, n in collections.Counter((k[0], k[2]) for k in cells).items() if n > 1]
        lack = [m for m in months if not cnt[m]]
        if lack: raise Stop('缺整月：' + '、'.join(lack), 4)
        if dup: raise Stop(f'同月同代號在兩個市場：{sorted(dup)[:10]}', 4)
        prev = n_prev[BASE_LAST]; ratio = {}
        for m in months: ratio[m] = cnt[m] / prev; prev = cnt[m]
        low = {m: round(v, 4) for m, v in ratio.items() if v < RATIO}
        if low: raise Stop(f'家數不到前一月的 {RATIO}：{low}', 3)
        key = lambda k: (k[0], 0 if k[1] == 'sii' else 1, k[2])
        text = raw + ''.join(f'{k[0]}-01,{k[1]},{k[2]},,{cells[k]}\n' for k in sorted(cells, key=key)).encode('utf-8')
        gone = []                                                                    # 前一月有、當月沒有
        codes = {m: {k[2] for k in cells if k[0] == m} for m in months}; codes[BASE_LAST] = {x.split(',')[2] for x in rows0[1:] if x[:7] == BASE_LAST}
        for a, b in zip([BASE_LAST] + months, months):
            A, B = codes[a], codes[b]; gone += [dict(month=b, code=c) for c in sorted(A - B)]
        f = tmp / 'REV_BASE.csv'; f.write_bytes(text)
        if f.read_bytes()[:len(raw)] != raw or sha(BASE.read_bytes()) != BASE_SHA: raise Stop('讀回核對不符')
        meta = dict(format='GOV07C-REVBASE-1', trial=bool(trial), base_source=str(BASE), base_source_sha256=BASE_SHA, base_prefix_bytes=len(raw), base_last_in_source=BASE_LAST, last_month=last,
                    rev_base_sha256=sha(text), program_sha256=sha(Path(__file__).read_bytes()), fwd_revenue_sha256=FR_SHA, cutoff_utc=cut, upstream_commit=commit, upstream_commit_utc=c_utc, next_upstream_commit_utc=nxt,
                    received_utc=now, ledger_sha256=sha((tmp / 'ledger_build/REV_VERSIONS.csv').read_bytes()), ledger_use='只供建檔；正式前推的版本帳以 --base-last 2026-12 重新開始', skipped=info['skipped'],
                    n_by_month={m: cnt[m] for m in months}, ratio_to_prev={m: round(v, 6) for m, v in ratio.items()}, n_part_not0=dict(sorted(not0.items())), only_in_summary_table={m: sorted(v) for m, v in sorted(only_hist.items())},
                    corrections_not_used=sorted(corr, key=lambda x: (x['month'], x['code'])), first_seen_after_signal_day={m: sorted(v) for m, v in sorted(late.items())}, present_last_month_but_missing=gone)
        (tmp / 'REV_BASE.meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')
        os.rename(tmp, out); return meta
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True); raise


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--upstream', required=True); ap.add_argument('--out', required=True); ap.add_argument('--trial', action='store_true'); ap.add_argument('--last', default=LAST); ap.add_argument('--cutoff', default=CUTOFF)
    a = ap.parse_args()
    try: m = build(a.upstream, a.out, a.last, a.cutoff, a.trial)
    except Exception as e:
        if not isinstance(e, Stop) and type(e).__name__ != 'RevError': raise
        print('停：' + str(e)); sys.exit(e.code)
    print(json.dumps({k: m[k] for k in ('trial', 'rev_base_sha256', 'upstream_commit', 'upstream_commit_utc', 'n_by_month', 'ratio_to_prev', 'only_in_summary_table', 'corrections_not_used', 'first_seen_after_signal_day', 'present_last_month_but_missing')}, ensure_ascii=False, indent=1))
