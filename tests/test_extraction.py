"""Small artificial archives test extraction safety, never dashboard results."""

import io
from pathlib import Path
import zipfile

import pytest

from src.extract import checked_target, extract, sha256


@pytest.mark.parametrize("name", ["../escape.csv", "/absolute.csv", "C:/escape.csv", "data/../../escape.csv"])
def test_rejects_escape(tmp_path, name):
    with pytest.raises(ValueError):
        checked_target(tmp_path, zipfile.ZipInfo(name))


def test_nested_extraction_preserves_source_and_refuses_overwrite(tmp_path):
    nested = io.BytesIO()
    with zipfile.ZipFile(nested, "w") as archive:
        archive.writestr("test.csv", "a,b\n1,2\n")
    source = tmp_path / "source.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("data/test.csv.zip", nested.getvalue())
    original_hash = sha256(source)
    raw = tmp_path / "raw"
    extract(source, raw)
    assert (raw / "data/test.csv").read_text() == "a,b\n1,2\n"
    assert sha256(source) == original_hash
    with pytest.raises(FileExistsError):
        extract(source, raw)
    assert sha256(source) == original_hash


def test_nested_unsafe_member_rejected_before_any_write(tmp_path):
    nested = io.BytesIO()
    with zipfile.ZipFile(nested, "w") as archive:
        archive.writestr("../escape.csv", "a\n")
    source = tmp_path / "source.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("data/test.csv.zip", nested.getvalue())
    with pytest.raises(ValueError):
        extract(source, tmp_path / "raw")
    assert not (tmp_path / "raw").exists()
