set -eu
P=$(dirname "$0")
mkdir -p bench24
cd bench24
T=$HOME/prefetch-1217-toolchain/root
export LD_LIBRARY_PATH=$T/usr/lib/x86_64-linux-gnu:$T/usr/lib/x86_64-linux-gnu/ldscripts
export PATH=$T/usr/bin:$PATH
python3 - <<'PY'
import random,array
r=random.Random(771)
x=array.array("I",(r.randrange(65536) for _ in range(1048576)))
for i in range(65536):x[8*i]=(i+1)%65536
# finite normalized doubles for STREAM, low 16 bits preserve BFS edges
for i in range(1,len(x),2): x[i]|=0x3ff00000
x.tofile(open('data24.bin','wb'))
PY
for k in stream bfs jacobi phase interleave; do
 riscv64-linux-gnu-gcc -O2 -fno-unroll-loops -nostdlib -static -mno-relax -march=rv64gc -mabi=lp64d -D${k^^} "$P/bench24.c" -o "$k"
done
sha256sum stream bfs jacobi phase interleave