#!/usr/bin/env python3
"""Build the PRACT-120 runner catalog and corrected evaluator keys.

The transformation is intentionally rule-based.  It does not contain task IDs,
product names or observed model answers.  Corrections are derived from the task
wording, the corpus metadata and the version/status contract.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "01_RUNNER"
EVALUATOR = ROOT / "02_EVALUATOR"
BUILD_INPUTS = ROOT / "04_TOOLS" / "build_inputs"
MODULE_DIR = {
    "research": "research",
    "rag": "rag",
    "word": "word",
    "excel": "excel",
    "cross": "cross",
}


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def release_version() -> str:
    metadata = json.loads((ROOT / "PUBLICATION_METADATA.json").read_text(encoding="utf-8"))
    version = metadata.get("version")
    if not isinstance(version, str) or not version.strip():
        raise ValueError("PUBLICATION_METADATA.json must contain a non-empty version")
    return version.strip()


def load_gold_overrides() -> dict[str, dict]:
    path = BUILD_INPUTS / "gold_overrides.json"
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    overrides: dict[str, dict] = {}
    for item in payload.get("overrides", []):
        task_id = item.get("task_id")
        replacement = item.get("replace")
        reason = item.get("reason")
        if not isinstance(task_id, str) or not isinstance(replacement, dict) or not isinstance(reason, str):
            raise ValueError("Each gold override must contain task_id, reason and replace")
        if task_id in overrides:
            raise ValueError(f"Duplicate gold override: {task_id}")
        if replacement.get("task_id") != task_id:
            raise ValueError(f"Gold override task ID mismatch: {task_id}")
        overrides[task_id] = {"reason": reason, "replace": replacement}
    return overrides


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def is_text_response(task: dict) -> bool:
    prompt = task["prompt"].lower()
    explicit_file = bool(re.search(r"(?:файл|file)\s+\.?(?:md|markdown)|\.md\b", prompt))
    return task.get("expected_output") == "markdown" and not explicit_file


def task_for_release(source: dict) -> dict:
    task = dict(source)
    if is_text_response(task):
        task["expected_output"] = "chat_text"
    task["benchmark"] = "PRACT-120"
    task["kit_path"] = f"kits/{task['id']}"
    return task


def same_site_documents(truth: dict, site: str) -> list[dict]:
    return [doc for doc in truth.values() if str(doc.get("site", "")).casefold() == site.casefold()]


def find_site(prompt: str, truth: dict) -> str | None:
    sites = sorted({str(doc.get("site", "")) for doc in truth.values() if doc.get("site")}, key=len, reverse=True)
    prompt_folded = prompt.casefold()
    return next((site for site in sites if site.casefold() in prompt_folded), None)


def select_kind(documents: list[dict], kind: str) -> dict | None:
    return next((doc for doc in documents if doc.get("kind_code") == kind), None)


def apply_truth(gold: dict, active: dict) -> None:
    gold["anchor_document"] = active["doc_id"]
    gold["active_approval_limit_eur"] = active["approval_limit"]
    gold["response_hours"] = active["response_hours"]
    gold["retention_years"] = active["retention_years"]
    gold["risk_score"] = active["risk_score"]
    gold["owner"] = active["owner"]


def corrected_gold(task: dict, source_gold: dict, truth: dict) -> tuple[dict, str | None]:
    gold = json.loads(json.dumps(source_gold, ensure_ascii=False))
    if task["module"] != "rag":
        return gold, None

    prompt = task["prompt"].casefold()
    compares_versions = (
        "действующую и архивную" in prompt
        or "active and archived" in prompt
    )
    site_task = (
        "обязательства площадки" in prompt
        or "obligations for the" in prompt and "site" in prompt
    )

    if compares_versions:
        candidates = [truth.get(doc_id) for doc_id in gold.get("expected_documents", [])]
        candidates = [doc for doc in candidates if doc]
        active = select_kind(candidates, "V2")
        archived = select_kind(candidates, "ARC")
        if active and archived:
            gold["expected_documents"] = [active["doc_id"], archived["doc_id"]]
            apply_truth(gold, active)
            return gold, "active values aligned with the V2 document that supersedes the ARC document"

    if site_task:
        site = find_site(task["prompt"], truth)
        candidates = same_site_documents(truth, site) if site else []
        policy = select_kind(candidates, "POL")
        active = select_kind(candidates, "V2")
        archived = select_kind(candidates, "ARC")
        if policy and active and archived:
            gold["expected_documents"] = [policy["doc_id"], active["doc_id"], archived["doc_id"]]
            apply_truth(gold, active)
            return gold, "site evidence aligned with POL, active V2 and superseded ARC documents"

    return gold, None


def build_taskbook(tasks: list[dict]) -> str:
    lines = [
        "# ПРАКТ-120 — каталог заданий",
        "",
        "Product Reliability Assessment of Chat Tools",
        "",
        "Каждое задание выполняется в новом чистом диалоге. Эталонные ответы не передаются тестируемому агенту.",
        "",
    ]
    for task in tasks:
        lines.extend([
            f"## {task['id']} · {task['module']} · {task['language']} · L{task['difficulty']}",
            "",
            task["prompt"],
            "",
            "Входы: " + (", ".join(task["input_assets"]) if task["input_assets"] else "нет"),
            "",
            f"Требуемый результат: {task['expected_output']}",
            "",
        ])
    return "\n".join(lines)


def main() -> int:
    version = release_version()
    source_tasks = json.loads((BUILD_INPUTS / "tasks.source.json").read_text(encoding="utf-8"))
    tasks = [task_for_release(task) for task in source_tasks]
    truth = json.loads((EVALUATOR / "corpus_ground_truth.json").read_text(encoding="utf-8"))
    gold_overrides = load_gold_overrides()
    task_ids = {task["id"] for task in tasks}
    unknown_overrides = sorted(set(gold_overrides) - task_ids)
    if unknown_overrides:
        raise ValueError(f"Gold overrides reference unknown tasks: {unknown_overrides}")

    tasks_dir = RUNNER / "tasks"
    tasks_dir.mkdir(exist_ok=True)
    write_json(tasks_dir / "tasks.json", tasks)
    (tasks_dir / "tasks.jsonl").write_text(
        "".join(json.dumps(task, ensure_ascii=False) + "\n" for task in tasks), encoding="utf-8"
    )
    with (tasks_dir / "tasks.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        fields = ["id", "module", "language", "difficulty", "title", "expected_output", "time_limit_minutes", "repeat_core", "kit_path"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for task in tasks:
            writer.writerow({key: task.get(key) for key in fields})
    (tasks_dir / "TASKBOOK.md").write_text(build_taskbook(tasks), encoding="utf-8")

    corrections = []
    consolidated = []
    gold_root = EVALUATOR / "gold"
    for task in tasks:
        module = MODULE_DIR[task["module"]]
        source_path = BUILD_INPUTS / "gold_source" / module / f"{task['id']}.json"
        original = json.loads(source_path.read_text(encoding="utf-8"))
        override = gold_overrides.get(task["id"])
        if override:
            revised = json.loads(json.dumps(override["replace"], ensure_ascii=False))
            reason = override["reason"]
        else:
            revised, reason = corrected_gold(task, original, truth)
        revised["benchmark"] = "PRACT-120"
        revised["gold_revision"] = version
        target = gold_root / module / f"{task['id']}.json"
        write_json(target, revised)
        if revised != {**original, "benchmark": "PRACT-120", "gold_revision": version}:
            corrections.append({
                "task_id": task["id"],
                "reason": reason,
                "before": original,
                "after": revised,
            })
        consolidated.append({
            "id": task["id"],
            "module": task["module"],
            "language": task["language"],
            "difficulty": task["difficulty"],
            "title": task["title"],
            "prompt": task["prompt"],
            "input_assets": task["input_assets"],
            "expected_output": task["expected_output"],
            "gold": revised,
            "gold_sha256": sha256(target),
        })

        kit = RUNNER / "kits" / task["id"]
        write_json(kit / "task.json", task)
        files_path = kit / "files.txt"
        if files_path.exists():
            text = files_path.read_text(encoding="utf-8")
            text = re.sub(r"[^\s]*/assets/rag_corpus/", "../../assets/rag_corpus/", text)
            files_path.write_text(text.rstrip() + "\n", encoding="utf-8")

    write_json(EVALUATOR / "gold_120.json", consolidated)
    write_json(EVALUATOR / "GOLD_CORRECTIONS.json", {
        "benchmark": "PRACT-120",
        "policy": "Corrections are derived from task wording, complete supplied inputs and corpus version/status metadata; no model results are used.",
        "correction_count": len(corrections),
        "corrections": corrections,
    })
    correction_lines = [
        f"# Нормализация gold версии {version}",
        "",
        "Изменения выведены только из текста заданий, полного комплекта входов и метаданных версий корпуса. Ответы продуктов не использовались.",
        "",
        "| ID | Причина | Был якорь | Стал якорь |",
        "|---|---|---|---|",
    ]
    for item in corrections:
        correction_lines.append(
            f"| {item['task_id']} | {item['reason']} | {item['before'].get('anchor_document', '—')} | {item['after'].get('anchor_document', '—')} |"
        )
    (EVALUATOR / "GOLD_CORRECTIONS.md").write_text("\n".join(correction_lines) + "\n", encoding="utf-8")
    print(json.dumps({"tasks": len(tasks), "gold": len(consolidated), "corrections": len(corrections)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
