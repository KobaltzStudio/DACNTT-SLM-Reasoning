#!/usr/bin/env python3
"""
Raw Llama output -> verified pool, token table and manifest. CPU only, can be re-run.

A row is kept when it is valid under answer_utils, passes schema v2 and fits training.max_seq_len under the
Student tokenizer (train_round.py refuses longer examples). Every other row goes to pool_llama_excluded.jsonl.
"""
import collections
import json
import subprocess
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

sys.path.insert(0, str(Path(__file__).resolve().parent))
from answer_utils import evaluate_output  # noqa: E402
from build_pool_verified import FIELDS  # noqa: E402
from student_common import (  # noqa: E402
    MANUAL_DIR, TEACHER_NAME, encode_example, load_config, load_pool, load_tokenizer, read_jsonl, sha256_file, write_json,
)

POOL = MANUAL_DIR / "trajectory" / "pool"
RAW, CAPS = POOL / "pool_llama_teacher_raw.jsonl", POOL / "pool_llama_capability_predictions.jsonl"
OUT, EXCLUDED = POOL / "pool_llama_verified.jsonl", POOL / "pool_llama_excluded.jsonl"
MIN_PROBLEMS = 1000  # config budget.pool_requirement


def main():
    cfg = load_config()
    scripts = MANUAL_DIR / "scripts"
    subprocess.run([sys.executable, scripts / "extract_capabilities_rule_based.py", RAW, CAPS, "--source", "raw",
                    "--rules", MANUAL_DIR / "config" / "capability_rules_v2.json"], check=True)
    raw = read_jsonl(RAW)
    if len({r["trajectory_id"] for r in raw}) != len(raw):
        raise SystemExit("duplicate trajectory_id in the raw file")
    if any(not r["teacher_model"].endswith(TEACHER_NAME) for r in raw):
        raise SystemExit("raw file has another Teacher")
    expected = len(read_jsonl(POOL / "pool_input.jsonl")) * cfg["teacher"]["K"]
    caps = {p["trajectory_id"]: p["capabilities_predicted"] for p in read_jsonl(CAPS)}
    schema = json.loads((MANUAL_DIR / "schemas" / "teacher_trajectory_schema_v2.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    tok = load_tokenizer(cfg["student"]["model"], cfg["student"]["revision"])

    verified, excluded = [], []
    for r in raw:
        reason = evaluate_output(r["raw_generation"], r["ground_truth"])
        if reason == "valid":
            row = {**r, "capabilities": caps.get(r["trajectory_id"], [])}
            row["metadata"] = {**r["metadata"], "capability_extractor": "rules_v2/raw_generation"}
            row = {k: row[k] for k in FIELDS}
            if any(validator.iter_errors(row)):
                reason = "schema"
            elif len(encode_example(tok, r["question"], r["raw_generation"])["input_ids"]) > cfg["training"]["max_seq_len"]:
                reason = "too_long"
            else:
                verified.append(row)
                continue
        excluded.append({"trajectory_id": r["trajectory_id"], "problem_id": r["problem_id"], "reason": reason})
    for path, rows in ((OUT, verified), (EXCLUDED, excluded)):
        path.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows), encoding="utf-8")
    load_pool(OUT)  # Teacher, status and D_dev/D_test leakage checks
    subprocess.run([sys.executable, scripts / "build_pool_tokens.py"], check=True)

    tokens = [r["response_tokens"] for r in read_jsonl(POOL / "pool_llama_tokens.jsonl")]
    problems = {r["problem_id"] for r in verified}
    reasons = dict(collections.Counter(e["reason"] for e in excluded))
    complete = len(raw) == expected
    write_json(POOL / "pool_llama_manifest.json", {
        "complete": complete, "raw": len(raw), "raw_expected": expected, "verified": len(verified),
        "eligible_problems": len(problems), "excluded_by_reason": reasons,
        "mean_response_tokens": round(sum(tokens) / max(1, len(tokens)), 2),
        "sha256": {p.name: sha256_file(p) for p in (RAW, CAPS, OUT, EXCLUDED, POOL / "pool_llama_tokens.jsonl")},
    })
    print(f"\nRAW       {len(raw)}/{expected}")
    print(f"VALID     {len(verified)} ({len(verified) / len(raw):.1%})      | Qwen: 4353 (79.1%)")
    print(f"PROBLEMS  {len(problems)} (need >= {MIN_PROBLEMS})  | Qwen: 1032")
    print(f"MEAN LEN  {sum(tokens) / max(1, len(tokens)):.1f} tokens       | Qwen: 245.8")
    print(f"EXCLUDED  {reasons}")
    if complete and len(problems) < MIN_PROBLEMS:
        print("WARNING: fewer than 1000 problems have a correct solution. Do not train yet.")


if __name__ == "__main__":
    main()
