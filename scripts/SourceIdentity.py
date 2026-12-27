#!/usr/bin/env python3
"""Verify the pinned Radiance tree before and after the Group256 patch."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def inventory(source: Path):
    files = sorted(
        (p for p in source.rglob("*") if p.is_file() and ".git" not in p.relative_to(source).parts),
        key=lambda p: p.relative_to(source).as_posix(),
    )
    aggregate = hashlib.sha256()
    rows = []
    for path in files:
        relative = path.relative_to(source).as_posix()
        file_hash = sha256(path)
        aggregate.update(f"{relative}\0{file_hash}\n".encode("utf-8"))
        rows.append({"path": relative, "bytes": path.stat().st_size, "sha256": file_hash})
    return rows, aggregate.hexdigest().upper()


def baseline(source: Path, expected_csv: Path, out: Path):
    with expected_csv.open(encoding="utf-8-sig", newline="") as stream:
        expected = list(csv.DictReader(stream))
    actual_rows, root_hash = inventory(source)
    actual = {row["path"]: row for row in actual_rows}
    failures = []
    if len(actual_rows) != 1860 or len(expected) != 1860:
        failures.append(f"file count actual={len(actual_rows)} expected=1860 manifest={len(expected)}")
    for row in expected:
        path = row["Path"]
        item = actual.get(path)
        if item is None:
            failures.append(f"missing: {path}")
        elif item["sha256"] != row["SHA256"].upper() or item["bytes"] != int(row["Bytes"]):
            failures.append(f"content/size mismatch: {path}")
    expected_paths = {row["Path"] for row in expected}
    unexpected = sorted(actual.keys() - expected_paths)
    failures.extend(f"unexpected: {path}" for path in unexpected)
    forbidden = [
        row["path"] for row in actual_rows
        if Path(row["path"]).suffix.lower() in {".dll", ".exe", ".pyd", ".pyc", ".o", ".obj", ".so", ".lib", ".hsaco"}
        or "ornith" in row["path"].lower()
        # core/build is legitimate upstream source. The exact 1860-file
        # inventory already rejects every extra output file; these root names
        # additionally make accidental conventional build-tree copying explicit.
        or Path(row["path"]).parts[0].lower() in {"build", "out", "cmake-build", "__pycache__", ".cache", ".pytest_cache"}
    ]
    failures.extend(f"forbidden source artifact: {path}" for path in forbidden)
    expected_root = "189E7747027EFA3F7534D93A48BDA3534E4EB3F68E281CB4468EA7916BAF7F37"
    if root_hash != expected_root:
        failures.append(f"root manifest actual={root_hash} expected={expected_root}")
    result = {"mode": "baseline", "source": str(source), "files": len(actual_rows),
              "root_manifest_sha256": root_hash, "git_metadata": (source / ".git").exists(),
              "exact_path_size_sha256_inventory": True, "unexpected_files": unexpected,
              "forbidden_artifacts": forbidden, "passed": not failures, "failures": failures}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return not failures


def patched(source: Path, expected_csv: Path, out: Path):
    with expected_csv.open(encoding="utf-8-sig", newline="") as stream:
        expected = list(csv.DictReader(stream))
    failures = []
    observed = []
    for row in expected:
        relative = row["Path"].replace("\\", "/")
        path = source / relative
        if not path.is_file():
            failures.append(f"missing: {relative}")
            continue
        digest = sha256(path)
        size = path.stat().st_size
        observed.append({"path": relative, "bytes": size, "sha256": digest})
        if digest != row["SHA256"].upper() or size != int(row["Bytes"]):
            failures.append(f"content/size mismatch: {relative}")
    result = {"mode": "group256-patched-files", "source": str(source), "files": observed,
              "passed": not failures, "failures": failures}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "files"}, indent=2))
    return not failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("baseline", "patched"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--source", type=Path, required=True)
        cmd.add_argument("--expected-csv", type=Path, required=True)
        cmd.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    source = args.source.resolve()
    if not source.is_dir():
        parser.error(f"source directory not found: {source}")
    ok = baseline(source, args.expected_csv, args.out) if args.command == "baseline" else patched(source, args.expected_csv, args.out)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
