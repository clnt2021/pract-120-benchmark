#!/usr/bin/env python3
"""Independent structural verification for the PRACT-120 publication package."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEXT_SUFFIXES = {".md", ".txt", ".json", ".jsonl", ".csv", ".py", ".cff", ".mdc"}
FORBIDDEN_BRAND = "q" + "utra"


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run_tool(path: Path, *args: str) -> tuple[int, str]:
    result = subprocess.run([sys.executable, str(path), *args], cwd=path.parent, text=True, capture_output=True)
    return result.returncode, (result.stdout + result.stderr).strip()


def main() -> int:
    errors: list[str] = []
    details: dict[str, object] = {}

    runner_code, runner_output = run_tool(ROOT / "01_RUNNER" / "tools" / "pract.py", "check-package")
    evaluator_code, evaluator_output = run_tool(ROOT / "02_EVALUATOR" / "tools" / "validate_evaluator.py")
    details["runner_validator"] = runner_output
    details["evaluator_validator"] = evaluator_output
    if runner_code:
        errors.append("runner validator failed")
    if evaluator_code:
        errors.append("evaluator validator failed")

    tasks = json.loads((ROOT / "01_RUNNER" / "tasks" / "tasks.json").read_text(encoding="utf-8"))
    gold = json.loads((ROOT / "02_EVALUATOR" / "gold_120.json").read_text(encoding="utf-8"))
    corrections = json.loads((ROOT / "02_EVALUATOR" / "GOLD_CORRECTIONS.json").read_text(encoding="utf-8"))
    task_ids = {task["id"] for task in tasks}
    gold_ids = {item["id"] for item in gold}
    if task_ids != gold_ids:
        errors.append("task/gold ID sets differ")
    if len(list((ROOT / "01_RUNNER" / "kits").glob("[WRDXC][0-9][0-9][0-9]"))) != 120:
        errors.append("kit count is not 120")

    old_brand_paths = []
    old_brand_content = []
    result_artifacts = []
    office_errors = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT).as_posix()
        if FORBIDDEN_BRAND in rel.casefold():
            old_brand_paths.append(rel)
        if path.suffix.casefold() in TEXT_SUFFIXES:
            text = path.read_text(encoding="utf-8", errors="ignore")
            if FORBIDDEN_BRAND in text.casefold():
                old_brand_content.append(rel)
        name = path.name.casefold()
        if name in {"answer.md", "transcript.md", "run.json"} or name.startswith("approved_review_scores"):
            result_artifacts.append(rel)
        if path.suffix.casefold() in {".docx", ".xlsx"}:
            try:
                with zipfile.ZipFile(path) as archive:
                    if archive.testzip() is not None:
                        office_errors.append(rel)
            except Exception:
                office_errors.append(rel)

    if old_brand_paths or old_brand_content:
        errors.append("old brand remains in release")
    if result_artifacts:
        errors.append("prior-run-like artifacts found")
    if office_errors:
        errors.append("invalid Office container found")

    details.update({
        "task_count": len(tasks),
        "gold_count": len(gold),
        "gold_corrections": corrections.get("correction_count"),
        "corpus_pdf_count": len(list((ROOT / "01_RUNNER" / "assets" / "rag_corpus").glob("*.pdf"))),
        "word_input_count": len(list((ROOT / "01_RUNNER" / "assets" / "word").glob("*.docx"))),
        "excel_input_count": len(list((ROOT / "01_RUNNER" / "assets" / "excel").glob("*.xlsx"))),
        "cross_input_count": len(list((ROOT / "01_RUNNER" / "assets" / "cross").glob("*"))),
        "old_brand_paths": old_brand_paths,
        "old_brand_content": old_brand_content,
        "prior_run_artifacts": result_artifacts,
        "office_errors": office_errors,
        "sample_hashes": {
            "tasks": digest(ROOT / "01_RUNNER" / "tasks" / "tasks.json"),
            "gold": digest(ROOT / "02_EVALUATOR" / "gold_120.json"),
            "corpus_truth": digest(ROOT / "02_EVALUATOR" / "corpus_ground_truth.json")
        }
    })
    report = {"benchmark": "PRACT-120", "status": "PASS" if not errors else "FAIL", "errors": errors, "details": details}
    (ROOT / "QA_REPORT.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
