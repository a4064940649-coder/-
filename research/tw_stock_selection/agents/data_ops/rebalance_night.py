#!/usr/bin/env python3
"""換股出名單日晚上的四個小檢查（資料組；搭配 RUNBOOK_2027-01-12.md）。只讀名單與網站資料檔，不連網、不改名單、不改帳戶檔。

用法（python3 -I -B）：
  rebalance_night.py seen --month 2027-01 --rev 2026-12 --cutoff 2027-01-12T22:00:00Z --tsd <官方日K倉庫> --holdings <持股.csv> --work <暫存>
      找「截止前首見紀錄已有、營收彙總表還沒有」的上市公司（名單程式只讀彙總表，會漏掉它們；2026-12 漏過 2886）。
      有的話，用首見紀錄的營收補進去再算一次，看前 20 名、買進名單、持股名次會不會不同（只在暫存算，不是正式名單）。
      結束碼 0＝沒有這種公司，或補進去名單也相同；1＝補進去名單會不同，等倉庫下一次更新或報總監；2＝讀不到檔。
  rebalance_night.py exright --from 2026-12-12 --sig 2027-01-12 --tsd <官方日K倉庫> [--list <名單.json> --list <名單_strategy.json>]
      除權息封存只有上游倉庫一個來源時怎麼核：逐筆拿上游事件對「官方 TWT49U 快照」「官方除權息預告 TWT48U 快照」，
      列出兩邊都沒涵蓋（只有單一來源）的事件，以及其中落在名單、持股、前 20 名的股票。只看上市四碼。
      結束碼 0＝沒有漏也沒有不同；1＝預告或官方有、上游沒有，或數字不同，報總監；2＝讀不到檔。
  rebalance_night.py list <名單.json> <名單_strategy.json> --sig 2027-01-12 --rev 2026-12 --cutoff 2027-01-12T22:00:00Z --tsd <官方日K倉庫>
      逐項檢查名單 json 的 meta（plan 不會擋、螢幕也不印的那幾項）。結束碼 0＝通過；1＝有一項不過；2＝讀不到檔。
  rebalance_night.py upload [--no-sheet] <網站 data 資料夾> <開工前備份的 data> <monthly 完整檔> <待上傳資料夾>
      guide、guide_orders 含帳戶內容：只上傳網站、不得提交（D-430）。
      比對每個資料集和開工前有沒有變，把有變的複製到待上傳資料夾（monthly 用完整檔），列出上傳清單。只印檔名、列數、雜湊，不印內容。
      結束碼 0＝清單好了；1＝不能上傳（原因印出來）。
"""
import argparse, csv, datetime as dt, hashlib, importlib.util, io, json, os, re, shutil, subprocess, sys

DATASETS = ('status', 'actions', 'holdings', 'top20', 'nav', 'yearly', 'live', 'risk', 'trades', 'preview', 'screener', 'thermo', 'guide', 'guide_orders', 'monthly')
MUST = ('status', 'actions', 'holdings', 'top20', 'preview', 'guide', 'guide_orders', 'monthly')      # 出名單當晚一定會變的

MUST_NOSHEET = ('guide', 'guide_orders', 'monthly')      # 沒交出下單表的晚上（--no-sheet）一定會變的


def load(p):
    try:
        return json.load(open(p, encoding='utf-8'))
    except (OSError, ValueError) as e:
        print(f'讀不到 {p}：{e}'); sys.exit(2)


def git(repo, *x):
    r = subprocess.run(['git', '--no-optional-locks', '-C', repo, *x], capture_output=True, env=dict(os.environ, GIT_NO_LAZY_FETCH='1'))
    if r.returncode:
        print(f"讀不到 {repo}：git {' '.join(x)[:120]}：{r.stderr.decode('utf-8', 'replace')[:200]}（內容沒抓齊就回第 2 段）"); sys.exit(2)
    return r.stdout.decode('utf-8-sig')


def cmd_seen(a):
    cut = a.cutoff.replace('Z', '').replace(':', '')               # 檔名與截止字串照名單程式的比法：直接比時間字樣（2026-12-05 決定）
    d = f'data/meta/revenue_seen/{a.rev}/'
    snaps = sorted(re.findall(r'/(\d{4}-\d\d-\d\dT\d{6})\.csv$', git(a.tsd, 'ls-tree', '--name-only', 'HEAD', d), re.M))
    t = git(a.tsd, 'log', '-1', '--format=%h %ct').split()
    tp = dt.datetime.fromtimestamp(int(t[1]), dt.timezone(dt.timedelta(hours=8)))
    print(f"倉庫快照 {t[0]}，台北 {tp:%Y-%m-%d %H:%M}；首見紀錄 {len(snaps)} 份，截止前 {sum(x <= cut for x in snaps)} 份，最後一份台北 {snaps[-1] if snaps else '無'}")
    if not snaps:
        print('沒有這個月的首見紀錄，不能檢查'); return 2
    first = {}
    for x in snaps:
        if x > cut:
            continue
        for r in csv.DictReader(io.StringIO(git(a.tsd, 'show', f'HEAD:{d}{x}.csv'))):
            if r['market'] == 'sii' and re.fullmatch(r'[1-9]\d{3}', r['stock_id'].strip()):
                first.setdefault(r['stock_id'].strip(), r['revenue'])
    txt = git(a.tsd, 'show', f'HEAD:data/mops/revenue_hist/{a.rev}_twse.csv'); rows = list(csv.DictReader(io.StringIO(txt)))
    have = {r['stock_id'].strip() for r in rows}; lag = sorted(set(first) - have)
    if not lag:
        print('首見紀錄已有、彙總表還沒有的公司：沒有'); print('過'); return 0
    small = os.path.join(a.work, 'seen_repo'); shutil.rmtree(small, ignore_errors=True); q = os.path.join(small, 'data/mops/revenue_hist'); os.makedirs(q)
    with open(os.path.join(q, f'{a.rev}_twse.csv'), 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(r for r in rows if r['stock_id'].strip() in first)
        for c in lag:
            w.writerow({'stock_id': c, 'name': c, 'period': a.rev, 'market': 'twse', '當月營收': first[c]})
    for x in (['init', '-q'], ['add', '-A'], ['-c', 'user.name=x', '-c', 'user.email=x@x', '-c', 'commit.gpgsign=false', 'commit', '-qm', 'seen']):
        subprocess.run(['git', '-C', small, *x], check=True)
    ml_p = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 's18_live_list', 'live_surge', 'make_list.py')
    sp = importlib.util.spec_from_file_location('make_list', ml_p); ml = importlib.util.module_from_spec(sp); sp.loader.exec_module(ml)
    hold = [c for c in ml.read_holdings(a.holdings) if c != '0050']; out = []
    for repos in ([ml.RAW_DEFAULT, a.tsd], [ml.RAW_DEFAULT, a.tsd, os.path.abspath(small)]):
        res = ml.compute(ml.Data(repos, rev_cutoff=a.cutoff), a.month, exright=True, extra_codes=hold + lag, deadline=True, reduce=True)
        if res.get('status') != '有訊號':
            print(f"算不出來：{res.get('status')} {res.get('reason')}"); return 2
        ci = res['_ci']; out.append((res, {c: res['_row'](ci[c]) for c in lag + hold if c in ci}))
    (r0, _), (r1, x1) = out
    print(f'首見紀錄已有、彙總表還沒有的公司 {len(lag)} 家：')
    for c in lag:
        r = x1.get(c)
        print(f'- {c}：' + ('不在訊號日的股池欄位（例如剛上市）' if r is None else f"{r['name']}；補進去後" + (f"排第 {r['rank_ma']} 名" if r['rank_ma'] else '沒有名次') + f"；分數 {'無' if r['surge'] is None else format(r['surge'], '.3f')}；{'站上' if r['above_ma60'] else '沒站上'}季線；{'在' if r['in_univ'] else '不在'}股池"))
    k = lambda r: ([x['code'] for x in r['top20']], [x['code'] for x in r['f1']]); same = k(r0) == k(r1)
    print('補進去之後前 20 名與買進名單：' + ('相同，不影響' if same else f'不同！現在 {k(r0)}；補進去 {k(r1)}'))
    print('過' if same else '不過：等倉庫下一次更新再從第 1 段做；等不到就報總監，不要自己補數字')
    return 0 if same else 1


def cmd_exright(a):
    here = os.path.dirname(os.path.abspath(__file__)); raw = os.path.join(here, '..', '..', 'raw'); sys.path.insert(0, os.path.join(here, '..', 'eng_official_second_source'))
    import fetch_official as F
    four = re.compile(r'^[1-9]\d{3}$'); num = lambda x: round(float(str(x).replace(',', '') or 0), 4)
    days = [d for d in re.findall(r'/(\d{4}-\d\d-\d\d)\.csv$', git(a.tsd, 'ls-tree', '--name-only', 'HEAD', 'data/universe/exright/'), re.M) if a.start <= d <= a.sig]
    last = max(re.findall(r'/(\d{4}-\d\d-\d\d)\.csv$', git(a.tsd, 'ls-tree', '--name-only', 'HEAD', 'data/universe/daily/'), re.M)); end = min(last, a.sig)
    up = {}
    for d in days:
        for r in csv.DictReader(io.StringIO(git(a.tsd, 'show', f'HEAD:data/universe/exright/{d}.csv'))):
            if four.match(r['stock_id'].strip()):
                up[(d, r['stock_id'].strip())] = (num(r['ref_price']), num(r['value']), r['kind'].strip())
    off = {}; cov = set(); snap = os.path.join(raw, 'official_snapshots', 'exright')
    for f in sorted(os.listdir(snap)):                             # 檔名：<抓取時間>_twt49u_<起>_<迄>.json.gz；較新的覆蓋較舊的
        m = re.match(r'\d{8}T\d{6}Z_twt49u_(\S{10})_(\S{10})\.json\.gz$', f)
        if not m:
            continue
        got = (dt.datetime.strptime(f[:16], '%Y%m%dT%H%M%SZ') + dt.timedelta(hours=8)).strftime('%Y-%m-%d')
        cov |= {(dt.date.fromisoformat(m[1]) + dt.timedelta(days=i)).isoformat() for i in range((dt.date.fromisoformat(min(m[2], got)) - dt.date.fromisoformat(m[1])).days + 1)}
        for r in F.parse_twt49u(F.gz_read(os.path.join(snap, f)))[0]:
            if four.match(r[1]):
                off[(r[0], r[1])] = (num(r[3]), num(r[4]), r[5])
    pre = {}; pcov = None; base = os.path.join(raw, 'official', 'twse_openapi')
    for d in sorted(os.listdir(base)):
        q = os.path.join(base, d, 'TWT48U_ALL.json')
        if os.path.exists(q):
            iso = lambda x: f"{int(x[:3]) + 1911}-{x[3:5]}-{x[5:7]}"
            t = [(iso(x['Date']), x['Code'].strip(), x['Exdividend'].strip(), x['CashDividend']) for x in json.load(open(q, encoding='utf-8'))]
            pre = {(x[0], x[1]): x[2:] for x in t if four.match(x[1])}; pcov = (min(x[0] for x in t), max(x[0] for x in t), d)
    inwin = lambda k: a.start <= k[0] <= end
    bad = []; single = []
    for k, v in sorted(up.items()):
        if k in off:
            if off[k] != v:
                bad.append(f'{k} 上游 {v}、官方 {off[k]}')
        elif k[0] in cov:
            bad.append(f'{k} 上游有、官方快照沒有')
        elif k in pre:
            if pre[k][0] == '息' and v[2] == '息' and abs(num(pre[k][1]) - v[1]) > 1e-4:
                bad.append(f'{k} 上游息值 {v[1]}、預告 {pre[k][1]}')
        else:
            single.append(k)
    bad += [f'{k} 官方快照有、上游沒有' for k in sorted(off) if inwin(k) and k not in up]
    bad += [f'{k} 官方預告有、上游沒有（可能改期，要查）' for k in sorted(pre) if inwin(k) and k[0] not in cov and k not in up]
    gap = [d for d in ((dt.date.fromisoformat(a.start) + dt.timedelta(days=i)).isoformat() for i in range((dt.date.fromisoformat(end) - dt.date.fromisoformat(a.start)).days + 1)) if d not in cov]
    print(f"上游除權息（上市四碼）{a.start}～{end}：{len(up)} 筆，最後事件日 {max(days) if days else '無'}")
    print(f"官方 TWT49U 快照沒涵蓋的日子：{(gap[0] + '～' + gap[-1] + f'（{len(gap)} 個日曆日）') if gap else '沒有'}；官方預告快照（{pcov[2]} 抓）涵蓋 {pcov[0]}～{pcov[1]}")
    print(f'只有上游一個來源的事件 {len(single)} 筆：{[" ".join(k) for k in single][:40]}')
    codes = set()
    for p in a.list or []:
        J = load(p); pl = J.get('plan') or {}; codes |= {str(x['code']) for x in J['top20'] + J['f1'] + (pl.get('sells') or []) + (pl.get('keeps') or [])}
    if a.list:
        hit = [' '.join(k) for k in single if k[1] in codes]
        print('其中落在前 20 名、買進、持股的：' + ('、'.join(hit) + ' ← 請人到公開資訊觀測站或公司公告核對這幾筆' if hit else '沒有'))
    for b in bad:
        print('不同：' + b)
    print('過' if not bad else '不過：報總監，不要自己補數字'); return 1 if bad else 0


def cmd_list(a):
    J, S = load(a.list), load(a.strategy); bad = []

    def ck(name, ok, detail=''):
        print(('過　' if ok else '不過') + f'｜{name}' + (f'｜{detail}' if detail else ''))
        if not ok:
            bad.append(name)
    r = subprocess.run(['git', '--no-optional-locks', '-C', a.tsd, 'ls-tree', '--name-only', 'HEAD', 'data/universe/exright/'], capture_output=True, text=True)
    evs = set(re.findall(r'/(\d{4}-\d\d-\d\d)\.csv$', r.stdout, re.M))
    if not evs:
        print(f'讀不到 {a.tsd} 的除權息事件檔清單'); sys.exit(2)
    want = a.cutoff.replace('T', ' ').replace('Z', '+00:00')
    for tag, d in (('空倉版', J), ('策略版', S)):
        m = d.get('meta') or {}; ex = m.get('exright') or {}; rd = m.get('reduce') or {}
        ck(f'{tag} 狀態、訊號日、營收月份', d.get('status') == '有訊號' and d.get('sig_date') == a.sig and d.get('rev_month') == a.rev, f"{d.get('status')} {d.get('sig_date')} {d.get('rev_month')}")
        sup = ((m.get('rev') or {}).get('supplement') or {}).get(a.rev) or {}
        ck(f'{tag} 營收涵蓋率', (sup.get('coverage') or 0) >= 0.95, f"{sup.get('coverage')}（門檻 0.95），用了 {sup.get('n_used')} 家")
        cut = str(sup.get('cutoff'))
        ck(f'{tag} 營收截止', cut == want or a.backup, cut + ('（官方備援）' if a.backup else ''))
        late = sup.get('excluded_after_cutoff') or []; never = sup.get('excluded_never_seen') or []
        print(f'　　｜{tag} 截止後才出現 {len(late)} 家 {late[:20]}；首見紀錄沒有 {len(never)} 家 {never[:20]}（金融保險 15 日才公布、剛上市的公司屬正常）')
        da = ex.get('days_after_twt49u_in_window') or []
        lack = [d for d in da if d in evs]         # 封存以「最後一個有事件的日子」當終點；那天之後沒有任何除權息就不算漏
        ck(f'{tag} 除權息封存涵蓋到出名單日', ex.get('on') and not lack, f"封存最後事件日 {ex.get('twt49u_last')}；之後倉庫有事件而封存沒有的日子 {lack}" + (f'；{da} 倉庫沒有任何除權息，不算漏' if da and not lack else ''))
        pl = d.get('plan') or {}
        codes = {str(x.get('code')) for x in (d.get('top20') or []) + (d.get('f1') or []) + (pl.get('sells') or []) + (pl.get('keeps') or [])}
        un = [u for u in ex.get('unverified') or [] if any(c in json.dumps(u, ensure_ascii=False) for c in codes)]
        ck(f'{tag} 名單股的除權息都已核對', not un, str(un[:5]) if un else '')
        ck(f'{tag} 期限例外表與減資修正有開', bool((m.get('deadline') or {}).get('on') and rd.get('on')), f"減資封存最後事件日 {rd.get('reduce_last')}")
        if rd.get('cells_in_top20_f1_holdings'):
            print(f"　　｜{tag} 名單股有減資或面額變更事件，請人看：{rd['cells_in_top20_f1_holdings']}")
        if pl.get('notes'):
            print(f"　　｜{tag} 注意事項：{pl['notes']}")
    ck('兩版前 20 名與買進名單相同', [x['code'] for x in J['top20']] == [x['code'] for x in S['top20']] and [x['code'] for x in J['f1']] == [x['code'] for x in S['f1']])
    pl = S.get('plan') or {}; nm = lambda k: '、'.join(f"{x['code']} {x.get('name', '')}" for x in pl.get(k) or []) or '沒有'
    print(f"策略帳戶：賣 {nm('sells')}；續抱 {nm('keeps')}；買 " + ('、'.join(f"{x['code']} {x.get('name', '')}（{x.get('action')}）" for x in pl.get('buys') or []) or '沒有'))
    print('【名單檢查通過】' if not bad else '【名單檢查不過，不要交出去】' + '；'.join(bad))
    return 1 if bad else 0


def cmd_upload(a):
    bad = []; os.makedirs(a.stage, exist_ok=True)
    pub = load(os.path.join(a.data, 'monthly.json')); full = load(a.monthly)
    if any('你的帳戶' in r for r in pub['rows']):
        bad.append('data/monthly.json 含「你的帳戶」，不可提交')
    if not all('你的帳戶' in r for r in full['rows']):
        bad.append('monthly 完整檔缺「你的帳戶」')
    if [{k: v for k, v in r.items() if k != '你的帳戶'} for r in full['rows']] != pub['rows']:
        bad.append('monthly 完整檔和 data/monthly.json 不是同一次產生的')
    print('| 資料集 | 要不要上傳 | 列數 | 位元組 | sha256 前 12 碼 |\n|---|---|---|---|---|')
    for n in DATASETS:
        p = a.monthly if n == 'monthly' else os.path.join(a.data, n + '.json'); q = os.path.join(a.before, n + '.json')
        d = load(p); old = load(q) if os.path.exists(q) else {}
        base = pub if n == 'monthly' else d
        rows, meta = base.get('rows') != old.get('rows'), base.get('meta') != old.get('meta')
        b = open(p, 'rb').read()
        if rows or meta:
            shutil.copyfile(p, os.path.join(a.stage, n + '.json'))
        if n in (MUST_NOSHEET if a.no_sheet else MUST) and not rows:
            bad.append(f'{n} 的內容和開工前一樣，出名單日晚上應該會變')
        print(f"| {n} | {'要（內容有變）' if rows else '要（只有說明欄變）' if meta else '不用'} | {len(d.get('rows') or [])} | {len(b):,} | {hashlib.sha256(b).hexdigest()[:12]} |")
    print('guide、guide_orders、monthly 完整檔只上傳網站，不得提交（D-430）')
    print('【可以上傳】檔案在 ' + a.stage if not bad else '【先不要上傳】' + '；'.join(bad))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('list'); p.add_argument('list'); p.add_argument('strategy'); p.add_argument('--sig', required=True); p.add_argument('--rev', required=True)
    p.add_argument('--cutoff', required=True); p.add_argument('--tsd', required=True); p.add_argument('--backup', action='store_true', help='用官方備援營收（沒有時點檢查）')
    p = sp.add_parser('seen'); [p.add_argument('--' + x, required=True) for x in ('month', 'rev', 'cutoff', 'tsd', 'holdings', 'work')]
    p = sp.add_parser('exright'); p.add_argument('--from', dest='start', required=True); p.add_argument('--sig', required=True); p.add_argument('--tsd', required=True); p.add_argument('--list', action='append')
    p = sp.add_parser('upload'); [p.add_argument(x) for x in ('data', 'before', 'monthly', 'stage')]
    p.add_argument('--no-sheet', action='store_true', help='沒交出下單表的晚上：名單、試算本來就不會變')
    a = ap.parse_args()
    sys.exit({'list': cmd_list, 'seen': cmd_seen, 'exright': cmd_exright, 'upload': cmd_upload}[a.cmd](a))


if __name__ == '__main__':
    main()
