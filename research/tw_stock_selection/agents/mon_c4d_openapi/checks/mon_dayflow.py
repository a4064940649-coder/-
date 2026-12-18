"""MON 完整日流程：試跑目錄 --init-mode → D 18:30 → D 21:30 → D+1 08:15 → verify --summary --coverage（假傳輸層；不連網）。"""
import sys, os, json, io, contextlib, socket, datetime as dt, shutil
TREE, RAWC, OUT = sys.argv[1:4]
sys.path.insert(0, os.path.join(TREE, 'agents/c4d/tools'))
socket.socket.connect = lambda *a, **k: (_ for _ in ()).throw(OSError('MON: network denied'))
import c4d_disp_openapi as O, c4d_disp_verify_openapi as VO
class NoSub:
    def run(self, *a, **k): raise RuntimeError('subprocess disabled')
O.subprocess = NoSub()
HOL = os.path.join(TREE, 'raw/official/twse_holiday'); TPE = dt.timezone(dt.timedelta(hours=8))
tw = open(os.path.join(RAWC, '20261218T121922Z_twse_punish.json'), 'rb').read()
tp = open(os.path.join(RAWC, '20261218T121922Z_tpex_disposal.json'), 'rb').read()
# D+1 08:15：兩市各加一列 D（2026-12-21）公告、D+1 起的事件（模擬 API 於深夜更新）
twl = json.loads(tw); tpl = json.loads(tp)
x = dict(twl[0]); x.update(Date='1151221', Code='9999', DispositionPeriod='115/12/22～115/12/28',
    Detail=x['Detail'].replace('自民國一百十五年十二月十八日起至一百十五年十二月二十四日﹝五個營業日', '自民國一百十五年十二月二十二日起至一百十五年十二月二十八日﹝五個營業日'))
y = dict(tpl[0]); y.update(Date='1151221', SecuritiesCompanyCode='9998', DispositionPeriod='1151222~1151229',
    DisposalCondition=y['DisposalCondition'].replace('115/12/18', '115/12/21').replace('8272', '9998').replace('自115年12月21日起5個營業日(115年12月21日至115年12月28日)', '自115年12月22日起5個營業日(115年12月22日至115年12月29日)'))
tw2 = json.dumps(twl + [x], ensure_ascii=False).encode(); tp2 = json.dumps(tpl + [y], ensure_ascii=False).encode()
st = dict(t=0.0, body={'openapi.twse.com.tw': tw, 'www.tpex.org.tw': tp}, calls=[])
def transport(url):
    h = url.split('/')[2]; st['calls'].append((h, st['t'], url)); st['t'] += 0.8
    return dict(code='200', ctype='application/json', body=st['body'][h], rc=0, err='', headers={'date': 'x'})
clock = lambda: st['t']
def sleep(s): st['t'] += s
def at(s): st['t'] = dt.datetime.fromisoformat(s).replace(tzinfo=TPE).timestamp()
shutil.rmtree(OUT, ignore_errors=True)
print(O.main(['--out', OUT, '--init-mode', 'forward_openapi']))
for slot, when in (('18:30', '2026-12-21T18:30:20'), ('21:30', '2026-12-21T21:30:15'), ('08:15', '2026-12-22T08:15:30')):
    if slot == '08:15':
        st['body'] = {'openapi.twse.com.tw': tw2, 'www.tpex.org.tw': tp2}
    at(when); b = io.StringIO()
    with contextlib.redirect_stdout(b):
        rc = O.main(['--out', OUT, '--slot', slot], transport=transport, clock=clock, sleep=sleep, holiday_dir=HOL)
    print(slot, 'rc', rc, '|', b.getvalue().strip())
print('requests', len(st['calls']), 'hosts', sorted({c[0] for c in st['calls']}), 'urls', sorted({c[2] for c in st['calls']}))
gaps = [round(st['calls'][i+1][1]-st['calls'][i][1], 3) for i in range(len(st['calls'])-1)]
print('min gap within run', min(g for g in gaps if g < 3600))
now = dt.datetime(2026, 12, 22, 1, 0, tzinfo=dt.timezone.utc)
for argv in (['--from', '2026-12-21', '--to', '2026-12-22', '--summary', '--coverage'],):
    b = io.StringIO()
    with contextlib.redirect_stdout(b):
        rc = VO.main(argv, _pipeline=OUT, _holiday_dir=HOL, _now=now)
    print('verify rc', rc); print(b.getvalue())
