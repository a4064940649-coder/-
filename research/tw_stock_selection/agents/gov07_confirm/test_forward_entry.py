#!/usr/bin/env python3
"""GOV07c 確認題　每日前推進入點　第一階段測試（只用合成資料；不讀任何真實輸入檔、不對真實資料執行引擎）。
用法：python3 -I -B test_forward_entry.py [--scratch <目錄>] [--keep]
  預設 scratch＝/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/gov07_synth/test_run（每次先清空重建）。
每項測試印一行 PASS／FAIL；最後印彙總與實測資源（合成資料上的時間與記憶體）。任何一項 FAIL 結束碼 1。
引擎的每一次執行都是另開行程跑 forward_entry.py（一個行程只准重播一次）。本檔自己不 import 引擎。
t08 會把第一層 13 個檔「複製」到 scratch 再改複本的一個位元組；原檔只讀。
與設計書 7.1、MON_DESIGN_REVIEW 第七節的對應：t01＝T1；t04、t12＝T2、T12；t02、t11＝T3；t05～t07＝T4、T14；t09＝V3 的合成版（前綴，含下市回轉歸因）；
  t03、t13＝T6 的組裝部分、T17 的合成版；t10、t16＝T9、T18 中進入點與組裝工具的部分；t14＝T15；t15＝T20 中「快照缺月報錯」。
  R1（2026-12-22，D-232）：t18 日 K 倉庫加 refs/replace、多分支、多標籤、HEAD 改指 → 拒絕（10）。
  N1～N4（2026-12-20）：t16 加 git 物件內容被改而名稱不變（fsck）；t13、t15 加快照 meta 的讀法與截止時點；t10 加 MON 核對的 13 個變體；t02 核 l1.csv 不含原始 0050 數值。
  尚未做（下一階段或需真實資料）：T5、T19（fwd_prefix）、T7／T20 其餘（版本帳、part、缺批）、T8／T13（真實資料）、T10、T11、T16（兩台機器）、T21（對照序列）。"""
import sys, os, csv, json, zlib, shutil, hashlib, argparse, subprocess, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(HERE))
import forward_entry, fwd_guard, fwd_inputs                 # noqa: E402（這三支 import 時都不載入引擎）

PY = [sys.executable, '-I', '-B']
BASE, END = '2027-01-29', '2027-08-31'
PRE = '2027-01-28'                                          # 單一檔營收模式只准非基期起始日（合成資料）；用基期前一個交易日
OUT6 = ('nav.csv', 'state.csv', 'trades.csv', 'fills.csv', 'signals.json', 'counters.json')
RESULTS, RES = [], []


def sh(*cmd, ok=None):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if ok is not None and r.returncode != ok:
        raise AssertionError(f'結束碼 {r.returncode}（預期 {ok}）：{" ".join(map(str, cmd[3:8]))} | {r.stdout[-300:]} | {r.stderr[-300:]}')
    return r


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def tree_sha(d):
    return hashlib.sha256(''.join(f'{sha(x)} {x.relative_to(d).as_posix()}\n' for x in sorted(Path(d).rglob('*')) if x.is_file()).encode()).hexdigest()


def rows(p):
    with open(p, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def jload(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


class Ctx:
    def __init__(self, scratch):
        self.S = Path(scratch); self.n = 0

    def gen(self, name, profile='full', seed=20261220):
        out = self.S / name
        sh(*PY, HERE / 'synth_gen.py', '--out', out, '--profile', profile, '--seed', seed, ok=0)
        return out

    def assemble(self, pack, end, single=False, ok=0, extra=()):
        self.n += 1; w = self.S / f'work_{self.n:02d}'
        cmd = [*PY, HERE / 'fwd_inputs.py', '--pack', pack, '--end', end, '--work', w]
        if single:
            cmd += ['--rev-single', Path(pack) / 'truth' / 'REV_FINAL.csv']
        return w, sh(*cmd, *extra, ok=ok)

    def run(self, work, end, start=BASE, mode='snapshots', ok=0, extra=()):
        self.n += 1; o = self.S / f'out_{self.n:02d}'; c = self.S / f'cache_{self.n:02d}'
        r = sh(*PY, HERE / 'forward_entry.py', '--end', end, '--inputs', work, '--out', o, '--cache', c, '--start', start, '--rev-mode', mode, *extra, ok=ok)
        if ok == 0:
            e = jload(o / 'ENV.json'); RES.append((end, start, mode, e['T'], e['N'], e['secs'], e['peak_rss_mb']))
            assert r.stdout.split()[:2] == ['written', end] and len(r.stdout.split()) == 3 and r.stdout.split()[2] == sha(o / 'nav.csv'), '終端輸出格式不符'
        else:
            assert r.stdout.startswith(f'error {ok} ') and not o.exists() and not Path(str(o) + '.tmp').exists(), r.stdout
        return o, c, r


def test(fn):
    t = time.time()
    try:
        note = fn() or ''
        RESULTS.append((fn.__name__, 'PASS', note))
    except Exception as e:                                   # noqa: BLE001
        RESULTS.append((fn.__name__, 'FAIL', f'{type(e).__name__}: {e}'))
    print(RESULTS[-1][1], RESULTS[-1][0], f'({time.time() - t:.1f}s)', RESULTS[-1][2], flush=True)


def reseal(work, repo=False, **kw):
    """測試用：竄改組好的輸入之後，把 ASSEMBLY.json 所記的雜湊改成與現況一致（用來越過「組裝後被改」的檢查，去考後面的檢查）。"""
    a = jload(work / 'ASSEMBLY.json')
    a['files'] = {str(x.relative_to(work)): sha(x) for x in sorted(work.rglob('*')) if x.is_file() and 'daily_repo' not in x.relative_to(work).parts and x.name != 'ASSEMBLY.json'}
    if repo:
        a['daily_ls_sha256'] = hashlib.sha256(fwd_inputs.git(work / 'daily_repo', 'ls-tree', 'HEAD', 'data/universe/daily/')).hexdigest()
    a.update(kw)
    (work / 'ASSEMBLY.json').write_text(json.dumps(a, ensure_ascii=False))


def same_outputs(a, b, names=OUT6):
    return [n for n in names if sha(Path(a) / n) != sha(Path(b) / n)]


def prefix_compare(pack, oa, ob, t1):
    """oa＝止日 t1 的輸出、ob＝較晚止日的輸出。回傳 (狀態, 第一個不同日, 歸因 [(代號, 復牌日)], 說明)。交易與成交紀錄以（日期、代號）比，不用欄號。"""
    na = {r['date']: r['nav'] for r in rows(oa / 'nav.csv')}; nb = {r['date']: r['nav'] for r in rows(ob / 'nav.csv')}
    assert all(d in nb for d in na), '較晚止日的輸出缺日'
    sa = {r['date']: (r['stockfrac'], r['B']) for r in rows(oa / 'state.csv')}; sb = {r['date']: (r['stockfrac'], r['B']) for r in rows(ob / 'state.csv')}
    diff = sorted(d for d in na if na[d] != nb[d] or sa[d] != sb[d])
    s_star = diff[0] if diff else None
    cut = s_star or '9999'
    key = lambda r: tuple(r[k] for k in ('code', 'sig_date', 'ent_date', 'exit_date', 'cost', 'proceeds', 'why', 'shares'))
    ta = [key(r) for r in rows(oa / 'trades.csv') if r['why'] != 'open_end' and r['exit_date'] < cut]
    tb = [key(r) for r in rows(ob / 'trades.csv') if r['why'] != 'open_end' and r['exit_date'] < cut and r['exit_date'] <= t1]
    fa = [tuple(r.values()) for r in rows(oa / 'fills.csv') if r['date'] < cut]
    fb = [tuple(r.values()) for r in rows(ob / 'fills.csv') if r['date'] < cut and r['date'] <= t1]
    if sorted(ta) != sorted(tb) or fa != fb:
        return 'FAIL', s_star, [], '第一個不同日之前的交易或成交紀錄不同'
    ia = {x['month']: x for x in jload(oa / 'signals.json')['info']}; ib = {x['month']: x for x in jload(ob / 'signals.json')['info']}
    for m, x in ia.items():
        y = ib.get(m)
        if y is None or any(x[k] != y[k] for k in ('sig_date', 'n_ma', 'n_tgt', 'targets', 'keep')):
            return 'FAIL', s_star, [], f'訊號月 {m} 不同'
    if s_star is None:
        return 'PASS', None, [], ''
    cand = [r['code'] for r in rows(oa / 'trades.csv') if r['why'] == 'delist' and r['exit_date'] == s_star]
    back = []
    for c in cand:                                           # 在 (t1, 較晚止日] 之間重新出現在日 K
        for f in sorted((Path(pack) / 'days').glob('*/daily_*.csv')):
            d = f.name[6:16]
            if d > t1 and f'\n{d}_{c},' in f.read_text(encoding='utf-8'):
                back.append((c, d)); break
    if back:
        return 'PASS_A', s_star, back, ''
    return 'FAIL', s_star, [], '第一個不同日沒有可歸因的下市回轉'


def rebuild_repo(work, mutate):
    """測試用：把組好的日 K 倉庫讀出、改動（mutate(dict 檔名→bytes)）後重建，用來繞過組裝工具的檢查、直接考進入點。"""
    repo = work / 'daily_repo'
    ls = fwd_inputs.git(repo, 'ls-tree', 'HEAD', 'data/universe/daily/').decode().strip().split('\n')
    blobs = {l.split('\t')[1].split('/')[-1]: fwd_inputs.git(repo, 'cat-file', 'blob', l.split()[2]) for l in ls}
    mutate(blobs)
    shutil.rmtree(repo); tmp = work / '_b'; tmp.mkdir()
    subprocess.run(['git', '-c', 'gc.auto=0', 'init', '-q', '--bare', '--initial-branch=main', str(repo)], check=True, env=fwd_inputs.GIT_ENV, capture_output=True)
    names = sorted(blobs)
    for n in names:
        (tmp / n).write_bytes(blobs[n])
    shas = fwd_inputs.git(repo, 'hash-object', '-w', '--stdin-paths', stdin=''.join(f'{tmp / n}\n' for n in names).encode()).decode().split()
    t = fwd_inputs.git(repo, 'mktree', stdin=''.join(f'100644 blob {s}\t{n}\n' for s, n in zip(shas, names)).encode()).decode().strip()
    for sub in ('daily', 'universe', 'data'):
        t = fwd_inputs.git(repo, 'mktree', stdin=f'040000 tree {t}\t{sub}\n'.encode()).decode().strip()
    fwd_inputs.git(repo, 'update-ref', 'refs/heads/main', fwd_inputs.git(repo, 'commit-tree', t, '-m', 'x').decode().strip())
    shutil.rmtree(tmp)
    reseal(work, repo=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--scratch', default='/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/gov07_synth/test_run')
    ap.add_argument('--keep', action='store_true')
    a = ap.parse_args()
    S = Path(a.scratch)
    if S.exists():
        shutil.rmtree(S)
    S.mkdir(parents=True)
    C = Ctx(S)
    PF = C.gen('pack_full'); PS = C.gen('pack_simple', 'simple')
    SC = jload(PF / 'truth' / 'SCENARIOS.json')
    by = {v['type']: (k, v) for k, v in SC.items() if not k.startswith('_')}
    shared = {}

    def t00_generator_deterministic():
        p2 = C.gen('pack_full_again')
        assert tree_sha(PF) == tree_sha(p2), '同 seed 重產不相同'
        p3 = C.gen('pack_full_seed2', seed=7)
        assert tree_sha(PF) != tree_sha(p3)
        shutil.rmtree(p2); shutil.rmtree(p3)
        return f'full 包 sha256 {tree_sha(PF)[:16]}、simple 包 {tree_sha(PS)[:16]}'

    def t01_import_only():
        code = ("import sys, json\nev=[]\nsys.addaudithook(lambda e,a: ev.append((e, a[0], a[1])) if e=='open' else None)\n"
                f"sys.path.insert(0, {str(AG / 's19_xq_threshold')!r})\nimport s19lib\n"
                "eng=sorted(m for m in sys.modules if m in ('s19lib','s10lib','s9lib','s8lib','s7lib','s6lib','s5lib','s4lib','s3lib','s2lib','stlib','cslib'))\n"
                "wr=[str(p) for e,p,m in ev if isinstance(m,str) and any(c in m for c in 'wax+')]\n"
                "bad=sorted(m for m in sys.modules if m.split('.')[0] in ('mtlib','benchlib','benchlib_v14','scipy','statsmodels','run_official'))\n"
                "print(json.dumps(dict(eng=eng, wr=wr, bad=bad)))\n")
        r = sh(*PY, '-c', code, ok=0); d = json.loads(r.stdout.strip().split('\n')[-1])
        assert len(d['eng']) == 12 and not d['wr'] and not d['bad'], d
        assert forward_entry.verify_first_layer(AG) == [], '13 檔 sha 與登記值不符'
        return '只 import：引擎鏈 12 個模組、不寫檔、未載入禁用模組；13 檔 sha 相符'

    def t02_end_to_end_full():
        w, _ = C.assemble(PF, END); shared['w_full'] = w
        o, c, _ = C.run(w, END); shared['o_snap'] = o; shared['c_snap'] = c
        w1, _ = C.assemble(PF, END, single=True); shared['w_full_single'] = w1
        o1, c1, _ = C.run(w1, END, start=PRE, mode='single'); shared['o_single'] = o1
        cnt = jload(o / 'counters.json'); env = jload(o / 'ENV.json')
        need = dict(blk_limup=1, blk_noopen=1, sell_defer_limdn=1, sell_defer_noopen=1, sell_partial_cap=1, blk_cap=1, n_delist=1)
        lack = [k for k, v in need.items() if cnt[k] < v]
        assert not lack, f'情境沒被觸發：{lack}'
        xi, ri = env['exright_info'], env['reduce_info']
        assert xi['n_twt49u'] > 0 and xi['n_rights_issue_fallback'] >= 1 and xi['n_prev_untraded'] >= 1 and ri['n_reduce_parvalue'] >= 1, (xi, ri)
        tr = rows(o / 'trades.csv')
        dl = by['DELIST']
        assert any(r['code'] == dl[0] and r['why'] == 'delist' and r['exit_date'] == dl[1]['gone_from'] for r in tr), '真下市情境未以 delist 出場'
        su = by['SUSPEND_RESUME']
        assert any(r['code'] == su[0] and r['why'] == 'rule' for r in tr), '暫停後復牌者在完整資料下不應被判下市'
        assert env['e50_noopen_days_from_start'] == SC['_meta']['e50_noopen'] and env['twii_missing_days'] > 0
        assert env['threads']['OMP_NUM_THREADS'] == '1' and len(env['engine_modules_loaded']) == 12
        assert env['engine_root'] == str(AG) and env['flags']['isolated'] == 1 and env['argv'][1:3] == ['--end', END] and len(env['engine_files']) == 12, 'ENV.json 未記引擎路徑或命令列'
        lt = by['REV_LATE']                                  # 遲報：快照模式訊號日看不到 → 次日賣出；單一檔模式看得到 → 續抱
        ex_snap = [r['exit_date'] for r in tr if r['code'] == lt[0]]; ex_single = [r['exit_date'] for r in rows(o1 / 'trades.csv') if r['code'] == lt[0]]
        assert ex_snap and ex_single and ex_snap[0] < ex_single[0], (ex_snap, ex_single)
        info = {x['month']: x for x in jload(o / 'signals.json')['info']}
        assert lt[0] not in info[lt[1]['late_month']]['keep'] and lt[0] in {x['month']: x for x in jload(o1 / 'signals.json')['info']}[lt[1]['late_month']]['keep']
        used = [x['month'] for x in jload(o / 'OVERRIDES.json')['rev_used']]
        assert used[:2] == ['*', '2027-01'] and used[-1] == '2027-07', used
        l1 = rows(o / 'l1.csv')
        assert len(l1) == env['T'] and l1[-1]['date'] == END and len(l1[0]) == 22
        e50c = ('E50', 'E50O', 'E50O_raw', 'E50C_raw')                     # N4：只寫雜湊前 16 碼，不寫原始數值
        assert all(len(r[k]) == 16 and all(ch in '0123456789abcdef' for ch in r[k]) for r in l1 for k in e50c), 'l1.csv 仍含 0050 含息原始數值'
        assert len({r['E50'] for r in l1}) > 10
        return f'T={env["T"]} N={env["N"]}；計數 {({k: cnt[k] for k in need})}；遲報者快照模式 {ex_snap[0]} 出場、單一檔模式 {ex_single[0]}；快照 {len(used) - 1} 個月'

    def t03_deterministic():
        w2, _ = C.assemble(PF, END)
        a1, a2 = jload(shared['w_full'] / 'ASSEMBLY.json'), jload(w2 / 'ASSEMBLY.json')
        assert a1['git_tree'] == a2['git_tree'] and a1['git_commit'] == a2['git_commit'] and a1['files'] == a2['files']
        o2, _, _ = C.run(w2, END)
        d = same_outputs(shared['o_snap'], o2, OUT6 + ('l1.csv',))
        assert not d, f'同輸入兩次執行不同：{d}'
        assert jload(o2 / 'ENV.json')['panel_sha256'] == jload(shared['o_snap'] / 'ENV.json')['panel_sha256']
        return f'組裝兩次 git tree 相同（{a1["git_tree"][:12]}）；兩次執行 7 個輸出檔（含 l1.csv）逐位元相同'

    def t04_overrides_effective():
        o = shared['o_snap']; ov = jload(o / 'OVERRIDES.json'); env = jload(o / 'ENV.json'); w = shared['w_full']
        names = [x['name'] for x in ov['overrides']]
        want = ['s19lib.S19', 's10lib.S10', 's9lib.S9', 's8lib.S8', 's7lib.S7', 's6lib.S6', 's5lib.S5', 's4lib.S4', 's3lib.S3', 's2lib.S2', 'stlib.S1', 'cslib.TMP',
                'cslib.END', 'stlib.START', 'cslib.RAW', 'cslib.TWT49U_DIR', 'cslib.REDUCE_CSV', 'cslib.REV_DEADLINE_DIR', 'cslib.E50_OFFICIAL_CSV',
                'cslib.TWII_CSV', 'stlib.REV_CSV', 'cslib.E50_CSV', 'cslib.PEAD', 'cslib.DISP_CSV', 's4lib.STOCK_LIST']
        assert names[:25] == want and set(names[25:]) == {'stlib.REV_CSV'} and len(names) == 25 + 7, names
        d = {x['name']: x for x in ov['overrides'][:25]}
        assert d['cslib.END']['old'].startswith('2026-10-22') and d['stlib.START']['old'].startswith('2015-07-01')
        assert len({d[n]['old'] for n in want[:12]}) == 1 and len({d[n]['new'] for n in want[:12]}) == 1, '12 個快取屬性不是同一目錄'
        assert all(d[n]['new'].startswith(str(w) + '/') for n in want[14:]) and env['panel_last'] == END
        assert all('_not_read_by_E0' in d[n]['new'] and not Path(d[n]['new']).exists() for n in want[21:]), '4 個不用的外部路徑沒有指到不存在的路徑'
        nav = rows(o / 'nav.csv')
        assert nav[0]['date'] == BASE and nav[-1]['date'] == END
        assert sorted(p.name for p in shared['c_snap'].iterdir()) == ['e50_ohlc.csv', 'innov.npz', 'panel_cs.npz'], '快取目錄內容不符（不得有位元組碼目錄）'
        t1 = '2027-04-16'                                    # 止日覆寫：輸入組到 08-31、止日設 04-16（新代號 04-20 才上市），與「輸入只組到 04-16」相同
        oa, _, _ = C.run(shared['w_full_single'], t1, start=PRE, mode='single')
        wb, _ = C.assemble(PF, t1, single=True); ob, _, _ = C.run(wb, t1, start=PRE, mode='single')
        df = same_outputs(oa, ob, ('nav.csv', 'state.csv', 'trades.csv', 'fills.csv', 'counters.json'))
        assert not df, f'止日覆寫與截斷輸入的結果不同：{df}'
        ea, eb = jload(oa / 'ENV.json'), jload(ob / 'ENV.json')
        assert ea['panel_last'] == t1 and ea['T'] == eb['T'] and ea['N'] == eb['N'] + 1, (ea['N'], eb['N'])
        return f'25 項覆寫（12 快取同一目錄、止日、起始日、7 路徑、4 毒化路徑）全部記錄且生效；止日 {t1} 覆寫＝截斷輸入（欄數 {ea["N"]} 對 {eb["N"]}，結果相同）'

    def t05_start_override():
        w = shared['w_full']
        o2, _, _ = C.run(w, END, start='2025-07-01'); shared['o_start2025'] = o2
        o3, _, _ = C.run(w, END, start='2026-06-01')
        s1, s2, s3 = (jload(x / 'signals.json') for x in (shared['o_snap'], o2, o3))
        assert s1 == s2 == s3, '訊號隨起始日改變'
        assert jload(shared['o_snap'] / 'ENV.json')['panel_sha256'] == jload(o2 / 'ENV.json')['panel_sha256'], '面板隨起始日改變'
        assert sha(shared['o_snap'] / 'l1.csv') == sha(o2 / 'l1.csv') == sha(o3 / 'l1.csv'), '中間量雜湊隨起始日改變'
        n2 = rows(o2 / 'nav.csv'); n1 = rows(shared['o_snap'] / 'nav.csv')
        assert n2[0] == dict(date='2025-07-01', nav='1000000.0') and n1[0] == dict(date=BASE, nav='1000000.0')
        tr = rows(shared['o_snap'] / 'trades.csv')
        assert tr and min(r['sig_date'] for r in tr) > BASE, '帶入了起始日前的訊號'
        assert any(r['sig_date'] < BASE < r['exit_date'] for r in rows(o2 / 'trades.csv')), '對照組（2025 起算）應有跨基期的持股'
        return f'三個起始日的訊號矩陣雜湊、名單、面板雜湊、逐日中間量雜湊相同（{len(s1["info"])} 個訊號月）；基期起算的帳戶沒有起始日前選出的持股'

    def t06_all_cash_start_and_first_day_0050():
        w, _ = C.assemble(PF, '2027-02-01')
        o, _, _ = C.run(w, '2027-02-01')                    # 第一次可執行的止日（基期次一交易日）；沒有任何交易
        nav = rows(o / 'nav.csv'); st = rows(o / 'state.csv'); cnt = jload(o / 'counters.json')
        assert [r['date'] for r in nav] == [BASE, '2027-02-01'] and nav[0]['nav'] == '1000000.0'
        assert st[0]['B'] == '300000.00000000006' and st[0]['stockfrac'] == 'nan' and st[1]['stockfrac'] == '0.0'
        assert cnt['e50_orders'] == 1 and cnt['n_buy'] == 0 and not rows(o / 'fills.csv')
        assert (o / 'trades.csv').read_text() == forward_entry.TRADE_COLS + '\n', '空交易表欄名不符'
        assert (shared['o_snap'] / 'trades.csv').read_text().split('\n')[0] == forward_entry.TRADE_COLS, '非空交易表欄名與固定欄名不同'
        r = next(x for x in rows(PF / 'days' / '2027-02-01' / 'daily_2027-02-01.csv') if x['stock_id'] == '0050')
        po, pc = float(r['open']), float(r['close'])
        fee = max(20.0, 1e6 * 0.001425 * 0.28); sl = 0.5 * (0.01 if po < 50 else 0.05) / po
        want = (1e6 - fee) / (1 + sl) * pc / po             # 全部現金開盤買 0050，收盤估值
        got = float(nav[1]['nav'])
        assert abs(got / want - 1) < 1e-12, (got, want)
        assert rows(shared['o_snap'] / 'nav.csv')[1] == nav[1], '止日 2027-02-01 與完整重播在該日不同'
        first = rows(shared['o_snap'] / 'fills.csv')[0]['date']
        assert first == by['EXDIV_HELD'][1]['entry'] == '2027-02-15', '第一筆個股成交不在第一個前推訊號的成交日'
        return f'基期日淨值 100 萬、B＝300000.00000000006、無持股；次日全部現金開盤買 0050（與手算值相對差 {abs(got / want - 1):.1e}）；空交易表可輸出；第一筆個股成交 {first}'

    def t07_refusals():
        w = shared['w_full']
        for end, start, code in ((BASE, BASE, 2), ('2027-01-28', BASE, 2), (END, '2027-01-30', 5), ('2027-02-06', BASE, 4)):
            C.run(w, end, start=start, ok=code)
        r = sh(*PY, HERE / 'forward_entry.py', '--end', END, '--inputs', w, '--out', shared['o_snap'], '--cache', S / 'cache_x', ok=2)
        assert 'dir_exists' in r.stdout and not (S / 'cache_x').exists()
        w2 = S / 'work_tamper_cal'; shutil.copytree(w, w2)
        (w2 / 'calendar.csv').write_text((w2 / 'calendar.csv').read_text().replace('2027-02-01\n', '2027-02-01\n2027-02-02\n')); reseal(w2)
        o, c, r = C.run(w2, END, ok=4); assert 'calendar_mismatch' in r.stdout
        w3 = S / 'work_tamper_e50'; shutil.copytree(w, w3)
        (w3 / 'etf_0050_tr.csv').write_text('\n'.join(x for x in (w3 / 'etf_0050_tr.csv').read_text().split('\n') if not x.startswith('2027-03-17,'))); reseal(w3)
        o, c, r = C.run(w3, END, ok=6); assert 'e50_series_missing' in r.stdout
        shutil.rmtree(w2); shutil.rmtree(w3)
        forward_entry._RAN.append('x')                      # 同一行程第二次重播
        try:
            forward_entry.run(argparse.Namespace(end=END, start=BASE, inputs=str(w), out=str(S / 'no'), cache=str(S / 'no_c'), engine_root=None, rev_mode='snapshots'))
            raise AssertionError('第二次重播未被拒絕')
        except forward_entry.Refuse as e:
            assert e.code == 2 and e.name == 'second_replay_in_process'
        finally:
            forward_entry._RAN.clear()
        return '止日＝基期、止日早於基期（2）；起始日非交易日（5）；止日非交易日、日曆多一天（4）；0050 序列缺一日（6）；輸出目錄已存在、同行程第二次重播（2）——全部拒絕且不留輸出'

    def t08_first_layer_sha_and_bytecode():
        import importlib.util, importlib._bootstrap_external as be
        eng = S / 'engine_copy'
        for _, rel, _ in forward_entry.FIRST_LAYER:
            (eng / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(AG / rel, eng / rel)
        o, c, _ = C.run(shared['w_full'], END, extra=('--engine-root', eng))
        assert not same_outputs(shared['o_snap'], o), '引擎複本的結果與原位置不同'
        assert jload(o / 'ENV.json')['engine_root'] == str(eng.resolve())
        # M1：13 檔原樣（sha 相符），另放一個由改過的 s10lib 編出、檔頭時間與大小對得上的 .pyc（滑價改 0）→ 必須不起作用
        src = eng / 's10_exit_details' / 's10lib.py'; txt = src.read_text(encoding='utf-8'); old = "xs = cost['xslip'] * cm"
        assert txt.count(old) == 1
        code = compile(txt.replace(old, 'xs = 0.0 * cm'), str(src), 'exec'); st_ = src.stat()
        pyc = Path(importlib.util.cache_from_source(str(src))); pyc.parent.mkdir(exist_ok=True)
        pyc.write_bytes(be._code_to_timestamp_pyc(code, int(st_.st_mtime), st_.st_size))
        assert forward_entry.verify_first_layer(eng) == []
        chk = sh(sys.executable, '-I', '-c', f"import sys; sys.path.insert(0, {str(src.parent)!r}); sys.path.insert(0, {str(eng / 's9_signal_timing')!r})\n"
                 "import importlib.util as u; s = u.find_spec('s10lib'); print(s.cached)")
        o2, c2, _ = C.run(shared['w_full'], END, extra=('--engine-root', eng))
        assert not same_outputs(shared['o_snap'], o2), '投毒的位元組碼改變了結果'
        assert sorted(p.name for p in c2.iterdir()) == ['e50_ohlc.csv', 'innov.npz', 'panel_cs.npz']
        pyc.unlink()
        (eng / 's4_e3_purity' / 'csv.py').write_text('raise SystemExit(0)\n')      # 引擎目錄內與標準庫同名的檔
        o, c, r = C.run(shared['w_full'], END, ok=3, extra=('--engine-root', eng)); assert 'engine_dir_shadows_module' in r.stdout and not c.exists()
        (eng / 's4_e3_purity' / 'csv.py').unlink()
        f = eng / 's2_surge_strict_details' / 's2lib.py'
        f.write_bytes(f.read_bytes() + b'\n')                # 複本多一個位元組
        o, c, r = C.run(shared['w_full'], END, ok=3, extra=('--engine-root', eng))
        assert 'first_layer_sha_mismatch' in r.stdout and 's2lib.py' in r.stdout and not c.exists()
        (eng / 'official_nav' / 'run_official.py').unlink()
        assert sorted(forward_entry.verify_first_layer(eng)) == ['official_nav/run_official.py', 's2_surge_strict_details/s2lib.py']
        tab = (('0' * 64,) + forward_entry.FIRST_LAYER[1][1:],) + forward_entry.FIRST_LAYER[2:]
        assert forward_entry.verify_first_layer(AG, tab) == ['s19_xq_threshold/s19lib.py']
        shutil.rmtree(eng)
        return ('引擎複本（13 檔相符）結果與原位置逐位元相同；旁邊放投毒的 .pyc（滑價改 0）→ 結果仍逐位元相同（位元組碼不被讀）；'
                '引擎目錄多一個 csv.py、複本改一個位元組或缺檔 → 拒絕（結束碼 3），未建立快取與輸出')

    def t09_prefix():
        notes = []
        su, rd, m = by['SUSPEND_RESUME'], by['REDUCE_RESUME'], SC['_meta']
        assert m['sig_F1'] == '2027-02-12' and su[1]['absent_from'] <= '2027-03-03' <= su[1]['absent_to'] and rd[1]['absent_from'] <= '2027-03-24' < rd[1]['resume']
        cases = (('2027-02-12', 'PASS', None, '訊號日'), ('2027-02-15', 'PASS', None, '成交日'), ('2027-02-24', 'PASS', None, ''),
                 ('2027-03-03', 'PASS_A', su, '持股缺席中'), ('2027-03-19', 'PASS', None, ''), ('2027-03-24', 'PASS_A', rd, '持股缺席中'),
                 ('2027-04-20', 'PASS', None, '新代號上市日'), ('2027-06-30', 'PASS', None, ''))
        n = 0
        for mode, single, full, st0 in (('snapshots', False, shared['o_snap'], BASE), ('single', True, shared['o_single'], PRE)):
            for t1, want, sc, _ in cases:
                w, _r = C.assemble(PF, t1, single=single); o, _c, _r = C.run(w, t1, start=st0, mode=mode)
                stt, s_star, back, why = prefix_compare(PF, o, full, t1); n += 1
                assert stt == want, f'{mode} {t1}: {stt}（預期 {want}）{why}'
                if want == 'PASS_A':
                    assert [b[0] for b in back] == [sc[0]] and s_star == sc[1]['absent_from'] and back[0][1] == sc[1]['resume'], (back, s_star)
                    notes.append(f'{mode} 止日 {t1}：第一個不同日 {s_star}＝{sc[0]} 被判下市（{back[0][1]} 復牌）')
                    shared[f'prefix_{mode}_{t1}'] = (o, s_star)
        o, s_star = shared['prefix_single_2027-03-03']       # 設計書 3.4「缺席當日的淨值相同」：實測缺席當日就不同
        na = {r['date']: r['nav'] for r in rows(o / 'nav.csv')}; nb = {r['date']: r['nav'] for r in rows(shared['o_single'] / 'nav.csv')}
        assert na[s_star] != nb[s_star]
        return f'{n} 組（8 個止日 × 兩種營收模式）：' + '；'.join(notes[:2]) + '；其餘止日（含訊號日、成交日、新代號上市日）前綴逐位元相同'

    def t10_ast_guard():
        src = (HERE / 'forward_entry.py').read_text(encoding='utf-8'); tool = (HERE / 'fwd_inputs.py').read_text(encoding='utf-8')
        for f in ('forward_entry.py', 'fwd_inputs.py', 'indep_account.py', 'fwd_archive.py', 'fwd_events.py', 'fwd_revenue.py', 'fwd_prefix.py'):
            if (HERE / f).is_file():
                v = fwd_guard.check_source((HERE / f).read_text(encoding='utf-8'), f)
                assert not v, (f, v)
        a1, a2 = '    Sg = s10lib.make_signal_s10(', '    # ---- 輸出（只搬運'
        assert src.count(a1) == 1 and src.count(a2) == 1
        pre = ['import scipy.stats', 'import mtlib', 'from benchlib_v14 import b_0050', 'import run_official', 'import importlib', 'import numpy as n2',
               'from numpy import mean', 'import ctypes', 'from stlib import monthly_excess_t', 'import statistics', 'from s19lib import stlib as zz',
               'from s19lib import rev_std', 'import multiprocessing', 'import s10lib as eng', 'import socket']
        mid = ["f = getattr(stlib, 'ca' + 'gr')", "setattr(cslib, 'END', END)", "exec('pass')", "eval('1')", "__import__('mtlib')", 'z = P.__dict__',
               "delattr(cslib, 'END')", 'z = sys.modules.__class__', 'x = stlib.cagr', 'psr = 1', 'q = stlib.monthly_excess_t', 'q = cslib.tstat', 'q = s5lib.beta_alpha',
               'thr = 2.449998', 'thr = 2.45', 's10lib.simulate_s10 = print', 'cslib.tick = print', 'stlib.FEE = 0.0', "COSTS['strict'] = {}", 'cslib.ODD_DATE = END',
               "cslib._REV_DL_CACHE['ext'] = {}", 's10lib.TAX = 0.0', 'zz = stlib', 'print(stlib)', 'y = s2lib.rev_tables', 'cslib = 1', 's2lib.rev_tables(1)',
               's19lib.script_universe(1, 2)', 's10lib.variant_S(1, 2)', 's19lib.b11_rows(P, [])', 'y = np.array', 'y = pd.Series', 'zz = np', 'y = np.linalg',
               'y = P.E50.mean()', 'y = sum([1])', 'y = P.R.cumsum', 'y = np.nanmean',
               # MON 預審 5.1 的漏網寫法
               "COSTS['strict']['xslip'] = 0.0", "COSTS['strict'].update(xslip=0.0)", "c0 = COSTS['strict']", "sys.modules['s10lib'].TAX = 0.0", "m9 = sys.modules['cslib']",
               'P.AMT = P.AMT * 100.0', 'P.MK[:] = 1', 'U[:] = True', 'S.iloc[-1] = 0.0', 'avA[S.index[-1]] = 0', "GUARD['on'] = False", "GUARD['viol'].clear()",
               "stlib.START = pd.Timestamp('2026-01-05')", 'f2 = s10lib.simulate_s10', "os.posix_spawn('/bin/true', ['/bin/true'], {})",
               "os.link(str(INP / 'calendar.csv'), str(CACHE / 'x'))", "os.execv('/bin/true', ['/bin/true'])", 'P.E50 = P.E50O', 'Sg0 = dict(S=S, av=avA)',
               'S2 = S.fillna(0.0)', 'q = U', 'P.MK.fill(1)', "subprocess.run(['git', 'fetch'])", 'x = os.system', 'q = P.H',
               # MON 核對 M1～M9 的 13 個新變體（N3；B02 為稽核掛鉤情境，不在此列）
               '_audit.__closure__[0].cell_contents.clear()', 'np.maximum(P.AMT, 1e18, out=P.AMT)', 'np.ascontiguousarray(P.AMT).fill(1e18)', 'P.AMT.fill(1e18)',
               'P.AMT.__setitem__(slice(None), 1e18)', "Sg['sig'].fill(False)", 'e9 = [float(v) for v in P.E50]', 'cslib.END = END', 'U.fill(True)', 'S.values.fill(0.0)',
               # 同類的延伸寫法
               'q = np.ascontiguousarray(P.E50)', 'q = float(P.E50O_raw[3])', 'q = list(P.E50C_raw)', 'import math', 'q = _audit.__code__', 'q = U.__and__(U)',
               "subprocess.run(['git', '-c', 'gc.auto=0', '-C', str(REPO), 'fsck', '--full', '--strict', '--no-dangling', '--no-progress'])"]
        post = ['q = pd.read_csv(INP)', 'q = s19lib.rev_std(P)', 'q = np.isfinite(P.E50)', 'q = nav', 'xs = [float(a_) for a_ in P.E50]', 'acc = 1.0 + 2.0',
                "Sg['sig'][:] = False", 'y = nav.to_numpy().mean()', 'z = -1', 'q = st["B"]', 'f2 = s10lib.simulate_s10', 'w("x", "a" + "b")',
                "r2 = s10lib.simulate_s10(P, Sg, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS['strict'], capital=1e6)",
                'import math\n    tot9 = math.fsum(float(v) for v in nav.to_numpy())', "w('extra.csv', ''.join(f'{float(a)!r},{float(b)!r}\\n' for a, b in zip(nav.to_numpy(), P.E50)))",
                'r9 = [float(a).__truediv__(float(b)) for a, b in zip(nav.to_numpy(), nav.to_numpy())]']
        n = 0
        for m in pre:
            v = fwd_guard.check_source(m + '\n' + src); assert v, f'沒抓到：{m}'; n += 1
        for m in mid:
            v = fwd_guard.check_source(src.replace(a1, '    ' + m + '\n' + a1)); assert v, f'沒抓到：{m}'; n += 1
        for m in post:
            if m == 'q = st["B"]':
                continue                                     # 讀取列舉的鍵本身是允許的（用來寫檔）
            v = fwd_guard.check_source(src.replace(a2, '    ' + m + '\n' + a2)); assert v, f'模擬後沒抓到：{m}'; n += 1
        for old, new in (('sat_w=0.7', 'sat_w=0.6'), ("sizing='W10'", "sizing='W7'"), ('lock=False', 'lock=True'), ('capital=1e6)', 'capital=2e6)'),
                         ("cost=COSTS['strict'], capital", "cost=COSTS['light'], capital"), ('shift=0)', 'shift=1)'), ('simulate_s10(P, Sg, U,', 'simulate_s10(P, Sg, U | U,'),
                         ('capital=1e6)', 'capital=1e6, trail=0.15)'), ('nav, lg, st = s10lib', 'res = s10lib')):
            assert src.count(old) == 1, old
            v = fwd_guard.check_source(src.replace(old, new)); assert v, (old, v); n += 1
        a3 = "    pack, work = Path(pack), Path(work)\n"
        assert tool.count(a3) == 1
        for m in ("    subprocess.run(['sh', '-c', 'x'])\n", '    x = subprocess\n', "    subprocess.Popen(['git'])\n", '    subprocess.run(cmd)\n', '    import numpy\n', '    import s19lib\n'):
            v = fwd_guard.check_source(tool.replace(a3, a3 + m)); assert v, (m, v); n += 1
        sh(*PY, HERE / 'fwd_guard.py', HERE / 'forward_entry.py', HERE / 'fwd_inputs.py', ok=0)
        return (f'進入點與各工具通過白名單檢查；{n} 個故意違規的變體全部被抓到（含 MON 預審 24 個與 MON 核對 13 個所列寫法）。'
                '這是語法層檢查，**不表示沒有漏網寫法**：仍可能有未列舉的繞過寫法；真正的防線是雜湊鎖加逐行審')

    def t11_independent_account():
        notes = []
        for start, single, mode in ((BASE, False, 'snapshots'), ('2026-09-01', True, 'single')):
            w, _ = C.assemble(PS, END, single=single)
            o, _, _ = C.run(w, END, start=start, mode=mode)
            out = S / f'indep_{start}.csv'
            sh(*PY, HERE / 'indep_account.py', '--pack', PS, '--signals', o / 'signals.json', '--start', start, '--end', END, '--out', out, ok=0)
            a_, b_ = rows(o / 'nav.csv'), rows(out)
            assert [r['date'] for r in a_] == [r['date'] for r in b_]
            rel = max(abs(float(x['nav']) / float(y['nav']) - 1) for x, y in zip(a_, b_))
            assert rel < 1e-12, f'起始日 {start}：最大相對差 {rel}'
            te = sorted((r['code'], r['ent_date'], r['exit_date'], r['shares']) for r in rows(o / 'trades.csv') if r['why'] != 'open_end')
            ti = sorted((r['code'], r['ent_date'], r['exit_date'], r['shares']) for r in rows(out.with_suffix('.trades.csv')))
            assert te == ti and len(te) >= 5, (len(te), len(ti))
            cnt = jload(o / 'counters.json')
            if start == BASE:
                assert cnt['rb_down'] >= 1, '底倉下修情境沒有被觸發'
            notes.append(f'起始日 {start}：{len(a_)} 日、已出場 {len(te)} 筆逐筆相同、淨值最大相對差 {rel:.1e}（rb_down={cnt["rb_down"]}、rb_up={cnt["rb_up"]}）')
        return '；'.join(notes)

    def t12_guard_hook_runtime():
        w, c = shared['w_full'], shared['c_snap']; out = S / 'out_hook'; au = forward_entry._audit
        forward_entry.guard_on(w, c, S / 'out_hook.tmp', AG, out)      # 上膛後不能解除；本測試行程沒有把 _audit 掛進直譯器，所以只影響下面的直接呼叫
        ok = [('open', (str(w / 'calendar.csv'), 'r', 0)), ('open', (str(AG / 's19_xq_threshold' / 's19lib.py'), 'rb', 0)), ('open', (str(c / 'panel_cs.npz'), 'wb', 0)),
              ('open', (str(HERE / 'forward_entry.py'), 'rb', 0)), ('open', (os.__file__, 'r', 0)), ('open', (os.devnull, 'w', 0)),
              ('os.listdir', (str(AG / 's19_xq_threshold'),)), ('os.scandir', (str(w / 'rev_snap'),)), ('os.mkdir', (str(S / 'out_hook.tmp'), 0o777, -1)),
              ('os.rename', (str(S / 'out_hook.tmp'), str(out), -1, -1)),
              ('subprocess.Popen', ('git', ['git', '-C', str(w / 'daily_repo'), 'ls-tree', 'HEAD', 'data/universe/daily/'], None, None)),
              ('os.posix_spawn', ('/usr/bin/git', ['git'], {}))]
        bad = [('open', (str(HERE / 'forward' / 'bench' / '2027-02-01' / 'b0050_nav.csv'), 'r', 0)), ('open', (forward_entry.ORIGINALS['REV_CSV'], 'r', 0)),
               ('open', (forward_entry.ORIGINALS['TWII_CSV'], 'r', 0)), ('open', (str(AG / 'official_nav' / 'out' / 'res_official.json'), 'r', 0)),
               ('open', (str(AG / 's1_shortterm_leaderboard' / 'PREREG.json'), 'r', 0)), ('open', (str(w / 'x.csv'), 'w', 0)), ('open', (str(HERE / 'x.csv'), 'w', 0)),
               ('open', (str(w / 'calendar.csv'), None, os.O_WRONLY)), ('open', (str(S / 'pack_full' / 'PACK.json'), 'r', 0)),
               ('open', (str(AG / 's10_exit_details' / '__pycache__' / 's10lib.cpython-313.pyc'), 'rb', 0)),
               ('os.listdir', (str(HERE / 'forward' / 'bench'),)), ('os.listdir', (str(AG),)), ('os.mkdir', (str(HERE / 'zz'), 0o777, -1)),
               ('os.rename', (str(w / 'calendar.csv'), str(w / 'c2.csv'), -1, -1)), ('os.rename', (str(c / 'a'), str(HERE / 'a'), -1, -1)),
               ('os.remove', (str(w / 'calendar.csv'), -1)), ('os.link', (str(S / 'pack_full' / 'PACK.json'), str(c / 'hl'), -1, -1)),
               ('os.symlink', ('/etc/passwd', str(c / 'sl'), -1)), ('os.posix_spawn', ('/bin/true', ['/bin/true'], {})), ('os.system', ('true',)),
               ('os.exec', ('/bin/true', ['/bin/true'], None)), ('os.fork', ()), ('socket.connect', (None, ('127.0.0.1', 80))),
               ('subprocess.Popen', ('git', ['git', '-C', forward_entry.ORIGINALS['RAW'], 'ls-tree', 'HEAD'], None, None)),
               ('subprocess.Popen', ('python3', ['python3', '-c', 'pass'], None, None)), ('subprocess.Popen', ('git', ['git', '-C', str(w / 'daily_repo'), 'fetch'], None, None))]
        for ev, x in ok:
            au(ev, x)
        nb = 0
        for ev, x in bad:
            try:
                au(ev, x); raise AssertionError(f'未擋下 {ev} {x}')
            except PermissionError:
                nb += 1
        assert len(forward_entry.GUARD['viol']) == nb
        forward_entry.GUARD['on'] = False                    # 沒有可以關掉的開關：改鏡像字典不影響守門
        try:
            au('open', (forward_entry.ORIGINALS['REV_CSV'], 'r', 0)); raise AssertionError('守門被關掉了')
        except PermissionError:
            pass
        try:
            forward_entry.guard_on(S, S, S, AG); raise AssertionError('守門可以重新設定')
        except PermissionError:
            pass
        return (f'守門掛鉤：允許 {len(ok)} 種；擋下 {nb} 種（對照序列目錄、原始營收檔、agents 其他檔、引擎的 __pycache__、輸入目錄寫檔、列外部目錄、改名、刪除、'
                '硬連結、符號連結、另起行程、fork、連網、別的倉庫）；改鏡像字典關不掉、不能重新上膛')

    def t13_assembler_blob_list_and_tamper():
        src = S / 'src_repo'; p2 = S / 'pack_bloblist'
        shutil.copytree(PF, p2)
        subprocess.run(['git', '-c', 'gc.auto=0', 'init', '-q', '--bare', str(src)], check=True, env=fwd_inputs.GIT_ENV, capture_output=True)
        files = sorted((p2 / '_init' / 'daily').glob('*.csv'))
        shas = fwd_inputs.git(src, 'hash-object', '-w', '--stdin-paths', stdin=('\n'.join(map(str, files)) + '\n').encode()).decode().split()
        (p2 / '_init' / 'daily_blobs.csv').write_text('name,blob_sha\n' + ''.join(f'{f.name},{s}\n' for f, s in zip(files, shas)))
        shutil.rmtree(p2 / '_init' / 'daily')

        def remanifest(d):
            fs = sorted(x for x in d.rglob('*') if x.is_file() and x.name != 'MANIFEST.sha256')
            (d / 'MANIFEST.sha256').write_text(''.join(f'{sha(x)}  {x.relative_to(d).as_posix()}\n' for x in fs))
        remanifest(p2 / '_init')
        ex = ('--init-repo', src)
        w, _ = C.assemble(p2, END, single=True, extra=ex)
        assert jload(w / 'ASSEMBLY.json')['git_tree'] == jload(shared['w_full'] / 'ASSEMBLY.json')['git_tree'], 'blob 清單模式的 tree sha 不同'
        _, r = C.assemble(p2, END, ok=2); assert 'init-repo' in r.stdout
        f = p2 / 'days' / '2027-03-02' / 'daily_2027-03-02.csv'; b = f.read_bytes(); f.write_bytes(b.replace(b'.50,', b'.55,', 1))
        _, r = C.assemble(p2, END, ok=2, extra=ex); assert 'sha256 不符' in r.stdout
        f.write_bytes(b); (p2 / 'days' / '2027-03-02' / 'extra.csv').write_text('x\n')
        _, r = C.assemble(p2, END, ok=2, extra=ex); assert 'MANIFEST 與目錄內容不符' in r.stdout
        (p2 / 'days' / '2027-03-02' / 'extra.csv').unlink()
        f.write_bytes(b.replace(b'2027-03-02,0050,', b'2027-03-01,0050,')); remanifest(f.parent)       # 檔內日期與檔名不同（重算 MANIFEST 後仍須被擋）
        _, r = C.assemble(p2, END, ok=2, extra=ex); assert '檔內日期' in r.stdout
        f.write_bytes(b'\n'.join(x for x in b.split(b'\n') if b',0050,' not in x)); remanifest(f.parent)   # 沒有 0050 一列
        _, r = C.assemble(p2, END, ok=2, extra=ex); assert '0050' in r.stdout
        f.write_bytes(b'\x00\x01garbage'); remanifest(f.parent)
        _, r = C.assemble(p2, END, ok=2, extra=ex); assert '欄名不符' in r.stdout or 'UTF-8' in r.stdout
        f.write_bytes(b); remanifest(f.parent)
        bl = (p2 / '_init' / 'daily_blobs.csv').read_text()
        (p2 / '_init' / 'daily_blobs.csv').write_text('\n'.join(x for x in bl.split('\n') if not x.startswith('2026-05-12'))); remanifest(p2 / '_init')   # 基準日 K 中間缺一天
        _, r = C.assemble(p2, END, ok=2, extra=ex); assert '交易日曆不符' in r.stdout
        (p2 / '_init' / 'daily_blobs.csv').write_text(bl); remanifest(p2 / '_init')
        shutil.rmtree(p2 / 'days' / '2027-03-04')
        _, r = C.assemble(p2, END, ok=2, extra=ex); assert '缺每日包' in r.stdout
        w2, _ = C.assemble(p2, '2027-03-03', single=True, extra=ex)
        r = sh(*PY, HERE / 'fwd_inputs.py', '--pack', PF, '--end', END, '--work', w2); assert r.returncode == 2 and '已存在' in r.stdout
        # M4：止日早於基準包止日（歷史重播的型態）——full 包（基準包內有晚於止日的事件列）要能組裝並執行
        for e in ('2026-10-22', '2026-06-30'):
            w4, _ = C.assemble(PF, e, single=True); o4, _c, _r = C.run(w4, e, start='2025-07-01', mode='single')
            a4 = jload(w4 / 'ASSEMBLY.json'); assert a4['daily_last'] == e and a4['n_packs'] == 1 and not a4['rev_snapshots']
            assert all(x[:10] <= e for x in (w4 / 'etf_0050_tr.csv').read_text().split('\n')[1:] if x)
        # 每日包內事件日不是該包日期 → 拒絕；同一營收月快照出現在兩個每日包 → 拒絕（M9）
        p3 = S / 'pack_m9'; shutil.copytree(PF, p3)
        d1 = p3 / 'days' / '2027-02-12'; d2 = p3 / 'days' / '2027-02-15'
        shutil.copyfile(d1 / 'rev_snap_2027-01.csv', d2 / 'rev_snap_2027-01.csv'); remanifest(d2)
        _, r = C.assemble(p3, END, ok=2); assert '兩個每日包' in r.stdout
        (d2 / 'rev_snap_2027-01.csv').unlink(); remanifest(d2)
        for key, val in (('read', 'B'), ('cutoff_utc', '2027-02-13T14:00:00Z'), ('receipt_deadline_utc', '2027-02-13T02:00:00Z'), ('snapshot_sha256', '0' * 64)):   # N2
            mf = d1 / 'rev_snap_2027-01.meta.json'; mb = mf.read_bytes(); mt = jload(mf); mt[key] = val; mf.write_text(json.dumps(mt)); remanifest(d1)
            _, r = C.assemble(p3, END, ok=2); assert 'meta' in r.stdout and key in r.stdout, (key, r.stdout)
            mf.write_bytes(mb); remanifest(d1)
        (d1 / 'rev_snap_2027-01.meta.json').unlink(); remanifest(d1)
        _, r = C.assemble(p3, END, ok=2); assert '缺 meta' in r.stdout
        shutil.rmtree(p3); shutil.copytree(PF, p3)
        ev = sorted(p3.glob('days/*/twt49u_*.csv'))[0]; ev.write_text(ev.read_text().replace(ev.name[7:17] + ',', '2027-01-04,')); remanifest(ev.parent)
        _, r = C.assemble(p3, END, ok=2); assert '事件日不在' in r.stdout
        shutil.rmtree(p3)
        shutil.rmtree(p2); shutil.rmtree(src)
        return 'blob 清單＋來源倉庫（git cat-file）組出的 tree sha 與檔案模式相同；改一個位元組、多一個檔、檔內日期不符、缺 0050 列、壞檔、基準缺一日、缺每日包、工作目錄已存在、每日包事件日不符、同月快照重複、快照 meta 的讀法／截止時點／收件期限／快照雜湊不符或缺 meta——全部拒絕；止日早於基準包止日（2026-10-22、2026-06-30）可組裝並執行'

    def t14_entry_blocks_bad_daily():
        base = shared['w_full']; out = []
        good = {}

        def m_corrupt(b):                                    # 引擎的 try/except 會靜默略過壞檔 → 進入點須以日曆核對擋下
            good.update(b); b['2027-03-02.csv'] = b'\x00\x01garbage'

        def m_missing(b):
            del b['2026-05-12.csv']

        def m_wrongdate(b):                                  # 檔名 03-03、檔內全是 03-02 的列
            b['2027-03-03.csv'] = b['2027-03-02.csv']

        def m_halfday_last(b):                               # 止日那一檔只有欄名
            b['2027-08-31.csv'] = b['2027-08-31.csv'].split(b'\n')[0] + b'\n'
        for name, fn in (('壞檔', m_corrupt), ('中間缺一天', m_missing), ('檔名與檔內日期不同', m_wrongdate), ('止日檔只有欄名', m_halfday_last)):
            w = S / 'work_baddaily'
            shutil.copytree(base, w); rebuild_repo(w, fn)
            C.n += 1; o = S / f'out_{C.n:02d}'
            r = sh(*PY, HERE / 'forward_entry.py', '--end', END, '--inputs', w, '--out', o, '--cache', S / f'cache_{C.n:02d}')
            assert r.returncode in (4, 9) and r.stdout.startswith(f'error {r.returncode} ') and not o.exists(), (name, r.returncode, r.stdout)
            shutil.rmtree(w); out.append(f'{name}（{r.returncode}）')
        return '繞過組裝工具直接改日 K 倉庫：' + '、'.join(out) + '——都不產生輸出（4＝進入點日曆核對擋下；9＝引擎自己丟例外）'

    def t15_snapshot_rules():
        base = shared['w_full']; out = []

        def case(name, fn, expect):
            w = S / 'work_snap'
            shutil.copytree(base, w); fn(w); reseal(w)
            o, c, r = C.run(w, END, ok=2); assert expect in r.stdout, (name, r.stdout)
            shutil.rmtree(w); out.append(name)

        def meta_resha(w):                                  # 快照內容改了但 meta 的雜湊同步改（越過 N2 的雜湊核對，去考後面的月份檢查）
            mf = w / 'rev_snap' / 'rev_snap_2027-03.meta.json'; mt = jload(mf); mt['snapshot_sha256'] = sha(w / 'rev_snap' / 'rev_snap_2027-03.csv')
            mf.write_text(json.dumps(mt))

        def no_month_rows(w):
            f = w / 'rev_snap' / 'rev_snap_2027-03.csv'
            f.write_text('\n'.join(x for x in f.read_text().split('\n') if not x.startswith('2027-03-01,'))); meta_resha(w)

        def later_month_rows(w):
            f = w / 'rev_snap' / 'rev_snap_2027-03.csv'
            f.write_text(f.read_text() + '2027-04-01,sii,1108,合成1108,1000.0\n'); meta_resha(w)

        def drop_snapshot(w):
            a_ = jload(w / 'ASSEMBLY.json'); a_['rev_snapshots'] = [x for x in a_['rev_snapshots'] if x['month'] != '2027-04']
            (w / 'ASSEMBLY.json').write_text(json.dumps(a_))

        def wrong_day(w):
            a_ = jload(w / 'ASSEMBLY.json')
            for x in a_['rev_snapshots']:
                if x['month'] == '2027-03':                  # 合成例外表把 2027-03 營收的訊號日延到 04-15；封存若照未延長的日子收件就不符
                    assert x['pack_day'] == '2027-04-15'; x['pack_day'] = '2027-04-13'
            (w / 'ASSEMBLY.json').write_text(json.dumps(a_))
        case('快照沒有該月任何一列', no_month_rows, 'rev_snapshot_month_rows')
        case('快照含更晚月份', later_month_rows, 'rev_snapshot_month_rows')
        case('少一個月的快照', drop_snapshot, 'rev_snapshots_not_match_engine_signal_days')
        case('快照收件日不是引擎算出的訊號日', wrong_day, 'rev_snapshots_not_match_engine_signal_days')

        def meta_set(key, val):
            def f(w):
                mf = w / 'rev_snap' / 'rev_snap_2027-03.meta.json'; mt = jload(mf); mt[key] = val; mf.write_text(json.dumps(mt))
            return f
        case('快照 meta 讀法乙（N2）', meta_set('read', 'B'), 'rev_snapshot_meta_not_registered')
        case('快照 meta 截止時點不是訊號日 14:00Z（N2）', meta_set('cutoff_utc', '2027-04-16T14:00:00Z'), 'rev_snapshot_meta_not_registered')
        case('快照 meta 收件期限被延後（N2）', meta_set('receipt_deadline_utc', '2027-04-16T01:00:00Z'), 'rev_snapshot_meta_not_registered')
        case('快照與 meta 所記雜湊不符（N2）', lambda w: (w / 'rev_snap' / 'rev_snap_2027-03.csv').write_text((w / 'rev_snap' / 'rev_snap_2027-03.csv').read_text() + '\n'),
             'rev_snapshot_meta_not_registered')
        case('快照缺 meta（N2）', lambda w: (w / 'rev_snap' / 'rev_snap_2027-03.meta.json').unlink(), 'rev_snapshot_meta_not_registered')
        def empty_meta(drop_rows):
            def f(w):
                sf = w / 'rev_snap' / 'rev_snap_2027-03.csv'
                if drop_rows:
                    sf.write_text(''.join(x + '\n' for x in sf.read_text().split('\n') if x and not x.startswith('2027-03-')))
                mf = w / 'rev_snap' / 'rev_snap_2027-03.meta.json'; mt = jload(mf)
                mt.update(empty_month=True, n_current_month=0, batch_status='short', snapshot_sha256=sha(sf)); mf.write_text(json.dumps(mt))
            return f
        case('meta 標空快照、快照卻有該月的列（A6）', empty_meta(False), 'rev_snapshot_month_rows')
        # A6、D-220 ③：空快照（當月一家都沒到；meta empty_month＝true、n_current_month＝0）→ 進入點接受並標記；該月不產生訊號、不換股
        w = S / 'work_empty'; shutil.copytree(base, w); empty_meta(True)(w); reseal(w)
        o, _c, _r = C.run(w, END)
        ru = {x['month']: x for x in jload(o / 'OVERRIDES.json')['rev_used']}
        assert ru['2027-03'].get('empty_month') is True and not any(x.get('empty_month') for m, x in ru.items() if m != '2027-03')
        i0 = {x['month']: x for x in jload(shared['o_snap'] / 'signals.json')['info']}; i1 = {x['month']: x for x in jload(o / 'signals.json')['info']}
        gone = sorted(set(i0) - set(i1))
        assert len(gone) == 1 and set(i1) <= set(i0) and all(i1[m] == i0[m] for m in i1 if m < gone[0]), (gone, sorted(set(i1) - set(i0)))
        t0_, t1_ = rows(shared['o_snap'] / 'trades.csv'), rows(o / 'trades.csv')
        sd = i0[gone[0]]['sig_date']
        assert not [r_ for r_ in t1_ if r_['sig_date'] == sd] and [r_ for r_ in t0_ if r_['sig_date'] == sd], '空快照月仍有以該訊號日建倉的交易'
        shutil.rmtree(w); out.append(f'空快照（A6）：接受並標記、訊號月 {gone[0]} 不產生訊號（其餘月份照常）')
        w, _ = C.assemble(PF, '2027-02-11'); o, _c, _r = C.run(w, '2027-02-11')   # 訊號日前一天：還沒有任何快照
        assert [x['month'] for x in jload(o / 'OVERRIDES.json')['rev_used']] == ['*']
        return '、'.join(out) + '——都拒絕（結束碼 2）；訊號日由引擎的 a10_rows 算出再與封存核對；尚無快照的止日可正常執行'

    def t16_input_integrity_and_start_rules():
        base = shared['w_full']; out = []

        def case(name, fn, code, expect, **kw):
            w = S / 'work_m2'
            shutil.copytree(base, w); fn(w)
            o, c, r = C.run(w, END, ok=code, **kw); assert expect in r.stdout, (name, r.stdout)
            shutil.rmtree(w); out.append(name)

        def chg(w):                                          # MON 預審 X2：組裝後改 0050 含息檔一個值
            f = w / 'etf_0050_tr.csv'; L = f.read_text().split('\n'); i = max(k for k, x in enumerate(L) if x.startswith('2027-03-'))
            d, v = L[i].split(','); L[i] = f'{d},{float(v) * 1.01!r}'; f.write_text('\n'.join(L))
        case('改 0050 含息檔一個值', chg, 10, 'inputs_changed_after_assembly')
        case('改營收快照', lambda w: (w / 'rev_snap' / 'rev_snap_2027-02.csv').write_text('month,market,code,name,revenue_k_twd\n'), 10, 'inputs_changed_after_assembly')
        case('多一個檔', lambda w: (w / 'rev_snap' / 'rev_snap_2027-09.csv').write_text('x\n'), 10, 'file_set')
        case('少一個檔', lambda w: (w / 'taiex_twii.csv').unlink(), 10, 'file_set')
        case('改日 K 倉庫', lambda w: (rebuild_repo(w, lambda b: b.__setitem__('2027-03-02.csv', b['2027-03-02.csv'].replace(b'.50,', b'.55,', 1))),
                                       reseal(w, daily_ls_sha256=jload(base / 'ASSEMBLY.json')['daily_ls_sha256'])), 10, 'daily_repo')

        def swap_object(w):                                  # N1（MON X2c）：物件檔換成改過 0050 收盤的內容、名稱不變；清單雜湊因此相同
            repo = w / 'daily_repo'
            ent = fwd_inputs.git(repo, 'ls-tree', 'HEAD', 'data/universe/daily/2027-03-15.csv').decode().split()
            old = fwd_inputs.git(repo, 'cat-file', 'blob', ent[2]); L = old.split(b'\n')
            i = next(k for k, x in enumerate(L) if x.split(b',')[2:3] == [b'0050']); f_ = L[i].split(b','); f_[8] = b'%.2f' % (float(f_[8]) * 1.05); L[i] = b','.join(f_)
            new = b'\n'.join(L); obj = repo / 'objects' / ent[2][:2] / ent[2][2:]
            os.chmod(obj, 0o644); obj.write_bytes(zlib.compress(b'blob %d\0' % len(new) + new)); os.chmod(obj, 0o444)
            assert hashlib.sha256(fwd_inputs.git(repo, 'ls-tree', 'HEAD', 'data/universe/daily/')).hexdigest() == jload(w / 'ASSEMBLY.json')['daily_ls_sha256']
        case('日 K 物件內容被改而名稱不變（N1）', swap_object, 10, 'daily_repo_fsck')
        # M3 與起始日規則
        o, c, r = C.run(base, END, mode='single', ok=2); assert 'base_start_requires_snapshots' in r.stdout; out.append('基期起算給 single')
        case('非合成資料換起始日', lambda w: reseal(w, synthetic=False), 2, 'start_not_allowed', start='2026-06-01')
        case('非合成資料、起始日＝原值（放行到起始列檢查）', lambda w: reseal(w, synthetic=False), 5, 't0_not_start', start='2015-07-01', mode='single')

        def cut_base(w):                                     # 基準營收檔最後一個月不是登記值 2026-12
            f = w / 'tw_revenue.csv'; f.write_text('\n'.join(x for x in f.read_text().split('\n') if x and (x.startswith('month') or x[:7] < '2026-12')) + '\n'); reseal(w)
        case('基期起算而基準營收檔最後月不是 2026-12', cut_base, 2, 'rev_base_last_not_registered')
        return '、'.join(out) + '——全部拒絕'

    def t17_runtime_assert_before_simulation():
        src = (HERE / 'forward_entry.py').read_text(encoding='utf-8'); a1 = '    # ---- 模擬前的執行期斷言'
        assert src.count(a1) == 1
        out = []
        for name, ins in (('證交稅改 0', 's10lib.TAX = 0.0'), ('成本表改滑價', "COSTS['strict']['xslip'] = 0.0"), ('零股起始日', "cslib.ODD_DATE = pd.Timestamp('2030-01-01')"),
                          ('起始日第二次賦值', "stlib.START = pd.Timestamp('2026-01-05')"), ('stlib 手續費率', 'stlib.FEE = 0.0')):
            f = S / 'entry_mut' / 'forward_entry.py'; f.parent.mkdir(exist_ok=True); f.write_text(src.replace(a1, '    ' + ins + '\n' + a1), encoding='utf-8')
            C.n += 1; o = S / f'out_{C.n:02d}'
            r = sh(*PY, f, '--end', END, '--inputs', shared['w_full'], '--out', o, '--cache', S / f'cache_{C.n:02d}', '--engine-root', AG)
            assert r.returncode == 3 and 'constants_changed_before_simulation' in r.stdout and not o.exists(), (name, r.stdout, r.stderr[-200:])
            out.append(name)
        shutil.rmtree(S / 'entry_mut')
        return '把進入點複本改成在模擬前動引擎常數（' + '、'.join(out) + '）→ 執行期斷言全部擋下（結束碼 3）；不靠靜態檢查'

    def t18_replace_refs_refused():
        """R1（D-232）：日 K 倉庫加 refs/replace（物件名稱不變、fsck 通過、清單雜湊不變）或多一個參照 → 進入點拒絕（10）；git 子行程一律 GIT_NO_REPLACE_OBJECTS=1。"""
        base = shared['w_full']; out = []
        plain = {k: v for k, v in fwd_inputs.GIT_ENV.items() if k != 'GIT_NO_REPLACE_OBJECTS'}       # 模擬攻擊者：不帶該變數
        assert os.environ.get('GIT_NO_REPLACE_OBJECTS') == '1' and fwd_inputs.GIT_ENV.get('GIT_NO_REPLACE_OBJECTS') == '1'
        g = lambda repo, *x, env=plain, inp=None: subprocess.run(['git', '-c', 'gc.auto=0', '-C', str(repo), *x], input=inp, capture_output=True, env=env, check=True).stdout

        def replace_obj(w):
            repo = w / 'daily_repo'
            ent = g(repo, 'ls-tree', 'HEAD', 'data/universe/daily/2027-03-15.csv').decode().split()
            old = g(repo, 'cat-file', 'blob', ent[2]); L = old.split(b'\n')
            i = next(k for k, x in enumerate(L) if x.split(b',')[2:3] == [b'0050']); f_ = L[i].split(b','); f_[8] = b'%.2f' % (float(f_[8]) * 1.05); L[i] = b','.join(f_)
            new = b'\n'.join(L); h = g(repo, 'hash-object', '-w', '--stdin', inp=new).decode().strip()
            g(repo, 'replace', ent[2], h)
            assert g(repo, 'cat-file', 'blob', ent[2]) == new                                      # 不帶變數時 git 讀到的是換過的內容
            assert g(repo, 'cat-file', 'blob', ent[2], env=dict(plain, GIT_NO_REPLACE_OBJECTS='1')) == old
            assert subprocess.run(['git', '-C', str(repo), 'fsck', '--full', '--strict', '--no-dangling', '--no-progress'], capture_output=True, env=plain).returncode == 0
            assert hashlib.sha256(g(repo, 'ls-tree', 'HEAD', 'data/universe/daily/')).hexdigest() == jload(w / 'ASSEMBLY.json')['daily_ls_sha256']
        for name, fn in (('refs/replace 換掉日 K 物件（fsck 通過、清單不變）', replace_obj),
                         ('多一個分支參照', lambda w: g(w / 'daily_repo', 'update-ref', 'refs/heads/x', 'HEAD')),
                         ('多一個標籤', lambda w: g(w / 'daily_repo', 'update-ref', 'refs/tags/t', 'HEAD')),
                         ('HEAD 改指別的分支名', lambda w: (g(w / 'daily_repo', 'update-ref', 'refs/heads/y', 'HEAD'), g(w / 'daily_repo', 'update-ref', '-d', 'refs/heads/main'),
                                                          g(w / 'daily_repo', 'symbolic-ref', 'HEAD', 'refs/heads/y')))):
            w = S / 'work_r1'; shutil.copytree(base, w); fn(w)
            o, c, r = C.run(w, END, ok=10); assert 'daily_repo_refs' in r.stdout, (name, r.stdout)
            shutil.rmtree(w); out.append(name)
        return '、'.join(out) + ' → 進入點拒絕（10，daily_repo_refs）；本行程與組裝工具的 git 環境都帶 GIT_NO_REPLACE_OBJECTS=1'

    for fn in (t00_generator_deterministic, t01_import_only, t02_end_to_end_full, t03_deterministic, t04_overrides_effective, t05_start_override,
               t06_all_cash_start_and_first_day_0050, t07_refusals, t08_first_layer_sha_and_bytecode, t09_prefix, t10_ast_guard, t11_independent_account,
               t12_guard_hook_runtime, t13_assembler_blob_list_and_tamper, t14_entry_blocks_bad_daily, t15_snapshot_rules, t16_input_integrity_and_start_rules, t17_runtime_assert_before_simulation,
               t18_replace_refs_refused):
        test(fn)
    nfail = sum(1 for r in RESULTS if r[1] == 'FAIL')
    print(f'\n彙總：{len(RESULTS) - nfail} PASS、{nfail} FAIL；進入點成功執行 {len(RES)} 次')
    if RES:
        full = [r for r in RES if r[0] == END]
        print(f'資源（合成資料；止日 {END}、T={full[0][3]}、N={full[0][4]}）：單次 {min(r[5] for r in full):.1f}～{max(r[5] for r in full):.1f} 秒、'
              f'峰值記憶體 {min(r[6] for r in full)}～{max(r[6] for r in full)} MB；全部執行中峰值 {max(r[6] for r in RES)} MB')
    if not a.keep:
        for p in S.iterdir():
            if p.name.startswith(('work_', 'out_', 'cache_', 'indep_')):
                shutil.rmtree(p) if p.is_dir() else p.unlink()
    sys.exit(1 if nfail else 0)


if __name__ == '__main__':
    main()
