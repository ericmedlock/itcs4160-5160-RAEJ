"""Bronze layer: raw source files copied to data/bronze/<lang>/<YYYY-MM-DD>/ with a manifest.

Files whose SHA-256 matches the latest manifest are not copied again.
"""

import csv
import datetime as dt
import hashlib
import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class BronzeResult:
    day_dir: Path | None
    copied: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    paths: dict[str, Path] = field(default_factory=dict)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def count_rows(path: Path) -> int | None:
    """Data rows for CSV files (header excluded); None for non-tabular files."""
    if path.suffix.lower() != ".csv":
        return None
    with open(path, encoding="utf-8-sig", newline="") as handle:
        return max(sum(1 for row in csv.reader(handle) if row) - 1, 0)


def _latest_entries(lang_dir: Path) -> dict[str, dict]:
    """file name -> its most recent manifest entry (with the absolute bronze path)."""
    entries: dict[str, dict] = {}
    if not lang_dir.is_dir():
        return entries
    for day_dir in sorted(p for p in lang_dir.iterdir() if (p / "manifest.json").is_file()):
        for entry in json.loads((day_dir / "manifest.json").read_text())["files"]:
            entries[entry["file"]] = {**entry, "abs_path": lang_dir / entry["path"]}
    return entries


def run_bronze(lang_code: str, sources: list[Path], data_dir: Path, today: dt.date | None = None) -> BronzeResult:
    today = today or dt.date.today()
    lang_dir = Path(data_dir) / "bronze" / lang_code
    latest = _latest_entries(lang_dir)
    day_dir = lang_dir / today.isoformat()

    result = BronzeResult(day_dir=None)
    manifest_files = []
    for source in map(Path, sources):
        checksum = sha256_file(source)
        previous = latest.get(source.name)
        if previous and previous["sha256"] == checksum and previous["abs_path"].is_file():
            result.skipped.append(source.name)
            result.paths[source.name] = previous["abs_path"]
            manifest_files.append({k: v for k, v in previous.items() if k != "abs_path"})
            continue
        day_dir.mkdir(parents=True, exist_ok=True)
        target = day_dir / source.name
        shutil.copy2(source, target)
        result.copied.append(source.name)
        result.paths[source.name] = target
        manifest_files.append({
            "file": source.name,
            "path": f"{today.isoformat()}/{source.name}",
            "source": str(source),
            "sha256": checksum,
            "size": source.stat().st_size,
            "row_count": count_rows(source),
        })

    if result.copied:
        result.day_dir = day_dir
        manifest = {"lang_code": lang_code, "created": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "files": manifest_files}
        (day_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    return result
