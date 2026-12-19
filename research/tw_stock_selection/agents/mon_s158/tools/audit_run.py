import sys, os
opened = set()
def hook(ev, args):
    if ev == 'open' and args and isinstance(args[0], (str, bytes, os.PathLike)):
        p = os.fsdecode(args[0]); opened.add(os.path.abspath(p))
    elif ev in ('os.listdir', 'os.scandir') and args:
        opened.add('DIR:' + os.path.abspath(os.fsdecode(args[0] or '.')))
    elif ev == 'subprocess.Popen':
        opened.add('POPEN:' + repr(args[:2]))
    elif ev == 'socket.connect':
        opened.add('SOCKET:' + repr(args[1:]))
sys.addaudithook(hook)
out = sys.argv[1]
sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/s158_monitor')
import s158_monitor as M
rc = M.main(sys.argv[2:])
import resource
with open(out, 'w') as f:
    for p in sorted(opened):
        f.write(p + '\n')
print('RC', rc, 'peakMB', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)
