# Warmup-aware kernel sampling: code

The overview (idea, tools, results, plan) is in `warmup_sampling_overview.pdf`.

## Contents
- `l2flush_inject.cpp`, `l2flush_kernel.cu`, `Makefile`, `test/`: CUPTI library that flushes L2 before every kernel and logs kernel times (`make`; self-test `build/reuse_test`).
- `compare.py`: warm vs flushed comparison with a significance check.
- `reuse_analysis.py`, `summarize_reuse.py`, `reuse_vs_hw.py`: exact LRU reuse from Accel-Sim traces.
- `run_gardenia.sh`, `run_samples.sh`, `trace_reuse.sh`: batch drivers. `snap2mtx.py`: SNAP to MatrixMarket.
- `results/`: all measurements so far (TSVs per run, reuse CSVs). `report/make_report.py` rebuilds the PDF.

## External parts (not included; the scripts expect them in this folder)
- `gardenia-upstream/`: `git clone https://github.com/chenxuhao/gardenia gardenia-upstream`, `git checkout 5894df1`,
  `git apply ../gardenia/cutil_subset_fix.patch`, then build with
  `make -B NVFLAGS='-gencode arch=compute_86,code=sm_86 -O3 -w -include cub/cub.cuh'` (set the arch for your GPU).
- `accel-sim/`: Accel-Sim tag v2.0.1; build the NVBit tracer with `util/tracer_nvbit/install_nvbit.sh` and `make`.
- `graphs/`: SNAP email-Enron, web-Stanford, roadNet-CA, soc-LiveJournal1; convert with
  `python3 snap2mtx.py <edges.txt.gz> graphs/<name>.mtx`.
- `samples/`: a copy of NVIDIA cuda-samples (with `Common/`), built, for `run_samples.sh`.
