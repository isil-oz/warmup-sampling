"""Convert a SNAP edge list (.txt.gz) to MatrixMarket for GARDENIA.

Vertex IDs are mapped to dense 0..n-1 in sorted order (keeps original locality);
self-loops and duplicate edges are left for GARDENIA's reader to remove.
Output is 'coordinate pattern general'; pass symmetrize=1 to GARDENIA for
undirected use.

Streams in chunks (two passes), so memory is bounded by the ID table, not by
the edge count.

usage: python3 -I snap2mtx.py input.txt.gz output.mtx
"""
import gzip
import sys

import numpy as np

CHUNK_LINES = 4_000_000


def chunks(src):
    """Yield (k, 2) int64 arrays of edges from a SNAP edge list."""
    with gzip.open(src, 'rt') as f:
        buf = []
        for line in f:
            if line[0] == '#':
                continue
            buf.append(line)
            if len(buf) == CHUNK_LINES:
                yield np.array(''.join(buf).split(), dtype=np.int64).reshape(-1, 2)
                buf = []
        if buf:
            yield np.array(''.join(buf).split(), dtype=np.int64).reshape(-1, 2)


def main(src, dst):
    # pass 1: which IDs occur, and how many edges
    seen = np.zeros(1, dtype=bool)
    m = 0
    for e in chunks(src):
        hi = int(e.max())
        if hi >= seen.size:
            seen = np.concatenate([seen, np.zeros(hi + 1 - seen.size, dtype=bool)])
        seen[e.ravel()] = True
        m += e.shape[0]
    rank = np.cumsum(seen, dtype=np.int64)      # 1-based dense ID for each used ID
    n = int(rank[-1])

    # pass 2: write remapped edges
    with open(dst, 'w') as out:
        out.write('%%MatrixMarket matrix coordinate pattern general\n')
        out.write(f'% converted from {src.split("/")[-1]} (SNAP); IDs remapped densely\n')
        out.write(f'{n} {n} {m}\n')
        for e in chunks(src):
            np.savetxt(out, rank[e], fmt='%d')
    print(f'{dst}: {n} vertices, {m} edges (original max ID {seen.size - 1})')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
