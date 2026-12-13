"""音频编辑器命令层（纯领域规则）。

AI 助手不生成代码，而是调用这里定义的命令。命令与用户在编辑器里能做的编辑
一一对应：片段、音轨、角色、效果链、音量包络、VST3 效果节点。命令只修改传入的
工程字典，不读写文件、不保存，方便用例层把一整轮 AI 操作合并成一个可撤销步骤。

所有命令都返回 ``{"action", "ok", "summary", ...}``；非法参数抛
``EditorCommandError``。批量执行默认原子：任一命令失败会回滚整批修改。
"""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any

from .audio_effect_catalog import (
    default_effect_params,
    effect_definition,
    is_plugin_type,
    normalize_effect_params,
)
from .audio_editor_rules import (
    MAX_ENVELOPE_VOLUME,
    MAX_ROLE_VOLUME,
    clean_volume_envelope,
    normalize_channel,
    project_duration,
)
from .identity import new_id

TRACK_TYPES = ("source", "vocal", "bgm", "ai", "effect", "audio")
DEFAULT_ROLE_COLOR = "#4f8cff"
MIN_CLIP_DURATION = 0.05
MAX_FADE_SECONDS = 2.0
MAX_TRACK_VOLUME = 2.0
_HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


class EditorCommandError(ValueError):
    """命令参数或目标不合法；``code`` 供 AI 与前端区分错误类型。"""

    def __init__(self, message: str, code: str = "invalid_command") -> None:
        super().__init__(message)
        self.code = code


def _text(value: Any, limit: int = 500) -> str:
    return str(value or "").strip()[:limit]


def _number(value: Any, default: float | None = None) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if number != number or number in (float("inf"), float("-inf")):
        return default
    return number


def _number_in(value: Any, low: float, high: float, default: float, label: str) -> float:
    number = _number(value, default)
    if number is None:
        raise EditorCommandError(f"{label}必须是数字")
    return max(low, min(high, number))


def _bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"1", "true", "yes", "on", "是"}:
            return True
        if lowered in {"0", "false", "no", "off", "否"}:
            return False
    return default


def find_track(project: dict[str, Any], track_id: str) -> dict[str, Any] | None:
    wanted = _text(track_id, 200)
    if not wanted:
        return None
    return next(
        (item for item in project.get("tracks", []) or [] if item.get("id") == wanted),
        None,
    )


def find_clip(project: dict[str, Any], clip_id: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """返回 (track, clip)；片段 ID 在工程内唯一。"""
    wanted = _text(clip_id, 200)
    if not wanted:
        return None, None
    for track in project.get("tracks", []) or []:
        for clip in track.get("clips", []) or []:
            if clip.get("id") == wanted:
                return track, clip
    return None, None


def find_role(project: dict[str, Any], role_id: str) -> dict[str, Any] | None:
    wanted = _text(role_id, 200)
    if not wanted:
        return None
    return next(
        (item for item in project.get("roles", []) or [] if item.get("id") == wanted),
        None,
    )


def _require_track(project: dict[str, Any], track_id: str) -> dict[str, Any]:
    track = find_track(project, track_id)
    if not track:
        raise EditorCommandError(f"音轨不存在：{track_id}", "track_not_found")
    return track


def _require_clip(project: dict[str, Any], clip_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    track, clip = find_clip(project, clip_id)
    if not track or not clip:
        raise EditorCommandError(f"片段不存在：{clip_id}", "clip_not_found")
    return track, clip


def _require_role(project: dict[str, Any], role_id: str) -> dict[str, Any]:
    role = find_role(project, role_id)
    if not role:
        raise EditorCommandError(f"角色不存在：{role_id}", "role_not_found")
    return role


def _require_unlocked(track: dict[str, Any], clip: dict[str, Any] | None = None) -> None:
    if track.get("locked"):
        raise EditorCommandError(f"音轨「{track.get('name') or track.get('id')}」已锁定", "track_locked")
    if clip is not None and clip.get("locked"):
        raise EditorCommandError(f"片段「{clip.get('name') or clip.get('id')}」已锁定", "clip_locked")


def _touch(project: dict[str, Any]) -> float:
    duration = project_duration(project)
    project["duration"] = duration
    return duration


def _clip_label(clip: dict[str, Any]) -> str:
    return _text(clip.get("name")) or _text(clip.get("id")) or "片段"


def _track_label(track: dict[str, Any]) -> str:
    return _text(track.get("name")) or _text(track.get("id")) or "音轨"


def _role_label(role: dict[str, Any]) -> str:
    return _text(role.get("name")) or _text(role.get("id")) or "角色"


def _effects_for(
    project: dict[str, Any], scope: str, target_id: str, *, check_lock: bool = True
) -> list[dict[str, Any]]:
    scope = _text(scope, 20).lower()
    if scope == "clip":
        track, clip = _require_clip(project, target_id)
        if check_lock:
            _require_unlocked(track, clip)
        effects = clip.get("effects")
        if not isinstance(effects, list):
            effects = []
            clip["effects"] = effects
        return effects
    if scope == "track":
        track = _require_track(project, target_id)
        if check_lock:
            _require_unlocked(track)
        effects = track.get("effects")
        if not isinstance(effects, list):
            effects = []
            track["effects"] = effects
        return effects
    if scope == "role":
        role = _require_role(project, target_id)
        effects = role.get("effects")
        if not isinstance(effects, list):
            effects = []
            role["effects"] = effects
        return effects
    raise EditorCommandError("效果作用范围必须是 clip / track / role", "invalid_scope")


def _locate_effect(
    project: dict[str, Any], effect_id: str, scope: str = "", target_id: str = ""
) -> tuple[str, str, list[dict[str, Any]], dict[str, Any]]:
    wanted = _text(effect_id, 200)
    if not wanted:
        raise EditorCommandError("缺少效果器 ID", "effect_not_found")
    scopes: list[tuple[str, str]] = []
    if scope and target_id:
        scopes.append((scope, target_id))
    else:
        scopes.extend(("clip", str(clip.get("id") or "")) for track in project.get("tracks", []) or [] for clip in track.get("clips", []) or [])
        scopes.extend(("track", str(track.get("id") or "")) for track in project.get("tracks", []) or [])
        scopes.extend(("role", str(role.get("id") or "")) for role in project.get("roles", []) or [])
    seen: set[tuple[str, str]] = set()
    for item_scope, item_target in scopes:
        key = (item_scope, item_target)
        if not item_target or key in seen:
            continue
        seen.add(key)
        try:
            effects = _effects_for(project, item_scope, item_target, check_lock=False)
        except EditorCommandError:
            continue
        for effect in effects:
            if isinstance(effect, dict) and str(effect.get("id") or "") == wanted:
                return item_scope, item_target, effects, effect
    raise EditorCommandError(f"效果器不存在：{effect_id}", "effect_not_found")


def _envelope_value_at(points: list[dict[str, float]], time_value: float) -> float:
    if not points:
        return 1.0
    ordered = sorted(points, key=lambda point: float(point.get("time") or 0.0))
    first = ordered[0]
    if time_value <= float(first.get("time") or 0.0):
        return float(first.get("volume") or 0.0)
    previous = first
    for point in ordered[1:]:
        point_time = float(point.get("time") or 0.0)
        if time_value <= point_time:
            span = point_time - float(previous.get("time") or 0.0)
            if span <= 1e-9:
                return float(point.get("volume") or 0.0)
            ratio = (time_value - float(previous.get("time") or 0.0)) / span
            start_value = float(previous.get("volume") or 0.0)
            end_value = float(point.get("volume") or 0.0)
            return start_value + (end_value - start_value) * ratio
        previous = point
    return float(previous.get("volume") or 0.0)


def slice_envelope(
    raw: Any, source_duration: float, start: float, end: float
) -> list[dict[str, float]]:
    """按片段内相对时间切出音量包络，并在边界补插值点。"""
    normalized = clean_volume_envelope(raw, source_duration)
    if not normalized:
        return []
    start = max(0.0, min(source_duration, start))
    end = max(start, min(source_duration, end))
    duration = max(0.01, end - start)
    sliced: list[dict[str, float]] = [
        {"time": 0.0, "volume": _envelope_value_at(normalized, start)}
    ]
    for point in normalized:
        point_time = float(point.get("time") or 0.0)
        if start < point_time < end:
            sliced.append(
                {"time": round(point_time - start, 3), "volume": float(point.get("volume") or 0.0)}
            )
    sliced.append(
        {"time": round(duration, 3), "volume": _envelope_value_at(normalized, end)}
    )
    return clean_volume_envelope(sliced, duration)


def _clamp_plugin_parameters(raw: Any) -> dict[str, Any]:
    """VST3 参数使用 JUCE 的归一化 0..1 值；非数字原样保留（如预设名）。"""
    if not isinstance(raw, dict):
        return {}
    normalized: dict[str, Any] = {}
    for key, value in raw.items():
        try:
            number = float(value)
        except (TypeError, ValueError):
            normalized[str(key)] = value
            continue
        normalized[str(key)] = max(0.0, min(1.0, number))
    return normalized


def _clean_effect_payload(effect_type: str, params: Any, name: str = "") -> dict[str, Any]:
    normalized_type = _text(effect_type, 40).lower().replace("-", "_")
    definition = effect_definition(normalized_type)
    if not definition:
        raise EditorCommandError(f"未知效果器类型：{effect_type}", "unknown_effect")
    if is_plugin_type(normalized_type):
        normalized_type = "plugin"
    params_in = params if isinstance(params, dict) else {}
    if normalized_type == "plugin":
        path = _text(params_in.get("path") or params_in.get("plugin_path"), 1000)
        if not path:
            raise EditorCommandError("VST3 效果器必须提供插件路径 path", "plugin_path_required")
        parameters = params_in.get("parameters")
        cleaned = {
            **default_effect_params("plugin"),
            **params_in,
            "path": path,
            "parameters": _clamp_plugin_parameters(parameters),
        }
        cleaned.setdefault("plugin_name", _text(params_in.get("plugin_name"), 200))
        plugin_name = (
            _text(cleaned.get("plugin_name"), 200)
            or Path(path.replace("\\", "/")).stem
            or "VST3 插件"
        )
        return {
            "type": "plugin",
            "name": _text(name, 200) or plugin_name,
            "params": cleaned,
        }
    return {
        "type": normalized_type,
        "name": _text(name, 200) or str(definition.get("label") or normalized_type),
        "params": normalize_effect_params(normalized_type, params_in),
    }


# ---- 命令实现 ----


def _cmd_update_project(project: dict[str, Any], command: dict[str, Any]) -> dict[str, Any]:
    changed: list[str] = []
    if "title" in command:
        title = _text(command.get("title"), 200)
        if not title:
            raise EditorCommandError("工程标题不能为空")
        project["title"] = title
        changed.append(f"标题改为「{title}」")
    metadata = project.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}
        project["metadata"] = metadata
    return {"action": "update_project", "summary": "；".join(changed) or "无改动"}


def _cmd_add_track(project: dict[str, Any], command: dict[str, Any]) -> dict[str, Any]:
    track_type = _text(command.get("type"), 20).lower()
    if track_type not in TRACK_TYPES:
        track_type = "audio"
    name = _text(command.get("name"), 100) or f"新音轨 {len(project.get('tracks', []) or []) + 1}"
    role_id = _text(command.get("role_id"), 200)
    if role_id:
        _require_role(project, role_id)
    track = {
        "id": new_id("trk_"),
        "name": name,
        "type": track_type,
        "clips": [],
        "effects": [],
        "locked": False,
        "mute": False,
        "volume": 1.0,
        "metadata": {"role_id": role_id} if role_id else {},
    }
    if not isinstance(project.get("tracks"), list):
        project["tracks"] = []
    project["tracks"].append(track)
    _touch(project)
    return {
        "action": "add_track",
        "summary": f"新增音轨「{name}」（{track['id']}）",
        "track_id": track["id"],
    }


def _cmd_update_track(project: dict[str, Any], command: dict[str, Any]) -> dict[str, Any]:
    track = _require_track(project, str(command.get("track_id") or ""))
    if track.get("locked"):
        unlocking = "locked" in command and not _bool(command.get("locked"), True)
        other_changes = any(key in command for key in ("name", "type", "mute", "volume"))
        if other_changes and not unlocking:
            raise EditorCommandError(f"音轨「{_track_label(track)}」已锁定", "track_locked")
        if unlocking:
            track["locked"] = False
    changes: list[str] = []
    if "name" in command:
        name = _text(command.get("name"), 100)
        if not name:
            raise EditorCommandError("音轨名称不能为空")
        track["name"] = name
        changes.append(f"重命名为「{name}」")
    if "type" in command:
        track_type = _text(command.get("type"), 20).lower()
        if track_type not in TRACK_TYPES:
            raise EditorCommandError(f"未知音轨类型：{track_type}")
        track["type"] = track_type
        changes.append(f"类型改为 {track_type}")
    if "mute" in command:
        track["mute"] = _bool(command.get("mute"), bool(track.get("mute")))
        changes.append("静音" if track["mute"] else "取消静音")
    if "locked" in command:
        track["locked"] = _bool(command.get("locked"), bool(track.get("locked")))
        changes.append("锁定" if track["locked"] else "解锁")
    if "volume" in command:
        track["volume"] = _number_in(
            command.get("volume"), 0.0, MAX_TRACK_VOLUME, float(track.get("volume") or 1.0), "音轨音量"
        )
        changes.append(f"音量 {track['volume']:.2f}")
    return {
        "action": "update_track",
        "summary": f"音轨「{_track_label(track)}」{'；'.join(changes) or '无改动'}",
        "track_id": track.get("id"),
    }


def _cmd_delete_track(project: dict[str, Any], command: dict[str, Any]) -> dict[str, Any]:
    track = _require_track(project, str(command.get("track_id") or ""))
    if track.get("locked"):
        raise EditorCommandError(f"音轨「{_track_label(track)}」已锁定", "track_locked")
    clips = len(track.get("clips") or [])
    project["tracks"] = [item for item in project.get("tracks", []) or [] if item is not track]
    _touch(project)
    return {
        "action": "delete_track",
        "summary": f"删除音轨「{_track_label(track)}」及其 {clips} 个片段",
        "track_id": track.get("id"),
    }


def _cmd_update_clip(project: dict[str, Any], command: dict[str, Any]) -> dict[str, Any]:
    track, clip = _require_clip(project, str(command.get("clip_id") or ""))
    if track.get("locked"):
        raise EditorCommandError(f"音轨「{_track_label(track)}」已锁定", "track_locked")
    if clip.get("locked"):
        unlocking = "locked" in command and not _bool(command.get("locked"), True)
        if not unlocking:
            raise EditorCommandError(f"片段「{_clip_label(clip)}」已锁定", "clip_locked")
        clip["locked"] = False
    changes: list[str] = []
    if "name" in command:
        name = _text(command.get("name"), 200)
        if not name:
            raise EditorCommandError("片段名称不能为空")
        clip["name"] = name
        changes.append(f"重命名为「{name}」")
    for field in ("start", "end", "offset"):
        if field in command:
            low = 0.0
            value = _number_in(command.get(field), low, 24 * 3600.0, float(clip.get(field) or 0.0), field)
            clip[field] = value
    try:
        start = float(clip.get("start") or 0.0)
        end = float(clip.get("end") or 0.0)
    except (TypeError, ValueError):
        raise EditorCommandError("片段时间无效") from None
    if end - start < MIN_CLIP_DURATION:
        raise EditorCommandError(
            f"片段至少需要 {MIN_CLIP_DURATION:.2f} 秒（当前 {end - start:.2f} 秒）", "clip_too_short"
        )
    if "start" in command or "end" in command or "offset" in command:
        changes.append(f"时间 {start:.2f}s → {end:.2f}s")
    if "volume" in command:
        clip["volume"] = _number_in(command.get("volume"), 0.0, 2.0, float(clip.get("volume") or 1.0), "片段音量")
        changes.append(f"音量 {clip['volume']:.2f}")
    if "mute" in command:
        clip["mute"] = _bool(command.get("mute"), bool(clip.get("mute")))
        changes.append("静音" if clip["mute"] else "取消静音")
    if "locked" in command:
        clip["locked"] = _bool(command.get("locked"), bool(clip.get("locked")))
        changes.append("锁定" if clip["locked"] else "解锁")
    duration = max(MIN_CLIP_DURATION, end - start)
    if "fade_in" in command:
        clip["fade_in"] = _number_in(command.get("fade_in"), 0.0, min(MAX_FADE_SECONDS, duration), float(clip.get("fade_in") or 0.0), "淡入")
        changes.append(f"淡入 {clip['fade_in']:.2f}s")
    if "fade_out" in command:
        clip["fade_out"] = _number_in(command.get("fade_out"), 0.0, min(MAX_FADE_SECONDS, duration), float(clip.get("fade_out") or 0.0), "淡出")
        changes.append(f"淡出 {clip['fade_out']:.2f}s")
    if "channel" in command:
        clip["channel"] = normalize_channel(command.get("channel"))
        changes.append(f"声道 {clip['channel']}")
    if "time_stretch" in command:
        clip["time_stretch"] = _number_in(command.get("time_stretch"), 0.25, 4.0, float(clip.get("time_stretch") or 1.0), "拉伸倍率")
        changes.append(f"拉伸 {clip['time_stretch']:.2f}×")
    _touch(project)
    return {
        "action": "update_clip",
        "summary": f"片段「{_clip_label(clip)}」{'；'.join(changes) or '无改动'}",
        "clip_id": clip.get("id"),
        "track_id": track.get("id"),
    }


def _cmd_move_clip(project: dict[str, Any], command: dict[str, Any]) -> dict[str, Any]:
    source_track, clip = _require_clip(project, str(command.get("clip_id") or ""))
    _require_unlocked(source_track, clip)
    target_track = source_track
    target_id = _text(command.get("track_id"), 200)
    if target_id and target_id != source_track.get("id"):
        target_track = _require_track(project, target_id)
        _require_unlocked(target_track)
    try:
        duration = float(clip.get("end") or 0.0) - float(clip.get("start") or 0.0)
    except (TypeError, ValueError):
        duration = 0.0
    if duration < MIN_CLIP_DURATION:
        raise EditorCommandError("片段时长无效", "clip_too_short")
    start = _number_in(command.get("start", clip.get("start")), 0.0, 24 * 3600.0, float(clip.get("start") or 0.0), "起始时间")
    if "start" not in command and target_track is not source_track:
        start = float(clip.get("start") or 0.0)
    clip["start"] = start
    clip["end"] = round(start + duration, 6)
    if target_track is not source_track:
        source_track["clips"] = [item for item in source_track.get("clips", []) or [] if item is not clip]
        target_track.setdefault("clips", []).append(clip)
    _touch(project)
    return {
        "action": "move_clip",
        "summary": f"片段「{_clip_label(clip)}」移动到 {start:.2f}s"
        + (f"、音轨「{_track_label(target_track)}」" if target_track is not source_track else ""),
        "clip_id": clip.get("id"),
        "track_id": target_track.get("id"),
    }


def _cmd_delete_clip(project: dict[str, Any], command: dict[str, Any]) -> dict[str, Any]:
    track, clip = _require_clip(project, str(command.get("clip_id") or ""))
    _require_unlocked(track, clip)
    track["clips"] = [item for item in track.get("clips", []) or [] if item is not clip]
    _touch(project)
    return {
        "action": "delete_clip",
        "summary": f"删除片段「{_clip_label(clip)}」",
        "clip_id": clip.get("id"),
        "track_id": track.get("id"),
    }


def _cmd_duplicate_clip(project: dict[str, Any], command: dict[str, Any]) -> dict[str, Any]:
    source_track, source = _require_clip(project, str(command.get("clip_id") or ""))
    target_id = _text(command.get("track_id"), 200)
    target_track = _require_track(project, target_id) if target_id else source_track
    _require_unlocked(source_track, source)
    if target_track is not source_track:
        _require_unlocked(target_track)
    try:
        duration = float(source.get("end") or 0.0) - float(source.get("start") or 0.0)
    except (TypeError, ValueError):
        duration = 0.0
    default_start = float(source.get("start") or 0.0) + max(MIN_CLIP_DURATION, duration)
    start = _number_in(command.get("start", default_start), 0.0, 24 * 3600.0, default_start, "起始时间")
    clone = copy.deepcopy(source)
    clone["id"] = new_id("clp_")
    clone["name"] = _text(command.get("name"), 200) or f"{_clip_label(source)} 副本"
    clone["start"] = start
    clone["end"] = round(start + max(MIN_CLIP_DURATION, duration), 6)
    clone["locked"] = False
    clone.setdefault("metadata", {})
    if isinstance(clone.get("metadata"), dict):
        clone["metadata"]["duplicated_from"] = source.get("id")
    target_track.setdefault("clips", []).append(clone)
    _touch(project)
    return {
        "action": "duplicate_clip",
        "summary": f"复制片段「{_clip_label(source)}」到 {start:.2f}s",
        "clip_id": clone["id"],
        "track_id": target_track.get("id"),
    }


def _cmd_split_clip(project: dict[str, Any], command: dict[str, Any]) -> dict[str, Any]:
    track, clip = _require_clip(project, str(command.get("clip_id") or ""))
    _require_unlocked(track, clip)
    try:
        start = float(clip.get("start") or 0.0)
        end = float(clip.get("end") or 0.0)
        offset = max(0.0, float(clip.get("offset") or 0.0))
    except (TypeError, ValueError):
        raise EditorCommandError("片段时间无效") from None
    cut = _number(command.get("at"), None)
    if cut is None:
        raise EditorCommandError("缺少剪切位置 at（时间线秒数）")
    if cut <= start + MIN_CLIP_DURATION or cut >= end - MIN_CLIP_DURATION:
        raise EditorCommandError(
            f"剪切位置必须距离片段两端至少 {MIN_CLIP_DURATION:.2f} 秒", "split_too_close"
        )
    source_duration = max(MIN_CLIP_DURATION, end - start)
    right_offset = offset + (cut - start)
    right = copy.deepcopy(clip)
    right["id"] = new_id("clp_")
    right["name"] = f"{_clip_label(clip)} · 后段"
    right["start"] = round(cut, 6)
    right["end"] = end
    right["offset"] = max(0.0, right_offset)
    right["fade_in"] = 0.0
    right["volume_envelope"] = slice_envelope(
        clip.get("volume_envelope"), source_duration, cut - start, end - start
    )
    right.setdefault("metadata", {})
    if isinstance(right.get("metadata"), dict):
        right["metadata"].update(
            {
                "split_parent": clip.get("id"),
                "split_at": round(cut, 6),
                "split_side": "right",
            }
        )
    clip["end"] = round(cut, 6)
    clip["volume_envelope"] = slice_envelope(
        clip.get("volume_envelope"), source_duration, 0.0, cut - start
    )
    clip.setdefault("metadata", {})
    if isinstance(clip.get("metadata"), dict):
        clip["metadata"].update({"split_at": round(cut, 6), "split_side": "left"})
    clips = track.get("clips")
    if not isinstance(clips, list):
        clips = []
        track["clips"] = clips
    index = clips.index(clip) if clip in clips else len(clips) - 1
    clips.insert(index + 1, right)
    _touch(project)
    return {
        "action": "split_clip",
        "summary": f"在 {cut:.2f}s 切开片段「{_clip_label(clip)}」",
        "clip_id": clip.get("id"),
        "new_clip_id": right["id"],
        "track_id": track.get("id"),
    }


def _cmd_add_effect(project: dict[str, Any], command: dict[str, Any]) -> dict[str, Any]:
    scope = _text(command.get("scope"), 20).lower()
    target_id = _text(command.get("target_id"), 200)
    effects = _effects_for(project, scope, target_id)
    raw_params = command.get("params")
    params = dict(raw_params) if isinstance(raw_params, dict) else {}
    # 兼容模型把 VST3 的 path / parameters 直接放在命令顶层。
    for key in ("path", "plugin_path", "plugin_name", "parameters", "state", "block_size"):
        if key in command and key not in params:
            params[key] = command[key]
    payload = _clean_effect_payload(
        str(command.get("type") or ""),
        params,
        _text(command.get("name"), 200),
    )
    effect = {
        "id": new_id("fx_"),
        "type": payload["type"],
        "name": payload["name"],
        "enabled": command.get("enabled", True) is not False,
        "params": payload["params"],
    }
    index = command.get("index")
    if isinstance(index, int) and 0 <= index <= len(effects):
        effects.insert(index, effect)
    else:
        effects.append(effect)
    rendered = effect["name"]
    if effect["type"] == "plugin":
        rendered = f"VST3「{effect['name']}」"
    scope_label = {"clip": "片段", "track": "音轨", "role": "角色"}.get(scope, scope)
    return {
        "action": "add_effect",
        "summary": f"在{scope_label}「{target_id}」添加{rendered}",
        "effect_id": effect["id"],
        "scope": scope,
        "target_id": target_id,
        "plugin": effect["type"] == "plugin",
    }


def _cmd_update_effect(project: dict[str, Any], command: dict[str, Any]) -> dict[str, Any]:
    scope, target_id, _, effect = _locate_effect(
        project,
        str(command.get("effect_id") or ""),
        _text(command.get("scope"), 20).lower(),
        _text(command.get("target_id"), 200),
    )
    _effects_for(project, scope, target_id)
    changes: list[str] = []
    if "name" in command:
        name = _text(command.get("name"), 200)
        if not name:
            raise EditorCommandError("效果器名称不能为空")
        effect["name"] = name
        changes.append(f"命名「{name}」")
    if "enabled" in command:
        effect["enabled"] = _bool(command.get("enabled"), bool(effect.get("enabled", True)))
        changes.append("启用" if effect["enabled"] else "旁通")
    params = command.get("params")
    if isinstance(params, dict):
        current = effect.get("params")
        if not isinstance(current, dict):
            current = {}
        params = dict(params)
        for key in ("parameters", "state", "block_size", "path", "plugin_path", "plugin_name"):
            if key in command and key not in params:
                params[key] = command[key]
        if str(effect.get("type")) == "plugin":
            existing_parameters = current.get("parameters")
            if not isinstance(existing_parameters, dict):
                existing_parameters = {}
            incoming_parameters = params.get("parameters")
            merged = {**current, **params}
            if isinstance(incoming_parameters, dict):
                merged["parameters"] = _clamp_plugin_parameters(
                    {**existing_parameters, **incoming_parameters}
                )
            effect["params"] = merged
        else:
            effect["params"] = normalize_effect_params(
                str(effect.get("type") or ""), {**current, **params}
            )
        changes.append("更新参数")
    if "index" in command and isinstance(command.get("index"), int):
        effects = _effects_for(project, scope, target_id)
        target_index = max(0, min(len(effects) - 1, int(command["index"])))
        effects.remove(effect)
        effects.insert(target_index, effect)
        changes.append(f"移到第 {target_index + 1} 位")
    return {
        "action": "update_effect",
        "summary": f"效果器「{_text(effect.get('name')) or effect.get('id')}」{'；'.join(changes) or '无改动'}",
        "effect_id": effect.get("id"),
        "scope": scope,
        "target_id": target_id,
    }


def _cmd_remove_effect(project: dict[str, Any], command: dict[str, Any]) -> dict[str, Any]:
    scope, target_id, effects, effect = _locate_effect(
        project,
        str(command.get("effect_id") or ""),
        _text(command.get("scope"), 20).lower(),
        _text(command.get("target_id"), 200),
    )
    _effects_for(project, scope, target_id)
    effects.remove(effect)
    return {
        "action": "remove_effect",
        "summary": f"移除效果器「{_text(effect.get('name')) or effect.get('id')}」",
        "effect_id": effect.get("id"),
        "scope": scope,
        "target_id": target_id,
    }


def _cmd_move_effect(project: dict[str, Any], command: dict[str, Any]) -> dict[str, Any]:
    scope, target_id, effects, effect = _locate_effect(
        project,
        str(command.get("effect_id") or ""),
        _text(command.get("scope"), 20).lower(),
        _text(command.get("target_id"), 200),
    )
    _effects_for(project, scope, target_id)
    if "index" not in command:
        raise EditorCommandError("缺少目标位置 index")
    target_index = max(0, min(len(effects) - 1, int(_number_in(command.get("index"), 0, 999, 0, "index"))))
    effects.remove(effect)
    effects.insert(target_index, effect)
    return {
        "action": "move_effect",
        "summary": f"效果器「{_text(effect.get('name')) or effect.get('id')}」移到第 {target_index + 1} 位",
        "effect_id": effect.get("id"),
        "scope": scope,
        "target_id": target_id,
    }


def _cmd_set_volume_envelope(project: dict[str, Any], command: dict[str, Any]) -> dict[str, Any]:
    track, clip = _require_clip(project, str(command.get("clip_id") or ""))
    _require_unlocked(track, clip)
    duration = max(0.01, float(clip.get("end") or 0.0) - float(clip.get("start") or 0.0))
    points = command.get("points")
    if points is None and command.get("clear"):
        points = []
    if not isinstance(points, list):
        raise EditorCommandError("points 必须是 {time, volume} 数组")
    sanitized: list[dict[str, float]] = []
    for item in points:
        if not isinstance(item, dict):
            continue
        time_value = _number(item.get("time", item.get("t")), None)
        volume = _number(item.get("volume", item.get("value")), None)
        if time_value is None or volume is None:
            continue
        sanitized.append(
            {
                "time": max(0.0, min(duration, time_value)),
                "volume": max(0.0, min(MAX_ENVELOPE_VOLUME, volume)),
            }
        )
    clip["volume_envelope"] = clean_volume_envelope(sanitized, duration)
    return {
        "action": "set_volume_envelope",
        "summary": f"片段「{_clip_label(clip)}」设置 {len(clip['volume_envelope'])} 个音量包络点",
        "clip_id": clip.get("id"),
    }


def _cmd_add_role(project: dict[str, Any], command: dict[str, Any]) -> dict[str, Any]:
    roles = project.get("roles")
    if not isinstance(roles, list):
        roles = []
        project["roles"] = roles
    name = _text(command.get("name"), 60) or f"角色 {len(roles) + 1}"
    color = _text(command.get("color"), 20) or DEFAULT_ROLE_COLOR
    if not _HEX_COLOR.match(color):
        color = DEFAULT_ROLE_COLOR
    role = {
        "id": new_id("role_"),
        "name": name,
        "color": color,
        "effects": [],
        "volume": _number_in(command.get("volume"), 0.0, MAX_ROLE_VOLUME, 1.0, "角色音量"),
    }
    if _text(command.get("model_id"), 200):
        role["model_id"] = _text(command.get("model_id"), 200)
    if "pitch" in command:
        role["pitch"] = _number_in(command.get("pitch"), -12.0, 12.0, 0.0, "角色音高")
    if _text(command.get("notes"), 500):
        role["notes"] = _text(command.get("notes"), 500)
    roles.append(role)
    return {
        "action": "add_role",
        "summary": f"新增角色「{name}」（{role['id']}）",
        "role_id": role["id"],
    }


def _cmd_update_role(project: dict[str, Any], command: dict[str, Any]) -> dict[str, Any]:
    role = _require_role(project, str(command.get("role_id") or ""))
    changes: list[str] = []
    if "name" in command:
        name = _text(command.get("name"), 60)
        if not name:
            raise EditorCommandError("角色名称不能为空")
        role["name"] = name
        changes.append(f"重命名为「{name}」")
    if "color" in command:
        color = _text(command.get("color"), 20)
        if not _HEX_COLOR.match(color):
            raise EditorCommandError("角色颜色必须是 #RRGGBB")
        role["color"] = color
        changes.append(f"颜色 {color}")
    if "pitch" in command:
        role["pitch"] = _number_in(command.get("pitch"), -12.0, 12.0, float(role.get("pitch") or 0.0), "角色音高")
        changes.append(f"音高 {role['pitch']:+.0f} 半音")
    if "volume" in command:
        role["volume"] = _number_in(
            command.get("volume"), 0.0, MAX_ROLE_VOLUME, float(role.get("volume") or 1.0), "角色音量"
        )
        changes.append(f"音量 {role['volume']:.2f}")
    if "model_id" in command:
        model_id = _text(command.get("model_id"), 200)
        if model_id:
            role["model_id"] = model_id
            changes.append(f"模型 {model_id}")
        else:
            role.pop("model_id", None)
            changes.append("清除模型")
    if "notes" in command:
        notes = _text(command.get("notes"), 500)
        if notes:
            role["notes"] = notes
            changes.append("备注已更新")
        else:
            role.pop("notes", None)
    return {
        "action": "update_role",
        "summary": f"角色「{_role_label(role)}」{'；'.join(changes) or '无改动'}",
        "role_id": role.get("id"),
    }


def _cmd_delete_role(project: dict[str, Any], command: dict[str, Any]) -> dict[str, Any]:
    role = _require_role(project, str(command.get("role_id") or ""))
    roles = [item for item in project.get("roles", []) or [] if isinstance(item, dict)]
    if len(roles) <= 1:
        raise EditorCommandError("至少保留一个角色", "last_role")
    removed = 0
    for track in project.get("tracks", []) or []:
        metadata = track.get("metadata")
        if isinstance(metadata, dict) and metadata.get("role_id") == role.get("id"):
            metadata.pop("role_id", None)
            removed += 1
        for clip in track.get("clips", []) or []:
            clip_metadata = clip.get("metadata")
            if isinstance(clip_metadata, dict) and clip_metadata.get("role_id") == role.get("id"):
                clip_metadata.pop("role_id", None)
                removed += 1
    project["roles"] = [item for item in roles if item is not role]
    return {
        "action": "delete_role",
        "summary": f"删除角色「{_role_label(role)}」，{removed} 处引用已解除",
        "role_id": role.get("id"),
    }


def _cmd_assign_role(project: dict[str, Any], command: dict[str, Any]) -> dict[str, Any]:
    scope = _text(command.get("scope"), 20).lower()
    target_id = _text(command.get("target_id"), 200)
    role_id = _text(command.get("role_id"), 200)
    role = _require_role(project, role_id) if role_id else None
    if scope == "clip":
        track, clip = _require_clip(project, target_id)
        _require_unlocked(track, clip)
        metadata = clip.get("metadata")
        if not isinstance(metadata, dict):
            metadata = {}
            clip["metadata"] = metadata
        if role:
            metadata["role_id"] = role["id"]
        else:
            metadata.pop("role_id", None)
        return {
            "action": "assign_role",
            "summary": f"片段「{_clip_label(clip)}」"
            + (f"分配给角色「{_role_label(role)}」" if role else "清除角色"),
            "clip_id": clip.get("id"),
            "role_id": role.get("id") if role else "",
        }
    if scope == "track":
        track = _require_track(project, target_id)
        _require_unlocked(track)
        metadata = track.get("metadata")
        if not isinstance(metadata, dict):
            metadata = {}
            track["metadata"] = metadata
        if role:
            metadata["role_id"] = role["id"]
        else:
            metadata.pop("role_id", None)
        return {
            "action": "assign_role",
            "summary": f"音轨「{_track_label(track)}」"
            + (f"分配给角色「{_role_label(role)}」" if role else "清除角色"),
            "track_id": track.get("id"),
            "role_id": role.get("id") if role else "",
        }
    raise EditorCommandError("角色分配范围必须是 clip / track", "invalid_scope")


_COMMANDS = {
    "update_project": _cmd_update_project,
    "add_track": _cmd_add_track,
    "update_track": _cmd_update_track,
    "delete_track": _cmd_delete_track,
    "update_clip": _cmd_update_clip,
    "move_clip": _cmd_move_clip,
    "delete_clip": _cmd_delete_clip,
    "duplicate_clip": _cmd_duplicate_clip,
    "split_clip": _cmd_split_clip,
    "add_effect": _cmd_add_effect,
    "update_effect": _cmd_update_effect,
    "remove_effect": _cmd_remove_effect,
    "move_effect": _cmd_move_effect,
    "set_volume_envelope": _cmd_set_volume_envelope,
    "add_role": _cmd_add_role,
    "update_role": _cmd_update_role,
    "delete_role": _cmd_delete_role,
    "assign_role": _cmd_assign_role,
}

ACTION_NAMES = tuple(_COMMANDS)


def apply_editor_command(project: dict[str, Any], command: Any) -> dict[str, Any]:
    """执行单条命令；失败时不修改工程（先深拷贝再应用）。"""
    if not isinstance(command, dict):
        raise EditorCommandError("命令必须是对象")
    action = _text(command.get("action"), 40).lower()
    handler = _COMMANDS.get(action)
    if not handler:
        raise EditorCommandError(
            f"未知编辑命令：{action or '(空)'}；可用命令：{', '.join(ACTION_NAMES)}",
            "unknown_action",
        )
    working = copy.deepcopy(project)
    result = handler(working, command)
    project.clear()
    project.update(working)
    result.setdefault("ok", True)
    return result


def apply_editor_commands(
    project: dict[str, Any], commands: Any, *, atomic: bool = True
) -> list[dict[str, Any]]:
    """按顺序执行命令；``atomic`` 时任一失败回滚整批。"""
    if not isinstance(commands, list) or not commands:
        raise EditorCommandError("commands 必须是非空数组")
    if len(commands) > 60:
        raise EditorCommandError("单次最多执行 60 条命令", "too_many_commands")
    backup = copy.deepcopy(project)
    results: list[dict[str, Any]] = []
    try:
        for index, command in enumerate(commands):
            try:
                results.append(apply_editor_command(project, command))
            except EditorCommandError as exc:
                exc.args = (f"第 {index + 1} 条命令失败：{exc}",)
                raise
    except Exception:
        if atomic:
            project.clear()
            project.update(backup)
        raise
    return results


def effect_usage(project: dict[str, Any], effect_id: str) -> dict[str, Any] | None:
    """供应用层在 AI 添加 VST3 后回查效果器位置。"""
    try:
        scope, target_id, _, effect = _locate_effect(project, effect_id)
    except EditorCommandError:
        return None
    return {
        "effect_id": effect.get("id"),
        "scope": scope,
        "target_id": target_id,
        "effect": effect,
    }


def project_outline(project: dict[str, Any], *, include_clips: bool = True) -> dict[str, Any]:
    """给 AI 的工具输出：保持紧凑但包含所有可编辑 ID 与关键参数。"""
    tracks: list[dict[str, Any]] = []
    for track in project.get("tracks", []) or []:
        if not isinstance(track, dict):
            continue
        item: dict[str, Any] = {
            "id": track.get("id"),
            "name": track.get("name"),
            "type": track.get("type"),
            "mute": bool(track.get("mute")),
            "locked": bool(track.get("locked")),
            "volume": float(track.get("volume") or 1.0),
            "role_id": str((track.get("metadata") or {}).get("role_id") or ""),
            "effect_count": len(track.get("effects") or []),
        }
        tracks.append(item)
        if not include_clips:
            continue
        clips: list[dict[str, Any]] = []
        for clip in track.get("clips", []) or []:
            if not isinstance(clip, dict):
                continue
            clips.append(
                {
                    "id": clip.get("id"),
                    "name": clip.get("name"),
                    "start": round(float(clip.get("start") or 0.0), 3),
                    "end": round(float(clip.get("end") or 0.0), 3),
                    "offset": round(float(clip.get("offset") or 0.0), 3),
                    "volume": round(float(clip.get("volume") or 1.0), 3),
                    "mute": bool(clip.get("mute")),
                    "locked": bool(clip.get("locked")),
                    "fade_in": round(float(clip.get("fade_in") or 0.0), 3),
                    "fade_out": round(float(clip.get("fade_out") or 0.0), 3),
                    "channel": normalize_channel(clip.get("channel")),
                    "time_stretch": round(float(clip.get("time_stretch") or 1.0), 3),
                    "role_id": str((clip.get("metadata") or {}).get("role_id") or ""),
                    "file": _safe_file_name(str(clip.get("file") or "")),
                    "effect_count": len(clip.get("effects") or []),
                    "envelope_points": len(clip.get("volume_envelope") or []),
                }
            )
        item["clips"] = clips
    roles = [
        {
            "id": role.get("id"),
            "name": role.get("name"),
            "color": role.get("color"),
            "pitch": float(role.get("pitch") or 0.0),
            "volume": round(float(role.get("volume", 1.0) or 1.0), 3),
            "model_id": role.get("model_id", ""),
            "notes": role.get("notes", ""),
            "effect_count": len(role.get("effects") or []),
        }
        for role in project.get("roles", []) or []
        if isinstance(role, dict)
    ]
    return {
        "id": project.get("id"),
        "title": project.get("title"),
        "duration": round(float(project.get("duration") or 0.0), 3),
        "sample_rate": project.get("sample_rate"),
        "tracks": tracks,
        "roles": roles,
    }


def _safe_file_name(value: str) -> str:
    """只暴露文件名，避免把用户绝对路径发给云端模型。"""
    normalized = str(value or "").replace("\\", "/")
    return normalized.rsplit("/", 1)[-1][:200]


def effects_payload(project: dict[str, Any], *, include_params: bool = False) -> list[dict[str, Any]]:
    """列出工程内全部效果器（含作用范围），供 AI 修改前核对。"""
    items: list[dict[str, Any]] = []
    for track in project.get("tracks", []) or []:
        for clip in track.get("clips", []) or []:
            for effect in clip.get("effects", []) or []:
                if isinstance(effect, dict):
                    items.append(_effect_item(effect, "clip", str(clip.get("id") or ""), str(clip.get("name") or ""), include_params))
        for effect in track.get("effects", []) or []:
            if isinstance(effect, dict):
                items.append(_effect_item(effect, "track", str(track.get("id") or ""), str(track.get("name") or ""), include_params))
    for role in project.get("roles", []) or []:
        for effect in role.get("effects", []) or []:
            if isinstance(effect, dict):
                items.append(_effect_item(effect, "role", str(role.get("id") or ""), str(role.get("name") or ""), include_params))
    return items


def _effect_item(
    effect: dict[str, Any], scope: str, target_id: str, target_name: str, include_params: bool
) -> dict[str, Any]:
    item = {
        "id": effect.get("id"),
        "type": effect.get("type"),
        "name": effect.get("name"),
        "enabled": effect.get("enabled", True) is not False,
        "scope": scope,
        "target_id": target_id,
        "target_name": target_name,
    }
    if scope == "clip":
        item["clip_id"] = target_id
    params = effect.get("params")
    if isinstance(params, dict):
        item["plugin_path"] = str(params.get("path") or "")
        item["parameter_count"] = len(params.get("parameters") or {}) if isinstance(params.get("parameters"), dict) else 0
        if include_params:
            item["params"] = params
    return item
