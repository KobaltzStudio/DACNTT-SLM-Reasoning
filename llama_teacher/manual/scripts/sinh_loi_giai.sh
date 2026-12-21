#!/usr/bin/env bash
# Sinh lời giải bằng Llama trên pod, rồi lọc thành kho. Chạy lại cùng lệnh thì làm tiếp, không sinh lại phần đã có.
#   bash scripts/sinh_loi_giai.sh thu     100 bài đầu (500 lời giải)
#   bash scripts/sinh_loi_giai.sh full    đủ 1.100 bài (5.500 lời giải)
# Log: logs/sinh_loi_giai.log   Trạng thái: logs/sinh_loi_giai.status
# Mặc định dùng bản unsloth (không cần đăng nhập). Muốn dùng bản Meta thì đặt LLAMA_MODEL và LLAMA_REVISION.
MANUAL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$MANUAL_DIR" || exit 1
mkdir -p logs
case "${1:-}" in thu) END=100 ;; full) END=1100 ;; *) echo "Dùng: $0 thu|full" >&2; exit 2 ;; esac
ST=logs/sinh_loi_giai.status
exec 9>logs/.gpu.lock; flock -n 9 || { echo "Đang có việc khác chạy trên pod" >&2; exit 3; }
exec > >(tee -a logs/sinh_loi_giai.log) 2>&1
echo "RUNNING $1 $(date -Is)" > "$ST"
trap 'rc=$?; [ $rc -eq 0 ] && s=DONE || s="FAILED(exit $rc)"; echo "$s $1 $(date -Is)" > "$ST"; echo "=== $s"' EXIT
echo "=== sinh lời giải: $1 | $(date -Is)"
source scripts/setup_pod.sh || exit 1
set -euo pipefail
EXTRA=(); [ -z "${LLAMA_MODEL:-}" ] || EXTRA=(--model "$LLAMA_MODEL" --revision "$LLAMA_REVISION")
python scripts/generate_teacher_llama.py --start-index 0 --end-index "$END" "${EXTRA[@]}"
python scripts/build_pool_llama.py
