"""Optional engine component selection and runtime management (use case)."""

from __future__ import annotations

import threading
import time
import uuid
from typing import Any

from domain.engines import (
    COMPONENT_BY_ID,
    ENGINE_COMPONENTS_SCHEMA,
    ENGINE_COMPONENTS_SETTING,
    default_component_ids,
    normalize_component_ids,
    selected_component_ids,
)
from .ports import EngineComponentManager, SettingsRepository


class EngineManagerService:
    """Persist the user's engine selection and apply it in the background.

    Only the four singing-voice conversion engines (svc/rvc/seedvc/ddsp) are
    selectable here.  Applying a change installs selected engines that are not
    ready, then reconciles shared runtimes so directories with no remaining
    selected conversion engine are released.  UVR / PyMSS / AI Vocal Enhancement
    remain installer-managed and can pin a shared runtime.  Engine sources and
    base weights are kept (see the adapter).
    """

    def __init__(
        self,
        settings: SettingsRepository,
        manager: EngineComponentManager,
    ) -> None:
        self._settings = settings
        self._manager = manager
        self._lock = threading.RLock()
        self._job: dict[str, Any] | None = None
        self._worker: threading.Thread | None = None

    # ---- selection -----------------------------------------------------

    def selected_ids(self) -> tuple[str, ...]:
        return selected_component_ids(self._settings)

    def _save_selection(self, ids: tuple[str, ...]) -> None:
        self._settings.set(
            ENGINE_COMPONENTS_SETTING,
            {"version": ENGINE_COMPONENTS_SCHEMA, "selected": list(ids)},
        )

    def ensure_default_selection(self) -> bool:
        """Persist a first-run selection equal to the engines that are present.

        New installers build shared runtimes but only ship the SVC engine
        payload.  Defaulting to "all components" would therefore show RVC,
        SeedVC and DDSP as selected-but-missing on the home page.  Existing
        installs keep their explicit choice; a legacy install without the
        setting keeps every installed component selected.
        """
        try:
            existing = self._settings.get(ENGINE_COMPONENTS_SETTING, None)
        except Exception:  # noqa: BLE001 - 设置不可读时走默认值
            existing = None
        if existing is not None:
            return False
        try:
            installed = tuple(self._manager.installed_component_ids())
        except Exception:  # noqa: BLE001 - 管理器不可用时退回全部组件
            installed = ()
        selected = installed or default_component_ids()
        self._save_selection(tuple(item for item in selected if item in COMPONENT_BY_ID))
        return True

    # ---- status --------------------------------------------------------

    def _decorate(self, described: dict[str, Any], selected: tuple[str, ...]) -> dict[str, Any]:
        chosen = set(selected)
        components: list[dict[str, Any]] = []
        for raw in described.get("components") or []:
            item = dict(raw)
            component_id = str(item.get("id") or "")
            installed = bool(item.get("installed"))
            is_selected = component_id in chosen
            item["selected"] = is_selected
            if installed and is_selected:
                state = "installed"
            elif installed and not is_selected:
                # Runtime shared with a still-selected component; the env was
                # necessarily kept but the component is hidden from detection.
                state = "disabled"
            elif is_selected:
                state = "missing"
            else:
                state = "not_installed"
            item["state"] = state
            components.append(item)
        return {
            **described,
            "components": components,
            "selected": list(selected),
            "job": self.current_job(),
        }

    def status(self) -> dict[str, Any]:
        described = self._manager.describe()
        return self._decorate(described, self.selected_ids())

    def current_job(self) -> dict[str, Any] | None:
        with self._lock:
            return dict(self._job) if self._job else None

    def job(self, job_id: str = "") -> dict[str, Any] | None:
        with self._lock:
            if job_id and self._job and self._job.get("id") != job_id:
                return None
            return dict(self._job) if self._job else None

    # ---- apply selection ----------------------------------------------

    def apply_selection(self, payload: Any) -> dict[str, Any]:
        selected = normalize_component_ids(payload)
        if selected is None:
            return {"ok": False, "error": "引擎选择格式无效"}
        with self._lock:
            if self._job and self._job.get("status") == "running":
                return {"ok": False, "error": "正在处理上一次更改，请等待完成。"}
            self._save_selection(selected)
            described = self._manager.describe()
            components = described.get("components") or []
            chosen = set(selected)
            install_ids = [
                str(item.get("id"))
                for item in components
                if str(item.get("id")) in chosen and not item.get("installed")
            ]
            disabled_ids = [
                str(item.get("id"))
                for item in components
                if str(item.get("id")) not in chosen
                and (item.get("installed") or item.get("payload_present"))
            ]
            job = {
                "id": uuid.uuid4().hex[:12],
                "status": "running",
                "phase": "prepare",
                "message": "正在准备引擎更改…",
                "percent": 0,
                "current": "",
                "started_at": time.time(),
                "finished_at": None,
                "error": "",
                "log_path": "",
                "results": [],
                "selected": list(selected),
                "install": install_ids,
                "disable": disabled_ids,
            }
            self._job = job
            self._worker = threading.Thread(
                target=self._run_job,
                args=(job["id"], selected, install_ids, disabled_ids),
                daemon=True,
                name="engine-manager",
            )
            self._worker.start()
        return {"ok": True, "job": job}

    # ---- background job ------------------------------------------------

    def _update_job(self, job_id: str, **changes: Any) -> None:
        with self._lock:
            if not self._job or self._job.get("id") != job_id:
                return
            self._job.update(changes)

    def _append_result(self, job_id: str, result: dict[str, Any]) -> None:
        with self._lock:
            if not self._job or self._job.get("id") != job_id:
                return
            results = self._job.setdefault("results", [])
            results.append(result)
            self._job["results"] = results[-40:]

    def _progress_callback(self, job_id: str, start: int, span: int, label: str):
        def callback(percent: str, message: str) -> None:
            try:
                value = int(percent)
            except (TypeError, ValueError):
                value = 0
            mapped = start + max(0, min(100, value)) * span // 100
            self._update_job(
                job_id,
                percent=max(0, min(100, mapped)),
                message=f"{label}：{message}" if message else label,
            )

        return callback

    def _run_job(
        self,
        job_id: str,
        selected: tuple[str, ...],
        install_ids: list[str],
        disabled_ids: list[str],
    ) -> None:
        failures: list[str] = []
        try:
            total_ops = len(install_ids) + len(disabled_ids)
            overall_cursor = 5
            per_op = 80 // total_ops if total_ops else 0
            if install_ids:
                self._update_job(job_id, phase="install", message="开始安装所选引擎的运行环境…")
            for component in install_ids:
                label = COMPONENT_BY_ID.get(component)
                name = label.name if label else component
                self._update_job(
                    job_id,
                    current=component,
                    percent=overall_cursor,
                    message=f"正在安装 {name}…",
                )
                result = self._manager.install(
                    component,
                    self._progress_callback(
                        job_id, overall_cursor, per_op, f"安装 {name}"
                    ),
                )
                overall_cursor += per_op
                ok = bool(result.get("ok"))
                self._append_result(
                    job_id,
                    {
                        "component": component,
                        "action": "install",
                        "ok": ok,
                        "message": str(result.get("message") or result.get("error") or ""),
                        "log_path": str(result.get("log_path") or ""),
                    },
                )
                if result.get("log_path"):
                    self._update_job(job_id, log_path=str(result.get("log_path")))
                if not ok:
                    failures.append(str(result.get("error") or f"{name} 安装失败"))

            if disabled_ids:
                self._update_job(
                    job_id,
                    phase="uninstall",
                    message="开始移除已取消引擎的引擎文件…",
                )
            for component in disabled_ids:
                label = COMPONENT_BY_ID.get(component)
                name = label.name if label else component
                self._update_job(
                    job_id,
                    current=component,
                    percent=overall_cursor,
                    message=f"正在移除 {name} 引擎文件…",
                )
                result = self._manager.uninstall(
                    component,
                    self._progress_callback(
                        job_id, overall_cursor, per_op, f"移除 {name}"
                    ),
                )
                overall_cursor += per_op
                ok = bool(result.get("ok"))
                self._append_result(
                    job_id,
                    {
                        "component": component,
                        "action": "uninstall",
                        "ok": ok,
                        "message": str(result.get("message") or result.get("error") or ""),
                        "removed": bool(result.get("removed")),
                    },
                )
                if not ok:
                    failures.append(str(result.get("error") or f"{name} 卸载失败"))

            # Components the user deselected must disappear from detection even
            # when their runtime can't be released alone.  Reconcile handles the
            # actual runtime cleanup after all installs and engine removals.
            if install_ids or disabled_ids:
                self._update_job(
                    job_id,
                    phase="reconcile",
                    percent=max(overall_cursor, 85),
                    message="正在检查可释放的共享运行环境…",
                )
            else:
                self._update_job(
                    job_id,
                    phase="reconcile",
                    percent=5,
                    message="正在检查可释放的共享运行环境…",
                )
            reconcile = self._manager.reconcile(
                selected,
                self._progress_callback(job_id, 88 if (install_ids or disabled_ids) else 5, 10, "清理运行环境"),
            )
            removed = reconcile.get("removed") or []
            kept = reconcile.get("kept") or []
            self._append_result(
                job_id,
                {
                    "component": "",
                    "action": "reconcile",
                    "ok": bool(reconcile.get("ok")),
                    "message": (
                        f"已释放 {len(removed)} 个运行环境"
                        if removed
                        else "没有可释放的运行环境（可能仍被已选引擎、UVR、PyMSS 或 AI 歌声增强使用）"
                    ),
                    "removed": removed,
                    "kept": kept,
                },
            )
            if not reconcile.get("ok"):
                failures.append(str(reconcile.get("error") or "清理运行环境失败"))
        except Exception as exc:  # noqa: BLE001 - 后台任务失败必须落回任务状态
            failures.append(str(exc))
        finally:
            cleanup = getattr(self._manager, "cleanup_transient_downloads", None)
            if callable(cleanup):
                try:
                    cleanup()
                except Exception:  # noqa: BLE001 - 清理缓存不应改变安装结果
                    pass
            with self._lock:
                if self._job and self._job.get("id") == job_id:
                    failed = bool(failures)
                    self._job.update(
                        {
                            "status": "failed" if failed else "done",
                            "phase": "done" if not failed else "failed",
                            "percent": 100,
                            "current": "",
                            "finished_at": time.time(),
                            "error": failures[0] if failures else "",
                            "message": (
                                "引擎更改完成"
                                if not failed
                                else "引擎更改部分失败，请查看日志或重试。"
                            ),
                        }
                    )
                    self._worker = None
