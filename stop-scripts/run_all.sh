#!/usr/bin/env bash
# 依次运行全部停录脚本，日志落到 results/。任一脚本失败则整体退出非 0。
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="${REELRING_PY:-/workspace/.venv/bin/python}"
mkdir -p "$HERE/results"
rc=0
for s in "$HERE"/0[1-7]_*.py; do
  name="$(basename "$s" .py)"
  echo "============================================================"
  echo "=== RUN $name  ($(date -u +%H:%M:%S)Z) ==="
  echo "============================================================"
  "$PY" "$s" 2>&1 | tee "$HERE/results/${name}.log"
  code="${PIPESTATUS[0]}"
  echo "--- $name exit=$code ---"
  if [ "$code" -ne 0 ]; then rc=1; fi
done
echo "ALL DONE rc=$rc"
exit "$rc"
