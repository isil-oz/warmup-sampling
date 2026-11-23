"""One row per traced workload: reused share of the summed per-launch footprint
at each L2 capacity, next to the measured warm-vs-flushed slowdown.

usage: python3 -I summarize_reuse.py graph:binary [graph:binary ...]
Reads results/reuse/<graph>_<binary>.csv and results/gardenia/<graph>/<binary>/.
"""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from compare import load_runs  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))


def main(workloads):
    head = None
    for w in workloads:
        g, b = w.split(':')
        path = os.path.join(ROOT, 'results/reuse', f'{g}_{b}.csv')
        if not os.path.exists(path):
            print(f'| {g} | {b} | (no reuse CSV) |')
            continue
        rows = list(csv.DictReader(open(path)))
        caps = [k[7:-4] for k in rows[0] if k.startswith('reused_')]
        if head is None:
            head = caps
            print('| Graph | Variant | Launches | Summed footprint (MB) | ' +
                  ' | '.join(f'Reused @{float(c):g} MB' for c in caps) +
                  ' | Measured slowdown (2 MB L2) |')
            print('|' + '---|' * (5 + len(caps)))
        fp = sum(int(r['footprint_B']) for r in rows)
        reused = [sum(int(r[f'reused_{c}MB_B']) for r in rows) for c in caps]
        H = os.path.join(ROOT, 'results/gardenia', g, b)
        wm = load_runs(','.join(f'{H}/off{i}.tsv' for i in (1, 2, 3)))
        cm = load_runs(','.join(f'{H}/on{i}.tsv' for i in (1, 2, 3)))
        keys = wm.keys() & cm.keys()
        tw = sum(wm[k][0] for k in keys)
        tc = sum(cm[k][0] for k in keys)
        print(f'| {g} | {b} | {len(rows)} | {fp / 1e6:.1f} | ' +
              ' | '.join(f'{100 * r / fp:.0f}%' if fp else '-' for r in reused) +
              f' | {(tc - tw) / tw:+.1%} |')


if __name__ == '__main__':
    main(sys.argv[1:])
