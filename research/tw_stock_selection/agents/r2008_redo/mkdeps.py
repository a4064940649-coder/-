#!/usr/bin/env python3
"""R2008 依賴清單（MON D4、D5）。不算任何報酬。
  python3 -I -B mkdeps.py --write          import 各程式用到的共用模組（不載入面板），把倉庫內已載入模組與 r2008lib.DEP_DATA 的檔寫成 DEPS.sha256
  python3 -I -B mkdeps.py --exright U1|N0  載入面板（只為了讀 cslib.Panel 建立時的除權息修正格數 n_twt49u；不跑引擎、不算報酬），印出 JSON
DEPS.sha256 的格式：'<sha256>  <路徑>'，路徑相對 research/tw_stock_selection（倉庫外的檔寫絕對路徑）。核可後鎖定，r2008lib.check_deps() 逐檔核對。"""
import sys, json
from pathlib import Path

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import r2008lib as R                                    # noqa: E402

if '--write' in sys.argv:
    sys.path.insert(0, str(R.AG / 'long_tool')); sys.path.insert(0, str(R.AG / 'long_s17'))
    sys.path.insert(0, str(R.AG / 'long_base_v3')); sys.path.insert(0, str(R.RS / 'governance'))
    import longtool, s17long, longlib, mtlib            # noqa: F401,E402
    B = R.benchlib()
    for v in ('benchlib_v12', 'benchlib_v13', 'benchlib_v14'):
        try:
            __import__(v)
        except ImportError:
            pass
    mods = R.dep_modules()
    lines = []
    for m in mods:
        if m.startswith('agents/r2008_redo/'):
            continue
        lines.append(f'{R.sha(R.RS / m)}  {m}')
    for k, p in R.DEP_DATA.items():
        p = Path(p)
        rel = str(p.resolve().relative_to(R.RS)) if str(p.resolve()).startswith(str(R.RS)) else str(p)
        lines.append(f'{R.sha(p)}  {rel}')
    (H / 'DEPS.sha256').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'wrote DEPS.sha256: {len(lines)} 列（模組 {len(lines) - len(R.DEP_DATA)}、資料 {len(R.DEP_DATA)}）')
elif '--exright' in sys.argv:
    div = sys.argv[sys.argv.index('--exright') + 1]
    R.check_data()
    R.set_div(div)
    want = R.EXRIGHT_EXPECT.get(div)
    R.EXRIGHT_EXPECT[div] = -1                          # 量測模式：暫不比對
    try:
        R.engine()
    except R.Refuse:
        pass
    print(json.dumps(dict(div=div, exright_info=R._LOADED.get('exright_info'), recorded=want), ensure_ascii=False))
else:
    print(__doc__)
