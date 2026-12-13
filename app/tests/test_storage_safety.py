"""列表仓储的安全写入：读不出来时绝不能把已有数据覆盖成空表。

编辑器工程、模型库、作品库都走 ``ListRepository``。历史实现里 ``update()``
在找不到记录时仍然把整张表写回，而 ``read()`` 在文件被短暂占用时会返回
``None``（被当成空表）——两者叠加就会在一次并发保存里清空整个列表，
用户侧表现为「工程突然全部消失」。
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from infrastructure.storage import JsonStore, ListRepository  # noqa: E402

_BASE = Path(__file__).resolve().parent / "_tmp_storage"


@pytest.fixture()
def workdir():
    shutil.rmtree(_BASE, ignore_errors=True)
    _BASE.mkdir(parents=True, exist_ok=True)
    try:
        yield _BASE
    finally:
        shutil.rmtree(_BASE, ignore_errors=True)


class _LockedStore(JsonStore):
    """模拟文件被占用：读永远失败，写入照常。"""

    def read_for_write(self):  # type: ignore[override]
        raise OSError("文件被占用")


def _write_items(path: Path, items: list[dict]) -> None:
    path.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")


def _read_items(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def test_update_missing_id_does_not_rewrite_the_table(workdir: Path) -> None:
    path = workdir / "items.json"
    _write_items(path, [{"id": "keep-me", "value": 1}])
    repo = ListRepository(path)

    assert repo.update("missing-id", {"id": "missing-id"}) is False

    assert _read_items(path) == [{"id": "keep-me", "value": 1}]


def test_add_aborts_when_the_file_cannot_be_read(workdir: Path) -> None:
    path = workdir / "items.json"
    _write_items(path, [{"id": "keep-me"}])
    repo = ListRepository(path)
    repo._store = _LockedStore(path, [])

    with pytest.raises(OSError):
        repo.add({"id": "new"})

    assert _read_items(path) == [{"id": "keep-me"}]


def test_update_aborts_when_the_file_cannot_be_read(workdir: Path) -> None:
    path = workdir / "items.json"
    _write_items(path, [{"id": "keep-me"}])
    repo = ListRepository(path)
    repo._store = _LockedStore(path, [])

    with pytest.raises(OSError):
        repo.update("keep-me", {"id": "keep-me", "value": 2})

    assert _read_items(path) == [{"id": "keep-me"}]


def test_write_keeps_a_backup_of_the_previous_file(workdir: Path) -> None:
    path = workdir / "items.json"
    repo = ListRepository(path)
    repo.add({"id": "one"})
    repo.add({"id": "two"})

    backup = path.with_suffix(path.suffix + ".bak")
    assert backup.exists()
    # 备份是上一版内容（只有 one），当前文件是两版
    assert [item["id"] for item in _read_items(backup)] == ["one"]
    assert [item["id"] for item in _read_items(path)] == ["two", "one"]


def test_corrupt_file_is_reported_as_unreadable_for_writes(workdir: Path) -> None:
    path = workdir / "items.json"
    path.write_text("{not json", encoding="utf-8")
    repo = ListRepository(path)

    assert repo.all() == []
    with pytest.raises(ValueError):
        repo.add({"id": "new"})
    assert path.read_text(encoding="utf-8") == "{not json"
