"""可在软件内管理的歌声转换引擎目录与选择规则。

引擎管理只控制 So-VITS-SVC / RVC / SeedVC / DDSP-SVC 四个歌声转换引擎；
UVR、PyMSS 与 AI 歌声增强继续按安装包的原有方式安装和检测，不参与这里的
选择。应用层（首页环境检测）、界面和后端管理器都从这份目录读取名称、框架
与安装组件名，避免三处各自维护导致漂移。

选择结果保存在用户设置中，表示“用户希望保留/启用的歌声转换引擎”。未选中的
转换引擎不会出现在首页运行环境检测里；运行环境按共享组释放（见引擎管理服务），
但仍被 UVR / PyMSS / 歌声增强使用的共享环境会被保留。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


# 设置键：只保存用户选中的组件 id 列表，结构为 {"version": 1, "selected": [...]}。
ENGINE_COMPONENTS_SETTING = "engine_components"
ENGINE_COMPONENTS_SCHEMA = 1


@dataclass(frozen=True)
class EngineComponent:
    """一个可在软件内管理安装状态的引擎组件。

    字段说明：
    - ``id``：稳定标识，写入设置与接口；
    - ``kind``：界面分组（conversion / separation / enhancement）；
    - ``framework``：对应模型架构；不参与模型路由的组件为 ``None``；
    - ``install_component``：安装器 ``--only`` 使用的组件名；
    - ``runtime_key``：runtime.json 中的解释器路由键；
    - ``ui_key``：首页工具卡片使用的 key（与 SystemService 保持一致）。
    """

    id: str
    kind: str
    name: str
    description: str
    install_component: str
    runtime_key: str
    framework: str | None = None
    ui_key: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "name": self.name,
            "description": self.description,
            "framework": self.framework,
            "ui_key": self.ui_key,
        }


# 目录顺序同时决定界面展示顺序。
ENGINE_COMPONENTS: tuple[EngineComponent, ...] = (
    EngineComponent(
        id="svc",
        kind="conversion",
        name="So-VITS-SVC",
        description="加载用户 So-VITS-SVC 模型进行歌声转换推理",
        install_component="svc",
        runtime_key="svc",
        framework="so-vits-svc",
        ui_key="svc",
    ),
    EngineComponent(
        id="rvc",
        kind="conversion",
        name="RVC",
        description="加载用户 RVC 模型（.pth + 可选 .index）进行歌声转换推理",
        install_component="rvc",
        runtime_key="rvc",
        framework="rvc",
        ui_key="rvc",
    ),
    EngineComponent(
        id="seedvc",
        kind="conversion",
        name="SeedVC",
        description="加载 SeedVC checkpoint + 目标参考音频进行 zero-shot 歌声转换",
        install_component="seedvc",
        runtime_key="seedvc",
        framework="seed-vc",
        ui_key="seedvc",
    ),
    EngineComponent(
        id="ddsp",
        kind="conversion",
        name="DDSP-SVC",
        description="加载 DDSP-SVC Rectified Flow 模型进行歌声转换",
        install_component="ddsp",
        runtime_key="ddsp",
        framework="ddsp-svc",
        ui_key="ddsp",
    ),
)

ENGINE_COMPONENT_IDS: tuple[str, ...] = tuple(item.id for item in ENGINE_COMPONENTS)
CONVERSION_ENGINE_IDS: tuple[str, ...] = tuple(
    item.id for item in ENGINE_COMPONENTS if item.kind == "conversion"
)
COMPONENT_BY_ID: dict[str, EngineComponent] = {item.id: item for item in ENGINE_COMPONENTS}
COMPONENT_BY_FRAMEWORK: dict[str, EngineComponent] = {
    item.framework: item for item in ENGINE_COMPONENTS if item.framework
}
FRAMEWORK_BY_COMPONENT: dict[str, str] = {
    item.id: item.framework for item in ENGINE_COMPONENTS if item.framework
}


def normalize_component_ids(value: Any) -> tuple[str, ...] | None:
    """把任意输入规整为合法的组件 id 元组。

    返回 ``None`` 表示输入不可用（例如设置损坏），调用方应回退到默认选择；
    返回空元组表示用户明确选择了“不保留任何组件”。
    """
    if isinstance(value, dict):
        value = value.get("selected")
    if not isinstance(value, (list, tuple, set, frozenset)):
        return None
    seen: set[str] = set()
    ordered: list[str] = []
    for raw in value:
        item = str(raw or "").strip().lower()
        if item not in COMPONENT_BY_ID or item in seen:
            continue
        seen.add(item)
        ordered.append(item)
    # 保持与目录相同的稳定顺序，避免设置顺序影响展示/比较。
    return tuple(item for item in ENGINE_COMPONENT_IDS if item in seen)


def default_component_ids() -> tuple[str, ...]:
    """默认保留全部组件（兼容升级前的行为）。"""
    return ENGINE_COMPONENT_IDS


def selected_component_ids(settings: Any) -> tuple[str, ...]:
    """从设置仓储读取已选组件；缺失/损坏时回退默认值。"""
    try:
        raw = settings.get(ENGINE_COMPONENTS_SETTING, None)
    except Exception:  # noqa: BLE001 - 设置读取失败不能拖垮系统状态
        return default_component_ids()
    if raw is None:
        return default_component_ids()
    normalized = normalize_component_ids(raw)
    return normalized if normalized is not None else default_component_ids()


def component_for_framework(framework: str | None) -> EngineComponent | None:
    if not framework:
        return None
    return COMPONENT_BY_FRAMEWORK.get(str(framework))


def conversion_frameworks_selected(selected: tuple[str, ...] | list[str] | set[str]) -> list[str]:
    chosen = set(selected)
    return [
        item.framework
        for item in ENGINE_COMPONENTS
        if item.kind == "conversion" and item.id in chosen and item.framework
    ]
