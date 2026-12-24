#!/usr/bin/env python3
"""S-SURV 共用程式庫（PREREG.txt 3.1：「另寫 survlib.py，只負責把營收輸入換成指定版本」；不改 longlib、s10lib、longtool 或任何共用檔、已鎖程式）。
一律 python3 -I -B、nice 19。本檔不連網、不呼叫 git 寫入；寫檔只寫 scratchpad/s_surv（營收版本暫存檔，檔名含快取鍵）。

依據：PREREG（d43036929f05…）；寫程式前五問的判定 agents/mon_gov07c/MON_SSURV_CODE_Q.txt（commit fb21cea5；D-343）：
  ① 面板兩層都核：原料 eng/cache/panel_cs.npz e88c2642…（3.8 附表）＋成品 A（S75 cache_cont）panel 77a6aeee…／innov 940ce4b1…、
     B（S154 cache_ext）panel e631a671…／innov cbd2cf9b…；任一不符拒跑；成品不接受「逐陣列相同」替代。
  ② 主跑 B 的 K2：對 agents/rep_s154c 逐日淨值（4,916 日、每日差 < 0.01 元）與 697 筆交易逐筆比；三個數字照核；
     另把開張日改回 2006-01-02，對 S154 nav_ext_2006_2026.csv.gz 的 V_BRIDGE 逐日（≤ 0.01 元）。（寫在 surv.py accept）
  ③ 不用 longtool.surge_rt、不用 longtool.run()：rev_rule → _signal → simulate_lt 自己組；每個營收版本開一個獨立程序；RT 旁記營收檔 sha256（K4）。
  ④ Sb1：營收月 m ≥ L(c) 所在月往前 12 個月（含 L(c) 當月，共 13 個營收月）；m 晚於 L(c) 當月的補進鍵也延後並另列；L(c) 不存在者不延後、另列；C2 用同一定義。
  ⑤ VALIDATION_WINDOW_LOG.md 不列入門禁，執行紀錄寫下當時雜湊與 PREREG 所引 3fc708ae7776…。
  另：全帳 N 與 N_upper 一律讀帳尾（MT_SUPPLEMENT_v3 戊.3 (b)），不寫死。
自 agents/r2008_redo/r2008lib.py（sha256 123cb3ac223cf0ebdb02cb163968b4115d9bc8d7f64671f03f5df9e557dc6da7，commit 0759a41b；D-343 凍結版）**複製**以下函式的寫法
  （不 import、不修改該目錄）：Refuse、check_code、grep_forbidden、committed、run_log_*、refuse_if_exists、dry_seed、dry_dir、logret、mdd、sharpe245、cagr245、
  ledger_N、ledger_N_upper（M2 版）、make_selector 與 A／B／C／D 定義（R2-N、R2-U 用）。"""
import sys, math, hashlib, json, gzip, io, os, glob
from pathlib import Path
from types import SimpleNamespace
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent                 # agents/s_surv_bias
AG = H.parent
RS = AG.parent                                      # research/tw_stock_selection
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad')
WORK = SCR / 's_surv'
DV = AG / 'data_ops' / 'dataver'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()


def sha_stream(chunks):
    h = hashlib.sha256()
    for c in chunks:
        h.update(c)
    return h.hexdigest()


class _Cat(io.RawIOBase):
    """多個檔依序串接成一個唯讀串流（U2 的 part00＋part01；eng 原料的 20 段備份）。"""
    def __init__(self, paths):
        self.fs = [open(p, 'rb') for p in paths]; self.i = 0

    def readable(self):
        return True

    def readinto(self, b):
        while self.i < len(self.fs):
            n = self.fs[self.i].readinto(b)
            if n:
                return n
            self.fs[self.i].close(); self.i += 1
        return 0


def gunzip_bytes(paths):
    with gzip.GzipFile(fileobj=io.BufferedReader(_Cat(paths))) as g:
        return g.read()


# ================================================================ 1. 門禁
PREREG_SHA = 'd43036929f051a1794f3a8d29b4e575cc14c052066a7773605f3fd5fc090ea60'
VWL_PREREG_SHA = '3fc708ae77766ebbb17e70e5ec95baf230cf2826bf6501abbcf3b75aca505c4f'     # ⑤：只記錄，不擋
SB2_SHA = '54ed96b885ddae510a1ce817a4196058d19d2b18944f24f920bf051c24f4e244'
REV_N0 = Path('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv')
REV_EXT = SCR / 's154' / 'cache_ext' / 'tw_revenue_ext.csv'
U1_GZ = DV / 'REV-U1' / 'tw_revenue_U1.csv.gz'; U1_PROV = DV / 'REV-U1' / 'provenance_U1.csv.gz'
U2_PARTS = [DV / 'REV-U2' / 'tw_revenue_U2.csv.gz.part00', DV / 'REV-U2' / 'tw_revenue_U2.csv.gz.part01']; U2_PROV = DV / 'REV-U2' / 'provenance_U2.csv.gz'
DELIST = AG / 'industry' / 'delist_reason'
DELIST_JSON = RS / 'raw' / 'official' / 'twse_openapi_delist' / '20261223' / 'suspendListing.json'
F_DELISTED = RS / 'raw' / 'alt' / 'upstream_revenue_delisted' / '20261223' / 'revenue_delisted.csv'
REP = AG / 'rep_s154c'
DATA_FILES = {                                      # PREREG 3.8（撰寫時實測；2026-12-24 台北重測相同）＋ MON ①② 指定的參考檔。值＝(路徑, 全碼 sha256)
    'REV-N0 DATAVER.txt': (DV / 'REV-N0' / 'DATAVER.txt', '4b0a524f5223b09b458db87fafe4b7cd159126e746c48a00bf5eab32a322e41a'),
    'REV-N0 tw_revenue.csv': (REV_N0, '02657e7c415783020f16255d42f66b0d40d69823fa294113557be6f4584a3898'),
    'REV-N0 倉庫內 gz': (RS / 'raw' / 'revenue_strategy' / 'tw_revenue_ae3126d.csv.gz', 'dd86378273c140c7a6d98332fcd81a7bc12d82e9448487232306acec29dbbfab'),
    'S154 tw_revenue_ext.csv': (REV_EXT, '7f6df7de1034c10e636f52c6d2182c210de22fa1f3581a68e8a368b13d6ebfb6'),
    'S154 build_ext.py': (AG / 's154_long_horizon' / 'build_ext.py', 'd09570c66002718594312b3147c55f899d8e6a036b83c4f30ad4899ef45a6281'),
    'REV-U1 DATAVER.txt': (DV / 'REV-U1' / 'DATAVER.txt', '4b51579f110bf9362365b213e93567edc2caab0fb7bf747e85b56c12f95b578c'),
    'REV-U1 gz': (U1_GZ, 'f3d7d75ae731e32e850530069bb457d33d0c16265e7f7401571ef230a496ae2f'),
    'REV-U2 DATAVER.txt': (DV / 'REV-U2' / 'DATAVER.txt', 'ee32c33c4befa856a529e4f1dd64e5a291aac2b26c212739066a8dff1eba9686'),
    'union_info.json': (DV / 'union_20261223' / 'union_info.json', '43f3cdad808f0fe8d848904f076b202b5111d34b616055f6e0c064fc741e4755'),
    'F revenue_delisted.csv': (F_DELISTED, '636fd94515e721856bbbb8aeb83895f805c420b07691229c3468d265cad43662'),
    'DIV-N0 DATAVER.txt': (DV / 'DIV-N0' / 'DATAVER.txt', 'f7567af8a87b403a4b6c15d6198b6cae109269257c23db32a82805dc58108e0e'),
    'DIV-N0 ERRATA.txt': (DV / 'DIV-N0' / 'ERRATA.txt', '5f5235171509204e844becbf207b036494dad44b35e1938aba4fe88196bc9d28'),
    'DIV-N0 ERRATA2.txt': (DV / 'DIV-N0' / 'ERRATA2.txt', 'bbc7c9bfbb0d49e146a30c064986c12be96b3acaec6c057b5e6a94171f231df4'),
    'DIV-N0 SHA256SUMS': (RS / 'raw' / 'twt49u' / 'SHA256SUMS', 'c767c566e892b64754a2f51dd775e64176222fb703a176df65d96fc0ff09392f'),
    'PX asoul 2007-2015H1': (RS / 'raw' / 'pre2015' / 'asoul_twse_2007_2015H1.csv.gz', 'f41323f722f26b87069cc1871998f2f7e64134883b264c9f669eb4799d7c9534'),
    'PX data_panel close_raw': (RS / 'data_panel' / 'panel' / 'close_raw.parquet', 'f3b158eba86718466e8c5f1f9911212ea0f750f471859bbbc5f4bb7307406beb'),
    'PX data_panel open': (RS / 'data_panel' / 'panel' / 'open.parquet', '9ff204fb1c5217329398a24a87247e7773540a87720f67c97c48ad011fbae2fc'),
    'PX data_panel high': (RS / 'data_panel' / 'panel' / 'high.parquet', '92d8d7bcf8bad451d6affd303fb7aba3a058019446979a998420dde5892dc382'),
    'PX data_panel value': (RS / 'data_panel' / 'panel' / 'value.parquet', 'd7280bb511d215ae783aa8cd1a654e9d6cc4736a686e8ab5e2f0a830585074b6'),
    'PX data_panel ret': (RS / 'data_panel' / 'panel' / 'ret.parquet', 'e32ffeba2c7ac16b6181dea146f087e088f5e666bf9567fe8aaa1f1664f24cf6'),
    'PANEL A panel_cs.npz（成品）': (SCR / 's75' / 'cache_cont' / 'panel_cs.npz', '77a6aeee7c54fcc5ea55667a51416be9a762d7b1336e3f35abdaf4dca0f37a5a'),
    'PANEL A innov.npz（成品）': (SCR / 's75' / 'cache_cont' / 'innov.npz', '940ce4b1268077ca46acb8ac74ebaf5c8edde77c8050ecf2f623e3aeaa9771e0'),
    'PANEL A e50_ohlc.csv': (SCR / 's75' / 'cache_cont' / 'e50_ohlc.csv', '81e8f9819c2a36d610c0540f7d745470e807fcd86d207180eebf8b01292cfdc8'),
    'PANEL B panel_cs.npz（成品）': (SCR / 's154' / 'cache_ext' / 'panel_cs.npz', 'e631a6710c2b084089d0b40dce7bac6967e4002c5f42f0f3a0a41dcfa05e904e'),
    'PANEL B innov.npz（成品）': (SCR / 's154' / 'cache_ext' / 'innov.npz', 'cbd2cf9b4af789d80c6c689364064547087a1d56ef7147065b373b2ae5753920'),
    'PANEL B e50_ohlc.csv': (SCR / 's154' / 'cache_ext' / 'e50_ohlc.csv', '81e8f9819c2a36d610c0540f7d745470e807fcd86d207180eebf8b01292cfdc8'),
    'stock_list.csv': (Path('/home/user/stevenhsiehsheng-ctrl/tw-stock-screener/data/stock_list.csv'), '6edf1116538ee9d811710fe9f46a01009e5c948fcc7b77b170481afdb8046489'),
    'REDUCE twse_reduce_events.csv': (RS / 'raw' / 'twse_reduce' / 'twse_reduce_events.csv', '9044fa822fdcefa610232b08a79a1ed51a843f5e7d4e891af54f6b23ca2edd45'),
    'DEADLINE deadline_exceptions.csv': (RS / 'raw' / 'rev_deadline_exceptions' / 'deadline_exceptions.csv', 'c537ad07524d1f0f26de82a6a4d90589081497d1f0653e33aeb9698257520e33'),
    'INS15 ins15_list.csv': (RS / 'raw' / 'rev_deadline_exceptions' / 'ins15_list.csv', 'deca13fcfee6c5206c6c96cc2ff0d72034cc46e0e52213a0b89936edbae9dc16'),
    'E50 etf_0050.csv': (Path('/home/user/jonatw/finlab-txd/data/raw/etf_0050.csv'), '771fabfbe0a3165cd1729f8023992acff7bb61a16f078fa082f027ae422bcdab'),
    'E50 etf_0050_tr.csv': (RS / 'raw' / 'e50_tr_official' / 'etf_0050_tr.csv', 'ecfdd7538becb4c2cbcc80626dd4e9e8e7a8426e92c5c9c1a85ab3a942f21e7c'),
    'E50 e50_spliced.csv': (AG / 's75_continuous_2008_2026' / 'v2_2026-11-21' / 'e50_spliced.csv', '54b94cda4e9aaf96b209b2e1568c20c0e56f57eb809222391b128f39f4c5e4e7'),
    'RATE A13Rate.csv.gz': (RS / 'raw' / 'ext_macro' / 'cbc' / '10359_五大銀行存放款利率歷史月資料' / 'A13Rate.csv.gz', '9b5fbc55ac21b950b44912ee553326ba94f9175e382a36cad5173829ff82baba'),
    'UNIV suspendListing.json': (DELIST_JSON, '04921266738d033ce26ad4c88c395e8e4a107e70d3f3615fc311dfc28449649d'),
    'UNIV MANIFEST.csv': (DELIST_JSON.parent / 'MANIFEST.csv', '8f3a49004c74bd67734804a5f132b10689b34a32429e7eff38bfae753c9c2f7f'),
    'DELIST_REASON.csv': (DELIST / 'DELIST_REASON.csv', '9da22eb7e407e2b31781bfaee894ec025d597f70dc183d8375a15af7ecc3e0c7'),
    'DELIST_REASON_ADDENDUM.csv': (DELIST / 'DELIST_REASON_ADDENDUM.csv', 'b2a0a7314859ed3fe54662f705f3a602cb777e803bba1ca0fb4fdd118a3e0edd'),
    'DELIST README.md': (DELIST / 'README.md', '078e18f53c3f4166a899fec6d20e36e4b7856dc9888c0db9e1868aed061c452f'),
    'DELIST SHA256SUMS.txt': (DELIST / 'SHA256SUMS.txt', '3a5b72eb21cd747b40e85524f6e124a6a85fc7fd0856794f67230f21df1f3a0c'),
    'K1 base_daily_v3.csv.gz': (AG / 'long_base_v3' / 'base_daily_v3.csv.gz', 'b35f48f5c823dad8f774e6a2d95f8260641e94f359d8eb1d47308f22ba18f4f8'),
    'K2 nav_strict_2006_10_20.csv.gz': (REP / 'nav_strict_2006_10_20.csv.gz', 'f072decfbf823e1b2ad8c679ffd2be774611dde84be07e8900938f52388829df'),
    'K2 trades_strict.csv.gz': (REP / 'trades_strict.csv.gz', '8642a19058ac8dcfa18e4f5ffa9ccd0205462e22582d16fc669f68c3c3b5c55b'),
    'K2b S154 nav_ext_2006_2026.csv.gz': (AG / 's154_long_horizon' / 'nav_ext_2006_2026.csv.gz', 'c2cb86480475603165eb99d731bc5c621dec08d079eaffbb5294b99ebef7d342'),   # MON 建議 1：寫死
    'S75 SPEC.json': (AG / 's75_continuous_2008_2026' / 'SPEC.json', '4a99a81f2c2848043b1931424eb0b697bbeaf11594de76754ba670372f721556'),
    'S75 code.sha256': (AG / 's75_continuous_2008_2026' / 'code.sha256', '142f85709fd1b9b205fa2cabb12e1f49729684cb0898b1b198ae7ade6fb1e591'),
    'S154 SPEC.txt': (AG / 's154_long_horizon' / 'SPEC.txt', '99e1c84c9d759d53d8aec72a1a286e3b97b880f94a77d33cd5a30d405095d989'),
    'S154 code.sha256': (AG / 's154_long_horizon' / 'code.sha256', '4ae8548cd149cd3facd3ab8121c61852f991d3855ab71f8e587705fc55499265'),
    'SB2_RULE.txt': (AG / 'indep_verify' / 'SB2_RULE.txt', SB2_SHA),
    'B-VOL trading_days.txt': (RS / 'raw' / 'ext_ownership' / 'trading_days.txt', 'eb1b083c4bcda7b30398651bc9fd34e302c7095360e05ae7acdd6a14035e1738'),   # MON R5：benchlib TD_FILE
}
FILING = {y: h for y, h in zip(range(2013, 2027), (                     # SB2_RULE 1.1（文件記前 16 碼；全碼為 2026-12-24 實測，前 16 碼與文件相同）
    'ec361ae01f4dac9c20985b8f2de6f5fdd32b84551c193c5fb923133f9e72e81b', 'ee6e73f837797aefec317a39954909d9a1fc32b0063bcdfa4759ce426f725cc8',
    '3e2e954560c360e95ae452574d14260751409a4864b35d0848fb64cb433b72c1', '6407d912a009c1a10c2be8b56e604fd9c6d414e6c8ed63adf40f9fdfe57b7cec',
    'ec33755520a84e6bc5c12ad73fcafe64a6feee73f700dab741c99e02ebadc751', '8d0d60a4410e2cc48a481947b5eabef30fa052fd8228cec1fc67fa90da8efa3a',
    'fb4329954d6a7f658dfd0875a30c57397eed35e4a2eacffdcb7b3074a2ad58d5', 'ab90e318d8456893932c603c30cc226c7e6fce8c2c5b1e51540788eab0836c5a',
    '112462e59a23fa9a6a762092e086c78382deed95fa0596687b7f4511cdfbc245', '5e8874dc4e4cdf6bcb0264c253f1fc9f61c3ebbe25e52d68511c5564c0414e06',
    '2f7acf1d57cb55c0490671f92155cae78eeeaf939f4c2695d1728ccc9b502db2', 'ffe76f7b0fa7e72ec6869b4674e75d4ec87ce372ecca4437fd9562d693db5c01',
    '626ca65fc46d4941bdd14f85f1d435e272128a1c662d11bd6b4b413f72e258e3', '9741fd92a88cb902edeb7e977e4e0745e288bb40741ba92a38d7b5575495c6b5'))}
FILING_PREFIX16 = ('ec361ae01f4dac9c', 'ee6e73f837797aef', '3e2e954560c360e9', '6407d912a009c1a1', 'ec33755520a84e6b', '8d0d60a4410e2cc4', 'fb4329954d6a7f65',
                   'ab90e318d8456893', '112462e59a23fa9a', '5e8874dc4e4cdf6b', '2f7acf1d57cb55c0', 'ffe76f7b0fa7e72e', '626ca65fc46d4941', '9741fd92a88cb902')
DECOMP = {                                          # PREREG 3.8：解壓後內容的 sha256
    'U1 csv': ([U1_GZ], '6cdf0eaad0b0f7b5de800e1270bebd2477c86f85a8983e68715ba00329e472bf'),
    'U1 provenance': ([U1_PROV], '6f01d44e7e32a7754acbe225d27089acc1f19fd6bceb83e858a23b6ced64e8b6'),
    'U2 csv': (U2_PARTS, 'aaf490140a3231654ac8bfdac12ac1a1db1e8c44fe70f7839c4a93b5a61b189e'),
    'U2 provenance': ([U2_PROV], '6f01d44e7e32a7754acbe225d27089acc1f19fd6bceb83e858a23b6ced64e8b6'),
}
U2_GZ_SHA = 'a7f08c8d8a0262e802ccf7d3d65d89c94558ca68e037994952c54ba53a13c14d'     # part00＋part01 串接後
DATAVER_SHA_FILES = [DV / v / 'DATAVER.sha256' for v in ('REV-U1', 'REV-U2', 'DIV-N0')] + [DV / 'DIV-N0' / 'ERRATA.sha256', DV / 'DIV-N0' / 'ERRATA2.sha256']
ENG_RAW_SHA = 'e88c2642758d21dbd4c8d32cedaad73dd3d3947249627fd1d5315a50c06fe1f5'   # ① 原料（3.8 附表）
ENG_RAW_PATHS = [Path('/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/eng/cache/panel_cs.npz'), SCR / 'eng' / 'cache' / 'panel_cs.npz']
ENG_BACKUP = RS / 'raw' / 'ext_vendor' / 'scratchpad_eng_cache'
VWL = RS / 'governance' / 'VALIDATION_WINDOW_LOG.md'

FORBIDDEN = ('live_tracking', 'o_forward_infra_live', 'mix05/forward', 'c4a/forward', 'NEW-06', 'mix07/forward', 'xq_scripts/site/state',
             'n04_regime_base/results', 'main_navs', 'bvol_judge')


class Refuse(RuntimeError):
    """門禁不過：拒跑（PREREG 第六節：任何一項不符 → 停止、不報結果、回報總監）。"""


def check_prereg():
    if sha(H / 'PREREG.txt') != PREREG_SHA or (H / 'PREREG.sha256').read_text().split()[0] != PREREG_SHA:
        raise Refuse('PREREG.txt 與定版雜湊不符')


def check_eng_raw():
    """① 原料：eng/cache/panel_cs.npz＝e88c2642…；本機路徑都不在時，從 raw/ext_vendor/scratchpad_eng_cache 20 段接回（寫 scratchpad/s_surv/eng_raw），接回後仍須相符。"""
    for p in ENG_RAW_PATHS:
        if p.exists():
            h = sha(p)
            if h != ENG_RAW_SHA:
                raise Refuse(f'原料面板 {p} 雜湊 {h[:12]}… ≠ e88c2642…（若為重新產生，須照 MON ① 記四件事並報總監）')
            return dict(path=str(p), sha256=h, restored=False)
    parts = sorted(ENG_BACKUP.glob('panel_cs.npz.part.*'))
    if len(parts) != 20:
        raise Refuse(f'原料面板不在本機，備份段數 {len(parts)} ≠ 20')
    out = WORK / 'eng_raw' / 'panel_cs.npz'; out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, 'wb') as f:
        for q in parts:
            f.write(q.read_bytes())
    h = sha(out)
    if h != ENG_RAW_SHA:
        raise Refuse(f'由備份接回的原料面板雜湊 {h[:12]}… ≠ e88c2642…')
    return dict(path=str(out), sha256=h, restored=True)


def check_data(keys=None, decompressed=True):
    """3.8 附表（丙.5 (c)、K6）＋ MON ①② ：逐檔全碼 sha256；DATAVER.sha256 各檔所記與實測相同；DIV-N0 逐月檔對 SHA256SUMS；filing_dates 14 檔；
       U2 兩段串接後 gz 雜湊；decompressed＝True 時另核 U1／U2 與兩份旁檔解壓後雜湊；原料面板。不符或不存在 → Refuse。回傳實測 dict。"""
    out = {}
    for k, (p, want) in DATA_FILES.items():
        if keys is not None and k not in keys:
            continue
        if not Path(p).exists():
            raise Refuse(f'資料檔不存在：{k} {p}')
        h = sha(p)
        if h != want:
            raise Refuse(f'資料檔雜湊不符：{k} 實測 {h[:12]}…，應為 {want[:12]}…（MON C2：只在檔尾追加者另記，其他停止報總監；成品面板不接受逐陣列相同）')
        out[k] = h
    if keys is None:
        for f in DATAVER_SHA_FILES:
            for ln in f.read_text().splitlines():
                if ln.strip():
                    h, n = ln.split()[:2]
                    if sha(f.parent / n) != h:
                        raise Refuse(f'{f.parent.name}/{n} 與其 DATAVER.sha256 不符')
        base = RS / 'raw' / 'twt49u'; n = 0
        for ln in (base / 'SHA256SUMS').read_text().splitlines():
            if ln.strip():
                h, f = ln.split()[:2]
                if f.startswith('twse-exright/'):
                    if sha(base / f) != h:
                        raise Refuse(f'DIV-N0 檔案雜湊不符：{f}')
                    n += 1
        if n != 156 or len(list((base / 'twse-exright').glob('*/*.csv.gz'))) != n:
            raise Refuse(f'DIV-N0 月檔數 {n} 不是 156 或與目錄不符')
        out['DIV-N0 files'] = n
        for (y, want), p16 in zip(FILING.items(), FILING_PREFIX16):
            f = RS / 'raw' / 'tsd_extra' / 'filing_dates' / str(y) / f'{y}.parquet'
            if not want.startswith(p16) or not f.exists() or sha(f) != want:
                raise Refuse(f'filing_dates {y} 不存在或雜湊不符（SB2_RULE 1.1）')
        out['filing_dates'] = len(FILING)
        if sha_stream(Path(p).read_bytes() for p in U2_PARTS) != U2_GZ_SHA:
            raise Refuse('REV-U2 兩段串接後 gz 雜湊不符')
        if decompressed:
            for k, (ps, want) in DECOMP.items():
                h = hashlib.sha256(gunzip_bytes(ps)).hexdigest()
                if h != want:
                    raise Refuse(f'{k} 解壓後雜湊不符：{h[:12]}…')
                out[k] = h
        out['eng_raw'] = check_eng_raw()
    out['VALIDATION_WINDOW_LOG'] = dict(sha256_now=sha(VWL), sha256_prereg=VWL_PREREG_SHA, same=bool(sha(VWL) == VWL_PREREG_SHA),
                                        note='⑤：只記錄、不擋；定版後新增列是否改變 S-SURV 重疊期間，執行前由治理組確認')
    return out


def check_code(code_sha_file=None):
    """CODE.sha256（同 r2008lib.check_code 寫法）。"""
    f = Path(code_sha_file or H / 'CODE.sha256')
    if not f.exists():
        raise Refuse('CODE.sha256 不存在')
    for ln in f.read_text().splitlines():
        if ln.strip():
            h, p = ln.split()[:2]
            if sha(H / p) != h:
                raise Refuse(f'{p} 與 CODE.sha256 不符')


def grep_forbidden(files):
    """K5：程式不含禁讀路徑字串（本檔的 FORBIDDEN 常數本身不算）。"""
    hits = []
    for f in files:
        txt = Path(f).read_text(encoding='utf-8')
        if Path(f).name == 'survlib.py':
            txt = txt.replace(txt[txt.index('FORBIDDEN = ('):txt.index(')', txt.index('FORBIDDEN = ('))], '')
        for s in FORBIDDEN:
            if s in txt:
                hits.append((str(f), s))
    return hits


def committed(path):
    """檔案已在 git 內、且工作樹與 HEAD 相同（只讀；不 fetch、不改索引）。"""
    import subprocess
    env = dict(os.environ, GIT_NO_LAZY_FETCH='1')
    p = str(Path(path).resolve())
    a = subprocess.run(['git', '--no-optional-locks', '-c', 'gc.auto=0', '-C', str(H), 'ls-files', '--error-unmatch', p], capture_output=True, env=env)
    b = subprocess.run(['git', '--no-optional-locks', '-c', 'gc.auto=0', '-C', str(H), 'diff', '--quiet', 'HEAD', '--', p], capture_output=True, env=env)
    return a.returncode == 0 and b.returncode == 0


def step_gate(*files):
    """前一步結果已 commit 才准下一步（PREREG 第六節：C1、C2 先報出並 commit，之後才執行報酬計算）；ok＝false → 拒跑；
       MON A13：前一步輸出所記的 CODE、DEPS 雜湊必須等於現行值（改過程式，舊結果不得沿用）。"""
    pv = provenance()
    for f in files:
        if not Path(f).exists() or not committed(f):
            raise Refuse(f'前一步結果 {Path(f).name} 不存在或未 commit')
        x = json.loads(Path(f).read_text())
        if x.get('ok') is False:
            raise Refuse(f'前一步結果 {Path(f).name} 未通過')
        xp = x.get('provenance') or {}
        if xp.get('CODE_sha256') != pv['CODE_sha256'] or xp.get('DEPS_sha256') != pv['DEPS_sha256']:
            raise Refuse(f'前一步結果 {Path(f).name} 由不同版本的程式產生（CODE／DEPS 雜湊不同；MON A13）')
        if run_log_end_of(x['step']).get(Path(f).name) != sha(f):                    # MON R6：JSON 內容須等於當時產出（RUN_LOG 結束列所記）
            raise Refuse(f'前一步結果 {Path(f).name} 與 RUN_LOG（{x["step"]}）所記雜湊不同')


def verified_file(step, f):
    """MON A14：彙整讀入的檔必須已 commit，且雜湊等於 RUN_LOG 中該步驟結束列所記。回傳路徑。"""
    f = Path(f)
    rec = run_log_end_of(step)
    if not f.exists() or not committed(f) or rec.get(f.name) != sha(f):
        raise Refuse(f'{f.name} 未 commit 或與 RUN_LOG（{step}）所記雜湊不同')
    return f


INDEP = AG / 'indep_verify' / 'SSURV_KEYS_CHECK.json'


def indep_gate(pre_file):
    """MON A6（SB2_RULE 5.3、PREREG L1）：獨立複核員另寫程式自算 L1 新增鍵與 Sb2 判定表，逐鍵比對結果寫 agents/indep_verify/SSURV_KEYS_CHECK.json 並 commit。
       檔案格式（複核員照填）：PRECHECK_sha256＝所比對的 PRECHECK.json 雜湊；L1_added_keys_identical、Sb2_table_identical、Sb1_keys_identical 皆為 true。
       accept、run 啟動時核對。"""
    if not INDEP.exists() or not committed(INDEP):
        raise Refuse('獨立複核比對檔 SSURV_KEYS_CHECK.json 不存在或未 commit（MON A6）')
    x = json.loads(INDEP.read_text())
    if x.get('PRECHECK_sha256') != sha(pre_file) or not all(x.get(k) is True for k in ('L1_added_keys_identical', 'Sb2_table_identical', 'Sb1_keys_identical')):
        raise Refuse('獨立複核比對結果不是「逐鍵相同」或比的不是現行 PRECHECK.json（MON A6）')
    return x


DEPS = H / 'DEPS.sha256'
TEXT_LOADED = ('agents/s153_oddlot_cost/simulate_o_patched.py.txt', 'agents/o_cap2_impact_calib/cap2lib.py')   # MON R5：s154lib 以讀文字再編譯載入，模組清單抓不到


def dep_modules():
    """目前已載入、位於研究倉庫內的 Python 模組檔（agents、benchmark、governance；本目錄除外）。"""
    out = set()
    for m in list(sys.modules.values()):
        f = getattr(m, '__file__', None)
        if f and str(Path(f).resolve()).startswith(str(RS)):
            r = str(Path(f).resolve().relative_to(RS))
            if not r.startswith('agents/s_surv_bias/'):
                out.add(r)
    return sorted(out)


def check_deps(strict_modules=True):
    """MON A12：DEPS.sha256（surv.py --mkdeps 產生、送審後鎖定）每列 '<sha256>  <相對 RS 路徑>' 全部相符；strict_modules＝已載入的倉庫內模組都必須列在裡面。"""
    if not DEPS.exists():
        raise Refuse('DEPS.sha256 不存在')
    listed = set()
    for ln in DEPS.read_text(encoding='utf-8').splitlines():
        if ln.strip():
            h, p_ = ln.split(None, 1)
            if not (RS / p_).exists() or sha(RS / p_) != h:
                raise Refuse(f'DEPS 不符：{p_}')
            listed.add(p_)
    if strict_modules:
        miss = [m for m in dep_modules() if m not in listed]
        if miss:
            raise Refuse(f'DEPS.sha256 沒有列到已載入的模組：{miss}')
    return sha(DEPS)


def k1_counts_ok(lg):
    """MON A1：K1 交易筆數＝全部 627、已出場 619（agents/rep_s154/REPLICATION.txt 第 19 行）。回傳 (ok, 全部, 已出場)。"""
    n_all = int(len(lg)); n_closed = int((lg['why'] != 'open_end').sum())
    return bool(n_all == 627 and n_closed == 619), n_all, n_closed


R2008 = AG / 'r2008_redo'
R2008_RESULTS = ('FROZEN.txt', 'FROZEN.sha256', 'DEV_RESULTS.json', 'DEV_SENS.json', 'HOLDOUT_RESULTS.json', 'WF_RESULTS.json')


def r2_gate(base=None, committed_fn=None):
    """K6、D-303 ①：R2-N、R2-U 只在 R2008 **全部**結果（dev、敏感度、P 段、holdout、wf）commit 之後才可跑。
       凍結格不是「無」時另要 P_SEG_RESULTS.json。回傳 FROZEN 格（或 None＝「無」→ R2 兩格記「不適用」）。"""
    base = Path(base or R2008); cm = committed_fn or committed
    for f in R2008_RESULTS:
        if not (base / f).exists() or not cm(base / f):
            raise Refuse(f'R2 門禁：R2008 結果 {f} 不存在或未 commit（D-303 ①）')
    if (base / 'FROZEN.sha256').read_text().split()[0] != sha(base / 'FROZEN.txt'):
        raise Refuse('R2 門禁：FROZEN.txt 與 FROZEN.sha256 不符')
    kv = dict(ln.split('=', 1) for ln in (base / 'FROZEN.txt').read_text(encoding='utf-8').splitlines() if '=' in ln and '\t' not in ln)
    fz = kv.get('FROZEN')
    fz = None if fz in (None, '無') else fz
    if fz is not None and not ((base / 'P_SEG_RESULTS.json').exists() and cm(base / 'P_SEG_RESULTS.json')):
        raise Refuse('R2 門禁：P_SEG_RESULTS.json 不存在或未 commit')
    return fz


def r2_plan(frozen, current='A1-B1-C3-D1'):
    """第四節：凍結格「無」→ R2 兩格不跑，記「不適用」；凍結格＝現行格 → R2-N＝B0、R2-U＝M1-A，直接引用（MON B6）；其餘照跑。"""
    if frozen is None:
        return dict(run=False, note='不適用（R2008 凍結格為「無」）；登記數不回減')
    if frozen == current:
        return dict(run=False, note='凍結格即現行格：R2-N＝B0、R2-U＝M1-A，直接引用；登記數不回減')
    return dict(run=True, note='照跑')


# ---------------------------------------------------------------- 帳本（只讀；MT_SUPPLEMENT_v3 戊.3 (b)：一律讀帳尾，不寫死）
def ledger_N(topic='S-SURV', rows=None):
    """帳尾累計 N（全帳最新值）與本題列序號（確認已入帳）。寫法同 r2008lib.ledger_N。"""
    import csv
    if rows is None:
        with open(RS / 'governance' / 'trial_registry.csv', encoding='utf-8') as f:
            rows = list(csv.DictReader(f))
    mine = [r for r in rows if r['題目代號'] == topic]
    if len(mine) != 1:
        raise Refuse(f'帳本找不到唯一的 {topic} 列')
    return int(str(rows[-1]['累計N']).replace(',', '')), rows[-1]['序'], mine[0]['序']


def ledger_N_upper(rows=None, start=276):
    """帳尾 N_upper（寫法同 r2008lib.ledger_N_upper，MON M2）：由序 start 起逐列取第一個「N_upper：a→b」；
       任一列沒有、a ≠ 上一列 b、b ＜ a、最後 b ＜ 累計 N → 拒跑。回傳 (b, 最後一列序)。"""
    import csv, re
    if rows is None:
        with open(RS / 'governance' / 'trial_registry.csv', encoding='utf-8') as f:
            rows = list(csv.DictReader(f))
    pat = re.compile(r'N_upper：\s*([\d,]+)\s*→\s*([\d,]+)')
    seg = [r for r in rows if str(r.get('序', '')).strip().isdigit() and int(r['序']) >= start]
    if not seg or int(seg[0]['序']) != start:
        raise Refuse(f'帳本找不到序 {start}')
    prev = None
    for r in seg:
        m = pat.search(r.get('對帳備註', '') or '')
        if m is None:
            raise Refuse(f'序 {r["序"]} 的對帳備註沒有「N_upper：a→b」')
        a, b = int(m.group(1).replace(',', '')), int(m.group(2).replace(',', ''))
        if (prev is not None and a != prev) or b < a:
            raise Refuse(f'序 {r["序"]} 的 N_upper {a:,}→{b:,} 不相接或變小')
        prev = b
    if prev < int(str(seg[-1].get('累計N', '')).replace(',', '')):
        raise Refuse('帳尾 N_upper ＜ 累計 N')
    return prev, seg[-1]['序']


# ---------------------------------------------------------------- RUN_LOG（寫法同 r2008lib）
RUN_LOG = H / 'RUN_LOG.jsonl'


def provenance():
    return dict(CODE_sha256=sha(H / 'CODE.sha256') if (H / 'CODE.sha256').exists() else None,
                DEPS_sha256=sha(H / 'DEPS.sha256') if (H / 'DEPS.sha256').exists() else None, PREREG_sha256=PREREG_SHA,
                data={k: v[1] for k, v in DATA_FILES.items()})


def _log_rows(log=None):
    log = Path(log or RUN_LOG)
    return [json.loads(x) for x in log.read_text(encoding='utf-8').splitlines() if x.strip()] if log.exists() else []


def run_log_start(step, log=None):
    """已有「結束」→ 只跑一次，拒跑；有「開始」沒有「結束」→ 拒跑（要總監決定才可重跑）。"""
    import datetime
    st = [r for r in _log_rows(log) if r['step'] == step]
    if any(r['event'] == 'end' for r in st):
        raise Refuse(f'{step} 已執行完成（RUN_LOG）：只跑一次')
    if any(r['event'] == 'start' for r in st):
        raise Refuse(f'{step} 有開始沒有結束（RUN_LOG）：要總監決定才可重跑')
    pv = provenance(); pv.pop('data')
    rec = dict(step=step, event='start', utc=datetime.datetime.utcnow().isoformat(timespec='seconds') + 'Z', VWL_sha256=sha(VWL), **pv)
    with open(Path(log or RUN_LOG), 'a', encoding='utf-8') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')


def run_log_end(step, out_files, log=None, **kw):
    import datetime
    rec = dict(step=step, event='end', utc=datetime.datetime.utcnow().isoformat(timespec='seconds') + 'Z', outputs={str(Path(p).name): sha(p) for p in out_files}, **kw)
    with open(Path(log or RUN_LOG), 'a', encoding='utf-8') as f:
        f.write(json.dumps(rec, ensure_ascii=False, default=str) + '\n')


def run_log_end_of(step, log=None):
    e = [r for r in _log_rows(log) if r['step'] == step and r['event'] == 'end']
    if len(e) != 1:
        raise Refuse(f'RUN_LOG 沒有唯一的 {step} 結束列')
    return e[0]['outputs']


def refuse_if_exists(*files):
    for f in files:
        if Path(f).exists():
            raise Refuse(f'{Path(f).name} 已存在：只跑一次（K6）')


def dry_seed(*parts):
    return np.random.default_rng([398] + [int(x) for x in parts])


def dry_dir(prog):
    d = WORK / 'dry' / f'{prog}_{os.getpid()}'
    d.mkdir(parents=True, exist_ok=True)
    return d


# ================================================================ 2. 營收版本（PREREG 3.2、3.3）
VERSIONS = {                                        # 代號 → 組成
    'N_A': dict(base='N0'), 'N_B': dict(base='EXT'),
    'UDEL_A': dict(base='N0', fill='U1', sub='DEL'), 'UALL_A': dict(base='N0', fill='U1', sub='ALL'),
    'UDEL_B': dict(base='EXT', fill='U2', sub='DEL'),
}
N_FILL = dict(ALL=8470, DEL=3872)                    # DATAVER-REV-U1 第 5、6 (9)、9 條；U2 同（2005-01 以後補的鍵與 U1 逐鍵相同）
BASE_KEY = {'N0': 'REV-N0 tw_revenue.csv', 'EXT': 'S154 tw_revenue_ext.csv'}


def _u_lines(fill):
    return gunzip_bytes([U1_GZ] if fill == 'U1' else U2_PARTS).decode('utf-8').splitlines(keepends=True)


def _prov(fill):
    return pd.read_csv(U1_PROV if fill == 'U1' else U2_PROV, dtype={'code': str, 'month': str, 'market': str})


def rev_version_file(ver, workdir=None):
    """回傳該營收版本的 CSV（N_A、N_B 直接回傳基底檔；U 類寫到 scratchpad/s_surv/rev/<ver>_<鍵>.csv）。
       快取鍵（K4、MON ③ 4）＝sha256(版本代號, 基底檔 sha, U 的 DATAVER.txt sha, 旁檔解壓 sha) 前 16 碼；檔名含鍵，換版本必然換檔。
       組成（3.3、DATAVER 第 3、5、6 (9) 條）：U 檔前 n 行（n＝基底行數）必須與基底檔逐行相同；ALL＝U 檔全部；
       DEL＝基底全部列＋旁檔 fill_del＝1 的補值列（以（month, code）對，DATAVER 第 5 條：重複鍵 0）。
       回傳 SimpleNamespace(ver, path, key, sha256, n_fill, dataver)。"""
    v = VERSIONS[ver]
    bk = BASE_KEY[v['base']]; base, base_sha = DATA_FILES[bk]
    if 'fill' not in v:
        return SimpleNamespace(ver=ver, path=Path(base), key=None, sha256=base_sha, n_fill=0, dataver=('DATAVER-REV-N0' if v['base'] == 'N0' else 'S154 延伸檔'))
    dv = DATA_FILES[f'REV-{v["fill"]} DATAVER.txt'][1]
    key = hashlib.sha256(json.dumps([ver, base_sha, dv, DECOMP[f'{v["fill"]} provenance'][1]]).encode()).hexdigest()[:16]
    wd = Path(workdir or WORK / 'rev'); wd.mkdir(parents=True, exist_ok=True)
    out = wd / f'{ver}_{key}.csv'; side = wd / f'{out.name}.sha256'
    if out.exists() and side.exists() and side.read_text().split()[0] == sha(out):
        return SimpleNamespace(ver=ver, path=out, key=key, sha256=side.read_text().split()[0], n_fill=int(side.read_text().split()[1]),
                               dataver=f'DATAVER-REV-{v["fill"]}／{v["sub"]}')
    ul = _u_lines(v['fill'])
    bl = Path(base).read_text(encoding='utf-8').splitlines(keepends=True)
    if ul[:len(bl)] != bl:
        raise Refuse(f'{ver}：U 檔前 {len(bl)} 行與基底檔不逐行相同（L2）')
    fill = ul[len(bl):]
    if v['sub'] == 'DEL':
        pv = _prov(v['fill']); d = pv[pv['fill_del'] == 1]
        keep = set(zip(d['month'], d['code']))
        hdr = bl[0].rstrip('\n').split(','); im, ic = hdr.index('month'), hdr.index('code')
        fill = [ln for ln in fill if (ln.split(',')[im], ln.split(',')[ic]) in keep]
    if len(fill) != N_FILL[v['sub']]:
        raise Refuse(f'{ver}：補值列 {len(fill)} ≠ DATAVER 所記 {N_FILL[v["sub"]]}')
    out.write_text(''.join(bl + fill), encoding='utf-8')
    h = sha(out); side.write_text(f'{h} {len(fill)}\n')
    return SimpleNamespace(ver=ver, path=out, key=key, sha256=h, n_fill=len(fill), dataver=f'DATAVER-REV-{v["fill"]}／{v["sub"]}')


def read_keys(path):
    """營收檔的鍵集合（month 字串前 7 碼, code）。"""
    r = pd.read_csv(path, dtype={'code': str, 'month': str}, usecols=['month', 'code'])
    return set(zip(r['month'].str[:7], r['code']))


# ================================================================ 3. 自算 RT（MON ③）
def compute_rt(P, stlib, S71, rev, first_month, rule='B2'):
    """把 stlib.REV_CSV 暫時換成 rev.path → S71.rev_rule(P, rule, first_month) → finally 還原（照 S154 run_ext.surge 寫法；A 用 2008-01、B 用 2006-01）。
       不用 longtool.surge_rt、不用 longtool.run()。RT 旁記實際讀到的營收檔 sha256（K4），呼叫前核對等於該版本記錄的雜湊。"""
    h = sha(rev.path)
    if h != rev.sha256:
        raise Refuse(f'K4：營收檔 {rev.path} 雜湊 {h[:12]}… ≠ 版本 {rev.ver} 記錄的 {rev.sha256[:12]}…')
    old = stlib.REV_CSV
    stlib.REV_CSV = str(rev.path)
    try:
        F = S71.rev_rule(P, rule, first_month)
    finally:
        stlib.REV_CSV = old
    return dict(S=F['S']['STD'], av=F['av'], rev_sha256=h, rev_ver=rev.ver, rule=rule, first_month=first_month)


def assert_rt(RT, rev):
    """K4：執行前核對 RT 旁記的營收檔雜湊＝該格指定版本。"""
    if RT.get('rev_sha256') != rev.sha256 or RT.get('rev_ver') != rev.ver:
        raise Refuse(f'K4：RT 的營收檔（{RT.get("rev_ver")}）與該格指定版本 {rev.ver} 不同')


def score_diff_keys(S_a, S_b):
    """兩份分數表不同的格（(月, 代號)；NaN 與 NaN 視為相同）。MON ③ 5 的測試用：不同的格必須能追到補進鍵。"""
    A = S_a.reindex(index=S_b.index, columns=S_b.columns).to_numpy(float); B = S_b.to_numpy(float)
    diff = ~((A == B) | (np.isnan(A) & np.isnan(B)))
    ii, jj = np.nonzero(diff)
    return [(str(S_b.index[i]), str(S_b.columns[j])) for i, j in zip(ii, jj)]


def traceable(diff_cells, added_keys, window=40):
    """分數不同的格 (m, c) 是否都能追到：同一代號 c 在 [m−window 個月, m] 之間有補進鍵（SURGE 用前 37 個月營收，window 取 40 從寬）。回傳追不到的清單。"""
    by = {}
    for m, c in added_keys:
        by.setdefault(c, []).append(pd.Period(m, 'M'))
    bad = []
    for m, c in diff_cells:
        pm = pd.Period(m, 'M')
        if not any(pm - window <= q <= pm for q in by.get(c, ())):
            bad.append((m, c))
    return bad


# ================================================================ 4. 下市、最後交易日、Sb1／Sb2、W、S-a
CUTOFF = pd.Timestamp('2026-10-22')                 # MON T3、SB2_RULE 1.2


def roc_date(s):
    y, m, d = s.split('/')
    return pd.Timestamp(f'{int(y) + 1911:04d}-{int(m):02d}-{int(d):02d}')


def delist_dates(path=None):
    """官方終止上市清單 → {代號: 終止日 E(c)}（民國日期換西元；代號不重複，2026-12-23 抓取 267 筆）。"""
    d = json.loads(Path(path or DELIST_JSON).read_text(encoding='utf-8'))
    out = {}
    for e in d:
        c = str(e['Code']).strip()
        if c in out:
            raise Refuse(f'官方終止清單代號重複：{c}')
        out[c] = roc_date(e['DelistingDate'])
    return out


def daily_k_dates(codes=None):
    """本機日 K（SB2_RULE 1.3 的來源）：上市 2007～2014 Asoul、上櫃 2007-07～2014 ext_tpex_hist/tables/daily、2015 起 tsd_extra/daily（不含 emerging）。
       回傳 (DataFrame[date, code, mkt]（只留 codes，若給）, 營業日代理日期集合（1.2：tsd_extra/daily ∪ Asoul，≤ 截止日）)。"""
    parts = []; bdays = set()
    a = pd.read_csv(RS / 'raw' / 'pre2015' / 'asoul_twse_2007_2015H1.csv.gz', usecols=['date', 'code'], dtype={'code': str})
    bdays |= set(a['date'].astype(str))
    a = a[a['date'].astype(str) < '2015-01-01']; a['mkt'] = 'sii'; parts.append(a)
    for f in sorted(glob.glob(str(RS / 'raw' / 'ext_tpex_hist' / 'tables' / 'daily' / '*' / '*.parquet'))):
        o = pd.read_parquet(f, columns=['date', 'code']); o['date'] = o['date'].astype(str)
        o = o[o['date'] < '2015-01-01']; o['mkt'] = 'otc'; parts.append(o)
    for f in sorted(glob.glob(str(RS / 'raw' / 'tsd_extra' / 'daily' / '*' / '*.parquet'))):
        t = pd.read_parquet(f, columns=['date', 'code', 'market']); t['date'] = t['date'].astype(str)
        bdays |= set(t['date'])
        t['mkt'] = t['market'].map({'twse': 'sii', 'tpex': 'otc'}); parts.append(t[t['mkt'].notna()][['date', 'code', 'mkt']])
    k = pd.concat(parts, ignore_index=True); k['code'] = k['code'].astype(str); k['date'] = pd.to_datetime(k['date'])
    k = k[k['date'] <= CUTOFF]
    if codes is not None:
        k = k[k['code'].isin(set(codes))]
    bd = pd.DatetimeIndex(sorted(pd.to_datetime(list(bdays))))
    return k, bd[bd <= CUTOFF]


def last_trade_days(k, E):
    """L(c)（SB2_RULE 1.3、PREREG 第四節）：本機日 K 中代號 c、date ≤ 2026-10-22 的最後一天；c 在官方終止清單 → 只留 date ≤ E(c)。沒有列 → 不存在。"""
    out = {}
    for c, g in k.groupby('code'):
        d = g['date']
        if c in E:
            d = d[d <= E[c]]
        if len(d):
            out[c] = pd.Timestamp(d.max())
    return out


def sb1_delay(added_keys, L):
    """Sb1（MON ④）：只延後補進鍵；營收月 m ≥ L(c) 所在月往前 12 個月（含 L(c) 當月，共 13 個營收月）；m 晚於 L(c) 當月者也延後並另列；
       L(c) 不存在者不延後、另列。回傳 dict(delay=[(m, c)], after_L=[...], no_L=[...], no_L_codes=n)。C2 用同一函式。"""
    delay, after, nol = [], [], []
    for m, c in added_keys:
        pm = pd.Period(m, 'M')
        if c not in L:
            nol.append((m, c)); continue
        lm = pd.Period(L[c], 'M')
        if pm >= lm - 12:
            delay.append((m, c))
            if pm > lm:
                after.append((m, c))
    return dict(delay=sorted(delay), after_L=sorted(after), no_L=sorted(nol), no_L_codes=len({c for _, c in nol}))


NOMINAL = {1: (5, 15, 0), 2: (8, 31, 0), 3: (11, 14, 0), 4: (3, 31, 1)}     # SB2_RULE 3.1：(月, 日, 年位移)


def sb2_deadline(y, q, bdays):
    """SB2_RULE 3.3：實際期限 D(y,q)＝營業日代理中 ≥ 名目期限的第一個日期；不存在 → None（S1 NA_FUTURE）。"""
    mo, d, dy = NOMINAL[q]
    nom = pd.Timestamp(f'{y + dy:04d}-{mo:02d}-{d:02d}')
    i = int(np.searchsorted(bdays.values, np.datetime64(nom), side='left'))
    return pd.Timestamp(bdays[i]) if i < len(bdays) else None


def load_filing():
    """SB2_RULE 第二節：只用 AI1、AI2；U(c,y,q)＝最小上傳日期；另回傳 (code, year) 有任何列的集合（S6／S7 用）。代號限四碼 1～9 開頭。"""
    fr = []
    for y in FILING:
        f = pd.read_parquet(RS / 'raw' / 'tsd_extra' / 'filing_dates' / str(y) / f'{y}.parquet', columns=['code', 'year', 'season', 'doc_code', 'uploaded_at'])
        fr.append(f)
    f = pd.concat(fr, ignore_index=True); f['code'] = f['code'].astype(str)
    f = f[f['code'].str.fullmatch(r'[1-9]\d{3}')]
    any_year = set(zip(f['code'], f['year'].astype(int)))
    g = f[f['doc_code'].isin(['AI1', 'AI2'])].copy()
    g['d'] = pd.to_datetime(g['uploaded_at']).dt.normalize()
    U = g.groupby(['code', 'year', 'season'])['d'].min().to_dict()
    return {(c, int(y), int(q)): v for (c, y, q), v in U.items()}, any_year


def sb2_classify(added_keys, L, U, any_year, bdays):
    """SB2_RULE 第四節：每個補進鍵依序 S1～S7，第一個成立的就是結果；S4 LATE、S6 MISSING 延後一個月。回傳 {(m, c): (代碼, 是否延後, D, U)}。"""
    out = {}
    for m, c in added_keys:
        pm = pd.Period(m, 'M'); y, q = pm.year, (pm.month - 1) // 3 + 1
        D = sb2_deadline(y, q, bdays)
        u = U.get((c, y, q))
        if D is None:
            r = ('S1_NA_FUTURE', False)
        elif c in L and L[c] < D:
            r = ('S2_NA_DELISTED', False)
        elif y < 2013:
            r = ('S3_NA_PRE2013', False)
        elif u is not None and u > D:
            r = ('S4_LATE', True)
        elif u is not None:
            r = ('S5_ONTIME', False)
        elif (c, y) in any_year:
            r = ('S6_MISSING', True)
        else:
            r = ('S7_NA_NO_YEAR_PAGE', False)
        out[(m, c)] = (r[0], r[1], None if D is None else str(D.date()), None if u is None else str(u.date()))
    return out


def mask_delayed(S, keys):
    """Sb1／Sb2「延後一個月可用」（PREREG 3.4 MON C4；MON ④ 4）：延後的鍵 (m, c) 在原訊號日視為缺值——該公司當月沒有 SURGE，
       不得用前一個月的分數代替；下一個訊號日起該鍵可作為歷史月份使用（所以只遮分數表 S 的 (m, c) 格，不動營收表）。
       回傳 (新 S, 實際遮掉的格數)。"""
    rows = {p: i for i, p in enumerate(S.index)}; cols = {c: j for j, c in enumerate(S.columns)}
    A = S.to_numpy(copy=True); n = 0
    for m, c in keys:
        i = rows.get(pd.Period(m, 'M')); j = cols.get(str(c))
        if i is not None and j is not None and np.isfinite(A[i, j]):
            A[i, j] = np.nan; n += 1
    return pd.DataFrame(A, index=S.index, columns=S.columns), n


def force_front(S, U_rows, later_delisted, big=1e6, start='2008-01'):
    """W 極端情境（第四節；MON B3）：V_U-DEL 之上，股池內仍算不出 SURGE 的後來下市上市公司，SURGE 排名一律置於最前；
       同為置前者依代號由小到大（代號小者分數高）；只在終止上市月以前。其他條件（季線、20 日 > 10%、股池門檻）由引擎照舊。
       U_rows：{月 Period: 該月訊號列的股池 bool 陣列（依 S.columns）}；later_delisted：{代號: 終止上市月 Period}。
       MON A2：只處理營收月 ≥ start（主跑 A 的分數自 2008-01 起；更早月份不置前，否則會在 2008-01 產生只有置前公司的假名單）。
       呼叫端須先排除 KY、F-、F*、91 開頭（MON A3）。
       回傳 (新 S, {月: 置前家數})。置前分數＝big − 名次（有限值，高於任何一般分數）。"""
    A = S.to_numpy(copy=True); cols = list(S.columns); ci = {c: j for j, c in enumerate(cols)}; cnt = {}
    for i, m in enumerate(S.index):
        if m < pd.Period(start, 'M'):
            continue
        u = U_rows.get(m)
        if u is None:
            continue
        cand = sorted(c for c, e in later_delisted.items() if c in ci and m <= e and u[ci[c]] and not np.isfinite(A[i, ci[c]]))
        for r, c in enumerate(cand):
            A[i, ci[c]] = big - r
        cnt[str(m)] = len(cand)
    return pd.DataFrame(A, index=S.index, columns=S.columns), cnt


SA_PATCH = [   # S-a：對象公司在「最後一個有成交的交易日」之後，部位記 0（PREREG 第四節、獨立複核 2.2）。在記憶體替換 longtool.simulate_lt 原始碼（原檔不動）。
    ("def simulate_lt(", "def simulate_sa("),
    ("exec_mode='open', trail=None, trail_daily=True, requal=None, ndiv=None, idle='e50', H=None):",
     "exec_mode='open', trail=None, trail_daily=True, requal=None, ndiv=None, idle='e50', H=None, sa_last=None):"),
    ("        sold_today = set()\n",
     "        if sa_last:\n            for _j, _lt in sa_last.items():\n                if _j in pos and t > _lt:\n                    pos[_j]['v'] = 0.0\n        sold_today = set()\n"),
]


def sa_source(src):
    """補丁後原始碼；每個替換點必須恰好出現一次（--selftest、單元測試）。"""
    for a, b in SA_PATCH:
        if src.count(a) != 1:
            raise Refuse(f'S-a 補丁替換點不唯一或不存在：{a[:50]!r}')
        src = src.replace(a, b)
    return src


def sa_targets(reason_csv=None):
    """S-a 適用對象（三之二；D-306 ③）：類別＝財務困難，或大類＝不明（必須恰為 2381、9922）。"""
    d = pd.read_csv(reason_csv or DELIST / 'DELIST_REASON.csv', dtype=str)
    unk = set(d.loc[d['大類'] == '不明', '代號'])
    if unk != {'2381', '9922'}:
        raise Refuse(f'分類表大類「不明」不是 2381、9922：{sorted(unk)}')
    return set(d.loc[d['類別'] == '財務困難', '代號']) | unk


def sa_last_index(P, codes):
    """S-a 判定日：引擎面板中該股最後一個有成交（原始收盤有限且 > 0）的列（2381 以引擎實際看得到的日 K 為準，D-307）。回傳 {欄號: 列號}。"""
    out = {}
    for c in codes:
        j = P.ci.get(str(c))
        if j is None:
            continue
        ok = np.flatnonzero(np.isfinite(P.C[:, j]) & (P.C[:, j] > 0))
        if len(ok):
            out[int(j)] = int(ok[-1])
    return out


# ---------------------------------------------------------------- 5.3～5.5 的計數函式（不算報酬；5.3 只用交易明細的損益欄做拆解）
FIVE = ('財務困難', '被併購或私有化', '股份轉換續掛', '其他', '不明')


def reason_table():
    """分類表（三之二）：{代號: dict(類別, 大類, 終止上市日, KY)}；附檔的「終止上市後仍有上櫃交易」10 家另回傳（5.3 另列一欄，MON S3）；
       股份轉換續掛的繼受方代號（「繼受或收購方」欄括號內第一組四碼）回傳 {原代號: 繼受代號}。"""
    import re
    d = pd.read_csv(DELIST / 'DELIST_REASON.csv', dtype=str)
    a = pd.read_csv(DELIST / 'DELIST_REASON_ADDENDUM.csv', dtype=str)
    cls = {r['代號']: dict(cls=r['類別'], big=r['大類'], term=r['終止上市日'], ky=(r['KY或F股'] == '是')) for _, r in d.iterrows()}
    otc_after = set(a.loc[a['列別'].str.startswith('終止上市後仍有上櫃交易'), '代號'])
    succ = {}
    for _, r in d[d['類別'] == '股份轉換續掛'].iterrows():
        m = re.search(r'([1-9]\d{3})', str(r['繼受或收購方']))
        if m:
            succ[r['代號']] = m.group(1)
    return cls, otc_after, succ


def ky_f_codes(k_names=None):
    """外國公司代號（KY、F-、F*）：官方終止清單名稱、分類表 KY 欄、本機日 K 名稱（2015 起 tsd_extra、上櫃 2007～2014）任一符合即算；另加代號 91 開頭（DR）。"""
    out = set()
    for e in json.loads(DELIST_JSON.read_text(encoding='utf-8')):
        n = str(e['Company'])
        if 'KY' in n or n.startswith(('F-', 'F*')):
            out.add(str(e['Code']))
    cls, _, _ = reason_table()
    out |= {c for c, v in cls.items() if v['ky']}
    if k_names is not None:
        x = k_names[k_names['name'].fillna('').str.contains('KY') | k_names['name'].fillna('').str.match(r'^F[-*]')]
        out |= set(x['code'].astype(str))
    return out


def daily_k_names():
    """本機日 K 的（代號, 名稱）對照（tsd_extra/daily、ext_tpex_hist/tables/daily；Asoul 沒有名稱欄）。"""
    parts = []
    for pat in (RS / 'raw' / 'tsd_extra' / 'daily' / '*' / '*.parquet', RS / 'raw' / 'ext_tpex_hist' / 'tables' / 'daily' / '*' / '*.parquet'):
        for f in sorted(glob.glob(str(pat))):
            parts.append(pd.read_parquet(f, columns=['code', 'name']).drop_duplicates())
    return pd.concat(parts, ignore_index=True).drop_duplicates()


def later_delisted_listed_months(k, E, excl, start='2005-01'):
    """5.4 的母體（照 DATAVER-REV-U1 第 10 條口徑）：當月日 K 有上市列的四碼普通股（排除 excl＝KY、F-、DR），且官方終止日晚於該月最後一天。
       回傳 DataFrame[m（Period）, code]。"""
    x = k[(k['mkt'] == 'sii') & k['code'].str.fullmatch(r'[1-9]\d{3}') & ~k['code'].isin(excl) & ~k['code'].str.startswith('91')].copy()
    x['m'] = x['date'].dt.to_period('M')
    km = x[['m', 'code']].drop_duplicates()
    km = km[km['code'].isin(set(E)) & (km['m'] >= pd.Period(start, 'M'))]
    ends = km['m'].dt.to_timestamp(how='end').dt.normalize()
    return km[[E[c] > e for c, e in zip(km['code'], ends)]].reset_index(drop=True)


def coverage_by_year(km, keys):
    """5.4：逐年「後來下市上市公司月」數、營收涵蓋比例、37 個月齊全比例（營收月 m 與前 36 個月都有營收）。keys＝營收版本的鍵集合 ('YYYY-MM', code)。"""
    m = km['m'].tolist(); c = km['code'].tolist()
    have = np.array([(str(a), b) in keys for a, b in zip(m, c)])
    full = np.array([all((str(a - i), b) in keys for i in range(37)) for a, b in zip(m, c)])
    y = np.array([a.year for a in m])
    return {int(v): dict(n=int((y == v).sum()), coverage=float(have[y == v].mean()), full37=float(full[y == v].mean())) for v in sorted(set(y))}


def ifrs_k_missing(Rv, S71, codes):
    """5.4 另一欄（MON S2）：2013 年 IFRS 校正係數 k（s71lib.scope_ratio，n＝1、2、3）算不出的公司家數（只數 codes 內、2013 年有營收的公司）。"""
    yr13 = Rv.loc[pd.Period('2013-01', 'M'):pd.Period('2013-12', 'M')]
    alive = [c for c in codes if c in Rv.columns and yr13[c].notna().any()]
    out = {}
    for n in (1, 2, 3):
        kn = S71.scope_ratio(Rv, n)[0].reindex(alive)
        out[f'k{n}_missing'] = int(kn.isna().sum())
    out['n_alive_2013'] = len(alive)
    return out


def not_filled(km_all, keys_del, cls, rejected, code_reuse, excl):
    """5.5 不補的公司清單：分類表 140 家（D-303 範圍）中，2005-01 至終止月之間「當月有上市日 K、V_U-DEL 仍無營收」的月份，逐家列出與原因：
       KY／F（分類表 KY 欄或外國公司名單）、DR（91 開頭）、代號重用（union_info code_reuse）、異常值不採（rejected_values）、其餘＝所有來源皆無。
       km_all：DataFrame[m, code]（當月有上市日 K，不排除 KY）。回傳 (逐家 list, 依五類的家數與月數)。"""
    rows = []
    rej = {(m[:7], c): ('營收 ≤ 0 或非數字' if str(r).startswith('≤0') else '明顯異常值不採') for m, c, r in zip(rejected['month'], rejected['code'], rejected['reason'])}
    for c, v in sorted(cls.items()):
        ms = sorted(km_all.loc[km_all['code'] == c, 'm'])
        ms = [m for m in ms if m <= pd.Period(v['term'][:7], 'M')]
        miss = [str(m) for m in ms if (str(m), c) not in keys_del]
        if not miss:
            continue
        why = 'KY 或 F 股' if (v['ky'] or c in excl) else 'DR' if c.startswith('91') else '代號重用' if c in code_reuse else None
        reasons = {}
        for m in miss:
            r = why or rej.get((m, c), '所有來源皆無')
            reasons[r] = reasons.get(r, 0) + 1
        rows.append(dict(code=c, term=v['term'], cls=v['cls'], n_listed_months=len(ms), n_missing=len(miss), first_missing=miss[0], last_missing=miss[-1], reasons=reasons))
    by = {}
    for r in rows:
        b = by.setdefault(r['cls'], dict(companies=0, months=0)); b['companies'] += 1; b['months'] += r['n_missing']
    return rows, by


def filled_by_class(prov, cls):
    """MON R4 (b)：5.4「補進的公司月」依五類（V_U-DEL＝旁檔 fill_del＝1）的鍵數與家數；非分類表公司另一類。"""
    d = prov[prov['fill_del'] == 1]
    out = {}
    for c, g in d.groupby('code'):
        k = cls[c]['cls'] if c in cls else '非分類表公司'
        b = out.setdefault(k, dict(keys=0, companies=0)); b['keys'] += len(g); b['companies'] += 1
    return out


def w_bad_months(wl, b0l):
    """MON R1：W 有名單、但 B0 名單裡完全沒有這個月（可算不到 50 檔、不換股）→ 失敗月；B0 為 0 檔而 W 有名單者另列，只報告。"""
    bad = [m for m, v in wl.items() if v and m not in b0l]
    zero = [m for m, v in wl.items() if v and m in b0l and not b0l[m]]
    return bad, zero


def new_listing_successor(first_day, term, data_start):
    """MON R3、R7：繼受代號在日 K 的第一天落在原代號終止上市月的前 1 個月到後 1 個月內，才算「新掛牌」；
       第一天 ≤ 本機日 K 起始日（2007-01-02）者不算（資料起點不是掛牌日，例：2394 → 鴻海 2317）。"""
    if first_day is None or pd.Timestamp(first_day) <= pd.Timestamp(data_start):
        return False
    tm = pd.Period(pd.Timestamp(term), 'M'); fm = pd.Period(pd.Timestamp(first_day), 'M')
    return bool(tm - 1 <= fm <= tm + 1)


def mechanism(tr_x, tr_b, fill_codes, new_codes, cls, otc_after, total_pnl_x):
    """5.3 機制拆解（主跑；只用兩版交易明細）：交易以（代號, 進場日）為鍵。
       新選入＝只在 X（M1）出現的交易；被擠掉＝只在 B0 出現的交易。各自依「新代號／既有代號補月／非補值公司」與分類表五類（非下市公司另一類）拆：
       筆數、平均持有期報酬（proceeds÷cost−1）、損益合計、占 X 總損益（終值−起始）的比例；「終止上市後仍有上櫃交易」的公司另列一欄、不混進五類。
       下市時仍持有（why＝delist）的筆數依五類計數（兩版各一）。"""
    def key(t):
        return set(zip(t['code'].astype(str), t['ent_date'].astype(str)))
    kx, kb = key(tr_x), key(tr_b)

    def grp(t, sel, tot):
        t = t[[(c, d) in sel for c, d in zip(t['code'].astype(str), t['ent_date'].astype(str))]].copy()
        t['ret'] = t['proceeds'].astype(float) / t['cost'].astype(float) - 1; t['pnl'] = t['proceeds'].astype(float) - t['cost'].astype(float)
        t['code'] = t['code'].astype(str)
        t['kind'] = np.where(t['code'].isin(new_codes), '新代號', np.where(t['code'].isin(fill_codes), '既有代號補月', '非補值公司'))
        t['cls'] = [('終止上市後仍有上櫃交易' if c in otc_after else cls[c]['cls']) if c in cls else '非下市公司' for c in t['code']]
        f = lambda g: dict(n=int(len(g)), companies=int(g['code'].nunique()), mean_ret=(float(g['ret'].mean()) if len(g) else None), pnl=float(g['pnl'].sum()), share_of_total_pnl=(float(g['pnl'].sum() / tot) if tot else None))
        return dict(all=f(t), by_kind={k: f(g) for k, g in t.groupby('kind')}, by_class={k: f(g) for k, g in t.groupby('cls')},
                    by_kind_class={f'{a}|{b}': f(g) for (a, b), g in t.groupby(['kind', 'cls'])})
    return dict(new_in_X=grp(tr_x, kx - kb, total_pnl_x), dropped_from_B0=grp(tr_b, kb - kx, total_pnl_x), n_common=len(kx & kb))


def delist_held(tr, cls):
    """下市時仍持有（引擎 why＝delist）的筆數，依五類（非分類表公司另一類）。"""
    t = tr[tr['why'] == 'delist']
    out = {}
    for c in t['code'].astype(str):
        k = cls[c]['cls'] if c in cls else '非分類表公司'
        out[k] = out.get(k, 0) + 1
    return out


# ---------------------------------------------------------------- R2-N、R2-U 用的選股器（複製自 r2008lib.make_selector，0759a41b；不 import）
A_DEF = {'A1': 'STD', 'A2': 'NOMU', 'A3': 'SM3'}
B_DEPTH = {'B1': 10, 'B2': 20}
C_RULE = {'C3': dict(ma=True, mom=0.10), 'C2': dict(ma=True, mom=0.0), 'C1': dict(ma=False, mom=0.0)}
D_SATW = {'D1': 0.7, 'D2': 1.0}
CURRENT = 'A1-B1-C3-D1'


def r2_selector(Z, P, U, b, c, cslib, SL):
    """r2008lib.make_selector 的逐行複製（C3-B1 直接用 s17long.make_selector）。Z＝該算法分數表；cslib、SL（s17long）由呼叫端傳入。"""
    depth = B_DEPTH[b]; rule = C_RULE[c]
    if c == 'C3' and b == 'B1':
        return SL.make_selector(Z, P, U, depth=10, mom_lo=0.10, nsel=10, keep_n=20)
    Zv = Z.to_numpy(float); row = {p: i for i, p in enumerate(Z.index)}
    allcols = list(range(P.N))

    def sel(ctx):
        m = pd.Period(ctx.month, 'M')
        s = Zv[row[m]] if m in row else np.full(P.N, np.nan)
        k = ctx.k; k0 = k - ctx.shift
        if int((U[k0] & np.isfinite(s)).sum()) < 50:
            return dict(targets=[], keep=allcols)
        s = cslib.ins15_mask_row(P, m, k, s)
        fin = U[k] & np.isfinite(s)
        ok_ma = fin & P.F_MA60[k]
        o_ma = np.flatnonzero(ok_ma)[np.argsort(-s[ok_ma], kind='stable')]
        base = o_ma if rule['ma'] else np.flatnonzero(fin)[np.argsort(-s[fin], kind='stable')]
        pool = base[:depth]
        tgt = pool[P.RET20[k, pool] > rule['mom']][:10]
        return dict(targets=[int(j) for j in tgt], keep=[int(j) for j in o_ma[:20]])
    return sel


# ================================================================ 5. 描述統計（第五節；只描述，不判定）
ANN = 245


def logret(nav):
    nav = pd.Series(nav, dtype=float)
    return np.log(nav / nav.shift(1)).iloc[1:]


def mdd(nav):
    nav = pd.Series(nav, dtype=float)
    return float((nav / nav.cummax() - 1).min())


def sharpe245(r):
    r = np.asarray(r, float)
    return float(r.mean() / r.std(ddof=1) * math.sqrt(ANN))


def cagr245(nav):
    nav = pd.Series(nav, dtype=float)
    return float((nav.iloc[-1] / nav.iloc[0]) ** (ANN / (len(nav) - 1)) - 1)


def cagr_cal(nav):
    """日曆天口徑（stlib.cagr、S154 X.cagr、REP-S154：365.25 天）；K1、K2 的 23.50%／23.82% 是這個口徑。"""
    nav = pd.Series(nav, dtype=float)
    return float((nav.iloc[-1] / nav.iloc[0]) ** (365.25 / (nav.index[-1] - nav.index[0]).days) - 1)


SEGS = {'2008～2010': ('2008-01-01', '2010-12-31'), '2011～2018': ('2011-01-01', '2018-12-31'), '2019 起': ('2019-01-01', '2026-12-31'),
        '2013～2018': ('2013-01-01', '2018-12-31')}
SEG_B0 = ('2006-10-20', '2007-12-31')                # 主跑 B 另列


def _seg(x, a, b):
    x = pd.Series(x, dtype=float)
    prev = x.loc[:pd.Timestamp(a) - pd.Timedelta(days=1)]
    y = x.loc[pd.Timestamp(a):pd.Timestamp(b)]
    return pd.concat([prev.iloc[-1:], y]) if len(prev) else y        # 分段起點＝前一交易日收盤


def stats51(nav, e50):
    """5.1：年化（245 日；另列日曆天口徑）、MDD、Sharpe（對數報酬、ddof＝1、√245）、對 0050 年化差。"""
    n = pd.Series(nav, dtype=float); b = pd.Series(e50, dtype=float).reindex(n.index)
    return dict(cagr=cagr245(n), cagr_cal=cagr_cal(n), mdd=mdd(n), sharpe=sharpe245(logret(n).to_numpy()), ex_vs_0050=cagr245(n) - cagr245(b))


def stats52(nav, e50, with_b_head=False):
    """5.2：三段＋2013～2018；主跑 B 另列 2006-10-20～2007-12；逐曆年（年報酬＝年末÷前一年末−1，首年自序列起點）。"""
    n = pd.Series(nav, dtype=float); b = pd.Series(e50, dtype=float).reindex(n.index)
    segs = dict(SEGS)
    if with_b_head:
        segs['2006-10-20～2007-12'] = SEG_B0
    out = {}
    for k, (a, z) in segs.items():
        x = _seg(n, a, z); y = _seg(b, a, z)
        if len(x) > 2:
            out[k] = dict(cagr=cagr245(x), mdd=mdd(x), ex_vs_0050=cagr245(x) - cagr245(y))
    yr = pd.concat([pd.Series([n.iloc[0]], index=[n.index[0].year - 1]), n.groupby(n.index.year).last()]).pct_change().dropna()
    yb = pd.concat([pd.Series([b.iloc[0]], index=[b.index[0].year - 1]), b.groupby(b.index.year).last()]).pct_change().dropna()
    out['yearly'] = {int(y): dict(ret=float(yr[y]), e50=float(yb[y])) for y in yr.index}
    return out


def paired(navs_x, navs_b0, e50):
    """5.1 成對差：同一條路徑 X − B0；20 條取中位數。navs_*：{路徑: nav}，兩邊路徑必須相同。"""
    if set(navs_x) != set(navs_b0):
        raise ValueError('成對差：兩組路徑不同')
    ms = ('cagr', 'cagr_cal', 'mdd', 'sharpe', 'ex_vs_0050')
    d = {}
    for k in sorted(navs_x):
        a, b = stats51(navs_x[k], e50), stats51(navs_b0[k], e50)
        d[k] = {m: a[m] - b[m] for m in ms}
    return dict(by_path=d, median={m: float(np.median([d[k][m] for k in d])) for m in ms}, n=len(d))


CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6)                   # 3.6：S25 原定義 20 條（位移 0～3 × 60／80／100／150／200 萬）
SHIFTS = (0, 1, 2, 3)
PATHS = [(c, s) for s in SHIFTS for c in CAPS]
pkey = lambda cap, s: f'{int(cap / 1e4)}萬|+{s}'
MAIN = (1e6, 0)
CELLS = {                                           # 第四節（執行序列；不再增加）：代號 → (營收版本, 帳戶, 20 條?)
    'B0-A': ('N_A', 'A', True), 'B0-B': ('N_B', 'B', True),
    'M1-A': ('UDEL_A', 'A', True), 'M1-B': ('UDEL_B', 'B', True),
    'Sa-N': ('N_A', 'A', False), 'Sa-U': ('UDEL_A', 'A', False), 'Sb1': ('UDEL_A', 'A', False), 'Sb2': ('UDEL_A', 'A', False),
    'Sc': ('UALL_A', 'A', False), 'W': ('UDEL_A', 'A', False), 'R2-N': ('N_A', 'A', False), 'R2-U': ('UDEL_A', 'A', False),
}
COUNTED = ('M1-A', 'M1-B', 'Sa-N', 'Sa-U', 'Sb1', 'Sb2', 'Sc', 'W', 'R2-N', 'R2-U')     # 第八節 N_upper +10；B0 為驗收不計
