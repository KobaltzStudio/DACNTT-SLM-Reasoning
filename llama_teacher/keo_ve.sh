#!/usr/bin/env bash
# Chạy trên máy mình: kéo kho Llama, log và kết quả về llama_teacher/manual, rồi kiểm SHA của kho.
#   bash llama_teacher/keo_ve.sh             không kéo adapter (nhẹ)
#   bash llama_teacher/keo_ve.sh adapter     kéo cả adapter LoRA
set -euo pipefail
cd "$(dirname "$0")"
EX=(--exclude=adapter/*.safetensors --exclude=adapter/tokenizer*); [ "${1:-}" = adapter ] && EX=()
H=runpod-p1p2:/workspace/llama_manual
mkdir -p manual/logs
rsync -rt --include='pool_llama_*' --exclude='*' "$H/trajectory/pool/" manual/trajectory/pool/
rsync -rt --exclude=.gpu.lock "$H/logs/" manual/logs/
if ssh runpod-p1p2 test -d /workspace/llama_manual/runs; then rsync -rt "${EX[@]}" "$H/runs/" manual/runs/; fi
cd manual/trajectory/pool
python3 - <<'PY'
import hashlib, json, pathlib
m = json.load(open("pool_llama_manifest.json"))
bad = [n for n, h in m["sha256"].items() if hashlib.sha256(pathlib.Path(n).read_bytes()).hexdigest() != h]
if bad:
    raise SystemExit(f"SHA lệch: {bad}")
print(f"SHA OK | {m['raw']}/{m['raw_expected']} lời giải, {m['verified']} đúng, {m['eligible_problems']} bài")
PY
echo "PULL DONE"
