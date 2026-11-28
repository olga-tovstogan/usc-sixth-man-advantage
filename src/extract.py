"""Safely extract the supplied archive and its season CSV archives, unchanged."""

import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import shutil
import stat
import zipfile


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checked_target(root, info):
    name = info.filename.replace("\\", "/")
    parts = PurePosixPath(name)
    if parts.is_absolute() or ".." in parts.parts or ":" in name:
        raise ValueError(f"Unsafe archive path: {name}")
    if stat.S_ISLNK(info.external_attr >> 16) or info.flag_bits & 1:
        raise ValueError(f"Symlink or encrypted archive member: {name}")
    target = (root / name).resolve()
    if not target.is_relative_to(root.resolve()):
        raise ValueError(f"Archive path escapes destination: {name}")
    if info.file_size > 1_000_000_000 or info.file_size > max(info.compress_size, 1) * 500:
        raise ValueError(f"Unexpected archive expansion: {name}")
    return target


def extract(source, destination):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if source.is_relative_to(destination):
        raise ValueError("Original source must be outside the extraction destination")
    before = sha256(source)
    inventory = []
    with zipfile.ZipFile(source) as outer:
        plan = []
        for member in outer.infolist():
            target = checked_target(destination, member)
            if member.is_dir():
                continue
            if target.suffix.lower() != ".zip":
                raise ValueError(f"Unexpected outer member: {member.filename}")
            with zipfile.ZipFile(io.BytesIO(outer.read(member))) as nested:
                for inner in nested.infolist():
                    inner_target = checked_target(target.parent, inner)
                    if inner.is_dir() or inner_target.suffix.lower() != ".csv":
                        raise ValueError(f"Unexpected nested member: {inner.filename}")
                    if target.exists() or inner_target.exists():
                        raise FileExistsError("Raw files already exist; extraction never overwrites raw data")
                    inventory.append({"archive": member.filename, "archive_compressed_bytes": member.compress_size,
                                      "archive_bytes": member.file_size, "csv": inner.filename,
                                      "csv_compressed_bytes": inner.compress_size, "csv_bytes": inner.file_size})
            plan.append((member, target))
        for member, target in plan:
            target.parent.mkdir(parents=True, exist_ok=True)
            with outer.open(member) as incoming, target.open("xb") as outgoing:
                shutil.copyfileobj(incoming, outgoing)
            with zipfile.ZipFile(target) as nested:
                for inner in nested.infolist():
                    inner_target = checked_target(target.parent, inner)
                    inner_target.parent.mkdir(parents=True, exist_ok=True)
                    with nested.open(inner) as incoming, inner_target.open("xb") as outgoing:
                        shutil.copyfileobj(incoming, outgoing)
    if sha256(source) != before:
        raise RuntimeError("Source archive checksum changed")
    manifest = {"source_filename": source.name, "source_bytes": source.stat().st_size,
                "source_sha256": before, "tables": inventory}
    (destination / "archive_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Extracted {len(inventory)} CSV tables; source SHA-256 unchanged: {before}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--destination", type=Path, default=Path("data/raw"))
    args = parser.parse_args()
    extract(args.archive, args.destination)
