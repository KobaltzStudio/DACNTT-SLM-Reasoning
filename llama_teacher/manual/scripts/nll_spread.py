#!/usr/bin/env python3
"""
How much of the variance of ell is inside a problem? Selection can only exploit that part. No GPU.

  python scripts/nll_spread.py runs/llama/S0/nll.jsonl
"""
import collections
import json
import statistics
import sys


def main():
    rows = [json.loads(x) for x in open(sys.argv[1], encoding="utf-8") if x.strip()]
    ell = [r["ell"] for r in rows]
    groups = collections.defaultdict(list)
    for r in rows:
        groups[r["problem_id"]].append(r["ell"])
    mean = statistics.fmean(ell)
    total = sum((x - mean) ** 2 for x in ell)
    within = sum((x - statistics.fmean(g)) ** 2 for g in groups.values() for x in g)
    q1, med, q3 = statistics.quantiles(ell, n=4, method="inclusive")
    print(f"trajectories {len(ell)}  problems {len(groups)}")
    print(f"median (ell*) {med:.4f}  sigma (IQR/1.349) {(q3 - q1) / 1.349:.4f}")
    print(f"within-problem share {within / total:.1%}  within-problem SD {(within / len(ell)) ** 0.5:.4f}")


if __name__ == "__main__":
    main()
