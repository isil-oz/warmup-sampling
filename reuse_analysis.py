"""Inter-kernel L2 reuse from raw Accel-Sim (NVBit) traces.

For every kernel, at 32 B sector granularity and for a set of L2 capacities C
(fully associative LRU, i.e. exact stack/reuse distances):

  avail_C  : bytes of the kernel's distinct global footprint that were touched
             by earlier kernels/memcpys and are still within the most recent C
             bytes of distinct data AT KERNEL START ("available in L2 before a flush")
  reused_C : the same, evaluated at the kernel's FIRST access to each sector,
             i.e. after its own earlier accesses may have evicted some of it
             ("would actually hit in a warm L2")

Inputs: the tracer's raw output folder (kernelslist_ctx_* + kernel-*.trace[.xz]).
Global accesses: LDG/STG/ATOMG/RED/LDGSTS, plus generic LD/ST/ATOM outside the
kernel's shared/local windows. MemcpyHtoD ranges are treated as writes.

usage: python3 -I reuse_analysis.py <trace_dir> <out.csv> [C_MB,C_MB,...]
"""
import glob
import lzma
import os
import sys
from array import array
from collections import Counter

import numpy as np

SECTOR = 32
GLOBAL_OPS = {'LDG', 'STG', 'ATOMG', 'RED', 'REDG', 'LDGSTS'}
GENERIC_OPS = {'LD', 'ST', 'ATOM'}
WRITE_OPS = {'STG', 'ST', 'ATOMG', 'ATOM', 'RED', 'REDG'}
WINDOW = 1 << 24          # assumed size of the generic shared / local windows
PREFIX_FIELDS = 11        # cta xyz, warp, cluster xyz, cluster-cta xyz, rank


class Fenwick:
    """Prefix sums over access time (int64 array); grows by doubling."""

    def __init__(self, n=1 << 20, ones=0):
        """n slots; positions 1..ones start at 1, the rest at 0."""
        self.n = n
        self.t = self._build(n, ones)

    @staticmethod
    def _build(n, ones):
        i = np.arange(n + 1, dtype=np.int64)
        low = i & -i
        t = np.clip(np.minimum(i, ones) - (i - low), 0, None)
        t[0] = 0
        return array('q', t.tobytes())

    def _grow(self, need):
        n = self.n
        while n < need:
            n *= 2
        t = self.t
        t.extend(bytes(8 * (n - self.n)))
        # entries above the old size cover ranges that start inside it
        for i in range(self.n + 1, n + 1):
            lo = i - (i & -i)
            if lo < self.n:
                t[i] = self._prefix(t, min(i, self.n)) - self._prefix(t, lo)
        self.n = n

    @staticmethod
    def _prefix(t, i):
        s = 0
        while i > 0:
            s += t[i]
            i -= i & -i
        return s

    def add(self, i, v):
        if i > self.n:
            self._grow(i)
        t, n = self.t, self.n
        while i <= n:
            t[i] += v
            i += i & -i

    def prefix(self, i):
        return self._prefix(self.t, min(i, self.n))


class Stack:
    """Exact LRU stack distances over sectors.

    Only the order of last-access times matters, so compact() renumbers the
    live sectors 1..L between kernels; memory then scales with the footprint,
    not with the number of accesses.
    """

    def __init__(self):
        self.fw = Fenwick()
        self.last = {}      # sector -> time of latest access
        self.now = 0

    def compact(self, room):
        """Renumber times to 1..L and leave room for `room` further accesses."""
        order = sorted(self.last, key=self.last.__getitem__)
        self.last = {s: i for i, s in enumerate(order, 1)}
        self.now = len(order)
        self.fw = Fenwick(max(self.now + room, 1), self.now)

    def distance_since(self, sector, upto):
        """Distinct sectors accessed in (last[sector], upto]; None if never seen."""
        t = self.last.get(sector)
        if t is None:
            return None
        return self.fw.prefix(upto) - self.fw.prefix(t)

    def access(self, sector):
        self.now += 1
        t = self.last.get(sector)
        if t is not None:
            self.fw.add(t, -1)
        self.fw.add(self.now, 1)
        self.last[sector] = self.now


def sectors_of(tokens, i, width, out):
    """Parse the address part starting at tokens[i]; append sectors to out."""
    fmt = int(tokens[i])
    mask = None
    if fmt == 1:                                   # base + stride
        base, stride = int(tokens[i + 1], 16), int(tokens[i + 2])
        return ('stride', base, stride)
    if fmt == 2:                                   # base + deltas
        a = int(tokens[i + 1], 16)
        addrs = [a]
        for d in tokens[i + 2:]:
            try:
                a += int(d)
            except ValueError:
                break
            addrs.append(a)
        return ('list', addrs)
    if fmt == 0:                                   # list all
        addrs = []
        for x in tokens[i + 1:]:
            if not x.startswith('0x'):
                break
            addrs.append(int(x, 16))
        return ('list', addrs)
    return None                                    # TMA formats: skipped


def kernel_accesses(path, stats):
    """Yield (sector, is_write) for one kernel's global accesses, in trace order."""
    opener = lzma.open if path.endswith('.xz') else open
    shm = loc = None
    name = '?'
    with opener(path, 'rt') as f:
        for line in f:
            if line[0] == '-':
                if line.startswith('-kernel name'):
                    name = line.split('=', 1)[1].strip()
                elif line.startswith('-shmem base_addr'):
                    shm = int(line.split('=')[1], 16)
                elif line.startswith('-local mem base_addr'):
                    loc = int(line.split('=')[1], 16)
                continue
            if line[0] == '#' or len(line) < 30:
                continue
            tok = line.split()
            try:
                mask = int(tok[PREFIX_FIELDS + 1], 16)
                dn = int(tok[PREFIX_FIELDS + 2])
                oi = PREFIX_FIELDS + 3 + dn
                opcode = tok[oi]
            except (ValueError, IndexError):
                continue
            op = opcode.split('.')[0]
            generic = op in GENERIC_OPS
            if op not in GLOBAL_OPS and not generic:
                continue
            sn = int(tok[oi + 1])
            j = oi + 2 + sn
            if 'GMMA' in opcode:
                j += 1
            width = int(tok[j])
            if width == 0:
                continue
            parsed = sectors_of(tok, j + 1, width, None)
            if parsed is None:
                stats['tma_skipped'] += 1
                continue
            if parsed[0] == 'stride':
                _, base, stride = parsed
                n = bin(mask).count('1')
                addrs = [base + k * stride for k in range(n)]
            else:
                addrs = parsed[1]
            is_write = op in WRITE_OPS
            seen = set()
            for a in addrs:
                if generic and ((shm is not None and shm <= a < shm + WINDOW) or
                                (loc is not None and loc <= a < loc + WINDOW)):
                    stats['generic_non_global'] += 1
                    continue
                for s in range(a // SECTOR, (a + width - 1) // SECTOR + 1):
                    if s not in seen:
                        seen.add(s)
                        yield s, is_write
            stats['mem_instr'] += 1
    stats['last_name'] = name


def main(trace_dir, out_csv, caps_mb):
    caps = [int(c * (1 << 20)) // SECTOR for c in caps_mb]          # in sectors
    klist = sorted(glob.glob(os.path.join(trace_dir, 'kernelslist*')))
    klist = [k for k in klist if not k.endswith('.g')]
    if not klist:
        sys.exit(f'no kernelslist in {trace_dir}')
    entries = [l.strip() for l in open(klist[0]) if l.strip()]
    st = Stack()
    stats = Counter()
    rows = []
    for e in entries:
        if e.startswith('Memcpy'):
            kind, addr, size = e.split(',')
            if kind == 'MemcpyHtoD':
                a, n = int(addr, 16), int(size)
                for s in range(a // SECTOR, (a + n - 1) // SECTOR + 1):
                    st.access(s)
            continue
        path = os.path.join(trace_dir, e)
        if not os.path.exists(path) and os.path.exists(path + '.xz'):
            path += '.xz'
        # read the kernel's accesses first, so availability is evaluated on the
        # stack exactly as it stood at kernel start
        acc = array('q', (s for s, _ in kernel_accesses(path, stats)))
        st.compact(len(acc))
        t0 = st.now
        first = dict.fromkeys(acc)
        avail = [0] * len(caps)
        for s in first:
            d = st.distance_since(s, t0)
            if d is not None:
                for k, c in enumerate(caps):
                    if d < c:
                        avail[k] += 1
        reused = [0] * len(caps)
        seen = set()
        for s in acc:
            if s not in seen:
                seen.add(s)
                d = st.distance_since(s, st.now)
                if d is not None:
                    for k, c in enumerate(caps):
                        if d < c:
                            reused[k] += 1
            st.access(s)
        rows.append((e, stats['last_name'], len(acc), len(first), avail, reused))
        print(f'{e}: {len(first) * SECTOR / 1e6:.2f} MB footprint, '
              f'avail@{caps_mb[0]}MB {avail[0] * SECTOR / 1e6:.2f} MB', file=sys.stderr)

    with open(out_csv, 'w') as f:
        hdr = ['kernel', 'name', 'sector_accesses', 'footprint_B']
        hdr += [f'avail_{c}MB_B' for c in caps_mb] + [f'reused_{c}MB_B' for c in caps_mb]
        f.write(','.join(hdr) + '\n')
        for e, name, na, nf, av, ru in rows:
            vals = [e, f'"{name}"', na, nf * SECTOR] + [x * SECTOR for x in av] + \
                   [x * SECTOR for x in ru]
            f.write(','.join(map(str, vals)) + '\n')
    print(f'kernels={len(rows)} mem_instr={stats["mem_instr"]} '
          f'tma_skipped={stats["tma_skipped"]} '
          f'generic_non_global={stats["generic_non_global"]}', file=sys.stderr)


if __name__ == '__main__':
    caps = [float(x) for x in sys.argv[3].split(',')] if len(sys.argv) > 3 else \
        [2, 6, 40, 50, 72]
    main(sys.argv[1], sys.argv[2], caps)
