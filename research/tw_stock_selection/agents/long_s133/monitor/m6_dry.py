#!/usr/bin/env python3
"""MON-29 m6：乾跑輸出（scratchpad/long_s133/dry）是否含任何真實報酬：與正式 results.json 逐項比較。只讀。"""
import json, gzip
import numpy as np, pandas as pd
D = json.load(open('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s133/dry/results.json'))
F = json.load(open('/home/user/-/research/tw_stock_selection/agents/long_s133/results.json'))
print('dry flag', D['dry'], 'code sha in dry', D['code_sha256'])
print('bench 0050 VA CAGR dry/real', D['bench_0050']['W']['VA']['CAGR'], F['bench_0050']['W']['VA']['CAGR'])
same = 0; tot = 0
for c in F['paths']:
    for k in F['paths'][c]:
        for p in F['paths'][c][k]:
            tot += 1; same += abs(D['paths'][c][k][p]['final'] - F['paths'][c][k][p]['final']) < 1e-6
print('paths final equal dry vs real:', same, '/', tot)
# 交易代號：假引擎交易是從真實名單抽的（名單真實，損益亂數）
print('dry concentration rerank|DSNET|0.5 top5', D['concentration_main']['rerank|DSNET|0.5']['top5'])
print('real concentration rerank|DSNET|0.5 top5', F['concentration_main']['rerank|DSNET|0.5']['top5'])
print('dry desc excl|FH|-0.5', D['desc']['excl|FH|FH<=-0.5']); print('real desc', F['desc']['excl|FH|FH<=-0.5'])
print('dry A0', D['acceptance']['A0'])
nm = pd.read_csv('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s133/dry/nav_main.csv.gz', index_col=0)
nr = pd.read_csv('/home/user/-/research/tw_stock_selection/agents/long_s133/nav_main.csv.gz', index_col=0)
print('dry nav_main cols', len(nm.columns), ' any column equal to real (to cent):', [c for c in nm.columns if c in nr.columns and np.allclose(nm[c].values, nr[c].values, atol=0.006)])
