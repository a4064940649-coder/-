#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# disposal_alert.py 的單元測試（全部用合成資料，不讀正式資料、不連網）。
#   python3 -I -B xq_scripts/site/test_disposal_alert.py
import contextlib, csv, gzip, importlib.util, io, json, os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sp = importlib.util.spec_from_file_location("disposal_alert", os.path.join(HERE, "disposal_alert.py"))
DA = importlib.util.module_from_spec(sp); sp.loader.exec_module(DA)

# 合成日曆：2030-03-04（一）起；2030-03-08（五）休市
HOL = ["2030-03-08"]
HIST = [  # date,code,flag,start,end
    ("2030-03-01", "1111", "處置", "2030-03-04", "2030-03-11"),   # 執行日 03-11 是最後一天
    ("2030-03-01", "2222", "處置", "2030-03-04", "2030-03-07"),   # 執行日前結束
    ("2030-03-06", "3333", "處置", "2030-03-11", "2030-03-18"),   # 執行日當天開始
    ("2030-03-01", "4444", "處置", "2030-03-04", "2030-03-08"),   # 重疊兩筆 → 聯集
    ("2030-03-05", "4444", "處置", "2030-03-06", "2030-03-13"),
    ("2030-03-01", "6666", "處置", "2030-03-04", "2030-03-12"),   # 持股、會賣出
    ("2030-03-05", "5555", "注意", "", ""),
    ("2030-03-06", "5555", "注意", "", ""),
    ("2030-03-06", "1111", "注意", "", ""),
]
SNAP = [("1111", "處置"), ("7777", "處置"), ("5555", "注意")]       # 7777：快照有、歷史檔沒有起訖
MEAS = [("1111", "2030-03-04", "2030-03-11", "第二次處置，約每二十分鐘撮合一次，收足全部款券"),
        ("3333", "2030-03-11", "2030-03-18", "第一次處置"),
        ("6666", "2030-03-04", "2030-03-12", "收足五成款券")]
NAMES = [("1111", "甲", "TWSE"), ("2222", "乙", "TWSE"), ("3333", "丙", "TPEX"), ("4444", "丁", "TWSE"),
         ("5555", "戊", "TWSE"), ("6666", "己", "TWSE"), ("7777", "庚", "TPEX"), ("8888", "辛", "TWSE")]


def wcsv(p, head, rows, gz=False):
    s = io.StringIO(); w = csv.writer(s, lineterminator="\n"); w.writerow(head); w.writerows(rows)
    b = s.getvalue().encode("utf-8")
    with open(p, "wb") as fh: fh.write(gzip.compress(b) if gz else b)


class Base(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory(); T = self.td.name
        self.scr = os.path.join(T, "data"); os.makedirs(os.path.join(self.scr, "extras"))
        self.write_data(HIST, "2030-03-08")
        self.meas = os.path.join(T, "meas.csv"); wcsv(self.meas, ["code", "start", "end", "measure"], MEAS)
        self.orders = os.path.join(T, "orders.csv")
        wcsv(self.orders, ["版本", "順序", "方向", "代號", "名稱", "股數"],
             [("策略帳戶", 1, "賣", "6666", "己", 100), ("策略帳戶", 2, "賣", "8888", "辛", 100), ("策略帳戶", 3, "買", "1111", "甲", 1000),
              ("策略帳戶", 4, "買", "2222", "乙", 1000), ("策略帳戶", 5, "買", "3333", "丙", 1000), ("策略帳戶", 6, "買", "4444", "丁", 1000),
              ("策略帳戶", 7, "買", "7777", "庚", 1000), ("策略帳戶", 8, "買", "5555", "戊", 1000)])
        self.hold = os.path.join(T, "hold.csv"); wcsv(self.hold, ["代號", "股數"], [("6666", 100), ("8888", 100), ("9999", 50)])
        self.out = os.path.join(T, "out.json")

    def write_data(self, hist, upd):
        e = os.path.join(self.scr, "extras")
        wcsv(os.path.join(e, "warnings_hist.csv.gz"), ["date", "code", "flag", "start", "end"], hist, gz=True)
        wcsv(os.path.join(e, "warnings.csv"), ["code", "flag"], SNAP)
        with open(os.path.join(e, "updated.json"), "w") as fh: json.dump({"date": upd}, fh)
        with open(os.path.join(e, "tw_holidays.json"), "w") as fh: json.dump({"years": {"2030": HOL}}, fh)
        wcsv(os.path.join(self.scr, "stock_list.csv"), ["code", "name", "market", "industry"], [n + ("x",) for n in NAMES])

    def tearDown(self): self.td.cleanup()

    def run_tool(self, lists, exec_date="2030-03-11", hold=True, meas=True):
        args = ["--exec-date", exec_date, "--screener", self.scr, "--json-out", self.out, "--now", "T", "--measures", self.meas if meas else ""]
        for l in lists: args += ["--list", l]
        if hold: args += ["--holdings", self.hold]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf): res = DA.run(args)
        return res, buf.getvalue()


class TestJudge(Base):
    def test_in_disposal_edges(self):
        res, _ = self.run_tool([self.orders]); R = {r["code"]: r for r in res["rows"]}
        self.assertTrue(R["1111"]["in_disposal"]); self.assertEqual((R["1111"]["start"], R["1111"]["end"]), ("2030-03-04", "2030-03-11"))
        self.assertIn("最後一天", "；".join(R["1111"]["notes"]))
        self.assertFalse(R["2222"]["in_disposal"]); self.assertEqual(R["2222"]["status"], "未見處置")
        self.assertTrue(R["3333"]["in_disposal"]); self.assertEqual(R["3333"]["start"], "2030-03-11")
        self.assertTrue(R["4444"]["in_disposal"]); self.assertEqual((R["4444"]["start"], R["4444"]["end"]), ("2030-03-04", "2030-03-13"))
        self.assertIn("重疊", "；".join(R["4444"]["notes"]))
        self.assertEqual(R["1111"]["market"], "TWSE"); self.assertEqual(R["3333"]["market"], "TPEX")

    def test_measure_text(self):
        res, _ = self.run_tool([self.orders]); R = {r["code"]: r for r in res["rows"]}
        self.assertIn("20 分鐘", R["1111"]["match_interval"]); self.assertTrue(R["1111"]["prepay"].startswith("需要"))
        self.assertEqual(R["3333"]["match_interval"], "需查證"); self.assertEqual(R["3333"]["prepay"], "需查證")   # 文字沒寫
        self.assertEqual(R["4444"]["match_interval"], "需查證"); self.assertEqual(R["4444"]["prepay"], "需查證")   # 沒有文字
        res2, _ = self.run_tool([self.orders], meas=False); R2 = {r["code"]: r for r in res2["rows"]}
        self.assertEqual(R2["1111"]["prepay"], "需查證")

    def test_parse_measure(self):
        self.assertEqual(DA.parse_measure(None), ("需查證", "需查證"))
        g, p = DA.parse_measure("每5分鐘撮合一次，預收款券"); self.assertIn("5 分鐘", g); self.assertTrue(p.startswith("需要"))
        g, p = DA.parse_measure("收足五成款券"); self.assertEqual(g, "需查證"); self.assertTrue(p.startswith("需要"))
        self.assertEqual(DA.parse_measure("人工管制撮合"), ("需查證", "需查證"))

    def test_snapshot_only(self):
        res, out = self.run_tool([self.orders]); R = {r["code"]: r for r in res["rows"]}
        self.assertFalse(R["7777"]["in_disposal"]); self.assertTrue(R["7777"]["status"].startswith("快照"))
        self.assertEqual(R["7777"]["prepay"], "需查證"); self.assertIn("7777", res["summary"]["check_codes"])
        self.assertFalse(R["1111"]["status"].startswith("快照"))                       # 有起訖日的不算快照
        self.assertIn("可能（需查證）", out)

    def test_attention_note(self):
        res, _ = self.run_tool([self.orders]); R = {r["code"]: r for r in res["rows"]}
        self.assertIn("注意股 2 次", "；".join(R["5555"]["notes"])); self.assertFalse(R["5555"]["in_disposal"])


class TestCoverage(Base):
    def test_gap(self):
        res, out = self.run_tool([self.orders])                                       # 歷史最後 03-06；03-08 休市；需要到 03-07
        c = res["meta"]["coverage"]
        self.assertEqual(c["hist_last_announce"], "2030-03-06"); self.assertEqual(c["needed_through"], "2030-03-07")
        self.assertEqual(c["gap_trading_days"], ["2030-03-07"]); self.assertFalse(c["complete"]); self.assertIn("還沒涵蓋", out)

    def test_complete(self):
        self.write_data(HIST + [("2030-03-07", "5555", "注意", "", "")], "2030-03-07")
        res, out = self.run_tool([self.orders]); c = res["meta"]["coverage"]
        self.assertTrue(c["complete"]); self.assertEqual(c["gap_trading_days"], []); self.assertTrue(res["summary"]["data_complete"])

    def test_calendar(self):
        cal = DA.Cal(HOL); d = DA.D
        self.assertEqual(cal.prev(d("2030-03-11")), d("2030-03-07"))               # 跳過週末與 03-08 休市
        self.assertEqual([x.isoformat() for x in cal.between(d("2030-03-05"), d("2030-03-11"))], ["2030-03-06", "2030-03-07", "2030-03-11"])


class TestHoldings(Base):
    def test_sold_from_orders(self):
        res, out = self.run_tool([self.orders]); S = {r["code"]: r for r in res["sold_holdings"]}
        self.assertEqual(set(S), {"6666", "8888"})                                    # 9999 名單沒標賣 → 不算
        self.assertTrue(S["6666"]["in_disposal"]); self.assertTrue(S["6666"]["prepay"].startswith("需要"))
        self.assertFalse(S["8888"]["in_disposal"]); self.assertEqual(res["summary"]["sold_in_disposal_codes"], ["6666"])
        self.assertIn("二、目前持股中會被賣出", out); self.assertIn("| 6666 |", out)

    def test_sold_from_plain_list(self):
        p = os.path.join(self.td.name, "plain.csv"); wcsv(p, ["code"], [("1111",), ("8888",)])
        res, _ = self.run_tool([p]); S = {r["code"]: r for r in res["sold_holdings"]}
        self.assertEqual(set(S), {"6666", "9999"}); self.assertIn("推定", S["6666"]["how"])
        self.assertEqual({r["side"] for r in res["rows"]}, {"名單"})

    def test_preview_json(self):
        p = os.path.join(self.td.name, "preview.json")
        with open(p, "w") as fh: json.dump({"rows": [{"動作": "試算賣出", "代號": "6666", "名稱": "己"}, {"動作": "試算續抱", "代號": "8888"},
                            {"動作": "試算買進", "代號": "3333"}, {"動作": "0050", "代號": "0050", "原因": "賣 0050 100 股補買股的錢"}]},
                  fh, ensure_ascii=False)
        res, _ = self.run_tool([p]); R = {r["code"]: r for r in res["rows"]}
        self.assertEqual((R["6666"]["side"], R["8888"]["side"], R["3333"]["side"], R["0050"]["side"]), ("賣", "續抱", "買", "賣"))
        self.assertEqual([r["code"] for r in res["sold_holdings"]], ["6666"])

    def test_json_written(self):
        res, _ = self.run_tool([self.orders])
        with open(self.out, encoding="utf-8") as fh: J = json.load(fh)
        self.assertEqual(J["summary"], res["summary"]); self.assertEqual(J["meta"]["exec_date"], "2030-03-11")
        self.assertEqual(J["summary"]["in_disposal_codes"], ["6666", "1111", "3333", "4444"]); self.assertEqual(len(J["rows"]), 8)
        self.assertTrue(all(len(v) == 64 for v in J["meta"]["sources_sha256"].values()))


if __name__ == "__main__":
    unittest.main(verbosity=1)
