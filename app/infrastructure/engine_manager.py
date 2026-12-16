"""In-app engine/runtime component management.

The installer still owns *how* an environment is built.  This adapter focuses on
three things the app can do safely while it is running:

* report which optional engine components are currently installed/ready;
* release runtime environments that no selected component needs any more (shared
  environments are handled as a group: the directory is only removed when every
  managed member and every unmanaged manifest route has let go of it);
* install a missing/broken component by delegating to the bundled installer
  scripts (``setup_env.bat`` / ``install.py``).

Engine sources and base weights are deliberately kept: they are shared by several
components, are hard-linked by the installer's stamping step, and keeping them
makes re-enabling a component an environment-only operation instead of a
multi-gigabyte download.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable

import config
from domain.engines import (
    COMPONENT_BY_ID,
    ENGINE_COMPONENT_IDS,
    ENGINE_COMPONENTS,
)
from .engine_packages import EnginePackageError, EnginePackageStore

ProgressCallback = Callable[[str, str], None]

# runtime.json 中不属于用户组件、但会影响环境归属的路由键。
# Runtime routes known to the app.  Engine Manager only owns the four singing
# conversion engines; uvr/pymss/vocal remain installer-managed and pin their
# shared environments through the unmanaged-user path.
_KNOWN_RUNTIME_KEYS = {
    "uvr",
    "pymss",
    "svc",
    "rvc",
    "rvc-directml",
    "seedvc",
    "ddsp",
    "vocal",
}
# runtime.json 组件键 -> 组件 id
_RUNTIME_KEY_COMPONENT = {key: key for key in _KNOWN_RUNTIME_KEYS}
_RUNTIME_KEY_COMPONENT["rvc-directml"] = "rvc"
# 安装器在共享布局下要求成组安装的组件。安装单个成员时必须带上同组组件，
# 否则 install_shared.py 会拒绝部分修改。
_LAYOUT_GROUPS: dict[str, tuple[tuple[str, ...], ...]] = {
    "consolidated": (("uvr", "seedvc", "ddsp"), ("svc", "rvc", "vocal")),
    "rocm-shared": (("svc", "rvc", "vocal"),),
}

_PROGRESS_RE = re.compile(r"\[XB-PROGRESS\]\s*(\d+)\s*(.*)")
# Engine source/weights are also published in the ModelScope engine repository
# for these components (SVC is additionally bundled on a fresh install).  The
# markers let the app skip a download when an existing install already has the
# full payload.
_PAYLOAD_MARKERS: dict[str, tuple[str, ...]] = {
    "svc": (
        "engines/so-vits-svc/inference/infer_tool.py",
        "engines/so-vits-svc/pretrain/checkpoint_best_legacy_500.pt",
        "engines/so-vits-svc/pretrain/rmvpe.pt",
        "engines/so-vits-svc/pretrain/nsf_hifigan/model",
        "engines/so-vits-svc/pretrain/fcpe.pt",
    ),
    "rvc": (
        "engines/rvc/rvc_session.py",
        "engines/rvc/infer/modules/vc/pipeline.py",
        "engines/rvc/pretrain/hubert_base.pt",
        "engines/rvc/pretrain/rmvpe.pt",
    ),
    "seedvc": (
        "engines/seed-vc/inference.py",
        "engines/seed-vc/checkpoints/campplus_cn_common.bin",
        "engines/seed-vc/checkpoints/local_whisper_small/model.safetensors",
        "engines/seed-vc/checkpoints/local_bigvgan_v2_44khz_128band_512x/bigvgan_generator.pt",
        "engines/seed-vc/checkpoints/rmvpe.pt",
    ),
    "ddsp": (
        "engines/ddsp-svc/main_reflow.py",
        "engines/ddsp-svc/pretrain/contentvec/pytorch_model.bin",
        "engines/ddsp-svc/pretrain/rmvpe/model.pt",
        "engines/ddsp-svc/pretrain/nsf_hifigan/model",
    ),
}
# Engine payload directories owned by Engine Manager.  Base weights under
# assets/models are shared between engines and the installer and are never
# deleted here.
_ENGINE_PAYLOAD_DIRS = {
    "svc": "engines/so-vits-svc",
    "rvc": "engines/rvc",
    "seedvc": "engines/seed-vc",
    "ddsp": "engines/ddsp-svc",
}
# Installer-group ids are also shown in Engine Manager result/job messages.
# Use display names there so the UI does not expose "svc" or "vocal".
_INSTALL_GROUP_NAMES = {
    "svc": "So-VITS-SVC",
    "rvc": "RVC",
    "seedvc": "SeedVC",
    "ddsp": "DDSP-SVC",
    "uvr": "UVR",
    "pymss": "PyMSS",
    "vocal": "AI Vocal Enhancement",
}
_PACKAGED_COMPONENTS = frozenset(_PAYLOAD_MARKERS)

_INSTALLER_ENV_RE = re.compile(r'^\s*set\s+"([^=]+)=(.*)"\s*$', re.IGNORECASE)
_KNOWN_STACKS = {"cpu", "directml", "rocm10", "cu126", "cu128"}
_SIZE_CACHE_TTL_SECONDS = 300.0
_size_cache: dict[str, tuple[float, int]] = {}
_size_cache_lock = threading.Lock()
_operation_lock = threading.RLock()


def _parse_installer_env_text(text: str) -> dict[str, str]:
    """Parse the ``set "KEY=value"`` lines written by ``WriteInstallerEnv``."""
    values: dict[str, str] = {}
    for line in text.splitlines():
        match = _INSTALLER_ENV_RE.match(line)
        if not match:
            continue
        key = match.group(1).strip().upper()
        if key.startswith("XB_"):
            values[key] = match.group(2).strip()
    return values


def _read_installer_env(root: Path) -> dict[str, str]:
    path = Path(root) / "installer_env.cmd"
    try:
        return _parse_installer_env_text(path.read_text(encoding="utf-8-sig", errors="replace"))
    except OSError:
        return {}


def _read_runtime_manifest(root: Path | None = None) -> dict[str, Any]:
    base = root or config.ROOT_DIR
    try:
        manifest = Path(os.environ.get("XB_RUNTIME_MANIFEST") or (base / "runtime.json")).expanduser()
        if not manifest.is_absolute() and not manifest.exists():
            manifest = base / manifest
        manifest = manifest.resolve()
        payload = json.loads(manifest.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, TypeError):
        return {}
    if not isinstance(payload, dict) or payload.get("version") != 1:
        return {}
    return payload


def _resolve_relative(base: Path, raw: Any) -> Path | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        candidate = Path(text).expanduser()
        return candidate if candidate.is_absolute() else (base / candidate)
    except (OSError, ValueError):
        return None


def _env_dir_from_python(python: Path | None) -> Path | None:
    if python is None:
        return None
    try:
        # Do not resolve symlinks: a POSIX venv's bin/python usually links to
        # the base interpreter, which would turn the venv root into a system
        # directory. The virtual environment root is always two levels up.
        base = python if python.is_absolute() else python.absolute()
        return base.parent.parent
    except OSError:
        return python.parent.parent


def _configured_python(component: str) -> Path | None:
    """当前进程里解析出的组件解释器（含 runtime.json 与旧路径回退）。"""
    mapping = {
        "svc": "SVC_PYTHON",
        "rvc": "RVC_PYTHON",
        "seedvc": "SEEDVC_PYTHON",
        "ddsp": "DDSP_PYTHON",
        "uvr": "UVR_PYTHON",
        "pymss": "PYMSS_PYTHON",
        "vocal": "VOCAL_ENHANCEMENT_PYTHON",
    }
    attr = mapping.get(component)
    value = getattr(config, attr, None) if attr else None
    return Path(value) if value else None


def _configured_python_candidates(component: str) -> list[Path]:
    """用于归属判断的解释器（包含 RVC 的可选 DirectML 路由）。"""
    candidates: list[Path] = []
    primary = _configured_python(component)
    if primary:
        candidates.append(primary)
    if component == "rvc":
        directml = getattr(config, "RVC_DIRECTML_PYTHON", None)
        if directml:
            path = Path(directml)
            if path not in candidates:
                candidates.append(path)
    return candidates


def _known_isolated_envs(root: Path) -> dict[str, list[Path]]:
    """兼容没有 runtime.json 的旧安装/CPU 隔离布局。"""
    return {
        "uvr": [root / ".venv-uvr"],
        "pymss": [root / ".venv-pymss"],
        "svc": [root / ".venv-svc"],
        "rvc": [root / ".venv-rvc", root / ".venv-rvc-directml"],
        "seedvc": [root / ".venv-seedvc"],
        "ddsp": [root / ".venv-ddsp"],
        "vocal": [root / ".venv-vocal"],
    }


def _safe_under_root(path: Path, root: Path) -> bool:
    try:
        resolved = path.resolve()
        root_resolved = root.resolve()
        return resolved == root_resolved or root_resolved in resolved.parents
    except (OSError, RuntimeError):
        return False


def _dir_size(path: Path) -> int:
    """目录字节数（带短时缓存，避免每次状态轮询都遍历几万个文件）。"""
    try:
        key = str(path.resolve())
    except OSError:
        key = str(path)
    now = time.monotonic()
    with _size_cache_lock:
        cached = _size_cache.get(key)
        if cached and now - cached[0] < _SIZE_CACHE_TTL_SECONDS:
            return cached[1]
    total = 0
    try:
        for dirpath, _dirnames, filenames in os.walk(path):
            for name in filenames:
                try:
                    total += (Path(dirpath) / name).stat().st_size
                except OSError:
                    continue
    except OSError:
        total = 0
    with _size_cache_lock:
        _size_cache[key] = (now, total)
    return total


def _clear_size_cache() -> None:
    with _size_cache_lock:
        _size_cache.clear()


class _ProgressReader:
    """Parse installer progress lines while also collecting the full log."""

    def __init__(self, callback: ProgressCallback | None, log_path: Path | None) -> None:
        self._callback = callback
        self._log_path = log_path
        self._log_path_obj: Path | None = None
        if log_path is not None:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            self._log_path_obj = log_path

    def write(self, line: str) -> None:
        if self._log_path_obj is not None:
            try:
                with self._log_path_obj.open("a", encoding="utf-8") as handle:
                    handle.write(line.rstrip("\r\n") + "\n")
            except OSError:
                pass
        if self._callback is not None:
            match = _PROGRESS_RE.search(line)
            if match:
                try:
                    percent = max(0, min(100, int(match.group(1))))
                except ValueError:
                    percent = 0
                self._callback(str(percent), (match.group(2) or "").strip() or "安装器正在处理…")

    def message(self, percent: int, message: str) -> None:
        if self._log_path_obj is not None:
            try:
                with self._log_path_obj.open("a", encoding="utf-8") as handle:
                    handle.write(f"[engine] {percent}% {message}\n")
            except OSError:
                pass
        if self._callback is not None:
            self._callback(str(max(0, min(100, int(percent)))), message)


class EngineEnvironmentManager:
    """Runtime environment/component lifecycle for the desktop app."""

    def __init__(
        self,
        root: Path | None = None,
        log_dir: Path | None = None,
        setup_script: Path | None = None,
        packages: EnginePackageStore | None = None,
        package_token: Callable[[], str] | None = None,
    ) -> None:
        self._root = root or config.ROOT_DIR
        self._log_dir = log_dir
        self._setup_script = setup_script
        self._packages = packages or EnginePackageStore(
            self._root, token=package_token
        )

    # ---- discovery -----------------------------------------------------

    def _runtime_manifest(self) -> dict[str, Any]:
        payload = _read_runtime_manifest(self._root)
        return {
            "payload": payload,
            "layout": payload.get("layout"),
            "stack": payload.get("stack"),
            "python": payload.get("python", {}),
        }

    def _installer_environment(self) -> dict[str, str]:
        """The package's recorded installation stack/layout (authoritative)."""
        return _read_installer_env(self._root)

    def _installed_stack(self) -> str:
        """Return the stack of the *installed package*, never the detected GPU.

        The installer records the selected package stack in ``installer_env.cmd``.
        A CPU package must keep installing CPU engines even on a machine that has
        a CUDA/ROCm GPU; a ROCm package must keep installing ROCm engines.
        """
        recorded = str(self._installer_environment().get("XB_GPU_STACK") or "").strip().lower()
        if recorded in _KNOWN_STACKS:
            return recorded
        manifest_stack = str(self._runtime_manifest().get("stack") or "").strip().lower()
        if manifest_stack in _KNOWN_STACKS:
            return manifest_stack
        return ""

    def _layout(self) -> str:
        stack = self._installed_stack()
        # CPU / DirectML packages are isolated even if a stale manifest exists.
        if stack in {"cpu", "directml"}:
            return "isolated"
        # Current ROCm 10 installs share SVC/RVC/Vocal.
        if stack in {"rocm10", "rocm"}:
            return "rocm-shared"
        info = self._runtime_manifest()
        layout = str(info.get("layout") or "").strip().lower()
        env = self._installer_environment()
        env_layout = str(env.get("XB_RUNTIME_LAYOUT") or "").strip().lower()
        if stack in {"cu126", "cu128"}:
            # A manifest can be left over from a previous layout. Only the
            # matching CUDA tokens are trustworthy for this stack.
            if layout == "consolidated":
                return "consolidated"
            if layout in {"isolated", "routed"}:
                return "isolated"
            if env_layout == "shared":
                return "consolidated"
            return "isolated"
        if layout in _LAYOUT_GROUPS:
            return layout
        if layout in {"isolated", "routed"}:
            return "isolated"
        if env_layout == "shared":
            return "consolidated"
        return "isolated"

    def _component_env_dirs(self) -> dict[str, list[Path]]:
        """Map each managed component to the runtime directories it uses."""
        root = Path(self._root)
        info = self._runtime_manifest()
        mapping = info.get("python") if isinstance(info.get("python"), dict) else {}

        result: dict[str, list[Path]] = {component: [] for component in ENGINE_COMPONENT_IDS}

        def add(component: str, env: Path | None) -> None:
            if env is None or component not in result:
                return
            if not _safe_under_root(env, root):
                return
            if env.exists() and env not in result[component]:
                result[component].append(env)

        # 1) runtime.json is authoritative and also covers shared layouts.
        routed: set[str] = set()
        for raw_key, raw_python in mapping.items():
            component = _RUNTIME_KEY_COMPONENT.get(str(raw_key).strip().lower())
            if component is None:
                continue
            python = _resolve_relative(root, raw_python)
            env = _env_dir_from_python(python)
            if env is None or not env.exists():
                continue
            routed.add(component)
            add(component, env)

        # 2) Runtime python resolved by config (covers legacy .venv-* layouts).
        for component in ENGINE_COMPONENT_IDS:
            if component in routed:
                continue
            for python in _configured_python_candidates(component):
                add(component, _env_dir_from_python(python))

        # 3) Last-resort fallback for a half-deleted env without runtime.json.
        if not all(result[component] for component in ("svc", "rvc")):
            for component, candidates in _known_isolated_envs(root).items():
                if result.get(component):
                    continue
                for candidate in candidates:
                    if candidate.is_dir():
                        add(component, candidate)
        return result

    def _component_states(self) -> dict[str, bool]:
        """Whether a managed conversion engine currently has a usable runtime."""
        return {
            "svc": bool(config.svc_engine_ready()),
            "rvc": bool(config.rvc_engine_ready()),
            "seedvc": bool(config.seedvc_engine_ready()),
            "ddsp": bool(config.ddsp_engine_ready()),
        }

    def installed_component_ids(self) -> list[str]:
        """Components with a usable runtime (used for first-run selection)."""
        states = self._component_states()
        return [component for component in ENGINE_COMPONENT_IDS if states.get(component)]

    def payload_present(self, component: str) -> bool:
        markers = _PAYLOAD_MARKERS.get(component)
        if not markers:
            return True
        return all((Path(self._root) / marker).is_file() for marker in markers)

    @staticmethod
    def _phase_progress(
        on_progress: ProgressCallback | None,
        start: int,
        span: int,
        label: str,
    ) -> ProgressCallback | None:
        if on_progress is None:
            return None

        def callback(percent: str, message: str) -> None:
            try:
                value = int(str(percent))
            except (TypeError, ValueError):
                value = 0
            mapped = start + max(0, min(100, value)) * span // 100
            on_progress(str(max(0, min(100, mapped))), f"{label}：{message}" if message else label)

        return callback

    def _env_groups(self) -> list[dict[str, Any]]:
        """Group runtime directories by path and find every component using them."""
        root = Path(self._root)
        info = self._runtime_manifest()
        mapping = info.get("python") if isinstance(info.get("python"), dict) else {}
        component_envs = self._component_env_dirs()

        env_users: dict[Path, set[str]] = {}
        env_unmanaged: dict[Path, set[str]] = {}
        for component, envs in component_envs.items():
            for env in envs:
                env_users.setdefault(env, set()).add(component)
        # Unmanaged manifest routes (hub/plugins/unknown) pin their envs.
        for raw_key, raw_python in mapping.items():
            key = str(raw_key).strip().lower()
            python = _resolve_relative(root, raw_python)
            env = _env_dir_from_python(python)
            if env is None or not _safe_under_root(env, root):
                continue
            component = _RUNTIME_KEY_COMPONENT.get(key)
            if component is not None and component in ENGINE_COMPONENT_IDS:
                continue
            if not env.exists():
                continue
            # uvr/pymss/vocal and infrastructure routes keep their original
            # installation semantics. They must pin shared envs even though
            # Engine Manager does not expose them as selectable components.
            env_unmanaged.setdefault(env, set()).add(key)
            env_users.setdefault(env, set())
        # RVC DirectML is a dependent route of RVC, not an independent user.
        for env in list(env_unmanaged):
            env_unmanaged[env].discard("rvc-directml")

        groups: list[dict[str, Any]] = []
        for env in sorted(env_users, key=lambda item: str(item).lower()):
            if not env.exists():
                continue
            users = sorted(env_users.get(env, set()))
            unmanaged = sorted(env_unmanaged.get(env, set()))
            groups.append(
                {
                    "path": str(env),
                    "components": users,
                    "unmanaged_users": unmanaged,
                    "size_bytes": _dir_size(env),
                    "shared": len(users) > 1,
                }
            )
        return groups

    def _component_env_shared(self, component: str) -> dict[str, Any] | None:
        envs = self._component_env_dirs().get(component) or []
        if not envs:
            return None
        groups = {Path(group["path"]): group for group in self._env_groups()}
        # Prefer the primary environment (the first one resolved for the component).
        for env in envs:
            group = groups.get(env)
            if group and (len(group["components"]) > 1 or group["unmanaged_users"]):
                return {
                    "path": str(env),
                    "components": [c for c in group["components"] if c != component],
                    "unmanaged_users": group["unmanaged_users"],
                    "size_bytes": group["size_bytes"],
                }
        return None

    def _install_group(self, component: str) -> tuple[str, ...]:
        layout = self._layout()
        for group in _LAYOUT_GROUPS.get(layout, ()):
            if component in group:
                return group
        return (component,)

    def _install_version_args(self) -> list[str]:
        """Keep re-installs on the exact stack selected by the installed package."""
        layout = self._layout()
        stack = self._installed_stack()
        if layout == "rocm-shared":
            return ["--rocm10"]
        if layout == "consolidated":
            if stack == "cu128":
                return ["--cu128"]
            if stack == "cu126":
                return ["--cu126"]
            return []
        # Isolated CPU/DirectML packages must pin their stack explicitly: the
        # installer would otherwise auto-detect a GPU and silently replace a
        # CPU engine with a CUDA one. For legacy isolated CUDA installs we must
        # not pass --cu* here because setup_env.bat would switch to the CUDA
        # shared entry point; installer_env.cmd carries that stack instead.
        if stack == "cpu":
            return ["--cpu"]
        if stack == "directml":
            return ["--directml"]
        if stack in {"rocm10", "rocm"}:
            return ["--rocm10"]
        return []

    # ---- public API ----------------------------------------------------

    def describe(self) -> dict[str, Any]:
        states = self._component_states()
        groups = self._env_groups()
        # Do not list runtime directories that contain no managed conversion
        # engine. They still exist and are protected by _env_groups/reconcile.
        visible_groups = [group for group in groups if group["components"]]
        shared_by_component: dict[str, dict[str, Any]] = {}
        for component in ENGINE_COMPONENT_IDS:
            shared = self._component_env_shared(component)
            if shared:
                shared_by_component[component] = shared
        return {
            "layout": self._layout(),
            "stack": self._installed_stack(),
            "package_repository": config.ENGINE_PACKAGE_REPO,
            "components": [
                {
                    **item.as_dict(),
                    "installed": bool(states.get(item.id)),
                    "payload_present": self.payload_present(item.id),
                    "env_shared": item.id in shared_by_component,
                    "shared_with": shared_by_component.get(item.id, {}).get("components", []),
                    "runtime_groups": [
                        group for group in visible_groups if item.id in group["components"]
                    ],
                }
                for item in ENGINE_COMPONENTS
            ],
            "runtime_groups": visible_groups,
        }

    def install(self, component: str, on_progress: ProgressCallback | None = None) -> dict[str, Any]:
        if component not in COMPONENT_BY_ID:
            return {"ok": False, "error": f"未知组件：{component}"}
        with _operation_lock:
            if self._component_states().get(component):
                return {"ok": True, "message": "运行环境已就绪", "already": True}
            downloaded_payload = False
            if component in _PACKAGED_COMPONENTS and not self.payload_present(component):
                try:
                    payload = self._packages.ensure_payload(
                        component,
                        self._phase_progress(on_progress, 0, 70, "下载引擎文件"),
                    )
                except EnginePackageError as exc:
                    return {"ok": False, "error": str(exc)}
                if not payload.get("available"):
                    return {
                        "ok": False,
                        "error": (
                            f"魔搭引擎仓库中没有 {component} 的引擎文件包；"
                            "请先上传对应包并更新清单。"
                        ),
                    }
                if payload.get("downloaded"):
                    downloaded_payload = True
                    # SeedVC/DDSP repositories are resolved lazily at config
                    # import time; refresh before checking whether the shared
                    # runtime now makes the component ready.
                    config.refresh_runtime_paths()
                    _clear_size_cache()
            if self._component_states().get(component):
                return {
                    "ok": True,
                    "message": "引擎文件与运行环境已就绪",
                    "downloaded": downloaded_payload,
                }
            wheelhouse: Path | None = None
            try:
                wheels = self._packages.ensure_wheelhouse(
                    self._installed_stack(),
                    self._phase_progress(on_progress, 70, 15, "下载离线依赖"),
                )
                if wheels.get("available") and wheels.get("path"):
                    wheelhouse = Path(str(wheels["path"]))
            except EnginePackageError:
                # Online package installation remains available when the
                # optional per-stack offline wheel package is absent.
                wheelhouse = None
            installer_progress = self._phase_progress(
                on_progress,
                85 if downloaded_payload or wheelhouse else 0,
                15 if downloaded_payload or wheelhouse else 100,
                "安装运行环境",
            )
            return self._run_installer(component, installer_progress, wheelhouse=wheelhouse)

    def cleanup_transient_downloads(self) -> None:
        """Called once an Engine Manager apply job has finished."""
        with _operation_lock:
            self._packages.cleanup_transient()

    def uninstall(self, component: str, on_progress: ProgressCallback | None = None) -> dict[str, Any]:
        if component not in COMPONENT_BY_ID:
            return {"ok": False, "error": f"未知组件：{component}"}
        relative = _ENGINE_PAYLOAD_DIRS.get(component)
        if relative is None:
            return {"ok": True, "message": "该组件没有可移除的引擎文件"}
        with _operation_lock:
            root = Path(self._root)
            target = root / relative
            if not _safe_under_root(target, root):
                return {"ok": False, "error": f"拒绝删除安装目录外的引擎文件：{target}"}
            if not target.exists():
                config.refresh_runtime_paths()
                return {"ok": True, "removed": False, "message": "引擎文件已不存在"}
            if on_progress is not None:
                on_progress("0", f"移除 {COMPONENT_BY_ID[component].name} 引擎文件…")
            try:
                if target.is_symlink():
                    target.unlink()
                else:
                    shutil.rmtree(target)
            except OSError as exc:
                return {
                    "ok": False,
                    "error": f"移除 {COMPONENT_BY_ID[component].name} 引擎文件失败（可能有进程正在使用）：{exc}",
                }
            config.refresh_runtime_paths()
            _clear_size_cache()
            if on_progress is not None:
                on_progress("100", f"已移除 {COMPONENT_BY_ID[component].name} 引擎文件")
            return {
                "ok": True,
                "removed": True,
                "message": f"已移除 {COMPONENT_BY_ID[component].name} 引擎文件",
            }

    def reconcile(self, selected: set[str] | list[str] | tuple[str, ...], on_progress: ProgressCallback | None = None) -> dict[str, Any]:
        """Remove runtime directories that no selected/unmanaged user needs.

        The caller persists the selection first.  This method must only be called
        after all installs for the new selection have finished, otherwise a group
        that is about to be installed could be deleted.
        """
        chosen = {str(item) for item in selected}
        with _operation_lock:
            removed: list[dict[str, Any]] = []
            kept: list[dict[str, Any]] = []
            for group in self._env_groups():
                env: Path = Path(group["path"])
                users = set(group["components"])
                unmanaged = set(group["unmanaged_users"])
                if unmanaged:
                    kept.append(
                        {
                            "path": str(env),
                            "reason": "被其他组件使用：" + ", ".join(sorted(unmanaged)),
                            "components": sorted(users),
                        }
                    )
                    continue
                if users.intersection(chosen):
                    kept.append(
                        {
                            "path": str(env),
                            "reason": "仍有已选组件使用：" + ", ".join(sorted(users & chosen)),
                            "components": sorted(users),
                        }
                    )
                    continue
                # No selected component (and no unmanaged route) needs this env.
                if not _safe_under_root(env, self._root):
                    kept.append({"path": str(env), "reason": "路径不在安装目录内，拒绝删除"})
                    continue
                if on_progress is not None:
                    on_progress("0", f"清理运行环境：{env.name}")
                _clear_size_cache()
                try:
                    shutil.rmtree(env)
                except OSError as exc:
                    kept.append(
                        {
                            "path": str(env),
                            "reason": f"清理失败（可能有正在运行的推理进程）：{exc}",
                            "components": sorted(users),
                            "error": str(exc),
                        }
                    )
                    continue
                removed.append(
                    {
                        "path": str(env),
                        "components": sorted(users),
                        "size_bytes": int(group.get("size_bytes") or 0),
                    }
                )
                if on_progress is not None:
                    on_progress("100", f"已释放运行环境：{env.name}")
            config.refresh_runtime_paths()
            return {"ok": True, "removed": removed, "kept": kept}

    # ---- installer -----------------------------------------------------

    def _setup_script_path(self) -> Path:
        if self._setup_script is not None:
            return Path(self._setup_script)
        return Path(self._root) / "setup_env.bat"

    def _log_path(self) -> Path | None:
        base = self._log_dir
        if base is None:
            try:
                base = Path(config.DATA_DIR) / "engine-manager"
            except Exception:  # noqa: BLE001
                return None
        try:
            base.mkdir(parents=True, exist_ok=True)
        except OSError:
            return None
        return base / f"install-{time.strftime('%Y%m%d-%H%M%S')}.log"

    def _run_installer(
        self,
        component: str,
        on_progress: ProgressCallback | None,
        *,
        wheelhouse: Path | None = None,
    ) -> dict[str, Any]:
        script = self._setup_script_path()
        if not script.is_file():
            return {"ok": False, "error": f"未找到运行环境安装脚本：{script}"}
        group = self._install_group(component)
        group_names = ", ".join(_INSTALL_GROUP_NAMES.get(item, item) for item in group)
        selected_args: list[str] = []
        for item in group:
            if item not in selected_args:
                selected_args.append(item)
        if "models" not in selected_args:
            selected_args.append("models")
        args = ["cmd", "/c", str(script), *self._install_version_args(), "--only", *selected_args]
        env = os.environ.copy()
        env["XB_FROM_INSTALLER"] = "1"
        env["PYTHONUTF8"] = "1"
        env.setdefault("PYTHONIOENCODING", "utf-8")
        if wheelhouse is not None and (wheelhouse / "wheelhouse.json").is_file():
            env["XB_ENGINE_WHEELHOUSE"] = str(wheelhouse)
        log_path = self._log_path()
        reader = _ProgressReader(on_progress, log_path)
        reader.message(0, f"准备安装 {group_names} 的运行环境…")
        try:
            process = subprocess.Popen(
                args,
                cwd=str(self._root),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                env=env,
                **config.subprocess_no_window(),
            )
        except OSError as exc:
            return {"ok": False, "error": str(exc), "log_path": str(log_path) if log_path else ""}
        output_tail: list[str] = []
        try:
            assert process.stdout is not None
            for line in process.stdout:
                reader.write(line)
                output_tail.append(line.rstrip())
                if len(output_tail) > 80:
                    del output_tail[:40]
            code = process.wait()
        except OSError as exc:
            process.kill()
            return {
                "ok": False,
                "error": f"读取安装器输出失败：{exc}",
                "log_path": str(log_path) if log_path else "",
            }
        config.refresh_runtime_paths()
        _clear_size_cache()
        if code != 0:
            tail = "\n".join(output_tail[-12:])
            return {
                "ok": False,
                "error": f"运行环境安装失败（退出码 {code}）。{tail[-600:]}",
                "log_path": str(log_path) if log_path else "",
                "group": list(group),
            }
        state = self._component_states().get(component, False)
        if not state:
            return {
                "ok": False,
                "error": "安装器已结束，但运行环境仍然未就绪，请查看日志。",
                "log_path": str(log_path) if log_path else "",
                "group": list(group),
            }
        return {
            "ok": True,
            "message": f"已为 {group_names} 准备共享运行环境",
            "log_path": str(log_path) if log_path else "",
            "group": list(group),
        }
