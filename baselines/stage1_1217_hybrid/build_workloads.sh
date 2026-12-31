#!/usr/bin/env bash
set -euo pipefail
folder="$(cd "$(dirname "$0")" && pwd)"
out="${1:?pass the output directory}"
compiler="${RISCV_CC:-riscv64-linux-gnu-gcc}"
options=()
if [[ -n "${RISCV_SYSROOT:-}" ]]; then
    options+=("--sysroot=$RISCV_SYSROOT")
fi
mkdir -p "$out"
for workload in jacobi bfs interleave phase; do
    "$compiler" "${options[@]}" -O2 -fno-unroll-loops -march=rv64gc -mabi=lp64d -static \
        "-D${workload^^}" "$folder/workloads.c" -o "$out/$workload"
done
