# -*- coding: utf-8 -*-
"""Frozen-model holdout validation on unseen GSM8K_zh test questions.
No fitting, no API calls without --execute; annotations frozen before calls.
"""
import argparse
import csv
import hashlib
import json
import math
import os
import random
import re
import statistics
import time
import urllib.error
import urllib.request
import unicodedata
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

DATA_SOURCE = "meta-math/GSM8K_zh (repository copy)"
OLD_BANKS = (Path("07_rdag/D_B复核表_60题_已填.csv"), Path("04_templates/题库_候选60题.csv"))
HISTORICAL_UIDS = {7634, 7768}  # both versions of P052
DATA_COUNT = 1319
MODEL = "deepseek-flash"
DEFAULT_BASE_URL = "https://api.deepseek.com/v1"
SYSTEM_PROMPT = "你是一名严谨的数学解题助手。请一步一步推理，最后单独一行输出「答案：<数值>」。"
TEMPERATURE = 0.0
MAX_TOKENS = 2048
OUT_DIR = Path("06_results/gsm8k_zh_holdout")
DEFAULT_SAMPLE = OUT_DIR / "sample_200_seed20261208.csv"
DEFAULT_DATA = Path("02_datasets/gsm8k_zh/GSM8K_zh.json")

# Frozen coefficients from the project's 59-question same-batch primary analysis.
# Each model is ln(T_hat) = intercept + sum(beta_j * ln(x_j)).
# These are rounded report coefficients; they are not re-estimated on GSM8K.
MODEL_SPECS = {
    "M0": (5.250, {}),
    "M1": (4.506, {"N_actual": 0.531}),
    "M2": (4.477, {"D_actual": 0.593, "B": 0.225}),
    "M3": (1.815, {"L": 0.779}),
    "M4": (2.895, {"N_actual": 0.393, "L": 0.409}),
    "M5": (1.508, {"D_actual": 0.578, "B": 0.0004, "L": 0.710}),
    "M6": (1.613, {"N_actual": 0.291, "D_actual": 0.333, "B": -0.153, "L": 0.676}),
    "M7": (1.662, {"D_actual": 0.535, "N_actual": 0.048, "L": 0.670}),
    "M8": (1.506, {"D_actual": 0.579, "L": 0.711}),
}
MODEL_M8_ONLY = ("M0", "M3", "M8")

GOLD_RE = re.compile(r"####\s*(-?\d[\d,]*(?:\.\d+)?)")
ANSWER_RES = [
    re.compile(r"(?:答案|answer|final answer)\s*[:：=]\s*\$?\s*(-?\d[\d,]*(?:\.\d+)?)", re.I),
    re.compile(r"####\s*\$?\s*(-?\d[\d,]*(?:\.\d+)?)"),
    re.compile(r"\\boxed\{\s*\$?\s*(-?\d[\d,]*(?:\.\d+)?)\s*\}"),
]


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    return sha256_bytes(path.read_bytes())


def resolve(root, value, default):
    p = Path(value) if value else default
    return p if p.is_absolute() else root / p


def read_csv(path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv_new(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def extract_decimal(text):
    if text is None:
        return None
    cleaned = str(text).replace(",", "").replace("$", "").strip()
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def gold_answer(answer_text):
    match = GOLD_RE.search(answer_text or "")
    if not match:
        raise ValueError("Could not extract GSM8K gold answer after ####")
    value = extract_decimal(match.group(1))
    if value is None:
        raise ValueError("GSM8K gold answer is not a simple numeric value")
    return value


def model_answer(text):
    matches = []
    for pattern in ANSWER_RES:
        matches.extend(pattern.findall(text or ""))
    if not matches:
        return None
    values = [extract_decimal(m) for m in matches]
    return values[-1] if values and all(v == values[-1] for v in values) else None


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold()
                   if c.isalnum())

def load_dataset(root, dataset_path):
    raw = dataset_path.read_bytes()
    data = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(data, list):
        raise SystemExit("Expected the project's original GSM8K_zh JSON array.")
    test = {i: d for i, d in enumerate(data) if d.get("split") == "test"}
    if len(test) != DATA_COUNT:
        raise SystemExit(f"Expected 1319 GSM8K test rows; found {len(test)}")
    excluded = set(HISTORICAL_UIDS)
    old_text = set()
    for bank in OLD_BANKS:
        rows = read_csv(root / bank)
        if len(rows) != 60:
            raise SystemExit(f"Expected 60 historical questions in {bank}")
        for row in rows:
            uid = int(row["uid"])
            if uid not in test:
                raise SystemExit(f"Historical UID {uid} missing from test split")
            question = row["题目文本"]
            old_text.add(normalize(question))
            # UID is the original JSON array index (see build_pool.py).
            # Verify its reference answer; manually corrected translations may differ.
            answer = row.get("参考答案") or row.get("answer_only")
            if extract_decimal(answer) != gold_answer(test[uid]["answer"]):
                raise SystemExit(f"Historical UID/gold mismatch: {uid}; audit dataset version")
            excluded.add(uid)
    if not excluded <= set(test):
        raise SystemExit("P052 historical UID missing: audit dataset version.")
    # Exclude exact normalized duplicates of any old question in either language.
    old_zh = old_text | {normalize(test[i]["question_zh"]) for i in excluded}
    old_en = {normalize(test[i]["question"]) for i in excluded}
    eligible = {}
    seen_zh, seen_en = set(), set()
    for uid, item in test.items():
        zh, en = item.get("question_zh") or "", item.get("question") or ""
        a, b = normalize(zh), normalize(en)
        if uid in excluded or not a or not b or a in old_zh or b in old_en:
            continue
        if a in seen_zh or b in seen_en:
            continue
        gold_answer(item["answer"])
        seen_zh.add(a)
        seen_en.add(b)
        eligible[uid] = item
    print(f"Test: {len(test)} | known old UIDs: {len(excluded)} | eligible: {len(eligible)}")
    return eligible, sha256_bytes(raw)


def sample_rows_for(root, dataset_path, size, seed):
    data, data_hash = load_dataset(root, dataset_path)
    if not 1 <= size <= len(data):
        raise SystemExit(f"sample-size must be between 1 and {len(data)}")
    chosen = random.Random(seed).sample(sorted(data), size)
    rows = []
    for uid in chosen:
        item = data[uid]
        answer = item["answer"]
        gold = gold_answer(answer)
        rows.append({
            "qid": f"GSM8K_zh_{uid:04d}",
            "source_index": uid,
            "question": item["question_zh"].strip(),
            "gold_solution": GOLD_RE.split(answer)[0].strip(),
            "gold_answer": str(gold),
            "D_actual": "",
            "N_actual": "",
            "B": "",
            "annotator": "",
            "annotation_notes": "",
            "dataset_sha256": data_hash,
            "sample_seed": seed,
        })
    return rows


def prepare(args):
    root = args.root.resolve()
    dataset_path = resolve(root, args.dataset_file, DEFAULT_DATA)
    sample_path = resolve(root, args.sample_file, DEFAULT_SAMPLE)
    rows = sample_rows_for(root, dataset_path, args.sample_size, args.seed)
    write_csv_new(sample_path, rows, list(rows[0]))
    print("Sample:", sample_path, "| questions:", len(rows), "| seed:", args.seed)
    print("Before running, manually annotate D_actual, N_actual and B from the reference solution.")
    print("Only the Chinese question is sent to the API, never the reference solution.")


def check_sample_source(root, sample_rows, dataset_file=None):
    if not sample_rows:
        raise SystemExit("Sample is empty.")
    try:
        seeds = {int(r["sample_seed"]) for r in sample_rows}
    except (KeyError, ValueError):
        raise SystemExit("Missing/invalid sample_seed")
    if len(seeds) != 1:
        raise SystemExit("Mixed sample seeds")
    expected = sample_rows_for(root, resolve(root, dataset_file, DEFAULT_DATA),
                               len(sample_rows), seeds.pop())
    by_id = {r["qid"]: r for r in expected}
    if len({r["qid"] for r in sample_rows}) != len(sample_rows) or set(by_id) != {r["qid"] for r in sample_rows}:
        raise SystemExit("Sample differs from the seeded holdout. Do not substitute or delete questions.")
    for r in sample_rows:
        for k in ("source_index", "question", "gold_solution", "gold_answer", "dataset_sha256"):
            if str(r[k]) != str(by_id[r["qid"]][k]):
                raise SystemExit(f"Sample source mismatch {r['qid']}: {k}")
    return True


def positive_int(row, key, required=True):
    value = str(row.get(key, "")).strip()
    if not value:
        if required:
            raise ValueError("Missing " + key + " for " + row.get("qid", "unknown"))
        return None
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise ValueError("Non-numeric " + key + " for " + row.get("qid", "unknown"))
    if number != number.to_integral_value() or number <= 0:
        raise ValueError(key + " must be a positive integer for " + row.get("qid", "unknown"))
    return int(number)


def validate_annotations(rows, m8_only=False):
    if not rows:
        raise SystemExit("Annotation sample is empty.")
    qids = [r.get("qid", "") for r in rows]
    if len(qids) != len(set(qids)):
        raise SystemExit("Duplicate qid in annotation CSV.")
    warnings = []
    for row in rows:
        d = positive_int(row, "D_actual", True)
        n = positive_int(row, "N_actual", not m8_only)
        b = positive_int(row, "B", not m8_only)
        if n is not None and n < d:
            raise SystemExit("N_actual < D_actual for " + row["qid"] + "; review DAG annotation.")
        if n is not None and b is not None and n < d + b - 1:
            warnings.append(row["qid"] + ": N < D+B-1; review the project's width/DAG convention.")
    if warnings:
        print("Annotation consistency warnings (review; not automatically changed):")
        for warning in warnings:
            print("  -", warning)
    print("Annotation check passed:", len(rows), "questions; M8-only:", m8_only)
    return warnings


def validate_command(args):
    root = args.root.resolve()
    sample_path = resolve(root, args.sample_file, DEFAULT_SAMPLE)
    if not sample_path.is_file():
        raise SystemExit("Sample file not found. Run the prepare command first.")
    rows = read_csv(sample_path)
    check_sample_source(root, rows, args.dataset_file)
    warnings = validate_annotations(rows, args.m8_only)
    if not args.m8_only:
        print("All nine frozen models can be evaluated where their variables are present.")
    else:
        print("Only M0, M3 and M8 will be evaluated; N and B are not required.")
    print("Warnings:", len(warnings))


def run(args):
    root = args.root.resolve()
    sample_path = resolve(root, args.sample_file, DEFAULT_SAMPLE)
    if not sample_path.is_file():
        raise SystemExit("Sample file not found. Run prepare first.")
    rows = read_csv(sample_path)
    check_sample_source(root, rows, args.dataset_file)
    validate_annotations(rows, args.m8_only)
    if args.repeats < 1:
        raise SystemExit("repeats must be >= 1")
    key = os.environ.get("LLM_API_KEY")
    if args.execute and not key:
        raise SystemExit("LLM_API_KEY is missing. Set it in this terminal; never put it in Git or chat.")
    base = os.environ.get("LLM_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    output_default = OUT_DIR / ("gsm8k_deepseek_flash_test" + str(len(rows)) + "_rep" + str(args.repeats) + ".jsonl")
    output_path = resolve(root, args.output, output_default)

    schedule = [(row, rep) for row in rows for rep in range(1, args.repeats + 1)]
    random.Random(args.seed).shuffle(schedule)
    plan = []
    for row, rep in schedule:
        payload = {
            "model": MODEL,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": row["question"]},
            ],
            "temperature": TEMPERATURE,
            "max_tokens": MAX_TOKENS,
        }
        payload_hash = sha256_bytes(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8"))
        plan.append({"qid": row["qid"], "rep": rep, "payload": payload, "payload_sha256": payload_hash})
    config = {
        "dataset_sha256": rows[0].get("dataset_sha256", ""),
        "dataset_source": DATA_SOURCE,
        "frozen_models_sha256": sha256_bytes(json.dumps(MODEL_SPECS, sort_keys=True).encode()),
        "sample_sha256": sha256_file(sample_path),
        "request_model": MODEL,
        "expected_response_model": MODEL,
        "endpoint": base,
        "repeats": args.repeats,
        "seed": args.seed,
        "temperature": TEMPERATURE,
        "max_tokens": MAX_TOKENS,
        "system_prompt_sha256": sha256_bytes(SYSTEM_PROMPT.encode("utf-8")),
        "m8_only": bool(args.m8_only),
        "plan_sha256": sha256_bytes(json.dumps(
            [{"qid": x["qid"], "rep": x["rep"], "payload_sha256": x["payload_sha256"]} for x in plan],
            ensure_ascii=False, sort_keys=True
        ).encode("utf-8")),
    }
    print("Request model:", MODEL, "| expected API response model:", MODEL)
    print("Questions:", len(rows), "| repeats:", args.repeats, "| planned calls:", len(plan))
    print("Output:", output_path)
    print("Plan SHA256:", config["plan_sha256"])
    if not args.execute:
        print("DRY RUN: no API request sent and no result file written. Add --execute only after reviewing the plan and budget.")
        return

    done = set()
    if output_path.exists():
        with output_path.open("r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                old = json.loads(line)
                if old.get("config") != config:
                    raise SystemExit("Existing output has a different config/sample/model. Choose a new --output path.")
                ident = (old["qid"], int(old["rep"]))
                if ident in done:
                    raise SystemExit("Duplicate existing qid/rep; audit the JSONL before resuming.")
                if old.get("response_model") != MODEL:
                    raise SystemExit("Existing batch contains a response-model mismatch; do not mix models.")
                done.add(ident)
    expected = {(x["qid"], x["rep"]) for x in plan}
    if not done <= expected:
        raise SystemExit("Existing JSONL contains calls outside this plan.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("a", encoding="utf-8") as f:
        for order, item in enumerate(plan, start=1):
            ident = (item["qid"], item["rep"])
            if ident in done:
                continue
            request = urllib.request.Request(
                base + "/chat/completions",
                data=json.dumps(item["payload"], ensure_ascii=False).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": "Bearer " + key,
                    "User-Agent": "Math-Project-GSM8K-External-Validation/1.0",
                },
                method="POST",
            )
            started = time.monotonic()
            try:
                with urllib.request.urlopen(request, timeout=180) as response:
                    response_obj = json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", errors="replace")[:2000]
                raise SystemExit("API HTTP error " + str(exc.code) + ": " + body)
            except Exception as exc:
                raise SystemExit("API request failed; inspect remote billing/status before resuming: " + repr(exc))

            choices = response_obj.get("choices") or [{}]
            choice = choices[0]
            message = choice.get("message") or {}
            output_text = message.get("content") or ""
            usage = response_obj.get("usage") or {}
            response_model = response_obj.get("model")
            parsed = model_answer(output_text)
            expected_answer = extract_decimal(next(r["gold_answer"] for r in rows if r["qid"] == item["qid"]))
            correct = None if parsed is None else abs(parsed - expected_answer) <= Decimal("0.000000001")
            record = {
                "qid": item["qid"],
                "rep": item["rep"],
                "order": order,
                "request_model": MODEL,
                "response_model": response_model,
                "payload": item["payload"],
                "payload_sha256": item["payload_sha256"],
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "total_tokens": usage.get("total_tokens"),
                "finish_reason": choice.get("finish_reason"),
                "gold_answer": str(expected_answer),
                "extracted_answer": None if parsed is None else str(parsed),
                "is_correct": correct,
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "latency_s": round(time.monotonic() - started, 3),
                "response": response_obj,
                "config": config,
            }
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
            print(order, item["qid"], "rep", item["rep"],
                  "response_model=", response_model,
                  "completion_tokens=", usage.get("completion_tokens"),
                  "correct=", correct)

            if response_model != MODEL:
                raise SystemExit("Response model differs from deepseek-flash. Record saved; stop to avoid mixing models.")
            if choice.get("finish_reason") != "stop":
                raise SystemExit("finish_reason is not stop. Record saved; inspect before continuing.")
            if any(not isinstance(usage.get(k), int) or usage[k] <= 0 for k in ("prompt_tokens", "completion_tokens", "total_tokens")) or usage["prompt_tokens"] + usage["completion_tokens"] != usage["total_tokens"]:
                raise SystemExit("Invalid token usage. Record saved; inspect before continuing.")
            if usage["completion_tokens"] <= 0:
                raise SystemExit("completion_tokens <= 0. Record saved; inspect before continuing.")
            time.sleep(max(0.0, args.pause_seconds))
    print("All planned calls completed:", output_path)


def read_jsonl(path):
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def metric_values(actual_log, pred_log):
    residuals = [a - p for a, p in zip(actual_log, pred_log)]
    rmse_log = math.sqrt(sum(x * x for x in residuals) / len(residuals))
    mae_log = sum(abs(x) for x in residuals) / len(residuals)
    bias_log = sum(residuals) / len(residuals)
    mean_y = sum(actual_log) / len(actual_log)
    sst = sum((x - mean_y) ** 2 for x in actual_log)
    sse = sum(x * x for x in residuals)
    r2 = None if sst == 0 else 1.0 - sse / sst
    actual_tokens = [math.exp(x) for x in actual_log]
    pred_tokens = [math.exp(x) for x in pred_log]
    rmse_tokens = math.sqrt(sum((a - p) ** 2 for a, p in zip(actual_tokens, pred_tokens)) / len(actual_tokens))
    mae_tokens = sum(abs(a - p) for a, p in zip(actual_tokens, pred_tokens)) / len(actual_tokens)
    return {
        "n": len(actual_log),
        "log_RMSE": rmse_log,
        "log_MAE": mae_log,
        "log_bias_actual_minus_pred": bias_log,
        "external_R2_log": r2,
        "direct_exp_RMSE_tokens": rmse_tokens,
        "direct_exp_MAE_tokens": mae_tokens,
        "actual_total_tokens": sum(actual_tokens),
        "pred_total_tokens": sum(pred_tokens),
        "total_relative_error": sum(pred_tokens) / sum(actual_tokens) - 1,
    }


def analyze(args):
    root = args.root.resolve()
    sample_path = resolve(root, args.sample_file, DEFAULT_SAMPLE)
    input_default = OUT_DIR / "gsm8k_deepseek_flash_test200_rep3.jsonl"
    input_path = resolve(root, args.input, input_default)
    output_dir = resolve(root, args.output_dir, OUT_DIR)
    if not sample_path.is_file() or not input_path.is_file():
        raise SystemExit("Sample CSV or result JSONL missing. Run prepare, annotate, then run --execute.")
    sample_rows = read_csv(sample_path)
    check_sample_source(root, sample_rows, args.dataset_file)
    result_rows = read_jsonl(input_path)
    if not result_rows:
        raise SystemExit("Result JSONL is empty.")
    config = result_rows[0].get("config") or {}
    if config.get("sample_sha256") != sha256_file(sample_path):
        raise SystemExit("Annotation CSV changed after API calls. Use the exact frozen CSV used for the run.")
    if config.get("request_model") != MODEL or config.get("expected_response_model") != MODEL:
        raise SystemExit("This analysis expects the frozen deepseek-flash model.")
    if config.get("frozen_models_sha256") != sha256_bytes(json.dumps(MODEL_SPECS, sort_keys=True).encode()):
        raise SystemExit("Frozen model coefficients differ from run configuration.")
    repeats = int(config.get("repeats", 0))
    if repeats < 1:
        raise SystemExit("Invalid repeats in batch config.")
    validate_annotations(sample_rows, bool(config.get("m8_only")))

    by_qid = {}
    for r in result_rows:
        if r.get("config") != config:
            raise SystemExit("Mixed run configurations in JSONL.")
        if r.get("response_model") != MODEL:
            raise SystemExit("Mixed or unexpected response model in JSONL.")
        sample = next((s for s in sample_rows if s["qid"] == r["qid"]), None)
        if sample is None:
            raise SystemExit("Unexpected qid in result.")
        expected_payload = {"model": MODEL, "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": sample["question"]}], "temperature": TEMPERATURE, "max_tokens": MAX_TOKENS}
        if r.get("payload") != expected_payload or r.get("payload_sha256") != sha256_bytes(json.dumps(expected_payload, ensure_ascii=False, sort_keys=True).encode()):
            raise SystemExit("Payload mismatch: " + r["qid"])
        usage = r["response"].get("usage") or {}
        if any(not isinstance(usage.get(k), int) or usage[k] <= 0 or usage[k] != r.get(k) for k in ("prompt_tokens", "completion_tokens", "total_tokens")) or usage["prompt_tokens"] + usage["completion_tokens"] != usage["total_tokens"]:
            raise SystemExit("Usage mismatch: " + r["qid"])
        ident = (r["qid"], int(r["rep"]))
        if ident in {(qid, rep) for qid, items in by_qid.items() for rep, _ in items}:
            raise SystemExit("Duplicate qid/rep in JSONL.")
        by_qid.setdefault(r["qid"], []).append((int(r["rep"]), r))
    expected_qids = {r["qid"] for r in sample_rows}
    if set(by_qid) != expected_qids:
        raise SystemExit("Question set in JSONL does not match the annotation sample.")
    for qid, items in by_qid.items():
        reps_seen = sorted(rep for rep, _ in items)
        if reps_seen != list(range(1, repeats + 1)):
            raise SystemExit("Missing/extra repetitions for " + qid + ": " + str(reps_seen))
        for _, r in items:
            if r.get("finish_reason") != "stop":
                raise SystemExit("Non-stop completion in " + qid)
            if not isinstance(r.get("prompt_tokens"), int) or not isinstance(r.get("completion_tokens"), int):
                raise SystemExit("Missing token usage in " + qid)

    predictions = []
    for row in sample_rows:
        qid = row["qid"]
        calls = [r for _, r in sorted(by_qid[qid], key=lambda x: x[0])]
        prompt_values = [int(r["prompt_tokens"]) for r in calls]
        completion_values = [int(r["completion_tokens"]) for r in calls]
        if len(set(prompt_values)) > 1:
            print("WARNING: prompt_tokens varied across repeats for", qid, prompt_values)
        d = positive_int(row, "D_actual", True)
        n = positive_int(row, "N_actual", not bool(config.get("m8_only")))
        b = positive_int(row, "B", not bool(config.get("m8_only")))
        accuracy = sum(r.get("is_correct") is True for r in calls) / len(calls)
        all_correct = all(r.get("is_correct") is True for r in calls)
        predictions.append({
            "qid": qid,
            "source_index": row.get("source_index", ""),
            "D_actual": d,
            "N_actual": "" if n is None else n,
            "B": "" if b is None else b,
            "L_prompt_tokens_mean": statistics.mean(prompt_values),
            "L_prompt_tokens_all_repeats_equal": len(set(prompt_values)) == 1,
            "T_completion_tokens_mean": statistics.mean(completion_values),
            "T_completion_tokens_sd": 0.0 if len(completion_values) == 1 else statistics.stdev(completion_values),
            "correct_fraction": accuracy,
            "all_repeats_correct": all_correct,
            "gold_answer": row["gold_answer"],
            "completion_tokens_each_repeat": ";".join(str(x) for x in completion_values),
        })

    models_to_run = MODEL_M8_ONLY if config.get("m8_only") else tuple(MODEL_SPECS.keys())
    for p in predictions:
        for model_name in models_to_run:
            a, betas = MODEL_SPECS[model_name]
            value = a + sum(beta * math.log(float(p["L_prompt_tokens_mean"] if v == "L" else p[v])) for v, beta in betas.items())
            p[model_name + "_pred_tokens"] = math.exp(value)
    metric_rows = []
    for subset_name, subset in [
        ("all_questions", predictions),
        ("all_repeats_correct_only", [p for p in predictions if p["all_repeats_correct"]]),
    ]:
        if len(subset) < 2:
            continue
        actual_log = [math.log(p["T_completion_tokens_mean"]) for p in subset]
        for model_name in models_to_run:
            intercept, betas = MODEL_SPECS[model_name]
            missing = [v for v in betas if v != "L" and not all(str(p.get(v, "")).strip() for p in subset)]
            if missing:
                continue
            pred_log = []
            for p in subset:
                value = intercept
                for variable, beta in betas.items():
                    x = float(p[variable]) if variable != "L" else float(p["L_prompt_tokens_mean"])
                    if x <= 0:
                        raise SystemExit("Non-positive predictor " + variable + " for " + p["qid"])
                    value += beta * math.log(x)
                pred_log.append(value)
            result = metric_values(actual_log, pred_log)
            metric_rows.append({"subset": subset_name, "model": model_name, **result})

    if not metric_rows:
        raise SystemExit("No metrics calculated; check annotation columns.")
    # The original geometric point predictions are not smearing-corrected mean estimates.
    # Batch totals are therefore exploratory, not calibrated budgets.
    output_dir.mkdir(parents=True, exist_ok=True)
    pred_fields = list(predictions[0].keys())
    pred_path = output_dir / "gsm8k_external_predictions.csv"
    metric_path = output_dir / "gsm8k_external_metrics.csv"
    report_path = output_dir / "gsm8k_external_validation_report.md"
    write_csv_new(pred_path, predictions, pred_fields)
    metric_fields = list(metric_rows[0].keys())
    write_csv_new(metric_path, metric_rows, metric_fields)

    total_calls = len(result_rows)
    parsed = [r for r in result_rows if r.get("is_correct") is not None]
    correct = [r for r in parsed if r.get("is_correct") is True]
    unparsed = total_calls - len(parsed)
    question_accuracy = sum(p["correct_fraction"] for p in predictions) / len(predictions)
    all_repeat_correct = sum(p["all_repeats_correct"] for p in predictions)
    response_models = sorted({str(r.get("response_model")) for r in result_rows})
    lines = [
        "# GSM8K 外部验证报告",
        "",
        "## 实验配置",
        "",
        "- 数据集：仓库 GSM8K_zh test split（未参与原实验的同源保留题）；抽样数：" + str(len(sample_rows)) + "；官方 test split 共 1,319 题。",
        "- 数据集 SHA256：" + str(config.get("dataset_sha256")),
        "- 抽样种子：" + str(sample_rows[0].get("sample_seed")) + "；调用顺序种子：" + str(config.get("seed")),
        "- 请求模型：" + str(config.get("request_model")),
        "- API 返回模型：" + ", ".join(response_models),
        "- 重复次数：" + str(repeats) + "；实际调用数：" + str(total_calls),
        "- Temperature：" + str(config.get("temperature")) + "；max_tokens：" + str(config.get("max_tokens")),
        "- 系统提示词与原项目一致；题面为 GSM8K_zh 简体中文。",
        "- 模型系数：全部冻结自项目59题同批次主分析；本脚本未重新拟合任何参数。",
        "",
        "## 正确率与数据质量",
        "",
        "- 可解析答案：" + str(len(parsed)) + "/" + str(total_calls),
        "- 可解析答案中的正确数：" + str(len(correct)) + "/" + str(len(parsed)) if parsed else "- 可解析答案中的正确数：无",
        "- 无法自动解析答案：" + str(unparsed),
        "- 按调用计正确率（正确/全部调用）：" + format(len(correct) / total_calls, ".4f"),
        "- 题级平均正确重复比例：" + format(question_accuracy, ".4f"),
        "- 所有重复均正确的题目数：" + str(all_repeat_correct) + "/" + str(len(predictions)),
        "",
        "## 冻结模型外部预测表现",
        "",
        "所有误差均在题级平均 completion_tokens 上计算；log 指标在自然对数尺度。external_R2_log 可能为负。Token 尺度指标使用直接指数反变换，未作 Duan smearing 校正。",
        "",
        "| 子集 | 模型 | n | Log RMSE | Log MAE | Log Bias | External R²(log) | Token RMSE* | Token MAE* |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for m in metric_rows:
        r2 = "NA" if m["external_R2_log"] is None else format(m["external_R2_log"], ".4f")
        lines.append(
            "| " + m["subset"] + " | " + m["model"] + " | " + str(m["n"])
            + " | " + format(m["log_RMSE"], ".4f")
            + " | " + format(m["log_MAE"], ".4f")
            + " | " + format(m["log_bias_actual_minus_pred"], ".4f")
            + " | " + r2
            + " | " + format(m["direct_exp_RMSE_tokens"], ".2f")
            + " | " + format(m["direct_exp_MAE_tokens"], ".2f") + " |"
        )
    lines += [
        "",
        "*Token 尺度指标为直接指数反变换误差，不是经过偏差校正的条件均值预测误差。",
        "",
        "## 解释限制",
        "",
        "1. 这是同源独立新题的冻结系数检验（holdout），并非跨数据集验证；没有重新拟合系数。若要调整参数，必须另设训练集并保留新的独立测试集。",
        "2. L 使用 API 返回的 prompt_tokens。该值在调用后获得，因此本实验验证的是基于实际输入 Token 数的外部预测关系，尚不是完全调用前的部署预测。要证明调用前可用，需要另行验证本地 tokenizer 对 deepseek-flash 的计数精度。",
        "3. D_actual、N_actual、B 必须由标注者按照项目既有 DAG 代码本人工标注；不得用模型输出的解题步骤数直接替代，也不得根据 Token 结果反向调整标注。",
        "4. 原始真实题也来自 GSM8K_zh。已排除历史60题、P052两个UID及已知标准化文本重复；仍不能保证不存在语义近重复。不得声称跨数据源或跨模型泛化。",
        "5. API 返回模型必须为 deepseek-flash。若返回字段不一致，脚本会停止，防止混合不同模型。",
        "6. 正确率必须与 Token 预测误差一起报告。错误或截断回答可能导致异常短输出。",
        "",
        "## 输出文件",
        "",
        "- " + pred_path.name + "：逐题预测与实际消耗。",
        "- " + metric_path.name + "：模型留出验证指标（含总量相对偏差，未做均值校正）。",
        "- " + report_path.name + "：本报告。",
        "",
        "## 数据集引用",
        "",
        "Cobbe, K. et al. (2021). Training Verifiers to Solve Math Word Problems. arXiv:2110.14168.",
        "官方数据仓库：https://github.com/openai/grade-school-math",
        "",
    ]
    with report_path.open("x", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("Analysis complete.")
    print("Calls:", total_calls, "| correct:", len(correct), "| unparsed:", unparsed)
    print("Predictions:", pred_path)
    print("Metrics:", metric_path)
    print("Report:", report_path)
    print("No model coefficients were refitted.")


def main():
    parser = argparse.ArgumentParser(description="GSM8K frozen-model external validation")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("prepare", help="Sample unseen Chinese test questions from the existing repository dataset")
    p.add_argument("--root", type=Path, default=Path.cwd())
    p.add_argument("--dataset-file", type=Path, default=None)
    p.add_argument("--sample-file", type=Path, default=None)
    p.add_argument("--sample-size", type=int, default=200)
    p.add_argument("--seed", type=int, default=20261208)
    p.set_defaults(func=prepare)

    p = sub.add_parser("validate", help="Check manual DAG annotations")
    p.add_argument("--root", type=Path, default=Path.cwd())
    p.add_argument("--dataset-file", type=Path, default=None)
    p.add_argument("--sample-file", type=Path, default=None)
    p.add_argument("--m8-only", action="store_true")
    p.set_defaults(func=validate_command)

    p = sub.add_parser("run", help="Run DeepSeek Flash; paid API calls require --execute")
    p.add_argument("--root", type=Path, default=Path.cwd())
    p.add_argument("--dataset-file", type=Path, default=None)
    p.add_argument("--sample-file", type=Path, default=None)
    p.add_argument("--output", type=Path, default=None)
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--seed", type=int, default=20261208)
    p.add_argument("--pause-seconds", type=float, default=0.15)
    p.add_argument("--m8-only", action="store_true")
    p.add_argument("--execute", action="store_true")
    p.set_defaults(func=run)

    p = sub.add_parser("analyze", help="Evaluate frozen models on completed GSM8K calls")
    p.add_argument("--root", type=Path, default=Path.cwd())
    p.add_argument("--dataset-file", type=Path, default=None)
    p.add_argument("--sample-file", type=Path, default=None)
    p.add_argument("--input", type=Path, default=None)
    p.add_argument("--output-dir", type=Path, default=None)
    p.set_defaults(func=analyze)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
