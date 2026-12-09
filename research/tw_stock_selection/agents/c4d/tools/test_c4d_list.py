#!/usr/bin/env python3
"""c4d_list_snap.py 單元測試（不連網：上游以暫存目錄的本機 git 倉庫模擬；網路錯誤以注入的 run 模擬）。
python3 -I -B -W error::ResourceWarning agents/c4d/tools/test_c4d_list.py
"""
import csv, datetime as dt, json, os, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import c4d_list_snap as L  # noqa: E402

UTC = dt.timezone.utc
FD = 'date,code,name,split_auction\n'
CH = 'date,code,name,changed,split_auction,managed,match_cycle_min,halted,fin_watch\n'
DH = 'stock_id,name,market,sec_kind,announce_date,start_date,end_date,count,reason,source,asof\n'


def rows(path):
    with open(path, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def jl(path):
    with open(path, encoding='utf-8') as fh:
        return [json.loads(x) for x in fh if x.strip()]


class Clock:
    def __init__(self, t):
        self.t = t.timestamp(); self.slept = []

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s); self.t += s

    def set(self, t):
        self.t = t.timestamp()


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='c4d_list_test_')
        self.up = os.path.join(self.d, 'upstream')
        self.env = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@t',
                        GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')
        self.g('init', '-q', '-b', 'main', self.up, cwd=self.d)
        self.out = os.path.join(self.d, 'out')
        self.clk = Clock(dt.datetime(2026, 12, 9, 0, 15, tzinfo=UTC))

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def g(self, *a, cwd=None, when=None):
        env = dict(self.env)
        if when:
            env['GIT_COMMITTER_DATE'] = env['GIT_AUTHOR_DATE'] = when
        r = subprocess.run(['git', *a], cwd=cwd or self.up, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def commit(self, files, when):
        for p, body in files.items():
            fp = os.path.join(self.up, p)
            os.makedirs(os.path.dirname(fp), exist_ok=True)
            with open(fp, 'w', encoding='utf-8') as fh:
                fh.write(body)
        self.g('add', '-A'); self.g('commit', '-q', '-m', 'x', when=when)
        return self.g('rev-parse', 'HEAD').strip()

    def clone(self):
        self.cl = os.path.join(self.d, 'clone')
        self.g('clone', '-q', '--no-checkout', self.up, self.cl, cwd=self.d)
        return self.cl

    def snap(self, since='2026-12-01', run=subprocess.run):
        git = L.Git(self.cl, expect_url=self.up, run=run)
        return L.Snap(self.out, git, self.clk, self.clk.sleep, since).run()


class TestListSnap(Base):
    def seed(self):
        return self.commit({
            'data/universe/fulldelivery/2026-11-30.csv': FD + '2026-11-30,1111,舊,0\n',
            'data/universe/fulldelivery/2026-12-07.csv': FD + '2026-12-07,2222,甲,0\n',
            'data/universe/chtm/2026-12-07.csv': CH + '2026-12-07,3259,鑫創,1,0,0,10,0,0\n',
            'data/meta/disposal.csv': DH + '3259,鑫創,tpex,普通股,2026-11-25,2026-11-26,2026-12-09,1,連續3次,tpex,2026-12-07\n',
            'data/universe/breadth/2026-12-07.csv': 'date,up\n2026-12-07,1\n',
        }, '2026-12-07T10:50:00Z')

    def test_first_run_snapshots_and_timestamps(self):
        c1 = self.seed(); self.clone()
        self.assertEqual(self.snap(), 0)
        fs = rows(os.path.join(self.out, 'first_seen.csv'))
        self.assertEqual(sorted((r['feed'], r['data_date']) for r in fs),
                         [('chtm_tpex', '2026-12-07'), ('fulldelivery_twse', '2026-12-07')])          # since 之前與非名單資料夾不收
        r = [x for x in fs if x['feed'] == 'chtm_tpex'][0]
        self.assertEqual(r['received_utc'], '2026-12-09T00:15:00.000Z')
        self.assertEqual((r['upstream_commit'], r['upstream_commit_time'], r['upstream_time_ok']), (c1, '2026-12-07T10:50:00+00:00', '1'))
        p = os.path.join(self.out, r['snapshot'])
        with open(p, 'rb') as fh:
            body = fh.read()
        import hashlib
        self.assertEqual(hashlib.sha256(body).hexdigest(), r['sha256'])
        with open(p + '.sha256', encoding='utf-8') as fh:
            self.assertTrue(fh.read().startswith(r['sha256']))
        d = rows(os.path.join(self.out, 'disp_upstream_firstseen.csv'))
        self.assertEqual(len(d), 1); self.assertEqual((d[0]['baseline'], d[0]['upstream_commit_time']), ('1', ''))
        self.assertEqual(set(d[0]), set(L.DISP_OUT))                                                 # 只有名單欄位
        self.assertEqual(jl(os.path.join(self.out, 'runs.jsonl'))[-1]['net_ops'], 1)                 # 本機已有內容 → 只 fetch 一次

    def test_incremental_revision_and_disposal_firstseen(self):
        self.seed(); self.clone()
        self.assertEqual(self.snap(), 0)
        self.clk.sleep(3600)
        self.assertEqual(self.snap(), 0)                                                             # 無新資料 → 不追加
        self.assertEqual(len(rows(os.path.join(self.out, 'first_seen.csv'))), 2)
        c2 = self.commit({'data/universe/fulldelivery/2026-12-07.csv': FD + '2026-12-07,2222,甲,0\n2026-12-07,4444,乙,1\n',
                          'data/universe/fulldelivery/2026-12-08.csv': FD + '2026-12-08,2222,甲,0\n',
                          'data/meta/disposal.csv': DH + '3259,鑫創,tpex,普通股,2026-11-25,2026-11-26,2026-12-09,1,連續3次,tpex,2026-12-08\n'
                                                    '8996,高力,twse,普通股,2026-12-04,2026-12-07,2026-12-11,1,監視業務督導會報決議,twse,2026-12-08\n'},
                         '2026-12-08T16:20:00Z')
        c3 = self.commit({'data/meta/disposal.csv': DH + '3259,鑫創,tpex,普通股,2026-11-25,2026-11-26,2026-12-09,1,連續3次,tpex,2026-12-09\n'},
                         '2026-12-08T17:00:00Z')                                                    # 上游刪列：首見紀錄不刪
        self.clk.set(dt.datetime(2026, 12, 9, 0, 20, tzinfo=UTC))
        self.assertEqual(self.snap(), 0)
        fs = rows(os.path.join(self.out, 'first_seen.csv'))
        self.assertEqual(len(fs), 4)
        v = [x for x in fs if x['feed'] == 'fulldelivery_twse' and x['data_date'] == '2026-12-07']
        self.assertEqual(len(v), 2)                                                                 # 改版另存，舊版保留
        for x in v:
            self.assertTrue(os.path.exists(os.path.join(self.out, x['snapshot'])))
        d = rows(os.path.join(self.out, 'disp_upstream_firstseen.csv'))
        n = [x for x in d if x['code'] == '8996'][0]
        self.assertEqual((n['upstream_commit'], n['upstream_commit_time'], n['baseline'], n['reason']),
                         (c2, '2026-12-08T16:20:00+00:00', '0', '監視業務督導會報決議'))
        self.assertEqual(len(d), 2)
        with open(os.path.join(self.out, 'SHA256SUMS'), encoding='utf-8') as fh:
            self.assertEqual(len(fh.read().splitlines()), 4)
        _ = c3

    def test_pick_list_cutoff_and_min_date(self):
        self.seed(); self.clone()
        self.clk.set(dt.datetime(2026, 12, 8, 0, 59, tzinfo=UTC))        # 台北 12-08 08:59
        self.assertEqual(self.snap(), 0)
        r = L.pick_list(self.out, 'twse', '2026-12-08', '2026-12-07')
        self.assertEqual(r['data_date'], '2026-12-07')
        self.assertIsNone(L.pick_list(self.out, 'twse', '2026-12-08', '2026-12-08'))                 # 資料日期不足 → 名單缺
        self.commit({'data/universe/fulldelivery/2026-12-08.csv': FD + '2026-12-08,2222,甲,0\n'}, '2026-12-08T11:00:00Z')
        self.clk.set(dt.datetime(2026, 12, 9, 1, 0, tzinfo=UTC))         # 台北 12-09 09:00 收到 → 不早於 09:00
        self.assertEqual(self.snap(), 0)
        self.assertEqual(L.pick_list(self.out, 'twse', '2026-12-09', '2026-12-07')['data_date'], '2026-12-07')
        self.assertEqual(L.pick_list(self.out, 'twse', '2026-12-10', '2026-12-08')['data_date'], '2026-12-08')
        self.assertIsNone(L.pick_list(self.out, 'tpex', '2026-12-08', '2026-12-08'))

    def test_unknown_column_not_stored(self):
        self.commit({'data/universe/chtm/2026-12-07.csv': 'date,code,name,close\n2026-12-07,3259,鑫創,99\n'}, '2026-12-07T10:50:00Z')
        self.clone()
        self.assertEqual(self.snap(), 1)
        self.assertFalse(os.path.exists(os.path.join(self.out, 'first_seen.csv')))
        self.assertFalse(os.listdir(os.path.join(self.out, 'snapshots')))
        self.assertEqual(jl(os.path.join(self.out, 'unfetched.jsonl'))[-1]['status'], 'parse_error')

    def test_wrong_origin_refused(self):
        self.seed(); self.clone()
        with self.assertRaises(L.Refuse):
            L.Git(self.cl)                                                                          # origin 不是上游網址
        self.assertEqual(L.main(['--repo', self.cl, '--out', self.out]), 2)

    def test_clone_or_out_under_raw_refused(self):
        """D-089 C-1：clone 或輸出在共用 raw/ 底下 → 拒絕，且不執行任何 git 指令。"""
        calls = []
        with self.assertRaises(L.Refuse):
            L.Git(os.path.join(L.RAW_ROOT, 'jb7k6295r7-bot_tw-stock-data'), run=lambda *a, **k: calls.append(a))
        self.assertEqual(calls, [])
        self.assertEqual(L.main(['--repo', os.path.join(L.RAW_ROOT, 'jb7k6295r7-bot_tw-stock-data'), '--out', self.out]), 2)
        self.assertEqual(L.main(['--repo', self.d, '--out', os.path.join(L.RAW_ROOT, 'x_test_never')]), 2)
        self.assertFalse(os.path.exists(os.path.join(L.RAW_ROOT, 'x_test_never')))

    def test_git_commands_disable_gc_and_lazy_fetch(self):
        """D-089 C-1：每個 git 指令（含 fetch）都帶 -c gc.auto=0 與 GIT_NO_LAZY_FETCH=1。"""
        self.seed(); self.clone()
        seen = []
        real = subprocess.run

        def run(cmd, **kw):
            seen.append((cmd, kw.get('env') or {}))
            return real(cmd, **kw)
        self.snap(run=run)
        self.assertTrue(any('fetch' in c for c, _ in seen))
        for c, env in seen:
            self.assertEqual(c[3:5], ['-c', 'gc.auto=0'], c)
            self.assertEqual(env.get('GIT_NO_LAZY_FETCH'), '1', c)

    def fake_net(self, err, step):
        real = subprocess.run

        def run(cmd, **kw):
            if 'fetch' in cmd and (step == 'fetch' and '--stdin' not in cmd or step == 'blobs' and '--stdin' in cmd):
                return subprocess.CompletedProcess(cmd, 128, b'', err.encode())
            if step == 'blobs' and 'cat-file' in cmd and '--batch-all-objects' in cmd:
                return subprocess.CompletedProcess(cmd, 0, b'', b'')                                # 模擬本機沒有任何內容
            return real(cmd, **kw)
        return run

    def test_blocked_stops_no_retry(self):
        self.seed(); self.clone()
        for err, step in (('fatal: unable to access: The requested URL returned error: 429', 'fetch'),
                          ('error: RPC failed; HTTP 403', 'blobs'),
                          ('The requested URL returned error: 307', 'fetch')):
            calls = []
            fn = self.fake_net(err, step)

            def run(cmd, **kw):
                if 'fetch' in cmd:
                    calls.append(cmd)
                return fn(cmd, **kw)
            self.clk.sleep(10)
            self.assertEqual(self.snap(run=run), 3)
            self.assertEqual(len(calls), 1 if step == 'fetch' else 2)                              # 不重試
            u = jl(os.path.join(self.out, 'unfetched.jsonl'))[-1]
            self.assertEqual((u['status'], u['note']), ('hard_blocked', '未取得'))
        self.assertFalse(os.path.exists(os.path.join(self.out, 'first_seen.csv')))

    def test_other_net_failure_is_2(self):
        self.seed(); self.clone()
        self.assertEqual(self.snap(run=self.fake_net('fatal: unable to connect', 'fetch')), 2)
        self.assertEqual(jl(os.path.join(self.out, 'runs.jsonl'))[-1]['status'], 'net_fail')

    def test_gap_between_network_ops(self):
        self.seed(); self.clone()
        self.assertEqual(self.snap(), 0)
        self.assertEqual(self.snap(), 0)                                                             # 同一時刻再跑 → 等滿 3.2 秒
        self.assertAlmostEqual(self.clk.slept[-1], 3.2)

    def test_append_only_refuses_changed_snapshot(self):
        self.seed(); self.clone()
        self.assertEqual(self.snap(), 0)
        r = rows(os.path.join(self.out, 'first_seen.csv'))[0]
        os.remove(os.path.join(self.out, 'first_seen.csv'))                                         # 模擬紀錄遺失後重跑
        with open(os.path.join(self.out, r['snapshot']), 'ab') as fh:
            fh.write(b'x')
        self.clk.sleep(10)
        with self.assertRaises(L.Refuse):
            self.snap()

    def test_partial_clone_missing_blobs_fetched_once(self):
        """blob:none 部分 clone：缺的內容一次批次抓回（第 2 次網路動作），--no-fetch 時只剩這一次。"""
        self.seed()
        self.g('config', 'uploadpack.allowFilter', 'true')
        self.cl = os.path.join(self.d, 'clone')
        self.g('clone', '-q', '--no-checkout', '--filter=blob:none', 'file://' + self.up, self.cl, cwd=self.d)
        git = L.Git(self.cl, expect_url='file://' + self.up)
        self.assertTrue(git.missing([git.ls(git.tip()[0], 'data/universe/chtm')['data/universe/chtm/2026-12-07.csv']]))
        self.assertEqual(L.Snap(self.out, git, self.clk, self.clk.sleep, '2026-12-01', fetch=False).run(), 0)
        self.assertEqual(jl(os.path.join(self.out, 'runs.jsonl'))[-1]['net_ops'], 1)
        self.assertEqual(len(rows(os.path.join(self.out, 'first_seen.csv'))), 2)

    def test_delisted_snapshot_and_prefetch(self):
        """delisted_meta 整檔快照（內容變才另存）；exright 等事件檔只補抓、不快照（併入同一次網路動作）。"""
        self.seed()
        self.commit({'data/meta/delisted.csv': 'delist_date,stock_id,name,asof,market\n2026-12-01,5555,y,2026-12-07,tpex\n',
                     'data/universe/exright/2026-12-07.csv': 'date,stock_id,x\n2026-12-07,0050,1\n'}, '2026-12-07T11:00:00Z')
        self.g('config', 'uploadpack.allowFilter', 'true')
        self.cl = os.path.join(self.d, 'clone')
        self.g('clone', '-q', '--no-checkout', '--filter=blob:none', 'file://' + self.up, self.cl, cwd=self.d)
        git = L.Git(self.cl, expect_url='file://' + self.up)
        tip = git.tip()[0]
        ex = git.ls(tip, 'data/universe/exright')['data/universe/exright/2026-12-07.csv']
        self.assertEqual(git.missing([ex]), [ex])
        self.assertEqual(L.Snap(self.out, git, self.clk, self.clk.sleep, '2026-12-01', fetch=False).run(), 0)
        self.assertEqual(git.missing([ex]), [])
        fs = rows(os.path.join(self.out, 'first_seen.csv'))
        dl = [r for r in fs if r['feed'] == 'delisted_meta']
        self.assertEqual((len(dl), dl[0]['data_date'], dl[0]['market']), (1, '2026-12-07', ''))
        self.assertFalse(any('exright' in r['upstream_path'] for r in fs))
        self.assertEqual(jl(os.path.join(self.out, 'runs.jsonl'))[-1]['prefetch_blobs'], 1)

    def test_lock(self):
        self.seed(); self.clone()
        os.makedirs(os.path.join(self.out, '.state'), exist_ok=True)
        open(os.path.join(self.out, '.state', '.lock'), 'w').close()
        with self.assertRaises(L.Refuse):
            self.snap()


if __name__ == '__main__':
    unittest.main()
