"""工作流「VST3 插件」节点的原生插件窗口（打开插件自带 GUI 调参）。

工作流节点没有编辑器工程 / 片段上下文，所以这里只打开插件自身的界面、不挂实时
监听：用户调完关闭窗口，我们把插件写回的完整状态与参数留给画布存进节点，
下一次运行工作流时再带给 JUCE Host 做离线渲染。

会话模型与编辑器的插件窗口一致（open → sync 轮询 → close），区别是不需要
transport / monitor：工作流节点是离线渲染，试听在运行工作流之后。
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from .adapters import plugin_host as create_plugin_host
from .ports import PluginHostPort


class WorkflowPluginService:
    """工作流 VST3 节点的插件界面会话（打开 / 同步 / 关闭）。"""

    def __init__(self, plugin_host: PluginHostPort | None = None) -> None:
        self._plugin_host = plugin_host or create_plugin_host()
        self._sessions: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()

    def status(self) -> dict[str, Any]:
        return self._plugin_host.status()

    @staticmethod
    def effect_of(params: Any) -> dict[str, Any]:
        """节点参数 → Host 认识的效果结构（路径 / 参数 / 完整状态）。"""
        data = params if isinstance(params, dict) else {}
        parameters = data.get("parameters")
        return {
            "type": "vst3",
            "params": {
                "path": str(data.get("path") or data.get("plugin_path") or "").strip(),
                "plugin_name": str(data.get("plugin_name") or ""),
                "block_size": _as_int(data.get("block_size"), 512),
                "state": str(data.get("state") or ""),
                "parameters": parameters if isinstance(parameters, dict) else {},
            },
        }

    def open_window(
        self,
        params: Any,
        parent_window: str = "",
    ) -> dict[str, Any]:
        effect = self.effect_of(params)
        plugin_path = effect["params"]["path"]
        if not plugin_path:
            return {**self.status(), "ok": False, "error": "还没选择插件"}
        if not Path(plugin_path).exists():
            return {**self.status(), "ok": False, "error": f"VST3 插件不存在：{plugin_path}"}
        result = self._plugin_host.show_editor(
            effect,
            project_id="",
            clip_id="",
            effect_id="",
            parent_window=str(parent_window or ""),
            monitor=None,
        )
        session_id = str(result.get("session_id") or "")
        if result.get("ok") and session_id:
            with self._lock:
                self._sessions[session_id] = {
                    "path": plugin_path,
                    "name": effect["params"]["plugin_name"],
                }
            result["session_id"] = session_id
        return self._public(result)

    def sync_window(self, session_id: str) -> dict[str, Any]:
        """轮询窗口状态：``closed`` 为真时顺便把会话回收。"""
        key = str(session_id or "")
        if not self._known(key):
            return {
                "closed": True,
                **self.status(),
                "ok": False,
                "error": "插件窗口会话不存在",
            }
        result = self._plugin_host.sync_editor(key, {})
        if result.get("closed") or not result.get("ok"):
            with self._lock:
                self._sessions.pop(key, None)
        return self._public(result)

    def close_window(self, session_id: str) -> dict[str, Any]:
        """关闭窗口（用户自己关掉原生窗口时同样适用，Host 会读回最终状态）。"""
        key = str(session_id or "")
        if not self._known(key):
            return {
                "closed": True,
                **self.status(),
                "ok": False,
                "error": "插件窗口会话不存在",
            }
        result = self._plugin_host.close_editor(key)
        with self._lock:
            self._sessions.pop(key, None)
        return self._public(result)

    def _known(self, session_id: str) -> bool:
        with self._lock:
            return session_id in self._sessions

    @classmethod
    def _public(cls, result: Any) -> dict[str, Any]:
        """把 Host 的原始返回收敛成画布好用的形状（参数 / 状态 / 名称）。"""
        payload = dict(result) if isinstance(result, dict) else {}
        plugin = payload.get("plugin")
        plugin = plugin if isinstance(plugin, dict) else {}
        raw_values = plugin.get("parameter_values")
        payload["parameters"] = (
            {str(key): value for key, value in raw_values.items() if _is_number(value)}
            if isinstance(raw_values, dict)
            else {}
        )
        payload["state"] = str(plugin.get("state") or "")
        payload["plugin_name"] = str(plugin.get("name") or "")
        payload.pop("plugin", None)  # state 已单独给出，避免整包重复传输
        payload.pop("monitor", None)
        return payload


def _as_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)
