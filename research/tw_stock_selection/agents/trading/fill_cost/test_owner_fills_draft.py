#!/usr/bin/env python3
"""owner_fills 草稿對現行版：在暫存沙盒裡比對，全部用假帳戶。不讀也不寫 xq_scripts/site/state。
沙盒只複製 xq_scripts/site/*.py（不含 state、data），state/owner 放假檔；research 用符號連結（測試只讀事件封存與 make_list）。
  1. 新舊兩版在同一組假帳戶下，所有輸出檔與畫面逐位元組相同（舊欄位、新欄位填好、新欄位亂填、新欄位插在中間、沒成交、補開盤價、會停下來的錯誤）。
  2. 把草稿放進沙盒，跑完整的 test_owner_tools.py。
用法：python3 -I -B test_owner_fills_draft.py"""
import csv, glob, json, os, shutil, subprocess, sys, tempfile
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(H, *[".."] * 5)); SITE = os.path.join(ROOT, "xq_scripts", "site")
DRAFT = os.path.join(H, "draft", "owner_fills_DRAFT.py"); PY = [sys.executable, "-I", "-B"]
COLS = ["日期", "代號", "買賣", "整股或零股", "委託價", "成交股數", "成交均價", "手續費", "交易稅", "當日整股開盤價", "備註"]; OPT = ["成交時間", "成交當下整股價"]
FAIL = []
def ok(c, m): print(("  通過 " if c else "  失敗 ") + m); FAIL.extend([] if c else [m])
def wcsv(p, rows):
    with open(p, "w", encoding="utf-8", newline="") as fh: csv.writer(fh).writerows(rows)
def account(d, rows, cash=1000000):
    os.makedirs(os.path.join(d, "orders")); json.dump({"現金": cash, "底倉股數": None, "截至": "t0"}, open(os.path.join(d, "account_init.json"), "w")); wcsv(os.path.join(d, "fill_log.csv"), rows)
    json.dump({"訊號日": "2026-12-11", "換股後底倉股數": 2900, "合計": {"預估現金剩餘": 1000}, "下單表": [{"動作": "買進", "代號": "2222", "股數": 1000, "參考價": 50}, {"動作": "買進", "代號": "1111", "股數": 1500, "參考價": 100}]},
              open(os.path.join(d, "orders", "owner_orders_2026-12.json"), "w"))
    wcsv(os.path.join(d, "cash_events.csv"), [["日期", "類別", "代號", "金額", "股數變動", "備註"], ["2026-12-30", "現金股利", "0050", 3000, "", ""]])
def sandbox(t, name, draft):
    s = os.path.join(t, name, "xq_scripts", "site"); os.makedirs(s)
    for p in glob.glob(os.path.join(SITE, "*.py")): shutil.copy(p, s)
    if draft: shutil.copy(DRAFT, os.path.join(s, "owner_fills.py"))
    os.symlink(os.path.join(ROOT, "research"), os.path.join(t, name, "research")); return s
def run(site, d, extra):
    r = subprocess.run(PY + [os.path.join(site, "owner_fills.py"), "--state-dir", d, "--asof", "2027-01-14", *extra], capture_output=True, text=True)
    return r.returncode, r.stdout.replace(d, "<D>"), r.stderr.replace(d, "<D>"), {os.path.relpath(p, d): open(p, "rb").read() for p in glob.glob(d + "/**", recursive=True) if os.path.isfile(p)}


BASE = [["2026-12-14", "1111", "買", "整股", 110, 1000, 100, 143, 0, 100, ""], ["2026-12-14", "1111", "買", "零股", 110, 500, 100.3, 71, 0, 100, ""], ["2026-12-14", "2222", "買", "整股", 55, 0, "", "", "", 50, "開盤漲停刪單"],
        ["2026-12-14", "0050", "買", "整股", 109.05, 3000, 99, 423, 0, 99, ""], ["2027-01-13", "1111", "賣", "零股", 99, 200, 119, 34, 71, 121, ""]]
with_opt = lambda f: [COLS + OPT] + [r + f(i) for i, r in enumerate(BASE)]
blank = [r[:9] + [""] + r[10:] for r in BASE]
mid = [[*r[:7], *o, *r[7:]] for r, o in zip([COLS] + BASE, [OPT] + [["09:00:07", 100.1]] * 5)]
with tempfile.TemporaryDirectory(prefix="ofdraft_") as t:
    old, new = sandbox(t, "old", False), sandbox(t, "new", True)
    tsd = os.path.join(t, "tsd"); os.makedirs(os.path.join(tsd, "data", "universe", "daily")); g = ["git", "-C", tsd, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
    wcsv(os.path.join(tsd, "data", "universe", "daily", "2026-12-14.csv"), [["market", "stock_id", "open", "close"], ["twse", "1111", 100.5, 101], ["twse", "0050", 99, 99.5], ["twse", "2222", 55, 55]])
    subprocess.run(["git", "init", "-q", tsd], check=True); subprocess.run(g + ["add", "-A"], check=True); subprocess.run(g + ["commit", "-qm", "x"], check=True)
    sell = ["2027-01-14", "0050", "賣", "整股", 90, 4000, 100, 100, 100, 100, ""]; big = ["2027-01-14", "3333", "買", "整股", 900, 2000, 800, 1140, 0, 800, ""]
    CASES = {"舊欄位": ([COLS] + BASE, [], 0), "新欄位填好": (with_opt(lambda i: ["09:00:07", 100.1]), [], 0), "新欄位空白": (with_opt(lambda i: ["", ""]), [], 0), "新欄位亂填": (with_opt(lambda i: ["九點多", "看不到"]), [], 0),
             "新欄位插在中間": (mid, [], 0), "列尾少填新欄位": ([COLS + OPT] + BASE, [], 0), "用官方日 K 補開盤價": ([COLS] + blank, ["--tsd", tsd, "--raw", ""], 0),
             "賣超過持股會停": ([COLS] + BASE + [sell], [], 1), "現金變負會停": ([COLS] + BASE + [big], [], 1), "少必要欄位會停": ([[*r[:4], *r[5:]] for r in [COLS] + BASE], [], 1)}
    keep = {}
    print("一、新舊兩版逐位元組比對（假帳戶）")
    for k, (rows, extra, rc) in CASES.items():
        o = []
        for v, s in (("o", old), ("n", new)): d = os.path.join(t, "acct_" + v, k); account(d, rows); o.append(run(s, d, extra))
        ok(o[0] == o[1] and o[0][0] == rc and ("account.json" in o[1][3]) == (rc == 0), f"{k}：結束碼 {o[1][0]}、{len(o[1][3])} 個檔與畫面相同"); keep[k] = {a: b for a, b in o[1][3].items() if a != "fill_log.csv"}
    ok(all(keep[k] == keep["舊欄位"] for k in ("新欄位填好", "新欄位空白", "新欄位亂填", "新欄位插在中間", "列尾少填新欄位")), "同一批成交，有沒有填新欄位，輸出檔都逐位元組相同")
    print("二、草稿放進沙盒跑 test_owner_tools.py（state/owner 是假帳戶）")
    res = []
    for s in (old, new):
        d = os.path.join(s, "state", "owner"); account(d, [COLS] + BASE); assert run(s, d, [])[0] == 0
        r = subprocess.run(PY + [os.path.join(s, "test_owner_tools.py")], capture_output=True, text=True); res.append((r.returncode, r.stdout.count("  通過 "), r.stdout.count("  失敗 "), r.stdout.count("  略過 ")))
        if r.returncode: print(r.stdout[-1500:], r.stderr[-1500:])
    ok(res[0] == res[1] and res[1][0] == 0 and res[1][2] == 0, f"現行版（結束碼、通過、失敗、略過）＝{res[0]}；草稿＝{res[1]}")
print("結果：" + ("全部通過" if not FAIL else f"{len(FAIL)} 項失敗")); sys.exit(bool(FAIL))
