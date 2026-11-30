"""内置效果器目录与参数归一化规则。

前端编辑器（``web/src/views/editor/editor.vue``）在本地维护同一份目录用于生成
效果器面板；这里给出领域层的权威定义，供 AI 工具、参数校验与渲染共用。
两者必须保持一致，``app/tests/test_domain_ai_editor.py`` 会锁定关键参数范围。
"""

from __future__ import annotations

from typing import Any

# 每个控制项：key / label / min / max / default / unit / digits
EffectControl = dict[str, Any]

EFFECT_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "type": "reverb",
        "label": "混响",
        "defaults": {
            "room_size": 0.45,
            "damping": 0.35,
            "wet_level": 0.18,
            "dry_level": 0.88,
            "width": 0.8,
        },
        "controls": [
            {"key": "room_size", "label": "空间", "min": 0.0, "max": 1.0, "step": 0.01, "default": 0.45, "digits": 2},
            {"key": "damping", "label": "阻尼", "min": 0.0, "max": 1.0, "step": 0.01, "default": 0.35, "digits": 2},
            {"key": "wet_level", "label": "湿声", "min": 0.0, "max": 1.0, "step": 0.01, "default": 0.18, "digits": 2},
        ],
    },
    {
        "type": "denoise",
        "label": "降噪",
        "defaults": {"noise_floor_db": -35.0, "reduction_db": 12.0},
        "controls": [
            {"key": "noise_floor_db", "label": "噪声底", "min": -80.0, "max": -20.0, "step": 1.0, "default": -35.0, "unit": "dB"},
            {"key": "reduction_db", "label": "强度", "min": 0.0, "max": 36.0, "step": 1.0, "default": 12.0, "unit": "dB"},
        ],
    },
    {
        "type": "noise_gate",
        "label": "门限",
        "defaults": {"threshold_db": -42.0, "ratio": 2.5, "attack_ms": 5.0, "release_ms": 120.0},
        "controls": [
            {"key": "threshold_db", "label": "阈值", "min": -96.0, "max": 0.0, "step": 1.0, "default": -42.0, "unit": "dB"},
            {"key": "ratio", "label": "比率", "min": 1.0, "max": 20.0, "step": 0.1, "default": 2.5, "digits": 1},
            {"key": "release_ms", "label": "释放", "min": 1.0, "max": 500.0, "step": 1.0, "default": 120.0, "unit": "ms"},
        ],
    },
    {
        "type": "compressor",
        "label": "压缩",
        "defaults": {"threshold_db": -18.0, "ratio": 2.5, "attack_ms": 8.0, "release_ms": 120.0},
        "controls": [
            {"key": "threshold_db", "label": "阈值", "min": -60.0, "max": 0.0, "step": 1.0, "default": -18.0, "unit": "dB"},
            {"key": "ratio", "label": "比率", "min": 1.0, "max": 20.0, "step": 0.1, "default": 2.5, "digits": 1},
            {"key": "release_ms", "label": "释放", "min": 1.0, "max": 500.0, "step": 1.0, "default": 120.0, "unit": "ms"},
        ],
    },
    {
        "type": "eq",
        "label": "EQ",
        "defaults": {"frequency_hz": 1200.0, "gain_db": 0.0, "q": 1.0},
        "controls": [
            {"key": "frequency_hz", "label": "频点", "min": 20.0, "max": 16000.0, "step": 10.0, "default": 1200.0, "unit": "Hz"},
            {"key": "gain_db", "label": "增益", "min": -24.0, "max": 24.0, "step": 0.5, "default": 0.0, "unit": "dB", "digits": 1},
            {"key": "q", "label": "Q", "min": 0.1, "max": 12.0, "step": 0.1, "default": 1.0, "digits": 1},
        ],
    },
    {
        "type": "highpass",
        "label": "高通",
        "defaults": {"cutoff_frequency_hz": 80.0},
        "controls": [
            {"key": "cutoff_frequency_hz", "label": "截止", "min": 10.0, "max": 1000.0, "step": 5.0, "default": 80.0, "unit": "Hz"},
        ],
    },
    {
        "type": "lowpass",
        "label": "低通",
        "defaults": {"cutoff_frequency_hz": 16000.0},
        "controls": [
            {"key": "cutoff_frequency_hz", "label": "截止", "min": 1000.0, "max": 22000.0, "step": 50.0, "default": 16000.0, "unit": "Hz"},
        ],
    },
    {
        "type": "delay",
        "label": "延迟",
        "defaults": {"delay_seconds": 0.18, "feedback": 0.18, "mix": 0.18},
        "controls": [
            {"key": "delay_seconds", "label": "时间", "min": 0.0, "max": 1.5, "step": 0.01, "default": 0.18, "unit": "s", "digits": 2},
            {"key": "feedback", "label": "反馈", "min": 0.0, "max": 0.95, "step": 0.01, "default": 0.18, "digits": 2},
            {"key": "mix", "label": "混合", "min": 0.0, "max": 1.0, "step": 0.01, "default": 0.18, "digits": 2},
        ],
    },
    {
        "type": "chorus",
        "label": "合唱",
        "defaults": {"rate_hz": 0.8, "depth": 0.25, "mix": 0.22},
        "controls": [
            {"key": "rate_hz", "label": "速率", "min": 0.01, "max": 5.0, "step": 0.01, "default": 0.8, "unit": "Hz", "digits": 2},
            {"key": "depth", "label": "深度", "min": 0.0, "max": 1.0, "step": 0.01, "default": 0.25, "digits": 2},
            {"key": "mix", "label": "混合", "min": 0.0, "max": 1.0, "step": 0.01, "default": 0.22, "digits": 2},
        ],
    },
    {
        "type": "limiter",
        "label": "限幅",
        "defaults": {"threshold_db": -1.0, "release_ms": 80.0},
        "controls": [
            {"key": "threshold_db", "label": "上限", "min": -30.0, "max": 0.0, "step": 0.5, "default": -1.0, "unit": "dB", "digits": 1},
            {"key": "release_ms", "label": "释放", "min": 1.0, "max": 500.0, "step": 1.0, "default": 80.0, "unit": "ms"},
        ],
    },
    {
        "type": "gain",
        "label": "增益",
        "defaults": {"gain_db": 0.0},
        "controls": [
            {"key": "gain_db", "label": "增益", "min": -24.0, "max": 24.0, "step": 0.5, "default": 0.0, "unit": "dB", "digits": 1},
        ],
    },
    {
        "type": "plugin",
        "label": "插件",
        "defaults": {"path": "", "parameters": {}},
        "controls": [],
    },
)

_CATALOG_BY_TYPE = {item["type"]: item for item in EFFECT_CATALOG}

# 与 ``domain.audio_editor_rules.PLUGIN_EFFECT_TYPES`` 保持一致。
PLUGIN_EFFECT_TYPES = frozenset(
    {"plugin", "vst", "vst3", "external", "external_plugin", "juce", "juce_vst3"}
)


def effect_definition(effect_type: str) -> dict[str, Any] | None:
    """按类型取效果器定义（兼容 ``VST3`` / ``vst`` 等别名）。"""
    key = str(effect_type or "").strip().lower().replace("-", "_")
    if key in PLUGIN_EFFECT_TYPES:
        key = "plugin"
    return _CATALOG_BY_TYPE.get(key)


def is_plugin_type(effect_type: str) -> bool:
    return str(effect_type or "").strip().lower().replace("-", "_") in PLUGIN_EFFECT_TYPES


def default_effect_params(effect_type: str) -> dict[str, Any]:
    definition = effect_definition(effect_type)
    if not definition:
        return {}
    defaults = definition.get("defaults") or {}
    return {key: (dict(value) if isinstance(value, dict) else value) for key, value in defaults.items()}


def effect_controls(effect_type: str) -> list[dict[str, Any]]:
    definition = effect_definition(effect_type)
    return list(definition.get("controls") or []) if definition else []


def normalize_effect_params(effect_type: str, params: Any) -> dict[str, Any]:
    """按目录裁剪内置效果参数；未知参数原样保留（便于前后端演进）。"""
    if not isinstance(params, dict):
        return default_effect_params(effect_type)
    if is_plugin_type(effect_type):
        merged = {**default_effect_params("plugin"), **params}
        parameters = merged.get("parameters")
        merged["parameters"] = dict(parameters) if isinstance(parameters, dict) else {}
        return merged
    definition = effect_definition(effect_type)
    if not definition:
        return dict(params)
    merged = {**default_effect_params(effect_type), **params}
    for control in definition.get("controls") or []:
        key = str(control.get("key") or "")
        if not key or key not in merged:
            continue
        try:
            value = float(merged[key])
        except (TypeError, ValueError):
            value = float(control.get("default") or 0.0)
        low = float(control.get("min", -1e9))
        high = float(control.get("max", 1e9))
        merged[key] = max(low, min(high, value))
    return merged


def catalog_payload() -> list[dict[str, Any]]:
    """给 AI 工具/前端使用的纯 JSON 目录。"""
    return [
        {
            "type": item["type"],
            "label": item["label"],
            "defaults": default_effect_params(item["type"]),
            "controls": list(item.get("controls") or []),
        }
        for item in EFFECT_CATALOG
    ]
