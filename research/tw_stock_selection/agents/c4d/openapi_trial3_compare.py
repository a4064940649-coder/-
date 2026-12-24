#!/usr/bin/env python3
"""C4-D 開放資料第三次試窗（D-322）比對程式：只核本窗（08:15 時段，台北 09:10～09:21）2 個請求。
由 agents/c4d/OPENAPI_LIVE_TRIAL_PLAN.txt 第四節 3 的比對程式（12-21～12-24 用過的舊版，原文不改）另存修改：
  - WIN 只留 08:15 一窗，時間 09:10～09:21（附錄 A1）；C1 應為 2 個請求（附錄 A2）；
  - C6 找不到同日 08:52 snap.sh 存檔時記「資料不足」，判定為「未完成」、rc 3，不得當通過（MON_C4D_OPENAPI_TRIAL3 三之 2 C6）；
  - C8 另印一行：前一交易日 pit_gap 屬預期結果（附錄 A4）。
  - C5、C6 只核 status ok 的請求（失敗的請求已在 C1 判不通過，沒有本文可核；舊版遇到失敗請求會在 C5 中斷）；status ok 但沒有 raw_path 者在 C5 判不通過（MON P1）。
  其餘逐行同舊版。只讀試跑目錄、snap.sh 存檔、舊 disp_pipeline/runs.jsonl；不寫任何檔、不連網。受試工具三支不改、不加重試。
用法：python3 -I -B agents/c4d/openapi_trial3_compare.py <試跑目錄> <台北日 YYYY-MM-DD> agents/c4d/disp_openapi
結束碼：0 本窗通過；2 待說明（見 NOTE）；3 未完成（資料不足）；1 不通過。"""
import sys, os, json, csv, gzip, hashlib, io, contextlib, datetime as dt
T, DATE, SNAP = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, 'agents/c4d/tools')
import c4d_disp_fetch as F, c4d_disp_openapi as O, c4d_disp_verify_openapi as VO
TPE = O.TPE
WIN = {'08:15': ('09:10', '09:21')}   # 第三次試窗只試 08:15 時段（附錄 A1）
PAIR = {'twse': 'twse_punish', 'tpex': 'tpex_disposal'}
ts = lambda s: dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
bad, note, insufficient = [], [], []
def chk(ok, msg):
    print(('PASS ' if ok else 'FAIL ') + msg)
    if not ok:
        bad.append(msg)
runs = [json.loads(x) for x in open(os.path.join(T, 'runs.jsonl'), encoding='utf-8') if x.strip()]
req = [r for r in runs if r.get('requested')]
chk(len(req) == 2, f'C1 實際請求數 {len(req)}（應為 2：本窗兩站各 1）')
for slot in WIN:
    for m in PAIR:
        x = [r for r in req if r['slot'] == slot and r['market'] == m]
        chk(len(x) == 1 and x[0]['status'] == 'ok' and str(x[0]['http']) == '200' and str(x[0]['curl_rc']) == '0',
            f'C1 {slot} {m}：' + (f"status={x[0]['status']} http={x[0]['http']} curl_rc={x[0]['curl_rc']}" if len(x) == 1 else f'{len(x)} 筆'))
chk(all(r['status'] not in ('refused_duplicate', 'blocked') for r in runs), 'C1 無 refused_duplicate／blocked 紀錄')
chk(all((r['host'], r['url']) == O.ENDPOINTS[r['market']] for r in req), 'C2 主機與 URL 只含兩個白名單端點')
st = sorted(ts(r['start_utc']) for r in req)
g = [float(r['gap_prev_start_s']) for r in req if r.get('gap_prev_start_s') not in (None, '')]
chk(bool(g) and min(g) >= 3.2, f'C3 runs.jsonl gap_prev_start_s 最小 {min(g, default=-1):.2f} 秒（≥ 3.2）')
for r in req:
    lt = ts(r['start_utc']).astimezone(TPE)
    a, b = WIN[r['slot']]
    chk(lt.date().isoformat() == DATE and a <= lt.strftime('%H:%M') < b, f"C4 {r['slot']} {r['market']} 台北 {lt:%Y-%m-%d %H:%M:%S} 在試跑窗 {a}～{b}")
man = [r for r in csv.DictReader(open(os.path.join(SNAP, 'MANIFEST.csv'), encoding='utf-8'))]
snap_t = sorted({dt.datetime.strptime(r['utc'], '%Y%m%dT%H%M%SZ').replace(tzinfo=dt.timezone.utc) for r in man})
day = [t for t in snap_t if t.astimezone(TPE).date().isoformat() == DATE]
dmin = min((abs((a - b).total_seconds()) for a in st for b in day), default=None)
chk(dmin is None or dmin >= 600, f'C4 與同日 snap.sh 啟動時刻最小距離 {"無紀錄" if dmin is None else f"{dmin/60:.1f} 分"}（≥ 10 分）')
OLD = 'agents/c4d/disp_pipeline/runs.jsonl'
old = [json.loads(x) for x in open(OLD, encoding='utf-8') if x.strip()] if os.path.exists(OLD) else []
old = [ts(r['ts']) for r in old if r.get('requested') and r.get('ts') and 'www.tpex.org.tw' in (r.get('url') or '')
       and ts(r['ts']).astimezone(TPE).date().isoformat() == DATE]
tp = [ts(r['start_utc']) for r in req if r['market'] == 'tpex']
omin = min((abs((a - b).total_seconds()) for a in tp for b in old), default=None)
chk(omin is None or omin >= 60, f'C4 與同日舊工具 www.tpex.org.tw 請求最小距離 {"無紀錄" if omin is None else f"{omin/60:.1f} 分"}（≥ 1 分；同主機相鄰請求 ≥ 3.2 秒）')
if not day:
    insufficient.append(f'MANIFEST.csv 無 {DATE} 的 snap.sh 紀錄：C6 無法比對（資料不足）')
okreq = [r for r in req if r.get('status') == 'ok']   # 失敗的請求已在 C1 判 FAIL，沒有本文可核；C5、C6 只核成功的（MON P1：成功但沒有原始檔不得略過）
for r in okreq:
    if not r.get('raw_path'):
        chk(False, f"C5 {r['slot']} {r['market']} status ok 但沒有 raw_path"); continue
    p = os.path.join(T, r['raw_path'])
    body = gzip.decompress(open(p, 'rb').read())
    first = open(p + '.sha256', encoding='utf-8').readline().split()[0]
    chk(hashlib.sha256(body).hexdigest() == first == r['raw_sha256'], f"C5 {r['slot']} {r['market']} raw 本文 sha 與 .sha256、runs 相符")
chk(not os.path.exists(O.PIPELINE_DIR), 'C7 正式目錄 agents/c4d/disp_openapi_pipeline 不存在（未寫入）')
y = int(DATE[:4]); hol, miss = F.load_holidays([y, y + 1])
for r in okreq:
    if not r.get('raw_path'):
        continue   # 已在 C5 判不通過
    rt = ts(r['start_utc'])
    cand = [t for t in day if t <= rt + dt.timedelta(minutes=60)]
    if not cand:
        insufficient.append(f"C6 {r['slot']} {r['market']}：無可比對的同日 snap.sh 檔（資料不足）"); continue
    t0 = min(cand, key=lambda t: abs((t - rt).total_seconds()))
    f = os.path.join(SNAP, 'raw', f"{t0:%Y%m%dT%H%M%SZ}_{PAIR[r['market']]}.json")
    if not os.path.exists(f):
        insufficient.append(f"C6 {r['slot']} {r['market']}：snap.sh {t0:%H:%M}Z 無 {PAIR[r['market']]} 檔（資料不足）"); continue
    sb = open(f, 'rb').read()
    rows, _, _ = O.parse_openapi(r['market'], sb, hol, miss)
    ks = {tuple(x[c] for c in O.KEY_COLS) for x in rows}
    kt = {tuple(x[c] for c in O.KEY_COLS) for x in csv.DictReader(open(os.path.join(T, r['snapshot']), encoding='utf-8'))}
    same = hashlib.sha256(sb).hexdigest() == r['raw_sha256']
    only_t = sorted(k[2] for k in kt - ks); only_s = sorted(k[2] for k in ks - kt)
    msg = (f"C6 {r['slot']} {r['market']} vs snap.sh 台北 {t0.astimezone(TPE):%H:%M}：本文{'相同' if same else '不同'}、鍵數 {len(kt)}/{len(ks)}、"
           f"只在試跑 {len(only_t)}（公告日 {only_t}）、只在 snap.sh {len(only_s)}（公告日 {only_s}）")
    if kt == ks:
        print('PASS ' + msg)
    else:
        print('EXPLAIN ' + msg); note.append(msg + ' → 須逐鍵說明（時差內 API 更新者可接受）')
prev = O.prev_bd(dt.date.fromisoformat(DATE), hol).isoformat()
b = io.StringIO()
with contextlib.redirect_stdout(b):
    rc = VO.main(['--from', prev, '--to', DATE, '--summary', '--coverage'], _pipeline=T, _now=(ts(os.environ['TRIAL_NOW']) if os.environ.get('TRIAL_NOW') else None))
out = b.getvalue(); print(out)
chk(rc == 0 and '重算比對：不一致 0' in out, f'C8 c4d_disp_verify_openapi --summary --coverage（試跑目錄）rc={rc}、重算不一致 0')
print('NOTE C8：本窗在 09:00 之後才取得，試跑目錄的前一交易日在 coverage 顯示 pit_gap，屬預期結果，不判（附錄 A4）')
print('\n'.join('NOTE ' + n for n in note))
print('\n'.join('INSUFFICIENT ' + n for n in insufficient))
print('判定：' + ('不通過（' + '；'.join(bad) + '）' if bad else ('未完成（C6 資料不足，不得當通過）' if insufficient else ('待說明（見 NOTE）' if note else '通過（本窗）'))))
sys.exit(1 if bad else (3 if insufficient else (2 if note else 0)))
