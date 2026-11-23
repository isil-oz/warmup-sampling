#!/usr/bin/env bash
# Trace GARDENIA workloads with the Accel-Sim tracer and run the reuse analysis.
# usage: ./trace_reuse.sh graph:binary [graph:binary ...]
# Output: traces/<graph>/<binary>/, results/reuse/<graph>_<binary>.csv
set -u
ROOT=$(cd "$(dirname "$0")" && pwd)
TRACER=$ROOT/accel-sim/util/tracer_nvbit/tracer_tool/tracer_tool.so
CAPS=${CAPS:-2,6,40,50,72}
mkdir -p "$ROOT/results/reuse"
for w in "$@"; do
  g=${w%%:*}; b=${w##*:}
  T=$ROOT/traces/$g/$b
  mkdir -p "$T"
  s=$(date +%s)
  CUDA_VISIBLE_DEVICES=0 USER_DEFINED_FOLDERS=1 TRACES_FOLDER=$T LD_PRELOAD=$TRACER \
    "$ROOT/gardenia-upstream/bin/$b" mtx "$ROOT/graphs/$g" 1 1 >"$T/trace.log" 2>&1
  rc=$?
  t1=$(( $(date +%s) - s ))
  s=$(date +%s)
  python3 -I "$ROOT/reuse_analysis.py" "$T/traces" "$ROOT/results/reuse/${g}_${b}.csv" "$CAPS" \
    2>"$T/reuse.log"
  rc2=$?
  echo "$g $b trace_rc=$rc ${t1}s $(grep -o -E 'Correct|Wrong' "$T/trace.log" | tail -1)" \
       "size=$(du -sh "$T" | cut -f1) analysis_rc=$rc2 $(( $(date +%s) - s ))s" \
       "$(tail -1 "$T/reuse.log")"
done
