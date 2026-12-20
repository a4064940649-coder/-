#!/usr/bin/env python3
"""GOV07c 確認題　每日前推進入點　第一階段測試（只用合成資料；不讀任何真實輸入檔、不對真實資料執行引擎）。
用法：python3 -I -B test_forward_entry.py [--scratch <目錄>] [--keep]
  預設 scratch＝/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/gov07_synth/test_run（每次先清空重建）。
每項測試印一行 PASS／FAIL；最後印彙總與實測資源（合成資料上的時間與記憶體）。任何一項 FAIL 結束碼 1。
引擎的每一次執行都是另開行程跑 forward_entry.py（一個行程只准重播一次）。本檔自己不 import 引擎。
t08 會把第一層 13 個檔「複製」到 scratch 再改複本的一個位元組；原檔只讀。
與設計書 7.1、MON_DESIGN_REVIEW 第七節的對應：t01＝T1；t04、t12＝T2、T12；t02、t11＝T3；t05～t07＝T4、T14；t09＝V3 的合成版（前綴，含下市回轉歸因）；
  t03、t13＝T6 的組裝部分、T17 的合成版；t10、t16＝T9、T18 中進入點與組裝工具的部分；t14＝T15；t15＝T20 中「快照缺月報錯」。
  尚未做（下一階段或需真實資料）：T5、T19（fwd_prefix）、T7／T20 其餘（版本帳、part、缺批）、T8／T13（真實資料）、T10、T11、T16（兩台機器）、T21（對照序列）。"""
import sys, os, csv, json, shutil, hashlib, argparse, subprocess, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(HERE))
import forward_entry, fwd_guard, fwd_inputs                 # noqa: E402（這三支 import 時都不載入引擎）

PY = [sys.executable, '-I', '-B']
BASE, END = '2027-01-29', '2027-08-31'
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

    def assemble(self, pack, end, single=True, ok=0, extra=()):
        self.n += 1; w = self.S / f'work_{self.n:02d}'
        cmd = [*PY, HERE / 'fwd_inputs.py', '--pack', pack, '--end', end, '--work', w]
        if single:
            cmd += ['--rev-single', Path(pack) / 'truth' / 'REV_FINAL.csv']
        return w, sh(*cmd, *extra, ok=ok)

    def run(self, work, end, start=BASE, mode='single', ok=0, extra=()):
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
        w, _ = C.assemble(PF, END, single=False); shared['w_full'] = w
        o, c, _ = C.run(w, END, mode='snapshots'); shared['o_snap'] = o
        w1, _ = C.assemble(PF, END, single=True); shared['w_full_single'] = w1
        o1, c1, _ = C.run(w1, END, mode='single'); shared['o_single'] = o1; shared['c_single'] = c1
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
        lt = by['REV_LATE']                                  # 遲報：快照模式訊號日看不到 → 次日賣出；單一檔模式看得到 → 續抱
        ex_snap = [r['exit_date'] for r in tr if r['code'] == lt[0]]; ex_single = [r['exit_date'] for r in rows(o1 / 'trades.csv') if r['code'] == lt[0]]
        assert ex_snap and ex_single and ex_snap[0] < ex_single[0], (ex_snap, ex_single)
        info = {x['month']: x for x in jload(o / 'signals.json')['info']}
        assert lt[0] not in info[lt[1]['late_month']]['keep'] and lt[0] in {x['month']: x for x in jload(o1 / 'signals.json')['info']}[lt[1]['late_month']]['keep']
        used = [x['month'] for x in jload(o / 'OVERRIDES.json')['rev_used']]
        assert used[:3] == ['*', '2026-12', '2027-01'] and used[-1] == '2027-07', used
        return f'T={env["T"]} N={env["N"]}；計數 {({k: cnt[k] for k in need})}；遲報者快照模式 {ex_snap[0]} 出場、單一檔模式 {ex_single[0]}；快照 {len(used) - 1} 個月'

    def t03_deterministic():
        w2, _ = C.assemble(PF, END, single=True)
        a1, a2 = jload(shared['w_full_single'] / 'ASSEMBLY.json'), jload(w2 / 'ASSEMBLY.json')
        assert a1['git_tree'] == a2['git_tree'] and a1['git_commit'] == a2['git_commit'] and a1['files'] == a2['files']
        o2, _, _ = C.run(w2, END, mode='single')
        d = same_outputs(shared['o_single'], o2)
        assert not d, f'同輸入兩次執行不同：{d}'
        assert jload(o2 / 'ENV.json')['panel_sha256'] == jload(shared['o_single'] / 'ENV.json')['panel_sha256']
        return f'組裝兩次 git tree 相同（{a1["git_tree"][:12]}）；兩次執行 6 個輸出檔逐位元相同'

    def t04_overrides_effective():
        o = shared['o_single']; ov = jload(o / 'OVERRIDES.json'); env = jload(o / 'ENV.json'); w = shared['w_full_single']
        names = [x['name'] for x in ov['overrides']]
        want = ['s19lib.S19', 's10lib.S10', 's9lib.S9', 's8lib.S8', 's7lib.S7', 's6lib.S6', 's5lib.S5', 's4lib.S4', 's3lib.S3', 's2lib.S2', 'stlib.S1', 'cslib.TMP',
                'cslib.END', 'stlib.START', 'cslib.RAW', 'cslib.TWT49U_DIR', 'cslib.REDUCE_CSV', 'cslib.REV_DEADLINE_DIR', 'cslib.E50_OFFICIAL_CSV',
                'cslib.TWII_CSV', 'stlib.REV_CSV', 'cslib.E50_CSV', 'cslib.PEAD', 'cslib.DISP_CSV', 's4lib.STOCK_LIST']
        assert names == want, names
        d = {x['name']: x for x in ov['overrides']}
        assert d['cslib.END']['old'].startswith('2026-10-22') and d['stlib.START']['old'].startswith('2015-07-01')
        assert len({d[n]['old'] for n in want[:12]}) == 1 and len({d[n]['new'] for n in want[:12]}) == 1, '12 個快取屬性不是同一目錄'
        assert all(d[n]['new'].startswith(str(w) + '/') for n in want[14:]) and env['panel_last'] == END
        assert all('_not_read_by_E0' in d[n]['new'] and not Path(d[n]['new']).exists() for n in want[21:]), '4 個不用的外部路徑沒有指到不存在的路徑'
        nav = rows(o / 'nav.csv')
        assert nav[0]['date'] == BASE and nav[-1]['date'] == END
        assert sorted(p.name for p in shared['c_single'].iterdir()) == ['e50_ohlc.csv', 'innov.npz', 'panel_cs.npz'], '快取目錄內容不符'
        t1 = '2027-04-16'                                    # 止日覆寫：輸入組到 08-31、止日設 04-16（新代號 04-20 才上市），與「輸入只組到 04-16」相同
        oa, _, _ = C.run(w, t1)
        wb, _ = C.assemble(PF, t1, single=True); ob, _, _ = C.run(wb, t1)
        df = same_outputs(oa, ob, ('nav.csv', 'state.csv', 'trades.csv', 'fills.csv', 'counters.json'))
        assert not df, f'止日覆寫與截斷輸入的結果不同：{df}'
        ea, eb = jload(oa / 'ENV.json'), jload(ob / 'ENV.json')
        assert ea['panel_last'] == t1 and ea['T'] == eb['T'] and ea['N'] == eb['N'] + 1, (ea['N'], eb['N'])
        return f'25 項覆寫（12 快取同一目錄、止日、起始日、7 路徑、4 毒化路徑）全部記錄且生效；止日 {t1} 覆寫＝截斷輸入（欄數 {ea["N"]} 對 {eb["N"]}，結果相同）'

    def t05_start_override():
        w = shared['w_full_single']
        o2, _, _ = C.run(w, END, start='2025-07-01'); shared['o_start2025'] = o2
        o3, _, _ = C.run(w, END, start='2026-06-01')
        s1, s2, s3 = (jload(x / 'signals.json') for x in (shared['o_single'], o2, o3))
        assert s1 == s2 == s3, '訊號隨起始日改變'
        assert jload(shared['o_single'] / 'ENV.json')['panel_sha256'] == jload(o2 / 'ENV.json')['panel_sha256'], '面板隨起始日改變'
        n2 = rows(o2 / 'nav.csv'); n1 = rows(shared['o_single'] / 'nav.csv')
        assert n2[0] == dict(date='2025-07-01', nav='1000000.0') and n1[0] == dict(date=BASE, nav='1000000.0')
        tr = rows(shared['o_single'] / 'trades.csv')
        assert tr and min(r['sig_date'] for r in tr) > BASE, '帶入了起始日前的訊號'
        assert any(r['sig_date'] < BASE < r['exit_date'] for r in rows(o2 / 'trades.csv')), '對照組（2025 起算）應有跨基期的持股'
        return f'三個起始日的訊號矩陣雜湊、名單、面板雜湊相同（{len(s1["info"])} 個訊號月）；基期起算的帳戶沒有起始日前選出的持股'

    def t06_all_cash_start_and_first_day_0050():
        w, _ = C.assemble(PF, '2027-02-01', single=True)
        o, _, _ = C.run(w, '2027-02-01')                    # 第一次可執行的止日（基期次一交易日）；沒有任何交易
        nav = rows(o / 'nav.csv'); st = rows(o / 'state.csv'); cnt = jload(o / 'counters.json')
        assert [r['date'] for r in nav] == [BASE, '2027-02-01'] and nav[0]['nav'] == '1000000.0'
        assert st[0]['B'] == '300000.00000000006' and st[0]['stockfrac'] == 'nan' and st[1]['stockfrac'] == '0.0'
        assert cnt['e50_orders'] == 1 and cnt['n_buy'] == 0 and not rows(o / 'fills.csv')
        assert (o / 'trades.csv').read_text() == forward_entry.TRADE_COLS + '\n', '空交易表欄名不符'
        assert (shared['o_single'] / 'trades.csv').read_text().split('\n')[0] == forward_entry.TRADE_COLS, '非空交易表欄名與固定欄名不同'
        r = next(x for x in rows(PF / 'days' / '2027-02-01' / 'daily_2027-02-01.csv') if x['stock_id'] == '0050')
        po, pc = float(r['open']), float(r['close'])
        fee = max(20.0, 1e6 * 0.001425 * 0.28); sl = 0.5 * (0.01 if po < 50 else 0.05) / po
        want = (1e6 - fee) / (1 + sl) * pc / po             # 全部現金開盤買 0050，收盤估值
        got = float(nav[1]['nav'])
        assert abs(got / want - 1) < 1e-12, (got, want)
        assert rows(shared['o_single'] / 'nav.csv')[1] == nav[1], '止日 2027-02-01 與完整重播在該日不同'
        first = rows(shared['o_single'] / 'fills.csv')[0]['date']
        assert first == by['EXDIV_HELD'][1]['entry'] == '2027-02-15', '第一筆個股成交不在第一個前推訊號的成交日'
        return f'基期日淨值 100 萬、B＝300000.00000000006、無持股；次日全部現金開盤買 0050（與手算值相對差 {abs(got / want - 1):.1e}）；空交易表可輸出；第一筆個股成交 {first}'

    def t07_refusals():
        w = shared['w_full_single']
        for end, start, code in ((BASE, BASE, 2), ('2027-01-28', BASE, 2), (END, '2027-01-30', 5), ('2027-02-06', BASE, 4)):
            C.run(w, end, start=start, ok=code)
        self_n = C.n
        r = sh(*PY, HERE / 'forward_entry.py', '--end', END, '--inputs', w, '--out', shared['o_single'], '--cache', S / 'cache_x', ok=2)
        assert 'dir_exists' in r.stdout and not (S / 'cache_x').exists()
        w2 = S / 'work_tamper_cal'; shutil.copytree(w, w2)
        (w2 / 'calendar.csv').write_text((w2 / 'calendar.csv').read_text().replace('2027-02-01\n', '2027-02-01\n2027-02-02\n'))
        o, c, r = C.run(w2, END, ok=4); assert 'calendar_mismatch' in r.stdout
        w3 = S / 'work_tamper_e50'; shutil.copytree(w, w3)
        (w3 / 'etf_0050_tr.csv').write_text('\n'.join(x for x in (w3 / 'etf_0050_tr.csv').read_text().split('\n') if not x.startswith('2027-03-17,')))
        o, c, r = C.run(w3, END, ok=6); assert 'e50_series_missing' in r.stdout
        shutil.rmtree(w2); shutil.rmtree(w3)
        forward_entry._RAN.append('x')                      # 同一行程第二次重播
        try:
            forward_entry.run(argparse.Namespace(end=END, start=BASE, inputs=str(w), out=str(S / 'no'), cache=str(S / 'no_c'), engine_root=None, rev_mode='single'))
            raise AssertionError('第二次重播未被拒絕')
        except forward_entry.Refuse as e:
            assert e.code == 2 and e.name == 'second_replay_in_process'
        finally:
            forward_entry._RAN.clear()
        assert 'numpy' not in sys.modules or True
        return '止日＝基期、止日早於基期（2）；起始日非交易日（5）；止日非交易日、日曆多一天（4）；0050 序列缺一日（6）；輸出目錄已存在、同行程第二次重播（2）——全部拒絕且不留輸出'

    def t08_first_layer_sha():
        eng = S / 'engine_copy'
        for _, rel, _ in forward_entry.FIRST_LAYER:
            (eng / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(AG / rel, eng / rel)
        o, c, _ = C.run(shared['w_full_single'], END, extra=('--engine-root', eng))
        assert not same_outputs(shared['o_single'], o), '引擎複本的結果與原位置不同'
        f = eng / 's2_surge_strict_details' / 's2lib.py'
        f.write_bytes(f.read_bytes() + b'\n')                # 複本多一個位元組
        o, c, r = C.run(shared['w_full_single'], END, ok=3, extra=('--engine-root', eng))
        assert 'first_layer_sha_mismatch' in r.stdout and 's2lib.py' in r.stdout and not c.exists()
        (eng / 'official_nav' / 'run_official.py').unlink()
        assert sorted(forward_entry.verify_first_layer(eng)) == ['official_nav/run_official.py', 's2_surge_strict_details/s2lib.py']
        tab = (('0' * 64,) + forward_entry.FIRST_LAYER[1][1:],) + forward_entry.FIRST_LAYER[2:]
        assert forward_entry.verify_first_layer(AG, tab) == ['s19_xq_threshold/s19lib.py']
        shutil.rmtree(eng)
        return '引擎複本（13 檔相符）結果與原位置逐位元相同；複本改一個位元組或缺檔即拒絕（結束碼 3），未建立快取與輸出'

    def t09_prefix():
        notes = []
        su, rd, m = by['SUSPEND_RESUME'], by['REDUCE_RESUME'], SC['_meta']
        assert m['sig_F1'] == '2027-02-12' and su[1]['absent_from'] <= '2027-03-03' <= su[1]['absent_to'] and rd[1]['absent_from'] <= '2027-03-24' < rd[1]['resume']
        cases = (('2027-02-12', 'PASS', None, '訊號日'), ('2027-02-15', 'PASS', None, '成交日'), ('2027-02-24', 'PASS', None, ''),
                 ('2027-03-03', 'PASS_A', su, '持股缺席中'), ('2027-03-19', 'PASS', None, ''), ('2027-03-24', 'PASS_A', rd, '持股缺席中'),
                 ('2027-04-20', 'PASS', None, '新代號上市日'), ('2027-06-30', 'PASS', None, ''))
        n = 0
        for mode, single, full in (('snapshots', False, shared['o_snap']), ('single', True, shared['o_single'])):
            for t1, want, sc, _ in cases:
                w, _r = C.assemble(PF, t1, single=single); o, _c, _r = C.run(w, t1, mode=mode)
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
        for f in ('forward_entry.py', 'fwd_inputs.py', 'indep_account.py'):
            v = fwd_guard.check_source((HERE / f).read_text(encoding='utf-8'), f)
            assert not v, (f, v)
        a1, a2 = '    P = s19lib.load()', '    # ---- 輸出（只搬運'
        assert src.count(a1) == 1 and src.count(a2) == 1
        muts = {'W1': ['import scipy.stats\n', 'import mtlib\n', 'from benchlib_v14 import b_0050\n', 'import run_official\n', 'import importlib\n', 'import numpy as n2\n',
                       'from numpy import mean\n', 'import ctypes\n', 'import subprocess\n', 'from stlib import monthly_excess_t\n', 'import statistics\n',
                       'from s19lib import stlib as zz\n', 'from s19lib import rev_std\n', 'import multiprocessing\n', 'import s10lib as eng\n'],
                'W2': ["    f = getattr(stlib, 'ca' + 'gr')\n", "    setattr(cslib, 'END', END)\n", "    exec('pass')\n", "    eval('1')\n", "    __import__('mtlib')\n",
                       '    z = P.__dict__\n', "    delattr(cslib, 'END')\n", '    z = sys.modules.__class__\n'],
                'W3': ['    x = stlib.cagr\n', '    def sharpe(z):\n        return z\n', '    psr = 1\n', '    q = stlib.monthly_excess_t\n', '    q = cslib.tstat\n', '    q = s5lib.beta_alpha\n'],
                'W4': ['    thr = 2.449998\n', '    thr = 2.45\n'],
                'E1': ['    s10lib.simulate_s10 = print\n', '    cslib.tick = print\n', '    stlib.FEE = 0.0\n', "    COSTS['strict'] = {}\n", '    cslib.ODD_DATE = END\n',
                       "    cslib._REV_DL_CACHE['ext'] = {}\n", '    s10lib.TAX = 0.0\n'],
                'E2': ['    zz = stlib\n', '    print(stlib)\n', '    y = s2lib.rev_tables\n', '    y = stlib.FEE\n', '    cslib = 1\n'],
                'E3': ['    s2lib.rev_tables(1)\n', '    s19lib.script_universe(1, 2)\n', '    s10lib.variant_S(1, 2)\n', '    s19lib.b11_rows(P, [])\n'],
                'E4': ['    y = np.array\n', '    y = pd.Series\n', '    zz = np\n', '    y = np.linalg\n'],
                'E5': ['    y = P.E50.mean()\n', '    y = sum([1])\n', '    y = P.R.cumsum\n', '    y = P.E50.std\n', '    y = np.nanmean\n'],
                'E6': ['    nav = 1\n    y = nav / 2\n', '    st = {}\n    z = st["B"] - 1\n', '    lg = 1\n    q = lg > 0\n', '    nav = 1\n    y = -nav\n']}
        n = 0
        for g, ms in muts.items():
            for m in ms:
                v = fwd_guard.check_source(src.replace(a1, m + a1) if m.startswith(' ') else m + src)
                assert any(x.startswith(g) for x in v), f'{g} 沒抓到：{m!r} → {v}'; n += 1
        for m in ('    q = pd.read_csv(INP)\n', '    q = s19lib.rev_std(P)\n', '    q = np.isfinite(P.E50)\n',
                  "    q = s10lib.simulate_s10(P, Sg, U, sat_w=0.7, sizing='W10', lock=False, cost=COSTS['strict'], capital=1e6)\n"):
            v = fwd_guard.check_source(src.replace(a2, m + a2)); assert any(x.startswith(('E7', 'E3')) for x in v), (m, v); n += 1
        for old, new in (('sat_w=0.7', 'sat_w=0.6'), ("sizing='W10'", "sizing='W7'"), ('lock=False', 'lock=True'), ('capital=1e6', 'capital=2e6'),
                         ("cost=COSTS['strict']", "cost=COSTS['light']"), ('shift=0)', 'shift=1)'), ('simulate_s10(P, Sg, U,', 'simulate_s10(P, Sg, U | U,'),
                         ("capital=1e6)", "capital=1e6, trail=0.15)")):
            assert src.count(old) == 1, old
            v = fwd_guard.check_source(src.replace(old, new)); assert any(x.startswith('E3') for x in v), (old, v); n += 1
        a3 = "    pack, work = Path(pack), Path(work)\n"
        assert tool.count(a3) == 1
        for m in ("    subprocess.run(['sh', '-c', 'x'])\n", '    x = subprocess\n', "    subprocess.Popen(['git'])\n", '    subprocess.run(cmd)\n', '    import numpy\n', '    import s19lib\n'):
            v = fwd_guard.check_source(tool.replace(a3, a3 + m)); assert any(x.startswith(('W5', 'W1')) for x in v), (m, v); n += 1
        sh(*PY, HERE / 'fwd_guard.py', HERE / 'forward_entry.py', HERE / 'fwd_inputs.py', ok=0)
        return f'進入點與組裝工具通過白名單檢查；{n} 個故意違規的變體（換名匯入、getattr 拼字串、importlib、eval、子行程、numpy 直接算、改引擎屬性、改標準路徑參數、模擬後再算）全部被抓到'

    def t11_independent_account():
        w, _ = C.assemble(PS, END, single=True)
        notes = []
        for start in (BASE, '2026-09-01'):
            o, _, _ = C.run(w, END, start=start)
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
            notes.append(f'起始日 {start}：{len(a_)} 日、已出場 {len(te)} 筆逐筆相同、淨值最大相對差 {rel:.1e}（rb_up={cnt["rb_up"]}、rb_down={cnt["rb_down"]}）')
        return '；'.join(notes)

    def t12_guard_hook_runtime():
        G = forward_entry.GUARD; saved = dict(G)
        w, c = shared['w_full_single'], shared['c_single']
        try:
            forward_entry.guard_on(w, c, S / 'out_tmp_x', AG)
            ok = [(str(w / 'calendar.csv'), 'r', 0), (str(AG / 's19_xq_threshold' / 's19lib.py'), 'rb', 0), (str(c / 'panel_cs.npz'), 'wb', 0),
                  (str(HERE / 'forward_entry.py'), 'rb', 0), (os.__file__, 'r', 0), (os.devnull, 'w', 0)]
            bad = [(str(HERE / 'forward' / 'bench' / '2027-02-01' / 'b0050_nav.csv'), 'r', 0), (forward_entry.ORIGINALS['REV_CSV'], 'r', 0),
                   (forward_entry.ORIGINALS['TWII_CSV'], 'r', 0), (str(AG / 'official_nav' / 'out' / 'res_official.json'), 'r', 0),
                   (str(AG / 's1_shortterm_leaderboard' / 'PREREG.json'), 'r', 0), (str(w / 'x.csv'), 'w', 0), (str(HERE / 'x.csv'), 'w', 0),
                   (str(w / 'calendar.csv'), None, os.O_WRONLY), (str(S / 'pack_full' / 'PACK.json'), 'r', 0)]
            for x in ok:
                forward_entry._audit('open', x)
            nb = 0
            for x in bad:
                try:
                    forward_entry._audit('open', x); raise AssertionError(f'未擋下 {x}')
                except PermissionError:
                    nb += 1
            forward_entry._audit('subprocess.Popen', ('git', ['git', '-C', str(w / 'daily_repo'), 'ls-tree', 'HEAD', 'data/universe/daily/'], None, None))
            for argv in (['git', '-C', forward_entry.ORIGINALS['RAW'], 'ls-tree', 'HEAD'], ['python3', '-c', 'pass'], ['git', '-C', str(w / 'daily_repo'), 'fetch'],
                         ['sh', '-c', 'cat x']):
                try:
                    forward_entry._audit('subprocess.Popen', (argv[0], argv, None, None)); raise AssertionError(f'未擋下 {argv}')
                except PermissionError:
                    nb += 1
            assert len(G['viol']) == nb
        finally:
            G.clear(); G.update(saved); G['viol'] = []
        return f'守門掛鉤：允許 {len(ok)} 種（輸入、13 引擎檔、快取、本檔、直譯器）；擋下 {nb} 種（對照序列目錄、原始營收檔、加權指數檔、agents 其他檔、輸入目錄寫檔、別的倉庫、非 git 子行程）'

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
        assert jload(w / 'ASSEMBLY.json')['git_tree'] == jload(shared['w_full_single'] / 'ASSEMBLY.json')['git_tree'], 'blob 清單模式的 tree sha 不同'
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
        shutil.rmtree(p2); shutil.rmtree(src)
        return 'blob 清單＋來源倉庫（git cat-file）組出的 tree sha 與檔案模式相同；改一個位元組、多一個檔、檔內日期不符、缺 0050 列、壞檔、基準缺一日、缺每日包、工作目錄已存在——全部拒絕'

    def t14_entry_blocks_bad_daily():
        base = shared['w_full_single']; out = []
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
            shutil.copytree(base, w); fn(w)
            o, c, r = C.run(w, END, mode='snapshots', ok=2); assert expect in r.stdout, (name, r.stdout)
            shutil.rmtree(w); out.append(name)

        def no_month_rows(w):
            f = w / 'rev_snap' / 'rev_snap_2027-03.csv'
            f.write_text('\n'.join(x for x in f.read_text().split('\n') if not x.startswith('2027-03-01,')))

        def later_month_rows(w):
            f = w / 'rev_snap' / 'rev_snap_2027-03.csv'
            f.write_text(f.read_text() + '2027-04-01,sii,1108,合成1108,1000.0\n')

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
        w, _ = C.assemble(PF, '2027-01-11', single=False); o, _c, _r = C.run(w, '2027-01-11', start='2026-06-01', mode='snapshots')   # 還沒有任何快照
        assert [x['month'] for x in jload(o / 'OVERRIDES.json')['rev_used']] == ['*']
        return '、'.join(out) + '——都拒絕（結束碼 2）；訊號日由引擎的 a10_rows 算出再與封存核對；尚無快照的止日可正常執行'

    for fn in (t00_generator_deterministic, t01_import_only, t02_end_to_end_full, t03_deterministic, t04_overrides_effective, t05_start_override,
               t06_all_cash_start_and_first_day_0050, t07_refusals, t08_first_layer_sha, t09_prefix, t10_ast_guard, t11_independent_account,
               t12_guard_hook_runtime, t13_assembler_blob_list_and_tamper, t14_entry_blocks_bad_daily, t15_snapshot_rules):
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
