#!/usr/bin/env python3
"""
Generate the Llama-3.2-3B-Instruct Teacher pool with vLLM. Adapted from generate_teacher_vllm.py (Qwen).

Same problems, prompt v1, K, temperature, max_new_tokens and seed rule as the Qwen pool. What differs:
  - model, revision, top_p, top_k and repetition_penalty come from config "teacher";
  - stop tokens are Llama's (<|eot_id|>, <|eom_id|>, <|end_of_text|>);
  - the chat template inserts today's date unless date_string is given, so the date is fixed;
  - prompts are sent as token ids: the template already has <|begin_of_text|>, and vLLM would add a second one;
  - trajectory ids are traj_101..traj_105, so they never collide with the Qwen ids traj_001..traj_005.

Resumable: trajectory_ids already in --out are skipped. No GPU needed with --dry-run.
"""
import argparse
import os
import re
import sys
import time
from pathlib import Path

os.environ.setdefault("VLLM_ENABLE_V1_MULTIPROCESSING", "0")  # deterministic scheduling; set before importing vllm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from answer_utils import evaluate_output, split_response  # noqa: E402
from student_common import (  # noqa: E402
    CONFIG_PATH, MANUAL_DIR, PROMPT_TEMPLATE, TEACHER_NAME, append_jsonl, check_prompt_template, load_config,
    read_jsonl, read_jsonl_resumable, sha256_file, write_json,
)

POOL = MANUAL_DIR / "trajectory" / "pool"
STOP_TOKENS = ("<|end_of_text|>", "<|eom_id|>", "<|eot_id|>")
ID_OFFSET = 100


def count_steps(reasoning):
    # Same rule as generate_teacher_vllm.count_steps.
    lines = [x.strip() for x in reasoning.splitlines() if x.strip()]
    numbered = [x for x in lines if re.match(r"^(?:step\s*)?\d+[.)\s]", x, re.I)]
    if numbered:
        return max(1, len(numbered))
    return max(1, len([x for x in re.split(r"(?<=[.!?])\s+", reasoning) if x.strip()]))


def prompt_ids(tok, question, date):
    text = tok.apply_chat_template([{"role": "user", "content": PROMPT_TEMPLATE.format(question=question)}],
                                   tokenize=False, add_generation_prompt=True, date_string=date)
    return tok(text, add_special_tokens=False)["input_ids"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", type=Path, default=POOL / "pool_input.jsonl")
    ap.add_argument("--out", type=Path, default=POOL / "pool_llama_teacher_raw.jsonl")
    ap.add_argument("--start-index", type=int, default=0)
    ap.add_argument("--end-index", type=int, default=1100, help="exclusive")
    ap.add_argument("--chunk-problems", type=int, default=100)
    ap.add_argument("--gpu-memory-utilization", type=float, default=0.85)
    ap.add_argument("--model", default=None, help="another copy of the same model (default: config teacher.model)")
    ap.add_argument("--revision", default=None, help="required with --model")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if bool(args.model) != bool(args.revision):
        raise SystemExit("--model and --revision go together")

    check_prompt_template()
    t = load_config()["teacher"]
    model, revision, K = args.model or t["model"], args.revision or t["revision"], t["K"]
    if not model.endswith(TEACHER_NAME):
        raise SystemExit(f"Teacher must be {TEACHER_NAME}, got {model}")

    rows = read_jsonl(args.input)
    if any(r["problem_index"] != i for i, r in enumerate(rows)):
        raise SystemExit("problem_index must equal row order")
    rows = rows[args.start_index: args.end_index]
    if not rows:
        raise SystemExit("empty index range")

    old = read_jsonl_resumable(args.out)
    if {(r["teacher_model"], r["metadata"]["teacher_revision"]) for r in old} - {(model, revision)}:
        raise SystemExit(f"{args.out} was started with another model or revision")
    done = {r["trajectory_id"] for r in old}
    requests = []
    for r in rows:
        for k in range(K):
            tid = f"{r['problem_id']}_traj_{ID_OFFSET + k + 1:03d}"
            if tid not in done:
                requests.append((r, tid, t["generation_seed_base"] + r["problem_index"] * K + k))
    total = len(rows) * K
    print(f"[gen] {model} @ {revision[:8]}: {total} trajectories, {total - len(requests)} done, "
          f"{len(requests)} to run", flush=True)
    if not requests:
        return

    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(model, revision=revision)
    stop_ids = [tok.convert_tokens_to_ids(x) for x in STOP_TOKENS]
    if None in stop_ids or len(set(stop_ids)) != len(STOP_TOKENS):
        raise SystemExit(f"unexpected Llama stop tokens: {stop_ids}")
    if args.dry_run:
        r, tid, seed = requests[0]
        ids = prompt_ids(tok, r["question"], t["chat_template_date"])
        print(f"{tid} seed={seed} stop={stop_ids} bos_count={ids.count(tok.bos_token_id)}\n{tok.decode(ids)}")
        return

    import torch
    import vllm
    from vllm import LLM, SamplingParams
    if not torch.cuda.is_bf16_supported():
        raise SystemExit("this GPU has no bf16")
    llm = LLM(model=model, revision=revision, tokenizer_revision=revision, dtype="bfloat16", max_model_len=4096,
              gpu_memory_utilization=args.gpu_memory_utilization, generation_config="vllm")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    t0, size = time.time(), args.chunk_problems * K
    for c in range(0, len(requests), size):
        chunk = requests[c: c + size]
        prompts = [{"prompt_token_ids": prompt_ids(tok, r["question"], t["chat_template_date"])} for r, _, _ in chunk]
        params = [SamplingParams(n=1, temperature=t["temperature"], top_p=t["top_p"], top_k=t["top_k"],
                                 repetition_penalty=t["repetition_penalty"], max_tokens=t["max_new_tokens"],
                                 seed=seed, stop_token_ids=stop_ids) for _, _, seed in chunk]
        n_valid = 0
        for (r, tid, seed), out in zip(chunk, llm.generate(prompts, params, use_tqdm=False), strict=True):
            o = out.outputs[0]
            raw = o.text.strip()
            reasoning, answer, _ = split_response(raw)
            status = evaluate_output(raw, r["ground_truth"])
            n_valid += status == "valid"
            append_jsonl(args.out, {
                "problem_id": r["problem_id"], "teacher_model": model, "trajectory_id": tid, "checkpoint": "ckpt_000",
                "question": r["question"], "reasoning_trace": reasoning, "answer": answer,
                "ground_truth": r["ground_truth"],
                "metadata": {
                    "num_steps": count_steps(reasoning) if reasoning else 0, "token_length": len(o.token_ids),
                    "generation_seed": seed, "temperature": t["temperature"], "top_p": t["top_p"],
                    "top_k": t["top_k"], "repetition_penalty": t["repetition_penalty"],
                    "max_new_tokens": t["max_new_tokens"], "finish_reason": o.finish_reason,
                    "verification_status": status, "problem_index": r["problem_index"], "source": r["source"],
                    "backend": f"vllm {vllm.__version__}", "teacher_revision": revision,
                },
                "raw_generation": raw,
            })
        n = min(c + size, len(requests))
        print(f"[gen] {total - len(requests) + n}/{total}  valid in block {n_valid}/{len(chunk)}  "
              f"{time.time() - t0:.0f}s", flush=True)

    write_json(args.out.with_name(f"{args.out.name}.run_{args.start_index}_{args.end_index}.json"), {
        "range": [args.start_index, args.end_index], "requests_this_run": len(requests),
        "elapsed_seconds_this_run": round(time.time() - t0, 1),
        "teacher": {**t, "model": model, "revision": revision}, "stop_token_ids": stop_ids,
        "input_sha256": sha256_file(args.input), "config_sha256": sha256_file(CONFIG_PATH),
        "environment": {"vllm": vllm.__version__, "torch": torch.__version__, "gpu": torch.cuda.get_device_name(0)},
    })


if __name__ == "__main__":
    main()
