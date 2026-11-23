"""Builds the project overview PDF for the student."""
import sys
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (KeepTogether, PageBreak, Paragraph, Preformatted,
                                SimpleDocTemplate, Spacer, Table, TableStyle)
from reportlab.graphics.shapes import Drawing, Line, Rect, String

OUT = sys.argv[1]
F = '/usr/share/fonts/truetype/dejavu/'
pdfmetrics.registerFont(TTFont('DV', F + 'DejaVuSans.ttf'))
pdfmetrics.registerFont(TTFont('DVB', F + 'DejaVuSans-Bold.ttf'))
pdfmetrics.registerFont(TTFont('DVI', F + 'DejaVuSans-Oblique.ttf'))
pdfmetrics.registerFont(TTFont('DVBI', F + 'DejaVuSans-BoldOblique.ttf'))
pdfmetrics.registerFont(TTFont('DVM', F + 'DejaVuSansMono.ttf'))
from reportlab.pdfbase.pdfmetrics import registerFontFamily
registerFontFamily('DV', normal='DV', bold='DVB', italic='DVI', boldItalic='DVBI')

INK = colors.HexColor('#0b0b0b')
INK2 = colors.HexColor('#52514e')
BLUE = colors.HexColor('#2a78d6')
GRAY = colors.HexColor('#b4b3ad')
RULE = colors.HexColor('#d9d8d3')
HEAD = colors.HexColor('#f0efec')

ss = getSampleStyleSheet()
body = ParagraphStyle('b', parent=ss['Normal'], fontName='DV', fontSize=9.6, leading=13.4,
                      textColor=INK, spaceAfter=5)
small = ParagraphStyle('s', parent=body, fontSize=8.2, leading=10.8, textColor=INK2)
h1 = ParagraphStyle('h1', parent=body, fontName='DVB', fontSize=13.5, leading=17,
                    spaceBefore=10, spaceAfter=5, keepWithNext=1)
h2 = ParagraphStyle('h2', parent=body, fontName='DVB', fontSize=10.6, leading=14,
                    spaceBefore=7, spaceAfter=3, keepWithNext=1)
title = ParagraphStyle('t', parent=body, fontName='DVB', fontSize=18, leading=22, spaceAfter=4)
bullet = ParagraphStyle('bl', parent=body, leftIndent=12, bulletIndent=2, spaceAfter=2.5)
cell = ParagraphStyle('c', parent=body, fontSize=7.8, leading=9.6, spaceAfter=0)
cellb = ParagraphStyle('cb', parent=cell, fontName='DVB')
code = ParagraphStyle('code', parent=body, fontName='DVM', fontSize=7.6, leading=9.6,
                      backColor=HEAD, borderPadding=5, leftIndent=5, rightIndent=5,
                      spaceBefore=3, spaceAfter=8)

S = []
P = lambda t, st=body: S.append(Paragraph(t, st))
B = lambda items: [S.append(Paragraph(i, bullet, bulletText='•')) for i in items]
C = lambda t: S.append(Preformatted(t, code))


def table(rows, widths, bold_rows=(), align_right_from=1, zebra=False):
    data = [[Paragraph(str(c), cellb if (r == 0 or r in bold_rows) else cell) for c in row]
            for r, row in enumerate(rows)]
    t = Table(data, colWidths=widths, repeatRows=1)
    st = [('LINEBELOW', (0, 0), (-1, 0), 0.8, INK2),
          ('LINEBELOW', (0, 1), (-1, -1), 0.3, RULE),
          ('BACKGROUND', (0, 0), (-1, 0), HEAD),
          ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
          ('TOPPADDING', (0, 0), (-1, -1), 2.2), ('BOTTOMPADDING', (0, 0), (-1, -1), 2.2),
          ('LEFTPADDING', (0, 0), (-1, -1), 3), ('RIGHTPADDING', (0, 0), (-1, -1), 3)]
    for r in bold_rows:
        st.append(('BACKGROUND', (0, r), (-1, r), colors.HexColor('#e8f0fb')))
    t.setStyle(TableStyle(st))
    return t


def slowdown_chart(items, width=170 * mm):
    """Horizontal bars: measured slowdown when L2 is flushed. items: (label, pct, established)."""
    row_h, top, label_w = 13, 36, 200
    h = top + row_h * len(items) + 30
    d = Drawing(width, h)
    lo, hi = -10, 40
    x0, x1 = label_w, width - 40
    sx = lambda v: x0 + (v - lo) / (hi - lo) * (x1 - x0)
    d.add(String(0, h - 9, 'Measured slowdown when L2 is flushed before every kernel (RTX 3050 Ti, 2 MB L2)',
                 fontName='DVB', fontSize=8.6, fillColor=INK))
    # grid
    for v in range(lo, hi + 1, 10):
        x = sx(v)
        d.add(Line(x, 16, x, h - top + 4, strokeColor=RULE if v else INK2,
                   strokeWidth=0.4 if v else 0.8))
        d.add(String(x, 6, (f'{v:+d}%' if v else '0%').replace('-', '−'), fontName='DV', fontSize=7,
                     fillColor=INK2, textAnchor='middle'))
    for i, (lab, v, est) in enumerate(items):
        y = h - top - (i + 1) * row_h + 3
        d.add(String(x0 - 6, y + 2, lab, fontName='DV', fontSize=7.4, fillColor=INK,
                     textAnchor='end'))
        vv = max(min(v, hi), lo)
        xa, xb = sorted((sx(0), sx(vv)))
        d.add(Rect(xa, y, max(xb - xa, 0.8), row_h - 4, fillColor=BLUE if est else GRAY,
                   strokeColor=None))
        txt = (f'{v:+.1f}%' + ('' if est else '  n.s.')).replace('-', '−')
        d.add(String(xb + 3 if v >= 0 else sx(0) + 3, y + 2, txt, fontName='DV', fontSize=7,
                     fillColor=INK2, textAnchor='start'))
    # legend
    lx = x0
    d.add(Rect(lx, h - 25, 8, 7, fillColor=BLUE, strokeColor=None))
    d.add(String(lx + 11, h - 24, 'established (all 3 flushed runs outside all 3 warm runs)',
                 fontName='DV', fontSize=7, fillColor=INK2))
    d.add(Rect(lx + 230, h - 25, 8, 7, fillColor=GRAY, strokeColor=None))
    d.add(String(lx + 241, h - 24, 'not established (n.s.)', fontName='DV', fontSize=7,
                 fillColor=INK2))
    return d


# ---------------------------------------------------------------- title
P('Warmup-aware kernel sampling for GPU simulation', title)
P('Project overview: idea, tools, preliminary results and next steps &nbsp;·&nbsp; 23 November 2026', small)
S.append(Spacer(1, 6))

P('Summary', h1)
P('Kernel-sampling methods for GPGPU-Sim/Accel-Sim (PKA, Sieve, STEM+ROOT, GCL-Sampler) cut simulation '
  'time by simulating a few representative kernels and extrapolating. Each selected kernel is simulated '
  'as if it ran on its own, starting from a cold (or arbitrary) cache state. On real hardware, '
  'consecutive kernels share the L2 cache: data written or read by one kernel is often still in L2 '
  'when the next kernel starts. We want a sampling method that knows when this matters and warms the '
  'L2 accordingly.')
P('So far we built two measurement tools and ran preliminary experiments on a laptop GPU with a 2 MB L2:')
B(['<b>Hardware:</b> a CUPTI injection library flushes L2 before every kernel without changing the '
   'program. In 9 of 33 GARDENIA graph runs, kernels become 8–36% slower when L2 is flushed. The effect '
   'passes a separation test across repeated runs.',
   '<b>Traces:</b> exact LRU reuse analysis of Accel-Sim traces shows how much of each kernel’s data was '
   'left in L2 by earlier kernels, at several L2 sizes. For all 11 traced workloads the reuse agrees with '
   'the hardware measurement. Reuse grows sharply with L2 size: at A100/H100/RTX 4090-class L2 '
   '(40–72 MB), almost every traced workload is mostly warm. Cold simulation of sampled kernels should '
   'therefore be more wrong on modern GPUs than this laptop shows.'])

# ---------------------------------------------------------------- idea
P('1. Problem and idea', h1)
P('1.1 What existing kernel sampling assumes', h2)
P('A typical GPU application launches hundreds to thousands of kernels. Kernel-level sampling groups '
  'them (by name, instruction count, profiled metrics, or learned embeddings), simulates one or a few '
  'kernels per group in detail, and scales their results by the group weights. The baselines we '
  'compare against are:')
B(['<b>PKA</b> (Principal Kernel Analysis): clusters kernels on profiled metrics and simulates one per cluster.',
   '<b>Sieve</b>: stratifies kernels by name and instruction count.',
   '<b>STEM+ROOT</b> and <b>GCL-Sampler</b>: the most recent kernel-selection methods, which use '
   'statistical / learned representations of kernels.',
   'Related: Photon, GRASP, Allegro, and the Ghent PhD thesis by J. Sys, which studies the cold-start '
   'problem in GPU sampled simulation. PDFs are in <font name="DVM">~/Desktop/Simulator</font> '
   '(the <font name="DVM">*_IO.pdf</font> files carry highlights).'])
P('These methods treat the selected kernels as independent, so the L2 state left by earlier kernels is '
  'lost. The features they use are usually profiled cold too. Nsight Compute by default runs with '
  '<font name="DVM">--cache-control all</font>, which flushes caches before every profiled kernel, and '
  '<font name="DVM">--clock-control base</font>. Cold profiles hide exactly the effect we want to measure.')
P('1.2 Proposed direction: warmup-aware kernel sampling', h2)
P('Keep the kernel-sampling framework, but treat the cache state at each kernel boundary as part of the '
  'problem. The planned method has three parts (still a design, nothing implemented yet):')
B(['<b>Characterise each kernel’s warmup sensitivity.</b> On hardware: cold-start sensitivity '
   's<sub>i</sub> = (T<sub>cold</sub> − T<sub>warm</sub>) / T<sub>warm</sub>, measured with the flush tool. '
   'From traces: the reuse profile R<sub>i</sub>(C), the bytes of kernel i’s footprint that earlier '
   'kernels left in an L2 of capacity C.',
   '<b>Warmup-aware selection.</b> Add these features to the clustering, so that kernels with the same '
   'code but a different warm state (e.g. the first vs later iterations of PageRank, or small vs large '
   'BFS frontiers) do not share a representative. The workload-level error a cold simulation would '
   'introduce is Σ w<sub>i</sub>·s<sub>i</sub>, which the method can bound.',
   '<b>Cheapest sufficient warmup per sampled kernel.</b> Use no warmup when R<sub>i</sub>(C) ≈ 0. '
   'Otherwise, before the timed simulation, replay the memory accesses of preceding kernels into the L2 '
   'model without timing (functional warmup). Reuse distances tell us how far back to replay: only the '
   'most recent C bytes of distinct data can still be in L2. This is the GPU analogue of CPU warmup '
   'techniques such as MRRL/BLRL.'])
P('Evaluation: simulation error vs full simulation and speedup, compared with PKA, Sieve, STEM+ROOT '
  'and GCL-Sampler, across several L2 sizes. Their selections can shift when the hardware configuration '
  'changes, which matters for design-space exploration.')
P('1.3 Which applications should benefit', h2)
P('Applications with many dependent kernels in one stream whose per-kernel working set is comparable to '
  'or smaller than L2: iterative graph algorithms (BFS/SSSP frontiers, connected components, PageRank on '
  'small graphs), iterative solvers, multi-stage pipelines (e.g. DCT, producer–consumer stages), and '
  'probably layer-by-layer ML inference. Kernels that stream far more data than L2 (PageRank on a large '
  'graph, SpMV) should be insensitive. Our results so far match this split.')

# ---------------------------------------------------------------- tools
P('2. Tools built', h1)
P('All code is in <font name="DVM">/home/isil/l2flush-inject</font>.', body)
S.append(table([
    ['Component', 'What it does'],
    ['l2flush_inject.cpp, l2flush_kernel.cu, Makefile',
     'CUPTI injection library (loaded through CUDA_INJECTION64_PATH, no change to the program). Before every '
     'kernel launch (cuLaunchKernel / Ex / Cooperative, incl. per-thread-stream variants) it launches a flush '
     'kernel on the same stream that reads 2× L2 size with ld.global.cg. It records each application '
     'kernel’s start/end time from CUPTI activity records into a TSV. L2FLUSH_MODE=on|off, L2FLUSH_OUT, '
     'L2FLUSH_FACTOR. Stream-captured launches and CUDA-graph launches are not flushed (counted only).'],
    ['test/reuse_test.cu',
     'Self-test: produce (writes ½ L2) → consume (reads it) → control (streams 8× L2). consume must slow '
     'down when flushed; control must not.'],
    ['compare.py',
     'Matches launches across runs by (kernel name, k-th occurrence) and takes the per-launch median over '
     'runs. Reports per-kernel and workload slowdown Σ w·s, plus a significance check on per-run totals '
     '(complete separation and an exact two-sided Mann–Whitney p).'],
    ['run_samples.sh, run_gardenia.sh',
     'Batch drivers: 7 CUDA samples; 11 GARDENIA binaries × graphs; 3 runs per mode.'],
    ['gardenia-upstream/, graphs/, snap2mtx.py',
     'Upstream GARDENIA (github.com/chenxuhao/gardenia, commit 5894df1). One fix: CudaTest() in '
     'include/cutil_subset.h had no return value and crashed GCC -O3 builds. Graphs: SNAP email-Enron, '
     'web-Stanford, roadNet-CA, soc-LiveJournal1, converted to MatrixMarket by a streaming converter.'],
    ['accel-sim/ (v2.0.1, NVBit 1.8 tracer)',
     'Produces full, exact per-warp memory traces (every address of every global access) that can be reused '
     'directly for Accel-Sim simulation.'],
    ['reuse_analysis.py',
     'Exact LRU stack distances at 32 B sector granularity over all kernels and host-to-device memcpys. '
     'For each kernel and L2 capacity C it reports avail_C (footprint still in the last C bytes of distinct '
     'data at kernel start) and reused_C (same, evaluated at the kernel’s first touch of each sector, '
     'i.e. what would hit in a warm L2). Memory use is bounded by renumbering timestamps at each kernel '
     'boundary.'],
    ['trace_reuse.sh, summarize_reuse.py, reuse_vs_hw.py',
     'Trace → analyse → table pipeline; joins trace-based reuse with the hardware slowdown.'],
], [52 * mm, 118 * mm]))
S.append(Spacer(1, 4))
P('<b>Validation.</b> In the trace of the self-test, consume reuses 100% of its 1 MB footprint at every '
  'capacity. Control (16 MB) reuses 0% at 2 and 6 MB and 100% at 40 MB, as expected for an LRU cache. The '
  'patched reuse analysis reproduces earlier CSVs byte for byte.', small)

# ---------------------------------------------------------------- results
P('3. Preliminary results', h1)
P('Setup: NVIDIA GeForce RTX 3050 Ti Laptop GPU (Ampere, sm_86, 2 MB L2), CUDA 12.4. Three runs with '
  'the flush off (warm) and three with it on (cold). Times are the sum of application kernel times; '
  'flush kernels are excluded.', small)

P('3.1 Hardware: GARDENIA graph workloads, flush on vs off', h2)
hw = [
    ('email-Enron', 'bfs_linear_base', 11, -13.1, 0), ('email-Enron', 'bfs_linear_lb', 11, -3.0, 0),
    ('email-Enron', 'sssp_linear_base', 11, -0.3, 0), ('email-Enron', 'sssp_linear_lb', 11, 1.2, 0),
    ('email-Enron', 'pr_base', 105, 15.4, 1), ('email-Enron', 'pr_warp', 105, 8.1, 1),
    ('email-Enron', 'cc_base', 6, 27.3, 1), ('email-Enron', 'cc_warp', 6, 30.8, 1),
    ('email-Enron', 'cc_afforest', 6, 35.6, 1), ('email-Enron', 'spmv_base', 1, -3.6, 0),
    ('email-Enron', 'spmv_warp', 1, -3.6, 0),
    ('web-Stanford', 'bfs_linear_base', 110, 2.1, 0), ('web-Stanford', 'bfs_linear_lb', 110, 67.8, 0),
    ('web-Stanford', 'sssp_linear_base', 110, -2.1, 0), ('web-Stanford', 'sssp_linear_lb', 110, -14.5, 0),
    ('web-Stanford', 'pr_base', 114, -2.5, 0), ('web-Stanford', 'pr_warp', 114, -0.8, 0),
    ('web-Stanford', 'cc_base', 16, -2.1, 0), ('web-Stanford', 'cc_warp', 14, -1.7, 0),
    ('web-Stanford', 'cc_afforest', 6, -2.2, 0), ('web-Stanford', 'spmv_base', 1, -0.5, 0),
    ('web-Stanford', 'spmv_warp', 1, -0.4, 0),
    ('roadNet-CA', 'bfs_linear_base', 556, 25.8, 1), ('roadNet-CA', 'bfs_linear_lb', 556, 25.8, 1),
    ('roadNet-CA', 'sssp_linear_base', 556, 29.8, 1), ('roadNet-CA', 'sssp_linear_lb', 556, 29.0, 1),
    ('roadNet-CA', 'pr_base', 102, -1.7, -1), ('roadNet-CA', 'pr_warp', 102, -7.4, 0),
    ('roadNet-CA', 'cc_base', 14, -2.2, 0), ('roadNet-CA', 'cc_warp', 12, 0.6, 0),
    ('roadNet-CA', 'cc_afforest', 6, -1.4, -1), ('roadNet-CA', 'spmv_base', 1, -0.5, 0),
    ('roadNet-CA', 'spmv_warp', 1, 0.0, 0),
]
P('Of the 33 graph–variant pairs, <b>9 are consistently slower when flushed</b> (+8% to +36%). '
  '2 are consistently slightly faster (−1.4%, −1.7%), and 22 show no established effect. The chart shows '
  'the 11 established cases and selected controls; the full list is in the appendix.')
sel = [r for r in hw if r[4] != 0] + [r for r in hw if r[0:2] in {('web-Stanford', 'bfs_linear_lb'),
       ('roadNet-CA', 'cc_base'), ('roadNet-CA', 'spmv_warp'), ('web-Stanford', 'pr_base')}]
sel.sort(key=lambda r: -r[3])
S.append(slowdown_chart([(f'{g}  {b}', v, e != 0) for g, b, n, v, e in sel]))
P('web-Stanford bfs_linear_lb (+67.8%, clipped in the chart) is not a real effect. One BFS level varies '
  'between 1.6 and 7.6 ms in both modes, so the median difference is noise. This is why compare.py now '
  'requires the run totals to separate.', small)

P('3.2 Hardware: CUDA samples', h2)
S.append(table([
    ['Sample', 'Launches', 'Warm total (ms)', 'Slowdown when flushed', 'Established?'],
    ['dct8x8', 118, '1.09', '+28.5%', 'yes (slower)'],
    ['histogram', 68, '13.30', '+2.8%', 'no'],
    ['reduction', 201, '37.07', '0.0%', 'no'],
    ['convolutionSeparable', 34, '14.62', '−0.2%', 'no'],
    ['scan', 3300, '777.48', '−2.1%', 'yes (faster)'],
    ['sortingNetworks', 290, '33.60', '−2.1%', 'yes (faster)'],
    ['conjugateGradient', 93, '5.10', '−4.3%', 'yes (faster)'],
], [45 * mm, 22 * mm, 30 * mm, 40 * mm, 33 * mm]))
S.append(Spacer(1, 3))
P('Only dct8x8 (several small stages on the same image) benefits clearly from a warm L2. Small '
  '“faster when flushed” effects appear in workloads that write a lot. A plausible explanation, not yet '
  'verified, is that the flush absorbs the write-back of dirty lines that the next kernel would otherwise pay for.', small)

P('3.3 Traces: how much data earlier kernels left in L2', h2)
P('“Reused @C” is the share of the summed per-kernel footprint that would hit in a fully associative '
  'LRU L2 of capacity C because an earlier kernel (or memcpy) touched it. 2 MB is this laptop; 6 MB '
  'is a mid-range GPU; 40 MB is A100; 50 MB is H100; 72 MB is RTX 4090.')
tr = [
    ['Graph', 'Variant', 'Kernels', 'Footprint (MB)', '@2', '@6', '@40', '@50', '@72', 'HW slowdown (2 MB)'],
    ['roadNet-CA', 'bfs_linear_base', 556, '206.3', '75%', '78%', '93%', '100%', '100%', '+25.8%'],
    ['roadNet-CA', 'bfs_linear_lb', 556, '209.9', '76%', '78%', '93%', '100%', '100%', '+25.8%'],
    ['roadNet-CA', 'sssp_linear_base', 556, '273.0', '70%', '74%', '82%', '86%', '100%', '+29.8%'],
    ['roadNet-CA', 'sssp_linear_lb', 556, '279.0', '71%', '75%', '82%', '86%', '100%', '+29.0%'],
    ['web-Stanford', 'bfs_linear_lb', 110, '38.1', '10%', '29%', '99%', '99%', '99%', '+67.8% (n.s.)'],
    ['email-Enron', 'pr_base', 105, '97.7', '39%', '100%', '100%', '100%', '100%', '+15.4%'],
    ['email-Enron', 'pr_warp', 105, '97.7', '26%', '100%', '100%', '100%', '100%', '+8.1%'],
    ['email-Enron', 'cc_base', 6, '6.2', '100%', '100%', '100%', '100%', '100%', '+27.3%'],
    ['email-Enron', 'cc_warp', 6, '6.2', '100%', '100%', '100%', '100%', '100%', '+30.8%'],
    ['email-Enron', 'cc_afforest', 6, '2.6', '100%', '100%', '100%', '100%', '100%', '+35.6%'],
    ['roadNet-CA', 'cc_base', 14, '375.0', '0%', '0%', '31%', '100%', '100%', '−2.2% (n.s.)'],
    ['roadNet-CA', 'pr_base*', '64 / 102', '1974 (so far)', '≤ 2%', '…', '…', '…', '…', '−1.7%'],
]
S.append(table(tr, [22 * mm, 26 * mm, 16 * mm, 22 * mm, 11 * mm, 11 * mm, 11 * mm, 11 * mm, 11 * mm,
                    29 * mm]))
S.append(Spacer(1, 3))
P('* roadNet-CA pr_base: tracing is complete (102 kernels, 3.0 GB), but the analysis ran out of memory '
  'at kernel 85. The value shown is a partial upper bound from the first 64 kernels. The analysis has '
  'since been fixed; it needs to be rerun on the existing traces.', small)
P('Observations', h2)
B(['<b>Trace reuse and hardware slowdown agree.</b> Workloads with high reuse at 2 MB slow down when '
   'flushed. The two low-reuse roadNet-CA workloads (cc_base, pr_base) show no slowdown. The only '
   'apparent disagreement, web-Stanford bfs_linear_lb, is the noisy case explained above.',
   '<b>Per-kernel footprint matters, not graph size.</b> roadNet-CA BFS/SSSP run hundreds of small '
   'frontier kernels and are warm, while roadNet-CA CC/PR kernels each touch tens of MB and are cold at '
   '2 MB. The same algorithm can switch category with the input graph (Enron PR warm, roadNet-CA PR cold).',
   '<b>Larger L2, more warm kernels.</b> roadNet-CA cc_base goes from 0% reused at 2 MB to 100% at 50 MB. '
   'Enron PR goes from 26–39% to 100% at 6 MB. At 40–72 MB nearly every traced workload is ≥ 82% warm. '
   'Simulating sampled kernels cold on a modern GPU configuration is therefore likely to be badly wrong '
   'for exactly these workloads. Showing this in simulation is the next step.',
   '<b>“Available” vs “reused”.</b> Data present at kernel start is not always reused: a kernel that scans '
   'more than L2 can evict its own warm data before reaching it. Warmup decisions should use reused_C.'])

# ---------------------------------------------------------------- caveats
P('4. Limitations to keep in mind', h1)
B(['Laptop GPU with a 2 MB L2 and unlocked clocks: up to 16% variation between warm runs. With only '
   '3 + 3 runs, the smallest possible Mann–Whitney p is 0.10. Repeat on a desktop/server GPU with locked '
   'clocks and at least 5 runs per mode.',
   'The flush reads 2× L2 with ld.cg. It evicts L2 contents, including dirty lines, but it also adds DRAM '
   'traffic and write-backs between kernels. L1 is normally invalidated at kernel boundaries anyway, so '
   'L2 is the main state carried across kernels.',
   'The reuse model is fully associative LRU at 32 B sectors. Real L2s use hashed set indexing, multiple '
   'partitions (e.g. the A100/H100 split L2) and non-LRU replacement. Read the percentages as an '
   'idealised estimate; the Accel-Sim L2 model will be the reference in simulation.',
   'Only global-memory accesses are traced. Generic loads/stores outside the shared/local windows are '
   'counted; TMA accesses are skipped (none in these workloads). Kernels launched inside CUDA graphs are '
   'not flushed by the injector.',
   'Accel-Sim post-processing (post-traces-processing) fails on v2.0.1 trace folders because the '
   'kernel list is named kernelslist_ctx_*. This has to be fixed before simulating.'])

# ---------------------------------------------------------------- plans
P('5. Plan / next steps', h1)
S.append(table([
    ['#', 'Task', 'Purpose'],
    ['1', 'Rerun the reuse analysis on the existing roadNet-CA pr_base traces (~1–1.3 h); trace '
          'web-Stanford pr_base (1–3 h, ~3–5 GB of disk).', 'Complete the motivating table.'],
    ['2', 'Repeat the hardware sweep on a lab GPU with a large L2 (A100 40 MB / H100 50 MB / RTX 4090 72 MB), '
          'clocks locked, ≥ 5 runs per mode. Add soc-LiveJournal1.',
     'Confirm the trace prediction that large L2s make more kernels warm-sensitive.'],
    ['3', 'Fix Accel-Sim trace post-processing for kernelslist_ctx_*. Simulate roadNet-CA BFS fully, then '
          'each kernel in isolation from a cold L2, with L2 configured as 2 MB and 40/50 MB.',
     'Measure the per-kernel and workload error that cold sampled simulation causes (key motivating figure).'],
    ['4', 'Implement functional L2 warmup in Accel-Sim: before a sampled kernel, replay the preceding '
          'kernels’ trace addresses into the L2 tag arrays without timing. Sweep the replay length using '
          'reuse distances.', 'Core mechanism of the method; accuracy vs warmup cost.'],
    ['5', 'Apply the existing PKA, Sieve and STEM+ROOT selections (code on the other machine) and '
          'GCL-Sampler. Compare cold vs warmed simulation of the same samples, then add warmup features to '
          'the selection.', 'Head-to-head evaluation against the baselines.'],
    ['6', 'Broaden the workloads: other iterative solvers, ML inference, dynamic GNNs (PyG).',
     'Show generality beyond graph analytics.'],
], [7 * mm, 103 * mm, 60 * mm]))

# ---------------------------------------------------------------- how to
P('6. How to run things', h1)
P('Build the injector and the self-test, then measure one workload warm and flushed:')
C('cd /home/isil/l2flush-inject && make\n'
  'export CUDA_INJECTION64_PATH=$PWD/build/libl2flush.so\n'
  'L2FLUSH_MODE=off L2FLUSH_OUT=off1.tsv ./build/reuse_test\n'
  'L2FLUSH_MODE=on  L2FLUSH_OUT=on1.tsv  ./build/reuse_test\n'
  'python3 -I compare.py off1.tsv,off2.tsv,off3.tsv on1.tsv,on2.tsv,on3.tsv')
P('GARDENIA (binaries in gardenia-upstream/bin, arguments <font name="DVM">mtx graphs/&lt;graph&gt; 1 1</font>):')
C('./run_gardenia.sh            # -> results/gardenia/<graph>/<binary>/{off,on}{1,2,3}.tsv')
P('Trace with the Accel-Sim tracer, analyse reuse, and print the cumulative table:')
C('./trace_reuse.sh roadNet-CA:bfs_linear_base           # -> traces/..., results/reuse/<graph>_<binary>.csv\n'
  'python3 -I reuse_analysis.py traces/roadNet-CA/pr_base/traces results/reuse/roadNet-CA_pr_base.csv 2,6,40,50,72\n'
  'python3 -I summarize_reuse.py roadNet-CA:bfs_linear_base email-Enron:cc_base ...')
P('Traces are large (roadNet-CA pr_base alone is 3.0 GB, xz-compressed), and the analysis is single-threaded '
  'Python, about 0.6 min per PageRank kernel on roadNet-CA. Check free disk space before tracing.', small)

# ---------------------------------------------------------------- appendix
S.append(PageBreak())
P('Appendix: all 33 GARDENIA hardware results', h1)
P('Slowdown = (flushed − warm) / warm of total kernel time, using per-launch medians over 3 runs. '
  '“Established” means every flushed run total lies on the same side of every warm run total.', small)
rows = [['Graph', 'Variant', 'Launches', 'Slowdown when flushed', 'Established?']]
for g, b, n, v, e in hw:
    rows.append([g, b, n, f'{v:+.1f}%'.replace('-', '−'),
                 {1: 'yes (slower)', -1: 'yes (faster)', 0: 'no'}[e]])
S.append(table(rows, [32 * mm, 38 * mm, 20 * mm, 40 * mm, 35 * mm],
               bold_rows=[i + 1 for i, r in enumerate(hw) if r[4] == 1]))


def footer(c, d):
    c.saveState()
    c.setFont('DV', 7.5)
    c.setFillColor(INK2)
    c.drawString(20 * mm, 10 * mm, 'Warmup-aware kernel sampling: project overview')
    c.drawRightString(190 * mm, 10 * mm, str(d.page))
    c.restoreState()


doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                        topMargin=16 * mm, bottomMargin=18 * mm,
                        title='Warmup-aware kernel sampling: project overview')
doc.build(S, onFirstPage=footer, onLaterPages=footer)
print('wrote', OUT)
