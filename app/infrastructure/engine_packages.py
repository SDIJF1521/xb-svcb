"""ModelScope-hosted engine payload and offline wheel packages.

The installer ships the SVC engine by default.  Optional engines (RVC, SeedVC,
DDSP-SVC) keep their shared Python runtime environments, but their engine
sources/weights and per-stack offline wheels live in the public ModelScope repo
``lkpp233/xb_svcb_engine``.  This module downloads the manifest, verifies the
package archives, and extracts them safely when a component is selected.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
import threading
import time
import uuid
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, Callable

import config

ProgressCallback = Callable[[str, str], None]

_MANIFEST_TTL_SECONDS = 60.0
_CHUNK_BYTES = 1024 * 1024
_MANIFEST_SCHEMA = config.ENGINE_PACKAGE_SCHEMA


class EnginePackageError(RuntimeError):
    """Raised when the engine package repository or a package is invalid."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_member(name: str) -> PurePosixPath | None:
    if not name or "\x00" in name:
        return None
    candidate = PurePosixPath(name.replace("\\", "/"))
    if candidate.is_absolute():
        return None
    parts = candidate.parts
    if not parts or any(part in {"", ".", ".."} for part in parts):
        return None
    if ":" in parts[0]:
        return None
    return candidate


def _safe_remote_path(raw: Any) -> str:
    text = str(raw or "").strip().replace("\\", "/").lstrip("/")
    if not text or ".." in PurePosixPath(text).parts:
        raise EnginePackageError(f"引擎包清单包含非法路径：{raw!r}")
    return text


def _entry_size(entry: dict[str, Any]) -> int:
    try:
        value = int(entry.get("size") or 0)
    except (TypeError, ValueError):
        value = 0
    return max(0, value)


def _entry_sha(entry: dict[str, Any]) -> str:
    value = str(entry.get("sha256") or "").strip().lower()
    if len(value) != 64 or any(ch not in "0123456789abcdef" for ch in value):
        raise EnginePackageError("引擎包清单缺少有效的 SHA-256")
    return value


def _safe_extract(archive_path: Path, destination: Path, *, allowed_roots: tuple[str, ...] | None = None) -> None:
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path) as archive:
        for info in archive.infolist():
            member = _safe_member(info.filename)
            if member is None:
                raise EnginePackageError(f"引擎包包含非法路径：{info.filename!r}")
            if allowed_roots is not None and member.parts[0] not in allowed_roots:
                raise EnginePackageError(f"引擎包包含不允许的目录：{info.filename!r}")
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:
                raise EnginePackageError(f"引擎包包含符号链接：{info.filename!r}")
            target = destination.joinpath(*member.parts)
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, target.open("wb") as output:
                shutil.copyfileobj(source, output, _CHUNK_BYTES)


def _merge_tree(staging: Path, destination: Path) -> None:
    """Move extracted files into the install root, replacing old files."""
    staging = staging.resolve()
    destination = destination.resolve()
    for source in staging.rglob("*"):
        if source.is_dir():
            continue
        relative = source.relative_to(staging)
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.replace(source, target)
        except OSError:
            shutil.copy2(source, target)
            source.unlink(missing_ok=True)


class EnginePackageStore:
    """Read the engine manifest and materialize its packages from ModelScope."""

    def __init__(
        self,
        root: Path,
        *,
        repo_id: str | None = None,
        cache_dir: Path | None = None,
        manifest_file: str | None = None,
        token: str | Callable[[], str] | None = None,
    ) -> None:
        self._root = Path(root)
        self._token_source = token
        self._repo_id = str(repo_id or config.ENGINE_PACKAGE_REPO).strip().strip("/")
        self._manifest_file = str(
            manifest_file or config.ENGINE_PACKAGE_MANIFEST
        ).strip()
        self._cache_dir = Path(cache_dir) if cache_dir else Path(config.DATA_DIR) / "engine-packages"
        self._manifest: dict[str, Any] | None = None
        self._manifest_at = 0.0
        self._lock = threading.RLock()

    @property
    def repo_id(self) -> str:
        return self._repo_id

    # ---- manifest ------------------------------------------------------

    def _token(self) -> str:
        source = self._token_source
        if source is None:
            return ""
        try:
            return str(source() if callable(source) else source).strip()
        except Exception:  # noqa: BLE001 - 令牌读取失败时仍尝试公开下载
            return ""

    async def _load_manifest_async(
        self, client: Any, token: str
    ) -> dict[str, Any] | None:
        raw = await client.fetch_raw(token, self._repo_id, self._manifest_file)
        if not raw:
            return None
        try:
            payload = json.loads(raw.decode("utf-8-sig"))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise EnginePackageError(f"引擎包清单不是有效 JSON：{exc}") from exc
        if not isinstance(payload, dict) or payload.get("schema") != _MANIFEST_SCHEMA:
            raise EnginePackageError(
                f"引擎包清单 schema 不匹配（需要 {_MANIFEST_SCHEMA}）：{self._manifest_file}"
            )
        components = payload.get("components")
        if not isinstance(components, dict):
            raise EnginePackageError("引擎包清单缺少 components")
        wheels = payload.get("wheels")
        if wheels is not None and not isinstance(wheels, dict):
            raise EnginePackageError("引擎包清单的 wheels 字段格式无效")
        return payload

    def manifest(self, force: bool = False) -> dict[str, Any]:
        with self._lock:
            if (
                not force
                and self._manifest is not None
                and time.monotonic() - self._manifest_at < _MANIFEST_TTL_SECONDS
            ):
                return dict(self._manifest)
        from .model_hub_client import ModelHubClient

        token = self._token()

        async def load() -> dict[str, Any] | None:
            client = ModelHubClient()
            return await self._load_manifest_async(client, token)

        try:
            payload = asyncio.run(load())
        except EnginePackageError:
            raise
        except Exception as exc:  # noqa: BLE001 - 网络层错误统一转为清晰提示
            raise EnginePackageError(
                f"读取魔搭引擎包清单失败（{self._repo_id}/{self._manifest_file}）：{exc}"
            ) from exc
        if payload is None:
            raise EnginePackageError(
                f"魔搭仓库 {self._repo_id} 中没有找到 {self._manifest_file}；"
                "请先在仓库中上传引擎包清单；如果仓库为私有，"
                "请先在模型站填写 ModelScope 访问令牌。"
            )
        with self._lock:
            self._manifest = payload
            self._manifest_at = time.monotonic()
        return dict(payload)

    def component_entry(self, component: str) -> dict[str, Any] | None:
        payload = self.manifest()
        entry = (payload.get("components") or {}).get(component)
        return entry if isinstance(entry, dict) else None

    def markers_present(self, entry: dict[str, Any]) -> bool:
        markers = entry.get("markers")
        if not isinstance(markers, list) or not markers:
            return False
        for raw in markers:
            try:
                relative = _safe_remote_path(raw)
            except EnginePackageError:
                return False
            if not (self._root / relative).is_file():
                return False
        return True

    # ---- downloads -----------------------------------------------------

    def _progress_download(
        self,
        label: str,
        total: int,
        on_progress: ProgressCallback | None,
    ) -> Callable[[int], None]:
        written = 0
        last_percent = -1

        def report(delta: int) -> None:
            nonlocal written, last_percent
            written += max(0, int(delta))
            if total <= 0 or on_progress is None:
                return
            percent = max(0, min(99, written * 100 // total))
            if percent == last_percent:
                return
            last_percent = percent
            on_progress(str(percent), f"{label}（{percent}%）")

        return report

    def _download_entry(
        self,
        entry: dict[str, Any],
        destination: Path,
        label: str,
        on_progress: ProgressCallback | None,
    ) -> Path:
        file_path = _safe_remote_path(entry.get("file"))
        sha = _entry_sha(entry)
        size = _entry_size(entry)
        if destination.is_file():
            if size > 0 and destination.stat().st_size == size:
                if _sha256(destination).lower() == sha:
                    return destination
            # ``download_to`` treats an existing file of the expected size as
            # complete.  Remove a bad cached archive so it is truly re-fetched.
            destination.unlink(missing_ok=True)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if on_progress is not None:
            on_progress("0", f"准备下载{label}…")
        from .model_hub_client import ModelHubClient

        callback = self._progress_download(label, size, on_progress)
        token = self._token()

        async def download() -> bool:
            client = ModelHubClient()
            return await client.download_to(
                token, self._repo_id, file_path, destination, callback, size
            )

        try:
            ok = asyncio.run(download())
        except Exception as exc:  # noqa: BLE001
            raise EnginePackageError(f"下载{label}失败：{exc}") from exc
        if not ok or not destination.is_file():
            raise EnginePackageError(f"下载{label}失败（{self._repo_id}/{file_path}）")
        if size > 0 and destination.stat().st_size != size:
            destination.unlink(missing_ok=True)
            raise EnginePackageError(
                f"{label}大小校验失败（{destination.stat().st_size if destination.exists() else 0}/{size} bytes）"
            )
        actual = _sha256(destination).lower()
        if actual != sha:
            destination.unlink(missing_ok=True)
            raise EnginePackageError(f"{label} SHA-256 校验失败")
        if on_progress is not None:
            on_progress("100", f"{label}下载完成")
        return destination

    # ---- payload -------------------------------------------------------

    def ensure_payload(
        self,
        component: str,
        on_progress: ProgressCallback | None = None,
    ) -> dict[str, Any]:
        entry = self.component_entry(component)
        if entry is None:
            return {
                "ok": True,
                "available": False,
                "skipped": True,
                "message": "该组件没有可下载的引擎文件包",
            }
        if self.markers_present(entry):
            return {
                "ok": True,
                "available": True,
                "skipped": True,
                "message": "引擎文件已存在",
            }
        sha = _entry_sha(entry)
        name = Path(_safe_remote_path(entry.get("file"))).name
        archive = self._cache_dir / "packages" / sha[:16] / name
        self._download_entry(
            entry,
            archive,
            f"{component} 引擎文件",
            on_progress,
        )
        staging = self._root / ".tmp" / f"engine-package-{component}-{uuid.uuid4().hex[:8]}"
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        try:
            if on_progress is not None:
                on_progress("100", f"正在解压 {component} 引擎文件…")
            _safe_extract(archive, staging, allowed_roots=("engines", "assets"))
            _merge_tree(staging, self._root)
        except EnginePackageError:
            raise
        except (OSError, zipfile.BadZipFile) as exc:
            raise EnginePackageError(f"解压 {component} 引擎文件失败：{exc}") from exc
        finally:
            shutil.rmtree(staging, ignore_errors=True)
        markers = entry.get("markers")
        if isinstance(markers, list):
            for raw in markers:
                relative = _safe_remote_path(raw)
                if not (self._root / relative).is_file():
                    raise EnginePackageError(
                        f"{component} 引擎文件不完整，缺少：{relative}"
                    )
        return {
            "ok": True,
            "available": True,
            "downloaded": True,
            "message": f"已从魔搭下载 {component} 引擎文件",
        }

    def cleanup_transient(self) -> None:
        """Remove downloaded archives/wheelhouses after an apply job finishes.

        Installed engine files and runtime environments remain in place.  The
        manifest stays cached in memory; a later repair will re-download only
        if the actual files are missing.
        """
        with self._lock:
            for name in ("packages", "wheels"):
                path = self._cache_dir / name
                if path.exists():
                    shutil.rmtree(path, ignore_errors=True)

    # ---- per-stack offline wheels --------------------------------------

    def ensure_wheelhouse(
        self,
        stack: str,
        on_progress: ProgressCallback | None = None,
    ) -> dict[str, Any]:
        stack = str(stack or "").strip().lower()
        if not stack:
            return {"ok": True, "available": False, "message": "未识别安装栈，跳过离线依赖下载"}
        payload = self.manifest()
        wheels = payload.get("wheels") or {}
        entry = wheels.get(stack) if isinstance(wheels, dict) else None
        if not isinstance(entry, dict):
            return {
                "ok": True,
                "available": False,
                "message": f"魔搭仓库没有 {stack} 的离线 Python 依赖包",
            }
        sha = _entry_sha(entry)
        final = self._cache_dir / "wheels" / sha[:16]
        if (final / "wheelhouse.json").is_file():
            return {"ok": True, "available": True, "path": final, "skipped": True}
        name = Path(_safe_remote_path(entry.get("file"))).name
        archive = self._cache_dir / "packages" / sha[:16] / name
        self._download_entry(entry, archive, f"{stack} 离线 Python 依赖", on_progress)
        staging = self._cache_dir / "wheels" / f".{sha[:16]}-{uuid.uuid4().hex[:8]}"
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        try:
            _safe_extract(archive, staging)
            if not (staging / "wheelhouse.json").is_file():
                raise EnginePackageError(
                    f"{stack} 离线依赖包缺少 wheelhouse.json"
                )
            if final.exists():
                shutil.rmtree(final, ignore_errors=True)
            staging.rename(final)
        except EnginePackageError:
            raise
        except (OSError, zipfile.BadZipFile) as exc:
            raise EnginePackageError(f"解压 {stack} 离线依赖失败：{exc}") from exc
        finally:
            shutil.rmtree(staging, ignore_errors=True)
        if on_progress is not None:
            on_progress("100", f"{stack} 离线 Python 依赖已就绪")
        return {"ok": True, "available": True, "path": final}
