"""Join trace-based reuse (reuse_analysis.py CSV) with measured warm/flushed
kernel times (l2flush TSVs), per kernel name.

Launches are matched by (name, k-th occurrence). Prints, per kernel name:
footprint, available/reused bytes at the chosen capacity, reused fraction,
and the measured slowdown s = (flushed - warm) / warm (medians over runs).

usage: python3 -I reuse_vs_hw.py reuse.csv warm1.tsv[,..] flushed1.tsv[,..] [C_MB]
"""
import csv
import statistics
import sys
from collections import defaultdict

sys.path.insert(0, __file__.rsplit('/', 1)[0])
from compare import load_runs  # noqa: E402


def main(reuse_csv, warm, flushed, cap):
    rows = list(csv.DictReader(open(reuse_csv)))
    akey = next(k for k in rows[0] if k.startswith('avail_') and float(k[6:-4]) == cap)
    rkey = akey.replace('avail_', 'reused_')
    occ = defaultdict(int)
    per_launch = {}
    for r in rows:
        name = r['name'].strip('"')
        per_launch[(name, occ[name])] = (int(r['footprint_B']), int(r[akey]), int(r[rkey]))
        occ[name] += 1

    w, c = load_runs(warm), load_runs(flushed)
    agg = defaultdict(lambda: [0, 0, 0, 0.0, 0.0, 0])
    for key, (fp, av, ru) in per_launch.items():
        if key not in w or key not in c:
            continue
        a = agg[key[0]]
        a[0] += fp; a[1] += av; a[2] += ru
        a[3] += w[key][0]; a[4] += c[key][0]; a[5] += 1
    print(f'capacity {cap} MB; launches matched: {sum(a[5] for a in agg.values())}'
          f' of {len(per_launch)} traced')
    print(f'{"count":>6} {"footprint MB":>12} {"avail MB":>9} {"reused MB":>9} '
          f'{"reused %":>8} {"warm ms":>8} {"s":>8}  kernel')
    for name, (fp, av, ru, tw, tc, n) in sorted(agg.items(), key=lambda kv: -kv[1][3]):
        print(f'{n:6d} {fp / 1e6:12.2f} {av / 1e6:9.2f} {ru / 1e6:9.2f} '
              f'{100 * ru / fp if fp else 0:7.1f}% {tw / 1e6:8.3f} {(tc - tw) / tw:+8.1%}  '
              f'{name[:70]}')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3],
         float(sys.argv[4]) if len(sys.argv) > 4 else 2.0)
