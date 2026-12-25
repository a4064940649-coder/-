#!/usr/bin/env python3
"""C4-B M2b「次一交易日補記」：執行日 x 當天 0050 在上游轉存的證交所日成交裡有沒有成交列（資料組，2026-12-26；D-423、
governance/C4B_LEDGER_TIMING_NOTE.txt r3 第 6.3 節）。
停牌時 0050 整列不見（不是量為 0）。本程式只寫「是／否」與該列原文的 sha256，不寫價格、成交量或任何報酬，不改訊號帳，不連網
（以 GIT_NO_LAZY_FETCH 讀本機日 K 倉庫；檔不在本機就算資料未到）。

用法（在 research/tw_stock_selection 下）：
  補記：python3 -I -B agents/c4b/halt_followup/halt_followup.py --repo <日K倉庫> --x <執行日> --check-date <今天，台北> [--note "<報告對象或揭露紀錄編號>"]
  到期判斷：python3 -I -B agents/c4b/halt_followup/halt_followup.py --due <今天，台北>
     印 DUE <x> 或 not due。到期＝今天是本月執行日 x（C4-B 日曆的第 2 個市場交易日）的次一市場交易日；
     或補記檔裡某個 x 的最後一列是「資料未到」（次日再查，直到有資料）。
輸出：agents/c4b/halt_followup/HALT_FOLLOWUP.csv（只追加；第一次寫時加欄名列），每次追加後重算 HALT_FOLLOWUP.csv.sha256。
欄位：written_utc,exec_month,x,check_date_taipei,upstream_head,market_has_data,e50_row_present,e50_row_sha256,conclusion,note
結論：確認未停牌（結束碼 0）／疑似停牌（10，當天報總監與稽核部，另立揭露紀錄）／資料未到（3，次日再查）；輸入錯 1。"""
import argparse, csv, datetime, hashlib, io, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'HALT_FOLLOWUP.csv')
CAL = os.path.join(HERE, '..', 'calendar', 'trading_days_2027_v20261226.txt')
FIELDS = ['written_utc', 'exec_month', 'x', 'check_date_taipei', 'upstream_head', 'market_has_data', 'e50_row_present',
          'e50_row_sha256', 'conclusion', 'note']
ENV = dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1')
CODE = '0050'


def git(repo, *a, check=True):
    r = subprocess.run(['git', '-C', repo, '--no-optional-locks', '-c', 'gc.auto=0'] + list(a), capture_output=True, env=ENV)
    if check and r.returncode != 0:
        raise RuntimeError('git %s 失敗：%s' % (' '.join(a[:2]), r.stderr.decode('utf-8', 'replace')[:200]))
    return r


def look(repo, x):
    """回 (upstream_head12, market_has_data, e50_row_present, e50_row_sha256, conclusion)。"""
    head = git(repo, 'rev-parse', 'HEAD').stdout.decode().strip()[:12]
    r = git(repo, 'show', 'HEAD:data/universe/daily/%s.csv' % x, check=False)
    if r.returncode != 0:
        return head, '否', '否', '', '資料未到'
    lines = r.stdout.decode('utf-8').splitlines()
    rows = list(csv.reader(lines))
    if not rows or 'stock_id' not in rows[0] or len(rows) < 2:
        return head, '否', '否', '', '資料未到'
    k = rows[0].index('stock_id')
    hit = [i for i, row in enumerate(rows[1:], 1) if len(row) > k and row[k] == CODE]
    if not hit:
        return head, '是', '否', '', '疑似停牌'
    raw = lines[hit[0]].encode('utf-8')
    return head, '是', '是', hashlib.sha256(raw).hexdigest(), '確認未停牌'


def load_days(path):
    out = []
    for ln in open(path, encoding='utf-8'):
        s = ln.split('#', 1)[0].strip()
        if s: out.append(s)
    return out


def due(today, out=OUT, cal_path=CAL):
    cal = load_days(cal_path)
    pending = {}
    if os.path.exists(out):
        for r in csv.DictReader(open(out, encoding='utf-8')):
            pending[r['x']] = r['conclusion']
    for x, c in sorted(pending.items()):
        if c == '資料未到' and today > x:
            return 'DUE', x
    ms = [d for d in cal if d[:7] == today[:7]]
    if len(ms) >= 2:
        x = ms[1]
        nxt = [d for d in cal if d > x]
        if nxt and nxt[0] == today and pending.get(x) != '確認未停牌':
            return 'DUE', x
    return 'not due', ''


def append(row, out=OUT):
    new = not os.path.exists(out)
    with open(out, 'a', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator='\n')
        if new: w.writeheader()
        w.writerow(row)
    h = hashlib.sha256(open(out, 'rb').read()).hexdigest()
    with open(out + '.sha256', 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('%s  %s\n' % (h, os.path.basename(out)))
    return h


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--repo'); ap.add_argument('--x'); ap.add_argument('--check-date'); ap.add_argument('--note', default='')
    ap.add_argument('--due'); ap.add_argument('--out', default=OUT); ap.add_argument('--calendar', default=CAL)
    a = ap.parse_args(argv)
    try:
        if a.due:
            datetime.date.fromisoformat(a.due)
            s, x = due(a.due, a.out, a.calendar); print(s, x); return 0
        for v in (a.x, a.check_date):
            datetime.date.fromisoformat(v or '')
        if not a.repo: raise ValueError('要給 --repo')
        if a.check_date <= a.x: raise ValueError('--check-date 須晚於 x（次一交易日補記）')
        if any(ch.isdigit() for ch in a.note): raise ValueError('note 不寫數字（只寫報告對象或揭露紀錄名稱）')
        head, mkt, present, sha, concl = look(a.repo, a.x)
    except (ValueError, RuntimeError) as e:
        print('輸入錯誤：%s' % e); return 1
    row = dict(written_utc=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), exec_month=a.x[:7],
               x=a.x, check_date_taipei=a.check_date, upstream_head=head, market_has_data=mkt, e50_row_present=present,
               e50_row_sha256=sha, conclusion=concl, note=a.note)
    h = append(row, a.out)
    print('%s：x=%s 市場有資料=%s 0050 有列=%s（補記檔 sha256 %s）' % (concl, a.x, mkt, present, h[:12]))
    return {'確認未停牌': 0, '疑似停牌': 10, '資料未到': 3}[concl]


if __name__ == '__main__':
    sys.exit(main())
