#!/usr/bin/env python3
"""make_top20_perf.py 的測試：全用暫存裡自造的小倉庫與假股票，不讀正式資料、帳戶檔，不連網。python3 -I -B test_top20_perf.py [程式路徑]"""
import copy, json, os, shutil, subprocess, sys, tempfile
H = os.path.dirname(os.path.abspath(__file__)); SITE = os.path.abspath(os.path.join(H, *[".."] * 5, "xq_scripts", "site"))
SRC = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(H, "make_top20_perf.py")
T = tempfile.mkdtemp(prefix="t20_"); S = T + "/site"; os.makedirs(S); [shutil.copy(f"{SITE}/{n}.py", S) for n in ("ledger", "live_tr", "monthly_rebalance")]; shutil.copy(SRC, S + "/make_top20_perf.py")
D = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08"]; n = [0, 0]; seq = [0]
#        代號: [(開, 收, 漲跌價差), ...四天]
PX = {"9001": [(100, 100, 0), (101, 105, 5), (106, 110, 5), (111, 120, 10)], "9002": [(50, 50, 0), (50, 48, -2), (47, 45, -3), (45, 40, -5)],
      "9003": [(20, 20, 0), (22, 22, 2), (22, 21, -1), (21, 24, 3)], "0050": [(80, 80, 0), (81, 82, 2), (82, 83, 1), (83, 84, 1)]}


def ok(c, t, extra=""): n[0 if c else 1] += 1; print(("通過 " if c else "失敗 ") + t + ("" if c else "　" + str(extra)[:500]))


def case(px=PX, last=D[3], ev=None, sig=D[0], days=4, tweak=None, twice=False):
    seq[0] += 1; r = f"{T}/c{seq[0]}"; g = r + "/tsd"; u = g + "/data/universe"; os.makedirs(u + "/daily"); os.makedirs(r + "/data")
    for i, d in enumerate(D[:days]):
        with open(f"{u}/daily/{d}.csv", "w", encoding="utf-8") as f:
            f.write("date,stock_id,name,market,open,high,low,close,change\n")
            for c, v in px.items():
                if v[i] is not None: o, cl, ch = v[i]; f.write(f"{d},{c},測{c},twse,{'' if o is None else o},,,{'' if cl is None else cl},{ch}\n")
    for (folder, d), body in (ev or {}).items():
        os.makedirs(f"{u}/{folder}", exist_ok=True)
        with open(f"{u}/{folder}/{d}.csv", "w", encoding="utf-8") as f: f.write("date,stock_id,kind,reason,pre_close,ref_price,value\n" + body + "\n")
    for a in (["init", "-q"], ["add", "."], ["-c", "user.name=x", "-c", "user.email=x@x", "-c", "commit.gpgsign=false", "commit", "-qm", "x"]): subprocess.run(["git", "-C", g] + a, check=True)
    codes = ["9001", "9002", "9003"]
    L = {"status": "有訊號", "sig_date": sig, "top20": [{"code": c} for c in codes], "f1": [{"code": "9001"}]}
    J = {"rows": [{"名次": i + 1, "代號": c, "名稱": "測" + c, "SURGE": 1.0, "收盤": float(PX[c][0][1]), "入選": "是" if c == "9001" else ""} for i, c in enumerate(codes)], "meta": [{"label": "資料最後一天", "value": last}]}
    if tweak: tweak(L, J)
    for q, o in ((r + "/l.json", L), (r + "/data/top20.json", J)):
        with open(q, "w", encoding="utf-8") as f: json.dump(o, f, ensure_ascii=False)
    rb = lambda: open(r + "/data/top20.json", "rb").read(); b = rb()
    run = lambda: subprocess.run([sys.executable, "-I", "-B", S + "/make_top20_perf.py", r + "/l.json", r + "/data", g, "--twt49u", r + "/none"], capture_output=True, text=True)
    q = run(); a1 = rb()
    if twice: q = run(); ok(rb() == a1, "重跑一次結果逐位元組相同")
    return q, J, (json.loads(a1, parse_float=lambda v: round(float(v), 2)) if q.returncode == 0 else {"rows": [{}] * 5, "meta": []}), a1 == b


q, J, R, _ = case(twice=True); X = R["rows"]; A, B = "從進榜日收盤%", "從隔天開盤%"
ok(q.returncode == 0 and len(X) == 5, "三檔加兩列對照", q.stderr)
ok(all({k: x[k] for k in y} == y for x, y in zip(X, J["rows"])), "原有欄位與順序都沒有動")
ok([x[A] for x in X[:3]] == [20.0, -20.0, 20.0], "從進榜日收盤：手算 +20、−20、+20", [x[A] for x in X])
ok([x[B] for x in X[:3]] == [18.81, -20.0, 9.09], "從隔天開盤：手算 +18.81、−20、+9.09", [x[B] for x in X])
ok((X[3]["名稱"], X[3][A], X[3][B]) == ("3 檔簡單平均", 6.67, 2.63), "簡單平均：先平均再四捨五入", X[3])
ok((X[4]["代號"], X[4]["收盤"], X[4][A], X[4][B]) == ("0050", 80.0, 5.0, 3.7), "0050 同期", X[4])
ok([x["列別"] for x in X] == ["個股"] * 3 + ["對照"] * 2 and not any("入選" in str(x["名稱"]) for x in X), "沒有「入選者平均」")
ok(X[2]["漲跌備註"] == "下單日開盤就漲停，買不到" and X[0]["漲跌備註"] == "", "開盤漲停有註明", X[2])
ok(X[0]["隔天開盤日"] == D[1] and X[0]["最新收盤日"] == D[3], "日期對")
case_raw = json.load(open(f"{T}/c1/data/top20.json", encoding="utf-8"))["rows"]; ok(case_raw[0][B] == 18.8119 and case_raw[3][A] == 6.6667, "檔裡留四位小數", case_raw[0])
t = json.dumps(R, ensure_ascii=False); ok("只有一個月，不能當成規律" in t and "不是策略績效" in t and "沒有還原除權息" in t, "三句說明都在")
_, _, R, _ = case(days=1, last=D[0]); ok(all(x.get(A, 1) is None and x["隔天開盤"] is None and x["最新收盤"] is None for x in R["rows"]) and R["rows"][3]["漲跌備註"] == "", "出名單日當晚：還沒有下單日，漲跌空著、不當成 0%", R)
_, _, R, _ = case(last=D[1], days=2); ok(R["rows"][0].get(A) == 5.0 and R["rows"][0].get(B) == 3.96, "下單日當天收盤：算得出來", R["rows"][0])
_, _, R, _ = case(last=D[2]); ok(R["rows"][0].get(A) == 10.0 and R["rows"][0]["最新收盤日"] == D[2], "以資料最後一天為準，不偷用更新的日子")
_, _, R, _ = case(ev={("exright", D[2]): f"{D[2]},9002,息,,48,46,2"}); r = R["rows"]; ok(r[1].get("未還原") == "1/7 息" and r[1][A] == -20.0 and r[0]["未還原"] == "", "除息：有標記，漲跌仍用原始價", r[1])
_, _, R, _ = case(ev={("reduce", D[2]): f"{D[2]},9002,,彌補虧損,48,60,"}); ok(R["rows"][1].get("未還原") == "1/7 彌補虧損", "減資有標記", R["rows"][1])
_, _, R, _ = case(ev={("exright", D[0]): f"{D[0]},9002,息,,52,50,2"}); ok(R["rows"][1].get("未還原") == "", "出名單日當天的除息不算在期間裡", R["rows"][1])
p = copy.deepcopy(PX); p["9002"][2] = (47, 45, 0); _, _, R, _ = case(p); ok("待查" in R["rows"][1].get("漲跌備註", "") and any(m["label"] == "漲跌警告" for m in R["meta"]), "疑似除權息但沒公告：列待查", R["rows"][1])
p = copy.deepcopy(PX); p["9002"][3] = (None, None, 0); _, _, R, _ = case(p); r = R["rows"][1]; ok(r.get("最新收盤") == 45.0 and r["最新收盤日"] == D[2] and "1/8 沒有收盤價" in r["漲跌備註"], "最後一天沒成交：用最近一次並註明", r)
p = copy.deepcopy(PX); p["9002"][1] = (None, None, 0); _, _, R, _ = case(p); r = R["rows"]; ok(r[1].get(B, 1) is None and r[1][A] == -20.0 and "只有 2 檔" in r[3]["漲跌備註"], "下單日沒開盤價：那一欄空著，平均註明少一檔", r[3])
p = copy.deepcopy(PX); p["9002"][1:] = [None] * 3; _, _, R, _ = case(p); r = R["rows"][1]; ok(r.get(A, 1) is None and "下單日以後沒有成交" in r["漲跌備註"], "一直停牌：不寫 0%", r)


def bad(name, word, **k):
    q, _, _, same = case(**k); ok(q.returncode == 1 and word in q.stderr and same, "會停、不改檔：" + name, q.stderr)


bad("股票和名單不同", "名單不同", tweak=lambda L, J: L["top20"].reverse())
bad("入選不同", "入選", tweak=lambda L, J: L["f1"].clear())
bad("名單是無訊號", "名單不同", tweak=lambda L, J: L.update(status="無訊號"))
bad("出名單日收盤和官方不同", "官方日 K", tweak=lambda L, J: J["rows"][1].update(收盤=49.0))
bad("沒有資料最後一天", "沒有出名單日", tweak=lambda L, J: J["meta"].clear())
p = copy.deepcopy(PX); p["0050"][1] = (None, 82, 2); bad("0050 沒有開盤價", "0050", px=p)
p = copy.deepcopy(PX); del p["0050"]; bad("沒有 0050", "0050", px=p)
shutil.rmtree(T); print(f"{n[0]} 過、{n[1]} 不過"); sys.exit(bool(n[1]))
