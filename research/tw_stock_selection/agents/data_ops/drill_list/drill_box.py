#!/usr/bin/env python3
"""出名單演練用的沙盒（資料組，2026-12-28；D-503 ②）。用 2026-12 的資料，把 1/12 指令表從頭貼一遍，不碰任何正式檔。

  python3 -I -B drill_box.py make  <新資料夾> [--tsd <官方日K倉庫>]    建沙盒（資料夾必須不存在；這支不刪任何東西）
  python3 -I -B drill_box.py check <沙盒資料夾>                         和正式 2026-12 名單逐欄比對，並核正式檔沒有被動過

make 做完會有：
  <資料夾>/RUNBOOK_DRILL.md    由當時的 1/12 指令表自動換成演練日期與路徑；照它貼，不要貼正式那份
  <資料夾>/w/                  演練的暫存與環境檔
  <資料夾>/box/                和正式同樣層級的複本（名單、封存、策略帳戶都是複本；產品擁有者帳戶是假的：空手、300 萬）
  <資料夾>/tsd_asof、raw_asof  官方日 K 倉庫複本，退回 2026-12-11 19:01 的樣子（彙總表沒有 2886）
全程不連網：倉庫的遠端都改指沙盒自己。不讀 state/owner、guide.json、guide_orders.json。
策略帳戶（模擬）的 2026-11 持股檔由程式複製，不顯示內容。
check 結束碼 0＝通過；1＝不通過。「相同」的定義照稽核部 MON_D503_DOCS_CHECK.txt：csv 逐位元組相同；json 只准倉庫路徑、快照編號、
檔案編號不同，每個不同的欄位都印出來；下單表用假帳戶，和同資料夾 FAKE_OWNER_ORDERS_2026-12.csv 比動作、代號、股數、價格。
"""
import csv, glob, gzip, hashlib, io, json, os, re, shutil, subprocess, sys

O = '/home/user/-'; RS = 'research/tw_stock_selection'; R = f'{O}/{RS}'; X = 'xq_scripts/site'
TSD_REAL = '/tmp/claude-0/s/487935851133/scratchpad/tsd'; TSD_FROZEN = '/home/user/ops_drill/tsd_20261228'
SIG = '2026-12-11'; LIST = f'{RS}/agents/s18_live_list/lists'; HERE = os.path.dirname(os.path.abspath(__file__))
ENV = dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_AUTHOR_NAME='x', GIT_AUTHOR_EMAIL='x@x', GIT_COMMITTER_NAME='x', GIT_COMMITTER_EMAIL='x@x',
           GIT_AUTHOR_DATE='2026-12-11T19:01:08+08:00', GIT_COMMITTER_DATE='2026-12-11T19:01:08+08:00')
# 准許不同的說明欄：倉庫與封存路徑（含快照編號）、檔案編號（稽核部 12-28 定；2026-10 筆數也准，但沙盒還原得回來，所以照比）
META_OK = (r'meta\.repos\[\d\]', r'meta\.exright\.twt49u_dir', r'meta\.reduce\.reduce_csv', r'meta\.rev\.supplement\.2026-1[01]\.(source|blob)')
TEXT_OK = ('沒成交處理', '備註')      # 策略下單表的兩個說明文字欄，12-14 以後改過寫法
ORDER_COLS = ('動作', '代號', '股數', '整張數', '零股數', '參考價', '漲停價', '跌停價', '掛單價')
COPY = ('eng_v2_candidate_and_site', 'eng_audit_fixes_2026-11', 'eng_official_second_source', 's18_live_list', 'indep_verify/monthly_list', 'c4b/calendar',
        'strategy_monthly_check/no_list', 'industry/lastyear_check')
FILES = ('rebalance_night.py', 'ky_alert_check.py', 'ky_alert_log.csv', 'disp_0815_compare.py', 'settle_gate.py')


def sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def git(repo, *a, inp=None, env=ENV):
    r = subprocess.run(['git', '-c', 'gc.auto=0', '-c', 'maintenance.auto=false', '-C', repo, *a], input=inp, capture_output=True, env=env)
    if r.returncode: raise SystemExit(f"git {' '.join(a)[:100]} 失敗：{r.stderr.decode()[:300]}")
    return r.stdout


def sub(p, pairs):
    s = open(p, encoding='utf-8').read()
    for a, b in pairs:
        if s.count(a) != 1: raise SystemExit(f'{p} 裡找不到（或不只一處）：{a[:70]}；正式檔改過了，沙盒程式要跟著改')
        s = s.replace(a, b)
    open(p, 'w', encoding='utf-8').write(s)


def asof(src, dst, table):
    """把倉庫複本退回 2026-12-11 晚上。table＝True 時彙總表留當時已看到的公司、拿掉 2886；False 時整份拿掉。"""
    shutil.copytree(src, dst, symlinks=True)
    env = dict(ENV, GIT_INDEX_FILE=dst + '/.git/idx_asof'); g = lambda *a, **k: git(dst, *a, env=env, **k)
    g('read-tree', 'HEAD'); files = g('ls-files', 'data/universe', 'data/meta', 'data/mops').decode().splitlines(); kill = []
    for p in files:
        m = re.search(r'/(\d{4}-\d\d-\d\d)(?:T\d+)?\.csv$', p); h = re.search(r'revenue_hist/(\d{4}-\d\d)_', p) or re.search(r'revenue_seen/(\d{4}-\d\d)/', p)
        if m and m[1] > SIG or h and (h[1] > '2026-11' or not table and h[1] == '2026-11'): kill.append(p)
    g('update-index', '--force-remove', '-z', '--stdin', inp='\0'.join(kill).encode()); n = 0
    if table:
        for mon, drop in (('2026-10', ()), ('2026-11', ('2886',))):          # 彙總表只留截至 12-11 首見紀錄看過的公司（之後才補進來的拿掉）
            seen = set(); p = f'data/mops/revenue_hist/{mon}_twse.csv'
            for q in files:
                if f'revenue_seen/{mon}/' in q and q.endswith('.csv') and q not in kill:
                    seen |= {r['stock_id'] for r in csv.DictReader(io.StringIO(g('show', 'HEAD:' + q).decode('utf-8-sig')))}
            t = g('show', 'HEAD:' + p).decode('utf-8').splitlines(True)
            keep = [x for x in t[1:] if x.split(',')[0] in seen and x.split(',')[0] not in drop]; n = len(keep)
            b = g('hash-object', '-w', '--stdin', inp=(t[0] + ''.join(keep)).encode()).decode().strip(); g('update-index', '--cacheinfo', f'100644,{b},{p}'); print(f'  {mon} 彙總表 {n} 家，檔案編號 {b[:12]}')
    c = g('commit-tree', g('write-tree', '--missing-ok').decode().strip(), '-m', 'asof').decode().strip()
    g('update-ref', 'HEAD', c)
    if g('rev-parse', '--abbrev-ref', 'HEAD').decode().strip() != 'main': g('update-ref', 'refs/heads/main', c)
    g('config', 'uploadpack.allowFilter', 'true')                           # 倉庫只有部分內容，自己抓自己時要准許略過內容
    g('remote', 'set-url', 'origin', dst)                                   # 遠端指自己：第 1 段照貼也不會連網
    if table:                                                               # 要用的內容都在本機才往下，不然第 2 段會缺檔
        ls = lambda *q: [l.split() for l in g('ls-tree', '-r', 'HEAD', *q).decode().splitlines()]
        need = {x[2] for x in ls('data/universe/exright/', 'data/universe/reduce/', 'data/universe/parvalue/', 'data/universe/etfsplit/', 'data/mops/revenue_hist/', 'data/meta/revenue_seen/2026-10/', 'data/meta/revenue_seen/2026-11/')
                if 'revenue_hist' not in x[3] or re.search(r'2026-(09|10|11)_(twse|tpex)', x[3])} | {x[2] for x in ls('data/universe/daily/')[-300:]}
        gap = need - set(g('cat-file', '--batch-all-objects', '--batch-check=%(objectname)').decode().split())
        if gap: raise SystemExit(f'日 K 來源倉庫缺 {len(gap)} 個檔案內容，沙盒會跑不過。請資料組先把 {src} 抓齊（README「換了機器」），再換一個新資料夾名重建')
    print(f'{os.path.basename(dst)}：拿掉 {len(kill)} 檔')


def real_state():
    """正式檔清單（演練前後各算一次）。不含 state/owner 與 guide 兩檔。"""
    ps = [f'{O}/{LIST}/2026-12{x}' for x in ('.csv', '.json', '.md', '_strategy.csv', '_strategy.json', '_strategy.md')]
    ps += [f'{R}/agents/strategy_monthly_check/no_list/NO_LIST_LOG.csv', f'{R}/agents/data_ops/ky_alert_log.csv']
    for d in ('twt49u', 'twse_reduce', 'e50_tr_official'): ps += glob.glob(f'{R}/raw/{d}/**/*', recursive=True)
    ps += [p for p in glob.glob(f'{O}/{X}/data/*.json') if not os.path.basename(p).startswith('guide')] + glob.glob(f'{O}/{X}/state/*.*') + glob.glob(f'{O}/{X}/state/orders/*')
    return {p: sha(p) for p in sorted(set(ps)) if os.path.isfile(p)}


def make(d, tsd):
    d = os.path.abspath(d)
    if os.path.exists(d): raise SystemExit(f'{d} 已經存在，換一個新名字（這支不刪東西）')
    if d.startswith(O + '/') or d.startswith('/home/user/gov07'): raise SystemExit('沙盒不要放在倉庫或確認題資料夾裡')
    tsd = tsd or (TSD_FROZEN if os.path.isdir(TSD_FROZEN) else TSD_REAL); print('官方日 K 來源：', tsd)
    os.makedirs(d + '/w'); json.dump(real_state(), open(d + '/real_before.json', 'w'), indent=0)
    asof(tsd, d + '/tsd_asof', True); asof(f'{R}/raw/jb7k6295r7-bot_tw-stock-data', d + '/raw_asof', False)
    B = d + '/box'; A = f'{B}/{RS}/agents'; S = f'{B}/{X}'
    for q in (f'{S}/state/orders', f'{S}/state/owner/orders', A + '/data_ops', A + '/audit_daily', A + '/c4d', f'{B}/{RS}/raw', d + '/moved'): os.makedirs(q)
    # 網站程式與資料
    for p in glob.glob(f'{O}/{X}/*.py') + [f'{O}/{X}/profit.json']: shutil.copy2(p, S)
    shutil.copytree(f'{O}/{X}/data', S + '/data', ignore=lambda _, n: [x for x in n if x.startswith('guide')])
    for p in ('holdings_after_2026-11.csv', 'cash_after_2026-11.txt'): shutil.copy2(f'{O}/{X}/state/{p}', S + '/state')
    open(S + '/state/segments.csv', 'w', encoding='utf-8').writelines(l for l in open(f'{O}/{X}/state/segments.csv', encoding='utf-8') if l[:7] < '2026-12' or l.startswith('月份'))
    json.dump({'截至': '2026-12-10', '現金': 3000000, '底倉股數': None}, open(S + '/state/owner/account.json', 'w', encoding='utf-8'), ensure_ascii=False)
    open(S + '/state/owner/holdings.csv', 'w', encoding='utf-8').write('代號,名稱,股數,總成本\n')
    # 研究中心程式
    for x in COPY: shutil.copytree(f'{R}/agents/{x}', f'{A}/{x}', symlinks=True, ignore=shutil.ignore_patterns('__pycache__'))
    for x in FILES: shutil.copy2(f'{R}/agents/data_ops/{x}', A + '/data_ops')
    for p in glob.glob(f'{A}/s18_live_list/lists/2026-12*'): shutil.move(p, d + '/moved')
    for q, k, lim in (('audit_daily/log.csv', 10, SIG), ('strategy_monthly_check/no_list/NO_LIST_LOG.csv', 7, '2026-11')):
        src = open(f'{R}/agents/{q}', encoding='utf-8').readlines(); open(f'{A}/{q}', 'w', encoding='utf-8').writelines([src[0]] + [l for l in src[1:] if l[:k] <= lim])
    for x in ('o_forward_infra_live', 'o_disposal_list_pit_audit_pkl18', 'r_fix_e50_reduce', 'c4d/disp_openapi', 'c4d/disp_openapi_pipeline', 'c4d/disp_pipeline'):
        if os.path.exists(f'{R}/agents/{x}'): os.symlink(f'{R}/agents/{x}', f'{A}/{x}')
    # 原始檔：會被改寫的四份用複本，其餘連結（只讀）
    raw = f'{B}/{RS}/raw'
    for p in sorted(glob.glob(f'{R}/raw/*')):
        n = os.path.basename(p)
        if n in ('twt49u', 'twse_reduce', 'e50_tr_official', 'official_snapshots'): shutil.copytree(p, f'{raw}/{n}', symlinks=True)
        else: os.symlink(p, f'{raw}/{n}')
    # 封存退到「上個月重產後」的樣子，才測得到補封存
    ex = raw + '/twt49u/twse-exright'
    for p in glob.glob(ex + '/20*/*.csv.gz'):
        if os.path.basename(p)[:7] > '2026-12': shutil.move(p, d + '/moved')
    p = ex + '/2026/2026-12.csv.gz'; t = gzip.open(p, 'rt').read().splitlines(True)
    with gzip.open(p, 'wt') as f: f.writelines([t[0]] + [l for l in t[1:] if l[:10] <= '2026-12-04'])
    for q, c in (('twse_reduce/twse_reduce_events.csv', '2026-11-16'), ('e50_tr_official/etf_0050_tr.csv', '2026-11-20')):
        t = open(f'{raw}/{q}', newline='').readlines()
        with open(f'{raw}/{q}', 'w', newline='') as f: f.writelines([t[0]] + [l for l in t[1:] if l[:10] <= c])
    # 名單程式寫死的正式路徑改指沙盒；KY 示警認得的雜湊跟著換（先確認正式的本來就相符）
    ml = A + '/s18_live_list/live_surge/make_list.py'; real_ml = sha(ml); kp = A + '/data_ops/ky_alert_check.py'
    if real_ml not in open(kp, encoding='utf-8').read(): raise SystemExit('正式 make_list.py 和 KY 示警登記的雜湊不同，先查')
    sub(ml, [(f"RAW_DEFAULT = '{R}/raw/jb7k6295r7-bot_tw-stock-data'", f"RAW_DEFAULT = '{d}/raw_asof'"),
             (f"TWT49U_DEFAULT = '{R}/raw/twt49u", f"TWT49U_DEFAULT = '{raw}/twt49u"), (f"REDUCE_DEFAULT = '{R}/raw/twse_reduce", f"REDUCE_DEFAULT = '{raw}/twse_reduce")])
    sub(kp, [(real_ml, sha(ml))])
    # 假倉庫，遠端也在沙盒裡
    git(B, 'init', '-q', '-b', 'main'); git(B, 'config', 'user.name', 'x'); git(B, 'config', 'user.email', 'x@x'); git(B, 'config', 'commit.gpgsign', 'false')
    with open(B + '/.gitignore', 'w') as f: f.write(f'{RS}/raw/*\n{X}/state/owner/\n{X}/data/guide*.json\n')
    git(B, 'add', '.gitignore', 'xq_scripts', f'{RS}/agents/s18_live_list', f'{RS}/agents/data_ops', f'{RS}/agents/strategy_monthly_check'); git(B, 'commit', '-qm', 'init')
    git(d, 'clone', '-q', '--bare', B, d + '/remote.git'); git(B, 'remote', 'add', 'origin', d + '/remote.git'); git(B, 'push', '-qu', 'origin', 'main')
    # 指令表換日期與路徑
    rb = f'{R}/agents/data_ops/RUNBOOK_2027-01-12.md'; p = d + '/RUNBOOK_DRILL.md'; shutil.copy(rb, p)
    sub(p, [('cd /home/user/- || exit 1', f'cd {B} || exit 1'), ('M=2027-01 RM=2026-12 PRM=2026-11 PM=2026-12', 'M=2026-12 RM=2026-11 PRM=2026-10 PM=2026-11'),
            ('SIG=2027-01-12 EXE=2027-01-13', 'SIG=2026-12-11 EXE=2026-12-14'), ('NSIG=2027-02-12 NEXE=2027-02-15', 'NSIG=2027-01-12 NEXE=2027-01-13'),
            ('export RDX= ', 'export RDX="--no-fetch --today 2026-12-11" '), (f'export TSD={TSD_REAL}', f'export TSD={d}/tsd_asof'), ('exright --from 2026-12-12', 'exright --from 2026-11-12')])
    s = open(p, encoding='utf-8').read().replace('/tmp/claude-0/ops0112', d + '/w')
    bad = [l for b in re.findall(r'```bash step=\S+\n(.*?)```', s, re.S) for l in b.splitlines() if re.search(r'/home/user/-|/tmp/claude-0/(s/|ops)', l)]
    if bad: raise SystemExit('演練版指令裡還有正式路徑：\n' + '\n'.join(bad))
    s = f'''> # 【演練版】照這份貼，不要貼正式那份
> 由 drill_box.py 從 RUNBOOK_2027-01-12.md（{sha(rb)[:12]}）自動產生：只換了日期（2026-12 名單）與路徑（全部在 {d}）。
> 內文說明仍寫 1/12、1/13，請自己對成 12/11、12/14。**環境檔的 RDX 已經是「不連網」，不要再照第 5 段的說明改它。**
> 和真的那一晚不同、但在演練裡屬正常的，見 agents/data_ops/drill_list/README.md。

''' + s
    with open(p, 'w', encoding='utf-8') as f: f.write(s)
    print('沙盒好了。照這份貼：', p)


def flat(x, k=''):
    if isinstance(x, dict) and x: return {a: b for i, v in x.items() for a, b in flat(v, f'{k}.{i}' if k else str(i)).items()}
    if isinstance(x, list) and x: return {a: b for i, v in enumerate(x) for a, b in flat(v, f'{k}[{i}]').items()}
    return {k: x}


def orders(p): return [[str(r.get(c)) for c in ORDER_COLS] for r in json.load(open(p, encoding='utf-8'))['下單表']]


def check(d):
    d = os.path.abspath(d); bad = 0; B = d + '/box'
    def say(ok, t):
        nonlocal bad; bad += not ok; print(('相同　' if ok else '不同！') + t)
    for n in ('2026-12', '2026-12_strategy'):
        say(sha(f'{O}/{LIST}/{n}.csv') == sha(f'{B}/{LIST}/{n}.csv'), f'{n}.csv 逐位元組')
        a, b = (flat(json.load(open(f'{r}/{LIST}/{n}.json', encoding='utf-8'))) for r in (O, B))
        df = [k for k in sorted(set(a) | set(b)) if k not in a or k not in b or a[k] != b[k]]; no = [k for k in df if not any(re.fullmatch(z, k) for z in META_OK)]
        say(not no, f'{n}.json：{len(set(a) | set(b))} 個欄位，不同 {len(df)} 個，其中不准不同的 {len(no)} 個')
        for k in df: print(f"    {'准許' if k not in no else '不准！'} {k}：正式 {str(a.get(k, '（沒有）'))[:90]}｜演練 {str(b.get(k, '（沒有）'))[:90]}")
    for f in ('orders_2026-12_strategy.csv', 'orders_2026-12_new1m.csv'):
        a, b = (list(csv.DictReader(open(f'{r}/{X}/state/orders/{f}', encoding='utf-8-sig'))) for r in (O, B))
        df = sorted({c for x, y in zip(a, b) for c in set(x) | set(y) if x.get(c) != y.get(c)}); no = [c for c in df if c not in TEXT_OK]
        say(len(a) == len(b) and not no, f'{f}（策略模擬帳戶）{len(b)} 筆；不同的欄位 {df}' + (f'，不准不同的 {no}' if no else '（只有說明文字）' if df else ''))
    ref = HERE + '/FAKE_OWNER_ORDERS_2026-12.csv'; mine = orders(f'{B}/{X}/state/owner/orders/owner_orders_2026-12.json')
    if os.path.exists(ref): say(list(csv.reader(open(ref, encoding='utf-8')))[1:] == mine, f'假帳戶下單表 {len(mine)} 筆：{"、".join(ORDER_COLS)}')
    else: say(False, '沒有假帳戶的基準檔')
    old = json.load(open(d + '/real_before.json')); new = real_state(); ch = [p for p in sorted(set(old) | set(new)) if old.get(p) != new.get(p)]
    print(f'正式檔 {len(old)} 個：' + ('和演練前相同' if not ch else f'有 {len(ch)} 個變了（可能是別人同時在做事，逐一查是誰改的）：{ch[:8]}')); bad += bool(ch)
    print('【通過】' if not bad else '【不通過】'); return 1 if bad else 0


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == 'check': sys.exit(check(a[1]))
    if a[:1] == ['make'] and (len(a) == 2 or len(a) == 4 and a[2] == '--tsd'): make(a[1], a[3] if len(a) == 4 else None)
    else: sys.exit(__doc__)
