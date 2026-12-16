"""Cross-platform release safeguards. Native Windows runs in the packaged smoke test."""

from pathlib import Path
import os
import pytest
from skillhub import fslinks, study


def test_normalizes_windows_substitution_paths():
    assert fslinks.clean_target(r"\\?\C:\技能\notes") == r"C:\技能\notes"
    assert fslinks.clean_target(r"\\?\UNC\host\share\notes") == r"\\host\share\notes"
    assert fslinks.clean_target("../notes") == "../notes"


def test_install_link_is_a_live_reference(tmp_path):
    source = tmp_path / "一 份"
    source.mkdir()
    marker = source / "SKILL.md"
    marker.write_bytes(b"first")
    dest = tmp_path / "notes"
    kind = fslinks.create(dest, source)
    assert kind == ("junction" if os.name == "nt" else "symlink")
    assert fslinks.is_link(dest) and fslinks.target(dest) == source
    marker.write_bytes(b"edited")
    assert (dest / "SKILL.md").read_bytes() == b"edited"
    with pytest.raises(ValueError):
        fslinks.remove(dest, tmp_path / "other", kind)
    with pytest.raises(ValueError):
        fslinks.remove(dest, source, "symlink" if kind == "junction" else "junction")
    assert dest.is_dir()
    fslinks.remove(dest, source, kind)
    assert not fslinks.is_link(dest) and marker.read_bytes() == b"edited"
    dest.mkdir()
    with pytest.raises(ValueError):
        fslinks.remove(dest, source, kind)
    assert dest.is_dir()


def test_linked_resource_is_not_a_readable_folder(tmp_path):
    source = tmp_path / "root"
    source.mkdir()
    (source / "SKILL.md").write_bytes(b"# Read")
    other = tmp_path / "other"
    other.mkdir()
    (other / "plain.txt").write_bytes(b"do not read")
    fslinks.create(source / "assets", other)
    assert all(f["path"] != "assets/plain.txt" for f in study.outline(source)["files"])
    for name in [
        "assets/plain.txt",
        "../other/plain.txt",
        "C:/outside.txt",
        "SKILL.md:extra",
    ]:
        with pytest.raises(ValueError):
            study.read(source, name)
    assert study.read(source, "SKILL.md") == "# Read"


def test_missing_source_identified_as_link(tmp_path):
    source = tmp_path / "before"
    source.mkdir()
    dest = tmp_path / "linked"
    kind = fslinks.create(dest, source)
    source.rename(tmp_path / "after")
    assert fslinks.is_link(dest) and fslinks.target(dest) == source
    assert kind in {"junction", "symlink"}
