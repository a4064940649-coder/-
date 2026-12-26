#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 產品擁有者「實際帳戶」的成交紀錄 → 帳戶狀態（持股、成本、現金）＋成交價相對當日整股開盤價的差（整股、零股分開統計）。
# 2026-12-04 加（EXEC-1204）。只讀寫檔案，不連券商。只用標準函式庫。
#
# 執行日收盤後（成交紀錄填好之後）：
#   python3 -I -B xq_scripts/site/owner_fills.py [--tsd <官方日K倉庫>]
#   讀 state/owner/account_init.json（起始現金）、state/owner/fill_log.csv（成交紀錄，累積記、不要刪舊列）、
#      state/owner/cash_events.csv（選用：入金／出金／現金股利／股數調整）、state/owner/orders/owner_orders_*.json（取底倉股數），
#   寫 state/owner/holdings.csv、account.json（下次 owner_orders.py 讀這兩個）、fill_stats.csv（逐筆）、fill_report.txt（統計）。
#
# 做法：每次都從起始狀態把「全部」成交紀錄重算一遍（不是在上次結果上累加），所以重跑幾次結果都一樣，改錯字重跑即可。
# 成交紀錄欄位（一筆委託一列；整股與零股分開各一列；沒成交也記、成交股數填 0）：
#   日期,代號,買賣,整股或零股,委託價,成交股數,成交均價,手續費,交易稅,當日整股開盤價,備註
#   - 買賣：買／賣。整股或零股：整股／零股（盤中零股、盤後零股也可以，含「零」字就算零股）。
#   - 當日整股開盤價：該檔當天 09:00 整股開盤價。有給 --tsd 時空白會自動補，填了會核對（不同會警告，以官方日 K 為準）。
#   - 代號以「範例」或「#」開頭的列略過。
#   - 選填兩欄（2027-01 加；舊紀錄沒有這兩欄照常讀）：成交時間（時:分:秒，分批成交填第一筆）、成交當下整股價（零股成交那一刻整股市場的成交價）。
#     這支只把原文帶進來，不檢查、不參與記帳、不寫進任何輸出；檢查與統計在研究中心的 fill_ratio_export.py。
# 「差%」＝成交均價 ÷ 當日整股開盤價 − 1；「不利差%」買進＝差%、賣出＝−差%（正的＝比開盤價吃虧）。
#   回測假設照開盤價成交再加每邊「半檔＋0.3%」；S86 指出零股實際差多少是最大的未驗證成本，所以零股、整股分開統計。
# 成本：買進總成本＝成交金額＋手續費；賣出依平均成本法沖銷，已實現損益＝成交金額 − 手續費 − 交易稅 − 沖銷成本。
# 2026-12-04 加（EXEC-1204b；兩個都只提醒，不改帳、不改規則、不下單）：
#   - 沒成交提醒：拿 orders/ 最近一張下單表對成交紀錄，列出「該賣沒賣到」（下一個交易日再掛，附掛單價算法）、「該買沒買到」（錢留現金、下月重新分配），
#     以及賣單沒成交時交割現金夠不夠的估算。寫在 fill_report.txt 第五節。
#   - 除權息／減資／分割提醒：呼叫 owner_events.py（只讀本機事件資料），列出持有期間已發生但 cash_events.csv 還沒記的、和未來 10 個交易日內看得到的。
#     寫在 fill_report.txt 第六節與 event_reminders.txt。不會自動寫 cash_events.csv。--no-event-check 可以關掉。
# 個資：這些檔只記代號、股數、價格、日期、現金；不要放姓名、帳號、券商。
import argparse, csv, glob, importlib.util, io, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
OWNER_DEFAULT = os.path.join(HERE, "state", "owner")
FILL_COLS = ["日期", "代號", "買賣", "整股或零股", "委託價", "成交股數", "成交均價", "手續費", "交易稅", "當日整股開盤價", "備註"]
FILL_OPT_COLS = ["成交時間", "成交當下整股價"]      # 選填；不列入必要欄位檢查
EVENT_COLS = ["日期", "類別", "代號", "金額", "股數變動", "備註"]
E50 = "0050"
SLIP_ASSUMED = 0.3            # 回測每邊滑價假設（%；另加半個跳動點）
RAW_DEFAULT = os.path.join(HERE, "..", "..", "research", "tw_stock_selection", "raw", "jb7k6295r7-bot_tw-stock-data")   # 研究中心的官方日 K 封存（較舊的日子在這裡）
MAX_DIFF = 10.5               # 成交價和開盤價差超過這個 %（超過漲跌幅）＝一定有欄位填錯，不列入統計


def fnum(s, what, row, allow_blank=False):
    s = str(s if s is not None else "").replace(",", "").strip()
    if s == "":
        if allow_blank: return None
        raise SystemExit(f"成交紀錄第 {row} 列「{what}」是空的")
    try: return float(s)
    except ValueError: raise SystemExit(f"成交紀錄第 {row} 列「{what}」不是數字：{s}")


def chk_date(s, where):
    s = str(s or "").strip().replace("/", "-")
    p = s.split("-")
    if len(p) != 3 or not all(x.isdigit() for x in p): raise SystemExit(f"{where} 的日期要寫成 YYYY-MM-DD：{s}")
    return f"{int(p[0]):04d}-{int(p[1]):02d}-{int(p[2]):02d}"


def read_fills(path):
    out = []
    if not os.path.exists(path): return out
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rd = csv.DictReader(fh)
        miss = [c for c in FILL_COLS[:-1] if c not in (rd.fieldnames or [])]
        if miss: raise SystemExit(f"成交紀錄 {path} 少了欄位：{'、'.join(miss)}")
        for i, r in enumerate(rd, start=2):
            code = (r.get("代號") or "").strip(); d0 = (r.get("日期") or "").strip()
            if (not code and not d0) or code.startswith(("範例", "#")) or d0.startswith("#"): continue
            side = (r.get("買賣") or "").strip(); kind = (r.get("整股或零股") or "").strip()
            if side not in ("買", "賣"): raise SystemExit(f"成交紀錄第 {i} 列「買賣」要填 買 或 賣：{side}")
            if kind != "整股" and "零" not in kind: raise SystemExit(f"成交紀錄第 {i} 列「整股或零股」要填 整股 或 零股：{kind}")
            n = fnum(r.get("成交股數"), "成交股數", i)
            if n < 0 or abs(n - round(n)) > 1e-9: raise SystemExit(f"成交紀錄第 {i} 列成交股數要是 0 或正整數：{n}")
            n = int(round(n))
            f = dict(row=i, 日期=chk_date(d0, f"成交紀錄第 {i} 列"), 代號=code, 買賣=side, 類別="整股" if kind == "整股" else "零股", 委託價=fnum(r.get("委託價"), "委託價", i, True),
                     成交股數=n, 成交均價=fnum(r.get("成交均價"), "成交均價", i, n == 0), 手續費=fnum(r.get("手續費"), "手續費", i, n == 0) or 0.0,
                     交易稅=fnum(r.get("交易稅"), "交易稅", i, True) or 0.0, 開盤=fnum(r.get("當日整股開盤價"), "當日整股開盤價", i, True), 備註=(r.get("備註") or "").strip(), 警告=[])
            for c in FILL_OPT_COLS: f[c] = (r.get(c) or "").strip()
            if n and f["成交均價"] <= 0: raise SystemExit(f"成交紀錄第 {i} 列成交均價要大於 0")
            if f["類別"] == "整股" and n % 1000: f["警告"].append("整股成交股數不是 1000 的倍數")
            if f["類別"] == "零股" and n >= 1000: f["警告"].append("零股成交股數 ≥ 1000")
            if n and f["委託價"] is not None and ((side == "買" and f["成交均價"] > f["委託價"] + 1e-9) or (side == "賣" and f["成交均價"] < f["委託價"] - 1e-9)):
                f["警告"].append("成交均價比委託價差（限價單不應該發生，請核對）")
            if side == "買" and f["交易稅"]: f["警告"].append("買進不應有交易稅")
            out.append(f)
    return out


def read_events(path):
    out = []
    if not path or not os.path.exists(path): return out
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for i, r in enumerate(csv.DictReader(fh), start=2):
            d0 = (r.get("日期") or "").strip(); kind = (r.get("類別") or "").strip()
            if not d0 or d0.startswith(("#", "範例")): continue
            if kind not in ("入金", "出金", "現金股利", "股數調整"): raise SystemExit(f"現金事件檔第 {i} 列類別要是 入金／出金／現金股利／股數調整：{kind}")
            amt = float(str(r.get("金額") or "0").replace(",", "") or 0); dsh = float(str(r.get("股數變動") or "0").replace(",", "") or 0)
            if kind != "股數調整" and amt < 0: raise SystemExit(f"現金事件檔第 {i} 列金額請填正數（出金用類別表示）")
            out.append(dict(row=i, 日期=chk_date(d0, f"現金事件檔第 {i} 列"), 類別=kind, 代號=(r.get("代號") or "").strip(), 金額=amt, 股數變動=int(round(dsh)), 備註=(r.get("備註") or "").strip()))
    return out


def official_opens(repos, day, field="open"):
    """官方日 K 那一天的整股開盤價 {代號: 開盤}（field="close"＝收盤價）；依序試各倉庫，都讀不到回傳 None（不連網、不猜）。"""
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1")
    for rp in repos:
        if not rp or not os.path.isdir(rp): continue
        r = subprocess.run(["git", "-C", rp, "show", f"HEAD:data/universe/daily/{day}.csv"], capture_output=True, env=env)
        if r.returncode != 0: continue
        out = {}
        for row in csv.DictReader(io.StringIO(r.stdout.decode("utf-8-sig"))):
            if (row.get("market") or "") not in ("twse", "tpex"): continue
            try: o = float(row.get(field) or "")
            except ValueError: continue
            if o > 0: out[str(row.get("stock_id")).strip()] = o
        return out
    return None


def replay(init_cash, fills, events, strict=True):
    """從起始現金把事件與成交照日期重算。回傳（現金, 持股 {代號: [股數, 總成本]}, 已實現損益, 逐日現金最低點, 每個成交日的現金 {日期: dict}）。
    strict=False：現金變負也繼續算（只給「沒成交提醒」估交割現金用；正式記帳一律 strict）。"""
    cash = float(init_cash); pos = {}; realized = 0.0; daily = {}; low = (cash, None)
    days = sorted({f["日期"] for f in fills} | {e["日期"] for e in events})
    for d in days:
        for e in [e for e in events if e["日期"] == d]:
            if e["類別"] in ("入金", "現金股利"): cash += e["金額"]
            elif e["類別"] == "出金": cash -= e["金額"]
            else:
                if not e["代號"]: raise SystemExit(f"現金事件檔第 {e['row']} 列股數調整要填代號")
                p = pos.setdefault(e["代號"], [0, 0.0]); p[0] += e["股數變動"]
                if p[0] < 0: raise SystemExit(f"現金事件檔第 {e['row']} 列：{e['代號']} 調整後股數變成負的")
        fs = [f for f in fills if f["日期"] == d]; c0 = cash; pay = got = 0.0
        for f in sorted(fs, key=lambda f: (f["買賣"] != "賣", f["row"])):          # 同一天先算賣再算買（和交割淨額一致）
            n = f["成交股數"]; f["成交金額"] = n * (f["成交均價"] or 0.0); f["已實現損益"] = None
            if not n: continue
            p = pos.setdefault(f["代號"], [0, 0.0])
            if f["買賣"] == "買":
                p[0] += n; p[1] += f["成交金額"] + f["手續費"]; cash -= f["成交金額"] + f["手續費"]; pay += f["成交金額"] + f["手續費"]
            else:
                if n > p[0]: raise SystemExit(f"成交紀錄第 {f['row']} 列：{d} 賣 {f['代號']} {n:,} 股，但帳上只有 {p[0]:,} 股（少記了買進、或代號打錯？）")
                c = p[1] * n / p[0]; net = f["成交金額"] - f["手續費"] - f["交易稅"]
                f["已實現損益"] = net - c; realized += net - c
                p[0] -= n; p[1] -= c; cash += net; got += net
        if fs: daily[d] = dict(成交前現金=c0, 買進應付=pay, 賣出實收=got, 成交後現金=cash)
        if cash < low[0]: low = (cash, d)
        if strict and cash < -0.5: raise SystemExit(f"{d} 的成交算完之後現金變成負的（{cash:,.0f} 元）。請檢查成交紀錄有沒有重複或打錯；如果是另外匯錢進來，請在 cash_events.csv 記一筆「入金」。沒有寫任何檔。")
    return cash, {c: p for c, p in pos.items() if p[0]}, realized, low, daily


def slip_stats(fills):
    """整股／零股 × 買／賣 的「不利差%」統計。"""
    out = []
    for kind in ("整股", "零股"):
        for side in ("買", "賣", "買＋賣"):
            fs = [f for f in fills if f["類別"] == kind and f["成交股數"] and f.get("不利差%") is not None and (side == "買＋賣" or f["買賣"] == side)]
            if not fs: out.append(dict(類別=kind, 買賣=side, 筆數=0)); continue
            amt = sum(f["成交金額"] for f in fs); x = [round(f["不利差%"], 9) + 0.0 for f in fs]
            out.append(dict(類別=kind, 買賣=side, 筆數=len(fs), 成交金額=amt, 平均不利差=sum(x) / len(x), 金額加權不利差=sum(f["不利差%"] * f["成交金額"] for f in fs) / amt,
                            最大不利差=max(x), 最小不利差=min(x), 多付或少收的錢=sum(f["不利差%"] / 100 * f["成交股數"] * f["開盤"] for f in fs)))
    return out


def pick_base(plans_dir, last_fill_day, n50, override, prev):
    """底倉股數：最近一張（訊號日早於最後成交日的）下單表記的「換股後底倉股數」，不超過實際 0050 股數。"""
    if override is not None: return min(float(override), n50), "指令列 --base-shares"
    best = None
    for p in sorted(glob.glob(os.path.join(plans_dir, "owner_orders_*.json"))):
        try: J = json.load(open(p, encoding="utf-8"))
        except Exception: continue
        if J.get("訊號日") and last_fill_day and J["訊號日"] < last_fill_day and J.get("換股後底倉股數") is not None:
            if best is None or J["訊號日"] > best[0]: best = (J["訊號日"], float(J["換股後底倉股數"]), os.path.basename(p))
    if best is None: return (None if prev is None else min(float(prev), n50)), "找不到對應的下單表 json，沿用起始值（空白＝下次當成新開始，底倉＝總資產 30%）"
    b = min(best[1], n50)
    return b, f"{best[2]}（訊號日 {best[0]}）的換股後底倉 {best[1]:,.0f} 股" + ("" if b == best[1] else f"，但實際 0050 只有 {n50:,} 股，改記 {b:,.0f} 股")


def _limit_prices():
    """monthly_rebalance.py 的 limit_prices（只用標準函式庫；和 owner_orders.py 同一個函式，不另寫一份）。讀不到回傳 None。"""
    try:
        sp = importlib.util.spec_from_file_location("monthly_rebalance", os.path.join(HERE, "monthly_rebalance.py")); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
        return m.limit_prices
    except Exception:
        return None


def unfilled(plans_dir, fills, pos, daily, closes=None):
    """拿最近一張「有成交紀錄」的下單表對成交紀錄。只提醒，不改任何東西。
    pos＝{代號: [股數, 成本]}（目前持股）；daily＝replay() 的每日現金；closes(日)＝{代號: 官方收盤} 或 None。
    回傳 dict(lines＝報告文字, sells＝該賣沒賣到, buys＝該買沒買到, cash＝交割現金估算, sheet＝用的下單表檔名)。"""
    out = dict(lines=[], sells=[], buys=[], cash=[], sheet=None, extra=[])
    sheets = []
    for p in sorted(glob.glob(os.path.join(plans_dir, "owner_orders_*.json"))):
        try: J = json.load(open(p, encoding="utf-8"))
        except Exception: continue
        if J.get("訊號日") and isinstance(J.get("下單表"), list): sheets.append((J["訊號日"], os.path.basename(p), J))
    sheets.sort(key=lambda x: x[:2])
    if not sheets:
        out["lines"] = ["  orders/ 裡找不到含下單表的 json（還沒跑 owner_orders.py？），沒有比對。"]; return out
    win = lambda i: [f for f in fills if f["日期"] > sheets[i][0] and (i + 1 == len(sheets) or f["日期"] <= sheets[i + 1][0])]
    k = max((i for i in range(len(sheets)) if win(i)), default=None)
    L = out["lines"]
    if k is None:
        L.append(f"  最近一張下單表 {sheets[-1][1]}（訊號日 {sheets[-1][0]}）之後還沒有任何成交紀錄（還沒執行、或還沒記），沒有比對。"); return out
    sig, name, J = sheets[k]; fs = win(k); out["sheet"] = name
    exec_day = min(f["日期"] for f in fs); last_day = max(f["日期"] for f in fs)
    L.append(f"  對照下單表 {name}（訊號日 {sig}{'；演練' if J.get('演練') else ''}）與 {exec_day}" + (f"～{last_day}" if last_day != exec_day else "") + f" 的成交紀錄 {len(fs)} 列。")
    if k + 1 < len(sheets):
        L.append(f"  注意：之後已經有新的下單表 {sheets[-1][1]}（訊號日 {sheets[-1][0]}，還沒有成交紀錄）；沒賣掉的部分以新表為準。")
    lp = _limit_prices(); planned = set()
    for r in J["下單表"]:
        act = r.get("動作"); code = str(r.get("代號") or "")
        if act not in ("賣出", "買進") or not code: continue
        side = "賣" if act == "賣出" else "買"; planned.add((code, side))
        P = int(r.get("股數") or 0); mine = [f for f in fs if f["代號"] == code and f["買賣"] == side]; F = sum(f["成交股數"] for f in mine)
        ref = r.get("參考價") or 0; tried = sorted({f["日期"] for f in mine})
        how = ("成交紀錄裡沒有這一筆（沒送單、或忘了記？）" if not mine else f"{'、'.join(tried)} 有掛單" + ("，一股都沒成交" if not F else f"，只成交 {F:,} 股"))
        if F > P: out["extra"].append(f"{code} {act}成交 {F:,} 股，比下單表的 {P:,} 股多，請核對有沒有重複記或多下。")
        if side == "賣":
            rest = min(P - F, pos.get(code, [0])[0])
            if rest <= 0: continue
            it = dict(代號=code, 名稱=r.get("名稱", ""), 應賣=P, 已賣=F, 還沒賣=rest, 約金額=rest * ref, 說明=how, 最後掛單日=tried[-1] if tried else exec_day, 參考收盤=None, 下一日掛單價=None)
            cl = closes(it["最後掛單日"]) if closes else None
            if cl and cl.get(code) and lp:
                it["參考收盤"] = cl[code]; _, ld, _, spx = lp(cl[code], code.startswith("00")); it["跌停價"] = ld; it["下一日掛單價"] = spx
            out["sells"].append(it)
        else:
            rest = P - F
            if rest <= 0: continue
            out["buys"].append(dict(代號=code, 名稱=r.get("名稱", ""), 應買=P, 已買=F, 沒買到=rest, 約金額=rest * ref, 說明=how))
    for f in fs:
        if f["成交股數"] and (f["代號"], f["買賣"]) not in planned:
            out["extra"].append(f"{f['日期']} {f['買賣']} {f['代號']} {f['成交股數']:,} 股不在這張下單表上（代號打錯、或另外下的單？）。")
    L.append(f"  甲、該賣沒賣到：{len(out['sells'])} 檔" + ("　← 下一個交易日開盤再掛（回測規則：開盤跌停賣不掉就隔天再賣）" if out["sells"] else ""))
    for it in out["sells"]:
        L.append(f"    {it['代號']} {it['名稱']}：應賣 {it['應賣']:,} 股、已賣 {it['已賣']:,} 股，還有 {it['還沒賣']:,} 股（{it['還沒賣'] // 1000} 張 {it['還沒賣'] % 1000} 股，約 {it['約金額']:,.0f} 元）沒賣掉。{it['說明']}。")
        if it["下一日掛單價"] is not None:
            L.append(f"      參考：以 {it['最後掛單日']} 官方收盤 {it['參考收盤']:g} 算，下一個交易日跌停價 {it['跌停價']:g}，掛單價 {it['下一日掛單價']:g}（跌停價上一檔）。")
        else:
            L.append(f"      參考掛單價：本機讀不到 {it['最後掛單日']} 的官方收盤（沒給 --tsd 或日 K 還沒更新），請照下面的算法或直接看券商軟體。")
    if out["sells"]:
        L += ["    隔天掛單價怎麼算（和下單表同一個算法）：",
              "      1. 參考價＝前一個交易日的收盤價（不是訊號日收盤了）。",
              "      2. 跌停價＝參考價 × 0.9，往上取到跳動單位（個股：未滿 10 元 0.01、10～50 元 0.05、50～100 元 0.1、100～500 元 0.5、500～1000 元 1、1000 元以上 5；0050 這類 ETF：未滿 50 元 0.01、50 元以上 0.05）。",
              "      3. 掛單價＝跌停價再加一個跳動單位（跌停價上一檔），限價、ROD。最簡單：看券商軟體顯示的當日跌停價，往上加一檔。",
              "      4. 整張 08:30～08:59 送整股單；零頭 09:00 起送盤中零股單，同一個價。沒成交 → 刪單，再下一個交易日照同樣算法重掛；處置股→等到 09:05（公告有寫撮合時間的，以公告為準）再判斷。只剩零股沒賣掉：看整張市場開盤沒有跌停，就送零股賣單。",
              "      5. 每天掛的都要記一列到 fill_log.csv（沒成交填 0）。那天若剛好除權息，跌停價以券商軟體為準。"]
    L.append(f"  乙、該買沒買到：{len(out['buys'])} 檔" + ("　← 不追、不遞補、不改買別檔或 0050；錢留在現金，下個月的下單表會把它算進總資產重新分配" if out["buys"] else ""))
    for it in out["buys"]:
        L.append(f"    {it['代號']} {it['名稱']}：應買 {it['應買']:,} 股、已買 {it['已買']:,} 股，{it['沒買到']:,} 股沒買到（約 {it['約金額']:,.0f} 元留在現金）。{it['說明']}。")
    if out["buys"]:
        L.append(f"    合計約 {sum(it['約金額'] for it in out['buys']):,.0f} 元留在現金（以訊號日收盤估）。沒成交的買單記得當天刪掉，隔天不要再掛。")
    if out["sells"]:
        U = sum(it["約金額"] for it in out["sells"]); est = (J.get("合計") or {}).get("預估現金剩餘")
        L.append("  丙、賣單沒成交時，交割現金夠不夠（估算；買進在成交後第 2 個營業日上午扣款）")
        L.append(f"    沒賣掉的約 {U:,.0f} 元（以訊號日收盤估）這次收不到。" + (f"下單表原本預估換股後現金剩 {est:,.0f} 元 → 如果買單全部照表成交，大約剩 {est - U:,.0f} 元" + ("，會不夠。" if est - U < 0 else "，還夠。") if est is not None else ""))
        for d in sorted({it["最後掛單日"] for it in out["sells"]} | {exec_day}):
            x = daily.get(d)
            if not x: continue
            c = x["成交後現金"]; item = dict(日期=d, 買進應付=x["買進應付"], 賣出實收=x["賣出實收"], 成交後現金=c, 不足=max(-c, 0.0)); out["cash"].append(item)
            L.append(f"    照成交紀錄：{d} 買進應付 {x['買進應付']:,.0f} 元、賣出實收 {x['賣出實收']:,.0f} 元，當天成交前帳上現金 {x['成交前現金']:,.0f} 元 → 交割後現金 {c:,.0f} 元。"
                     + (f"【可能不足 {-c:,.0f} 元】當天盤中應已照下單表步驟賣 0050 補足；沒做到或仍不足的，請在交割日（{d} 之後第 2 個營業日）上午前把錢補進交割帳戶，並在 cash_events.csv 記一筆「入金」。" if c < -0.5 else "照紀錄夠付。"))
        L.append("    注意：隔天才賣掉的錢，交割也晚一天，趕不上前一天買進的扣款；所以不能指望隔天賣掉來付。帳上現金是照成交紀錄算的，請和銀行交割帳戶餘額核對。")
    if out["extra"]: L += ["  丁、其他請核對"] + ["    " + x for x in out["extra"]]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="產品擁有者實際帳戶：成交紀錄 → 帳戶狀態與成交價對開盤價的差（只讀寫檔案）")
    ap.add_argument("--state-dir", default=OWNER_DEFAULT, help="帳戶狀態資料夾")
    ap.add_argument("--fills", help="成交紀錄 csv（預設 <state-dir>/fill_log.csv）")
    ap.add_argument("--events", help="現金事件 csv（預設 <state-dir>/cash_events.csv，沒有就略過）")
    ap.add_argument("--init", help="起始狀態（預設 <state-dir>/account_init.json）")
    ap.add_argument("--plans-dir", help="owner_orders.py 輸出資料夾，用來取底倉股數（預設 <state-dir>/orders）")
    ap.add_argument("--out-dir", help="輸出資料夾（預設 <state-dir>）")
    ap.add_argument("--tsd", help="官方日 K 倉庫：補上／核對「當日整股開盤價」（選用；只讀本機、不連網）")
    ap.add_argument("--raw", default=RAW_DEFAULT, help="研究中心的官方日 K 封存倉庫（--tsd 本機沒有那一天時改讀這裡）")
    ap.add_argument("--base-shares", type=float, help="直接指定底倉股數（一般不用）")
    ap.add_argument("--dry-run", action="store_true", help="只印結果，不寫檔")
    ap.add_argument("--no-event-check", action="store_true", help="不做除權息／減資／分割提醒")
    ap.add_argument("--asof", help="除權息提醒的基準日 YYYY-MM-DD（預設今天）")
    ap.add_argument("--event-raw-root", help="除權息事件封存的資料夾（預設研究中心 raw/；一般不用改）")
    a = ap.parse_args(argv)
    sd = os.path.abspath(a.state_dir); out = os.path.abspath(a.out_dir or sd)
    fp = a.fills or os.path.join(sd, "fill_log.csv"); ep = a.events or os.path.join(sd, "cash_events.csv")
    ip = a.init or os.path.join(sd, "account_init.json"); pd_ = a.plans_dir or os.path.join(sd, "orders")
    if not os.path.exists(ip): raise SystemExit(f"找不到起始狀態 {ip}")
    if not os.path.exists(fp): raise SystemExit(f"找不到成交紀錄 {fp}（把 fill_log_template.csv 複製成 fill_log.csv 再填）")
    I = json.load(open(ip, encoding="utf-8")); init_cash = float(I["現金"])
    fills = read_fills(fp); events = read_events(ep)
    # 開盤價：補上／核對
    notes = []
    if a.tsd:
        cache = {}
        for f in fills:
            d = f["日期"]
            if d not in cache: cache[d] = official_opens([a.tsd, a.raw], d)
            if cache[d] is None: continue
            o = cache[d].get(f["代號"])
            if o is None:
                if f["成交股數"]: f["警告"].append("官方日 K 那天沒有這檔的開盤價（代號打錯、或當天沒有開盤成交？），開盤價沒有核對")
                continue
            if f["開盤"] is None: f["開盤"] = o; f["開盤來源"] = "官方日K"
            elif abs(f["開盤"] - o) > 1e-6: f["警告"].append(f"填的開盤價 {f['開盤']:g} 和官方日 K {o:g} 不同，改用官方日 K"); f["開盤"] = o; f["開盤來源"] = "官方日K"
        miss = sorted(d for d, v in cache.items() if v is None)
        if miss: notes.append(f"官方日 K 倉庫讀不到 {'、'.join(miss)} 的日 K（還沒更新？），那幾天的開盤價沒有核對")
    for f in fills:
        f.setdefault("開盤來源", "手填" if f["開盤"] is not None else "")
        f["差%"] = f["不利差%"] = None
        if f["成交股數"] and f["開盤"]:
            f["差%"] = (f["成交均價"] / f["開盤"] - 1) * 100
            if abs(f["差%"]) > MAX_DIFF: f["警告"].append(f"成交均價和開盤價差 {f['差%']:+.1f}%，超過漲跌幅，一定有欄位填錯；這一筆不列入統計（記帳照成交均價）")
            else: f["不利差%"] = f["差%"] if f["買賣"] == "買" else -f["差%"]
        elif f["成交股數"]: f["警告"].append("沒有當日整股開盤價，這一筆不列入統計")
    ccache = {}
    def closes(d):                                            # 官方收盤（只讀本機）：給「隔天再掛」的參考掛單價用
        if not a.tsd: return None
        if d not in ccache: ccache[d] = official_opens([a.tsd, a.raw], d, "close")
        return ccache[d]
    pd_abs = os.path.abspath(pd_)
    try:
        cash, pos, realized, low, daily = replay(init_cash, fills, events)
    except SystemExit as e:
        if "現金變成負的" in str(e):                           # 最需要提醒的情況：賣單沒成交、買單成交 → 先把提醒印出來再停（照舊不寫檔）
            try:
                _, pos2, _, _, daily2 = replay(init_cash, fills, events, strict=False)
                print("\n".join(["【現金不足，先看這份沒成交提醒】"] + unfilled(pd_abs, fills, pos2, daily2, closes)["lines"]) + "\n")
            except SystemExit: pass
        raise
    UF = unfilled(pd_abs, fills, pos, daily, closes)
    last_day = max([f["日期"] for f in fills if f["成交股數"]] + [e["日期"] for e in events], default=None)
    n50 = pos.get(E50, [0, 0.0])[0]
    base, base_src = pick_base(pd_, max([f["日期"] for f in fills if f["成交股數"]], default=None), n50, a.base_shares, I.get("底倉股數"))
    stats = slip_stats(fills)
    done = [f for f in fills if f["成交股數"]]; none = [f for f in fills if not f["成交股數"]]
    fee = sum(f["手續費"] for f in done); tax = sum(f["交易稅"] for f in done); turn = sum(f["成交金額"] for f in done)
    cost_total = sum(p[1] for p in pos.values())
    # 報告
    L = ["產品擁有者實際帳戶：成交紀錄彙整（owner_fills.py）", "=" * 80,
         f"起始現金 {init_cash:,.0f} 元；成交紀錄 {len(fills)} 列（有成交 {len(done)}、沒成交 {len(none)}）；現金事件 {len(events)} 筆；最後一筆日期 {last_day or '—'}", "",
         "一、帳戶現況",
         f"  現金 {cash:,.0f} 元（期間最低 {low[0]:,.0f} 元" + (f"，在 {low[1]}" if low[1] else "") + "）；持股成本合計 {:,.0f} 元；已實現損益 {:,.0f} 元".format(cost_total, realized),
         f"  底倉股數：{'（空白）' if base is None else format(base, ',.0f')}　← {base_src}",
         "  代號    股數        總成本     平均成本"]
    for c, (n, co) in sorted(pos.items(), key=lambda kv: (kv[0] == E50, kv[0])):
        L.append(f"  {c:<6}{n:>8,}{co:>14,.0f}{co / n:>12.2f}")
    if not pos: L.append("  （沒有持股）")
    L += ["", "二、成交價相對當日整股開盤價（不利差%：正的＝比開盤價吃虧；回測假設每邊 0.3%＋半檔）",
          "  類別  買賣    筆數      成交金額   平均不利差%  金額加權不利差%   最大%    最小%   多付或少收（元）"]
    for s in stats:
        if not s["筆數"]: L.append(f"  {s['類別']}  {s['買賣']:<4}{0:>6}   （沒有資料）"); continue
        L.append(f"  {s['類別']}  {s['買賣']:<4}{s['筆數']:>6}{s['成交金額']:>14,.0f}{s['平均不利差']:>12.3f}{s['金額加權不利差']:>16.3f}{s['最大不利差']:>9.3f}{s['最小不利差']:>9.3f}{s['多付或少收的錢']:>14,.0f}")
    z = next((s for s in stats if s["類別"] == "零股" and s["買賣"] == "買＋賣" and s["筆數"]), None)
    w = next((s for s in stats if s["類別"] == "整股" and s["買賣"] == "買＋賣" and s["筆數"]), None)
    if z: L.append(f"  → 零股金額加權不利差 {z['金額加權不利差']:.3f}%（回測假設 {SLIP_ASSUMED}%＋半檔；{'高於' if z['金額加權不利差'] > SLIP_ASSUMED else '不高於'}假設）。筆數少時只當參考，要累積幾個月再下結論。")
    if w: L.append(f"  → 整股金額加權不利差 {w['金額加權不利差']:.3f}%（開盤集合競價成交應該接近 0；不是 0 請核對開盤價有沒有填錯）。")
    L += ["", f"三、費用：手續費 {fee:,.0f} 元、交易稅 {tax:,.0f} 元，合計占成交金額 {((fee + tax) / turn * 100) if turn else 0:.3f}%（成交金額 {turn:,.0f} 元）", ""]
    if none:
        L.append("四、沒成交的委託（買不到的不追、錢留在現金；賣不掉的隔天開盤再掛）")
        L += [f"  {f['日期']} {f['買賣']} {f['代號']} {f['類別']} 委託價 {f['委託價'] if f['委託價'] is not None else '—'}　{f['備註']}" for f in none] + [""]
    L += ["五、對照下單表的沒成交提醒（只提醒；程式不會自動重掛或改帳）"] + UF["lines"] + [""]
    ev_txt = None
    if not a.no_event_check:
        L.append("六、除權息／減資／分割提醒（只提醒；要記帳請人工填 cash_events.csv 後重跑）")
        try:
            sp = importlib.util.spec_from_file_location("owner_events", os.path.join(HERE, "owner_events.py")); OE = importlib.util.module_from_spec(sp); sp.loader.exec_module(OE)
            ER = OE.check(fills, events, chk_date(a.asof, "--asof") if a.asof else None, a.tsd, a.event_raw_root or OE.RAW_ROOT_DEFAULT)
            L += ["  " + x for x in OE.render(ER, title=False)]; ev_txt = "\n".join(OE.render(ER)) + "\n"
        except Exception as e:
            L += [f"  這次沒有跑成功（{type(e).__name__}: {e}）；帳戶計算不受影響，請找工程看。", ""]
    ws = [f"第 {f['row']} 列（{f['日期']} {f['買賣']} {f['代號']} {f['類別']}）：{x}" for f in fills for x in f["警告"]] + notes
    if ws: L += ["注意"] + ["  " + x for x in ws] + [""]
    rep = "\n".join(L) + "\n"
    print(rep)
    if a.dry_run: print("（--dry-run：沒有寫檔）"); return 0
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "holdings.csv"), "w", encoding="utf-8", newline="") as fh:
        wr = csv.writer(fh); wr.writerow(["代號", "股數", "總成本", "平均成本"])
        for c, (n, co) in pos.items(): wr.writerow([c, n, round(co, 2), round(co / n, 4)])
    A = {"說明": "產品擁有者實際帳戶狀態；由 owner_fills.py 從起始狀態＋全部成交紀錄重算產生，不要手改（要改請改成交紀錄或 cash_events.csv 後重跑）。只記代號、股數、價格、日期、現金。",
         "截至": last_day or I.get("截至"), "現金": round(cash, 2), "底倉股數": None if base is None else round(base, 4), "底倉股數來源": base_src,
         "起始現金": init_cash, "已實現損益": round(realized, 2), "持股成本合計": round(cost_total, 2), "成交紀錄列數": len(fills), "現金事件筆數": len(events)}
    json.dump(A, open(os.path.join(out, "account.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(os.path.join(out, "fill_stats.csv"), "w", encoding="utf-8-sig", newline="") as fh:
        wr = csv.writer(fh); wr.writerow(["日期", "代號", "買賣", "整股或零股", "委託價", "成交股數", "成交均價", "成交金額", "手續費", "交易稅", "當日整股開盤價", "開盤價來源", "差%", "不利差%", "已實現損益", "備註", "警告"])
        r4 = lambda x: "" if x is None else round(x, 4)
        for f in fills:
            wr.writerow([f["日期"], f["代號"], f["買賣"], f["類別"], r4(f["委託價"]), f["成交股數"], r4(f["成交均價"]), round(f.get("成交金額", 0.0), 2), f["手續費"], f["交易稅"], r4(f["開盤"]), f["開盤來源"],
                         r4(f["差%"]), r4(f["不利差%"]), "" if f.get("已實現損益") is None else round(f["已實現損益"], 2), f["備註"], "；".join(f["警告"])])
    open(os.path.join(out, "fill_report.txt"), "w", encoding="utf-8").write(rep)
    if ev_txt is not None: open(os.path.join(out, "event_reminders.txt"), "w", encoding="utf-8").write(ev_txt)
    print(f"已寫：{out}/holdings.csv、account.json、fill_stats.csv、fill_report.txt" + ("、event_reminders.txt" if ev_txt is not None else "") + "（cash_events.csv 沒有動）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
