#!/usr/bin/env bash
# Huấn luyện Student trên kho Llama, chỉ đánh giá D_dev. Chạy lại cùng lệnh thì làm tiếp từ bước dở.
#   bash scripts/huan_luyen.sh 13 B0             chỉ S0: điểm ban đầu và NLL của kho Llama
#   bash scripts/huan_luyen.sh 13                B5 B4 B2 B3 với seed 13
#   bash scripts/huan_luyen.sh 13 B5 B2          chỉ một số phương pháp
# Log: logs/huan_luyen_seed<SEED>.log   Trạng thái: logs/huan_luyen_seed<SEED>.status
MANUAL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$MANUAL_DIR" || exit 1
mkdir -p logs
SEED="${1:?Dùng: $0 SEED [PHƯƠNG PHÁP ...]}"; shift
[ "$#" -gt 0 ] && METHODS=("$@") || METHODS=(B5 B4 B2 B3)
ST="logs/huan_luyen_seed$SEED.status"; NOW=setup
exec 9>logs/.gpu.lock; flock -n 9 || { echo "Đang có việc khác chạy trên pod" >&2; exit 3; }
exec > >(tee -a "logs/huan_luyen_seed$SEED.log") 2>&1
echo "RUNNING $(date -Is)" > "$ST"
trap 'rc=$?; [ $rc -eq 0 ] && s=DONE || s="FAILED(exit $rc) tại $NOW"; echo "$s ${METHODS[*]} $(date -Is)" > "$ST"; echo "=== $s"' EXIT
source scripts/setup_pod.sh || exit 1
set -euo pipefail
python - <<'PY'
import json
m = json.load(open("trajectory/pool/pool_llama_manifest.json"))
if not m["complete"] or m["eligible_problems"] < 1000:
    raise SystemExit(f"Kho Llama chưa dùng được: {m['raw']}/{m['raw_expected']} lời giải, {m['eligible_problems']} bài")
PY
for NOW in B0 "${METHODS[@]}"; do
    echo "--- $NOW seed $SEED | $(date -Is)"
    python scripts/run_experiment.py --method "$NOW" --seed "$SEED" --runs-dir runs/llama
done
python scripts/nll_spread.py runs/llama/S0/nll.jsonl
python scripts/bang_ket_qua.py runs/llama
