"""執行子程序並回報結束碼、耗時與子程序峰值記憶體（MON 複核用）。用法：python3 -I -B rss.py <指令> [參數…]"""
import sys, subprocess, resource, time
t0 = time.time()
rc = subprocess.call(sys.argv[1:])
mb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024
print(f'[rss] rc={rc} elapsed={time.time() - t0:.1f}s peak_rss={mb:.0f}MB', file=sys.stderr)
sys.exit(rc)
