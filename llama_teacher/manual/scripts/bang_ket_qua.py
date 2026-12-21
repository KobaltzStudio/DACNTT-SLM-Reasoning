#!/usr/bin/env python3
"""D_dev accuracy (strict / lenient, %) of every finished checkpoint.  python scripts/bang_ket_qua.py runs/llama"""
import json
import sys
from pathlib import Path


def cell(path):
    if not path.exists():
        return "-"
    s = json.loads(path.read_text(encoding="utf-8"))
    return f"{100 * s['accuracy']:.1f} / {100 * s['lenient_accuracy']:.1f}"


def main():
    runs = Path(sys.argv[1])
    print(f"S0 (B0): {cell(runs / 'S0' / 'eval_dev.summary.json')}")
    print(f"{'run':<14}" + "".join(f"{s:>15}" for s in ("S1", "S2", "S3")))
    for d in sorted(runs.glob("*_seed*")):
        print(f"{d.name:<14}" + "".join(f"{cell(d / s / 'eval_dev.summary.json'):>15}" for s in ("S1", "S2", "S3")))


if __name__ == "__main__":
    main()
