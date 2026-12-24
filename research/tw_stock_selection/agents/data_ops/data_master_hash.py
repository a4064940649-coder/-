#!/usr/bin/env python3
"""資料組 D-350：資料總表的輕量實測。對清單上每一項（檔或資料夾）算檔數、位元組、sha256、最後修改時間。
- 單檔：sha256。資料夾：逐檔 sha256 後，以「相對路徑<TAB>sha256」排序串接再算一次 sha256，記為 dir_digest。
- 一律串流讀，不載入記憶體；不讀 runs.jsonl、__pycache__、.git；git clone 只記 HEAD。不連網、不改任何檔。
用法：python3 -I -B data_master_hash.py <研究目錄> <輸出 json>"""
import sys, os, json, hashlib, subprocess, time
RS, OUT = sys.argv[1:3]
HOME = '/home/user'
SP1 = '/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad'
SP2 = '/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad'
SKIP = {'runs.jsonl'}
ITEMS = [
    # 日 K
    'raw/pre2015', 'raw/ext_tpex_hist', 'raw/tsd_extra/daily', 'raw/tsd_extra_inc/7e6e6ed4/daily', 'raw/tsd_extra_rev/7e6e6ed4',
    'raw/tsd_extra_new/7e6e6ed4/daily_early', 'data_panel', 'raw/ext_vendor/scratchpad_eng_cache', 'agents/data_ops/dataver/PX-U1',
    'agents/data_ops/PX_GAP_2007_2014.csv', 'raw/tsd_extra_new/7e6e6ed4/pricelimit_twse', 'raw/tsd_extra_new/7e6e6ed4/pricelimit_tpex',
    'raw/tsd_extra_new/7e6e6ed4/daytrade_twse', 'raw/tsd_extra_new/7e6e6ed4/daytrade_tpex',
    SP1 + '/eng/cache', SP1 + '/offfix/cache', SP2 + '/s75/cache_cont', SP2 + '/s75/cache_is', SP2 + '/s154/cache_ext', SP1 + '/panel',
    # 月營收
    'raw/ext_vendor/niklavsd', 'raw/revenue_strategy', HOME + '/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv',
    'agents/data_ops/dataver/REV-U1', 'agents/data_ops/dataver/REV-U2', 'agents/data_ops/dataver/union_20261223',
    'raw/tsd_extra/revenue_raw', 'raw/tsd_extra_inc/7e6e6ed4/revenue_raw', 'raw/tsd_extra_new/7e6e6ed4/revenue_filed',
    'agents/o_rev_survivorship/src_taiwanan.csv', 'raw/alt/upstream_revenue_delisted', 'raw/ext_vendor/chijiun_mops_monthly',
    'agents/s16_surge_otc/rev_patch_otc_201810.csv', 'raw/ext_vendor/chijiun', 'raw/official/mops_revenue', 'raw/official/mopsfin_opendata',
    # 除權息與減資
    'raw/twt49u', 'agents/data_ops/dataver/DIV-U1', 'raw/twse_reduce', 'raw/tsd_extra/otc_exright', 'raw/tsd_extra/otc_reduce',
    'raw/tsd_extra/otc_parvalue', 'raw/tsd_extra_new/7e6e6ed4/events_raw', 'raw/official_snapshots', 'raw/official/twse_exright',
    'raw/official/tpex_exdailyq',
    # 季報
    'raw/tsd_extra/fs_xbrl', 'raw/tsd_extra/bs_hist', 'raw/tsd_extra/rd_hist', 'raw/tsd_extra/filing_dates',
    'agents/o_pead_margin_surprise_low_attention/data',
    # 籌碼
    'raw/tsd_extra/inst_twse', 'raw/tsd_extra/inst_tpex', 'raw/tsd_extra/inst_twse_early', 'raw/tsd_extra/margin_twse',
    'raw/tsd_extra/margin_tpex', 'raw/tsd_extra/margin_tpex_early', 'raw/tsd_extra/sbl_twse', 'raw/tsd_extra/sbl_tpex',
    'raw/tsd_extra/instamt_twse_market', 'raw/tsd_extra/instamt_tpex_market', 'raw/tsd_extra/instamt_twse_market_early',
    'raw/tsd_extra/marginmkt_twse_market', 'raw/tsd_extra/marginmkt_twse_market_early', 'raw/tsd_extra/marginratio_notices_twse',
    'raw/tsd_extra/per_twse', 'raw/tsd_extra/per_tpex', 'raw/tsd_extra/per_twse_early', 'raw/tsd_extra/per_tpex_early',
    'raw/tsd_extra/breadth_twse', 'raw/tsd_extra/tdcc', 'raw/tsd_extra/tdcc_summary', 'raw/ext_ownership',
    # 處置／注意／全額交割／變更交易／停牌
    'raw/tsd_extra/fulldelivery_twse', 'raw/tsd_extra/chtm_tpex', 'raw/tsd_extra/stophalt', 'raw/tsd_extra/tib_twse',
    'agents/o_disposal_list_pit_audit_pkl18/data', 'agents/c4d/disp_pipeline', 'agents/c4d/disp_openapi',
    # 0050、指數、利率、日曆
    'raw/e50_tr_official', 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', 'raw/ext_vendor/jonatw',
    HOME + '/jonatw/finlab-txd/data/raw/etf_0050.csv', HOME + '/jonatw/finlab-txd/data/raw/taiex_twii.csv',
    'raw/ext_macro', 'raw/official/cbc_a13rate', 'raw/ext_ownership/trading_days.txt', 'agents/data02_collect/trading_days_twse_2004_2026.txt',
    'raw/official/twse_holiday', 'raw/official/tpex_holiday',
    # 期限例外、產業、下市
    'raw/rev_deadline_exceptions', HOME + '/stevenhsiehsheng-ctrl/tw-stock-screener/data/stock_list.csv', 'raw/ext_vendor/stevenhsiehsheng-ctrl',
    'raw/tsd_extra_new/7e6e6ed4/meta_lists', 'agents/industry/delist_reason', 'raw/official/twse_openapi_delist',
    # 官方開放資料每日存檔與其他官方
    'raw/official/openapi_daily', 'raw/ext_daily_snapshot', 'raw/official/twse_openapi', 'raw/official/tpex_openapi', 'raw/official/twse_mi_index',
    'raw/ext_events', 'raw/ext_cb', 'raw/ext_taifex', 'raw/ext_usmkt', 'raw/ext_macro_vintage', 'raw/oddlot_intraday_twse', 'raw/official',
]
CLONES = ['raw/jb7k6295r7-bot_tw-stock-data', SP1 + '/tsd']

def fsha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()

res = {}
t0 = time.time()
for it in ITEMS:
    p = it if it.startswith('/') else os.path.join(RS, it)
    e = {'path': it, 'exists': os.path.exists(p)}
    if not e['exists']:
        res[it] = e; continue
    if os.path.isfile(p):
        st = os.stat(p); e.update(kind='file', files=1, bytes=st.st_size, sha256=fsha(p), mtime=time.strftime('%Y-%m-%d', time.localtime(st.st_mtime)))
    else:
        lines = []; nb = 0; mt = 0
        for root, dirs, fs in os.walk(p):
            dirs[:] = sorted(d for d in dirs if d not in ('__pycache__', '.git'))
            for f in sorted(fs):
                if f in SKIP:
                    continue
                q = os.path.join(root, f)
                if os.path.islink(q) or not os.path.isfile(q):
                    continue
                st = os.stat(q); nb += st.st_size; mt = max(mt, st.st_mtime)
                lines.append(f'{os.path.relpath(q, p)}\t{fsha(q)}')
        lines.sort()
        e.update(kind='dir', files=len(lines), bytes=nb, dir_digest=hashlib.sha256('\n'.join(lines).encode()).hexdigest(),
                 mtime=time.strftime('%Y-%m-%d', time.localtime(mt)) if mt else None)
    res[it] = e
for c in CLONES:
    p = c if c.startswith('/') else os.path.join(RS, c)
    env = dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1')
    try:
        head = subprocess.run(['git', '--no-optional-locks', '-C', p, 'rev-parse', 'HEAD'], capture_output=True, text=True, env=env, check=True).stdout.strip()
        cnt = subprocess.run(['git', '--no-optional-locks', '-C', p, 'count-objects', '-v'], capture_output=True, text=True, env=env, check=True).stdout
        res[c] = {'path': c, 'exists': True, 'kind': 'git_clone', 'head': head, 'count_objects': cnt.strip().replace('\n', '; ')}
    except Exception as ex:
        res[c] = {'path': c, 'exists': os.path.exists(p), 'kind': 'git_clone', 'error': str(ex)[:200]}
res['_meta'] = {'seconds': round(time.time() - t0, 1), 'when': time.strftime('%Y-%m-%d %H:%M %Z')}
json.dump(res, open(OUT, 'w'), ensure_ascii=False, indent=1)
print(json.dumps(res['_meta']))
