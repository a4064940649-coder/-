#!/usr/bin/env python3
"""GOV07c 確認題　0050 含息「當日列」與除權息、減資事件「每日列」（第二層資料接入程式；D-193 ④、MON 設計審查 5.7）。
不 import 引擎、不用 numpy／pandas；只做字串與 float 運算。封存工具 fwd_archive.py 逐日呼叫本檔的函式；本檔另有 verify 指令對現有封存逐位元比對。

一、0050 含息當日列（算法與 raw/e50_tr_official 的產生程式 build_raw_archives.py 相同，才能逐位元相同）
    含息值[D]＝原始收盤[D] × cum[D]；cum[D]＝cum[前一成交日] × 當日事件倍數；沒有事件倍數＝1。
    除息倍數＝前收 ÷（前收 − 息值）；分割倍數＝round(前收 ÷ 分割後參考價)。
    **不是**「前一日含息值 × 收盤比 × 倍數」——那樣浮點運算次序不同，做不到逐位元相同（設計書 v0.1 的 2.5 寫法須改）。
    所以每日要帶一個狀態（cum 與前一成交日收盤），寫在每日包的 e50_state_<D>.json（cum 另記十六進位浮點，重讀不失真）。
    0050 當日無成交（收盤缺值）或日 K 沒有 0050 列：不出當日列、狀態不變（引擎讀檔時沿用前一日）。
    事件日 0050 沒有成交、或事件的前收與前一成交日收盤不符（差 ≥ 1e-9）：丟錯，不出列（不猜）。
二、除權息事件每日列（上游 data/universe/exright/<D>.csv → TWT49U 封存格式 date,code,prev_close,ref_price,value,type）
    規則同 agents/eng_audit_fixes_2026-11/convert_exright.py：數字只做字串處理（去尾端 0），列依（日期、代號）排序。
    組裝工具把每日列依日期順序接成月檔；同日同代號引擎留最後一筆，所以順序固定＝（日期、代號）。
三、減資／面額變更事件每日列（上游 data/universe/reduce/<D>.csv、parvalue/<D>.csv → date,code,prev_close,ref_price,reason）
    同一天同一代號只留一列（先減資後面額變更，留最後一筆）；面額變更的 reason 填「面額變更」；字串原樣，不經浮點。
用法（verify；只讀，git 一律 --no-optional-locks、GIT_NO_LAZY_FETCH=1；本機沒有內容的檔列為 unreadable，不當成沒有事件）：
  python3 -I -B fwd_events.py verify --daily-repo <日 K 倉庫> [--daily-repo2 <第二個倉庫>] --event-repo <有事件檔的倉庫>
      --e50-dir <raw/e50_tr_official> --twt49u-dir <raw/twt49u/twse-exright> --reduce-csv <raw/twse_reduce/twse_reduce_events.csv> --out <json>"""
import sys, os, io, csv, gzip, json, argparse, subprocess
from pathlib import Path

TW_HEADER = 'date,code,prev_close,ref_price,value,type'
RD_HEADER = 'date,code,prev_close,ref_price,reason'


class EventError(Exception):
    pass


def num(s):
    """上游是固定小數位（80.00、1.807197）；封存是去掉尾端 0 的寫法（80、1.807197）。只做字串處理。"""
    s = s.strip()
    if s == '':
        return ''
    neg = s.startswith('-'); s = s.lstrip('+-')
    if '.' in s:
        s = s.rstrip('0').rstrip('.')
    s = s.lstrip('0') or '0'
    if s.startswith('.'):
        s = '0' + s
    return ('-' if neg and s != '0' else '') + s


def _rows(b, day=None):
    if b is None:
        return []
    out = list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
    for r in out:
        if day is not None and r.get('date') != day:
            raise EventError(f'事件檔內日期 {r.get("date")} 不是檔名日期 {day}')
    return out


def exright_rows(b, day):
    """上游除權息事件檔（bytes 或 None）→ TWT49U 格式列（字串 list，不含欄名）。"""
    o = [(x['date'], x['stock_id'].strip(), num(x['pre_close']), num(x['ref_price']), num(x['value']), x['kind'].strip()) for x in _rows(b, day)]
    return [','.join(r) for r in sorted(o, key=lambda r: (r[0], r[1]))]


def reduce_rows(b_reduce, b_parvalue, day):
    """上游減資與面額變更事件檔 → 封存格式列。"""
    ev = {}
    for b, label in ((b_reduce, None), (b_parvalue, '面額變更')):
        for r in _rows(b, day):
            ev[(r['date'], r['stock_id'].strip())] = (r['pre_close'], r['ref_price'], label or (r.get('reason') or '').strip())
    buf = io.StringIO(); w = csv.writer(buf, lineterminator='\n')
    for k in sorted(ev):
        w.writerow([k[0], k[1], *ev[k]])
    return [x for x in buf.getvalue().split('\n') if x]


def e50_events(b_exright, b_etfsplit, day):
    """當日 0050 事件 → [(種類, 前收, 參考價, 息值)]；最多一個（同日又除息又分割即丟錯，同既有程式）。"""
    out = []
    for r in _rows(b_exright, day):
        if r.get('stock_id') == '0050':
            out.append(('息', float(r['pre_close']), float(r['ref_price']), float(r['value'])))
    for r in _rows(b_etfsplit, day):
        if r.get('stock_id') == '0050':
            out.append(('分割', float(r['pre_close']), float(r['ref_price']), float('nan')))
    if len(out) > 1:
        raise EventError(f'{day} 0050 同一天有多個事件')
    return out


def e50_close(daily_bytes, day):
    """日 K 檔 → 0050 原始收盤（float）；沒有 0050 列回傳 None，有列無成交回傳 nan。"""
    b = daily_bytes
    i = b.find(('\n' + day + '_0050,').encode())
    if i < 0:
        return None
    j = b.find(b'\n', i + 1)
    line = b[i + 1:j if j > 0 else None].decode('utf-8-sig')
    hdr = b[:b.find(b'\n')].decode('utf-8-sig').strip().split(',')
    r = dict(zip(hdr, next(csv.reader([line]))))
    if r['stock_id'] != '0050' or r['date'] != day:
        raise EventError(f'{day} 0050 列的日期或代號不符')
    try:
        return float(r['close'])
    except ValueError:
        return float('nan')


def e50_step(state, day, close, events):
    """state＝dict(cum, prev_close, last)。回傳 (當日列字串或 None, 新狀態, 事件列 dict 或 None)。"""
    traded = close is not None and close == close and close > 0
    if not traded:
        if events:
            raise EventError(f'{day} 是 0050 事件日但沒有成交，倍數會漏掉')
        return None, dict(state), None
    f = 1.0; evrow = None
    if events:
        k, pc, ref, val = events[0]
        if state['prev_close'] is None or abs(pc - state['prev_close']) >= 1e-9:
            raise EventError(f'{day} 0050 事件的前收 {pc} 與前一成交日收盤 {state["prev_close"]} 不符')
        f = float(round(pc / ref)) if k == '分割' else pc / (pc - val)
        evrow = dict(date=day, kind=k, prev_close=pc, ref_price=ref, value='' if val != val else val, factor=repr(f))
    cum = state['cum'] * f
    return f'{day},{close * cum!r}', dict(cum=cum, prev_close=close, last=day), evrow


def state_json(state):
    return json.dumps(dict(cum=repr(state['cum']), cum_hex=float(state['cum']).hex(), prev_close=state['prev_close'], last=state['last']),
                      ensure_ascii=False, indent=1, sort_keys=True) + '\n'


def state_load(text):
    d = json.loads(text)
    cum = float.fromhex(d['cum_hex'])
    if repr(cum) != d['cum']:
        raise EventError('0050 狀態檔的 cum 兩種寫法不一致')
    return dict(cum=cum, prev_close=d['prev_close'], last=d['last'])


# ---------------------------------------------------------------- verify：對現有封存逐位元比對（只讀）
def _git(repo, *a, inp=None):
    env = dict(os.environ, GIT_NO_LAZY_FETCH='1')
    return subprocess.run(['git', '--no-optional-locks', '-c', 'gc.auto=0', '-C', str(repo), *a], input=inp, capture_output=True, env=env)


def repo_files(repo, sub):
    """{檔名日期: bytes 或 None（本機沒有內容）}。"""
    ls = _git(repo, 'ls-tree', 'HEAD', sub + '/').stdout.decode().strip().split('\n')
    ent = [(l.split()[2], l.split('\t')[1].rsplit('/', 1)[1]) for l in ls if l.endswith('.csv')]
    ent = [(s, n[:10]) for s, n in ent if n[:4].isdigit()]
    have = set(x.split()[0] for x in _git(repo, 'cat-file', '--batch-check', '--batch-all-objects').stdout.decode().splitlines())
    got = [(s, d) for s, d in ent if s in have]
    buf = _git(repo, 'cat-file', '--batch', inp=('\n'.join(s for s, _ in got) + '\n').encode()).stdout if got else b''
    out = {d: None for _, d in ent}; pos = 0
    for s, d in got:
        nl = buf.index(b'\n', pos); n = int(buf[pos:nl].split()[2]); out[d] = buf[nl + 1:nl + 1 + n]; pos = nl + 1 + n + 1
    return out


def verify(a):
    res = {}
    # ---- (1) 0050 含息序列：逐日以 e50_step 重算，與登記檔逐列逐位元比
    daily = repo_files(a.daily_repo, 'data/universe/daily')
    closes = {d: e50_close(b, d) for d, b in daily.items() if b is not None}
    src2 = 0
    if a.daily_repo2:
        for d, b in repo_files(a.daily_repo2, 'data/universe/daily').items():
            if b is not None and d not in closes:
                closes[d] = e50_close(b, d); src2 += 1
    ex = repo_files(a.event_repo, 'data/universe/exright'); sp = repo_files(a.event_repo, 'data/universe/etfsplit')
    tw = {}
    for f in sorted(Path(a.twt49u_dir).glob('*/*.csv.gz')):
        with gzip.open(f, 'rt', encoding='utf-8-sig') as fh:
            for r in csv.DictReader(fh):
                if r['code'] == '0050' and r['date'] >= '2015-01-01':
                    tw[r['date']] = ('息', float(r['prev_close']), float(r['ref_price']), float(r['value']))
    state = dict(cum=1.0, prev_close=None, last=None); rows = ['date,adj']; evs = []; ev_src_diff = []
    for d in sorted(closes):
        e = e50_events(ex.get(d), sp.get(d), d)
        if not e and d in tw:
            e = [tw[d]]
        elif e and d in tw and e[0] != tw[d]:
            ev_src_diff.append(d)
        row, state, evrow = e50_step(state, d, closes[d], e)
        if row:
            rows.append(row)
        if evrow:
            evs.append(evrow)
    mine = '\n'.join(rows) + '\n'
    ref = (Path(a.e50_dir) / 'etf_0050_tr.csv').read_text(encoding='utf-8')
    ref_rows = ref.split('\n'); my_rows = mine.split('\n')
    first_diff = next((i for i, (x, y) in enumerate(zip(ref_rows, my_rows)) if x != y), None)
    refev = list(csv.DictReader(io.StringIO((Path(a.e50_dir) / 'etf_0050_events.csv').read_text(encoding='utf-8'))))
    ev_same = [(r['date'], r['kind'], r['factor']) for r in refev] == [(r['date'], r['kind'], r['factor']) for r in evs]
    n_ref = len(ref_rows) - 1                                 # 登記檔列數（含欄名；最後一個元素是結尾換行後的空字串）
    res['e50'] = dict(days_recomputed=len(rows) - 1, days_in_registered_file=n_ref - 1, bytes_identical=(mine == ref),
                      registered_is_bytewise_prefix_of_recomputed=(my_rows[:n_ref] == ref_rows[:n_ref]), days_after_registered_last=len(rows) - n_ref,
                      first_diff_row=None if first_diff is None else dict(i=first_diff, registered=ref_rows[first_diff], recomputed=my_rows[first_diff]),
                      days_from_second_repo=src2, daily_unreadable=sum(1 for d, b in daily.items() if b is None and d not in closes),
                      events_recomputed=len(evs), events_registered=len(refev), events_date_kind_factor_identical=ev_same,
                      event_files_unreadable=dict(exright=sum(1 for v in ex.values() if v is None), etfsplit=sum(1 for v in sp.values() if v is None)),
                      event_source_disagree_days=ev_src_diff, last=state['last'], cum_end=repr(state['cum']))
    # ---- (2) 減資／面額變更：全部每日列接起來，與登記檔比（登記檔曾以 --tail-only 丟掉 2015-07-01 前的 4 列，見其 build_info.json）
    rd = repo_files(a.event_repo, 'data/universe/reduce'); pv = repo_files(a.event_repo, 'data/universe/parvalue')
    un = sorted(d for d in set(rd) | set(pv) if (d in rd and rd[d] is None) or (d in pv and pv[d] is None))
    mine = []
    for d in sorted(set(rd) | set(pv)):
        if d not in un:
            mine += reduce_rows(rd.get(d), pv.get(d), d)
    ref = [x for x in Path(a.reduce_csv).read_text(encoding='utf-8').split('\n')[1:] if x]
    only_mine = sorted(set(mine) - set(ref)); only_ref = sorted(set(ref) - set(mine))
    res['reduce'] = dict(rows_recomputed=len(mine), rows_registered=len(ref), unreadable_days=len(un),
                         registered_rows_all_reproduced=not only_ref, rows_only_in_registered=only_ref[:10],
                         rows_only_in_recomputed=only_mine[:10], n_only_in_recomputed=len(only_mine),
                         order_identical_on_common=[x for x in mine if x in set(ref)] == [x for x in ref if x in set(mine)])
    # ---- (3) 除權息：每日列依日期接成月檔，與封存月檔（解壓後）逐位元比；該月有讀不到的日子就不比
    bym = {}; bad_m = set()
    for d in sorted(ex):
        if ex[d] is None:
            bad_m.add(d[:7]); continue
        bym.setdefault(d[:7], []).extend(exright_rows(ex[d], d))
    same, diff, skipped = [], [], []
    for f in sorted(Path(a.twt49u_dir).glob('*/*.csv.gz')):
        m = f.name[:7]
        if m not in bym or m in bad_m or m < min(ex)[:7] or (m == min(ex)[:7] and min(ex)[8:] != '01'):
            skipped.append(m); continue
        mine = (TW_HEADER + '\n' + ''.join(x + '\n' for x in bym[m])).encode('utf-8')
        reg = gzip.open(f, 'rb').read()
        if reg == mine:
            same.append(m)
        else:
            diff.append(dict(month=m, registered_is_bytewise_prefix=mine.startswith(reg), registered_rows=reg.count(b'\n') - 1, recomputed_rows=mine.count(b'\n') - 1))
    res['twt49u'] = dict(month_files_identical=len(same), month_files_different=diff, months_not_compared=len(skipped),
                         first_compared=same[0] if same else None,
                         months_with_unreadable_days=sorted(bad_m)[:12], n_months_with_unreadable_days=len(bad_m))
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(res, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='cmd', required=True)
    v = sub.add_parser('verify')
    for k in ('--daily-repo', '--event-repo', '--e50-dir', '--twt49u-dir', '--reduce-csv', '--out'):
        v.add_argument(k, required=True)
    v.add_argument('--daily-repo2')
    a = ap.parse_args()
    verify(a)


if __name__ == '__main__':
    main()
