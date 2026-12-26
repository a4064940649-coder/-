#!/usr/bin/env python3
"""GOV07c 確認題　合成「上游倉庫」產生器（測試用；只讀 synth_gen.py 產生的合成資料包，不讀任何真實資料）。
把一個合成包（GOV07C-PACK-P1）轉成長得像上游公開倉庫的本地 git 倉庫，供 fwd_archive.py、fwd_revenue.py 的端到端測試：
  <out>/upstream/      git 倉庫；第一個 commit＝基準包止日為止的全部檔，其後每個交易日一個 commit（該日收盤後、當晚為止上游有的東西）
      data/universe/daily/<D>.csv、exright/<D>.csv（含 0050 除息列）、etfsplit/<D>.csv、reduce/<D>.csv、
      data/meta/revenue_seen/<月>/<時戳>.csv（逐批：stock_id,market,part,revenue）、data/mops/revenue_hist/<月>_<twse|tpex>.csv（該月彙總表，會被改寫）
  <out>/commits.csv    date,commit（各交易日對應的 commit）
  <out>/init_src/      建基準輸入包用的「登記時各檔」：twt49u/<年>/<年-月>.csv.gz、reduce.csv、deadline/、e50/（etf_0050_tr.csv 與 etf_0050_events.csv，
                       以 fwd_events.e50_step 自日 K 與事件算出）、taiex_twii.csv、REV_BASE.csv、calendar.csv
  <out>/TRUTH.json     測試用的情境：更正值（哪一家、哪個月、哪一天改、前後值）、part＝1 的代號、遲報
另外加的情境（合成包本身沒有）：逐批檔名時戳＝首見日台北 20:00（上游檔名是台北時間；D-429：20:00 介於 14:00 與 22:00，把檔名誤當 UTC 就會把訊號日當天的批次排除）；
  2027-04 營收有一家改在訊號日當天台北 20:00 才首見（合成包的快照本來就含這一家，成員不變）；一家公司 2027-02 營收在 2027-03-22 被上游彙總表更正（讀法甲測試）；兩個 part＝1（外國公司）代號；一批逐批檔整批重列（同值）；
  （A3）每個月另有 <月>_esb.csv 興櫃彙總表、第一批逐批檔多一列 rotc（興櫃）；
  （A1、A5）合成的 2027 年證交所與櫃買開休市公告（init_src/holiday/；臨時休市日 CLOSURE_DAY 不列為休市＝排定開市），
       CLOSURE_DAY 當天上游有除權息事件檔（0050 除息與一檔個股除息），沒有日 K——測試臨時休市補記與事件順延；
  init_src/calendar.csv 只到基準包止日（A1：正式基準包的日曆只放 ≤ 基準包止日的實際開市日）；calendar_full.csv 為整份合成日曆。
用法：python3 -I -B synth_upstream.py --pack <合成包> --out <目錄>"""
import sys, os, io, csv, gzip, json, argparse, subprocess, shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fwd_events, fwd_inputs, fwd_revenue                               # noqa: E402

ENV = fwd_inputs.GIT_ENV
CLOSURE_DAY = '2027-06-09'                                  # 合成的臨時休市日（合成日曆本來就沒有這一天；年度檔把它列為開市）
WD = '一二三四五六日'


def holiday_files(cal_full, year, closure):
    """合成的證交所 JSON 與櫃買 JSON（含 HTML 表）：該年週一至週五中不在合成日曆者列為休市（closure 除外）；另列開始／最後交易日標記與僅結算日。"""
    import datetime as dt
    have = set(cal_full); d = dt.date(year, 1, 1); closed = []
    while d.year == year:
        if d.weekday() < 5 and d.isoformat() not in have and d.isoformat() != closure:
            closed.append(d)
        d += dt.timedelta(days=1)
    first = min(x for x in cal_full if x[:4] == str(year))
    rows = [[first, '國曆新年開始交易日', '國曆新年開始交易。']]
    for c in closed:
        if c.isoformat() in ('2027-02-02', '2027-02-03'):
            rows.append([c.isoformat(), '市場無交易，僅辦理結算交割作業。', ''])
        else:
            rows.append([c.isoformat(), '合成休市日', '依規定放假1日。'])
    rows.append(['2027-02-01', '農曆春節前最後交易日', '農曆春節前最後交易。\r\n2月2日及2月3日市場無交易，僅辦理結算交割作業。\r\n'])
    rows.sort()
    tw = dict(stat='ok', date=f'{year}0101', title=f'{year - 1911} 年市場開休市日期', fields=['日期', '名稱', '說明'], data=rows, queryYear=year, total=len(rows))
    tr = lambda name, ds, desc: (f'<tr><td class="x">{name}</td><td nowrap>' + '<br />'.join(f'{int(x[5:7])}月{int(x[8:])}日' for x in ds)
                                 + '</td><td nowrap>' + ' '.join(WD[dt.date.fromisoformat(x).weekday()] for x in ds) + f'</td><td>{desc}</td></tr>\r\n')
    h = (f'<table class="page-table"><tr><td>中華民國{year - 1911}年有價證券櫃檯買賣市場開（休）市日期表</td></tr></table>\r\n<table class="page-table">\r\n'
         '<tr><th>紀念節日名稱</th><th>日期</th><th>星期</th><th>說明</th></tr>\r\n')
    h += tr('國曆新年開始交易日', [first], '國曆新年開始交易。')
    h += tr('農曆春節前<strong>股票交易系統</strong>最後交易日', ['2027-02-01'], '2月2日及2月3日市場無交易，僅辦理給付結算。')
    h += tr('農曆春節前<strong>國際債券交易系統</strong>最後交易日', ['2027-01-29'], '2月1日、2月2日及2月3日市場無交易，僅辦理給付結算。')
    for c in closed:
        if c.isoformat() not in ('2027-02-02', '2027-02-03'):
            h += tr('合成休市日', [c.isoformat()], '依規定放假1日。')
    h += '</table>'
    return (json.dumps(tw, ensure_ascii=False) + '\n').encode('utf-8'), (json.dumps(dict(data=dict(html=h)), ensure_ascii=False) + '\n').encode('utf-8')


def git(repo, *a, date=None):
    env = dict(ENV)
    if date:
        env['GIT_AUTHOR_DATE'] = env['GIT_COMMITTER_DATE'] = date
    r = subprocess.run(['git', '-c', 'gc.auto=0', '-C', str(repo), *a], capture_output=True, env=env)
    if r.returncode != 0:
        raise SystemExit(f'git {a[0]}: {r.stderr.decode()[:300]}')
    return r.stdout.decode()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--pack', required=True); ap.add_argument('--out', required=True)
    a = ap.parse_args()
    PACK, OUT = Path(a.pack), Path(a.out)
    if OUT.exists():
        sys.exit('輸出目錄已存在')
    meta = json.loads((PACK / 'PACK.json').read_text(encoding='utf-8')); init_end = meta['init_end']
    UP = OUT / 'upstream'; SRC = OUT / 'init_src'
    (UP / 'data').mkdir(parents=True); SRC.mkdir(parents=True)
    subprocess.run(['git', '-c', 'gc.auto=0', 'init', '-q', '--initial-branch=main', str(UP)], check=True, env=ENV, capture_output=True)
    daily = {f.name[:10]: f.read_bytes() for f in sorted((PACK / '_init' / 'daily').glob('*.csv'))}
    daily.update({f.name[6:16]: f.read_bytes() for f in sorted((PACK / 'days').glob('*/daily_*.csv'))})
    days = sorted(daily)
    rd = lambda p: list(csv.DictReader(io.StringIO(Path(p).read_text(encoding='utf-8'))))
    tw = rd(PACK / '_init' / 'twt49u.csv') + [r for f in sorted((PACK / 'days').glob('*/twt49u_*.csv')) for r in rd(f)]
    red = rd(PACK / '_init' / 'reduce.csv') + [r for f in sorted((PACK / 'days').glob('*/reduce_*.csv')) for r in rd(f)]
    e50ev = {r['date']: r for r in rd(PACK / 'truth' / 'E50_EVENTS.csv')}
    ledger = rd(PACK / 'truth' / 'REV_LEDGER.csv')
    # ---- 事件檔（上游格式）
    ex = {}; sp = {}; rdc = {}; prev_c50 = None; prev_day = None
    closure_code = sorted(ln.split(',')[2] for ln in daily[days[-1]].decode().split('\n')[1:] if ln and ln.split(',')[4] == 'twse'
                          and len(ln.split(',')[2]) == 4 and ln.split(',')[2][0] != '0')[3]
    for r in tw:
        ex.setdefault(r['date'], []).append((r['date'], r['code'], f'{float(r["prev_close"]):.2f}', f'{float(r["ref_price"]):.2f}', f'{float(r["value"]):.6f}', r['type']))
    for r in red:
        rdc.setdefault(r['date'], []).append((r['date'], r['code'], r['prev_close'], r['ref_price'], r['reason']))
    prev = None
    for d in days:
        if d > CLOSURE_DAY and prev_c50 is None:             # A5：臨時休市日的除息（0050 與一檔個股），參考價＝休市前一日收盤扣息
            prev_c50 = prev
            ex.setdefault(CLOSURE_DAY, []).append((CLOSURE_DAY, '0050', f'{prev:.2f}', f'{prev - 1.5:.2f}', f'{1.5:.6f}', '息'))
            pc = [ln.split(',') for ln in daily[prev_day].decode().split('\n')[1:] if ln and ln.split(',')[2] == closure_code][0]
            ex[CLOSURE_DAY].append((CLOSURE_DAY, closure_code, f'{float(pc[8]):.2f}', f'{float(pc[8]) - 0.5:.2f}', f'{0.5:.6f}', '息'))
        c = fwd_events.e50_close(daily[d], d)
        if d in e50ev and prev is not None:
            e = e50ev[d]
            if e['kind'] == 'split':
                sp[d] = [(d, '0050', f'{prev:.2f}', f'{round(prev / float(e["value"]), 2):.2f}')]
            else:
                ref0 = round(prev / 4, 2) if d in sp else prev
                ex.setdefault(d, []).append((d, '0050', f'{ref0:.2f}', f'{ref0 - float(e["value"]):.2f}', f'{float(e["value"]):.6f}', '息'))
        if c is not None and c == c and c > 0:
            prev = c
        prev_day = d
    truth_closure = dict(day=CLOSURE_DAY, code=closure_code)
    # ---- 營收：逐批檔與彙總表
    part1 = {'9801': 'sii', '9802': 'otc'}
    led = [r for r in ledger]
    months = sorted({r['month'][:7] for r in led})
    ext = {r['rev_month']: r['actual_deadline'] for r in rd(PACK / '_init' / 'deadline_exceptions.csv') if r['apply'].strip() == '1'}
    sd4 = fwd_revenue.signal_day(days, '2027-04', ext)                                           # D-429：訊號日當天傍晚才首見的一家
    sde = next((r for r in led if r['month'][:7] == '2027-04' and r['market'] == 'sii' and r['first_seen_date'] < sd4), None) if sd4 else None
    if sde:
        sde['first_seen_date'] = sd4
    fix = next(r for r in led if r['month'][:7] == '2027-02' and r['market'] == 'sii')          # 被更正的那一格
    fix_day = '2027-03-22'; fix_new = f'{float(fix["revenue_k_twd"]) * 1.5:.0f}'
    relist_day = None
    truth = dict(correction=dict(month='2027-02', market='sii', code=fix['code'], old=fix['revenue_k_twd'], new=f'{float(fix_new):.1f}', upstream_day=fix_day),
                 part1=part1, relisted_batch=None, signal_day_evening=(dict(month='2027-04', code=sde['code'], day=sd4) if sde else None), closure=truth_closure)

    def write(rel, text):
        p = UP / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text, encoding='utf-8')

    def put_day(d):
        write(f'data/universe/daily/{d}.csv', daily[d].decode('utf-8'))
        if d in ex:
            write(f'data/universe/exright/{d}.csv', 'date,stock_id,pre_close,ref_price,value,kind,open_base,limit_up,limit_down,ex_div_ref\n' +
                  ''.join(','.join(r) + ',,,,\n' for r in sorted(ex[d])))
        if d in sp:
            write(f'data/universe/etfsplit/{d}.csv', 'date,stock_id,pre_close,ref_price\n' + ''.join(','.join(r) + '\n' for r in sp[d]))
        if d in rdc:
            write(f'data/universe/reduce/{d}.csv', 'date,stock_id,pre_close,ref_price,reason\n' + ''.join(','.join(r) + '\n' for r in rdc[d]))

    def put_revenue(lo, hi):
        """首見日在 (lo, hi] 的列：各出一個逐批檔（檔名時戳＝首見日台北 20:00＝12:00Z），並重寫該月彙總表。"""
        nonlocal relist_day
        new = [r for r in led if lo < r['first_seen_date'] <= hi]
        by = {}
        for r in new:
            by.setdefault((r['month'][:7], r['first_seen_date']), []).append(r)
        for (m, fs), rs in sorted(by.items()):
            first = not (UP / 'data/meta/revenue_seen' / m).is_dir()
            rows = [(r['code'], r['market'], '0', f'{float(r["revenue_k_twd"]):.0f}') for r in rs]
            if first:
                rows += [(c, mk, '1', '12345') for c, mk in sorted(part1.items())] + [('7777', 'rotc', '0', '999')]     # A3：興櫃列
            write(f'data/meta/revenue_seen/{m}/{fs}T200000{"_first" if first else ""}.csv', 'stock_id,market,part,revenue\n' + ''.join(','.join(x) + '\n' for x in rows))
            if m == '2027-03' and relist_day is None and not first:                       # 整批重列（同值）
                relist_day = fs
                write(f'data/meta/revenue_seen/{m}/{fs}T210000.csv', 'stock_id,market,part,revenue\n' + ''.join(','.join(x) + '\n' for x in rows))
                truth['relisted_batch'] = f'{m}/{fs}T210000.csv'
        for m in sorted({k[0] for k in by} | ({'2027-02'} if lo < fix_day <= hi else set())):
            for mk, name in (('sii', 'twse'), ('otc', 'tpex')):
                cur = [r for r in led if r['month'][:7] == m and r['market'] == mk and r['first_seen_date'] <= hi]
                if not cur:
                    continue
                body = ''
                for r in sorted(cur, key=lambda r: r['code']):
                    v = fix_new if (m == '2027-02' and mk == 'sii' and r['code'] == fix['code'] and hi >= fix_day) else f'{float(r["revenue_k_twd"]):.0f}'
                    body += f'{r["code"]},{r["name"]},{m},{name},合成,{v},0,0,0,0,0,0,0\n'
                write(f'data/mops/revenue_hist/{m}_{name}.csv',
                      'stock_id,name,period,market,產業別,當月營收,上月營收,去年當月營收,上月比較增減(%),去年同月增減(%),當月累計營收,去年累計營收,前期比較增減(%)\n' + body)
            write(f'data/mops/revenue_hist/{m}_esb.csv',                                  # A3：興櫃彙總表（每月都有）
                  'stock_id,name,period,market,產業別,當月營收,上月營收,去年當月營收,上月比較增減(%),去年同月增減(%),當月累計營收,去年累計營收,前期比較增減(%)\n'
                  f'7777,合成興櫃,{m},esb,合成,999,0,0,0,0,0,0,0\n')

    commits = ['date,commit']
    nxt_day = {a_: b_ for a_, b_ in zip(days, days[1:])}
    for d in [x for x in days if x <= init_end]:
        put_day(d)
    put_revenue('0000', init_end)
    git(UP, 'add', '-A'); git(UP, 'commit', '-q', '-m', f'init {init_end}', date=f'{init_end}T15:00:00 +0000')
    commits.append(f'{init_end},{git(UP, "rev-parse", "HEAD").strip()}')
    last = init_end
    for d in [x for x in days if x > init_end]:
        put_day(d); put_revenue(last, d)
        if d < CLOSURE_DAY <= nxt_day.get(d, d):                 # 休市日的事件檔在其前一交易日晚上就已在上游
            write(f'data/universe/exright/{CLOSURE_DAY}.csv', 'date,stock_id,pre_close,ref_price,value,kind,open_base,limit_up,limit_down,ex_div_ref\n' +
                  ''.join(','.join(r) + ',,,,\n' for r in sorted(ex[CLOSURE_DAY])))
        git(UP, 'add', '-A'); git(UP, 'commit', '-q', '-m', d, date=f'{d}T13:30:00 +0000')      # 台北 21:30（訊號日 22:00 截止前）
        commits.append(f'{d},{git(UP, "rev-parse", "HEAD").strip()}'); last = d
    (OUT / 'commits.csv').write_text('\n'.join(commits) + '\n')
    # ---- init_src
    bym = {}
    for r in tw:
        if r['date'] <= init_end:
            bym.setdefault(r['date'][:7], []).append(','.join(r[k] for k in ('date', 'code', 'prev_close', 'ref_price', 'value', 'type')))
    for m, rows in bym.items():
        p = SRC / 'twt49u' / m[:4] / f'{m}.csv.gz'; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(fwd_inputs.gz_bytes((fwd_events.TW_HEADER + '\n' + '\n'.join(rows) + '\n').encode()))
    shutil.copyfile(PACK / '_init' / 'reduce.csv', SRC / 'reduce.csv')
    (SRC / 'deadline').mkdir()
    for f in ('deadline_exceptions.csv', 'ins15_list.csv'):
        shutil.copyfile(PACK / '_init' / f, SRC / 'deadline' / f)
    shutil.copyfile(PACK / '_init' / 'taiex_twii.csv', SRC / 'taiex_twii.csv'); shutil.copyfile(PACK / '_init' / 'REV_BASE.csv', SRC / 'REV_BASE.csv')
    cal_full = [x for x in (PACK / 'calendar.csv').read_text(encoding='utf-8').split('\n')[1:] if x]
    (SRC / 'calendar.csv').write_text('date\n' + ''.join(x + '\n' for x in cal_full if x <= init_end), encoding='utf-8')
    shutil.copyfile(PACK / 'calendar.csv', OUT / 'calendar_full.csv')
    (SRC / 'holiday').mkdir()
    tw_b, tp_b = holiday_files(cal_full, 2027, CLOSURE_DAY)
    (SRC / 'holiday' / 'twse_holidaySchedule_2027.json').write_bytes(tw_b); (SRC / 'holiday' / 'tpex_tradingDate_2027.json').write_bytes(tp_b)
    (SRC / 'e50').mkdir()
    st = dict(cum=1.0, prev_close=None, last=None); rows = ['date,adj']; evs = ['date,kind,prev_close,ref_price,value,factor']
    full = ['date,adj']
    rb = lambda p_: p_.read_bytes() if p_.is_file() else None
    evdays = sorted({p_.name[:10] for sub in ('exright', 'etfsplit') for p_ in (UP / 'data/universe' / sub).glob('*.csv')})
    pd_ = '0000'
    for d in days:                                           # A5：事件依（前一交易日, d] 收（含休市日的事件檔）
        evs_d = [x for e in evdays if pd_ < e <= d for x in fwd_events.e50_events(rb(UP / f'data/universe/exright/{e}.csv'), rb(UP / f'data/universe/etfsplit/{e}.csv'), e)]
        row, st, ev = fwd_events.e50_step(st, d, fwd_events.e50_close(daily[d], d), evs_d); pd_ = d
        if row:
            full.append(row)
            if d <= init_end:
                rows.append(row)
        if ev and d <= init_end:
            evs.append(','.join(str(ev[k]) for k in ('date', 'kind', 'prev_close', 'ref_price', 'value', 'factor')))
    (SRC / 'e50' / 'etf_0050_tr.csv').write_text('\n'.join(rows) + '\n'); (SRC / 'e50' / 'etf_0050_events.csv').write_text('\n'.join(evs) + '\n', encoding='utf-8')
    (OUT / 'e50_full_recomputed.csv').write_text('\n'.join(full) + '\n')
    (OUT / 'TRUTH.json').write_text(json.dumps(truth, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print('ok', len(commits) - 1, 'commits')


if __name__ == '__main__':
    main()
