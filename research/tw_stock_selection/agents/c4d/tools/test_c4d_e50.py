#!/usr/bin/env python3
"""c4d_e50_events.py 單元測試（合成資料：虛構日期與數值；本機假上游 git 倉庫；不連網、不讀真實價格）。
python3 -I -B -W error::ResourceWarning agents/c4d/tools/test_c4d_e50.py
"""
import csv, gzip, hashlib, os, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import c4d_e50_events as E  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'engine'))
import c4d_engine as ENG  # noqa: E402


def tree_sha(root):
    h = hashlib.sha256()
    for dp, dn, fn in sorted(os.walk(root)):
        dn.sort()
        for f in sorted(fn):
            p = os.path.join(dp, f)
            with open(p, 'rb') as fh:
                h.update(p.encode() + fh.read())
    return h.hexdigest()


class TestE50(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='c4d_e50_test_')
        self.env = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@t',
                        GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')
        self.up = os.path.join(self.d, 'tsd')
        self.g('init', '-q', '-b', 'main', self.up, cwd=self.d)
        self.tw = os.path.join(self.d, 'twt49u')
        self.dirs = dict(twt49u=self.tw, baseline=os.path.join(self.d, 'base', 'etf_0050_events.csv'), out=os.path.join(self.d, 'derived'))
        # TWT49U：一筆 0050 除息、一筆其他代號
        self.twt('2031/2031-01.csv.gz', [('2031-01-20', '0050', '10', '9', '1', '息'), ('2031-01-20', '1101', '5', '4', '1', '息')])
        self.commit({'data/universe/exright/2031-01-20.csv': 'date,stock_id,pre_close,ref_price,value\n2031-01-20,0050,10,9,1\n',
                     'data/universe/etfsplit/2031-03-02.csv': 'date,stock_id,pre_close,ref_price\n2031-03-02,0050,40,10\n'})

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def g(self, *a, cwd=None):
        r = subprocess.run(['git', *a], cwd=cwd or self.up, env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def commit(self, files):
        for p, body in files.items():
            fp = os.path.join(self.up, p); os.makedirs(os.path.dirname(fp), exist_ok=True)
            with open(fp, 'w', encoding='utf-8') as fh:
                fh.write(body)
        self.g('add', '-A'); self.g('commit', '-q', '-m', 'x')

    def twt(self, rel, rows):
        p = os.path.join(self.tw, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        with gzip.open(p, 'wt', encoding='utf-8') as fh:
            fh.write('date,code,prev_close,ref_price,value,type\n' + ''.join(','.join(r) + '\n' for r in rows))

    def baseline(self, rows):
        os.makedirs(os.path.dirname(self.dirs['baseline']), exist_ok=True)
        with open(self.dirs['baseline'], 'w', encoding='utf-8', newline='') as fh:
            w = csv.writer(fh, lineterminator='\n')
            w.writerow(['date', 'kind', 'prev_close', 'ref_price', 'value', 'factor', 'source', 'prev_close_matches_daily'])
            w.writerows(rows)

    def out(self):
        with open(os.path.join(self.dirs['out'], E.OUT_NAME), encoding='utf-8') as fh:
            return list(csv.DictReader(fh))

    def test_build_matches_baseline_and_engine_reads(self):
        self.baseline([['2031-01-20', '息', '10.0', '9.0', '1.0', repr(10 / 9), '兩者相同', '1']])
        before = (tree_sha(self.tw), tree_sha(os.path.dirname(self.dirs['baseline'])), tree_sha(self.up))
        self.assertEqual(E.main(['--tsd', self.up], self.dirs), 0)
        r = self.out()
        self.assertEqual([(x['date'], x['kind'], x['value'], x['factor'], x['source']) for x in r],
                         [('2031-01-20', '息', '1.0', repr(10 / 9), '兩者相同'), ('2031-03-02', '分割', '', '4.0', 'tsd事件檔')])
        self.assertEqual(list(r[0]), E.COLS)
        self.assertEqual(before, (tree_sha(self.tw), tree_sha(os.path.dirname(self.dirs['baseline'])), tree_sha(self.up)))   # 輸入只讀
        self.assertEqual(sorted(os.listdir(self.dirs['out'])), ['etf_0050_events.build.json', 'etf_0050_events.csv'])
        inp = ENG.Inputs.__new__(ENG.Inputs); inp.etf_events = {}; inp._csv = ENG.Inputs._csv.__get__(inp)
        ENG.Inputs._etf_events_from(inp, __import__('pathlib').Path(self.dirs['out']) / E.OUT_NAME, 'x')
        self.assertEqual(inp.etf_events[('2031-01-20', '息')]['cash'], 1.0)
        self.assertEqual(inp.etf_events[('2031-03-02', '分割')]['ratio'], 4)
        self.assertEqual(E.main(['--tsd', self.up], self.dirs), 0)                         # 再跑：無變化

    def test_history_mismatch_not_written(self):
        self.baseline([['2031-01-20', '息', '10.0', '9.0', '2.0', '2.0', 'x', '1']])         # 基準息值不同
        self.assertEqual(E.main(['--tsd', self.up], self.dirs), 4)
        self.assertFalse(os.path.exists(os.path.join(self.dirs['out'], E.OUT_NAME)))

    def test_event_removed_or_inserted_in_history_refused(self):
        self.baseline([['2031-01-20', '息', '10.0', '9.0', '1.0', repr(10 / 9), 'x', '1']])
        self.assertEqual(E.main(['--tsd', self.up], self.dirs), 0)
        self.commit({'data/universe/exright/2031-02-01.csv': 'date,stock_id,pre_close,ref_price,value\n2031-02-01,0050,10,9.5,0.5\n'})
        sha0 = tree_sha(self.dirs['out'])
        self.assertEqual(E.main(['--tsd', self.up], self.dirs), 4)                         # 插在既有事件中間（分割 03-02 之前）
        self.assertEqual(tree_sha(self.dirs['out']), sha0)

    def test_tail_event_appended(self):
        self.baseline([['2031-01-20', '息', '10.0', '9.0', '1.0', repr(10 / 9), 'x', '1']])
        self.assertEqual(E.main(['--tsd', self.up], self.dirs), 0)
        self.commit({'data/universe/exright/2031-07-21.csv': 'date,stock_id,pre_close,ref_price,value\n2031-07-21,0050,12,11.5,0.5\n'})
        self.assertEqual(E.main(['--tsd', self.up], self.dirs), 0)
        self.assertEqual([x['date'] for x in self.out()], ['2031-01-20', '2031-03-02', '2031-07-21'])

    def test_missing_blob_exit2(self):
        self.baseline([])
        self.g('config', 'uploadpack.allowFilter', 'true')
        cl = os.path.join(self.d, 'clone')
        self.g('clone', '-q', '--no-checkout', '--filter=blob:none', 'file://' + self.up, cl, cwd=self.d)
        self.assertEqual(E.main(['--tsd', cl], self.dirs), 2)
        self.assertFalse(os.path.exists(self.dirs['out']))

    def test_refuse_tsd_under_raw(self):
        self.assertEqual(E.main(['--tsd', os.path.join(E.ROOT, 'raw', 'jb7k6295r7-bot_tw-stock-data')], self.dirs), 2)   # D-089 C-1

    def test_refuse_output_under_raw(self):
        self.baseline([])
        self.assertEqual(E.main(['--tsd', self.up], dict(self.dirs, out=os.path.join(E.ROOT, 'raw', 'x_test_never'))), 2)
        self.assertFalse(os.path.exists(os.path.join(E.ROOT, 'raw', 'x_test_never')))


if __name__ == '__main__':
    unittest.main()
