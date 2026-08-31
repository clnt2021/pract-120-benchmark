#!/usr/bin/env python3
"""Create reproducible PRACT-120 runner, evaluator and full archives."""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent


def release_version() -> str:
    metadata = json.loads((ROOT / "PUBLICATION_METADATA.json").read_text(encoding="utf-8"))
    version = metadata.get("version")
    if not isinstance(version, str) or not version.strip():
        raise ValueError("PUBLICATION_METADATA.json must contain a non-empty version")
    return version.strip()


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def release_files(root: Path) -> list[Path]:
    return sorted(path for path in root.rglob("*") if path.is_file() and path.name not in {"MANIFEST.sha256"})


def write_manifest() -> None:
    lines = [f"{digest(path)}  {path.relative_to(ROOT).as_posix()}" for path in release_files(ROOT)]
    (ROOT / "MANIFEST.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")


def make_zip(output: Path, mappings: list[tuple[Path, str]]) -> None:
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for source_root, archive_root in mappings:
            for path in sorted(source_root.rglob("*")):
                if path.is_file():
                    relative = path.relative_to(source_root).as_posix()
                    archive.write(path, f"{archive_root}/{relative}")


def main() -> int:
    version = release_version()
    version_tag = f"v{version}"
    write_manifest()
    runner_zip = OUT / f"PRACT-120-RUNNER-{version_tag}.zip"
    evaluator_zip = OUT / f"PRACT-120-EVALUATOR-{version_tag}.zip"
    full_zip = OUT / f"PRACT-120-PUBLICATION-PACK-{version_tag}.zip"
    make_zip(runner_zip, [(ROOT / "01_RUNNER", f"PRACT-120_RUNNER-{version_tag}")])
    make_zip(evaluator_zip, [(ROOT / "02_EVALUATOR", f"PRACT-120_EVALUATOR-{version_tag}")])
    make_zip(full_zip, [(ROOT, f"PRACT-120_FULL-{version_tag}")])
    archives = [runner_zip, evaluator_zip, full_zip]
    sums = [f"{digest(path)}  {path.name}" for path in archives]
    (OUT / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
    print(json.dumps({path.name: {"bytes": path.stat().st_size, "sha256": digest(path)} for path in archives}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
