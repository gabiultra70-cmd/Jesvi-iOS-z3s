#!/bin/bash
# Run the s20-port shader example on Mesa's CPU renderer without a device corpus.
set -euo pipefail
cd "$(dirname "$0")/.."
work=build/mesa-host
if [ "${Z3S_MESA_READY:-}" = true ]; then
    python3 ci/z3s-mesa-cache.py check "$Z3S_MESA_KEY"
elif ! bash tools/air/mk-host.sh; then
    for log in "$work"/meson-setup.log "$work"/ninja.log; do
        if [ -f "$log" ]; then tail -100 "$log"; fi
    done
    exit 1
fi
llvm-as tools/air/nestedret.ll -o "$work/nestedret.bc"
bash tools/air/argbufruncheck.sh
"$work"/build/src/gallium/drivers/freedreno/air_run --zero --buffer 0@0=0000003f \
    "$work/nestedret.bc" | tee "$work/nestedret.txt"
python3 - "$work/nestedret.txt" <<'PY'
import math, re, struct, sys
from pathlib import Path
lines = Path(sys.argv[1]).read_text()
values = {int(i): struct.unpack('<f', struct.pack('<I', int(word, 16)))[0]
          for i, word in re.findall(r'^\s*\[\s*(\d+)\]\s+\d+\s+0x([\da-fA-F]+)', lines, re.M)}
expected = [math.sin(.5), math.cos(.5), 3., .25, 7., math.sin(1.), math.cos(1.), .75]
for i, target in enumerate(expected, 1):
    if i not in values or not math.isclose(target, values[i], abs_tol=.0005):
        raise SystemExit(f'nestedret float {i} expected {target}, got {values.get(i)}')
print('PASS AIR nested arrays, sincos and constant tables on softpipe', values)
PY
if [ -n "${Z3S_MESA_KEY:-}" ] && [ "${Z3S_MESA_READY:-}" != true ]; then
    python3 ci/z3s-mesa-cache.py store "$Z3S_MESA_KEY"
fi
