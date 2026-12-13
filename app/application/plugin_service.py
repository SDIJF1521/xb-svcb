"""用户扩展插件服务。

插件包是 zip（扩展名可为 .xbplugin），清单中的页面使用受限声明式组件渲染。
前端插件不会执行包内 JavaScript；Python 和混合插件由独立 venv 中的 Worker
运行可信的 Python 入口，并继承当前用户权限。进程和依赖隔离不是安全沙箱。
"""

from __future__ import annotations

import base64
import copy
import json
import mimetypes
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
import zipfile
from datetime import datetime
from pathlib import Path
from pathlib import PurePosixPath
from typing import Any, Callable

import httpx

import config
from .plugin_market import (
    is_github_url,
    is_trusted_url,
    is_valid_id,
    market_records,
    mirror_candidates,
    normalise_market_item,
    parse_market_payload,
)
from .adapters import plugin_environments
from .ports import PluginEnvironmentPort, SettingsRepository


_MANIFEST_NAME = "xb-svcb-plugin.json"
_MAX_BUNDLE_BYTES = 20 * 1024 * 1024
_MAX_MANIFEST_BYTES = 512 * 1024
_MAX_UNPACKED_BYTES = 50 * 1024 * 1024
_MAX_FRONTEND_ENTRY_BYTES = 2 * 1024 * 1024
_MAX_FRONTEND_ASSET_BYTES = 10 * 1024 * 1024
_MAX_PYTHON_ENTRY_BYTES = 2 * 1024 * 1024
_MAX_REQUIREMENTS_BYTES = 128 * 1024
_ALLOWED_COMPONENTS = {"text", "number", "select", "switch", "textarea"}
_ALLOWED_ACTIONS = {"message", "create_work", "python"}
_ALLOWED_RUNTIMES = {"frontend", "python", "hybrid"}
_ALLOWED_PERMISSIONS = {
    "python.execute", "filesystem.plugin", "filesystem.data", "network",
    "process", "environment",
}
_ALLOWED_PARAMS = {
    "pitch", "f0_method", "index_rate", "rms_mix", "uvr_model", "diffusion_ratio",
    "device", "protect", "filter_radius", "rvc_version", "rvc_formant",
    "ddsp_infer_steps",
    "ddsp_formant_shift", "speaker",
    "auto_high_pitch_guard", "high_pitch_guard_rounds", "high_pitch_threshold", "f0_filter_threshold",
    "manual_params_enabled",
}

# 安装阶段名（前端按这些 key 显示「创建虚拟环境 / 安装依赖」等文案）。
_STAGE_DOWNLOAD = "download"
_STAGE_PREPARE = "prepare"
_STAGE_VENV = "venv"
_STAGE_DEPENDENCIES = "dependencies"
_STAGE_VERIFY = "verify"
_STAGE_ENVIRONMENT = "environment"
_STAGE_DONE = "done"
# 阶段开始时进度条至少推进到的最小百分比（下载本身占 0-70）。
_STAGE_FLOOR = {
    _STAGE_DOWNLOAD: 0,
    _STAGE_PREPARE: 72,
    _STAGE_VENV: 78,
    _STAGE_DEPENDENCIES: 86,
    _STAGE_VERIFY: 97,
    _STAGE_ENVIRONMENT: 99,
    _STAGE_DONE: 100,
}
_DOWNLOAD_PCT_CEILING = 70
_DEPENDENCIES_PCT_CEILING = 96
# 已结束任务只保留最近这么多条：传输中心列表不能随使用时长无限增长。
_MAX_FINISHED_DOWNLOAD_JOBS = 40
# 后台任务超过这个时间没有进度更新就判定为卡死，释放卡片上的下载按钮。
_JOB_STALL_SECONDS = 45 * 60

StageCallback = Callable[[str, str], None]



class _BundleTooLarge(Exception):
    """下载中途就超过 20 MB：立刻停手，不把整包读进内存。"""


def _content_length(response: Any) -> int:
    """响应头里的总大小（拿不到时返回 0，进度退化为「已下载多少」）。"""
    try:
        return max(0, int(response.headers.get("content-length") or 0))
    except (TypeError, ValueError):
        return 0


def _size_label(value: int) -> str:
    if value >= 1024 * 1024:
        return f"{value / (1024 * 1024):.1f} MB"
    if value >= 1024:
        return f"{value / 1024:.0f} KB"
    return f"{value} B"


class PluginService:
    """安装、配置和执行可审计的声明式插件。"""

    def __init__(
        self,
        settings: SettingsRepository,
        environments: PluginEnvironmentPort | None = None,
    ) -> None:
        self._settings = settings
        self._environments = environments or plugin_environments()
        self._lock = threading.RLock()
        # 单个插件的安装 / 卸载 / 启用停用 / Python 动作串行执行；不同插件互不阻塞。
        # 用 RLock 是因为 set_enabled 会先拿到插件锁再调用 _run_python。
        self._operation_locks: dict[str, threading.RLock] = {}
        # 商城插件包下载任务（后台线程 + 进度），供插件页与传输中心展示。
        self._jobs_lock = threading.RLock()
        self._download_jobs: dict[str, dict[str, Any]] = {}
        config.PLUGINS_DIR.mkdir(parents=True, exist_ok=True)
        config.PLUGIN_DATA_DIR.mkdir(parents=True, exist_ok=True)

    def _operation_lock(self, plugin_id: str) -> threading.RLock:
        """取某个插件的操作锁（同一插件串行，不同插件并行）。"""
        with self._lock:
            lock = self._operation_locks.get(plugin_id)
            if lock is None:
                lock = threading.RLock()
                self._operation_locks[plugin_id] = lock
            return lock

    @staticmethod
    def _notify_stage(on_stage: StageCallback | None, stage: str, message: str) -> None:
        """转发安装阶段进度；回调异常不能打断真正的安装流程。"""
        if on_stage is None:
            return
        try:
            on_stage(stage, message)
        except Exception:  # noqa: BLE001 - 进度展示失败与安装无关
            pass

    @staticmethod
    def _is_internal_dir(folder: Path) -> bool:
        """插件目录下的隐藏目录是安装暂存 / 备份，不是已安装插件。"""
        return folder.name.startswith(".")

    def _staging_parent(self) -> Path:
        parent = config.PLUGINS_DIR / ".staging"
        parent.mkdir(parents=True, exist_ok=True)
        return parent

    def _backup_parent(self) -> Path:
        parent = config.PLUGINS_DIR / ".backup"
        parent.mkdir(parents=True, exist_ok=True)
        return parent

    def status(self) -> dict[str, Any]:
        saved = str(self._settings.get("plugin_market_url", "") or "").strip()
        default = str(config.PLUGIN_MARKET_DEFAULT_URL or "").strip()
        return {
            "enabled": bool(self._settings.get("plugins_enabled", False)),
            # 留空即用默认商城；market_custom 让界面区分「自定义」与「默认」。
            "market_url": saved or default,
            "market_default": default,
            "market_custom": bool(saved and saved != default),
            "mirrors": [prefix for prefix in config.plugin_mirror_prefixes() if prefix],
            "development_dir": str(config.PLUGINS_DIR),
            "environment_dir": str(config.PLUGIN_ENVS_DIR),
            "security": "前端插件页面在沙箱 iframe 中运行；Python/混合插件使用各自的独立虚拟环境，但仍以当前用户权限执行代码，仅应安装和启用可信来源。",
        }

    def configure(self, payload: dict[str, Any]) -> dict[str, Any]:
        if "enabled" in payload:
            self._settings.set("plugins_enabled", bool(payload.get("enabled")))
        if "market_url" in payload:
            raw = str(payload.get("market_url") or "").strip()
            if raw and not is_trusted_url(raw):
                return {
                    "ok": False,
                    "error": "插件市场仅支持 GitHub HTTPS 地址或受信任镜像。",
                    **self.status(),
                }
            self._settings.set("plugin_market_url", raw)
        return {"ok": True, **self.status()}

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            states = self._states()
            result: list[dict[str, Any]] = []
            try:
                folders = sorted(config.PLUGINS_DIR.iterdir(), key=lambda item: item.name)
            except OSError:
                return result
            for folder in folders:
                if not folder.is_dir() or self._is_internal_dir(folder):
                    continue
                manifest = self._read_manifest(folder / _MANIFEST_NAME)
                if not manifest:
                    continue
                plugin_id = manifest["id"]
                state = states.get(plugin_id, {})
                result.append({
                    **manifest,
                    "installed": True,
                    "enabled": bool(state.get("enabled", False)),
                    "runtime_status": self._runtime_status(folder, manifest),
                    "last_error": str(state.get("last_error") or ""),
                    "path": str(folder),
                })
            return result

    def set_enabled(self, plugin_id: str, enabled: bool) -> bool:
        with self._operation_lock(plugin_id):
            with self._lock:
                plugin = self._plugin(plugin_id)
                if not plugin:
                    return False
                states = self._states()
                was_enabled = bool(states.get(plugin_id, {}).get("enabled", False))
                runtime_status = plugin.get("runtime_status") or {}
                if enabled and not runtime_status.get("ready", False):
                    states[plugin_id] = {
                        **states.get(plugin_id, {}),
                        "enabled": False,
                        "last_error": str(runtime_status.get("error") or "插件运行环境未就绪"),
                    }
                    self._settings.set("plugin_states", states)
                    return False
                is_python = plugin.get("runtime") in {"python", "hybrid"}
                enable_lifecycle = bool(enabled and not was_enabled and is_python)
                disable_lifecycle = bool(not enabled and was_enabled and is_python)
            # 生命周期回调可能执行任意 Python（耗时不可控）：放在服务锁外，
            # 否则插件列表 / 其它插件操作会被一起卡住。
            if enable_lifecycle:
                lifecycle = self._run_python(plugin, "lifecycle", "on_enable")
                if not lifecycle.get("ok"):
                    with self._lock:
                        states = self._states()
                        states[plugin_id] = {
                            **states.get(plugin_id, {}),
                            "enabled": False,
                            "last_error": str(lifecycle.get("error") or "Python 插件启用失败"),
                        }
                        self._settings.set("plugin_states", states)
                    return False
            with self._lock:
                states = self._states()
                states[plugin_id] = {
                    **states.get(plugin_id, {}),
                    "enabled": enabled,
                    "last_error": "",
                }
                self._settings.set("plugin_states", states)
            if disable_lifecycle:
                self._run_python(plugin, "lifecycle", "on_disable")
            return True

    def install_bundle(
        self,
        path: str,
        *,
        on_stage: StageCallback | None = None,
    ) -> dict[str, Any]:
        source = Path(str(path or "")).expanduser()
        if not source.exists() or not source.is_file():
            return {"ok": False, "error": "插件包不存在。"}
        if source.stat().st_size > _MAX_BUNDLE_BYTES:
            return {"ok": False, "error": "插件包超过 20 MB 限制。"}
        staging: Path | None = None
        backup: Path | None = None
        target: Path | None = None
        manifest: dict[str, Any] | None = None
        environment_token = ""
        files_replaced = False
        try:
            with zipfile.ZipFile(source) as archive:
                if sum(member.file_size for member in archive.infolist()) > _MAX_UNPACKED_BYTES:
                    return {"ok": False, "error": "插件包解压后超过 50 MB 限制。"}
                manifest_member = self._manifest_member(archive)
                if not manifest_member:
                    return {"ok": False, "error": "插件包缺少 xb-svcb-plugin.json。"}
                manifest = self._parse_manifest(archive.read(manifest_member))
                if not manifest:
                    return {"ok": False, "error": "插件清单格式无效。"}
                target = config.PLUGINS_DIR / manifest["id"]
                staging = Path(tempfile.mkdtemp(prefix="install-", dir=self._staging_parent()))
                for member in archive.infolist():
                    member_name = str(member.filename or "").replace("\\", "/")
                    destination = (staging / member_name).resolve()
                    if staging.resolve() not in destination.parents and destination != staging.resolve():
                        raise ValueError("插件包包含非法路径")
                    if member.is_dir():
                        continue
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(member) as src, destination.open("wb") as dst:
                        shutil.copyfileobj(src, dst)
                normalized_manifest_member = manifest_member.replace("\\", "/")
                manifest_path = staging / normalized_manifest_member
                if manifest_path.parent != staging:
                    normalized = Path(tempfile.mkdtemp(prefix="install-", dir=self._staging_parent()))
                    shutil.copytree(manifest_path.parent, normalized, dirs_exist_ok=True)
                    shutil.rmtree(staging, ignore_errors=True)
                    staging = normalized
                frontend_entry = str(((manifest.get("frontend") or {}).get("entry") or "")).strip()
                if frontend_entry:
                    frontend_path = self._safe_plugin_file(staging, frontend_entry, {".html", ".htm"})
                    if not frontend_path:
                        raise ValueError("插件前端入口不存在或路径非法")
                    if frontend_path.stat().st_size > _MAX_FRONTEND_ENTRY_BYTES:
                        raise ValueError("插件前端入口超过 2 MB 限制")
                python_entry = str(((manifest.get("python") or {}).get("entry") or "")).strip()
                if python_entry:
                    python_path = self._safe_plugin_file(staging, python_entry, {".py"})
                    if not python_path:
                        raise ValueError("Python 插件入口不存在或路径非法")
                    if python_path.stat().st_size > _MAX_PYTHON_ENTRY_BYTES:
                        raise ValueError("Python 插件入口超过 2 MB 限制")
                requirements = str(((manifest.get("python") or {}).get("requirements") or "")).strip()
                if requirements:
                    requirements_path = self._safe_plugin_file(staging, requirements, {".txt"})
                    if not requirements_path:
                        raise ValueError("Python 插件 requirements 文件不存在或路径非法")
                    if requirements_path.stat().st_size > _MAX_REQUIREMENTS_BYTES:
                        raise ValueError("Python 插件 requirements 文件超过 128 KB 限制")
            plugin_id = str(manifest["id"])
            self._notify_stage(on_stage, _STAGE_PREPARE, "校验插件包完成，准备运行环境…")
            # 同一插件的安装串行执行；不同插件可以并行，安装期间列表 / 其它插件操作不被阻塞。
            with self._operation_lock(plugin_id):
                prepared = self._environments.prepare(
                    plugin_id, staging, manifest, on_stage=on_stage
                )
                if not prepared.get("ok"):
                    raise ValueError(str(prepared.get("error") or "插件环境配置失败"))
                environment_token = str(prepared.get("transaction") or "")
                if not environment_token:
                    raise ValueError("插件环境事务无效")
                with self._lock:
                    if target.exists():
                        backup = Path(
                            tempfile.mkdtemp(prefix=f"{plugin_id}-", dir=self._backup_parent())
                        )
                        backup.rmdir()
                        target.replace(backup)
                    staging.replace(target)
                    files_replaced = True
                # 提交会删除旧环境的备份目录，耗时可能较长：放在服务锁外执行。
                committed = self._environments.commit(plugin_id, environment_token)
                if not committed.get("ok"):
                    raise ValueError(str(committed.get("error") or "插件环境提交失败"))
                environment_token = ""
                with self._lock:
                    states = self._states()
                    states[plugin_id] = {
                        **states.get(plugin_id, {}),
                        "enabled": False,
                        "last_error": "",
                    }
                    self._settings.set("plugin_states", states)
        except (OSError, ValueError, zipfile.BadZipFile) as exc:
            detail = str(exc)
            if environment_token and target is not None:
                rolled_back = self._environments.rollback(target.name, environment_token)
                if not rolled_back.get("ok"):
                    detail += f"；{rolled_back.get('error')}"
            if files_replaced and target is not None:
                shutil.rmtree(target, ignore_errors=True)
            if backup and backup.exists() and target is not None and not target.exists():
                try:
                    backup.replace(target)
                except OSError as restore_error:
                    detail += f"；恢复旧插件文件失败：{restore_error}"
            if staging is not None:
                shutil.rmtree(staging, ignore_errors=True)
            return {"ok": False, "error": f"无法安装插件：{detail}"}
        if staging is not None and staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        if backup:
            shutil.rmtree(backup, ignore_errors=True)
        installed = self._plugin(str(manifest["id"]))
        environment = (installed or {}).get("runtime_status") or {}
        message = (
            f"插件及独立 Python 环境已安装到：{environment.get('path')}"
            if environment.get("managed")
            else f"插件已安装到：{installed.get('path') if installed else target}"
        )
        return {"ok": True, "plugin": installed, "message": message}

    def _runtime_status(self, folder: Path, manifest: dict[str, Any]) -> dict[str, Any]:
        """Return cheap, side-effect-free diagnostics for the plugin list UI."""
        runtime = str(manifest.get("runtime") or "frontend")
        if runtime not in {"python", "hybrid"}:
            return self._environments.status(manifest["id"], folder, manifest)
        raw_python = manifest.get("python")
        python_config = raw_python if isinstance(raw_python, dict) else {}
        entry = str(python_config.get("entry") or "").strip()
        entry_path = PluginService._safe_plugin_file(folder, entry, {".py"})
        if not entry_path:
            return {"ready": False, "error": "Python 入口不存在或路径非法"}
        try:
            if entry_path.stat().st_size > _MAX_PYTHON_ENTRY_BYTES:
                return {"ready": False, "error": "Python 入口超过 2 MB 限制"}
        except OSError:
            return {"ready": False, "error": "无法读取 Python 入口"}
        requirements = str(python_config.get("requirements") or "").strip()
        if requirements and not PluginService._safe_plugin_file(folder, requirements, {".txt"}):
            return {"ready": False, "error": "Python requirements 文件不存在或路径非法"}
        vendor = (str(python_config.get("vendor") or "vendor").strip() or "vendor").replace("\\", "/")
        vendor_path = (folder / vendor).resolve()
        folder_root = folder.resolve()
        if folder_root not in vendor_path.parents and vendor_path != folder_root:
            return {"ready": False, "error": "Python vendor 路径非法"}
        if vendor_path.exists() and not vendor_path.is_dir():
            return {"ready": False, "error": "Python vendor 不是目录"}
        if not config.PLUGIN_WORKER.is_file() or not config.PLUGIN_SDK_DIR.is_dir():
            return {"ready": False, "error": "宿主 Python Worker 或 SDK 缺失"}
        return self._environments.status(manifest["id"], folder, manifest)

    def install_bundle_bytes(self, name: str, data: bytes) -> dict[str, Any]:
        if not data:
            return {"ok": False, "error": "插件包为空。"}
        if len(data) > _MAX_BUNDLE_BYTES:
            return {"ok": False, "error": "插件包超过 20 MB 限制。"}
        suffix = ".zip" if str(name or "").lower().endswith(".zip") else ".xbplugin"
        temporary = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
        try:
            with temporary:
                temporary.write(data)
            return self.install_bundle(temporary.name)
        finally:
            Path(temporary.name).unlink(missing_ok=True)

    def install_from_market(
        self,
        url: str,
        *,
        on_progress: Any = None,
        on_stage: StageCallback | None = None,
    ) -> dict[str, Any]:
        """从市场条目下载插件包并安装。

        与索引一样按「直连 → 镜像」依次尝试：GitHub Releases 的资产下载在国内
        常被 DNS 污染/墙掉，镜像只换传输路径，包内容仍来自同一个 GitHub 地址。
        ``on_progress(downloaded, total)`` 用于把下载进度反馈给调用方；
        ``on_stage(stage, message)`` 上报「校验插件包 / 创建虚拟环境 / 安装依赖」
        等后续阶段，下载完成后进度条不会停在 100% 假装完成。
        """
        raw = str(url or "").strip()
        if not is_trusted_url(raw):
            return {"ok": False, "error": "仅允许从 GitHub HTTPS 或受信任镜像安装插件。"}
        attempts: list[str] = []
        for candidate in mirror_candidates(raw, config.plugin_mirror_prefixes()):
            downloaded: Path | None = None
            try:
                self._notify_stage(on_stage, _STAGE_DOWNLOAD, "连接下载地址…")
                with httpx.Client(timeout=30, follow_redirects=True) as client:
                    with client.stream("GET", candidate) as response:
                        response.raise_for_status()
                        if not is_trusted_url(str(response.url)):
                            attempts.append(f"{candidate}: 跳转到了不受信任的站点")
                            continue
                        total = _content_length(response)
                        with tempfile.NamedTemporaryFile(
                            suffix=".xbplugin", delete=False
                        ) as handle:
                            downloaded = Path(handle.name)
                            received = 0
                            for chunk in response.iter_bytes(64 * 1024):
                                handle.write(chunk)
                                received += len(chunk)
                                if received > _MAX_BUNDLE_BYTES:
                                    raise _BundleTooLarge
                                if callable(on_progress):
                                    on_progress(received, total)
                if downloaded.read_bytes()[:2] != b"PK":
                    attempts.append(f"{candidate}: 返回内容不是插件包")
                    downloaded.unlink(missing_ok=True)
                    downloaded = None
                    continue
                self._notify_stage(on_stage, _STAGE_PREPARE, "下载完成，校验并解压插件包…")
                try:
                    return self.install_bundle(str(downloaded), on_stage=on_stage)
                finally:
                    downloaded.unlink(missing_ok=True)
            except _BundleTooLarge:
                if downloaded is not None:
                    downloaded.unlink(missing_ok=True)
                return {"ok": False, "error": "插件包超过 20 MB 限制。"}
            except httpx.HTTPError as exc:
                if downloaded is not None:
                    downloaded.unlink(missing_ok=True)
                attempts.append(f"{candidate}: {exc}")
        reason = attempts[-1] if attempts else "未知错误"
        return {"ok": False, "error": f"下载插件包失败（已尝试 {len(attempts)} 个地址）：{reason}"}

    # ---- 后台下载任务（供插件页内联进度 + 传输中心展示）----
    def _prune_download_jobs_locked(self, now: float) -> None:
        """清理卡死任务与过旧记录，保证轮询负载不会随使用时长增长。

        调用方必须已持有 ``_jobs_lock``。卡死判定只看「多久没有进度更新」，
        因此长时间安装依赖（pip 仍在输出）不会被误杀。
        """
        for job in self._download_jobs.values():
            if job.get("status") != "running":
                continue
            updated = float(job.get("updated_at") or 0)
            if updated and now - updated > _JOB_STALL_SECONDS:
                job.update(
                    status="failed",
                    stage="failed",
                    error="安装任务长时间无响应，请重试。",
                    updated_at=now,
                )
        finished = [
            job for job in self._download_jobs.values() if job.get("status") != "running"
        ]
        if len(finished) <= _MAX_FINISHED_DOWNLOAD_JOBS:
            return
        finished.sort(key=lambda item: (str(item.get("created_at") or ""), str(item.get("key") or "")))
        for job in finished[: len(finished) - _MAX_FINISHED_DOWNLOAD_JOBS]:
            self._download_jobs.pop(job["key"], None)

    def start_market_install(self, url: str, title: str = "") -> dict[str, Any]:
        """后台下载并安装商城插件，立即返回任务 key。"""
        raw = str(url or "").strip()
        if not is_trusted_url(raw):
            return {"ok": False, "error": "仅允许从 GitHub HTTPS 或受信任镜像安装插件。"}
        key = f"plugin:{uuid.uuid4().hex[:12]}"
        name = str(title or "").strip() or Path(raw.split("?", 1)[0]).name or "插件包"
        now = time.time()
        with self._jobs_lock:
            self._prune_download_jobs_locked(now)
            # 同一插件包已经在下载 / 安装：复用那条任务，避免用户连点产生重复下载。
            for existing in self._download_jobs.values():
                if existing.get("url") == raw and existing.get("status") == "running":
                    return {"ok": True, "key": existing["key"], "already": True}
            self._download_jobs[key] = {
                "key": key,
                "url": raw,
                "title": f"插件 · {name.removesuffix('.xbplugin').removesuffix('.zip')}",
                "status": "running",
                "stage": _STAGE_DOWNLOAD,
                "pct": 0,
                "msg": "准备下载…",
                "error": "",
                "result": None,
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "updated_at": now,
            }
        threading.Thread(
            target=self._run_market_install,
            args=(key, raw),
            name=f"plugin-download-{key}",
            daemon=True,
        ).start()
        return {"ok": True, "key": key}

    def _run_market_install(self, key: str, url: str) -> None:
        def _update(mutator: Callable[[dict[str, Any]], None]) -> None:
            with self._jobs_lock:
                job = self._download_jobs.get(key)
                if not job or job.get("status") != "running":
                    return
                mutator(job)

        def progress(received: int, total: int) -> None:
            def apply(job: dict[str, Any]) -> None:
                # 下载阶段只占进度条的前 70%，后面的校验 / 虚拟环境 / 依赖还有明确阶段。
                if total > 0:
                    scaled = int(received * _DOWNLOAD_PCT_CEILING / total)
                    job["pct"] = max(int(job.get("pct") or 0), min(_DOWNLOAD_PCT_CEILING, scaled))
                    job["msg"] = f"下载中 {_size_label(received)} / {_size_label(total)}"
                else:
                    job["msg"] = f"下载中 {_size_label(received)}"
                job["stage"] = _STAGE_DOWNLOAD
                job["updated_at"] = time.time()

            _update(apply)

        def stage(value: str, message: str) -> None:
            def apply(job: dict[str, Any]) -> None:
                job["stage"] = value
                job["msg"] = message
                job["updated_at"] = time.time()
                current = int(job.get("pct") or 0)
                floor = _STAGE_FLOOR.get(value, 0)
                if value == _STAGE_DEPENDENCIES:
                    # pip 输出每一行都算一次推进；封顶在 96%，最后的校验再收尾。
                    job["pct"] = min(_DEPENDENCIES_PCT_CEILING, max(current + 1, floor))
                else:
                    job["pct"] = max(current, floor)

            _update(apply)

        try:
            result = self.install_from_market(url, on_progress=progress, on_stage=stage)
        except Exception as exc:  # noqa: BLE001 - 后台任务要把异常写进任务里
            result = {"ok": False, "error": str(exc) or "插件下载失败"}
        now = time.time()
        with self._jobs_lock:
            job = self._download_jobs.get(key)
            if not job:
                return
            if result.get("ok"):
                job.update(
                    status="done",
                    stage=_STAGE_DONE,
                    pct=100,
                    msg=str(result.get("message") or "插件已安装"),
                    error="",
                    updated_at=now,
                    result={"plugin_id": (result.get("plugin") or {}).get("id", "")},
                )
            else:
                job.update(
                    status="failed",
                    stage="failed",
                    error=str(result.get("error") or "插件下载失败"),
                    updated_at=now,
                )

    def download_jobs(self) -> list[dict[str, Any]]:
        """传输中心用的任务列表（与其它服务保持一样的字段）。"""
        with self._jobs_lock:
            self._prune_download_jobs_locked(time.time())
            return [
                {
                    "key": job["key"],
                    "kind": "download",
                    "title": job["title"],
                    # 带上原始地址，插件页刷新后仍能把任务对回具体商城条目。
                    "url": job["url"],
                    "status": job["status"],
                    "stage": job.get("stage", ""),
                    "error": job["error"],
                    "pct": job["pct"],
                    "msg": job["msg"],
                    "phase": "plugin-download",
                    "created_at": job["created_at"],
                    "updated_at": job.get("updated_at", 0),
                    "result": job["result"],
                }
                for job in self._download_jobs.values()
            ]

    def download_progress(self, key: str) -> dict[str, Any]:
        with self._jobs_lock:
            job = self._download_jobs.get(str(key or ""))
            return dict(job) if job else {"ok": False, "error": "任务不存在", "key": key}

    def clear_download_job(self, key: str) -> bool:
        target = str(key or "")
        with self._jobs_lock:
            job = self._download_jobs.get(target)
            if not job or job.get("status") == "running":
                return False
            self._download_jobs.pop(target, None)
            return True

    def uninstall(self, plugin_id: str) -> bool:
        with self._operation_lock(plugin_id):
            with self._lock:
                plugin = self._plugin(plugin_id)
                if not plugin:
                    return False
            # 删除独立环境（可能包含上百 MB 的 venv）不占用服务锁，避免列表卡住。
            removed = self._environments.remove(plugin_id)
            if not removed.get("ok"):
                with self._lock:
                    self._set_last_error(
                        plugin_id, str(removed.get("error") or "插件环境删除失败")
                    )
                return False
            try:
                shutil.rmtree(Path(plugin["path"]))
                shutil.rmtree(config.PLUGIN_DATA_DIR / plugin_id, ignore_errors=True)
            except OSError as exc:
                with self._lock:
                    self._set_last_error(plugin_id, f"插件文件删除失败：{exc}")
                return False
            with self._lock:
                states = self._states()
                states.pop(plugin_id, None)
                self._settings.set("plugin_states", states)
            return True

    def _market_url(self) -> str:
        """当前生效的市场索引地址（设置留空时用默认商城）。"""
        saved = str(self._settings.get("plugin_market_url", "") or "").strip()
        return saved or str(config.PLUGIN_MARKET_DEFAULT_URL or "").strip()

    def fetch_market(self) -> dict[str, Any]:
        """拉取并解析插件市场索引。

        直连 ``raw.githubusercontent.com`` 在国内常被 DNS 污染，所以按
        「直连 → 镜像前缀 → jsDelivr」的顺序逐个尝试；任一候选拿到可解析的索引
        就返回，并带上实际使用的地址。全部失败时把每次尝试的原因带回去，
        界面据此给出可操作的提示。
        """
        url = self._market_url()
        if not url:
            return {"ok": False, "error": "请先填写插件市场索引地址。", "items": []}
        if not is_trusted_url(url):
            return {
                "ok": False,
                "error": "插件市场仅支持 GitHub HTTPS 地址或受信任镜像。",
                "items": [],
            }
        candidates = mirror_candidates(
            url, config.plugin_mirror_prefixes(), include_jsdelivr=True
        )
        attempts: list[dict[str, str]] = []
        for candidate in candidates:
            try:
                response = httpx.get(candidate, timeout=20, follow_redirects=True)
                response.raise_for_status()
                if not is_trusted_url(str(response.url)):
                    attempts.append({"url": candidate, "error": "跳转到了不受信任的站点"})
                    continue
                text = response.text
                if len(text.encode("utf-8", "ignore")) > config.PLUGIN_MAX_INDEX_BYTES:
                    attempts.append({"url": candidate, "error": "索引文件过大"})
                    continue
                payload = parse_market_payload(text)
            except httpx.HTTPError as exc:
                attempts.append({"url": candidate, "error": f"网络错误：{exc}"})
                continue
            except ValueError as exc:
                attempts.append({"url": candidate, "error": f"索引格式无效：{exc}"})
                continue
            items: list[dict[str, Any]] = []
            for record in market_records(payload):
                normalized = normalise_market_item(record)
                if normalized:
                    items.append(normalized)
            return {
                "ok": True,
                "items": items,
                "total": len(items),
                "source_url": candidate,
                "mirrored": candidate != url,
                "attempts": attempts,
            }
        reason = attempts[-1]["error"] if attempts else "未知错误"
        return {
            "ok": False,
            "error": f"读取插件市场失败（已尝试 {len(candidates)} 个地址）：{reason}",
            "items": [],
            "attempts": attempts,
        }

    def apply_before_create(self, payload: dict[str, Any]) -> dict[str, Any]:
        """将已启用插件声明的安全参数补丁合并到翻唱创建请求。"""
        if not self.status()["enabled"]:
            return payload
        result = copy.deepcopy(payload)
        params = result.setdefault("params", {})
        if not isinstance(params, dict):
            params = result["params"] = {}
        for plugin in self.list():
            if not plugin.get("enabled"):
                continue
            patch = ((plugin.get("workflow") or {}).get("before_create") or {}).get("params", {})
            if isinstance(patch, dict):
                for key, value in patch.items():
                    if key in _ALLOWED_PARAMS and key not in params:
                        params[key] = value
            if plugin.get("runtime") in {"python", "hybrid"}:
                response = self._run_python(
                    plugin, "hook", "before_create", payload=result
                )
                candidate = response.get("payload") if response.get("ok") else None
                if isinstance(candidate, dict):
                    result = candidate
        return result

    def run_action(self, plugin_id: str, action_id: str, values: dict[str, Any]) -> dict[str, Any]:
        if not self.status()["enabled"]:
            return {"ok": False, "error": "插件功能当前未开启。"}
        plugin = self._plugin(plugin_id)
        if not plugin or not plugin.get("enabled"):
            return {"ok": False, "error": "插件未安装或未启用。"}
        action = next((item for item in plugin.get("actions", []) if item.get("id") == action_id), None)
        if not action:
            return {"ok": False, "error": "插件动作不存在。"}
        action_type = action.get("type")
        if action_type == "message":
            return {
                "ok": True,
                "type": "message",
                "message": self._interpolate(str(action.get("message") or "操作已完成。"), values),
            }
        if action_type == "create_work":
            template = action.get("payload", {})
            if not isinstance(template, dict):
                return {"ok": False, "error": "插件任务模板无效。"}
            # 可替换字段必须明确写成 {{fieldId}}，不会解释表达式或执行代码。
            payload = self._interpolate(template, values)
            # 页面收到 payload 后会调用正式 create_work；流程钩子统一在那里执行一次。
            return {"ok": True, "type": "create_work", "payload": payload}
        if action_type == "python":
            return self._run_python(
                plugin, "action", str(action.get("handler") or action_id), values=values
            )
        return {"ok": False, "error": "不支持的插件动作。"}

    def frontend_document(self, plugin_id: str) -> dict[str, Any]:
        if not self.status()["enabled"]:
            return {"ok": False, "error": "插件功能当前未开启。"}
        plugin = self._plugin(plugin_id)
        if not plugin or not plugin.get("enabled"):
            return {"ok": False, "error": "插件未安装或未启用。"}
        entry = str(((plugin.get("frontend") or {}).get("entry") or "")).strip()
        if not entry:
            return {"ok": False, "error": "插件未声明 frontend.entry。"}
        path = self._safe_plugin_file(Path(plugin["path"]), entry, {".html", ".htm"})
        if not path:
            return {"ok": False, "error": "插件前端入口不存在或路径非法。"}
        try:
            if path.stat().st_size > _MAX_FRONTEND_ENTRY_BYTES:
                return {"ok": False, "error": "插件前端入口超过 2 MB 限制。"}
            html = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return {"ok": False, "error": "无法读取插件前端入口。"}
        return {"ok": True, "entry": entry, "html": html}

    def frontend_asset_data(self, plugin_id: str, asset_path: str) -> dict[str, Any]:
        if not self.status()["enabled"]:
            return {"ok": False, "error": "插件功能当前未开启。"}
        plugin = self._plugin(plugin_id)
        if not plugin or not plugin.get("enabled"):
            return {"ok": False, "error": "插件未安装或未启用。"}
        path = self._safe_plugin_file(Path(plugin["path"]), str(asset_path or ""), None)
        if not path:
            return {"ok": False, "error": "插件资源不存在或路径非法。"}
        try:
            if path.stat().st_size > _MAX_FRONTEND_ASSET_BYTES:
                return {"ok": False, "error": "插件资源超过 10 MB 限制。"}
            data = path.read_bytes()
        except OSError:
            return {"ok": False, "error": "无法读取插件资源。"}
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        encoded = base64.b64encode(data).decode("ascii")
        return {"ok": True, "name": path.name, "mime": mime, "data": f"data:{mime};base64,{encoded}"}

    def _plugin(self, plugin_id: str) -> dict[str, Any] | None:
        return next((item for item in self.list() if item.get("id") == plugin_id), None)

    def _states(self) -> dict[str, dict[str, Any]]:
        value = self._settings.get("plugin_states", {})
        return value if isinstance(value, dict) else {}

    def _set_last_error(self, plugin_id: str, message: str) -> None:
        states = self._states()
        states[plugin_id] = {**states.get(plugin_id, {}), "last_error": message}
        self._settings.set("plugin_states", states)

    @staticmethod
    def _manifest_member(archive: zipfile.ZipFile) -> str | None:
        matches = []
        for item in archive.infolist():
            name = str(item.filename or "").replace("\\", "/").rstrip("/")
            if name and PurePosixPath(name).name == _MANIFEST_NAME:
                matches.append(item.filename)
        return matches[0] if len(matches) == 1 else None

    def _read_manifest(self, path: Path) -> dict[str, Any] | None:
        try:
            return self._parse_manifest(path.read_bytes())
        except OSError:
            return None

    def _parse_manifest(self, raw: bytes) -> dict[str, Any] | None:
        if len(raw) > _MAX_MANIFEST_BYTES:
            return None
        try:
            item = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        if not isinstance(item, dict) or not is_valid_id(str(item.get("id") or "")):
            return None
        if not all(isinstance(item.get(key), str) and item[key].strip() for key in ("name", "version")):
            return None
        pages = item.get("pages", [])
        actions = item.get("actions", [])
        if not isinstance(pages, list) or not isinstance(actions, list):
            return None
        if any(not self._valid_page(page) for page in pages if isinstance(page, dict)) or any(not isinstance(page, dict) for page in pages):
            return None
        if any(not self._valid_action(action) for action in actions if isinstance(action, dict)) or any(not isinstance(action, dict) for action in actions):
            return None
        runtime = str(item.get("runtime") or "frontend")
        raw_python = item.get("python")
        python_config = raw_python if isinstance(raw_python, dict) else {}
        raw_frontend = item.get("frontend")
        frontend_config = raw_frontend if isinstance(raw_frontend, dict) else {}
        permissions = item.get("permissions", [])
        if runtime not in _ALLOWED_RUNTIMES:
            return None
        if runtime in {"python", "hybrid"}:
            entry = str(python_config.get("entry") or "").strip()
            if not self._valid_relative_file(entry, {".py"}):
                return None
        frontend_entry = str(frontend_config.get("entry") or "").strip()
        if frontend_entry:
            if not self._valid_relative_file(frontend_entry, {".html", ".htm"}):
                return None
        requirements = str(python_config.get("requirements") or "").strip()
        if requirements and not self._valid_relative_file(requirements, {".txt"}):
            return None
        vendor = str(python_config.get("vendor") or "").strip()
        if vendor and not self._valid_relative_directory(vendor):
            return None
        environment = str(python_config.get("environment") or "").strip()
        if environment and environment not in {"isolated", "bundled"}:
            return None
        if not isinstance(permissions, list) or any(value not in _ALLOWED_PERMISSIONS for value in permissions):
            return None
        if runtime in {"python", "hybrid"} and "python.execute" not in permissions:
            return None
        return {
            "id": item["id"], "name": item["name"].strip()[:80], "version": item["version"].strip()[:32],
            "description": str(item.get("description") or "").strip()[:400], "author": str(item.get("author") or "").strip()[:80],
            "runtime": runtime, "python": python_config, "frontend": {"entry": frontend_entry} if frontend_entry else {},
            "permissions": permissions,
            "pages": pages, "actions": actions, "workflow": item.get("workflow") if isinstance(item.get("workflow"), dict) else {},
        }

    @staticmethod
    def _valid_page(page: dict[str, Any]) -> bool:
        if not is_valid_id(str(page.get("id") or "")) or not str(page.get("title") or "").strip():
            return False
        fields = page.get("fields", [])
        return isinstance(fields, list) and all(
            isinstance(field, dict) and is_valid_id(str(field.get("id") or ""))
            and field.get("type") in _ALLOWED_COMPONENTS for field in fields
        )

    @staticmethod
    def _valid_action(action: dict[str, Any]) -> bool:
        if not (
            is_valid_id(str(action.get("id") or ""))
            and action.get("type") in _ALLOWED_ACTIONS
            and bool(str(action.get("label") or "").strip())
        ):
            return False
        return action.get("type") != "python" or bool(
            re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]{0,63}", str(action.get("handler") or ""))
        )

    def _run_python(
        self,
        plugin: dict[str, Any],
        operation: str,
        name: str,
        *,
        values: dict[str, Any] | None = None,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        # 只串行同一插件的操作；Python 动作可能跑很久，不能占着服务锁阻塞列表。
        with self._operation_lock(str(plugin.get("id") or "")):
            return self._run_python_request(
                plugin, operation, name, values=values, payload=payload
            )

    def _run_python_request(
        self,
        plugin: dict[str, Any],
        operation: str,
        name: str,
        *,
        values: dict[str, Any] | None = None,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        runtime_status = self._runtime_status(Path(plugin["path"]), plugin)
        if not runtime_status.get("ready"):
            return {"ok": False, "error": str(runtime_status.get("error") or "插件环境未就绪")}
        python = self._environments.python(plugin["id"])
        if python is None:
            return {"ok": False, "error": "插件独立虚拟环境缺少 Python 解释器，请重新安装插件。"}
        if not config.PLUGIN_WORKER.is_file() or not config.PLUGIN_SDK_DIR.is_dir():
            return {"ok": False, "error": "Python 插件 Worker 或 SDK 缺失。"}
        plugin_dir = Path(plugin["path"]).resolve()
        raw_python = plugin.get("python")
        python_config = raw_python if isinstance(raw_python, dict) else {}
        entry = (plugin_dir / str(python_config.get("entry") or "")).resolve()
        if plugin_dir not in entry.parents or not entry.is_file():
            return {"ok": False, "error": "Python 插件入口不存在或路径非法。"}
        try:
            if entry.stat().st_size > _MAX_PYTHON_ENTRY_BYTES:
                return {"ok": False, "error": "Python 插件入口超过 2 MB 限制。"}
        except OSError:
            return {"ok": False, "error": "无法读取 Python 插件入口。"}
        requirements = str(python_config.get("requirements") or "").strip()
        requirements_path = self._safe_plugin_file(plugin_dir, requirements, {".txt"}) if requirements else None
        if requirements and not requirements_path:
            return {"ok": False, "error": "Python 插件 requirements 文件不存在或路径非法。"}
        vendor = (str(python_config.get("vendor") or "vendor").strip() or "vendor").replace("\\", "/")
        vendor_path = (plugin_dir / vendor).resolve()
        if plugin_dir not in vendor_path.parents and vendor_path != plugin_dir:
            return {"ok": False, "error": "Python 插件 vendor 路径非法。"}
        if vendor_path.exists() and not vendor_path.is_dir():
            return {"ok": False, "error": "Python 插件 vendor 不是目录。"}
        request = {
            "sdk_path": str(config.PLUGIN_SDK_DIR),
            "plugin_id": plugin["id"],
            "plugin_dir": str(plugin_dir),
            "data_dir": str(config.PLUGIN_DATA_DIR / plugin["id"]),
            "entry": str(entry),
            "vendor_path": str(vendor_path) if vendor_path.is_dir() else "",
            "requirements_path": str(requirements_path) if requirements_path else "",
            "environment_dir": str(python.parent.parent),
            "python_executable": str(python),
            "operation": operation,
            "name": name,
            "values": values or {},
            "payload": payload or {},
        }
        try:
            env = os.environ.copy()
            # The selected venv owns site-packages. Global Python paths and user
            # packages stay invisible, while console subprocesses inherit this venv.
            env.pop("PYTHONHOME", None)
            env.pop("PYTHONPATH", None)
            env.update({
                "PYTHONNOUSERSITE": "1",
                "PYTHONUTF8": "1",
                "PYTHONIOENCODING": "utf-8",
                "VIRTUAL_ENV": str(python.parent.parent),
                "PATH": str(python.parent) + os.pathsep + str(env.get("PATH") or ""),
                "XB_PLUGIN_ID": str(plugin["id"]),
            })
            completed = subprocess.run(
                [
                    str(python),
                    "-I",
                    "-X",
                    "utf8",
                    str(config.PLUGIN_WORKER),
                ],
                input=json.dumps(request, ensure_ascii=False),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
                cwd=plugin_dir,
                env=env,
                check=False,
                **config.subprocess_no_window(),
            )
            raw_response = (completed.stdout or "").strip()
            response = json.loads(raw_response or "{}")
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": "Python 插件执行超过 30 秒，已终止。"}
        except (OSError, json.JSONDecodeError) as exc:
            detail = (completed.stderr if "completed" in locals() else "") or str(exc)
            self._write_plugin_error(plugin["id"], detail)
            return {"ok": False, "error": f"Python 插件执行失败：{detail.strip()[-500:]}"}
        if not response.get("ok"):
            detail = str(response.get("traceback") or completed.stderr or "")
            self._write_plugin_error(plugin["id"], detail)
            return {"ok": False, "error": str(response.get("error") or "Python 插件发生错误")}
        result = response.get("result")
        return {"ok": True, **(result if isinstance(result, dict) else {})}

    @staticmethod
    def _safe_plugin_file(root: Path, relative: str, suffixes: set[str] | None) -> Path | None:
        raw = str(relative or "").strip().replace("\\", "/")
        if not PluginService._valid_relative_file(raw, suffixes):
            return None
        try:
            candidate = (root / raw).resolve()
            plugin_root = root.resolve()
            candidate.relative_to(plugin_root)
        except (OSError, ValueError):
            return None
        if not candidate.is_file():
            return None
        if suffixes is not None and candidate.suffix.lower() not in suffixes:
            return None
        return candidate

    @staticmethod
    def _valid_relative_file(value: str, suffixes: set[str] | None = None) -> bool:
        raw = str(value or "").strip().replace("\\", "/")
        if not raw or raw.startswith("/") or "\x00" in raw or re.match(r"^[a-zA-Z]:", raw):
            return False
        raw_parts = raw.split("/")
        if any(part in {"", ".", ".."} for part in raw_parts):
            return False
        path = PurePosixPath(raw)
        if path.is_absolute():
            return False
        return suffixes is None or Path(path.name).suffix.lower() in suffixes

    @staticmethod
    def _valid_relative_directory(value: str) -> bool:
        raw = str(value or "").strip().replace("\\", "/")
        if not raw or raw.startswith("/") or "\x00" in raw or re.match(r"^[a-zA-Z]:", raw):
            return False
        raw_parts = raw.split("/")
        if any(part in {"", ".", ".."} for part in raw_parts):
            return False
        return not PurePosixPath(raw).is_absolute()

    @staticmethod
    def _write_plugin_error(plugin_id: str, detail: str) -> None:
        if not detail.strip():
            return
        try:
            directory = config.PLUGIN_DATA_DIR / plugin_id
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "error.log").write_text(detail[-20000:], encoding="utf-8")
        except OSError:
            pass

    def _interpolate(self, value: Any, values: dict[str, Any]) -> Any:
        """递归替换显式字段占位符，保留数值/布尔值，不解析任何表达式。"""
        if isinstance(value, dict):
            return {key: self._interpolate(item, values) for key, item in value.items()}
        if isinstance(value, list):
            return [self._interpolate(item, values) for item in value]
        if not isinstance(value, str):
            return value
        exact = re.fullmatch(r"\{\{([a-zA-Z][a-zA-Z0-9_]{0,40})\}\}", value)
        if exact:
            return values.get(exact.group(1), value)
        result = value
        for key, item in values.items():
            if re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{0,40}", str(key)):
                result = result.replace("{{" + str(key) + "}}", str(item))
        return result

    # ---- 效果器插件（VST3）目录扫描 ----

    def scan_effect_plugin_directory(self, directory: str) -> list[dict[str, str]]:
        """递归发现指定目录下的 VST3 效果器插件，并记住该目录。"""
        try:
            root = Path(str(directory or "")).expanduser()
        except (OSError, ValueError):
            return []
        if not root.is_dir():
            return []
        found = self._scan_effect_plugin_root(root)
        saved = [str(value) for value in self._settings.get("vst3_directories", []) if str(value).strip()]
        root_text = str(root.resolve())
        if root_text.casefold() not in {value.casefold() for value in saved}:
            self._settings.set("vst3_directories", [*saved, root_text])
        return found

    @staticmethod
    def _scan_effect_plugin_root(root: Path) -> list[dict[str, str]]:
        found: dict[str, dict[str, str]] = {}

        def add_plugin(path: Path) -> None:
            try:
                relative = path.relative_to(root)
            except ValueError:
                relative = Path(path.name)
            if len(relative.parts) > 1:
                collection = relative.parts[0]
            elif root.name.casefold() != "vst3":
                collection = root.name
            else:
                collection = "未分组"
            found[str(path).casefold()] = {
                "name": path.stem,
                "path": str(path),
                "collection": collection,
            }

        try:
            for current, directories, files in os.walk(root):
                base = Path(current)
                bundles = [name for name in directories if name.lower().endswith(".vst3")]
                for name in [*bundles, *(item for item in files if item.lower().endswith(".vst3"))]:
                    add_plugin(base / name)
                # A VST3 bundle is self-contained; do not crawl its internal binaries/resources.
                directories[:] = [name for name in directories if name not in bundles]
        except OSError:
            return []
        return sorted(
            found.values(),
            key=lambda item: (item["collection"].casefold(), item["name"].casefold(), item["path"].casefold()),
        )

    def auto_scan_effect_plugins(self) -> list[dict[str, str]]:
        """扫描常见 VST3 安装位置，无需用户手动指定目录。"""
        roots: list[Path] = []
        if os.name == "nt":
            common_program_files = os.environ.get("COMMONPROGRAMFILES")
            program_files = os.environ.get("PROGRAMFILES")
            local_app_data = os.environ.get("LOCALAPPDATA")
            if common_program_files:
                roots.append(Path(common_program_files) / "VST3")
            if program_files:
                roots.append(Path(program_files) / "Common Files" / "VST3")
            if local_app_data:
                roots.append(Path(local_app_data) / "Programs" / "Common" / "VST3")
        else:
            roots.extend([Path.home() / ".vst3", Path("/usr/lib/vst3"), Path("/usr/local/lib/vst3")])
        roots.extend(
            Path(str(value)).expanduser()
            for value in self._settings.get("vst3_directories", [])
        )
        merged: dict[str, dict[str, str]] = {}
        for root in roots:
            if not root.is_dir():
                continue
            for item in self._scan_effect_plugin_root(root):
                merged[item["path"].casefold()] = item
        return sorted(
            merged.values(),
            key=lambda item: (item.get("collection", "").casefold(), item["name"].casefold()),
        )
