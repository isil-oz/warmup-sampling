#!/usr/bin/env bash
# Run upstream GARDENIA GPU variants on each graph REPS times with L2 flushing
# off and on. Output: results/gardenia/<graph>/<binary>/{off,on}<i>.{tsv,log}
# usage: ./run_gardenia.sh [graph ...]     (default: all four graphs)
set -u
ROOT=$(cd "$(dirname "$0")" && pwd)
REPS=${REPS:-3}
export CUDA_INJECTION64_PATH=$ROOT/build/libl2flush.so
BINS=(bfs_linear_base bfs_linear_lb sssp_linear_base sssp_linear_lb pr_base pr_warp
      cc_base cc_warp cc_afforest spmv_base spmv_warp)
GRAPHS=("$@")
[ ${#GRAPHS[@]} -eq 0 ] && GRAPHS=(email-Enron web-Stanford roadNet-CA soc-LiveJournal1)

for g in "${GRAPHS[@]}"; do
  for b in "${BINS[@]}"; do
    out=$ROOT/results/gardenia/$g/$b
    mkdir -p "$out"
    for i in $(seq 1 "$REPS"); do
      for mode in off on; do
        # args: filetype, graph prefix, symmetrize=1, reverse=1 (cc reads argv[4])
        L2FLUSH_MODE=$mode L2FLUSH_OUT=$out/$mode$i.tsv \
          "$ROOT/gardenia-upstream/bin/$b" mtx "$ROOT/graphs/$g" 1 1 >"$out/$mode$i.log" 2>&1
        rc=$?
        echo "$g $b $mode$i rc=$rc $(grep -o -E 'Correct|Wrong' "$out/$mode$i.log" | tail -1)" \
             "$(grep -o 'flushed=[0-9]*' "$out/$mode$i.log")"
      done
    done
  done
done
