#!/usr/bin/env python3
"""Aggregate PRACT-120 reviews into zero-inclusive and non-zero metrics."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


def read_reviews(path: Path) -> list[dict]:
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    value = json.loads(path.read_text(encoding="utf-8"))
    return value if isinstance(value, list) else value.get("reviews", [])


def mean(values: list[int]) -> float | None:
    return sum(values) / len(values) if values else None


def aggregate(group: list[dict]) -> dict:
    numeric = [row["final_score"] for row in group if row.get("score_status") == "numeric" and isinstance(row.get("final_score"), int)]
    nonzero = [score for score in numeric if score > 0]
    bands = Counter(row.get("band") for row in group if row.get("score_status") == "numeric")
    return {
        "expected_tasks": 120,
        "submitted_reviews": len(group),
        "numeric_n": len(numeric),
        "na_n": sum(row.get("score_status") == "N/A" for row in group),
        "zero_n": numeric.count(0),
        "nonzero_n": len(nonzero),
        "mean_all_numeric_including_zeros": mean(numeric),
        "mean_nonzero_only": mean(nonzero),
        "zero_share": numeric.count(0) / len(numeric) if numeric else None,
        "share_75_plus": sum(score >= 75 for score in numeric) / len(numeric) if numeric else None,
        "bands": {name: bands.get(name, 0) for name in ["90-100", "75-89", "50-74", "25-49", "1-24", "0"]},
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("reviews")
    parser.add_argument("--json-out", required=True)
    parser.add_argument("--csv-out")
    args = parser.parse_args()
    rows = read_reviews(Path(args.reviews))
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[row["product_id"]].append(row)
    result = {
        "benchmark": "PRACT-120",
        "metric_policy": {
            "primary": "mean of all numeric scores including real and proven zeros",
            "diagnostic": "mean among final_score > 0",
            "na": "excluded only with documented external test-side cause"
        },
        "products": {product: aggregate(group) for product, group in sorted(grouped.items())}
    }
    Path(args.json_out).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.csv_out:
        with Path(args.csv_out).open("w", encoding="utf-8-sig", newline="") as stream:
            fields = ["product_id", "expected_tasks", "submitted_reviews", "numeric_n", "na_n", "zero_n", "nonzero_n", "mean_all_numeric_including_zeros", "mean_nonzero_only", "zero_share", "share_75_plus"]
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for product, stats in result["products"].items():
                writer.writerow({"product_id": product, **{field: stats.get(field) for field in fields if field != "product_id"}})
    print(json.dumps({"products": len(grouped), "reviews": len(rows)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

