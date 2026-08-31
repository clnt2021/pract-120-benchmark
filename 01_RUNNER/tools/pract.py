#!/usr/bin/env python3
"""PRACT-120 runner helper. Standard-library only."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import sys
import zipfile
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TASKS_PATH = ROOT / "tasks" / "tasks.json"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def tasks() -> list[dict]:
    return json.loads(TASKS_PATH.read_text(encoding="utf-8"))


def by_id() -> dict[str, dict]:
    return {task["id"]: task for task in tasks()}


def resolve_asset(asset: str) -> Path:
    return ROOT / asset.rstrip("/")


def check_zip(path: Path, prefix: str) -> bool:
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            return any(name.startswith(prefix) for name in names) and archive.testzip() is None
    except Exception:
        return False


def check_package() -> int:
    errors: list[str] = []
    catalog = tasks()
    expected_modules = {"research": 30, "rag": 30, "word": 25, "excel": 25, "cross": 10}
    expected_languages = {"ru": 80, "en": 40}
    if len(catalog) != 120:
        errors.append(f"task count: {len(catalog)} != 120")
    ids = [task["id"] for task in catalog]
    if len(ids) != len(set(ids)):
        errors.append("task IDs are not unique")
    if Counter(task["module"] for task in catalog) != expected_modules:
        errors.append("module distribution mismatch")
    if Counter(task["language"] for task in catalog) != expected_languages:
        errors.append("language distribution mismatch")

    for task in catalog:
        kit = ROOT / "kits" / task["id"]
        prompt = kit / "prompt.txt"
        files = kit / "files.txt"
        task_json = kit / "task.json"
        for path in (prompt, files, task_json):
            if not path.exists():
                errors.append(f"missing {path.relative_to(ROOT)}")
        if prompt.exists() and prompt.read_text(encoding="utf-8").strip() != task["prompt"].strip():
            errors.append(f"prompt mismatch: {task['id']}")
        for asset in task["input_assets"]:
            path = resolve_asset(asset)
            if not path.exists():
                errors.append(f"missing input: {asset}")

    corpus = sorted((ROOT / "assets" / "rag_corpus").glob("*.pdf"))
    if len(corpus) != 120:
        errors.append(f"corpus PDF count: {len(corpus)} != 120")
    manifest_path = ROOT / "assets" / "rag_corpus" / "manifest.csv"
    if not manifest_path.exists():
        errors.append("missing corpus manifest")
    else:
        with manifest_path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        if len(rows) != 120:
            errors.append(f"corpus manifest rows: {len(rows)} != 120")
        for row in rows:
            path = ROOT / "assets" / "rag_corpus" / row["filename"]
            if not path.exists() or sha256(path) != row["sha256"]:
                errors.append(f"corpus hash mismatch: {row['filename']}")

    for path in (ROOT / "assets" / "word").glob("*.docx"):
        if not check_zip(path, "word/document.xml"):
            errors.append(f"invalid DOCX: {path.name}")
    for path in list((ROOT / "assets" / "excel").glob("*.xlsx")) + list((ROOT / "assets" / "cross").glob("*.xlsx")):
        if not check_zip(path, "xl/workbook.xml"):
            errors.append(f"invalid XLSX: {path.name}")
    for path in corpus:
        if path.read_bytes()[:5] != b"%PDF-":
            errors.append(f"invalid PDF signature: {path.name}")

    summary = {
        "benchmark": "PRACT-120",
        "tasks": len(catalog),
        "kits": len([path for path in (ROOT / "kits").iterdir() if path.is_dir()]),
        "corpus_pdfs": len(corpus),
        "errors": errors,
        "status": "PASS" if not errors else "FAIL",
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if not errors else 2


def list_tasks(args: argparse.Namespace) -> int:
    selected = [task for task in tasks() if (not args.module or task["module"] == args.module) and (not args.language or task["language"] == args.language)]
    for task in selected:
        print(f"{task['id']}\t{task['module']}\t{task['language']}\tL{task['difficulty']}\t{task['expected_output']}\t{task['title']}")
    return 0


def show_task(args: argparse.Namespace) -> int:
    task = by_id().get(args.task_id.upper())
    if not task:
        print("unknown task", file=sys.stderr)
        return 2
    print(json.dumps(task, ensure_ascii=False, indent=2))
    return 0


def prepare(args: argparse.Namespace) -> int:
    task_id = args.task_id.upper()
    task = by_id().get(task_id)
    if not task:
        print("unknown task", file=sys.stderr)
        return 2
    target = Path(args.run_root).resolve() / task_id
    if (target / "run.json").exists():
        print(f"refusing to overwrite existing run: {target}", file=sys.stderr)
        return 2
    target.mkdir(parents=True, exist_ok=True)
    (target / "outputs").mkdir(exist_ok=True)
    kit = ROOT / "kits" / task_id
    shutil.copy2(kit / "prompt.txt", target / "prompt.txt")
    shutil.copy2(kit / "files.txt", target / "files.txt")
    shutil.copy2(kit / "task.json", target / "task.json")
    shutil.copy2(ROOT / "templates" / "run.template.json", target / "run.json")

    input_hashes: dict[str, str] = {}
    inputs = target / "inputs"
    inputs.mkdir(exist_ok=True)
    corpus_reference = None
    for asset in task["input_assets"]:
        source = resolve_asset(asset)
        if source.is_dir():
            corpus_reference = str(source.resolve())
            continue
        destination = inputs / source.name
        shutil.copy2(source, destination)
        input_hashes[source.name] = sha256(destination)

    run = json.loads((target / "run.json").read_text(encoding="utf-8"))
    run["task_id"] = task_id
    run["prompt_sha256"] = sha256(target / "prompt.txt")
    run["input_sha256"] = input_hashes
    (target / "run.json").write_text(json.dumps(run, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    task_md = [f"# {task_id}", "", task["prompt"], "", f"Требуемый результат: `{task['expected_output']}`", ""]
    if corpus_reference:
        task_md += ["Полный общий корпус:", "", f"`{corpus_reference}`", ""]
        (target / "CORPUS_PATH.txt").write_text(corpus_reference + "\n", encoding="utf-8")
    task_md += ["Сохраните полный диалог, ответ, выходные файлы и заполните `run.json`.", ""]
    (target / "TASK.md").write_text("\n".join(task_md), encoding="utf-8")
    print(str(target))
    return 0


def prepare_all(args: argparse.Namespace) -> int:
    failures = []
    for task in tasks():
        item_args = argparse.Namespace(task_id=task["id"], run_root=args.run_root)
        if prepare(item_args):
            failures.append(task["id"])
    if failures:
        print(json.dumps({"status": "FAIL", "not_prepared": failures}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps({"status": "PASS", "prepared": 120, "run_root": str(Path(args.run_root).resolve())}, ensure_ascii=False))
    return 0


def collect(args: argparse.Namespace) -> int:
    root = Path(args.runs_root)
    records = []
    for path in sorted(root.glob("*/run.json")):
        records.append(json.loads(path.read_text(encoding="utf-8")))
    output = Path(args.output)
    output.write_text(json.dumps({"benchmark": "PRACT-120", "runs": records}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"runs": len(records), "output": str(output)}, ensure_ascii=False))
    return 0


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description="PRACT-120 runner helper")
    sub = root.add_subparsers(dest="command", required=True)
    sub.add_parser("check-package")
    p_list = sub.add_parser("list")
    p_list.add_argument("--module", choices=["research", "rag", "word", "excel", "cross"])
    p_list.add_argument("--language", choices=["ru", "en"])
    p_show = sub.add_parser("show")
    p_show.add_argument("task_id")
    p_prepare = sub.add_parser("prepare")
    p_prepare.add_argument("task_id")
    p_prepare.add_argument("--run-root", required=True)
    p_prepare_all = sub.add_parser("prepare-all")
    p_prepare_all.add_argument("--run-root", required=True)
    p_collect = sub.add_parser("collect")
    p_collect.add_argument("--runs-root", required=True)
    p_collect.add_argument("--output", required=True)
    return root


def main() -> int:
    args = parser().parse_args()
    return {
        "check-package": lambda: check_package(),
        "list": lambda: list_tasks(args),
        "show": lambda: show_task(args),
        "prepare": lambda: prepare(args),
        "prepare-all": lambda: prepare_all(args),
        "collect": lambda: collect(args),
    }[args.command]()


if __name__ == "__main__":
    raise SystemExit(main())
