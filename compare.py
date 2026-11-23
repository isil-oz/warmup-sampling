"""Compare a warm run (L2FLUSH_MODE=off) with a flushed run (L2FLUSH_MODE=on).

Launches are matched by (kernel name, k-th occurrence in launch order), since
correlation IDs differ between the runs. Reports per-kernel cold-start
sensitivity s = (cold - warm) / warm and the workload score
sum_i w_i * s_i = (total_cold - total_warm) / total_warm.

usage: python3 -I compare.py warm1.tsv[,warm2.tsv,...] flushed1.tsv[,...] [top_n]
Several runs per mode (comma-separated) are combined by the per-launch median.

With several runs per mode it also tests whether the effect is established,
from each run's total kernel time (over the launches common to all runs):
complete separation of the two sets, and an exact two-sided Mann-Whitney
p-value. The median score alone is not enough: kernels with large run-to-run
variance can produce a large median difference by chance.
"""
import csv
import itertools
import statistics
import sys
from collections import defaultdict


def load(path):
    rows = []
    with open(path) as f:
        lines = [l for l in f if not l.startswith('#')]
    for r in csv.DictReader(lines, delimiter='\t'):
        rows.append((int(r['corr_id']), r['name'], int(r['end_ns']) - int(r['start_ns']),
                     r['stream'], r['graph_id']))
    rows.sort()
    seen = defaultdict(int)
    out = {}
    for corr, name, dur, stream, graph in rows:
        out[(name, seen[name])] = (dur, stream, graph)
        seen[name] += 1
    return out


def load_runs(paths):
    """Median duration per launch over several runs; keeps launches present in all runs."""
    runs = [load(p) for p in paths.split(',')]
    keys = set.intersection(*(set(r) for r in runs))
    if any(len(r) != len(keys) for r in runs):
        print(f'WARNING: runs in {paths} differ in launch sets; using {len(keys)} common launches')
    return {k: (statistics.median(r[k][0] for r in runs),) + runs[0][k][1:] for k in keys}


def run_totals(paths, keys):
    """Total kernel time (ns) of each run, over the given launches."""
    return [sum(r[k][0] for k in keys) for r in (load(p) for p in paths.split(','))]


def mann_whitney_exact(a, b):
    """Exact two-sided Mann-Whitney U p-value (no ties assumed; fine for <= ~12 per side)."""
    n, m = len(a), len(b)
    pooled = sorted(a + b)
    rank = {v: i + 1 for i, v in enumerate(pooled)}
    u_obs = sum(rank[v] for v in a) - n * (n + 1) / 2
    centre = n * m / 2
    extreme = total = 0
    for combo in itertools.combinations(range(1, n + m + 1), n):
        u = sum(combo) - n * (n + 1) / 2
        total += 1
        if abs(u - centre) >= abs(u_obs - centre) - 1e-9:
            extreme += 1
    return extreme / total


def significance(warm_paths, cold_paths, keys):
    w = run_totals(warm_paths, keys)
    c = run_totals(cold_paths, keys)
    if len(w) < 2 or len(c) < 2:
        return None
    if min(c) > max(w):
        verdict = 'SLOWER when flushed (all flushed runs > all warm runs)'
    elif max(c) < min(w):
        verdict = 'FASTER when flushed (all flushed runs < all warm runs)'
    else:
        verdict = 'NOT ESTABLISHED (warm and flushed run totals overlap)'
    return w, c, mann_whitney_exact(c, w), verdict


def main():
    warm, cold = load_runs(sys.argv[1]), load_runs(sys.argv[2])
    top = int(sys.argv[3]) if len(sys.argv) > 3 else 15
    keys = warm.keys() & cold.keys()
    if len(keys) != len(warm) or len(keys) != len(cold):
        print(f'WARNING: launch sets differ (warm {len(warm)}, flushed {len(cold)}, '
              f'matched {len(keys)}); only matched launches are compared')
    streams = {v[1] for v in warm.values()}
    if len(streams) > 1:
        print(f'WARNING: {len(streams)} streams used; concurrent kernels may refill L2 '
              'after a flush')
    if any(v[2] != '0' for v in warm.values()):
        print('WARNING: graph kernels present; they were not flushed')

    per = defaultdict(lambda: [0, 0, 0])   # name -> [warm_ns, cold_ns, count]
    for name, k in keys:
        per[name][0] += warm[(name, k)][0]
        per[name][1] += cold[(name, k)][0]
        per[name][2] += 1
    tw = sum(v[0] for v in per.values())
    tc = sum(v[1] for v in per.values())
    print(f'launches compared: {len(keys)}  kernels: {len(per)}')
    print(f'total warm {tw / 1e6:.3f} ms  total flushed {tc / 1e6:.3f} ms  '
          f'workload score sum(w*s) = {(tc - tw) / tw:+.2%}')
    sig = significance(sys.argv[1], sys.argv[2], keys)
    if sig:
        w, c, p, verdict = sig
        fmt = lambda xs: ' '.join(f'{x / 1e6:.3f}' for x in sorted(xs))
        print(f'per-run totals (ms): warm [{fmt(w)}]  flushed [{fmt(c)}]')
        print(f'effect: {verdict}; exact Mann-Whitney p = {p:.3f} '
              f'(smallest possible with {len(w)}+{len(c)} runs: '
              f'{2 / len(list(itertools.combinations(range(len(w) + len(c)), len(c)))):.3f})')
    print(f'\n{"share":>7} {"s":>8} {"contrib":>8} {"count":>6}  kernel')
    rows = sorted(per.items(), key=lambda kv: -(kv[1][1] - kv[1][0]))
    for name, (w, c, n) in rows[:top]:
        print(f'{w / tw:7.1%} {(c - w) / w:+8.1%} {(c - w) / tw:+8.2%} {n:6d}  {name[:90]}')


if __name__ == '__main__':
    main()
