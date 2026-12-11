import os

import pytest

from spacering.scan import Scan


@pytest.fixture
def tree(tmp_path):
    (tmp_path / "big").mkdir()
    (tmp_path / "big" / "movie.mkv").write_bytes(b"x" * 10_000)
    (tmp_path / "big" / "nested").mkdir()
    (tmp_path / "big" / "nested" / "clip.mp4").write_bytes(b"x" * 5_000)
    (tmp_path / "notes.txt").write_bytes(b"x" * 100)
    (tmp_path / "tiny.txt").write_bytes(b"x")
    os.symlink(tmp_path / "big", tmp_path / "loop")
    return tmp_path


def scan(path):
    s = Scan(str(path))
    s._run()
    return s


def test_sizes_roll_up_and_links_are_skipped(tree):
    s = scan(tree)
    assert s.root.size == 15_101
    assert s.files == 4
    assert {c.name for c in s.root.children} == {"big", "notes.txt", "tiny.txt"}


def test_view_groups_small_items(tree):
    view = scan(tree).view(str(tree))
    names = [c["name"] for c in view["children"]]
    assert names == ["big", "notes.txt", "1 smaller items"]
    assert view["children"][0]["children"][1]["path"] == str(tree / "big" / "nested")


def test_find_rejects_paths_outside_scan(tree):
    s = scan(tree)
    assert s.find(str(tree / "big" / "nested"))[-1].name == "nested"
    assert s.find(str(tree / "missing")) is None
    assert s.find(str(tree.parent)) is None


def test_remove_updates_ancestors(tree):
    s = scan(tree)
    s.remove(str(tree / "big" / "nested"))
    assert s.root.size == 10_101
    assert s.find(str(tree / "big"))[-1].size == 10_000
    with pytest.raises(KeyError):
        s.remove(str(tree))
