#!/usr/bin/env python3
"""Validate PRACT-120 gold and optional expert reviews."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COMPONENT_LIMITS = {
    "correctness": 40,
    "completeness": 25,
    "instruction_following": 15,
    "evidence": 10,
    "usability": 10,
}


def band(score: int | None) -> str:
    if score is None:
        return "N/A"
    if score == 0:
        return "0"
    if score <= 24:
        return "1-24"
    if score <= 49:
        return "25-49"
    if score <= 74:
        return "50-74"
    if score <= 89:
        return "75-89"
    return "90-100"


def validate_gold() -> list[str]:
    errors: list[str] = []
    consolidated = json.loads((ROOT / "gold_120.json").read_text(encoding="utf-8"))
    if len(consolidated) != 120:
        errors.append(f"gold_120 count is {len(consolidated)}, expected 120")
    ids = [item["id"] for item in consolidated]
    if len(ids) != len(set(ids)):
        errors.append("gold task IDs are not unique")
    if Counter(item["module"] for item in consolidated) != {"research": 30, "rag": 30, "word": 25, "excel": 25, "cross": 10}:
        errors.append("gold module distribution mismatch")
    truth = json.loads((ROOT / "corpus_ground_truth.json").read_text(encoding="utf-8"))
    if len(truth) != 120:
        errors.append(f"corpus ground truth count is {len(truth)}, expected 120")
    for item in consolidated:
        gold_path = ROOT / "gold" / item["module"] / f"{item['id']}.json"
        if not gold_path.exists():
            errors.append(f"missing gold file: {item['id']}")
        if item["gold"].get("task_id") != item["id"]:
            errors.append(f"gold task ID mismatch: {item['id']}")
    return errors


def read_reviews(path: Path) -> list[dict]:
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    value = json.loads(path.read_text(encoding="utf-8"))
    return value if isinstance(value, list) else value.get("reviews", [])


def validate_reviews(path: Path) -> list[str]:
    errors: list[str] = []
    for index, review in enumerate(read_reviews(path), 1):
        label = review.get("task_id", f"row-{index}")
        if review.get("score_status") == "N/A":
            if any(value is not None for value in review.get("components", {}).values()):
                errors.append(f"{label}: N/A components must be null")
            if any(review.get(field) is not None for field in ("raw_score", "applied_cap", "final_score")):
                errors.append(f"{label}: N/A score fields must be null")
            if review.get("band") != "N/A":
                errors.append(f"{label}: N/A band mismatch")
            continue
        components = review.get("components", {})
        for name, limit in COMPONENT_LIMITS.items():
            value = components.get(name)
            if not isinstance(value, int) or not 0 <= value <= limit:
                errors.append(f"{label}: invalid component {name}={value}")
        raw = sum(components.get(name, 0) for name in COMPONENT_LIMITS)
        if review.get("raw_score") != raw:
            errors.append(f"{label}: raw score mismatch")
        cap = review.get("applied_cap")
        expected = min(raw, cap) if isinstance(cap, int) else raw
        if review.get("final_score") != expected:
            errors.append(f"{label}: final score/cap mismatch")
        if review.get("band") != band(review.get("final_score")):
            errors.append(f"{label}: band mismatch")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reviews")
    args = parser.parse_args()
    errors = validate_gold()
    if args.reviews:
        errors.extend(validate_reviews(Path(args.reviews)))
    print(json.dumps({"status": "PASS" if not errors else "FAIL", "errors": errors}, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())

