#!/usr/bin/env python3
"""C4-D 每日封存輸入（PREREG v1.8 7.4(a)(c)；D-085 ④ 明文＋sha 鏈；格式寫死於 agents/c4d/ARCHIVE_FORMAT.txt）。

用法（排程見 RUNBOOK.txt）：
  python3 -I -B agents/c4d/tools/c4d_archive_inputs.py --date D            # 每交易日 08:47 封存前一交易日 D
  python3 -I -B agents/c4d/tools/c4d_archive_inputs.py --init --strategy-start S   # 定版後、strategy_start 前一次：建立 inputs/_init/
輸出：agents/c4d/forward/inputs/<D>/（或 _init/）＋追加 agents/c4d/forward/INPUT_LOG.csv。終端只印檔數、sha 與 missing，不印任何價格。
規則：
  - 只追加：inputs/<D>/ 已存在 → 拒絕；D 不得早於或等於最後一個已封存日（不補做）；
    執行時間須早於「D 的次一交易日台北 09:00」，逾時拒絕（7.4(c) 封存缺，之後不得補做）。
  - 收件窗：上一個 MANIFEST 的 window_end_utc（含）～本次執行時間（不含）之間收到的處置快照、上游首見列、名單檔，全部放進本日；
    之後收到的放下一個封存日。收到時間以來源紀錄為準（disp runs.jsonl、list_pipeline first_seen.csv）。
  - 價格：agents/c4d/forward/tsd_extra/daily（C4-D 專用複本，D-087 ①；不讀共用 raw/tsd_extra）的 D 日列（只取上市上櫃、代號 [1-9]\\d{3} 與 0050）；D 日無任何列 → missing=["prices"]（整日封存缺）。
  - delisted：取 list_pipeline 中 received_utc 早於 D 日台北 09:00 的最新 delisted_meta 快照；delist_date ≤ D 的代號 delisted=1，
    並在 delist_date 後 400 個日曆日內每日都帶一列（無價格），取不到下市名單 → 全部 0 並在 MANIFEST notes 記錄。
結束碼：0 完成；1 程式或資料錯誤（未寫入）；2 拒絕（未寫入）。
"""
from __future__ import annotations
import argparse, csv, datetime as dt, gzip, hashlib, io, json, math, os, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
C4D = os.path.dirname(HERE)
ROOT = os.path.abspath(os.path.join(C4D, '..', '..'))
sys.path.insert(0, HERE)
import c4d_disp_fetch as FX  # noqa: E402

TPE = FX.TPE
FWD = os.path.join(C4D, 'forward')
DIRS = dict(forward=FWD, disp=os.path.join(C4D, 'disp_pipeline'), lists=os.path.join(C4D, 'list_pipeline'),
            daily=os.path.join(FWD, 'tsd_extra', 'daily'),   # D-087 ①：update_daily.py --out 的 C4-D 專用複本
            e50=os.path.join(FWD, 'derived', 'etf_0050_events.csv'), holidays=FX.HOLIDAY_DIR)   # D-087 ①：c4d_e50_events.py 產出
PRICE_COLS = ['code', 'market', 'open', 'close', 'value', 'ref_price', 'limit', 'delisted']
HIST_COLS = ['date'] + PRICE_COLS
CODE_RE = re.compile(r'^[1-9]\d{3}$')
ETF = '0050'
LIST_FEEDS = ('fulldelivery_twse', 'chtm_tpex')
DELIST_CARRY_DAYS = 400
INIT_HIST_TD = 120
INPUT_LOG_COLS = ['date', 'file', 'sha256', 'bytes', 'source', 'source_commit', 'acquired_utc', 'archived_utc', 'run_id']
DISPHIST_COLS = ['market', 'code', 'name', 'sec_kind', 'announce_date', 'start_date', 'end_date', 'reason', 'measure', 'content',
                 'received_utc', 'upstream_commit_time', 'baseline', 'source']


class Refuse(Exception):
    pass


def iso(t):
    return t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'


def pts(s):
    return dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))


def cut09(d):
    return dt.datetime.combine(d, dt.time(9, 0), TPE)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def gz(text):
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode='wb', compresslevel=9, mtime=0, filename='') as f:
        f.write(text.encode('utf-8'))
    return buf.getvalue()


def csv_text(cols, rows):
    s = io.StringIO()
    w = csv.DictWriter(s, fieldnames=cols, lineterminator='\n', extrasaction='ignore')
    w.writeheader(); w.writerows(rows)
    return s.getvalue()


def rd_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def num(x, nd=4):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return ''
    v = round(float(x), nd)
    return format(v, f'.{nd}f').rstrip('0').rstrip('.') if v != int(v) else str(int(v))


def git_commit(path):
    try:
        r = subprocess.run(['git', '-C', os.path.dirname(path), 'log', '-1', '--format=%H', '--', os.path.basename(path)],
                           capture_output=True, text=True, timeout=30)
        return r.stdout.strip() if r.returncode == 0 else ''
    except Exception:
        return ''


# ---------------------------------------------------------------- 價格
def load_daily(daily_dir, days):
    """forward/tsd_extra/daily 的指定日列（只讀需要的欄；不印）。回 {日: [列]}。"""
    import pyarrow.parquet as pq
    want = sorted(set(days))
    out = {d: [] for d in want}
    months = sorted({d[:7] for d in want})
    for ym in months:
        p = os.path.join(daily_dir, ym[:4], f'{ym}.parquet')
        if not os.path.exists(p):
            continue
        t = pq.read_table(p, columns=['date', 'code', 'market', 'open', 'close', 'amount', 'change', 'limit'])
        for r in t.to_pylist():
            d = r['date'].isoformat() if hasattr(r['date'], 'isoformat') else str(r['date'])
            if d in out:
                out[d].append(r)
    return out


def price_rows(raw, d, delisted):
    rows = []
    for r in raw:
        mk, code = (r.get('market') or '').strip(), (r.get('code') or '').strip()
        if mk not in ('twse', 'tpex') or not (CODE_RE.match(code) or code == ETF):
            continue
        o, c, ch = r.get('open'), r.get('close'), r.get('change')
        ok = lambda v: v is not None and not (isinstance(v, float) and math.isnan(v))
        ref = c - ch if ok(c) and ok(ch) else None
        dl = code in delisted and delisted[code] <= d
        rows.append(dict(code=code, market=mk, open=num(o) if ok(o) and o > 0 else '', close=num(c) if ok(c) and c > 0 else '',
                         value=str(int(r['amount'])) if ok(r.get('amount')) else '0', ref_price=num(ref) if ref and ref > 0 else '',
                         limit=(r.get('limit') or '').strip(), delisted='1' if dl else '0'))
    return rows


def delisted_map(lists_dir, before):
    """received_utc 早於 before 的最新 delisted_meta 快照 → ({代號: 下市日}, {代號: 市場}, 快照列)。"""
    c = [r for r in rd_csv(os.path.join(lists_dir, 'first_seen.csv'))
         if r['feed'] == 'delisted_meta' and pts(r['received_utc']) < before]
    if not c:
        return None, None, None
    r = max(c, key=lambda x: x['received_utc'])
    dm, mm = {}, {}
    for x in rd_csv(os.path.join(lists_dir, r['snapshot'])):
        code, dd = (x.get('stock_id') or '').strip(), (x.get('delist_date') or '').strip()
        if CODE_RE.match(code) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', dd):
            if code not in dm or dd > dm[code]:
                dm[code], mm[code] = dd, (x.get('market') or '').strip()
    return dm, mm, r


def build_prices(raw, d, dm, mm):
    rows = price_rows(raw, d, dm or {})
    seen = {r['code'] for r in rows}
    lo = (dt.date.fromisoformat(d) - dt.timedelta(days=DELIST_CARRY_DAYS)).isoformat()
    for code in sorted(dm or {}):
        if code not in seen and lo < dm[code] <= d:
            rows.append(dict(code=code, market=mm.get(code, ''), open='', close='', value='0', ref_price='', limit='', delisted='1'))
    rows.sort(key=lambda r: (r['code'], r['market']))
    return rows


# ---------------------------------------------------------------- 封存
class Archiver:
    def __init__(self, dirs=None, clock=time.time, daily_loader=load_daily):
        self.d = dict(DIRS, **(dirs or {}))
        self.inputs = os.path.join(self.d['forward'], 'inputs')
        self.clock, self.load_daily = clock, daily_loader
        self.hol = None

    def now(self):
        return dt.datetime.fromtimestamp(self.clock(), dt.timezone.utc)

    def holidays(self, years):
        hol, missing = FX.load_holidays(years, self.d['holidays'])
        if years[0] in missing:                  # 次年檔缺時只扣週末（12 月底跨年才用得到；2028 檔須於 2027 年底前補）
            raise Refuse(f'缺證交所休市日檔：{years[0]}')
        return hol

    def manifests(self):
        if not os.path.isdir(self.inputs):
            return []
        return sorted(x for x in os.listdir(self.inputs)
                      if re.fullmatch(r'\d{4}-\d{2}-\d{2}', x) and os.path.exists(os.path.join(self.inputs, x, 'MANIFEST.json')))

    def _write_dir(self, name, files, manifest, run_id, archived):
        """files: [(相對路徑, bytes, source, source_commit, acquired_utc)]。先寫暫存目錄，MANIFEST 最後，原子改名。"""
        final = os.path.join(self.inputs, name)
        if os.path.exists(final):
            raise Refuse(f'{final} 已存在，不得重寫')
        tmp = os.path.join(self.inputs, f'.tmp_{name}_{run_id}')
        os.makedirs(tmp)
        try:
            ents = []
            for rel, body, src, sc, acq in sorted(files, key=lambda x: x[0]):
                p = os.path.join(tmp, rel)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, 'xb') as fh:
                    fh.write(body)
                ents.append(dict(path=rel, sha256=sha(body), bytes=len(body), acquired_utc=acq, source=src, source_commit=sc))
            manifest['files'] = ents
            mb = (json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=1) + '\n').encode('utf-8')
            with open(os.path.join(tmp, 'MANIFEST.json'), 'xb') as fh:
                fh.write(mb)
            os.rename(tmp, final)
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
        log = os.path.join(self.d['forward'], 'INPUT_LOG.csv')
        new = not os.path.exists(log)
        with open(log, 'a', encoding='utf-8', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=INPUT_LOG_COLS, lineterminator='\n')
            if new:
                w.writeheader()
            for e in ents + [dict(path='MANIFEST.json', sha256=sha(mb), bytes=len(mb), acquired_utc='', source='c4d_archive_inputs', source_commit='')]:
                w.writerow(dict(date=name, file=e['path'], sha256=e['sha256'], bytes=e['bytes'], source=e['source'],
                                source_commit=e['source_commit'], acquired_utc=e['acquired_utc'], archived_utc=archived, run_id=run_id))
        return sha(mb), ents

    # 收件窗內的處置快照、上游首見列、名單檔
    def window_items(self, ws, we):
        inw = lambda s: s and (ws is None or pts(s) >= ws) and pts(s) < we
        files, notes = [], []
        for r in [json.loads(x) for x in _lines(os.path.join(self.d['disp'], 'runs.jsonl'))]:
            if r.get('status') != 'ok' or not inw(r.get('received_utc')):
                continue
            p = os.path.join(self.d['disp'], r['snapshot'])
            with open(p, 'rb') as fh:
                b = fh.read()
            if sha(b) != r['snapshot_sha256']:
                raise Refuse(f'處置快照 sha 不符：{p}')
            files.append((f'disp/{os.path.basename(p)}', b, 'agents/c4d/disp_pipeline/' + r['snapshot'], '', r['received_utc']))
        up = [r for r in rd_csv(os.path.join(self.d['lists'], 'disp_upstream_firstseen.csv')) if inw(r.get('received_utc'))]
        if up:
            body = csv_text(list(up[0].keys()), up).encode('utf-8')
            files.append(('disp_upstream_firstseen.csv', body, 'agents/c4d/list_pipeline/disp_upstream_firstseen.csv', '',
                          max(r['received_utc'] for r in up)))
        for r in rd_csv(os.path.join(self.d['lists'], 'first_seen.csv')):
            if r['feed'] in LIST_FEEDS and inw(r['received_utc']):
                p = os.path.join(self.d['lists'], r['snapshot'])
                with open(p, 'rb') as fh:
                    b = fh.read()
                if sha(b) != r['sha256']:
                    raise Refuse(f'名單快照 sha 不符：{p}')
                files.append((f"lists/{r['feed']}/{os.path.basename(p)}", b, 'agents/c4d/list_pipeline/' + r['snapshot'],
                              r['upstream_commit'], r['received_utc']))
        return files, notes

    def e50_file(self, now):
        p = self.d['e50']
        if not os.path.exists(p):
            return None
        with open(p, 'rb') as fh:
            b = fh.read()
        return ('etf_0050_events.csv', b, 'agents/c4d/forward/derived/etf_0050_events.csv', git_commit(p), iso(now))

    def daily(self, D):
        now = self.now()
        d = dt.date.fromisoformat(D)
        hol = self.holidays([d.year, d.year + 1])
        if not FX.is_bd(d, hol):
            raise Refuse(f'{D} 不是交易日')
        nxt = FX.add_bd(d, 1, hol)
        if now >= cut09(nxt):
            raise Refuse(f'已過 {nxt} 台北 09:00：{D} 為封存缺，不得補做（7.4(c)）')
        if now.astimezone(TPE).date() < d:
            raise Refuse(f'{D} 尚未到')
        init_man = os.path.join(self.inputs, '_init', 'MANIFEST.json')
        if not os.path.exists(init_man):
            raise Refuse('inputs/_init 尚未建立')
        done = self.manifests()
        if done and done[-1] >= D:
            raise Refuse(f'最後封存日 {done[-1]} ≥ {D}，不得補做或重寫')
        prev_path = os.path.join(self.inputs, done[-1], 'MANIFEST.json') if done else init_man
        with open(prev_path, 'rb') as fh:
            pb = fh.read()
        ws = pts(json.loads(pb)['window_end_utc'])
        run_id = now.strftime('%Y%m%dT%H%M%S') + f'{now.microsecond // 1000:03d}Z'
        files, notes = self.window_items(ws, now)
        missing = []
        dm, mm, dsrc = delisted_map(self.d['lists'], cut09(d))
        if dm is None:
            notes.append('delisted_list_unavailable：delisted 一律 0')
        raw = self.load_daily(self.d['daily'], [D]).get(D, [])
        if raw:
            rows = build_prices(raw, D, dm, mm)
            files.append((f'prices_{D}.csv.gz', gz(csv_text(PRICE_COLS, rows)), 'agents/c4d/forward/tsd_extra/daily', '', iso(now)))
        else:
            missing.append('prices')
        e = self.e50_file(now)
        if e:
            files.append(e)
        else:
            missing.append('etf_0050_events')
        man = dict(date=D, prev_manifest_sha256=sha(pb), missing=missing, window_start_utc=iso(ws), window_end_utc=iso(now),
                   created_utc=iso(now), generator='c4d_archive_inputs.py', generator_sha256=_self_sha(),
                   delisted_source=(dsrc or {}).get('snapshot'), notes=notes, format='C4D-ARCHIVE-1')
        msha, ents = self._write_dir(D, files, man, run_id, iso(now))
        return msha, ents, missing

    def init(self, S, cal_end=None):
        now = self.now()
        s = dt.date.fromisoformat(S)
        if now >= cut09(s):
            raise Refuse('_init 須在 strategy_start 台北 09:00 前建立')
        if os.path.exists(os.path.join(self.inputs, '_init')):
            raise Refuse('_init 已存在，不得重寫')
        years = [y for y in range(s.year - 1, (cal_end or s).year + 3)]
        hol, missing = FX.load_holidays(years, self.d['holidays'])
        have = [y for y in years if y not in missing]
        if s.year - 1 not in have or s.year not in have:
            raise Refuse(f'缺 {s.year - 1}／{s.year} 年休市日檔')
        last = max(y for y in have if all(z in have for z in range(s.year - 1, y + 1)))
        cal, x = [], dt.date(s.year - 1, 1, 1)
        while x <= dt.date(last, 12, 31):
            if FX.is_bd(x, hol):
                cal.append(x.isoformat())
            x += dt.timedelta(days=1)
        before = [c for c in cal if c < S]
        hist_days = before[-INIT_HIST_TD:]
        run_id = now.strftime('%Y%m%dT%H%M%S') + f'{now.microsecond // 1000:03d}Z'
        files = [('calendar.txt', ('\n'.join(cal) + '\n').encode('utf-8'), 'raw/official/twse_holiday', '', iso(now))]
        got = self.load_daily(self.d['daily'], hist_days)
        rows = []
        for hd in hist_days:
            dm, mm, _ = delisted_map(self.d['lists'], cut09(dt.date.fromisoformat(hd)))
            rows += [dict(r, date=hd) for r in build_prices(got.get(hd, []), hd, dm, mm)] if got.get(hd) else []
        absent = [hd for hd in hist_days if not got.get(hd)]
        files.append(('prices_hist.csv.gz', gz(csv_text(HIST_COLS, rows)), 'agents/c4d/forward/tsd_extra/daily', '', iso(now)))
        # 處置歷史：上游首見列＋管道快照列（只取 strategy_start 台北 09:00 前收到者）
        cut = cut09(s)
        dh = []
        for r in rd_csv(os.path.join(self.d['lists'], 'disp_upstream_firstseen.csv')):
            if pts(r['received_utc']) < cut:
                dh.append(dict(r, source='upstream'))
        for r in [json.loads(x) for x in _lines(os.path.join(self.d['disp'], 'runs.jsonl'))]:
            if r.get('status') == 'ok' and pts(r['received_utc']) < cut:
                for x in rd_csv(os.path.join(self.d['disp'], r['snapshot'])):
                    dh.append(dict(x, received_utc=x.get('received_utc') or r['received_utc'], upstream_commit_time='', baseline='0',
                                   source='pipeline'))
        files.append(('disposal_history.csv', csv_text(DISPHIST_COLS, dh).encode('utf-8'),
                      'agents/c4d/list_pipeline＋agents/c4d/disp_pipeline', '', iso(now)))
        # 回看涵蓋：上游名單最早公告日～最後一次上游同步（收到）的台北日期
        syncs = [json.loads(x) for x in _lines(os.path.join(self.d['lists'], 'runs.jsonl'))]
        syncs = [r for r in syncs if r.get('status') == 'ok' and pts(r['received_utc']) < cut]
        cov = {}
        if syncs:
            end = max(pts(r['received_utc']) for r in syncs).astimezone(TPE).date().isoformat()
            for mk in ('twse', 'tpex'):
                a = [r['announce_date'] for r in dh if r.get('source') == 'upstream' and r['market'] == mk]
                if a:
                    cov[mk.upper()] = dict(start=min(a), end=end)
        if set(cov) != {'TWSE', 'TPEX'}:
            raise Refuse('上游處置名單同步不足，無法寫 coverage.json')
        files.append(('coverage.json', (json.dumps(cov, sort_keys=True) + '\n').encode('utf-8'), 'agents/c4d/list_pipeline', '', iso(now)))
        # 名單檔：strategy_start 09:00 前收到、資料日期 ≥ 前 10 個交易日者
        lo = before[-10] if len(before) >= 10 else before[0]
        for r in rd_csv(os.path.join(self.d['lists'], 'first_seen.csv')):
            if r['feed'] in LIST_FEEDS and pts(r['received_utc']) < cut and r['data_date'] >= lo:
                p = os.path.join(self.d['lists'], r['snapshot'])
                with open(p, 'rb') as fh:
                    b = fh.read()
                if sha(b) != r['sha256']:
                    raise Refuse(f'名單快照 sha 不符：{p}')
                files.append((f"lists/{r['feed']}/{os.path.basename(p)}", b, 'agents/c4d/list_pipeline/' + r['snapshot'],
                              r['upstream_commit'], r['received_utc']))
        e = self.e50_file(now)
        if not e:
            raise Refuse('缺 0050 除息檔')
        files.append(e)
        man = dict(date='_init', prev_manifest_sha256=None, missing=[], strategy_start=S, calendar_last=cal[-1],
                   prices_hist_days=len(hist_days), prices_hist_absent=absent, window_end_utc=iso(now), created_utc=iso(now),
                   generator='c4d_archive_inputs.py', generator_sha256=_self_sha(), format='C4D-ARCHIVE-1')
        return self._write_dir('_init', files, man, run_id, iso(now))


def _lines(p):
    if not os.path.exists(p):
        return []
    with open(p, encoding='utf-8') as fh:
        return [x for x in fh if x.strip()]


def _self_sha():
    with open(os.path.abspath(__file__), 'rb') as fh:
        return sha(fh.read())


def main(argv=None, _dirs=None, _clock=time.time, _loader=load_daily):
    ap = argparse.ArgumentParser(description='C4-D 每日封存輸入')
    ap.add_argument('--date'); ap.add_argument('--init', action='store_true'); ap.add_argument('--strategy-start')
    a = ap.parse_args(argv)
    A = Archiver(_dirs, _clock, _loader)
    try:
        if a.init:
            if not a.strategy_start:
                raise Refuse('--init 須給 --strategy-start')
            msha, ents = A.init(a.strategy_start)
            print(f'written _init files {len(ents)} manifest_sha256 {msha}'); return 0
        if not a.date:
            raise Refuse('須給 --date')
        msha, ents, missing = A.daily(a.date)
        print(f'written {a.date} files {len(ents)} manifest_sha256 {msha} missing {missing or "none"}'); return 0
    except Refuse as e:
        print('拒絕：', e); return 2
    except (OSError, KeyError, ValueError) as e:
        print('錯誤：', type(e).__name__, str(e)[:200]); return 1


if __name__ == '__main__':
    sys.exit(main())
