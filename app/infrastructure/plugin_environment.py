"""Per-plugin Python virtual environments and dependency lifecycle."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import uuid
from pathlib import Path
from typing import Any, Callable

import config


_PLUGIN_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{2,63}$")
_METADATA_NAME = "environment.json"
_MAX_REQUIREMENTS_BYTES = 128 * 1024
# 安装阶段名与 PluginService 的进度映射保持一致。
_STAGE_PREPARE = "prepare"
_STAGE_VENV = "venv"
_STAGE_DEPENDENCIES = "dependencies"
_STAGE_VERIFY = "verify"
_STAGE_ENVIRONMENT = "environment"

StageCallback = Callable[[str, str], None]


class PluginEnvironmentManager:
    """Create, inspect and remove environments without sharing site-packages."""

    def __init__(self, root: Path | None = None, python: Path | None = None) -> None:
        self._root_override = root
        self._python_override = python
        self._transactions: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()

    @property
    def _root(self) -> Path:
        return self._root_override or config.PLUGIN_ENVS_DIR

    @property
    def _bootstrap_python(self) -> Path | None:
        return self._python_override or config.PLUGIN_PYTHON

    def _plugin_root(self, plugin_id: str) -> Path:
        if not _PLUGIN_ID.fullmatch(plugin_id):
            raise ValueError("插件 ID 无效")
        root = self._root.resolve()
        target = (root / plugin_id).resolve()
        target.relative_to(root)
        return target

    @staticmethod
    def _python_config(manifest: dict[str, Any]) -> dict[str, Any]:
        value = manifest.get("python")
        return value if isinstance(value, dict) else {}

    @staticmethod
    def _venv_python(environment: Path) -> Path:
        return (
            environment / "venv" / "Scripts" / "python.exe"
            if os.name == "nt"
            else environment / "venv" / "bin" / "python"
        )

    @staticmethod
    def _requirements_path(plugin_dir: Path, config_value: dict[str, Any]) -> Path | None:
        raw = str(config_value.get("requirements") or "").strip()
        if not raw:
            return None
        candidate = (plugin_dir / raw).resolve()
        candidate.relative_to(plugin_dir.resolve())
        if not candidate.is_file():
            raise ValueError("Python requirements 文件不存在或路径非法")
        if candidate.stat().st_size > _MAX_REQUIREMENTS_BYTES:
            raise ValueError("Python requirements 文件超过 128 KB 限制")
        return candidate

    def _mode(self, plugin_dir: Path, manifest: dict[str, Any]) -> str:
        config_value = self._python_config(manifest)
        declared = str(config_value.get("environment") or "").strip()
        if declared in {"isolated", "bundled"}:
            return declared
        if str(config_value.get("vendor") or "").strip():
            return "bundled"
        vendor = (plugin_dir / "vendor").resolve()
        try:
            vendor.relative_to(plugin_dir.resolve())
        except ValueError:
            return "isolated"
        return "bundled" if vendor.is_dir() else "isolated"

    def _requirements_hash(self, plugin_dir: Path, manifest: dict[str, Any], mode: str) -> str:
        if mode != "isolated":
            return ""
        requirements = self._requirements_path(plugin_dir, self._python_config(manifest))
        return hashlib.sha256(requirements.read_bytes()).hexdigest() if requirements else ""

    def _none_status(self) -> dict[str, Any]:
        return {
            "ready": True,
            "error": "",
            "managed": False,
            "mode": "none",
            "path": "",
            "python": "",
            "python_version": "",
        }

    def status(self, plugin_id: str, plugin_dir: Path, manifest: dict[str, Any]) -> dict[str, Any]:
        if manifest.get("runtime") not in {"python", "hybrid"}:
            return self._none_status()
        try:
            environment = self._plugin_root(plugin_id)
            mode = self._mode(plugin_dir, manifest)
            expected_hash = self._requirements_hash(plugin_dir, manifest, mode)
        except (OSError, ValueError) as exc:
            return {
                **self._none_status(),
                "ready": False,
                "managed": True,
                "mode": "isolated",
                "error": str(exc),
            }
        base = {
            "managed": True,
            "mode": mode,
            "path": str(environment),
            "python": str(self._venv_python(environment)),
            "python_version": "",
        }
        python = self._venv_python(environment)
        metadata_path = environment / _METADATA_NAME
        if not environment.is_dir() or not python.is_file():
            return {**base, "ready": False, "error": "插件独立虚拟环境缺失，请重新安装插件。"}
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {**base, "ready": False, "error": "插件环境记录损坏，请重新安装插件。"}
        if not isinstance(metadata, dict) or metadata.get("plugin_id") != plugin_id:
            return {**base, "ready": False, "error": "插件环境归属校验失败，请重新安装插件。"}
        if metadata.get("mode") != mode or metadata.get("requirements_sha256") != expected_hash:
            return {**base, "ready": False, "error": "插件依赖声明已变化，请重新安装以重建环境。"}
        return {
            **base,
            "ready": True,
            "error": "",
            "python_version": str(metadata.get("python_version") or ""),
        }

    def python(self, plugin_id: str) -> Path | None:
        try:
            candidate = self._venv_python(self._plugin_root(plugin_id))
        except (OSError, ValueError):
            return None
        return candidate if candidate.is_file() else None

    @staticmethod
    def _notify(on_stage: StageCallback | None, stage: str, message: str) -> None:
        """上报安装阶段；进度回调异常不能打断环境配置。"""
        if on_stage is None:
            return
        try:
            on_stage(stage, message)
        except Exception:  # noqa: BLE001 - 展示层问题与安装无关
            pass

    def prepare(
        self,
        plugin_id: str,
        plugin_dir: Path,
        manifest: dict[str, Any],
        *,
        on_stage: StageCallback | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if any(value.get("plugin_id") == plugin_id for value in self._transactions.values()):
                return {"ok": False, "error": "该插件已有环境操作正在进行，请稍后重试。"}
            token = uuid.uuid4().hex
            if manifest.get("runtime") not in {"python", "hybrid"}:
                self._notify(on_stage, _STAGE_PREPARE, "纯前端插件，无需独立虚拟环境")
                self._transactions[token] = {"plugin_id": plugin_id, "remove_only": True}
                return {"ok": True, "transaction": token, **self._none_status()}
            try:
                environment = self._plugin_root(plugin_id)
                self._root.mkdir(parents=True, exist_ok=True)
                if self._bootstrap_python is None or not self._bootstrap_python.is_file():
                    raise RuntimeError("未找到 Python 3.12.x 插件环境引导解释器")
                self._notify(on_stage, _STAGE_PREPARE, "检查 Python 引导解释器…")
                python_version = self._probe_bootstrap(self._bootstrap_python)
                mode = self._mode(plugin_dir, manifest)
                requirements_hash = self._requirements_hash(plugin_dir, manifest, mode)
            except (OSError, RuntimeError, ValueError) as exc:
                return {"ok": False, "error": f"无法准备插件环境：{exc}"}
            backup = self._root / f".{plugin_id}.backup-{token}"
            try:
                if environment.exists() or environment.is_symlink():
                    environment.replace(backup)
                self._create_environment(
                    environment,
                    plugin_dir,
                    manifest,
                    python_version=python_version,
                    mode=mode,
                    requirements_hash=requirements_hash,
                    on_stage=on_stage,
                )
            except (OSError, RuntimeError, ValueError) as exc:
                detail = str(exc)
                try:
                    self._remove_path(environment)
                    if backup.exists() and not environment.exists():
                        backup.replace(environment)
                except OSError as cleanup_error:
                    detail += f"；清理或恢复插件环境失败：{cleanup_error}"
                return {"ok": False, "error": f"插件环境配置失败：{detail}"}
            self._transactions[token] = {
                "plugin_id": plugin_id,
                "remove_only": False,
                "backup": backup,
            }
            self._notify(on_stage, _STAGE_ENVIRONMENT, "独立虚拟环境已就绪")
            return {
                "ok": True,
                "transaction": token,
                **self.status(plugin_id, plugin_dir, manifest),
            }

    def commit(self, plugin_id: str, token: str) -> dict[str, Any]:
        with self._lock:
            transaction = self._transactions.get(token)
            if not transaction or transaction.get("plugin_id") != plugin_id:
                return {"ok": False, "error": "插件环境事务已失效。"}
            if transaction.get("remove_only"):
                result = self.remove(plugin_id)
                if result.get("ok"):
                    self._transactions.pop(token, None)
                return result
            backup = transaction.get("backup")
            if isinstance(backup, Path):
                try:
                    self._remove_path(backup)
                except OSError:
                    pass
            self._transactions.pop(token, None)
            return {"ok": True}

    def rollback(self, plugin_id: str, token: str) -> dict[str, Any]:
        with self._lock:
            transaction = self._transactions.pop(token, None)
            if not transaction or transaction.get("plugin_id") != plugin_id:
                return {"ok": True}
            if transaction.get("remove_only"):
                return {"ok": True}
            backup = transaction.get("backup")
            try:
                environment = self._plugin_root(plugin_id)
                self._remove_path(environment)
                if isinstance(backup, Path) and backup.exists():
                    backup.replace(environment)
                return {"ok": True}
            except OSError as exc:
                return {"ok": False, "error": f"恢复旧插件环境失败：{exc}"}

    def remove(self, plugin_id: str) -> dict[str, Any]:
        with self._lock:
            try:
                environment = self._plugin_root(plugin_id)
                self._remove_path(environment)
                root = self._root
                if root.is_dir():
                    stale = re.compile(
                        rf"^\.{re.escape(plugin_id)}\.(?:backup|remove)-[a-f0-9]{{32}}$"
                    )
                    for candidate in root.iterdir():
                        if stale.fullmatch(candidate.name):
                            self._remove_path(candidate)
                return {"ok": True}
            except OSError as exc:
                return {"ok": False, "error": f"无法删除插件独立环境：{exc}"}
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}

    def _probe_bootstrap(self, python: Path) -> str:
        command = [
            str(python),
            "-I",
            "-c",
            "import ensurepip, json, sys, venv; "
            "print(json.dumps({'version': sys.version.split()[0], 'supported': sys.version_info[:2] == (3, 12)}))",
        ]
        completed = self._run(command, "检查 Python 引导解释器", timeout=60, pip=False)
        try:
            result = json.loads((completed.stdout or "").strip())
        except json.JSONDecodeError as exc:
            raise RuntimeError("Python 引导解释器返回了无效版本信息") from exc
        if not result.get("supported"):
            raise RuntimeError(f"插件环境需要 Python 3.12.x，当前为 {result.get('version') or '未知版本'}")
        return str(result["version"])

    def _create_environment(
        self,
        environment: Path,
        plugin_dir: Path,
        manifest: dict[str, Any],
        *,
        python_version: str,
        mode: str,
        requirements_hash: str,
        on_stage: StageCallback | None = None,
    ) -> None:
        venv_dir = environment / "venv"
        self._notify(
            on_stage,
            _STAGE_VENV,
            f"创建独立虚拟环境（Python {python_version}）…",
        )
        self._run(
            [str(self._bootstrap_python), "-m", "venv", str(venv_dir)],
            "创建独立虚拟环境",
            timeout=180,
            pip=False,
        )
        python = self._venv_python(environment)
        if not python.is_file():
            raise RuntimeError("虚拟环境缺少 Python 解释器")
        requirements = self._requirements_path(plugin_dir, self._python_config(manifest))
        if mode == "isolated" and requirements:
            content = requirements.read_text(encoding="utf-8")
            if re.search(
                r"^\s*xb[-_]svcb[-_]plugin[-_]sdk(?:\s|[<=>@;]|$)",
                content,
                re.MULTILINE | re.IGNORECASE,
            ):
                raise RuntimeError("requirements 不能包含 xb-svcb-plugin-sdk；SDK 由宿主提供")
            if any(line.strip() and not line.lstrip().startswith("#") for line in content.splitlines()):
                self._notify(
                    on_stage,
                    _STAGE_DEPENDENCIES,
                    "安装 requirements 中的插件依赖（pip install）…",
                )

                def on_pip_line(line: str) -> None:
                    # pip 在管道里按行输出；把最后一行透出去，用户能看到真实进度。
                    self._notify(on_stage, _STAGE_DEPENDENCIES, f"安装依赖：{line[:160]}")

                self._run(
                    [
                        str(python),
                        "-m",
                        "pip",
                        "install",
                        "--disable-pip-version-check",
                        "--no-input",
                        "--no-cache-dir",
                        "--requirement",
                        str(requirements),
                    ],
                    "安装 requirements 中的插件依赖",
                    timeout=1800,
                    pip=True,
                    cwd=plugin_dir,
                    on_line=on_pip_line,
                )
                self._notify(on_stage, _STAGE_VERIFY, "校验插件依赖完整性（pip check）…")
                self._run(
                    [str(python), "-m", "pip", "check"],
                    "检查插件依赖完整性",
                    timeout=120,
                    pip=True,
                )
        elif mode == "bundled":
            self._notify(on_stage, _STAGE_DEPENDENCIES, "使用插件自带的离线依赖（vendor）")
        metadata = {
            "schema": 1,
            "plugin_id": manifest["id"],
            "mode": mode,
            "requirements_sha256": requirements_hash,
            "python_version": python_version,
        }
        temporary = environment / f"{_METADATA_NAME}.tmp"
        temporary.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(environment / _METADATA_NAME)

    @staticmethod
    def _environment(*, pip: bool) -> dict[str, str]:
        env = os.environ.copy()
        for name in ("PYTHONHOME", "PYTHONPATH", "PIP_TARGET", "PIP_PREFIX"):
            env.pop(name, None)
        env.update({
            "PYTHONNOUSERSITE": "1",
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
        })
        if pip:
            env.update({"PIP_REQUIRE_VIRTUALENV": "true", "PIP_USER": "0"})
        return env

    @staticmethod
    def _run(
        command: list[str],
        label: str,
        *,
        timeout: int,
        pip: bool,
        cwd: Path | None = None,
        on_line: Callable[[str], None] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        env = PluginEnvironmentManager._environment(pip=pip)
        if on_line is None:
            try:
                completed = subprocess.run(
                    command,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout,
                    cwd=cwd,
                    env=env,
                    check=False,
                    **config.subprocess_no_window(),
                )
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(f"{label}超时，已终止") from exc
            except OSError as exc:
                raise RuntimeError(f"{label}无法启动：{exc}") from exc
            if completed.returncode != 0:
                detail = ((completed.stderr or "") + "\n" + (completed.stdout or "")).strip()
                raise RuntimeError(f"{label}失败：{detail[-5000:] or f'退出码 {completed.returncode}'}")
            return completed

        # 需要实时进度时改为流式读取（pip 会持续输出 Collecting / Installing 行）。
        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=cwd,
                env=env,
                **config.subprocess_no_window(),
            )
        except OSError as exc:
            raise RuntimeError(f"{label}无法启动：{exc}") from exc
        expired = threading.Event()

        def _stop() -> None:
            expired.set()
            try:
                process.kill()
            except OSError:
                pass

        watchdog = threading.Timer(max(1, timeout), _stop)
        watchdog.daemon = True
        watchdog.start()
        chunks: list[str] = []
        try:
            if process.stdout is not None:
                for raw in iter(process.stdout.readline, ""):
                    if not raw:
                        break
                    chunks.append(raw)
                    if len(chunks) > 400:
                        del chunks[:200]
                    text = raw.strip()
                    if text:
                        try:
                            on_line(text)
                        except Exception:  # noqa: BLE001 - 进度输出失败不影响安装
                            pass
                process.stdout.close()
            returncode = process.wait()
        finally:
            watchdog.cancel()
            if process.poll() is None:
                try:
                    process.kill()
                except OSError:
                    pass
                process.wait()
        if expired.is_set():
            raise RuntimeError(f"{label}超时，已终止")
        stdout = "".join(chunks)
        if returncode != 0:
            raise RuntimeError(f"{label}失败：{stdout.strip()[-5000:] or f'退出码 {returncode}'}")
        return subprocess.CompletedProcess(command, returncode, stdout, "")

    @staticmethod
    def _remove_path(path: Path) -> None:
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)
