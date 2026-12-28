#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""1/7 演練「沒交表的畫面」：在暫存資料夾用假帳戶、假名單、假紀錄，跑正式的 make_monthly.py 與 make_guide.py，再做成可以直接打開看的網頁。
只讀公開的 xq_scripts/site/data 的 status、preview、trades、actions、monthly 複本與 index.html；不讀 state/owner、不讀正式的 guide.json 與 guide_orders.json；不寫正式紀錄與網站資料；不連網。
用法（研究中心根目錄）：python3 -I -B agents/trading/2027-01/drill_nolist/make_nolist_screens.py <暫存資料夾，必須不存在>
產生：<暫存>/<情形>/screen.html（只顯示「每個月換什麼股票」與「換股操作指南」兩區；配色是替代的，排版用正式的 index.html）
結束碼：0 全部不列任何單；1 有一種沒過或用法不對。畫面擠不擠、看不看得懂要由人看。"""
import copy, csv, json, subprocess, sys
from pathlib import Path

R = Path(__file__).resolve().parents[4]; S = R.parents[1] / "xq_scripts/site"; CAL = R / "agents/c4b/calendar/trading_days_2027_v20261226.txt"
COLS = ["月份", "原定出名單日", "記錄時間", "名單狀態", "有分數公司數", "下單表交出", "原因", "名單檔雜湊", "記錄人"]
DEC = dict(本月訊號日="2026-12-11", 本月執行日="2026-12-14", 下次訊號日="2027-01-12", 下次執行日="2027-01-13")
JAN = dict(本月訊號日="2027-01-12", 本月執行日="2027-01-13", 下次訊號日="2027-02-12", 下次執行日="2027-02-15")
ok12 = ("2026-12", "2026-12-11", "有訊號", "是", "")
# 情形：（網站日期狀態, 今天, 紀錄, 下單表檔在不在）
CASES = {
    "1a_核對不符_1月12日晚上": (JAN, "2027-01-12", [ok12, ("2027-01", "2027-01-12", "有訊號", "否", "獨立重算不符")], True),
    "1b_核對不符_1月13日早上": (JAN, "2027-01-13", [ok12, ("2027-01", "2027-01-12", "有訊號", "否", "獨立重算不符")], True),
    "2_忘了記_1月13日早上": (JAN, "2027-01-13", [ok12], True),
    "3_延後_1月13日早上": (DEC, "2027-01-13", [ok12, ("2027-01", "2027-01-12", "沒有名單檔", "延後", "")], False),
}
BAD = ("假賣", "假買", "X9901", "X9903", "77.7", "照下面的下單表", "名單已出", "今天開盤換股")
STUB = """<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>【演練】%s</title>
<style>:root{--font-anthropic-sans:system-ui,"Noto Sans CJK TC",sans-serif;--font-anthropic-serif:serif;--cds-gap-lg:20px;--cds-gap-md:12px;--cds-gap-sm:8px;--cds-gap-xs:4px;--cds-pad-lg:16px;--cds-radius:10px;
--cds-font-size-title:26px;--cds-font-size-heading:18px;--cds-font-size-body:15px;--cds-font-size-caption:12px;--cds-font-weight-medium:600;--color-fg-muted:#666;--color-panel:#fff;--color-border-line:#ddd}
body{margin:0;padding:12px;background:#f6f6f4;font-size:15px}.mx>*:not(#monthly):not(#guide){display:none!important}</style>
<p style="color:#b00;font-weight:600">【演練】假資料，不是真的。看完請回答：今天要不要下單？</p>
<script>const D=%s,Q=[],P=[];const none={status:'empty',data:null,meta:null};
const dash=new Proxy({data:(k)=>D[k]?{status:'ok',data:D[k].rows,meta:D[k].meta}:none,draw:(n,f)=>Q.push([n,f]),onData:(f)=>P.push(f)},{get:(o,k)=>k in o?o[k]:()=>none});window.dash=dash;const any=new Proxy(function(){},{get:(o,k)=>k===Symbol.toPrimitive?()=>'':any,apply:()=>any});window.d3=any;  // 圖表函式庫用空殼代替，兩區都沒有圖
</script>
%s
<script>P.forEach(f=>{try{f()}catch(e){}});const want=['monthly','mo-head','mo-last','guide','guide_orders','gd-head','gd-acct','gd-src'];
Q.forEach(([n,f])=>{if(want.includes(n))document.querySelectorAll('[data-draw="'+n+'"]').forEach(el=>{try{f(el)}catch(e){el.textContent='畫不出來：'+e.message}})});</script></html>"""


def main():
    if len(sys.argv) != 2: print(__doc__); return 1
    T = Path(sys.argv[1]).resolve()
    if T.exists(): print("停下：暫存資料夾要是不存在的"); return 1
    if (R.parents[1]) in [T, *T.parents]: print("停下：不可以寫在倉庫裡"); return 1
    base = {n: json.load(open(S / f"data/{n}.json", encoding="utf-8")) for n in ("status", "preview", "trades", "actions", "monthly")}
    rev = next((m["value"] for m in base["preview"]["meta"] if m["label"] == "營收月份"), None); page = (S / "index.html").read_text(encoding="utf-8"); bad = 0
    act = [("賣出", "X9903", "假賣"), ("買進", "X9901", "假買")]
    for name, (st, today, log, table) in CASES.items():
        d = T / name; (d / "o/orders").mkdir(parents=True); b = copy.deepcopy(base)
        b["status"]["rows"][0].update(st, 今天=today); b["trades"]["rows"] = [t for t in b["trades"]["rows"] if t["月份"] <= "2026-12"]
        if table: b["actions"]["rows"] = [{"動作": a, "代號": c, "名稱": n, "原因": ""} for a, c, n in act]
        for n, v in b.items(): json.dump(v, open(d / f"{n}.json", "w", encoding="utf-8"), ensure_ascii=False)
        json.dump({"現金": 100000, "截至": "2026-12-14"}, open(d / "o/account.json", "w", encoding="utf-8")); (d / "o/holdings.csv").write_text("代號,股數\nX9903,1000\n", encoding="utf-8")
        if table: json.dump({"訊號日": "2027-01-12", "預計執行日": "2027-01-13", "營收月份": rev, "演練": False, "下單表": [
            {"動作": a, "代號": c, "名稱": n, "股數": 1234, "整張數": 1, "零股數": 234, "掛單價": 77.7, "約金額": 95882, "備註": ""} for a, c, n in act]}, open(d / "o/orders/owner_orders_2027-01.json", "w", encoding="utf-8"), ensure_ascii=False)
        with open(d / "log.csv", "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh); w.writerow(COLS)
            for m, s, stt, dv, why in log: w.writerow([m, s, "演練", stt, "", dv, why, "", "演練"])
        rs = [subprocess.run([sys.executable, "-I", "-B", str(S / p), *a, f"--nolist={d}/log.csv"], capture_output=True, text=True)
              for p, a in (("make_monthly.py", [str(d), str(d / "o"), str(d / "full.json"), str(CAL)]), ("make_guide.py", [str(d), str(d / "o")]))]
        if any(r.returncode for r in rs): print(f"不過　{name}：程式沒跑完 " + " ".join(r.stderr[-200:] for r in rs)); bad += 1; continue
        out = {"monthly": json.load(open(d / "full.json", encoding="utf-8")), "guide": json.load(open(d / "guide.json", encoding="utf-8")), "guide_orders": json.load(open(d / "guide_orders.json", encoding="utf-8")), "status": b["status"]}
        text = json.dumps([out["monthly"], out["guide"], out["guide_orders"]], ensure_ascii=False); hit = [w for w in BAD if w in text]
        good = not out["guide_orders"]["rows"] and not hit; bad += not good
        (d / "screen.html").write_text(STUB % (name, json.dumps(out, ensure_ascii=False).replace("</", "<\\/"), page), encoding="utf-8")
        head = lambda k: next((m["value"] for m in out[k]["meta"] if m["label"] == "重點"), "")
        print(f"{'過　' if good else '不過'}{name}\n　　每月換股：{head('monthly')}\n　　換股指南：{head('guide')}" + (f"\n　　不該出現：{hit}" if hit else ""))
    print("全部不列單" if not bad else f"{bad} 種沒過"); return 1 if bad else 0


if __name__ == "__main__": sys.exit(main())
