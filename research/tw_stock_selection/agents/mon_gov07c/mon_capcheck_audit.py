#!/usr/bin/env python3
"""MON 抽核 R2008 CAPCHECK.json（寫於正式執行前，2026-12-24）。只讀 JSON 與雜湊檔，不跑引擎、不讀報酬。
  python3 -I -B mon_capcheck_audit.py            抽核正式檔
  python3 -I -B mon_capcheck_audit.py --selftest 合成資料自測"""
import sys, json, hashlib, re, math, copy
from pathlib import Path
R2 = Path(__file__).resolve().parents[1] / 'r2008_redo'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
CODE_OK = '9685ff718c2facb2eea3736656e2224ee44f742e1bfa1b3de665def0c9d36a28'
DEPS_OK = '831daf6a33eaf7da43491628c5965016c049eca742d557c321a3dfe9b481133b'
CAPS, SH = (100, 150, 200, 300, 500), (0, 1, 2, 3)
CELLS = [f'A{a}-B{b}-C{c}-D{d}' for a in (1, 2, 3) for b in (1, 2) for c in (1, 2, 3) for d in (1, 2)]
PATHS = [f'{c}萬|+{s}' for c in CAPS for s in SH]
JUDGE = [p for p in PATHS if int(p.split('萬')[0]) >= 200]
KEYS = {'#1_target_per_stock', '#2_lot_value', '#3_fill_ratio', '#3_pass', '#4_held_over_nominal', '#4b_in_list', '#4a_pass', '#4b_pass', '#4_pass',
        '#5_amt_lt_10m_share', '#6_participation', '#7_limits', '#8_disposal_hits', '#8_full_delivery', '#9_pass', '#11_min_fee',
        'n_buy_attempts', 'n_exec_days', 'excluded_from_3'}
D1_KEYS = {'#9_e50_lot_share', '#9_n_days_with_price'}
TOP = {'PREREG_sha256', 'PERIODS_sha256', 'dry', 'div', 'window', 'definitions', 'e50raw_pre2015_source', 'n_e50raw_pre2015', 'odd_lot', 'hashes', 'provenance',
       'note_1', 'cells', 'summary', 'runtime_s', 'maxrss_mb'}
BAD = re.compile(r'nav|cagr|sharpe|ret(urn)?s?$|pnl|mdd|code_list|codes|names?$|淨值|報酬|代號|名單$', re.I)


def audit(x):
    bad, half = [], []
    say = lambda c, m: None if c else bad.append(m)
    say(set(x) == TOP, f'頂層欄位不同：{sorted(set(x) ^ TOP)}')
    say(x['dry'] is False, 'dry 不是 false'); say(x['div'] == 'DIV-U1', '除權息口徑不是 DIV-U1')
    say(set(x['cells']) == set(CELLS), '不是剛好 36 格')
    flags, f4a, f4b, over10 = [], [], [], []
    for c, v in x['cells'].items():
        pv = v['paths']; d1 = c.endswith('D1')
        say(set(pv) == set(PATHS), f'{c} 路徑不是剛好 20 條')
        P = {}
        for p, o in pv.items():
            t = f'{c} {p}'
            say(set(o) == KEYS | (D1_KEYS if d1 else set()), f'{t} 欄位不同：{sorted(set(o) ^ (KEYS | (D1_KEYS if d1 else set())))}')
            r3 = o['#3_fill_ratio']; a3 = r3['all']
            say(set(r3) == {'all', 'seg1', 'seg2'} and r3['seg1']['n_days'] + r3['seg2']['n_days'] == a3['n_days'] == o['n_exec_days'], f'{t} #3 分段日數不合')
            ok3 = a3['median'] is not None and a3['median'] >= .6 and a3['share_ge60'] >= 2 / 3
            a, b = o['#4_held_over_nominal'], o['#4b_in_list']
            oka = a['n'] > 0 and a['median'] >= .8; okb = b['n'] > 0 and b['median'] is not None and b['median'] >= .8
            ok9 = (o.get('#9_e50_lot_share') is not None and o['#9_e50_lot_share'] >= 2 / 3) if d1 else True
            for k, w in (('#3_pass', ok3), ('#4a_pass', oka), ('#4b_pass', okb), ('#4_pass', oka and okb), ('#9_pass', ok9)):
                say(o[k] is bool(w), f'{t} {k} 與重算不同')
            say(b['n'] + b['n_months_offlist_full_not_counted'] == a['n'], f'{t} #4 (B) 有效月＋剔除月 ≠ (A) 月數')
            if 2 * b['n'] < a['n']:
                half.append((c, p, b['n'], a['n']))
            rng = [a3['median'], a3['min'], a3['share_ge60'], b['median'], b['min'], *o['#5_amt_lt_10m_share'].values(), *o['#6_participation'].values(), o.get('#9_e50_lot_share')]
            say(all(z is None or (math.isfinite(z) and -1e-9 <= z <= 1 + 1e-9) for z in rng), f'{t} 有比例超出 0～1')
            say((o['#6_participation']['share_amt_over_0_34pct'] or 0) >= (o['#6_participation']['share_amt_over_1pct'] or 0) - 1e-12, f'{t} #6 兩欄大小相反')
            say(all(z >= 0 for z in [*o['#7_limits'].values(), *o['excluded_from_3'].values(), o['#8_disposal_hits']]), f'{t} 次數為負')
            say(o['#11_min_fee']['n_lt_23392'] <= o['#11_min_fee']['n_lt_50125'] <= o['n_buy_attempts'], f'{t} #11 筆數不合')
            if (o['#5_amt_lt_10m_share']['all'] or 0) > .1:
                over10.append((c, p))
            P[p] = (bool(ok3 and oka and okb and ok9), bool(oka), bool(okb))
        fail = [p for p in JUDGE if not P[p][0]]
        say(v['capacity_unexecutable'] is bool(fail), f'{c} 旗標與重算不同')
        say(sorted(v['failed_judge_paths']) == sorted(fail), f'{c} failed_judge_paths 不同')
        say(sorted(v['note_100w_fail']) == sorted(p for p in PATHS if p.startswith('100萬') and not P[p][0]), f'{c} note_100w_fail 不同')
        for i, k, acc in ((1, 'failed_judge_paths_4a', f4a), (2, 'failed_judge_paths_4b', f4b)):
            q = [p for p in JUDGE if not P[p][i]]; say(sorted(v[k]) == sorted(q), f'{c} {k} 不同')
            if q:
                acc.append(c)
        if fail:
            flags.append(c)
    s = x['summary']; n1 = sum(c.endswith('D1') for c in flags); n2 = len(flags) - n1
    want = dict(n_flagged=len(flags), flagged_D1=n1, flagged_D2=n2, D2_2_a_condition=n1 - n2 >= 3, all_36_flagged=len(flags) == 36)
    for k, w in want.items():
        say(s[k] == w, f'summary.{k} 不同')
    for k, w in (('flagged', flags), ('flagged_by_4a', f4a), ('flagged_by_4b', f4b)):
        say(sorted(s[k]) == sorted(w), f'summary.{k} 不同')

    def walk(o, path=''):
        if isinstance(o, dict):
            for k, w in o.items():
                if not path.startswith(('/hashes', '/provenance')) and BAD.search(str(k)):
                    bad.append(f'可疑欄名 {path}/{k}')
                walk(w, f'{path}/{k}')
        elif isinstance(o, list):
            for w in o:
                walk(w, path)
        elif isinstance(o, str) and path.startswith('/cells') and re.fullmatch(r'\d{4,6}[A-Z]?', o):
            bad.append(f'疑似代號字串 {path}')
    walk(x)
    return bad, half, dict(want, flagged_by_4a=len(f4a), flagged_by_4b=len(f4b), n_paths_5_over_10pct=len(over10), cells_5_over_10pct=sorted({c for c, _ in over10}))


def fake():
    def one(d1):
        o = {'#1_target_per_stock': dict(min=1., median=2., c_account_ratio_median=.9, c_account_ratio_min=.1), '#2_lot_value': dict(median=1., p75=2., p90=3.),
             '#3_fill_ratio': {k: dict(median=.9, min=.1, share_ge60=.9, n_days=n) for k, n in (('all', 100), ('seg1', 50), ('seg2', 50))}, '#3_pass': True,
             '#4_held_over_nominal': dict(median=1., min=.5, n=100), '#4b_in_list': dict(median=.9, min=.1, n=90, n_months_offlist_full_not_counted=10),
             '#4a_pass': True, '#4b_pass': True, '#4_pass': True, '#5_amt_lt_10m_share': dict(all=.05, seg1=.1, seg2=0.), '#6_participation': dict(share_amt_over_1pct=.1, share_amt_over_0_34pct=.2),
             '#7_limits': dict(a=1), '#8_disposal_hits': 0, '#8_full_delivery': '未排除', '#9_pass': True, '#11_min_fee': dict(n_lt_50125=5, n_lt_23392=1, fee_share_28=0., fee_share_60=0.),
             'n_buy_attempts': 200, 'n_exec_days': 100, 'excluded_from_3': dict(noslot=1, noopen=0, limup=2)}
        if d1:
            o.update({'#9_e50_lot_share': .9, '#9_n_days_with_price': 100})
        return o
    x = {k: None for k in TOP}; x.update(dry=False, div='DIV-U1', hashes={}, provenance={}, definitions='')
    x['cells'] = {c: dict(gid='G', paths={p: one(c.endswith('D1')) for p in PATHS}, capacity_unexecutable=False, failed_judge_paths=[], note_100w_fail=[], failed_judge_paths_4a=[], failed_judge_paths_4b=[]) for c in CELLS}
    x['summary'] = dict(n_flagged=0, flagged=[], flagged_by_4a=[], flagged_by_4b=[], flagged_D1=0, flagged_D2=0, D2_2_a_condition=False, all_36_flagged=False)
    return x


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        g = fake(); assert audit(g)[0] == [], audit(g)[0][:3]

        def t(f):
            y = copy.deepcopy(g); f(y['cells']['A1-B1-C3-D1']['paths']['500萬|+3'], y); return audit(y)
        assert t(lambda o, y: o['#3_fill_ratio']['all'].update(median=.59))[0]
        assert t(lambda o, y: o['#4b_in_list'].update(median=.79))[0]
        assert t(lambda o, y: o.update({'#9_e50_lot_share': .66}))[0]
        assert t(lambda o, y: o.update(cagr=.1))[0]
        r = t(lambda o, y: o['#4b_in_list'].update(n=49, n_months_offlist_full_not_counted=51)); assert not r[0] and len(r[1]) == 1
        assert t(lambda o, y: y['summary'].update(flagged_D1=1))[0]
        print('selftest ok'); sys.exit()
    f = R2 / 'CAPCHECK.json'; x = json.loads(f.read_text())
    bad, half, info = audit(x); h = sha(f)
    for c, m in ((sha(R2 / 'CODE.sha256') == CODE_OK, '現行 CODE.sha256'), (sha(R2 / 'DEPS.sha256') == DEPS_OK, '現行 DEPS.sha256'),
                 (x['provenance'].get('CODE_sha256') == CODE_OK, '檔內 CODE'), (x['provenance'].get('DEPS_sha256') == DEPS_OK, '檔內 DEPS'),
                 (x['PREREG_sha256'] == sha(R2 / 'PREREG.txt'), 'PREREG'), (x['PERIODS_sha256'] == sha(R2 / 'PERIODS.txt'), 'PERIODS'),
                 ((R2 / 'CAPCHECK.sha256').exists() and (R2 / 'CAPCHECK.sha256').read_text().split()[0] == h, 'CAPCHECK.sha256'),
                 (sha(R2 / x['hashes']['e50raw_series_file']) == x['hashes']['e50raw_series_sha256'], '0050 收盤序列')):
        if not c:
            bad.append(f'雜湊不符：{m}')
    print('CAPCHECK.json', h); print('不符', len(bad)); [print('  ', b) for b in bad[:40]]
    print('彙總重算', json.dumps(info, ensure_ascii=False)); print('(B) 有效月數不到一半的格與路徑', len(half)); [print('  ', *q) for q in half]
