"""MON-17：C1 上限口徑（nav_hist[-1] 對原研究的開盤估總資產 eq）的必要性與影響（只 import longtool；掛勾自己寫）。
在 C1 主跑與 20 條路徑中，少檔月每次呼叫 size 時記錄 2u、0.14×nav_hist[-1]、0.14×eq（eq 在 2015-01-05 前為 NaN）。
另跑「eq 版上限」（原研究口徑；2015 前 eq 是 NaN 時 Python min 會默默不設上限）20 條，看訓練段／驗證段判定量會不會變（描述）。"""
import sys, json, gc, math
from pathlib import Path
import numpy as np
MON = Path(__file__).resolve().parent; AG = MON.parent.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T  # noqa: E402
P, U = T.panel()
D2015 = np.datetime64('2015-01-05')


def mk(mode, log):
    rec = {}

    def sel(c):
        rec[int(c.k)] = len(c.default_targets); return None

    def size(c):
        n = rec.get(int(c.t) - 1)
        if n is None or not (1 <= n <= 2):
            return c.u
        nh = 0.14 * float(c.nav_hist[-1]); eq = 0.14 * float(c.eq) if c.eq is not None else float('nan')
        log.append(dict(pre2015=bool(np.datetime64(c.date) < D2015), two_u=2 * c.u, cap_nav=nh, cap_eq=eq, u_over_nav=c.u / float(c.nav_hist[-1])))
        if mode == 'nav':
            return min(2.0 * c.u, nh)
        return min(2.0 * c.u, eq)          # 原研究口徑；eq 為 NaN 時 min 回傳 2u（上限被跳過）
    return dict(selector=sel, size=size)


def win(nav, a, b):
    idx = nav.index; m = (idx >= a) & (idx <= b); i0 = np.flatnonzero(m)[0]; i1 = np.flatnonzero(m)[-1]
    s = nav.iloc[max(i0 - 1, 0):i1 + 1].to_numpy(float); return (s[-1] / s[0]) ** (245 / (len(s) - 1)) - 1


out = {}
res = {'nav': [], 'eq': [], 'cur': []}
logs = {'nav': [], 'eq': []}
for s in range(4):
    for cap in (6e5, 8e5, 1e6, 1.5e6, 2e6):
        for mode in ('nav', 'eq'):
            r = T.run(shift=s, capital=cap, **mk(mode, logs[mode]))
            res[mode].append((win(r.nav, '2008-01-01', '2018-12-31'), win(r.nav, '2019-01-01', '2026-10-31'))); del r
        r = T.run(shift=s, capital=cap); res['cur'].append((win(r.nav, '2008-01-01', '2018-12-31'), win(r.nav, '2019-01-01', '2026-10-31'))); del r
        gc.collect()
L = logs['nav']
pre = [x for x in L if x['pre2015']]; post = [x for x in L if not x['pre2015']]
out['calls_few'] = len(L); out['calls_pre2015'] = len(pre); out['eq_nan_pre2015'] = int(sum(math.isnan(x['cap_eq']) for x in pre))
out['cap_binds_nav'] = int(sum(x['cap_nav'] < x['two_u'] for x in L)); out['cap_binds_nav_pre2015'] = int(sum(x['cap_nav'] < x['two_u'] for x in pre))
out['two_u_over_nav'] = dict(median=float(np.median([x['two_u'] / (x['cap_nav'] / 0.14) for x in L])), max=float(max(x['two_u'] / (x['cap_nav'] / 0.14) for x in L)))
out['post2015_target_rel_diff_nav_vs_eq'] = dict(median=float(np.median([abs(min(x['two_u'], x['cap_nav']) / min(x['two_u'], x['cap_eq']) - 1) for x in post])),
                                                  max=float(max(abs(min(x['two_u'], x['cap_nav']) / min(x['two_u'], x['cap_eq']) - 1) for x in post)))
for mode in ('nav', 'eq'):
    a = np.array(res[mode]); c = np.array(res['cur'])
    out[f'C1_{mode}cap'] = dict(train_paired_median=float(np.median((a[:, 0] - c[:, 0]) * 100)), train_n_ge025=int(((a[:, 0] - c[:, 0]) * 100 >= 0.25).sum()),
                               train_median_minus=float((np.median(a[:, 0]) - np.median(c[:, 0])) * 100),
                               valid_paired_median=float(np.median((a[:, 1] - c[:, 1]) * 100)), valid_npos=int(((a[:, 1] - c[:, 1]) > 1e-12).sum()))
print(json.dumps(out, ensure_ascii=False, indent=1))
json.dump(out, open(MON / 'cap_check.json', 'w'), ensure_ascii=False, indent=1)
