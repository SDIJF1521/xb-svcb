"""线程安全的 JSON 文件存储。

提供一个简单的本地持久化层：
- JsonStore：底层读写。
- ListRepository：以 ``id`` 为主键的列表型仓储（模型 / 作品 / 编辑工程）。
- SettingsStore：键值配置。

写入规则（防止「工程列表突然清空」这类数据丢失）：
- 读失败不再被当成空表。``read()`` 只用于「容忍失败」的展示路径；
  真正要写回时用 ``read_for_write()``，读不出来就抛错、绝不覆盖。
- ``update()`` 找不到目标记录时不写文件，避免把整张表覆盖掉。
- 每次写入前把旧文件复制到 ``.bak``，出问题时还能人工恢复。
"""

from __future__ import annotations

import json
import shutil
import threading
import time
from pathlib import Path
from typing import Any

# Windows 上浏览器/杀毒软件或其他线程可能短暂占用目标文件，替换失败时重试几次。
_REPLACE_RETRIES = 5
_REPLACE_RETRY_DELAY = 0.02
# 读取同样可能撞上别人正在 replace 的瞬间；读失败先重试，避免把空表当真。
_READ_RETRIES = 5
_READ_RETRY_DELAY = 0.02


class JsonStore:
    def __init__(self, path: Path, default: Any) -> None:
        self._path = path
        self._default = default
        self._lock = threading.RLock()
        self._ensure_file()

    def set_path(self, path: Path) -> None:
        with self._lock:
            self._path = path
            self._ensure_file()

    def read(self) -> Any:
        """读取内容；文件被短暂占用或损坏时返回 ``None``（调用方按空表处理）。

        只适合展示路径。写回前请用 :meth:`read_for_write`。
        """
        with self._lock:
            try:
                return self._read_once()
            except (json.JSONDecodeError, OSError):
                return None

    def read_for_write(self) -> Any:
        """写入前读取：区分「读不出来」和「确实是空表」。

        - 文件被占用：重试几次后抛 ``OSError``，让写入失败而不是覆盖数据。
        - 内容损坏：抛 ``ValueError``，保留原文件等待人工处理。
        """
        with self._lock:
            last_error: OSError | None = None
            for attempt in range(_READ_RETRIES):
                try:
                    return self._read_once()
                except json.JSONDecodeError as exc:
                    raise ValueError(f"存储文件格式损坏：{self._path}") from exc
                except OSError as exc:
                    last_error = exc
                    if attempt + 1 >= _READ_RETRIES:
                        break
                    time.sleep(_READ_RETRY_DELAY)
            raise OSError(f"存储文件暂时无法读取：{self._path}") from last_error

    def _read_once(self) -> Any:
        return json.loads(self._path.read_text(encoding="utf-8"))

    def write(self, data: Any) -> None:
        with self._lock:
            self._write(data)

    def _write(self, data: Any) -> None:
        tmp = self._path.with_suffix(self._path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        # 覆盖前留一份上一版，万一出现异常写入还能人工回滚。
        if self._path.exists():
            try:
                shutil.copy2(self._path, self._path.with_suffix(self._path.suffix + ".bak"))
            except OSError:
                pass
        for attempt in range(_REPLACE_RETRIES):
            try:
                tmp.replace(self._path)
                return
            except PermissionError:
                if attempt + 1 >= _REPLACE_RETRIES:
                    raise
                time.sleep(_REPLACE_RETRY_DELAY)

    def _ensure_file(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        if not self._path.exists():
            self._write(self._default)


class ListRepository:
    """以 id 为主键的列表仓储。"""

    def __init__(self, path: Path) -> None:
        self._store = JsonStore(path, [])
        self._lock = threading.RLock()

    def set_path(self, path: Path) -> None:
        with self._lock:
            self._store.set_path(path)

    def all(self) -> list[dict[str, Any]]:
        with self._lock:
            data = self._store.read()
            return list(data) if isinstance(data, list) else []

    def get(self, item_id: str) -> dict[str, Any] | None:
        return next((it for it in self.all() if it.get("id") == item_id), None)

    def _items_for_write(self) -> list[dict[str, Any]]:
        """取写回用的完整列表：读不出来/格式不对就抛错，绝不退化成空表写入。"""
        data = self._store.read_for_write()
        if not isinstance(data, list):
            raise ValueError(f"存储内容不是列表：{self._store._path}")
        return list(data)

    def add(self, item: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            items = self._items_for_write()
            items.insert(0, item)
            self._store.write(items)
            return item

    def update(self, item_id: str, item: dict[str, Any]) -> bool:
        """按 id 覆盖记录；找不到目标时不写文件（返回 False）。

        历史实现即使没找到也把整张表写回，一旦读取恰好失败就会清空列表。
        """
        with self._lock:
            items = self._items_for_write()
            for index, existing in enumerate(items):
                if existing.get("id") == item_id:
                    items[index] = item
                    self._store.write(items)
                    return True
            return False

    def remove(self, item_id: str) -> bool:
        with self._lock:
            items = self._items_for_write()
            remaining = [it for it in items if it.get("id") != item_id]
            if len(remaining) == len(items):
                return False
            self._store.write(remaining)
            return True



class SettingsStore:
    def __init__(self, path: Path) -> None:
        self._store = JsonStore(path, {})

    def set_path(self, path: Path) -> None:
        self._store.set_path(path)

    def get(self, key: str, default: Any = None) -> Any:
        data = self._store.read() or {}
        return data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        data = self._store.read() or {}
        data[key] = value
        self._store.write(data)
