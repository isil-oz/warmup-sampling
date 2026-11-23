#!/usr/bin/env bash
# Run each copied CUDA sample REPS times with L2 flushing off and on.
# Output: results/<sample>/{off,on}<i>.tsv and the program/injector logs.
set -u
ROOT=$(cd "$(dirname "$0")" && pwd)
REPS=${REPS:-3}
export CUDA_INJECTION64_PATH=$ROOT/build/libl2flush.so
SAMPLES=(
  4_CUDA_Libraries/conjugateGradient
  2_Concepts_and_Techniques/scan
  2_Concepts_and_Techniques/reduction
  2_Concepts_and_Techniques/convolutionSeparable
  2_Concepts_and_Techniques/dct8x8
  2_Concepts_and_Techniques/histogram
  2_Concepts_and_Techniques/sortingNetworks
)
for s in "${SAMPLES[@]}"; do
  name=$(basename "$s")
  out=$ROOT/results/$name
  mkdir -p "$out"
  cd "$ROOT/samples/Samples/$s" || continue
  for i in $(seq 1 "$REPS"); do
    for mode in off on; do
      L2FLUSH_MODE=$mode L2FLUSH_OUT=$out/$mode$i.tsv ./"$name" >"$out/$mode$i.log" 2>&1
      echo "$name $mode$i exit=$? $(grep -o 'launches=.*' "$out/$mode$i.log")"
    done
  done
done
