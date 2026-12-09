"""领域实体。

实体均提供 ``to_dict``（可选 ``from_dict``），便于持久化与跨 pywebview 桥传输
（JSON 序列化）。作品记录在仓储里是「实体字段 + 若干扩展字段」的 dict，
因此只有 ``ModelInfo`` 提供反向解析：它被读取路径用来推导推理引擎需要的
文件路径（见 ``ModelInfo.engine_paths``）。
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Optional

from .enums import StepStatus

# 推理架构 id；默认 so-vits-svc（当前主力引擎）。
FRAMEWORK_DEFAULT = "so-vits-svc"
# "other" 表示未归类（引擎路由会回退默认引擎），保留它是为了兼容既有模型记录。
FRAMEWORKS = ("so-vits-svc", "rvc", "seed-vc", "ddsp-svc", "other")


@dataclass
class ModelFile:
    """一个已导入的模型文件（权重或配置）。"""

    name: str
    path: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "ModelFile | None":
        if not data:
            return None
        return cls(name=data.get("name", ""), path=data.get("path", ""))


def guess_framework(model_type: str | None) -> str:
    """据本地模型 type 推断框架 id。"""
    t = (model_type or "").strip().lower()
    if "seed" in t:
        return "seed-vc"
    if "rvc" in t:
        return "rvc"
    if "ddsp" in t:
        return "ddsp-svc"
    if "so-vits" in t or "sovits" in t or t == "svc":
        return "so-vits-svc"
    return FRAMEWORK_DEFAULT


def normalize_framework(framework: str | None, model_type: str | None = None) -> str:
    """把任意输入规整为合法的推理架构 id。

    显式给出且受支持的框架优先；否则按模型 ``type`` 推断，再退回默认架构。
    """
    fw = str(framework or "").strip().lower()
    if fw in FRAMEWORKS:
        return fw
    return guess_framework(model_type)


def _coerce_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off"}:
            return False
    return default


@dataclass
class ModelInfo:
    """一个已导入的声音模型组。

    - so-vits-svc：主模型(``G_*.pth``) + 主配置(``config.json``)，可选浅扩散模型 + 配置。
    - RVC：主模型(``.pth``) + 可选检索 ``index_file``（``.index``），无需主配置。
    - SeedVC：主模型(``.pth``) + 配置(``.yml``/``.yaml``)，目标音色参考音频在推理参数中选择。

    ``framework`` 决定推理时使用哪个引擎（so-vits-svc / rvc / …），为后续多框架预留。
    推理时 so-vits 主模型与扩散模型共同作用，由 ``InferenceParams.diffusion_ratio`` 控制比例。
    """

    id: str
    name: str
    type: str
    sample_rate: str
    size: str
    imported_at: str
    main_model: ModelFile
    main_config: ModelFile
    diffusion_model: Optional[ModelFile] = None
    diffusion_config: Optional[ModelFile] = None
    # 模型框架：so-vits-svc / rvc / …（缺省按 type 推断）
    framework: str = "so-vits-svc"
    # RVC 检索特征文件（.index），可选
    index_file: Optional[ModelFile] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ModelInfo":
        """从仓储记录还原模型聚合；缺失的可选字段按默认值补齐。"""
        data = data or {}
        return cls(
            id=str(data.get("id") or ""),
            name=str(data.get("name") or ""),
            type=str(data.get("type") or "SVC"),
            sample_rate=str(data.get("sample_rate") or "44.1kHz"),
            size=str(data.get("size") or "—"),
            imported_at=str(data.get("imported_at") or ""),
            main_model=ModelFile.from_dict(data.get("main_model")) or ModelFile("", ""),
            main_config=ModelFile.from_dict(data.get("main_config")) or ModelFile("", ""),
            diffusion_model=ModelFile.from_dict(data.get("diffusion_model")),
            diffusion_config=ModelFile.from_dict(data.get("diffusion_config")),
            framework=normalize_framework(data.get("framework"), data.get("type")),
            index_file=ModelFile.from_dict(data.get("index_file")),
        )

    def engine_paths(self) -> dict[str, str]:
        """推理引擎需要的扁平文件路径 + 框架 id。

        引擎/Worker 只接受扁平路径（``main_model_path`` / ``index_path`` …），
        这份映射原先在作品服务、编辑器服务和实时翻唱服务里各写了一份，
        现在统一由领域实体给出。
        """
        return {
            "framework": normalize_framework(self.framework, self.type),
            "main_model_path": self.main_model.path,
            "main_config_path": self.main_config.path,
            "diffusion_model_path": self.diffusion_model.path if self.diffusion_model else "",
            "diffusion_config_path": self.diffusion_config.path if self.diffusion_config else "",
            "index_path": self.index_file.path if self.index_file else "",
        }


@dataclass
class PipelineStep:
    """翻唱流水线中的一个步骤。"""

    key: str
    label: str
    status: str = StepStatus.WAIT.value


    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def apply_step_status(steps: list[dict[str, Any]], key: str, status: StepStatus | str) -> bool:
    """把 ``steps`` 中指定步骤的状态改写为 ``status``；未找到时返回 False。

    步骤在作品记录中以 dict 形式持久化（前端直接消费），这里集中处理
    「状态值必须来自 ``StepStatus``」这条规则。
    """
    value = StepStatus(status).value
    for step in steps:
        if step.get("key") == key:
            step["status"] = value
            return True
    return False


@dataclass
class InferenceParams:
    """推理参数（so-vits-svc 与 RVC 的超集，各引擎只取自己需要的子集）。

    通用：``pitch``（变调，半音）、``f0_method``（F0 算法）、``device``。
    so-vits-svc：``diffusion_ratio``（扩散占比 0~1）、``speaker``（目标说话人）。
    RVC：``index_rate``（检索特征占比）、``rms_mix``（音量包络混合）、
    ``protect``（清辅音保护）、``filter_radius``（中值滤波半径）、``rvc_version``（v1/v2/v3）、
    ``rvc_formant``（性别因子/声线粗细，共振峰偏移半音，-2~2）。
    SeedVC：``reference_audio``（本次推理使用的目标音色参考音频）。
    DDSP-SVC：``ddsp_infer_steps``（Rectified Flow 采样步数）、
    ``ddsp_formant_shift``（共振峰偏移，半音）、``speaker``（说话人 id）。
    通用高级控制：``high_pitch_guard_rounds``、``f0_filter_threshold``；
    ``manual_params_enabled`` 关闭时恢复软件默认调参值。
    """

    pitch: int = 0
    f0_method: str = "rmvpe"
    index_rate: float = 0.75
    rms_mix: float = 0.25
    uvr_model: str = "MDX-Net"
    # 前期人声分离：uvr / pymss；关闭时直接把源音频送入翻唱模型。
    preprocess_enabled: bool = True
    preprocess_engine: str = "uvr"
    pymss_model: str = ""
    diffusion_ratio: float = 0.5
    speaker: str = ""  # 目标说话人，留空则用模型配置中的第一个
    device: str = "auto"  # 推理设备：auto / cuda / rocm / directml / cpu
    # RVC 专属参数
    protect: float = 0.33  # 清辅音/呼吸保护 (0~0.5)
    filter_radius: int = 3  # F0 中值滤波半径 (0~7)
    rvc_version: str = "v2"  # RVC 模型版本 v1 / v2 / v3（v3 沿用 v2 网络结构）
    # RVC 性别因子/声线粗细：与 RVC 实时变声器的 formant 滑块一致。
    # 只移动共振峰（音色），不改变音高；负值更低沉，正值更明亮。
    rvc_formant: float = 0.0
    reference_audio: str = ""  # SeedVC 目标音色参考音频路径
    ddsp_infer_steps: int = 50  # DDSP-SVC Rectified Flow 采样步数（官方默认质量）
    ddsp_formant_shift: float = 0.0  # DDSP-SVC 共振峰偏移（-2~2 半音）
    # 0 means automatic model-specific detection.
    # Legacy/API compatibility only. The full-parameter UI controls retry
    # rounds instead; conversion services use this as internal boundary state.
    high_pitch_threshold: float = 0.0
    # Number of guarded recovery retries after the initial model inference.
    high_pitch_guard_rounds: int = 3
    # F0 过滤阈值（0~1），由 F0 提取器用于过滤低置信度候选。
    f0_filter_threshold: float = 0.05
    # 关闭时忽略手动调参，使用各引擎的软件默认值。
    manual_params_enabled: bool = False
    # 高音保护：极高音区域先保共振峰降调，翻唱后再升回原调。
    auto_high_pitch_guard: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "InferenceParams":
        data = data or {}
        manual_present = "manual_params_enabled" in data or "manualParamsEnabled" in data
        f0_filter_value = data.get("f0_filter_threshold", data.get("f0FilterThreshold", 0.05))
        guard_rounds_value = data.get(
            "high_pitch_guard_rounds",
            data.get("highPitchGuardRounds", 3),
        )
        if guard_rounds_value is None:
            guard_rounds_value = 3
        params = cls(
            pitch=int(data.get("pitch", 0)),
            f0_method=str(data.get("f0_method", data.get("f0Method", "rmvpe"))),
            index_rate=float(data.get("index_rate", data.get("indexRate", 0.75))),
            rms_mix=float(data.get("rms_mix", data.get("rmsMix", 0.25))),
            uvr_model=str(data.get("uvr_model", data.get("uvrModel", "MDX-Net"))),
            preprocess_enabled=_coerce_bool(
                data.get("preprocess_enabled", data.get("preprocessEnabled", True)),
                True,
            ),
            preprocess_engine=str(
                data.get("preprocess_engine", data.get("preprocessEngine", "uvr"))
                or "uvr"
            ).lower(),
            pymss_model=str(
                data.get("pymss_model", data.get("pymssModel", "")) or ""
            ),
            diffusion_ratio=float(data.get("diffusion_ratio", data.get("diffusionRatio", 0.5))),
            speaker=str(data.get("speaker", data.get("spk", ""))),
            device=str(data.get("device", "auto")),
            protect=float(data.get("protect", 0.33)),
            filter_radius=int(data.get("filter_radius", data.get("filterRadius", 3))),
            rvc_version=str(data.get("rvc_version", data.get("rvcVersion", "v2"))),
            rvc_formant=max(
                -2.0,
                min(
                    2.0,
                    float(
                        data.get(
                            "rvc_formant",
                            data.get("rvcFormant", 0.0),
                        )
                        or 0.0
                    ),
                ),
            ),
            reference_audio=str(
                data.get(
                    "reference_audio",
                    data.get("referenceAudio", data.get("reference_audio_path", "")),
                )
                or ""
            ),
            ddsp_infer_steps=max(
                1,
                int(data.get("ddsp_infer_steps", data.get("ddspInferSteps", 50))),
            ),
            ddsp_formant_shift=max(
                -2.0,
                min(
                    2.0,
                    float(
                        data.get(
                            "ddsp_formant_shift",
                            data.get("ddspFormantShift", data.get("formant_shift_key", 0.0)),
                        )
                    ),
                ),
            ),
            high_pitch_threshold=max(
                0.0,
                min(
                    2000.0,
                    float(data.get("high_pitch_threshold", data.get("highPitchThreshold", 0.0)) or 0.0),
                ),
            ),
            high_pitch_guard_rounds=max(
                0,
                min(
                    8,
                    int(guard_rounds_value),
                ),
            ),
            f0_filter_threshold=max(
                0.0,
                min(
                    1.0,
                    float(f0_filter_value if f0_filter_value is not None else 0.05),
                ),
            ),
            manual_params_enabled=_coerce_bool(
                data.get("manual_params_enabled", data.get("manualParamsEnabled", False)),
                False,
            ),
            auto_high_pitch_guard=_coerce_bool(
                data.get("auto_high_pitch_guard", data.get("autoHighPitchGuard", True)),
                True,
            ),
        )
        # An explicit OFF only suppresses advanced manual fields.  The ordinary
        # inference controls remain user-adjustable in the default workflow.
        if manual_present and not params.manual_params_enabled:
            params.speaker = ""
            params.high_pitch_threshold = 0.0
            params.f0_filter_threshold = 0.05
            params.high_pitch_guard_rounds = 3
        return params


@dataclass
class Work:
    """一次翻唱任务及其产物。"""

    id: str
    title: str
    model: str
    model_id: str
    status: str
    progress: int
    duration: str
    format: str
    size: str
    created_at: str
    source_path: Optional[str] = None
    output_path: Optional[str] = None
    error: Optional[str] = None
    params: dict[str, Any] = field(default_factory=dict)
    steps: list[dict[str, Any]] = field(default_factory=list)
    workflow: str = "auto_mix"
    # 可选 AI 歌声增强：enabled + basic/advanced，两层均在模型推理后执行。
    vocal_enhancement: dict[str, Any] = field(default_factory=dict)
    # 前期分离设置：enabled=false 时跳过 UVR/PyMSS，直接使用源音频。
    preprocess: dict[str, Any] = field(default_factory=dict)
    # 翻唱模式：single=单模型；multi=多模型混合（按歌词分句指派模型）
    mode: str = "single"
    # 多模型模式下，每个已指派模型的演唱片段：{start, end, model_id}
    segments: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    # 说明：作品记录 = Work 字段 + 大量扩展字段（seg_models、workflow_outputs、
    # workflow_models、log_path、history……），因此**不提供** ``from_dict``：
    # 反向解析会静默丢掉扩展字段。读取路径直接使用仓储记录（DTO），
    # 需要领域行为时按字段取值，或先 to_dict 再补充扩展字段。
