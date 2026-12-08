"""CI evaluation gate enforcing zero permission leakage and minimum retrieval/citation quality."""

import asyncio
import json
import sys
from pathlib import Path

from run_eval import EvalConfig, evaluate_config

THRESHOLDS = {
    "permission_leakage_max": 0,
    "recall_at_k_min": 0.80,
    "mrr_min": 0.65,
    "citation_doc_accuracy_min": 0.80,
    "citation_page_accuracy_min": 0.75,
    "claim_faithfulness_min": 0.80,
    "refusal_accuracy_min": 0.85,
}


async def main() -> int:
    base_dir = Path(__file__).resolve().parent
    res = await evaluate_config(
        EvalConfig("ci_baseline_hybrid_rerank_500_80", True, True, 500, 80),
        base_dir / "dataset.jsonl",
        base_dir / "sample_docs",
    )
    print("Evaluation Report:", json.dumps(res, indent=2))

    failures: list[str] = []
    if int(res["permission_leakage"]) > THRESHOLDS["permission_leakage_max"]:
        failures.append(f"permission_leakage={res['permission_leakage']} > 0")
    for metric, key in [
        ("recall_at_k", "recall_at_k_min"),
        ("mrr", "mrr_min"),
        ("citation_doc_accuracy", "citation_doc_accuracy_min"),
        ("citation_page_accuracy", "citation_page_accuracy_min"),
        ("claim_faithfulness", "claim_faithfulness_min"),
        ("refusal_accuracy", "refusal_accuracy_min"),
    ]:
        if float(res[metric]) < THRESHOLDS[key]:
            failures.append(f"{metric}={res[metric]} < {THRESHOLDS[key]}")

    if failures:
        print("CI EVALUATION GATE FAILED:", ", ".join(failures), file=sys.stderr)
        return 1
    print("CI EVALUATION GATE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
